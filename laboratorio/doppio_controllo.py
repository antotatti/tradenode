#!/usr/bin/env python3
"""Doppio controllo dei finalisti: un secondo programma che parte dai file grezzi e non usa nulla del primo.

Rilegge i prezzi, ricalcola l'agitazione di ogni azienda con le formule scritte per esteso, rifa' la scelta delle
20 azioni e tiene il conto a quote intere di titolo (motore_b.py). Alla fine confronta scelte e risultati.

Uso: python3 doppio_controllo.py <cartella archivio> <prima decisione> <al> [risultati del primo programma .json]
"""
import csv
import json
import math
import os
import sys

import motore_b


def leggi(cartella, prima, al):
    """Prezzi dei soli titoli che sono stati nell'S&P 500 nel periodo: {titolo: {giorno: (apertura, chiusura, controvalore)}}."""
    import datetime as dt

    import pyarrow as pa
    import pyarrow.compute as pc
    import pyarrow.parquet as pq
    dal = (dt.date.fromisoformat(prima) - dt.timedelta(days=580)).isoformat()
    periodi = {}
    for r in pq.read_table(os.path.join(cartella, "membership_intervals.parquet")).to_pylist():
        a = r["start"].date().isoformat()
        b = r["end"].date().isoformat() if r["end"] is not None else "2099-12-31"
        if a <= al and b >= dal:
            periodi.setdefault(r["ticker"], []).append((a, b))
    voluti = pa.array(sorted(periodi) + ["SPY"])
    prezzi = {}
    campi = ["date", "ticker", "open", "close", "volume", "adj_close"]
    for b in pq.ParquetFile(os.path.join(cartella, "prices.parquet")).iter_batches(batch_size=400000, columns=campi):
        t = pa.Table.from_batches([b])
        t = t.set_column(0, "date", pc.strftime(t["date"], format="%Y-%m-%d"))
        t = t.filter(pc.and_(pc.greater_equal(t["date"], dal), pc.less_equal(t["date"], al)))
        t = t.filter(pc.is_in(t["ticker"], voluti.cast(t["ticker"].type)))
        for g, n, o, c, v, a in zip(*(t[k].to_pylist() for k in campi)):
            if a is None or not a > 0 or not c > 0:
                continue
            ap = o * a / c if o is not None and o == o and o > 0 else a
            val = c * v if v is not None and v == v and v > 0 else None
            prezzi.setdefault(n, {})[g] = (ap, a, val)
    fermi = {(r["ticker"], r["date"]) for r in csv.DictReader(open(os.path.join(cartella, "no_trade_days.csv")))}
    for r in csv.DictReader(open(os.path.join(cartella, "exit_gaps.csv"))):
        n, g = r["ticker"], r["removed"]
        if n in prezzi and prima <= g <= al:
            ultimo = prezzi[n][max(x for x in prezzi[n] if x < g)][1]
            for x in [x for x in prezzi[n] if x >= g]:
                del prezzi[n][x]
            crollo = ultimo * (1 + float(r["change"]))
            prezzi[n][g] = (crollo, crollo, None)
    return prezzi, periodi, fermi


def agitazione(serie, giorni, k):
    """Deviazione standard dei rendimenti giornalieri degli ultimi 252 giorni (ne servono almeno 226)."""
    r = []
    for i in range(k - 251, k + 1):
        if i >= 1:
            a, b = serie.get(giorni[i - 1]), serie.get(giorni[i])
            if a and b:
                r.append(b[1] / a[1] - 1)
    if len(r) < 226:
        return None
    m = sum(r) / len(r)
    return math.sqrt(sum((x - m) ** 2 for x in r) / (len(r) - 1))


def scambiato(serie, giorni, k):
    v = sorted(x[2] for x in (serie.get(giorni[i]) for i in range(max(0, k - 59), k + 1)) if x and x[2])
    if len(v) < 40:
        return None
    h = len(v) // 2
    return v[h] if len(v) % 2 else (v[h - 1] + v[h]) / 2


