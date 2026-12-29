#!/usr/bin/env python3
"""Salva scelte e conto dei finalisti calcolati dal primo programma, da confrontare con doppio_controllo.py.

Uso: python3 esporta.py <dati.npz> <uscita.json>
"""
import json
import sys

import allena as al
import correzioni as co
import versioni as ve
from dati import carica
from esame import scelte_leggibili


def main(percorso, uscita):
    m = carica(percorso)
    m.rf[:] = 0.0          # senza liquidita': si confronta solo la contabilita' dei titoli
    b = al.Banco(m)
    fuori = {}
    for s, f in (("V14", ve.v14), ("V23", co.v23)):
        dec, inizio = f(m)
        fuori[s] = {"valore": [float(x) for x in b.conto("azioni", dec, inizio)["valore"]],
                    "scelte": scelte_leggibili(m, dec)}
    json.dump(fuori, open(uscita, "w"))


if __name__ == "__main__":
    main(*sys.argv[1:3])
