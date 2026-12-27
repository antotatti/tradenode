#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""TradeNode - ciclo serale in paper trading (soldi finti, dati veri).

Solo libreria standard di Python. NON invia ordini a nessun broker.

Ogni sera, dopo la chiusura di Wall Street:
  1. rigioca la seduta appena finita con le regole fisse, usando i moduli di
     TradeNode Lab (entrata, uscita, dimensione, rischio, Time Machine);
  2. registra le operazioni simulate nel diario (data/diario/);
  3. prepara la lista dei titoli per la seduta successiva (data/liste/);
  4. scrive il rapporto giornaliero e, a fine settimana, quello settimanale.

Comandi:
  python3 run_day.py sera                 # ciclo normale (recupera i giorni saltati)
  python3 run_day.py sera --data 2026-10-16   # una seduta precisa (prova o recupero)
  python3 run_day.py settimana            # rapporto della settimana dell'ultimo giorno
  python3 run_day.py stato                # statistiche cumulative

Versione del programma (le REGOLE di trading hanno una versione a parte, in config/config.json):
  1.2 (27 dicembre 2026) - nessuna regola cambiata:
      - liste: si controlla che la chiusura usata sia quella dell'ultima seduta. Se Yahoo non l'ha ancora
        pubblicata si usa il prezzo ufficiale presente nella stessa risposta; se manca anche quello la lista e'
        provvisoria e viene rifatta alle esecuzioni successive, solo prima dell'apertura. I titoli con dati
        fermi a giorni prima non entrano piu' in lista;
      - uscite: se mancano le ultime barre prima dell'uscita forzata (succede nelle mezze sedute) si esce al
        primo prezzo disponibile dopo, invece di lasciare l'operazione "incompleta";
      - confronto con l'indice (SPY) nei rapporti.
"""

import argparse
import collections
import csv
import datetime
import gzip
import importlib.util
import json
import math
import os
import shutil
import statistics
import subprocess
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.abspath(__file__))
MODULI = os.path.join(ROOT, "tradenode", "modules")
DATI = os.path.join(ROOT, "data")
PY = sys.executable

COLONNE_OPERAZIONI = [
    "data", "versione_regole", "titolo", "setup", "ora_ingresso", "ingresso", "stop", "obiettivo",
    "quantita", "rischio_per_azione", "perdita_max_usd", "ora_uscita", "prezzo_uscita", "esito",
    "lordo_usd", "costi_usd", "netto_usd", "R_lordo", "R_netto",
    "tm_p_obiettivo", "tm_p_stop", "tm_p_nessuno", "tm_storia_sedute", "tm_storia_scattate",
    "tm_storia_obiettivo", "tm_storia_stop", "tm_giudizio", "lista_in_ritardo", "nota",
]
COLONNE_PREMARKET = ["data", "titolo", "fonte", "chiusura_prec", "apertura", "gap_pct", "pm_barre", "pm_volume",
                     "pm_rend_pct", "pm_range_pct", "p0950", "p1555", "rend_pct", "max_su_pct", "max_giu_pct",
                     "dati_scarsi"]
COLONNE_SEGNALI = ["data", "titolo", "ora_ingresso", "ingresso", "stop", "obiettivo", "rischio_per_azione", "ora_uscita",
                   "prezzo_uscita", "esito", "R_lordo", "R_netto", "eseguita", "motivo", "lista_in_ritardo",
                   "R_t1", "R_t15", "R_t3", "R_f14"]
# Varianti pre-registrate il 19 dicembre 2026, PRIMA di guardare qualunque risultato delle varianti.
# Sono solo misure: non cambiano nessuna decisione del bot. Colonna del registro -> nome mostrato.
VARIANTI = [("R_netto", "Base: obiettivo a 2 R, uscita alle 15:55"), ("R_t1", "Obiettivo a 1 R"),
            ("R_t15", "Obiettivo a 1,5 R"), ("R_t3", "Obiettivo a 3 R"),
            ("R_f14", "Uscita forzata alle 14:00 (conta solo chi entra prima delle 14:00)"),
            ("R_dopo1015", "Base, ma solo ingressi dalle 10:15")]
FINE_ESPLORAZIONE = "2026-12-18"
INIZIO_CONFERMA = "2026-12-21"
GIORNI_MINIMI = 10
PROGRAMMA = "1.2"
BUCO_MAX_MIN = 15            # barre mancanti prima dell'uscita forzata: oltre, l'operazione resta "incompleta"
QUOTA_FRESCA_MIN = 0.9       # sotto questa quota di titoli aggiornati la lista e' provvisoria
INDICE = "SPY"
COLONNE_INDICE = ["data", "apertura", "chiusura", "dividendo", "fonte"]
COLONNE_GIORNATE = ["data", "stato", "grafici", "scattati", "operazioni", "scartate", "netto_usd",
                    "R_netto", "lista_in_ritardo", "problemi"]


# ---------------------------------------------------------------- utilita'

def leggi_json(percorso, default=None):
    try:
        with open(percorso, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def scrivi_json(percorso, doc):
    os.makedirs(os.path.dirname(percorso), exist_ok=True)
    with open(percorso, "w", encoding="utf-8") as f:
        json.dump(doc, f, indent=2, ensure_ascii=False)
        f.write("\n")


def scrivi_testo(percorso, testo):
    os.makedirs(os.path.dirname(percorso), exist_ok=True)
    with open(percorso, "w", encoding="utf-8") as f:
        f.write(testo)


def it(x, nd=2):
    """Numero con la virgola, come si scrive in Italia."""
    if x is None or x == "":
        return "n/d"
    return ("%.*f" % (nd, float(x))).replace(".", ",")


def usd(x):
    return ("%+.2f $" % float(x)).replace(".", ",")


def prima_riga(*testi):
    for t in testi:
        for riga in (t or "").splitlines():
            if riga.strip():
                return riga.strip()
    return "nessun messaggio"


def motivo(out, err):
    """La ragione di un rifiuto in una riga: dal JSON del modulo se c'e', altrimenti dal testo."""
    doc = json_da(out)
    if isinstance(doc, dict):
        sz = doc.get("sizing") or {}
        if sz.get("refusal"):
            return sz["refusal"]
        for k in ("refusal", "error", "reason"):
            if doc.get(k):
                return str(doc[k])
    return prima_riga(err, out)


def carica_entry():
    """Uso il modulo di entrata come libreria: calendario di Wall Street e scarico dei grafici."""
    p = os.path.join(MODULI, "trader-entry", "entry.py")
    spec = importlib.util.spec_from_file_location("tn_entry", p)
    m = importlib.util.module_from_spec(spec)
    sys.modules["tn_entry"] = m
    spec.loader.exec_module(m)
    return m


def esegui(lavoro, modulo, script, args, timeout=600):
    cmd = [PY, os.path.join(MODULI, modulo, script)] + args
    p = subprocess.run(cmd, cwd=lavoro, capture_output=True, text=True, timeout=timeout)
    return p.returncode, p.stdout, p.stderr


def json_da(testo):
    try:
        return json.loads(testo)
    except (ValueError, TypeError):
        return None


def carica_config(percorso):
    cfg = leggi_json(percorso)
    if not cfg:
        raise SystemExit("config non leggibile: %s" % percorso)
    return cfg


# ---------------------------------------------------------------- fonte dei dati

class Fonte:
    """Scarica i grafici a 5 minuti (60 giorni) da Yahoo, oppure li legge da una cartella (prove)."""

    def __init__(self, E, grafici_offline=None, prepost_offline=None, pausa=0.3):
        self.E = E
        self.offline = grafici_offline
        self.prepost_offline = prepost_offline
        self.pausa = pausa

    def grafico(self, sym):
        E = self.E
        if self.offline:
            return E.read_text(E.offline_file(self.offline, sym))
        time.sleep(self.pausa)
        return E.yahoo_get(E.chart_path(sym, "60d", "5m"))

    def grafico_prepost(self, sym):
        """Stessi 60 giorni a 5 minuti, ma con le barre prima dell'apertura (solo per lo studio)."""
        E = self.E
        if self.prepost_offline:
            return E.read_text(E.offline_file(self.prepost_offline, sym))
        time.sleep(self.pausa)
        return E.yahoo_get(E.chart_path(sym, "60d", "5m") + "&includePrePost=true")


    def giornaliero(self, sym):
        """Un anno di prezzi giornalieri con i dividendi (solo per il confronto con l'indice)."""
        E = self.E
        if self.offline:
            return E.read_text(E.offline_file(self.offline, sym + "-1d"))
        time.sleep(self.pausa)
        return E.yahoo_get(E.chart_path(sym, "1y", "1d") + "&events=div")


# ---------------------------------------------------------------- calendario

def giorno_di_borsa(E, d):
    return E.session(d) is not None


def prossimo_giorno(E, d):
    n = d + datetime.timedelta(days=1)
    for _ in range(15):
        if giorno_di_borsa(E, n):
            return n
        n += datetime.timedelta(days=1)
    raise SystemExit("calendario di Wall Street non copre dopo %s" % d)


def sessione_precedente(E, d):
    p = d - datetime.timedelta(days=1)
    for _ in range(15):
        if giorno_di_borsa(E, p):
            return p
        p -= datetime.timedelta(days=1)
    raise SystemExit("calendario di Wall Street non copre prima di %s" % d)


def ultimo_giorno_chiuso(E, adesso_utc, margine_min):
    et = E.to_eastern(adesso_utc)
    d = et.date()
    for _ in range(20):
        s = E.session(d)
        if s is not None:
            chiusura = datetime.datetime.combine(d, s[1]) + datetime.timedelta(minutes=margine_min)
            if et >= chiusura:
                return d
        d -= datetime.timedelta(days=1)
    raise SystemExit("nessun giorno di borsa trovato")


# ---------------------------------------------------------------- simulazione dell'uscita

def simula_uscita(E, barre, giorno, inizio_barra_ingresso, stop, target, flat_by):
    """Barra per barra dopo l'ingresso. Stop e obiettivo nella stessa barra: vale lo stop.
    Se la barra apre sotto lo stop (gap) si esce all'apertura, peggio dello stop.
    Se mancano le ultime barre prima dell'uscita forzata (al massimo BUCO_MAX_MIN minuti: succede nelle mezze
    sedute) si esce al primo prezzo disponibile dopo, come farebbe un ordine a mercato. Non si usa l'ultimo
    prezzo noto, perche' a quell'ora era gia' vecchio.
    Restituisce (esito, prezzo, ora_uscita) oppure None senza dati."""
    h, m = [int(x) for x in inizio_barra_ingresso.split(":")]
    t_ing = datetime.time(h, m)
    h, m = [int(x) for x in flat_by.split(":")]
    t_flat = datetime.time(h, m)
    seq = []
    for b in barre:
        et = E.to_eastern(E.utc_of(b["t"]))
        if et.date() == giorno:
            seq.append((et, b))
    seq.sort(key=lambda x: x[0])
    dopo = [(et, b) for et, b in seq if t_ing < et.time() < t_flat]
    if not dopo:
        return None
    cinque = datetime.timedelta(minutes=5)
    for et, b in dopo:
        if b["o"] <= stop:
            return ("stop", b["o"], et + cinque)
        if b["l"] <= stop:
            return ("stop", stop, et + cinque)
        if b["h"] >= target:
            return ("obiettivo", target, et + cinque)
    et, b = dopo[-1]
    fine = et + cinque
    if fine.time() >= t_flat:
        return ("chiusura", b["c"], fine)
    buco = datetime.timedelta(minutes=BUCO_MAX_MIN)
    uscita = datetime.datetime.combine(giorno, t_flat)
    ora = lambda x: datetime.datetime.combine(giorno, x.time())
    poi = [(x, y) for x, y in seq if x.time() >= t_flat]
    if poi and uscita - ora(fine) <= buco and ora(poi[0][0]) - uscita <= buco:
        x, y = poi[0]
        if y["o"] <= stop:
            return ("stop", y["o"], x)
        if y["o"] >= target:
            return ("obiettivo", target, x)
        return ("chiusura", y["o"], x)
    return ("incompleto", b["c"], fine)


