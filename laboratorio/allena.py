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
import correzioni as co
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
            self._spy[k] = mo.simula(m.F["E"], m.F["C"], {inizio: tieni_spy(m)}, ve.COSTO_FONDI, m.rf, inizio, fine)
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
            self._media[k] = mo.simula(m.A["E"], m.A["C"], dec, ve.COSTO_AZIONI, m.rf, inizio, fine)
        return self._media[k]

    def conto(self, tipo, decisioni, inizio, k=1.0, banda=0.0):
        """Il conto simulato di una versione con i costi moltiplicati per k."""
        m = self.m
        if tipo == "fondi":
            return mo.simula(m.F["E"], m.F["C"], decisioni, ve.COSTO_FONDI * k, m.rf, inizio, m.T - 1, banda)
        if tipo == "azioni":
            return mo.simula(m.A["E"], m.A["C"], decisioni, ve.COSTO_AZIONI * k, m.rf, inizio, m.T - 1, banda)
        return mo.simula_giornata(m.A["O"], m.A["C"], decisioni, ve.COSTO_AZIONI * k, m.rf, inizio, m.T - 1)

    def giudica(self, tipo, base, resistenza):
        """tipo "fondi" si confronta solo con l'S&P 500, gli altri anche con la media degli stessi titoli."""
        rf = self.m.rf
        spy = self.spy(base["inizio"], base["fine"])
        p = {"spy": mo.pagella(base, spy, rf), "resistenza": mo.pagella(resistenza, spy, rf), "_sim": base,
             "_resistenza": resistenza, "tipo": tipo}
        if tipo != "fondi":
            med = self.media(base["inizio"], base["fine"])
            p["media"] = mo.pagella(base, med, rf)
            p["resistenza_media"] = mo.pagella(resistenza, med, rf)
        return p

    def prova(self, tipo, decisioni, inizio, banda=0.0):
        return self.giudica(tipo, self.conto(tipo, decisioni, inizio, 1.0, banda),
                            self.conto(tipo, decisioni, inizio, RESISTENZA, banda))

    def unione(self, prove):
        """Piu' versioni insieme, in parti uguali una volta l'anno."""
        return self.giudica("misto", mo.unisci([p["_sim"] for p in prove], ve.COSTO_AZIONI, self.m.cal),
                            mo.unisci([p["_resistenza"] for p in prove], ve.COSTO_AZIONI * RESISTENZA, self.m.cal))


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


def secondo_giro(m, esiti, diari, dico=print):
    """Le correzioni V21-V29 del protocollo."""
    b = Banco(m)

    def fatto(s, nome, p):
        esiti[s] = (nome, p)
        dico("%s %s" % (s, nome))
    for s, nome, tipo, f in (("V21", "S&P 500 con quattro orologi", "fondi", co.v21),
                             ("V22", "Azioni calme con filtro di mercato", "azioni", co.v22),
                             ("V23", "Azioni calme, versione pigra", "azioni", co.v23)):
        dec, inizio = f(m)
        fatto(s, nome, b.prova(tipo, dec, inizio))
    X = ap.informazioni(m)
    X["_beta_vero"] = co.beta_vero(m)
    diari["V24"] = []
    P = co.ciclo_a_rischio(m, X, diari["V24"])
    dec, inizio = ap.scegli(m, P, m.fine_mese)
    fatto("V24", "Impara il rendimento per il rischio", b.prova("azioni", dec, inizio))
    dec, inizio = ap.scegli(m, co.solo_calme(m, P), m.fine_mese)
    fatto("V25", "Impara, solo tra le azioni calme", b.prova("azioni", dec, inizio))
    fatto("V26", "Come V25 con filtro di mercato", b.prova("azioni", co.con_filtro(m, dec), inizio))
    diari["V27"] = []
    scelte = ap.ciclo_giornata(m, diario=diari["V27"], senza=("salto_apertura",))
    fatto("V27", "In giornata, senza vedere l'apertura", b.prova("giornata", scelte, min(scelte) - 1))
    fatto("V28", "Meta' V21 e meta' V23", b.unione([esiti["V21"][1], esiti["V23"][1]]))
    fatto("V29", "Un terzo V21, V23 e V25", b.unione([esiti["V21"][1], esiti["V23"][1], esiti["V25"][1]]))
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


def fortuna(righe, esiti):
    """Quanto il vantaggio di ogni versione resiste al fatto di averne provate tante."""
    serie = {s: serie_vantaggio(p) for s, (n, p) in esiti.items()}
    lunghe = {s: x for s, x in serie.items() if esiti[s][1]["tipo"] != "giornata"}
    sr = [x.mean() / x.std(ddof=1) for x in lunghe.values()]
    for d in righe:
        d["prob_vero"] = round(mo.sharpe_sgonfiato(serie[d["versione"]], sr, len(serie)), 4)
    n = min(len(x) for x in lunghe.values())
    return mo.prob_sovradattamento(np.column_stack([x[-n:] for x in lunghe.values()]))


def finalisti(righe, quanti=3):
    """Le regole del protocollo: tutte le condizioni, poi le piu' solide."""
    buone = [d for d in righe if d["promossa"]]
    return [d["versione"] for d in sorted(buone, key=lambda d: -d["solidita_t"])[:quanti]]


def main(percorso, cartella):
    m = carica(percorso)
    controlla_periodo(m)
    esiti, diari = primo_giro(m)
    esiti, diari = secondo_giro(m, esiti, diari)
    if len(esiti) > MASSIMO_VERSIONI:
        raise SystemExit("Troppe versioni: il protocollo ne ammette %d." % MASSIMO_VERSIONI)
    righe = [riga(s, n, m, p) for s, (n, p) in esiti.items()]
    pbo = fortuna(righe, esiti)
    stampa(righe)
    f = finalisti(righe)
    print("probabilita' di sovradattamento: %.0f%% | versioni provate: %d | finalisti: %s" % (100 * pbo, len(righe), ", ".join(f) or "nessuno"))
    os.makedirs(cartella, exist_ok=True)
    with open(os.path.join(cartella, "allenamento.json"), "w") as h:
        json.dump({"periodo": [str(m.cal[0]), str(m.cal[-1])], "versioni_provate": len(righe), "finalisti": f,
                   "prob_sovradattamento": round(pbo, 4), "righe": righe, "diari": diari}, h, indent=1, ensure_ascii=False)
    passi = {}
    for s, (n, p) in esiti.items():     # curve settimanali, per i grafici del rapporto
        v, i = p["_sim"]["valore"], p["_sim"]["inizio"]
        k = np.arange(0, len(v), 5)
        passi[s] = {"date": [str(x) for x in m.cal[i + k]], "valore": [round(float(x), 5) for x in v[k]],
                    "spy": [round(float(x), 5) for x in Banco(m).spy(i, m.T - 1)["valore"][k]]}
    with open(os.path.join(cartella, "curve_allenamento.json"), "w") as h:
        json.dump({s: passi[s] for s in set(f) | {"V01", "V20", "V18"}}, h)
    return m, esiti, righe


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else os.path.join(QUI, "risultati"))
