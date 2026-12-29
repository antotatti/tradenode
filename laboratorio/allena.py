#!/usr/bin/env python3
"""Allenamento: prova le versioni sul periodo 2000-2020 e scrive la pagella.

Uso: python3 allena.py <allenamento.npz> [cartella risultati]
Non tocca e non puo' toccare il periodo d'esame: se nei dati c'e' un giorno dopo il 10 novembre 2020 si ferma.
"""
import json
import os
import sys
import time
import warnings

import numpy as np

import apprendimento as ap
import motore as mo
import versioni as ve
from dati import carica

warnings.filterwarnings("ignore")
QUI = os.path.dirname(os.path.abspath(__file__))
FINE_ALLENAMENTO = np.datetime64("2020-11-10")
MASSIMO_VERSIONI = 30
RESISTENZA = 2.5


def tieni_spy(m):
    w = np.zeros(m.F["C"].shape[1])
    w[m.f["spy"]] = 1.0
    return w


class Banco:
    """Prova una versione e la confronta con l'S&P 500 e, per le azioni, con la media degli stessi titoli."""

    def __init__(self, m):
        self.m = m
        self._spy = {}
        self._media = {}

    def spy(self, inizio, fine):
        k = (inizio, fine)
        if k not in self._spy:
            m = self.m
            self._spy[k] = mo.simula(m.F["O"], m.F["C"], {inizio: tieni_spy(m)}, ve.COSTO_FONDI, m.rf, inizio, fine)
        return self._spy[k]

    def media(self, inizio, fine):
        k = (inizio, fine)
        if k not in self._media:
            m = self.m
            dec = ve.media_titoli(m)
            if inizio not in dec:
                w = np.zeros(m.A["C"].shape[1])
                c = np.where(m.investibili[inizio])[0]
                w[c] = 1 / len(c)
                dec[inizio] = w
            self._media[k] = mo.simula(m.A["O"], m.A["C"], dec, ve.COSTO_AZIONI, m.rf, inizio, fine)
        return self._media[k]

    def prova(self, tipo, decisioni, inizio, fine=None, banda=0.0):
        m = self.m
        fine = m.T - 1 if fine is None else fine
        esiti = {}
        for nome, k in (("base", 1.0), ("resistenza", RESISTENZA)):
            if tipo == "fondi":
                s = mo.simula(m.F["O"], m.F["C"], decisioni, ve.COSTO_FONDI * k, m.rf, inizio, fine, banda)
            elif tipo == "azioni":
                s = mo.simula(m.A["O"], m.A["C"], decisioni, ve.COSTO_AZIONI * k, m.rf, inizio, fine, banda)
            else:
                s = mo.simula_giornata(m.A["O"], m.A["C"], decisioni, ve.COSTO_AZIONI * k, m.rf, inizio, fine)
            esiti[nome] = s
        spy = self.spy(inizio, fine)
        p = {"spy": mo.pagella(esiti["base"], spy, m.rf), "resistenza": mo.pagella(esiti["resistenza"], spy, m.rf)}
        if tipo != "fondi":
            med = self.media(inizio, fine)
            p["media"] = mo.pagella(esiti["base"], med, m.rf)
            p["resistenza_media"] = mo.pagella(esiti["resistenza"], med, m.rf)
        p["_sim"] = esiti["base"]
        p["tipo"] = tipo
        return p


def condizioni(p):
    s, r = p["spy"], p["resistenza"]
    c1 = s["annuo"] >= s["annuo_rif"] or (s["annuo"] >= s["annuo_rif"] - 0.01 and s["calo"] <= s["calo_rif"] * 2 / 3)
    c2 = s["sharpe"] > s["sharpe_rif"]
    c3 = s["sharpe_1"] > s["sharpe_1_rif"] and s["sharpe_2"] > s["sharpe_2_rif"]
    c4 = r["sharpe"] > r["sharpe_rif"]
    if "media" in p:
        a, b = p["media"], p["resistenza_media"]
        c2 = c2 and a["sharpe"] > a["sharpe_rif"]
        c3 = c3 and a["sharpe_1"] > a["sharpe_1_rif"] and a["sharpe_2"] > a["sharpe_2_rif"]
        c4 = c4 and b["sharpe"] > b["sharpe_rif"]
    return {"1_rendimento": bool(c1), "2_rischio": bool(c2), "3_due_meta": bool(c3), "4_costi": bool(c4)}


def solidita(p):
    """t del vantaggio; per le azioni il piu' basso tra il confronto con l'indice e quello con la media dei titoli."""
    return min(p["spy"]["t"], p["media"]["t"]) if "media" in p else p["spy"]["t"]


def serie_vantaggio(p):
    return (p["media"] if "media" in p and p["media"]["t"] < p["spy"]["t"] else p["spy"])["_vantaggio"]


