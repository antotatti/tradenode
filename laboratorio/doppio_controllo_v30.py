#!/usr/bin/env python3
"""Doppio controllo di V30: programma scritto a parte, senza numpy e senza usare niente degli altri file.

Rilegge i CSV, rifa' medie, decisioni e conto, e confronta con i numeri del primo programma.
Uso: python3 doppio_controllo_v30.py            (periodo 1949-1999, dai file in dati_fissi)
"""
import csv
import os

QUI = os.path.dirname(os.path.abspath(__file__))


def conto(giorni, prezzo, esegui, liq, eco, prima, costo=0.0005):
    """giorni: date AAAA-MM-GG; prezzo: chiusure; esegui: prezzo a cui si compra o vende quel giorno."""
    da = max(i for i, g in enumerate(giorni) if g <= prima)
    quote, cassa, valori, segnali = 0.0, 1.0, [1.0], {}
    ordine = None
    for i in range(da, len(giorni)):
        if i > da:
            if ordine is not None:
                tot = cassa + quote * esegui[i]
                if ordine == "dentro" and quote == 0.0:
                    quote, cassa = tot / (1 + costo) / esegui[i], 0.0
                elif ordine == "fuori" and quote > 0.0:
                    cassa, quote = tot * (1 - costo), 0.0
            cassa *= liq[i] / liq[i - 1]
            valori.append(cassa + quote * prezzo[i])
        ordine = None
        fine_mese = i + 1 < len(giorni) and giorni[i + 1][:7] != giorni[i][:7]
        if fine_mese and i >= 199:
            media = sum(prezzo[i - 199:i + 1]) / 200
            u, m = eco[giorni[i][:7]]
            ordine = "fuori" if prezzo[i] <= media and u > m else "dentro"
            segnali[giorni[i][:7]] = ordine
    return valori, segnali


def misure(v):
    picco, calo = v[0], 0.0
    for x in v:
        picco = max(picco, x)
        calo = max(calo, 1 - x / picco)
    return v[-1] ** (252 / (len(v) - 1)) - 1, calo


def economia(percorso):
    return {r["mese"]: (float(r["disocc"]), float(r["disocc_media"])) for r in csv.DictReader(open(percorso))}


if __name__ == "__main__":
    r = [x for x in csv.DictReader(open(os.path.join(QUI, "dati_fissi", "indice_lungo.csv"))) if x["data"] <= "1999-12-31"]
    g, p, l = [x["data"] for x in r], [float(x["valore"]) for x in r], [float(x["liquidita"]) for x in r]
    v, s = conto(g, p, p, l, economia(os.path.join(QUI, "dati_fissi", "economia.csv")), "1949-01-31")
    a, c = misure(v)
    print("V30 1949-1999, secondo programma: %.3f%% l'anno, calo massimo %.2f%%, mesi fuori %d su %d" % (
        100 * a, 100 * c, sum(x == "fuori" for x in s.values()), len(s)))
