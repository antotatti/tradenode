#!/usr/bin/env python3
"""Esame: giudica i finalisti sul periodo che nessuna versione ha mai visto. SI PUO' FARE UNA VOLTA SOLA.

Uso: python3 esame.py <esame.npz> [cartella risultati]

- I finalisti sono quelli scritti in risultati/allenamento.json: qui non se ne possono aggiungere.
- Se risultati/esame.json esiste gia', il programma si rifiuta di partire.
"""
import datetime as dt
import json
import os
import subprocess
import sys

import numpy as np

import allena as al
import correzioni as co
import motore as mo
import versioni as ve
from dati import carica

QUI = os.path.dirname(os.path.abspath(__file__))
REGOLE = {"V14": ("azioni", ve.v14), "V22": ("azioni", co.v22), "V23": ("azioni", co.v23), "V01": ("fondi", ve.v01),
          "V10": ("fondi", ve.v10), "V21": ("fondi", co.v21)}
INIZIO = np.datetime64("2020-12-31")


def scelte_leggibili(m, dec):
    n = m.A["nomi"]
    return {str(m.cal[t]): sorted(n[j] for j in (np.concatenate([d.tieni, d.entra]) if isinstance(d, mo.Cambi)
                                                 else np.nonzero(d)[0])) for t, d in dec.items()}


def main(percorso, cartella):
    fatto = os.path.join(cartella, "esame.json")
    if os.path.exists(fatto):
        raise SystemExit("L'esame e' gia' stato fatto il %s: non si ripete." % json.load(open(fatto))["fatto_il"])
    finalisti = json.load(open(os.path.join(cartella, "allenamento.json")))["finalisti"]
    if not finalisti:
        raise SystemExit("Nessun finalista: niente esame.")
    m = carica(percorso)
    if m.cal[m.da] != INIZIO:
        raise SystemExit("La prima decisione dell'esame deve essere il %s, non il %s." % (INIZIO, m.cal[m.da]))
    b = al.Banco(m)
    righe, curve, scelte = [], {}, {}
    for s in finalisti:
        tipo, f = REGOLE[s]
        dec, inizio = f(m)
        p = b.prova(tipo, dec, inizio)
        nome = {d["versione"]: d["nome"] for d in json.load(open(os.path.join(cartella, "allenamento.json")))["righe"]}[s]
        d = al.riga(s, nome, m, p)
        d["condizioni"] = {k: v for k, v in d["condizioni"].items() if not k.startswith("3")}
        d["promossa"] = all(d["condizioni"].values())
        righe.append(d)
        v = p["_sim"]["valore"]
        curve[s] = {"valore": [round(float(x), 6) for x in v], "date": [str(x) for x in m.cal[inizio:]]}
        curve["S&P 500"] = {"valore": [round(float(x), 6) for x in b.spy(inizio, m.T - 1)["valore"]]}
        curve["Media dei titoli"] = {"valore": [round(float(x), 6) for x in b.media(inizio, m.T - 1)["valore"]]}
        if tipo == "azioni":
            scelte[s] = scelte_leggibili(m, dec)
    try:
        programma = subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True, cwd=QUI).stdout.strip()
    except OSError:
        programma = ""
    os.makedirs(cartella, exist_ok=True)
    with open(fatto, "w") as h:
        json.dump({"fatto_il": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d %H:%M UTC"), "programma": programma,
                   "periodo": [str(m.cal[m.da + 1]), str(m.cal[-1])], "righe": righe,
                   "promossi": [d["versione"] for d in righe if d["promossa"]]}, h, indent=1, ensure_ascii=False)
    with open(os.path.join(cartella, "curve_esame.json"), "w") as h:
        json.dump(curve, h)
    with open(os.path.join(cartella, "scelte_esame.json"), "w") as h:
        json.dump(scelte, h, indent=0)
    al.stampa(righe)
    print("promossi all'esame:", ", ".join(d["versione"] for d in righe if d["promossa"]) or "nessuno")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else os.path.join(QUI, "risultati"))