def riga(sigla, nome, m, p):
    s = p["spy"]
    c = condizioni(p)
    d = {"versione": sigla, "nome": nome, "tipo": p["tipo"],
         "dal": str(m.cal[p["_sim"]["inizio"]]), "al": str(m.cal[p["_sim"]["fine"]])}
    for k in ("annuo", "annuo_rif", "calo", "calo_rif", "sharpe", "sharpe_rif", "beta", "alfa", "t",
              "ordini_anno", "scambi_anno", "investito", "sharpe_1", "sharpe_1_rif", "sharpe_2", "sharpe_2_rif"):
        d[k] = round(float(s[k]), 5)
    d["sharpe_costi_alti"] = round(p["resistenza"]["sharpe"], 5)
    d["annuo_costi_alti"] = round(p["resistenza"]["annuo"], 5)
    if "media" in p:
        a = p["media"]
        d.update(annuo_media=round(a["annuo_rif"], 5), sharpe_media=round(a["sharpe_rif"], 5), t_media=round(a["t"], 5),
                 alfa_media=round(a["alfa"], 5), calo_media=round(a["calo_rif"], 5))
    d["solidita_t"] = round(solidita(p), 3)
    d["condizioni"] = c
    d["promossa"] = all(c.values())
    return d


def controlla_periodo(m):
    if m.cal[-1] > FINE_ALLENAMENTO:
        raise SystemExit("Nei dati di allenamento ci sono giorni del periodo d'esame: mi fermo.")


def primo_giro(m, dico=print):
    """Le 20 versioni del protocollo. Restituisce {sigla: (nome, pagella)} e i diari degli algoritmi che imparano."""
    b = Banco(m)
    esiti, diari = {}, {}
    for s, (nome, tipo, f) in ve.ELENCO.items():
        t0 = time.time()
        dec, inizio = f(m)
        esiti[s] = (nome, b.prova(tipo, dec, inizio, banda=0.10 if s == "V04" else 0.0))
        dico("%s %-42s %5.1fs" % (s, nome, time.time() - t0))
    X = ap.informazioni(m)
    for s, nome, nomi, quando, tipi in (
            ("V17", "Impara, lineare, mensile", list(X), m.fine_mese, ["lineare"]),
            ("V18", "Impara, ad alberi, mensile", list(X), m.fine_mese, ["alberi"]),
            ("V19", "Impara dall'ultimo giorno, 5 giorni", ap.BREVI, m.fine_settimana, ["alberi"])):
        t0 = time.time()
        diari[s] = []
        P = ap.ciclo(m, X, nomi, quando, tipi, diari[s])
        dec, inizio = ap.scegli(m, P, quando)
        esiti[s] = (nome, b.prova("azioni", dec, inizio))
        dico("%s %-42s %5.1fs" % (s, nome, time.time() - t0))
    t0 = time.time()
    diari["V20"] = []
    scelte = ap.ciclo_giornata(m, diario=diari["V20"])
    esiti["V20"] = ("Impara, apre e chiude in giornata", b.prova("giornata", scelte, min(scelte) - 1))
    dico("%s %-42s %5.1fs" % ("V20", esiti["V20"][0], time.time() - t0))
    return esiti, diari


def stampa(righe):
    print("%-4s %-38s %7s %7s %6s %6s %6s %6s %6s %6s %7s %6s  %s" % (
        "", "", "annuo", "S&P", "calo", "S&P", "Sharpe", "S&P", "alfa", "t", "ordini", "media", "condizioni"))
    for d in righe:
        print("%-4s %-38s %6.1f%% %6.1f%% %5.0f%% %5.0f%% %6.2f %6.2f %5.1f%% %6.2f %7.0f %6s  %s %s" % (
            d["versione"], d["nome"][:38], 100 * d["annuo"], 100 * d["annuo_rif"], 100 * d["calo"], 100 * d["calo_rif"],
            d["sharpe"], d["sharpe_rif"], 100 * d["alfa"], d["solidita_t"], d["ordini_anno"],
            "%.2f" % d["sharpe_media"] if "sharpe_media" in d else "-",
            "".join("S" if v else "." for v in d["condizioni"].values()), "PROMOSSA" if d["promossa"] else ""))


def main(percorso, cartella):
    m = carica(percorso)
    controlla_periodo(m)
    esiti, diari = primo_giro(m)
    righe = [riga(s, n, m, p) for s, (n, p) in esiti.items()]
    stampa(righe)
    os.makedirs(cartella, exist_ok=True)
    with open(os.path.join(cartella, "giro1.json"), "w") as f:
        json.dump({"righe": righe, "diari": diari}, f, indent=1, ensure_ascii=False)
    np.savez_compressed(os.path.join(cartella, "giro1_vantaggi.npz"),
                        **{s: np.concatenate([[p["_sim"]["inizio"]], serie_vantaggio(p)]) for s, (n, p) in esiti.items()})


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else os.path.join(QUI, "risultati"))