def scelte(prezzi, periodi, fermi, giorni, da):
    """Per ogni fine mese la classifica delle aziende dalla piu' calma alla piu' agitata."""
    fuori = {}
    for k in range(da, len(giorni) - 1):
        g = giorni[k]
        if giorni[k + 1][:7] == g[:7]:
            continue
        voti = []
        for n, p in periodi.items():
            s = prezzi.get(n)
            if not s or g not in s or (n, g) in fermi or not any(a <= g < b for a, b in p):
                continue
            v = scambiato(s, giorni, k)
            if v is not None and v < 5e6:
                continue
            x = agitazione(s, giorni, k)
            if x is not None:
                voti.append((x, n))
        fuori[k] = [n for _, n in sorted(voti)]
    return fuori


def v14(classifiche):
    return {k: {n: 1 / 20 for n in c[:20]} for k, c in classifiche.items()}


def v23(classifiche):
    dec, ho = {}, []
    for k in sorted(classifiche):
        c = classifiche[k]
        larghi = set(c[:40])
        tieni = [n for n in ho if n in larghi]
        entra = [n for n in c if n not in tieni][:20 - len(tieni)]
        dec[k] = (set(tieni), entra)
        ho = tieni + entra
    return dec


def esegui(cartella, prima, al, liquidita=None):
    prezzi, periodi, fermi = leggi(cartella, prima, al)
    giorni = sorted(prezzi["SPY"])
    da = max(i for i, g in enumerate(giorni) if g <= prima)
    c = scelte(prezzi, periodi, fermi, giorni, da)
    nomi = sorted(n for n in prezzi if n != "SPY")
    ap = [{n: prezzi[n][g][0] for n in nomi if g in prezzi[n]} for g in giorni]
    ch = [{n: prezzi[n][g][1] for n in nomi if g in prezzi[n]} for g in giorni]

    class Riga(dict):
        def __missing__(self, k):
            return None
    ap, ch = [Riga(x) for x in ap], [Riga(x) for x in ch]
    liq = liquidita or [0.0] * len(giorni)
    fuori = {}
    for s, dec in (("V14", v14(c)), ("V23", v23(c))):
        fuori[s] = {"primo": giorni[min(dec)], "valore": motore_b.conto(ap, ch, dec, 0.001, liq, min(dec), len(giorni) - 1),
                    "scelte": {giorni[k]: sorted(x if isinstance(x, dict) else x[0] | set(x[1])) for k, x in dec.items()}}
    fuori["giorni"] = giorni[da:]
    return fuori


def confronta(mio, primo):
    """primo: {versione: {"valore": [...], "scelte": {giorno: [titoli]}}} salvato dal primo programma."""
    bene = True
    for s, x in primo.items():
        y = mio[s]
        diversi = [g for g in x["scelte"] if sorted(x["scelte"][g]) != y["scelte"].get(g)]
        scarto = motore_b.confronta(x["valore"], y["valore"]) if len(x["valore"]) == len(y["valore"]) else 1.0
        ok = not diversi and scarto < 0.005
        bene &= ok
        print("%s: scelte uguali in %d mesi su %d | scarto massimo del conto %.3f%% | %s" % (
            s, len(x["scelte"]) - len(diversi), len(x["scelte"]), 100 * scarto, "COINCIDONO" if ok else "DIVERSI"))
        for g in diversi[:5]:
            print("   ", g, "solo primo:", sorted(set(x["scelte"][g]) - set(y["scelte"].get(g, []))),
                  "solo secondo:", sorted(set(y["scelte"].get(g, [])) - set(x["scelte"][g])))
    return bene


if __name__ == "__main__":
    mio = esegui(*sys.argv[1:4])
    if len(sys.argv) > 4:
        raise SystemExit(0 if confronta(mio, json.load(open(sys.argv[4]))) else 1)
    for s in ("V14", "V23"):
        print(s, "valore finale di 1:", round(mio[s]["valore"][-1], 4))
