#!/usr/bin/env python3
"""Prepara i dati di ALLENAMENTO (3 gennaio 2000 - 10 novembre 2020) da due archivi pubblici e gratuiti:

- prezzi giornalieri USA: github.com/SunsetWolf/qlib_dataset, file v2/qlib_data_us_1d_latest.zip (origine Yahoo)
- liquidita' (titoli di Stato USA a 3 mesi): github.com/SteelCerberus/us-market-data, tagliato al 10 novembre 2020

Uso: python3 prepara_archivio.py <cartella dell'archivio estratto> <indice_lungo_tr.csv> <uscita.npz>
"""
import csv
import os
import sys

import numpy as np

from dati import FONDI, salva

CAMPI = ["open", "high", "low", "close", "volume", "factor"]


def leggi(radice, nome, T):
    fuori = {}
    for c in CAMPI:
        x = np.full(T, np.nan)
        p = os.path.join(radice, "features", nome, c + ".day.bin")
        if os.path.exists(p):
            a = np.fromfile(p, dtype="<f4").astype(np.float64)
            if len(a) > 1:
                i = int(a[0])
                x[i:i + len(a) - 1] = a[1:]
        fuori[c] = x
    return fuori


def gruppo(radice, nomi, T):
    righe = [leggi(radice, n, T) for n in nomi]
    g = {k: np.column_stack([r[c] for r in righe]) for k, c in zip("OHLC", CAMPI[:4])}
    # nell'archivio prezzo = prezzo vero x fattore e volume = volume vero / fattore: il prodotto e' il controvalore
    g["VAL"] = g["C"] * np.column_stack([r["volume"] for r in righe])
    g["nomi"] = np.array(nomi)
    return g


def main(radice, indice, uscita):
    cal = np.array([l.strip() for l in open(os.path.join(radice, "calendars", "day.txt")) if l.strip()],
                   dtype="datetime64[D]")
    T = len(cal)
    esiste = set(os.listdir(os.path.join(radice, "features")))
    periodi = {}
    for riga in open(os.path.join(radice, "instruments", "sp500.txt")):
        t, a, b = riga.rstrip("\n").split("\t")
        t = t.lower()
        t = t if t in esiste else t.replace(".", "-")
        if t in esiste:
            periodi.setdefault(t, []).append((np.datetime64(a), np.datetime64(b)))
    nomi = sorted(periodi)
    A = gruppo(radice, nomi, T)
    membri = np.zeros((T, len(nomi)), bool)
    for j, n in enumerate(nomi):
        for a, b in periodi[n]:
            membri[(cal >= a) & (cal <= b), j] = True
    F = gruppo(radice, FONDI, T)
    liq = {r["data"]: float(r["liquidita"]) for r in csv.DictReader(open(indice))}
    serie = np.full(T, np.nan)
    for i, d in enumerate(cal):
        serie[i] = liq.get(str(d), np.nan)
    ultimo = None
    for i in range(T):
        if np.isnan(serie[i]):
            serie[i] = ultimo if ultimo is not None else np.nan
        ultimo = serie[i]
    rf = np.zeros(T)
    rf[1:] = serie[1:] / serie[:-1] - 1
    rf[~np.isfinite(rf)] = 0.0
    salva(uscita, {"cal": cal, "rf": rf, "membri": membri, "F": F, "A": A})
    print("giorni", T, "| fondi", len(FONDI), "| azioni", len(nomi), "| ultimo giorno", cal[-1])


if __name__ == "__main__":
    main(*sys.argv[1:4])