# ---------------------------------------------------------------- una seduta

def elabora_giorno(E, cfg, d, fonte, log, scrivi_grafici=True):
    ds = d.isoformat()
    sim = cfg["simulazione"]
    regole = cfg["regole"]
    ris = {"data": ds, "stato": "ok", "grafici": 0, "scattati": 0, "operazioni": [], "scartate": [],
           "problemi": [], "lista_in_ritardo": False, "segnali": []}
    lista = leggi_json(os.path.join(DATI, "liste", ds + ".json"))
    if not lista:
        ris["stato"] = "senza_lista"
        log("%s: nessuna lista preparata la sera prima, seduta non valutata" % ds)
        return ris
    ris["lista_in_ritardo"] = bool(lista.get("in_ritardo"))
    attesa = sessione_precedente(E, d).isoformat()
    if (lista.get("dati_fino_a") or attesa)[:10] < attesa:
        ris["problemi"].append("lista basata sulla chiusura del %s invece che del %s (Yahoo in ritardo): "
                               "conta lo stesso, non c'e' stato nessuno sguardo in avanti" % (lista["dati_fino_a"][:10], attesa))
    simboli = list(lista.get("simboli", []))[: int(sim["max_titoli_lista"])]
    if not simboli:
        ris["stato"] = "lista_vuota"
        return ris

    lavoro = tempfile.mkdtemp(prefix="tradenode-")
    try:
        os.makedirs(os.path.join(lavoro, "trader", "state"))
        os.makedirs(os.path.join(lavoro, "grafici"))
        scrivi_json(os.path.join(lavoro, "trader", "config.json"), regole)

        testi = {}
        for s in simboli:
            try:
                t = fonte.grafico(s)
            except Exception as e:  # rete, Yahoo, simbolo sconosciuto
                ris["problemi"].append("%s: %s" % (s, prima_riga(str(e))))
                continue
            scrivi_testo(os.path.join(lavoro, "grafici", s + ".json"), t)
            testi[s] = t
        if not testi:
            raise RuntimeError("nessun grafico scaricato. Primo errore: %s" % ris["problemi"][-1])
        # troppi download falliti = giornata degradata: meglio non registrarla e riprovare piu' tardi
        if len(testi) < 0.8 * len(simboli):
            raise RuntimeError("troppi grafici non scaricati (%d su %d). Primo errore: %s. Riprovo alla prossima esecuzione"
                               % (len(simboli) - len(testi), len(simboli), ris["problemi"][-1]))
        ok, tot, limite = verifica_dati_seduta(E, testi, d)
        if ok < 0.7 * tot:
            raise RuntimeError("dati della seduta %s ancora incompleti: solo %d grafici su %d arrivano almeno fino alle %s. "
                               "Riprovo alla prossima esecuzione" % (ds, ok, tot, limite.strftime("%H:%M")))
        ris["grafici"] = len(testi)

        # 1) chi ha dato il segnale di entrata, e a che ora (rigioco la seduta: --now alle 15:30)
        scattati = []
        for s in testi:
            rc, out, err = esegui(lavoro, "trader-entry", "entry.py",
                                  ["check", s, "--now", "%s 15:30" % ds, "--offline", "grafici", "--json"])
            doc = json_da(out)
            if not doc:
                ris["problemi"].append("%s: entrata: %s" % (s, prima_riga(err, out)))
                continue
            if doc.get("status") == "triggered":
                scattati.append((doc["trigger"]["close_time"], s, doc))
        # a pari ora si segue l'ordine della lista (i titoli piu' scambiati per primi), non l'alfabeto (v1.1)
        ordine = {s: i for i, s in enumerate(simboli)}
        scattati.sort(key=lambda x: (x[0], ordine.get(x[1], 9999)))
        ris["scattati"] = len(scattati)

        # 2) uno alla volta, in ordine di ora: uscita, dimensione, rischio, esito simulato
        eseguite = []      # operazioni passate dal rischio, per contare capitale e limiti del giorno
        registro = []      # copia del registro "ordini piazzati oggi" che il modulo rischio legge
        for ora, s, doc in scattati:
            adesso = "%s %s" % (ds, ora)
            for f in ("entry.json", "plan.json", "orders.json"):
                p = os.path.join(lavoro, "trader", f)
                if os.path.exists(p):
                    os.remove(p)
            esegui(lavoro, "trader-entry", "entry.py",
                   ["check", s, "--now", adesso, "--offline", "grafici", "--write", "trader/entry.json", "--json"])
            rc, out, err = esegui(lavoro, "trader-exit", "exit.py",
                                  ["plan", "--write", "--now", adesso, "--stop", sim["stop"],
                                   "--target", sim["target"], "--json"])
            piano = leggi_json(os.path.join(lavoro, "trader", "plan.json"))
            if rc != 0 or not piano:
                ris["scartate"].append({"titolo": s, "ora": ora, "fase": "uscita", "motivo": motivo(out, err)})
                seg = nuovo_segnale(ds, s, ora, None, None, sim, ris["lista_in_ritardo"])
                seg["motivo"] = "uscita: " + motivo(out, err)
                ris["segnali"].append(seg)
                continue
            barre = E.parse_chart(testi[s], s)["bars"]
            esito = simula_uscita(E, barre, d, doc["trigger"]["bar_start"], piano["stop"], piano["target"],
                                  piano["flat_by"])
            seg = nuovo_segnale(ds, s, ora, piano, esito, sim, ris["lista_in_ritardo"])
            if esito and esito[0] != "incompleto":
                seg.update(varianti_segnale(E, barre, d, doc, piano, sim))
            ris["segnali"].append(seg)

            # capitale libero a quest'ora: budget meno le posizioni ancora aperte
            aperte = [e for e in eseguite if e["fine"] > doc_dt(ds, ora)]
            cash = float(regole["budget"]) - sum(e["quantita"] * e["ingresso"] for e in aperte)
            scrivi_json(os.path.join(lavoro, "trader", "portfolio.json"), {
                "cash": round(cash, 2),
                "positions": [{"ticker": e["titolo"], "shares": e["quantita"],
                               "lots": [{"shares": e["quantita"], "cost": round(e["quantita"] * e["ingresso"], 2)}]}
                              for e in aperte]})
            scrivi_json(os.path.join(lavoro, "trader", "state", "broker.json"), {"orders": registro})

            rc, out, err = esegui(lavoro, "trader-budget", "size.py", ["--write", "--now", adesso, "--json"])
            dim = json_da(out)
            ordine_doc = leggi_json(os.path.join(lavoro, "trader", "orders.json"))
            if rc != 0 or not dim or not ordine_doc:
                ris["scartate"].append({"titolo": s, "ora": ora, "fase": "dimensione", "motivo": motivo(out, err)})
                seg["motivo"] = "dimensione: " + motivo(out, err)
                continue
            rc, out, err = esegui(lavoro, "trader-risk", "check.py", ["--now", adesso, "--json", "--no-write"])
            rischio = json_da(out)
            if not rischio or not rischio.get("results"):
                ris["problemi"].append("%s: rischio: %s" % (s, prima_riga(err, out)))
                continue
            r0 = rischio["results"][0]
            if r0.get("verdict") != "PASS":
                ris["scartate"].append({"titolo": s, "ora": ora, "fase": "rischio",
                                        "motivo": "; ".join(r0.get("reasons") or ["BLOCK"])})
                seg["motivo"] = "rischio: " + "; ".join(r0.get("reasons") or ["BLOCK"])
                continue

            # passata: la "piazzo" solo sul registro simulato (nessun broker, nessun ordine vero)
            qty = int(r0["amount"].split()[0])
            perdita_max = float(r0["max_loss"])
            registro.append({"at": "%sT%s:00" % (ds, ora), "date": ds, "status": "placed", "symbol": s,
                             "side": "buy", "kind": "entry", "qty": qty, "max_loss": perdita_max,
                             "stop": piano["stop"], "source": "paper-sim"})

            seg["eseguita"] = "si"
            if esito is None:
                ris["problemi"].append("%s: nessuna barra dopo l'ingresso, operazione non valutata" % s)
                continue
            tipo, prezzo_uscita, fine = esito
            ingresso = float(piano["entry"])
            rischio_az = float(piano["risk_per_share"])
            lordo = (prezzo_uscita - ingresso) * qty
            costi = float(sim["costo_per_azione_usd"]) * qty
            netto = lordo - costi
            eseguite.append({"titolo": s, "quantita": qty, "ingresso": ingresso, "fine": fine})

            tm = {}
            rc, out, err = esegui(lavoro, "trader-timemachine", "timemachine.py",
                                  ["run", "--offline", "grafici/%s.json" % s, "--until", piano["flat_by"],
                                   "--now", adesso, "--json"])
            tmdoc = json_da(out)
            if tmdoc and "mc" in tmdoc:
                tm = {"mc": tmdoc.get("mc") or {}, "storia": tmdoc.get("history") or {},
                      "giudizio": tmdoc.get("verdict") or ""}
            nota = "" if tm else "Time Machine non disponibile: %s" % prima_riga(err, out)
            if tipo == "incompleto":
                nota = (nota + " Dati incompleti dopo l'ingresso: operazione esclusa dalle statistiche.").strip()
            ris["operazioni"].append({
                "data": ds, "versione_regole": cfg["versione_regole"], "titolo": s, "setup": piano.get("setup"),
                "ora_ingresso": ora, "ingresso": ingresso, "stop": piano["stop"], "obiettivo": piano["target"],
                "quantita": qty, "rischio_per_azione": rischio_az, "perdita_max_usd": perdita_max,
                "ora_uscita": fine.strftime("%H:%M"), "prezzo_uscita": round(prezzo_uscita, 2), "esito": tipo,
                "lordo_usd": round(lordo, 2), "costi_usd": round(costi, 2), "netto_usd": round(netto, 2),
                "R_lordo": round((prezzo_uscita - ingresso) / rischio_az, 3),
                "R_netto": round(netto / (qty * rischio_az), 3),
                "tm_p_obiettivo": tm.get("mc", {}).get("p_target", ""),
                "tm_p_stop": tm.get("mc", {}).get("p_stop", ""),
                "tm_p_nessuno": tm.get("mc", {}).get("p_neither", ""),
                "tm_storia_sedute": tm.get("storia", {}).get("sessions", ""),
                "tm_storia_scattate": tm.get("storia", {}).get("triggered", ""),
                "tm_storia_obiettivo": tm.get("storia", {}).get("target", ""),
                "tm_storia_stop": tm.get("storia", {}).get("stop", ""),
                "tm_giudizio": tm.get("giudizio", ""),
                "lista_in_ritardo": "si" if ris["lista_in_ritardo"] else "no", "nota": nota,
            })
            # grafico salvato solo per le operazioni (si puo' ricontrollare dopo)
            if scrivi_grafici:
                os.makedirs(os.path.join(DATI, "grafici", ds), exist_ok=True)
                with gzip.open(os.path.join(DATI, "grafici", ds, s + ".json.gz"), "wt", encoding="utf-8") as g:
                    g.write(testi[s])
        return ris
    finally:
        shutil.rmtree(lavoro, ignore_errors=True)


def nuovo_segnale(ds, s, ora, piano, esito, sim, in_ritardo):
    """Una riga per ogni segnale di entrata, eseguito o no. Il risultato in R non dipende dalla dimensione
    della posizione, quindi si puo' misurare anche per i segnali che il bot non prende (poco capitale, limiti)."""
    seg = {"data": ds, "titolo": s, "ora_ingresso": ora, "ingresso": "", "stop": "", "obiettivo": "",
           "rischio_per_azione": "", "ora_uscita": "", "prezzo_uscita": "", "esito": "non_simulabile", "R_lordo": "",
           "R_netto": "", "eseguita": "no", "motivo": "", "lista_in_ritardo": "si" if in_ritardo else "no",
           "R_t1": "", "R_t15": "", "R_t3": "", "R_f14": ""}
    if piano:
        ingresso, rischio_az = float(piano["entry"]), float(piano["risk_per_share"])
        seg.update(ingresso=ingresso, stop=piano["stop"], obiettivo=piano["target"], rischio_per_azione=rischio_az)
        if esito:
            tipo, prezzo, fine = esito
            seg.update(ora_uscita=fine.strftime("%H:%M"), prezzo_uscita=round(prezzo, 2), esito=tipo,
                       R_lordo=round((prezzo - ingresso) / rischio_az, 3),
                       R_netto=round((prezzo - ingresso - float(sim["costo_per_azione_usd"])) / rischio_az, 3))
    return seg


def varianti_segnale(E, barre, d, doc, piano, sim):
    """Stesso segnale, stesso ingresso, stesso stop, ma obiettivo o ora di uscita diversi (solo misura)."""
    ingresso, stop, rischio = float(piano["entry"]), float(piano["stop"]), float(piano["risk_per_share"])
    costo = float(sim["costo_per_azione_usd"])
    def r_netto(es):
        if not es or es[0] == "incompleto":
            return ""
        return round((es[1] - ingresso - costo) / rischio, 3)
    out = {}
    for nome, k in (("R_t1", 1.0), ("R_t15", 1.5), ("R_t3", 3.0)):
        out[nome] = r_netto(simula_uscita(E, barre, d, doc["trigger"]["bar_start"], stop, ingresso + k * rischio,
                                          piano["flat_by"]))
    flat14 = min(piano["flat_by"], "14:00")            # stringhe HH:MM: il confronto e' corretto
    out["R_f14"] = r_netto(simula_uscita(E, barre, d, doc["trigger"]["bar_start"], stop, float(piano["target"]), flat14))
    return out


def verifica_dati_seduta(E, testi, d, soglia_min=20):
    """Quanti grafici arrivano fino a fine seduta (meno 20 minuti). Protegge dal registrare una giornata
    mentre Yahoo non ha ancora pubblicato tutte le barre. Nelle mezze giornate Yahoo salta a volte le ultime
    barre di alcuni titoli: per questo il controllo e' sull'insieme e non sul singolo grafico."""
    sess = E.session(d)
    limite = (datetime.datetime.combine(d, sess[1]) - datetime.timedelta(minutes=soglia_min)).time()
    ok = 0
    for sym, t in testi.items():
        try:
            barre = E.parse_chart(t, sym)["bars"]
        except Exception:
            continue
        orari = [et for et in (E.to_eastern(E.utc_of(b["t"])) for b in barre) if et.date() == d and et.time() < sess[1]]
        if orari and max(orari).time() >= limite:
            ok += 1
    return ok, len(testi), limite


def doc_dt(ds, ora):
    h, m = [int(x) for x in ora.split(":")]
    d = datetime.date.fromisoformat(ds)
    return datetime.datetime.combine(d, datetime.time(h, m))


# ---------------------------------------------------------------- diario

def leggi_csv(percorso):
    if not os.path.exists(percorso):
        return []
    with open(percorso, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def scrivi_csv(percorso, colonne, righe):
    os.makedirs(os.path.dirname(percorso), exist_ok=True)
    with open(percorso, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=colonne, extrasaction="ignore")
        w.writeheader()
        for r in righe:
            w.writerow(r)


def salva_segnali(ris):
    """Sostituisce le righe della stessa data: rilanciare un giorno non crea doppioni."""
    p = os.path.join(DATI, "diario", "segnali.csv")
    righe = [r for r in leggi_csv(p) if r["data"] != ris["data"]] + ris.get("segnali", [])
    righe.sort(key=lambda r: (r["data"], r["ora_ingresso"], r["titolo"]))
    scrivi_csv(p, COLONNE_SEGNALI, righe)


def salva_diario(ris):
    """Sostituisce le righe della stessa data: rilanciare un giorno non crea doppioni."""
    p = os.path.join(DATI, "diario", "operazioni.csv")
    righe = [r for r in leggi_csv(p) if r["data"] != ris["data"]] + ris["operazioni"]
    righe.sort(key=lambda r: (r["data"], r["ora_ingresso"], r["titolo"]))
    scrivi_csv(p, COLONNE_OPERAZIONI, righe)
    valide = [o for o in ris["operazioni"] if o["esito"] != "incompleto"]
    giorno = {"data": ris["data"], "stato": ris["stato"], "grafici": ris["grafici"], "scattati": ris["scattati"],
              "operazioni": len(ris["operazioni"]), "scartate": len(ris["scartate"]),
              "netto_usd": round(sum(float(o["netto_usd"]) for o in valide), 2),
              "R_netto": round(sum(float(o["R_netto"]) for o in valide), 3),
              "lista_in_ritardo": "si" if ris["lista_in_ritardo"] else "no",
              "problemi": " | ".join(ris["problemi"])[:500]}
    pg = os.path.join(DATI, "diario", "giornate.csv")
    gs = [g for g in leggi_csv(pg) if g["data"] != ris["data"]] + [giorno]
    gs.sort(key=lambda g: g["data"])
    scrivi_csv(pg, COLONNE_GIORNATE, gs)


# ---------------------------------------------------------------- statistiche

def wilson(k, n, z=1.96):
    if n == 0:
        return (0.0, 0.0)
    p = k / n
    den = 1 + z * z / n
    c = (p + z * z / (2 * n)) / den
    m = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return (max(0.0, c - m), min(1.0, c + m))


def statistiche(righe, soglia_taglia=500):
    complete = [r for r in righe if r["esito"] in ("stop", "obiettivo", "chiusura")]
    valide = [r for r in complete if r.get("lista_in_ritardo") != "si"]   # v1.1: lista in ritardo = non conta
    n = len(valide)
    st = {"n": n, "incomplete": len(righe) - len(complete), "escluse_ritardo": len(complete) - n}
    if n == 0:
        return st
    vinte = sum(1 for r in valide if float(r["netto_usd"]) > 0)
    st["vinte"] = vinte
    st["perc_vinte"] = vinte / n
    st["intervallo"] = wilson(vinte, n)
    st["R_medio"] = sum(float(r["R_netto"]) for r in valide) / n
    st["R_totale"] = sum(float(r["R_netto"]) for r in valide)
    st["netto_totale"] = sum(float(r["netto_usd"]) for r in valide)
    cum = picco = dd = 0.0
    for r in sorted(valide, key=lambda r: (r["data"], r["ora_uscita"])):
        cum += float(r["netto_usd"])
        picco = max(picco, cum)
        dd = max(dd, picco - cum)
    st["drawdown_usd"] = dd
    prima = datetime.date.fromisoformat(min(r["data"] for r in valide))
    ultima = datetime.date.fromisoformat(max(r["data"] for r in valide))
    st["prima"], st["ultima"] = prima, ultima
    st["settimane"] = ((ultima - prima).days + 1) / 7.0
    st["esiti"] = {k: sum(1 for r in valide if r["esito"] == k) for k in ("stop", "obiettivo", "chiusura")}
    grandi = [float(r["R_netto"]) for r in valide if int(r["quantita"]) * float(r["ingresso"]) >= soglia_taglia]
    piccole = [float(r["R_netto"]) for r in valide if int(r["quantita"]) * float(r["ingresso"]) < soglia_taglia]
    st["taglia"] = {"soglia": soglia_taglia, "grandi": (len(grandi), sum(grandi) / len(grandi) if grandi else None),
                    "piccole": (len(piccole), sum(piccole) / len(piccole) if piccole else None)}
    return st


def blocco_statistiche(st, cfg, titolo):
    if st["n"] == 0:
        extra = ""
        if st.get("escluse_ritardo"):
            extra = "Escluse dal conteggio ufficiale (lista in ritardo): %d operazioni.\n" % st["escluse_ritardo"]
        return "%s\nNessuna operazione valutata finora.\n%s" % (titolo, extra)
    c = cfg["criteri"]
    dd_max = float(cfg["regole"]["budget"]) * float(c["drawdown_max_pct"]) / 100
    lo, hi = st["intervallo"]
    righe = [titolo,
             "- Operazioni valutate: %d (obiettivo %d)" % (st["n"], c["operazioni_minime"]),
             "- Settimane di prova: %s (obiettivo %d)" % (it(st["settimane"], 1), c["settimane_minime"]),
             "- Vinte: %d su %d (%s%%), intervallo al 95%% circa %s%%-%s%%: con pochi dati e' molto largo" % (
                 st["vinte"], st["n"], it(st["perc_vinte"] * 100, 0), it(lo * 100, 0), it(hi * 100, 0)),
             "- Esiti: %d stop, %d obiettivo, %d chiusura forzata" % (
                 st["esiti"]["stop"], st["esiti"]["obiettivo"], st["esiti"]["chiusura"]),
             "- R medio per operazione, dopo i costi: %s" % it(st["R_medio"], 2),
             "- Risultato netto simulato: %s (R totale %s)" % (usd(st["netto_totale"]), it(st["R_totale"], 1)),
             "- Drawdown massimo: %s $ (limite %s $)" % (it(st["drawdown_usd"], 2), it(dd_max, 0))]
    tg = st.get("taglia")
    if tg and tg["grandi"][0] and tg["piccole"][0]:
        righe.append("- Per taglia (soglia %d $ di controvalore): %d grandi con R medio %s, %d piccole con R medio %s "
                     "(poche operazioni: solo un'indicazione)" % (
                         tg["soglia"], tg["grandi"][0], it(tg["grandi"][1], 2), tg["piccole"][0], it(tg["piccole"][1], 2)))
    if st.get("escluse_ritardo"):
        righe.append("- Escluse dal conteggio ufficiale (lista in ritardo): %d operazioni" % st["escluse_ritardo"])
    return "\n".join(righe) + "\n"


# ---------------------------------------------------------------- rapporti

def tabella_operazioni(ops):
    if not ops:
        return "Nessuna operazione simulata.\n"
    r = ["| Titolo | Ingresso | Prezzo | Stop | Obiettivo | Azioni | Uscita | Esito | Netto | R |",
         "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |"]
    for o in ops:
        r.append("| %s | %s | %s | %s | %s | %s | %s %s | %s | %s | %s |" % (
            o["titolo"], o["ora_ingresso"], it(o["ingresso"]), it(o["stop"]), it(o["obiettivo"]), o["quantita"],
            o["ora_uscita"], it(o["prezzo_uscita"]), o["esito"], usd(o["netto_usd"]), it(o["R_netto"], 2)))
    return "\n".join(r) + "\n"


def rapporto_giornaliero(ris, cfg, tutte):
    ds = ris["data"]
    valide = [o for o in ris["operazioni"] if o["esito"] != "incompleto"]
    netto = sum(float(o["netto_usd"]) for o in valide)
    t = ["# TradeNode - seduta del %s (paper trading)" % ds, "",
         "Soldi finti, dati veri. Regole versione %s. Non e' consulenza finanziaria." % cfg["versione_regole"], ""]
    if ris["stato"] == "senza_lista":
        t += ["**Seduta non valutata**: la lista dei titoli non era stata preparata la sera prima. "
              "Non rigioco la giornata senza lista, per non barare.", ""]
    elif ris["stato"] == "lista_vuota":
        t += ["**Nessun titolo in lista per questa seduta.**", ""]
    else:
        t += ["**Riepilogo**: %d grafici letti, %d segnali di entrata, %d operazioni simulate, %d scartate. "
              "Risultato netto: %s." % (ris["grafici"], ris["scattati"], len(ris["operazioni"]),
                                        len(ris["scartate"]), usd(netto)), ""]
        if ris["lista_in_ritardo"]:
            t += ["Attenzione: la lista di questa seduta e' stata preparata in ritardo (dopo l'apertura). "
                  "Usa solo dati fino alla chiusura precedente, ma la prova di non aver sbirciato e' piu' debole.", ""]
        t += ["## Operazioni simulate", "", tabella_operazioni(ris["operazioni"])]
        for o in ris["operazioni"]:
            if o["tm_p_obiettivo"] != "":
                t.append("- %s: la Time Machine dava %s%% di arrivare all'obiettivo e %s%% di toccare lo stop "
                         "(su %s sedute reali: scattata %s volte, obiettivo %s, stop %s)." % (
                             o["titolo"], it(float(o["tm_p_obiettivo"]) * 100, 0),
                             it(float(o["tm_p_stop"]) * 100, 0), o["tm_storia_sedute"], o["tm_storia_scattate"],
                             o["tm_storia_obiettivo"], o["tm_storia_stop"]))
            if o["nota"]:
                t.append("- %s: %s" % (o["titolo"], o["nota"]))
        if ris["operazioni"]:
            t.append("")
        if ris["scartate"]:
            t += ["## Segnali scartati", ""]
            for s in ris["scartate"]:
                t.append("- %s (%s, fase %s): %s" % (s["titolo"], s["ora"], s["fase"], s["motivo"]))
            t.append("")
    if ris["problemi"]:
        t += ["## Problemi con i dati", ""] + ["- " + p for p in ris["problemi"]] + [""]
    pm = ris.get("premarket")
    if pm:
        t += ["## Dati pre-apertura (raccolta per lo studio)", "", riga_premarket(pm), ""]
    t += [blocco_statistiche(statistiche(tutte), cfg, "## Dall'inizio"), confronto_indice(tutte, cfg, ds), ""]
    return "\n".join(t)


def rapporto_settimanale(d, cfg):
    anno, sett, _ = d.isocalendar()
    tutte = leggi_csv(os.path.join(DATI, "diario", "operazioni.csv"))
    gs = leggi_csv(os.path.join(DATI, "diario", "giornate.csv"))
    della = [r for r in tutte if datetime.date.fromisoformat(r["data"]).isocalendar()[:2] == (anno, sett)]
    giorni = [g for g in gs if datetime.date.fromisoformat(g["data"]).isocalendar()[:2] == (anno, sett)]
    st_sett = statistiche(della)
    t = ["# TradeNode - settimana %d-W%02d (paper trading)" % (anno, sett), "",
         "Rapporto da incollare nella chat del progetto per la revisione settimanale. Soldi finti, dati veri.", "",
         "## Giorno per giorno", "", "| Data | Stato | Segnali | Operazioni | Netto | R |", "| --- | --- | --- | --- | --- | --- |"]
    for g in giorni:
        stato_g = g["stato"] + (" (lista in ritardo, non conta)" if g.get("lista_in_ritardo") == "si" else "")
        t.append("| %s | %s | %s | %s | %s | %s |" % (g["data"], stato_g, g["scattati"], g["operazioni"],
                                                     usd(g["netto_usd"]), it(g["R_netto"], 2)))
    t += ["", "## Operazioni della settimana", "", tabella_operazioni(della),
          blocco_statistiche(st_sett, cfg, "## Numeri della settimana"),
          blocco_statistiche(statistiche(tutte), cfg, "## Numeri dall'inizio"),
          confronto_indice(tutte, cfg, max([g["data"] for g in giorni] or [d.isoformat()])), ""]
    cal = [r for r in tutte if r["esito"] in ("stop", "obiettivo", "chiusura") and r["tm_p_obiettivo"] != ""
           and r.get("lista_in_ritardo") != "si"]
    t.append("## La Time Machine ci azzecca?")
    if len(cal) < 10:
        t.append("Servono almeno 10 operazioni con previsione: finora %d." % len(cal))
    else:
        pt = sum(float(r["tm_p_obiettivo"]) for r in cal) / len(cal)
        ps = sum(float(r["tm_p_stop"]) for r in cal) / len(cal)
        ot = sum(1 for r in cal if r["esito"] == "obiettivo") / len(cal)
        os_ = sum(1 for r in cal if r["esito"] == "stop") / len(cal)
        rho = correlazione_rango([float(r["tm_p_obiettivo"]) for r in cal], [float(r["R_netto"]) for r in cal])
        t += ["- Obiettivo raggiunto: previsto in media %s%%, avvenuto nel %s%% dei casi." % (it(pt * 100, 0), it(ot * 100, 0)),
              "- Stop toccato: previsto in media %s%%, avvenuto nel %s%% dei casi." % (it(ps * 100, 0), it(os_ * 100, 0)),
              "- Correlazione tra la previsione e il risultato: %s (su %d operazioni; vicino a zero = la previsione non "
              "distingue i casi buoni dai cattivi)." % (it(rho, 2), len(cal))]
    t += ["", analisi_segnali(), "", analisi_varianti(), "", analisi_premarket(), ""]
    senza = [g["data"] for g in giorni if g["stato"] != "ok"]
    if senza:
        t += ["## Sedute non valutate", "", ", ".join(senza), ""]
    prob = [(g["data"], g["problemi"]) for g in giorni if g["problemi"]]
    if prob:
        t += ["## Problemi con i dati", ""] + ["- %s: %s" % p for p in prob] + [""]
    return "\n".join(t), "%d-W%02d" % (anno, sett)


# ---------------------------------------------------------------- pre-apertura (studio, non regola)

def osservazioni_da_grafico(E, testo, sym):
    """Dal grafico a 5 minuti con pre-apertura: una riga per seduta completa, con le misure di PRIMA
    dell'apertura e quello che e' successo dopo. Qui non c'e' nessuna regola di trading: solo misure."""
    barre = E.parse_chart(testo, sym)["bars"]
    per_giorno = {}
    for b in barre:
        et = E.to_eastern(E.utc_of(b["t"]))
        per_giorno.setdefault(et.date(), []).append((et, b))
    t_pre, t_ap, t_ch = datetime.time(4, 0), datetime.time(9, 30), datetime.time(16, 0)
    righe = []
    chiusura_prec = None
    for g in sorted(per_giorno):
        seq = sorted(per_giorno[g], key=lambda x: x[0])
        reg = [(et, b) for et, b in seq if t_ap <= et.time() < t_ch]
        pre = [(et, b) for et, b in seq if t_pre <= et.time() < t_ap]
        if not reg:
            continue
        prec = chiusura_prec
        chiusura_prec = reg[-1][1]["c"]          # vale anche per il giorno dopo (mezze giornate comprese)
        if prec is None or len(reg) < 70:        # seduta intera = 78 barre; sotto 70 la salto
            continue
        per_ora = {et.time(): b for et, b in reg}
        b0945, b1550 = per_ora.get(datetime.time(9, 45)), per_ora.get(datetime.time(15, 50))
        if not b0945 or not b1550:
            continue
        p0950, p1555 = b0945["c"], b1550["c"]    # prezzo alle 09:50 (primo ingresso possibile) e alle 15:55
        dopo = [b for et, b in reg if datetime.time(9, 50) <= et.time() < datetime.time(15, 55)]
        riga = {"data": g.isoformat(), "titolo": sym, "chiusura_prec": round(prec, 4),
                "apertura": round(reg[0][1]["o"], 4),
                "gap_pct": round((reg[0][1]["o"] - prec) / prec * 100, 3),
                "pm_barre": len(pre), "pm_volume": sum(b["v"] for _, b in pre),
                "pm_rend_pct": round((pre[-1][1]["c"] - prec) / prec * 100, 3) if pre else "",
                "pm_range_pct": round((max(b["h"] for _, b in pre) - min(b["l"] for _, b in pre)) / prec * 100, 3)
                if pre else "",
                "p0950": round(p0950, 4), "p1555": round(p1555, 4),
                "rend_pct": round((p1555 - p0950) / p0950 * 100, 3),
                "max_su_pct": round((max(b["h"] for b in dopo) - p0950) / p0950 * 100, 3),
                "max_giu_pct": round((min(b["l"] for b in dopo) - p0950) / p0950 * 100, 3),
                "dati_scarsi": "si" if len(pre) < 3 else "no"}
        righe.append(riga)
    return righe


def raccogli_premarket(E, simboli, simboli_live, fonte, giorno):
    """Aggiunge le osservazioni mancanti (nessun doppione). Le righe del giorno elaborato per i titoli che erano
    in lista sono 'live'; tutte le altre sono 'storico' (titoli scelti oggi, giorni passati: scelta col senno di poi)."""
    p = os.path.join(DATI, "premarket", "osservazioni.csv")
    esistenti = leggi_csv(p)
    chiavi = {(r["data"], r["titolo"]) for r in esistenti}
    nuove, problemi = [], []
    for s in simboli:
        try:
            righe = osservazioni_da_grafico(E, fonte.grafico_prepost(s), s)
        except Exception as e:
            problemi.append("%s: %s" % (s, prima_riga(str(e))))
            continue
        for r in righe:
            if (r["data"], s) in chiavi:
                continue
            r["fonte"] = "live" if (r["data"] == giorno.isoformat() and s in simboli_live) else "storico"
            nuove.append(r)
            chiavi.add((r["data"], s))
    if nuove:
        tutte = esistenti + nuove
        tutte.sort(key=lambda r: (r["data"], r["titolo"]))
        scrivi_csv(p, COLONNE_PREMARKET, tutte)
    return {"nuove": len(nuove), "totale": len(esistenti) + len(nuove), "problemi": problemi,
            "scarsi": sum(1 for r in nuove if r["dati_scarsi"] == "si")}


def riga_premarket(pm):
    if pm.get("errore"):
        return "Raccolta non riuscita: %s. Il resto del ciclo non ne risente." % pm["errore"]
    t = "Nuove osservazioni: %d (totale %d), di cui %d con pochi dati prima dell'apertura." % (
        pm["nuove"], pm["totale"], pm["scarsi"])
    if pm["problemi"]:
        t += " Problemi su %d titoli, primo: %s." % (len(pm["problemi"]), pm["problemi"][0])
    return t


def tabella_gruppi(righe, chiave, ordine):
    def riga(nome, rs):
        n = len(rs)
        if n < 30:
            return "| %s | %d | troppo pochi dati (servono almeno 30) | | | |" % (nome, n)
        su = sum(1 for r in rs if float(r["rend_pct"]) > 0)
        lo, hi = wilson(su, n)
        mm = lambda k: sum(float(r[k]) for r in rs) / n
        return "| %s | %d | %s%% (%s-%s%%) | %s%% | %s%% | %s%% |" % (
            nome, n, it(su / n * 100, 0), it(lo * 100, 0), it(hi * 100, 0), it(mm("rend_pct"), 2),
            it(mm("max_su_pct"), 2), it(mm("max_giu_pct"), 2))
    out = ["| Gruppo | Sedute | In rialzo dalle 09:50 alle 15:55 | Rendimento medio | Massimo medio in su | Massimo medio in giu |",
           "| --- | --- | --- | --- | --- | --- |", riga("TUTTE (riferimento)", righe)]
    for nome in ordine:
        out.append(riga(nome, [r for r in righe if chiave(r) == nome]))
    return "\n".join(out) + "\n"


def correlazione_rango(x, y):
    def rango(v):
        ordine = sorted(range(len(v)), key=lambda i: v[i])
        r = [0.0] * len(v)
        i = 0
        while i < len(ordine):                    # a parita' di valore, rango medio
            j = i
            while j + 1 < len(ordine) and v[ordine[j + 1]] == v[ordine[i]]:
                j += 1
            for k in range(i, j + 1):
                r[ordine[k]] = (i + j) / 2.0
            i = j + 1
        return r
    a, b = rango(x), rango(y)
    ma, mb = sum(a) / len(a), sum(b) / len(b)
    den = math.sqrt(sum((p - ma) ** 2 for p in a) * sum((q - mb) ** 2 for q in b))
    return sum((p - ma) * (q - mb) for p, q in zip(a, b)) / den if den else 0.0


def analisi_segnali():
    righe = [r for r in leggi_csv(os.path.join(DATI, "diario", "segnali.csv"))
             if r["esito"] in ("stop", "obiettivo", "chiusura") and r["lista_in_ritardo"] != "si"]
    t = ["## Tutti i segnali, anche quelli non eseguiti (per imparare piu' in fretta)", ""]
    if not righe:
        return "\n".join(t + ["Ancora nessun segnale registrato.", ""])
    ese = [r for r in righe if r["eseguita"] == "si"]
    non = [r for r in righe if r["eseguita"] != "si"]
    def blocco(rs):
        if not rs:
            return "nessuno"
        R = [float(r["R_netto"]) for r in rs]
        se = statistics.stdev(R) / math.sqrt(len(R)) if len(R) > 1 else 0.0
        return "%d segnali, R medio %s (errore %s)" % (len(rs), it(statistics.mean(R), 2), it(se, 2))
    giorni = collections.defaultdict(list)
    for r in righe:
        giorni[r["data"]].append(float(r["R_netto"]))
    medie = [statistics.mean(v) for v in giorni.values()]
    se_g = statistics.stdev(medie) / math.sqrt(len(medie)) if len(medie) > 1 else 0.0
    n = len(righe)
    es = {k: sum(1 for r in righe if r["esito"] == k) for k in ("stop", "obiettivo", "chiusura")}
    t += ["Ogni segnale di entrata viene simulato fino a fine giornata, anche quando il bot non lo prende per mancanza di "
          "capitale o per il limite di operazioni. Il risultato in R non dipende dalla dimensione della posizione. "
          "Non cambia nessuna decisione del bot: serve a misurare il segnale con piu' casi.", "",
          "- Tutti: %s" % blocco(righe), "- Eseguiti: %s" % blocco(ese), "- Non eseguiti: %s" % blocco(non),
          "- Esiti di tutti: %s%% stop, %s%% obiettivo, %s%% chiusura forzata" % (
              it(es["stop"] / n * 100, 0), it(es["obiettivo"] / n * 100, 0), it(es["chiusura"] / n * 100, 0)),
          "- Giorno per giorno (il dato piu' onesto, perche' i segnali dello stesso giorno si muovono insieme): "
          "R medio %s (errore %s) su %d giorni, di cui %d positivi" % (
              it(statistics.mean(medie), 2), it(se_g, 2), len(medie), sum(1 for m in medie if m > 0)), ""]
    return "\n".join(t)


def _per_giorno(righe, colonna):
    g = collections.defaultdict(list)
    for r in righe:
        v = r.get(colonna, "")
        if v not in ("", None):
            g[r["data"]].append(float(v))
    return g


def _riassunto(g):
    medie = [statistics.mean(v) for v in g.values()]
    n = sum(len(v) for v in g.values())
    if len(medie) < 2:
        return {"giorni": len(medie), "segnali": n, "media": None, "errore": None}
    return {"giorni": len(medie), "segnali": n, "media": statistics.mean(medie),
            "errore": statistics.stdev(medie) / math.sqrt(len(medie))}


def analisi_varianti():
    tutte = [r for r in leggi_csv(os.path.join(DATI, "diario", "segnali.csv"))
             if r["esito"] in ("stop", "obiettivo", "chiusura") and r["lista_in_ritardo"] != "si"]
    t = ["## Varianti del segnale (pre-registrate, solo misura)", "",
         "Regola fissata il 19 dicembre 2026, prima di guardare i risultati delle varianti: si confrontano 5 varianti "
         "sugli stessi segnali. Le sedute fino al %s servono a scegliere (esplorazione); la variante con il R medio per "
         "giorno piu' alto viene poi verificata una sola volta sulle sedute dal %s in poi (conferma), che nessuno ha ancora "
         "visto. E' 'promettente' solo se, con almeno %d giorni di conferma, il R medio per giorno supera 1,65 volte "
         "l'errore. Cosi' non si scambia per un vantaggio il caso di aver provato tante strade." % (
             FINE_ESPLORAZIONE, INIZIO_CONFERMA, GIORNI_MINIMI), ""]
    if not any(r.get("R_t1", "") != "" for r in tutte):
        return "\n".join(t + ["Le varianti non sono ancora state calcolate: serve lanciare una volta segnali-storici.", ""])
    def righe_variante(colonna, righe):
        if colonna == "R_dopo1015":
            return _per_giorno([r for r in righe if r["ora_ingresso"] >= "10:15"], "R_netto")
        return _per_giorno(righe, colonna)
    def base_stessi(colonna, righe):
        if colonna in ("R_netto", "R_dopo1015"):      # per questi due il confronto e' la prima riga
            return None
        sub = [r for r in righe if r.get(colonna, "") != ""]
        return _riassunto(_per_giorno(sub, "R_netto"))
    def fmt(x):
        return "n/d" if x is None or x["media"] is None else "%s (±%s)" % (it(x["media"], 2), it(x["errore"], 2))
    def tabella(righe):
        out = ["| Variante | Segnali | Giorni | R medio per giorno | Base sugli stessi segnali |",
               "| --- | --- | --- | --- | --- |"]
        res = {}
        for colonna, nome in VARIANTI:
            rs = _riassunto(righe_variante(colonna, righe))
            res[colonna] = rs
            b = base_stessi(colonna, righe)
            out.append("| %s | %d | %d | %s | %s |" % (nome, rs["segnali"], rs["giorni"], fmt(rs), fmt(b) if b else "-"))
        return "\n".join(out) + "\n", res
    esp = [r for r in tutte if r["data"] <= FINE_ESPLORAZIONE]
    con = [r for r in tutte if r["data"] >= INIZIO_CONFERMA]
    tab_e, res_e = tabella(esp)
    t += ["### Esplorazione (sedute fino al %s)" % FINE_ESPLORAZIONE, "", tab_e]
    candidati = {c: v for c, v in res_e.items() if v["media"] is not None and v["giorni"] >= GIORNI_MINIMI}
    if not candidati:
        return "\n".join(t + ["Esplorazione ancora insufficiente.", ""])
    scelta = max(candidati, key=lambda c: candidati[c]["media"])
    t += ["Variante scelta con la regola fissata: **%s** (R medio per giorno %s in esplorazione)." % (
        dict(VARIANTI)[scelta], it(candidati[scelta]["media"], 2))]
    if scelta == "R_netto":
        t += ["La base batte tutte le varianti: nessuna modifica da verificare."]
    t += ["", "### Conferma (sedute dal %s)" % INIZIO_CONFERMA, ""]
    tab_c, res_c = tabella(con)
    t += [tab_c]
    v = res_c[scelta]
    if v["media"] is None or v["giorni"] < GIORNI_MINIMI:
        t += ["Esito: ancora presto (%d giorni di conferma su %d necessari)." % (v["giorni"], GIORNI_MINIMI), ""]
    elif v["media"] > 1.65 * v["errore"]:
        t += ["Esito: **promettente**: R medio per giorno %s (±%s) su %d giorni. Resta una prova su un solo mercato e "
              "con una simulazione un po' ottimista." % (it(v["media"], 2), it(v["errore"], 2), v["giorni"]), ""]
    else:
        t += ["Esito: **non confermata**: R medio per giorno %s (±%s) su %d giorni." % (
            it(v["media"], 2), it(v["errore"], 2), v["giorni"]), ""]
    return "\n".join(t)


def analisi_premarket():
    tutte = leggi_csv(os.path.join(DATI, "premarket", "osservazioni.csv"))
    righe = [r for r in tutte if r["dati_scarsi"] == "no" and r["pm_rend_pct"] != ""]
    t = ["## Cosa insegna la pre-apertura (studio, non ancora una regola)", ""]
    if not righe:
        return "\n".join(t + ["Ancora nessuna osservazione utilizzabile.", ""])
    live = sum(1 for r in righe if r["fonte"] == "live")
    t += ["Osservazioni utilizzabili: %d (di cui raccolte in diretta: %d). Le righe \"storico\" vengono da giorni passati dei "
          "titoli scelti oggi: la scelta e' fatta col senno di poi e puo' gonfiare i risultati. Conta solo il confronto "
          "con la riga TUTTE, e solo dove ci sono abbastanza sedute. Con tanti gruppi qualcosa sembra sempre funzionare "
          "per caso: nessun gruppo diventa una regola senza essere confermato su dati nuovi." % (len(righe), live), ""]
    giorni = len({r["data"] for r in righe})
    t += ["Attenzione: le sedute dello stesso giorno non sono indipendenti (se il mercato scende, scendono quasi tutti i titoli). "
          "I giorni di calendario diversi sono solo %d: i casi davvero indipendenti sono molti meno del numero nelle tabelle, "
          "quindi gli intervalli indicati sono troppo ottimisti." % giorni, ""]
    per_t = collections.defaultdict(list)
    for r in tutte:
        per_t[r["titolo"]].append(r)
    var = []
    for rs_ in per_t.values():
        rs_.sort(key=lambda r: r["data"])
        var.append((float(rs_[-1]["p1555"]) / float(rs_[0]["chiusura_prec"]) - 1) * 100)
    if var:
        t += ["Periodo osservato: dal %s al %s. In questo periodo i titoli sono variati in media del %s%% (%d su %d in calo). "
              "Un periodo cosi' marcato rende i risultati validi per quel tipo di mercato, non per tutti." % (
                  min(r["data"] for r in righe), max(r["data"] for r in righe), ("%+.1f" % statistics.mean(var)).replace(".", ","),
                  sum(1 for x in var if x < 0), len(var)), ""]
    if live < 150:
        t += ["Osservazioni raccolte in diretta: %d. Per una verifica pulita ne servono almeno 150." % live, ""]
    def g_gap(r):
        g = float(r["gap_pct"])
        return "Gap in giu (-1% o meno)" if g <= -1 else ("Gap in su (+1% o piu)" if g >= 1 else "Gap piatto (tra -1% e +1%)")
    t += ["### Per apertura rispetto alla chiusura precedente", "",
          tabella_gruppi(righe, g_gap, ["Gap in giu (-1% o meno)", "Gap piatto (tra -1% e +1%)", "Gap in su (+1% o piu)"])]
    per_titolo = collections.defaultdict(list)
    for r in righe:
        per_titolo[r["titolo"]].append(float(r["pm_range_pct"]))
    med = {s_: statistics.median(v) for s_, v in per_titolo.items() if len(v) >= 10}
    nomi = ["Pre-apertura stretta (sotto 0,7 volte il suo normale)", "Pre-apertura normale",
            "Pre-apertura ampia (sopra 1,5 volte il suo normale)"]
    def g_amp(r):
        m = med.get(r["titolo"])
        if not m:
            return None
        x = float(r["pm_range_pct"]) / m
        return nomi[0] if x < 0.7 else (nomi[2] if x > 1.5 else nomi[1])
    t += ["### Per ampiezza dei movimenti prima dell'apertura (rispetto al normale dello stesso titolo)", "",
          "Il volume della pre-apertura non e' disponibile: Yahoo lo riporta sempre a zero. Uso l'ampiezza del movimento di prezzo.", "",
          tabella_gruppi(righe, g_amp, nomi)]
    return "\n".join(t)


# ---------------------------------------------------------------- lista per domani

# ---------------------------------------------------------------- confronto con l'indice

def prezzi_indice(E, giornaliero, cinque_minuti):
    """{data: (apertura, chiusura, dividendo, fonte)}. Fa testo il prezzo giornaliero; dove manca (Yahoo lo pubblica
    anche ore dopo) si usano la prima e l'ultima barra a 5 minuti della seduta, da correggere al giro dopo."""
    out = {}
    if cinque_minuti:
        per = {}
        for b in E.parse_chart(cinque_minuti, INDICE)["bars"]:
            et = E.to_eastern(E.utc_of(b["t"]))
            s = E.session(et.date())
            if s and s[0] <= et.time() < s[1]:
                per.setdefault(et.date(), []).append((et, b))
        for g, seq in per.items():
            seq.sort(key=lambda x: x[0])
            fine = datetime.datetime.combine(g, E.session(g)[1])
            ultima = datetime.datetime.combine(g, seq[-1][0].time())
            if seq[0][0].time() == E.session(g)[0] and fine - ultima <= datetime.timedelta(minutes=BUCO_MAX_MIN):
                out[g.isoformat()] = (seq[0][1]["o"], seq[-1][1]["c"], 0.0, "5 minuti")
    if giornaliero:
        r = json.loads(giornaliero)["chart"]["result"][0]
        q = r["indicators"]["quote"][0]
        giorno_di = lambda t: E.to_eastern(E.utc_of(int(t))).date().isoformat()
        for t, o, c in zip(r.get("timestamp") or [], q.get("open") or [], q.get("close") or []):
            if o is not None and c is not None:
                out[giorno_di(t)] = (float(o), float(c), 0.0, "giornaliero")
        for v in ((r.get("events") or {}).get("dividends") or {}).values():
            g = giorno_di(v["date"])
            if g in out:
                out[g] = out[g][:2] + (float(v["amount"]), out[g][3])
    return out


def aggiorna_indice(E, fonte, fino_a):
    """Aggiorna data/diario/indice.csv fino alla seduta indicata. Restituisce True se quella seduta c'e'."""
    p = os.path.join(DATI, "diario", "indice.csv")
    testi, errori = [], []
    for scarica in (fonte.giornaliero, fonte.grafico):
        try:
            testi.append(scarica(INDICE))
        except Exception as e:
            testi.append(None)
            errori.append(prima_riga(str(e)))
    if not any(testi):
        raise RuntimeError("%s non scaricato: %s" % (INDICE, errori[0]))
    righe = {r["data"]: r for r in leggi_csv(p)}
    inizio = min(f[:-5] for f in os.listdir(os.path.join(DATI, "liste")) if f.endswith(".json"))
    for g, (o, c, dv, f) in prezzi_indice(E, testi[0], testi[1]).items():
        if not (inizio <= g <= fino_a.isoformat()):
            continue
        if f == "5 minuti" and righe.get(g, {}).get("fonte") == "giornaliero":
            continue
        righe[g] = {"data": g, "apertura": round(o, 4), "chiusura": round(c, 4), "dividendo": round(dv, 4), "fonte": f}
    scrivi_csv(p, COLONNE_INDICE, [righe[g] for g in sorted(righe)])
    return fino_a.isoformat() in righe


def calo_massimo(serie):
    picco, dd = 0.0, 0.0
    for v in serie:
        picco = max(picco, v)
        dd = max(dd, picco - v)
    return dd


def confronto_indice(tutte, cfg, fino_a=None):
    """TradeNode contro il semplice acquisto dell'indice, stesso capitale e stesso periodo."""
    titolo = "## Confronto con l'indice (%s, S&P 500)" % INDICE
    valide = [r for r in tutte if r["esito"] in ("stop", "obiettivo", "chiusura") and r.get("lista_in_ritardo") != "si"
              and (not fino_a or r["data"] <= fino_a)]
    if not valide:
        return titolo + "\nNessuna operazione da confrontare.\n"
    inizio = min(r["data"] for r in valide)
    sp = [r for r in leggi_csv(os.path.join(DATI, "diario", "indice.csv"))
          if r["data"] >= inizio and (not fino_a or r["data"] <= fino_a)]
    if not sp or sp[0]["data"] != inizio:
        return titolo + "\nPrezzi dell'indice non ancora disponibili: riprovo alla prossima esecuzione.\n"
    fine = sp[-1]["data"]
    valide = [r for r in valide if r["data"] <= fine]
    cap = float(cfg["regole"]["budget"])
    costo = float(cfg["simulazione"]["costo_per_azione_usd"])
    # 1) TradeNode: somma dei risultati netti; calo massimo calcolato a fine seduta, come per l'indice
    per = collections.defaultdict(float)
    for r in valide:
        per[r["data"]] += float(r["netto_usd"])
    cum, serie_bot = 0.0, []
    for r in sp:
        cum += per.get(r["data"], 0.0)
        serie_bot.append(cum)
    # 2) indice comprato all'apertura della prima seduta e tenuto; i dividendi contano dal giorno dopo l'acquisto
    p0 = float(sp[0]["apertura"])
    azioni = cap / p0
    div, serie_tieni = 0.0, []
    for i, r in enumerate(sp):
        if i:
            div += float(r["dividendo"] or 0)
        serie_tieni.append(azioni * (float(r["chiusura"]) + div - p0 - costo))
    # 3) indice solo di giorno: compri all'apertura e vendi alla chiusura di ogni seduta, sempre lo stesso capitale
    cum, serie_giorno = 0.0, []
    for r in sp:
        o, c = float(r["apertura"]), float(r["chiusura"])
        cum += cap / o * (c - o - costo)
        serie_giorno.append(cum)
    riga = lambda nome, s: "| %s | %s | %s%% | %s $ |" % (nome, usd(s[-1]), ("%+.2f" % (s[-1] / cap * 100)).replace(".", ","),
                                                         it(calo_massimo(s), 2))
    diff = (serie_bot[-1] - serie_tieni[-1]) / cap * 100
    t = [titolo, "", "Dal %s (apertura) al %s (chiusura): %d sedute, stesso capitale di %s $." % (
             inizio, fine, len(sp), it(cap, 0)), "",
         "| | Risultato | In % | Calo massimo a fine seduta |", "| --- | --- | --- | --- |",
         riga("TradeNode, dopo i costi", serie_bot),
         riga("%s comprato e tenuto, dividendi compresi" % INDICE, serie_tieni),
         riga("%s solo di giorno (dall'apertura alla chiusura)" % INDICE, serie_giorno), "",
         "TradeNode e' %s punti percentuali %s l'indice comprato e tenuto. Attenzione: chi tiene l'indice e' investito "
         "sempre e con tutto il capitale, TradeNode solo per qualche ora; e su poche settimane il risultato dipende molto "
         "dal giorno di partenza." % (it(abs(diff), 2), "sopra" if diff >= 0 else "sotto")]
    if any(r["fonte"] == "5 minuti" for r in sp):
        t.append("Alcuni prezzi dell'indice sono provvisori (barre a 5 minuti): si correggono da soli.")
    return "\n".join(t) + "\n"


# ---------------------------------------------------------------- riparazione delle operazioni "incomplete"

def grafico_salvato(ds, sym):
    p = os.path.join(DATI, "grafici", ds, sym + ".json.gz")
    if not os.path.exists(p):
        return None
    with gzip.open(p, "rt", encoding="utf-8") as g:
        return g.read()


def ripara_incomplete(E, cfg, fonte, log):
    """Ricalcola l'uscita delle righe "incompleto" gia' nel diario con la regola delle barre mancanti (v1.2).
    Ingresso, stop, obiettivo e quantita' non cambiano. Usa il grafico salvato, altrimenti lo riscarica.
    Restituisce (operazioni riparate, segnali riparati, grafici non scaricati)."""
    po, ps = os.path.join(DATI, "diario", "operazioni.csv"), os.path.join(DATI, "diario", "segnali.csv")
    ops, segs = leggi_csv(po), leggi_csv(ps)
    costo = float(cfg["simulazione"]["costo_per_azione_usd"])
    testi, falliti = {}, 0

    def ricalcola(r):
        nonlocal falliti
        ds, sym = r["data"], r["titolo"]
        if (ds, sym) not in testi:
            try:
                testi[(ds, sym)] = grafico_salvato(ds, sym) or fonte.grafico(sym)
            except Exception as e:
                testi[(ds, sym)] = None
                falliti += 1
                log("   %s %s: grafico non disponibile: %s" % (ds, sym, prima_riga(str(e))))
        if not testi[(ds, sym)]:
            return None
        d = datetime.date.fromisoformat(ds)
        anticipo = datetime.datetime.combine(d, datetime.time(16, 0)) - datetime.datetime.combine(d, E.session(d)[1])
        flat = (doc_dt(ds, cfg["regole"]["flat_by"]) - anticipo).strftime("%H:%M")
        barra = (doc_dt(ds, r["ora_ingresso"]) - datetime.timedelta(minutes=5)).strftime("%H:%M")
        barre = E.parse_chart(testi[(ds, sym)], sym)["bars"]
        es = simula_uscita(E, barre, d, barra, float(r["stop"]), float(r["obiettivo"]), flat)
        return (es, barre, d, barra, flat) if es and es[0] != "incompleto" else None

    no = ns = 0
    for r in ops:
        x = ricalcola(r) if r["esito"] == "incompleto" else None
        if not x:
            continue
        tipo, prezzo, fine = x[0]
        q, ing, risk = int(r["quantita"]), float(r["ingresso"]), float(r["rischio_per_azione"])
        lordo = (prezzo - ing) * q
        netto = lordo - costo * q
        r.update(ora_uscita=fine.strftime("%H:%M"), prezzo_uscita=round(prezzo, 2), esito=tipo, lordo_usd=round(lordo, 2),
                 costi_usd=round(costo * q, 2), netto_usd=round(netto, 2), R_lordo=round((prezzo - ing) / risk, 3),
                 R_netto=round(netto / (q * risk), 3),
                 nota="Uscita ricalcolata dal programma 1.2: mancavano le ultime barre prima dell'uscita forzata.")
        no += 1
    for r in segs:
        x = ricalcola(r) if r["esito"] == "incompleto" else None
        if not x:
            continue
        (tipo, prezzo, fine), barre, d, barra, flat = x
        ing, risk = float(r["ingresso"]), float(r["rischio_per_azione"])
        r.update(ora_uscita=fine.strftime("%H:%M"), prezzo_uscita=round(prezzo, 2), esito=tipo,
                 R_lordo=round((prezzo - ing) / risk, 3), R_netto=round((prezzo - ing - costo) / risk, 3))
        r.update(varianti_segnale(E, barre, d, {"trigger": {"bar_start": barra}},
                                  {"entry": ing, "stop": r["stop"], "risk_per_share": risk, "target": r["obiettivo"],
                                   "flat_by": flat}, cfg["simulazione"]))
        ns += 1
    if no:
        scrivi_csv(po, COLONNE_OPERAZIONI, ops)
        pg = os.path.join(DATI, "diario", "giornate.csv")
        gs = leggi_csv(pg)
        for g in gs:
            v = [o for o in ops if o["data"] == g["data"] and o["esito"] != "incompleto"]
            if v and any(str(o["nota"]).startswith("Uscita ricalcolata") for o in v):
                g["netto_usd"] = round(sum(float(o["netto_usd"]) for o in v), 2)
                g["R_netto"] = round(sum(float(o["R_netto"]) for o in v), 3)
        scrivi_csv(pg, COLONNE_GIORNATE, gs)
    if ns:
        scrivi_csv(ps, COLONNE_SEGNALI, segs)
    return no, ns, falliti


def aggiornamento_programma(E, cfg, stato, stato_p, fonte, log):
    """Una volta sola dopo il caricamento della nuova versione: ripara le operazioni incomplete, scarica l'indice e
    riscrive l'ultimo rapporto settimanale. Se la rete non risponde riprova al giro dopo, al massimo 3 volte."""
    if stato.get("programma") == PROGRAMMA or not stato.get("ultimo_elaborato"):
        return
    log("== primo avvio del programma %s ==" % PROGRAMMA)
    ultimo = datetime.date.fromisoformat(stato["ultimo_elaborato"])
    completo = True
    try:
        no, ns, falliti = ripara_incomplete(E, cfg, fonte, log)
        completo = falliti == 0
        log("   operazioni incomplete ricalcolate: %d, segnali: %d" % (no, ns))
    except Exception as e:
        completo = False
        log("   ATTENZIONE riparazione: %s" % prima_riga(str(e)))
    try:
        completo = aggiorna_indice(E, fonte, ultimo) and completo
    except Exception as e:
        completo = False
        log("   ATTENZIONE indice: %s" % prima_riga(str(e)))
    testo, sett = rapporto_settimanale(ultimo, cfg)
    scrivi_testo(os.path.join(DATI, "rapporti", "settimanali", sett + ".md"), testo)
    log("   rapporto settimanale %s riscritto" % sett)
    stato["tentativi_aggiornamento"] = int(stato.get("tentativi_aggiornamento", 0)) + 1
    if completo or stato["tentativi_aggiornamento"] >= 3:
        stato["programma"] = PROGRAMMA
        stato.pop("tentativi_aggiornamento")
    scrivi_json(stato_p, stato)


# ---------------------------------------------------------------- lista dei titoli

def scansiona(args):
    """Lancia lo scanner (che resta senza modifiche) completando la chiusura dell'ultima seduta quando Yahoo non l'ha
    ancora messa tra i prezzi giornalieri ma la riporta gia' come prezzo ufficiale nella stessa risposta."""
    spec = importlib.util.spec_from_file_location("tn_scan", os.path.join(MODULI, "trader-scanner", "scan.py"))
    m = importlib.util.module_from_spec(spec)
    sys.modules["tn_scan"] = m
    spec.loader.exec_module(m)
    originale, completati = m.daily_closes, []

    def con_chiusura(serie, now_utc):
        out = originale(serie, now_utc)
        adesso = m.to_eastern(now_utc)
        d = adesso.date()
        s = m.session(d)
        meta = serie.get("meta") or {}
        prezzo, quando = meta.get("regularMarketPrice"), meta.get("regularMarketTime")
        if not out or not s or adesso.time() < s[1] or out[-1][0] >= d or prezzo is None or not quando:
            return out
        prec = d - datetime.timedelta(days=1)
        while not m.session(prec):
            prec -= datetime.timedelta(days=1)
        et = m.ts_to_eastern(int(quando))
        limite = (datetime.datetime.combine(d, s[1]) - datetime.timedelta(minutes=5)).time()
        # solo se manca esattamente l'ultima seduta e il prezzo e' proprio quello della sua chiusura
        if out[-1][0] == prec and et.date() == d and et.time() >= limite:
            out.append((d, float(prezzo)))
            completati.append(1)
        return out

    m.daily_closes = con_chiusura
    rc = m.main(args)
    scrivi_json(os.path.join(os.getcwd(), "trader", "completate.json"), {"completate": len(completati)})
    return rc


def lista_non_aggiornata(lista, d):
    """True se la lista per il giorno dopo d non usa (quasi) tutta la chiusura di d."""
    if (lista.get("dati_fino_a") or "")[:10] < d.isoformat():
        return True
    primi = lista.get("hits") or []
    if lista.get("provvisoria") is not None or not primi:
        return bool(lista.get("provvisoria"))
    return sum(1 for h in primi if h.get("close_date") == d.isoformat()) < QUOTA_FRESCA_MIN * len(primi)


def costruisci_lista(E, cfg, d, adesso_utc, scan_offline, forza=False):
    nd = prossimo_giorno(E, d)
    percorso = os.path.join(DATI, "liste", nd.isoformat() + ".json")
    apertura = E.eastern_to_utc(datetime.datetime.combine(nd, E.session(nd)[0]))
    esistente = leggi_json(percorso)
    if esistente and not forza:
        # una lista con dati vecchi si rifa', ma solo prima dell'apertura: dopo sarebbe barare
        if adesso_utc >= apertura or not lista_non_aggiornata(esistente, d):
            return nd, "gia' presente"
    sim = cfg["simulazione"]
    lavoro = tempfile.mkdtemp(prefix="tradenode-scan-")
    try:
        os.makedirs(os.path.join(lavoro, "trader"))
        args = ["daily", "--now", "%s 16:30" % d.isoformat(), "--out", "trader/watchlist.json", "--json", "--quiet",
                "--min-price", str(sim["scan_prezzo_minimo"]), "--min-volume", str(sim["scan_volume_minimo"])]
        if scan_offline:
            args += ["--offline", scan_offline]
        else:
            uni = os.path.join(DATI, "universo.txt")
            vecchio = (not os.path.exists(uni)) or (time.time() - os.path.getmtime(uni) > 7 * 86400)
            if vecchio:
                rc, out, err = esegui(lavoro, "trader-scanner", "scan.py", ["universe", "--out", "trader/universe.txt"])
                if rc != 0 and not os.path.exists(uni):
                    raise RuntimeError("elenco dei titoli non scaricabile: %s" % prima_riga(err, out))
                if rc == 0:
                    shutil.copyfile(os.path.join(lavoro, "trader", "universe.txt"), uni)
            shutil.copyfile(uni, os.path.join(lavoro, "trader", "universe.txt"))
            args += ["--universe", "trader/universe.txt"]
        p = subprocess.run([PY, os.path.abspath(__file__), "_scansiona"] + args, cwd=lavoro, capture_output=True,
                           text=True, timeout=1500)
        rc, out, err = p.returncode, p.stdout, p.stderr
        doc = json_da(out)
        if not doc or "hits" not in doc:
            raise RuntimeError("scansione non riuscita: %s" % prima_riga(err, out))
        hits = doc["hits"]
        n = int(sim["max_titoli_lista"])
        fresco = lambda h: h.get("close_date") == d.isoformat()
        primi = hits[:n]
        provvisoria = (doc.get("as_of") or "")[:10] < d.isoformat() or (
            bool(primi) and sum(1 for h in primi if fresco(h)) < QUOTA_FRESCA_MIN * len(primi))
        esclusi = []
        if (doc.get("as_of") or "")[:10] == d.isoformat():      # titoli con i prezzi fermi a giorni prima: fuori
            esclusi = [h["symbol"] for h in primi if not fresco(h)]
            primi = [h for h in hits if fresco(h)][:n]
        completate = (leggi_json(os.path.join(lavoro, "trader", "completate.json"), {}) or {}).get("completate", 0)
        lista = {"per_data": nd.isoformat(), "costruita_il": adesso_utc.strftime("%Y-%m-%dT%H:%M:%SZ"),
                 "dati_fino_a": doc.get("as_of"), "in_ritardo": adesso_utc >= apertura,
                 "universo": doc.get("universe"), "scansionati": doc.get("scanned"), "falliti": doc.get("failed"),
                 "candidati_totali": len(hits), "filtri": doc.get("filters"),
                 "programma": PROGRAMMA, "provvisoria": provvisoria, "chiusure_completate": completate,
                 "esclusi_dati_vecchi": esclusi,
                 "simboli": [h["symbol"] for h in primi], "hits": primi}
        if esistente and not forza and provvisoria:
            return nd, "ancora con dati fino al %s, tengo quella che c'e' e riprovo" % (doc.get("as_of") or "n/d")[:10]
        scrivi_json(percorso, lista)
        return nd, "%d titoli (su %d candidati)%s" % (len(lista["simboli"]), len(hits),
                                                     ", PROVVISORIA: Yahoo non ha ancora la chiusura" if provvisoria else "")
    finally:
        shutil.rmtree(lavoro, ignore_errors=True)


# ---------------------------------------------------------------- comandi

def garantisci_lista(E, cfg, adesso, scan_offline, log):
    """Se manca la lista per la prossima seduta la prepara, anche quando non c'e' nessun giorno da elaborare.
    Cosi' una lista fallita una sera viene ritentata alle esecuzioni successive, prima dell'apertura."""
    ultimo = ultimo_giorno_chiuso(E, adesso, int(cfg["simulazione"]["margine_dopo_chiusura_min"]))
    nd = prossimo_giorno(E, ultimo)
    esistente = leggi_json(os.path.join(DATI, "liste", nd.isoformat() + ".json"))
    if esistente and not lista_non_aggiornata(esistente, ultimo):
        return 0
    try:
        nd, esito = costruisci_lista(E, cfg, ultimo, adesso, scan_offline)
        log("lista per %s: %s" % (nd, esito))
        return 0
    except Exception as e:
        if esistente:
            log("lista per %s: non riesco a rifarla (%s), tengo quella che c'e'" % (nd, prima_riga(str(e))))
            return 0
        log("ATTENZIONE lista per %s non preparata: %s" % (nd, prima_riga(str(e))))
        return 2


def cmd_sera(a):
    E = carica_entry()
    cfg = carica_config(a.config)
    sim = cfg["simulazione"]
    adesso = E.parse_now(a.ora) if a.ora else E.utc_now()
    stato_p = os.path.join(DATI, "stato.json")
    stato = leggi_json(stato_p, {}) or {}

    def log(m):
        print(m, flush=True)

    if not a.data:
        aggiornamento_programma(E, cfg, stato, stato_p, Fonte(E, a.grafici_offline), log)

    if a.data:
        giorni = [datetime.date.fromisoformat(a.data)]
    else:
        ultimo = ultimo_giorno_chiuso(E, adesso, int(sim["margine_dopo_chiusura_min"]))
        if stato.get("ultimo_elaborato"):
            d = datetime.date.fromisoformat(stato["ultimo_elaborato"])
            giorni = []
            while d < ultimo:
                d = prossimo_giorno(E, d)
                giorni.append(d)
            if len(giorni) > int(sim["max_giorni_recupero"]):
                saltati = giorni[: -int(sim["max_giorni_recupero"])]
                log("troppi giorni arretrati: salto %s" % ", ".join(x.isoformat() for x in saltati))
                giorni = giorni[-int(sim["max_giorni_recupero"]):]
        else:
            giorni = [ultimo]
    if not giorni:
        log("nessuna seduta da elaborare: ultima gia' elaborata (%s)" % stato.get("ultimo_elaborato"))
        return garantisci_lista(E, cfg, adesso, a.scan_offline, log)

    codice = 0
    fatto = None
    for d in giorni:
        if not giorno_di_borsa(E, d):
            log("%s: Wall Street chiusa, salto" % d)
            continue
        log("== seduta %s ==" % d)
        ris = elabora_giorno(E, cfg, d, Fonte(E, a.grafici_offline), log)
        stato["ultimo_elaborato"] = d.isoformat()
        fatto = d
        nd = None
        try:
            nd, esito = costruisci_lista(E, cfg, d, adesso, a.scan_offline, a.forza)
            log("   lista per %s: %s" % (nd, esito))
        except Exception as e:
            log("   ATTENZIONE lista per il giorno dopo non preparata: %s" % prima_riga(str(e)))
            codice = 2
        # raccolta pre-apertura: non deve mai far fallire il ciclo
        try:
            oggi = list((leggi_json(os.path.join(DATI, "liste", d.isoformat() + ".json")) or {}).get("simboli", []))
            domani = list((leggi_json(os.path.join(DATI, "liste", nd.isoformat() + ".json")) or {}).get("simboli", [])) if nd else []
            ris["premarket"] = raccogli_premarket(E, oggi + [x for x in domani if x not in oggi], set(oggi),
                                                  Fonte(E, a.grafici_offline, a.prepost_offline), d)
            log("   pre-apertura: " + riga_premarket(ris["premarket"]))
        except Exception as e:
            ris["premarket"] = {"errore": prima_riga(str(e))}
            log("   ATTENZIONE pre-apertura: %s" % prima_riga(str(e)))
        try:
            if not aggiorna_indice(E, Fonte(E, a.grafici_offline), d):
                log("   indice: prezzo del %s non ancora disponibile" % d)
        except Exception as e:
            log("   ATTENZIONE indice: %s" % prima_riga(str(e)))
        salva_segnali(ris)
        salva_diario(ris)
        tutte = leggi_csv(os.path.join(DATI, "diario", "operazioni.csv"))
        scrivi_testo(os.path.join(DATI, "rapporti", "giornalieri", d.isoformat() + ".md"),
                     rapporto_giornaliero(ris, cfg, tutte))
        log("   %s: %d segnali, %d operazioni, %d scartate" % (
            ris["stato"], ris["scattati"], len(ris["operazioni"]), len(ris["scartate"])))
        if prossimo_giorno(E, d).isocalendar()[:2] != d.isocalendar()[:2]:
            testo, sett = rapporto_settimanale(d, cfg)
            scrivi_testo(os.path.join(DATI, "rapporti", "settimanali", sett + ".md"), testo)
            log("   rapporto settimanale %s scritto" % sett)
        stato["ultima_esecuzione"] = adesso.strftime("%Y-%m-%dT%H:%M:%SZ")
        stato["versione_regole"] = cfg["versione_regole"]
        scrivi_json(stato_p, stato)
    return codice


def cmd_settimana(a):
    cfg = carica_config(a.config)
    d = datetime.date.fromisoformat(a.data) if a.data else datetime.date.fromisoformat(
        (leggi_json(os.path.join(DATI, "stato.json"), {}) or {}).get("ultimo_elaborato") or datetime.date.today().isoformat())
    testo, sett = rapporto_settimanale(d, cfg)
    scrivi_testo(os.path.join(DATI, "rapporti", "settimanali", sett + ".md"), testo)
    print("scritto rapporto settimanale", sett)
    return 0


def cmd_stato(a):
    cfg = carica_config(a.config)
    tutte = leggi_csv(os.path.join(DATI, "diario", "operazioni.csv"))
    print(blocco_statistiche(statistiche(tutte), cfg, "Dall'inizio"))
    print(confronto_indice(tutte, cfg, (leggi_json(os.path.join(DATI, "stato.json"), {}) or {}).get("ultimo_elaborato")))
    return 0


def cmd_segnali_storici(a):
    """Ricostruisce SOLO il registro dei segnali per i giorni gia' elaborati. Non tocca diario, rapporti e stato.
    Confronta anche le operazioni rigiocate con quelle ufficiali: se non coincidono lo dice."""
    E = carica_entry()
    cfg = carica_config(a.config)
    fonte = Fonte(E, a.grafici_offline)
    ufficiali = leggi_csv(os.path.join(DATI, "diario", "operazioni.csv"))
    giorni = sorted(f[:-5] for f in os.listdir(os.path.join(DATI, "liste")) if f.endswith(".json"))
    stato = leggi_json(os.path.join(DATI, "stato.json"), {}) or {}
    ultimo = stato.get("ultimo_elaborato")
    giorni = [g for g in giorni if (not ultimo or g <= ultimo) and (not a.da or g >= a.da) and (not a.a or g <= a.a)]
    totale = 0
    for ds in giorni:
        d = datetime.date.fromisoformat(ds)
        if not giorno_di_borsa(E, d):
            continue
        try:
            ris = elabora_giorno(E, cfg, d, fonte, print, scrivi_grafici=False)
        except RuntimeError as e:
            print("%s: ATTENZIONE %s: salto questo giorno" % (ds, prima_riga(str(e))))
            continue
        if ris["stato"] != "ok":
            print("%s: %s, salto" % (ds, ris["stato"]))
            continue
        salva_segnali(ris)
        totale += len(ris["segnali"])
        uff = {r["titolo"]: r for r in ufficiali if r["data"] == ds}
        rig = {o["titolo"]: o for o in ris["operazioni"]}
        diff = [t for t in set(uff) | set(rig) if t not in uff or t not in rig
                or uff[t]["esito"] != rig[t]["esito"] or abs(float(uff[t]["netto_usd"]) - float(rig[t]["netto_usd"])) > 0.011]
        print("%s: %d segnali, operazioni ufficiali %s" % (ds, len(ris["segnali"]),
              "RIPRODOTTE" if not diff else "DIVERSE per " + ", ".join(sorted(diff))))
    print("registro segnali aggiornato: %d segnali in %d giorni" % (totale, len(giorni)))
    return 0


def cmd_premarket(a):
    E = carica_entry()
    stato = leggi_json(os.path.join(DATI, "stato.json"), {}) or {}
    ds = a.data or stato.get("ultimo_elaborato")
    if not ds:
        raise RuntimeError("nessun giorno elaborato: indica --data")
    d = datetime.date.fromisoformat(ds)
    oggi = list((leggi_json(os.path.join(DATI, "liste", ds + ".json")) or {}).get("simboli", []))
    pm = raccogli_premarket(E, oggi, set(oggi), Fonte(E, None, a.prepost_offline), d)
    print(riga_premarket(pm))
    return 0


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if argv and argv[0] == "_scansiona":          # uso interno: vedi scansiona()
        return scansiona(argv[1:])
    ap = argparse.ArgumentParser(description="TradeNode - ciclo serale in paper trading")
    ap.add_argument("--config", default=os.path.join(ROOT, "config", "config.json"))
    sub = ap.add_subparsers(dest="cmd")
    p = sub.add_parser("sera", help="elabora la seduta appena chiusa e prepara la lista per domani")
    p.add_argument("--data", help="una seduta precisa, AAAA-MM-GG")
    p.add_argument("--forza", action="store_true", help="ricostruisce anche la lista se esiste gia'")
    p.add_argument("--ora", help="finge che sia quest'ora UTC (prove), es. 2026-10-16T22:30:00Z")
    p.add_argument("--grafici-offline", metavar="CARTELLA", help="grafici salvati invece di Yahoo (prove)")
    p.add_argument("--scan-offline", metavar="FILE", help="dati salvati per la scansione (prove)")
    p.add_argument("--prepost-offline", metavar="CARTELLA", help="grafici con pre-apertura salvati (prove)")
    p = sub.add_parser("settimana", help="rapporto settimanale")
    p.add_argument("--data", help="un giorno della settimana voluta")
    sub.add_parser("stato", help="statistiche cumulative")
    p = sub.add_parser("segnali-storici", help="ricostruisce il registro di tutti i segnali per i giorni passati")
    p.add_argument("--da", help="primo giorno, AAAA-MM-GG")
    p.add_argument("--a", help="ultimo giorno, AAAA-MM-GG")
    p.add_argument("--grafici-offline", metavar="CARTELLA", help="grafici salvati invece di Yahoo (prove)")
    p = sub.add_parser("premarket", help="raccoglie le osservazioni pre-apertura per le liste di un giorno")
    p.add_argument("--data", help="giorno di cui prendere la lista, AAAA-MM-GG (default: ultimo elaborato)")
    p.add_argument("--prepost-offline", metavar="CARTELLA", help="grafici con pre-apertura salvati (prove)")
    a = ap.parse_args(argv)
    if not a.cmd:
        ap.print_help()
        return 1
    try:
        return {"sera": cmd_sera, "settimana": cmd_settimana, "stato": cmd_stato,
                "premarket": cmd_premarket, "segnali-storici": cmd_segnali_storici}[a.cmd](a)
    except RuntimeError as e:
        print("ERRORE: %s" % e, file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
