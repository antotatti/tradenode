#!/usr/bin/env python3
"""Secondo programma per la regola del video sull'oro, scritto a parte e in modo diverso da oro.py.

Parte dai file grezzi dell'archivio, ricalcola i livelli da capo a ogni candela e segue i minuti uno per uno.
Alla fine confronta le operazioni con quelle di oro.py, una per una.

Uso: python3 doppio_controllo_oro.py <cartella dei prezzi> <oro.npz> <dal> <al> [proporzionale]
"""
import csv
import gzip
import math
import sys
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

ROMA = ZoneInfo("Europe/Rome")


def minuti(cartella, dal, al):
    for anno in range(int(dal[:4]), int(al[:4]) + 1):
        with gzip.open(f"{cartella}/XAUUSDm_M1_{anno}.csv.gz", "rt") as f:
            for r in csv.DictReader(f):
                if dal <= r["time_utc"][:10] <= al:
                    yield (r["time_utc"], float(r["open"]), float(r["high"]), float(r["low"]), float(r["close"]), float(r["spread_avg"]) / 1000)


def candele(righe):
    gruppo, chiave = [], None
    for r in righe:
        k = r[0][:14] + "%02d" % (int(r[0][14:16]) // 15 * 15)
        if k != chiave and gruppo:
            yield chiave, gruppo
            gruppo = []
        chiave = k
        gruppo.append(r)
    if gruppo:
        yield chiave, gruppo


class Lato:
    """Un lato del mercato. I prezzi del lato vendita sono cambiati di segno, cosi' c'e' una regola sola."""

    def __init__(self, segno):
        self.segno, self.ordine, self.aperte = segno, None, []


def livelli(cime, chiusure, k, base, tolleranza, coppie):
    """Livelli ancora validi: lista di (doppio, prezzo, candela). cime e chiusure sono gia' nel verso del lato.

    chiusure copre le candele da base a k; coppie ricorda, per ogni coppia di cime, se quando si e' formata era un doppio.
    """
    dopo, m = [0.0] * len(chiusure), -math.inf          # chiusura piu' alta da ogni candela fino a oggi
    for x in range(len(chiusure) - 1, -1, -1):
        m = max(m, chiusure[x])
        dopo[x] = m
    fuori = [(0, p, j) for j, p in cime if p >= dopo[j - base]]
    for b, (j2, p2) in enumerate(cime):
        for j1, p1 in cime[:b]:
            if j2 - j1 < 8:
                break
            c = coppie.get((j1, j2))
            if c is None:
                c = coppie[(j1, j2)] = abs(p1 - p2) <= tolleranza[j2] and p1 >= max(chiusure[j1 - base:j2 + 3 - base])
            if c and max(p1, p2) >= dopo[j2 - base]:
                fuori.append((1, max(p1, p2), j2))
    return fuori


def esegui(cartella, dal, al, proporzionale):
    lati = {0: Lato(1), 1: Lato(-1)}
    cime = {0: [], 1: []}        # massimi e, cambiati di segno, minimi
    H, L, C, tolle = [], [], [], []
    saldo = inizio_giorno = 10000.0
    giorno, fermo, fatte = None, False, []
    coppie = {0: {}, 1: {}}

    def chiudi(lato, pos, prezzo, quando):
        nonlocal saldo, fermo
        guadagno = (prezzo - pos["entrata"]) * pos["lotti"] * 100
        saldo += guadagno
        fatte.append((pos["quando"], quando, lato, pos["parte"], round(guadagno, 6)))
        if saldo - inizio_giorno <= -0.02 * inizio_giorno:
            fermo = True
            for x in lati.values():
                x.ordine = None

    for nome, gruppo in candele(minuti(cartella, dal, al)):
        g = (datetime.fromisoformat(gruppo[0][0]) + timedelta(hours=2)).date()
        if g != giorno:
            giorno, inizio_giorno, fermo = g, saldo, False
        for quando, o, h, l, c, s in gruppo:
            # nel verso del lato: apertura, massimo e minimo a cui si entra; apertura, massimo e minimo a cui si esce
            vista = {0: ((o + s, h + s), (o, h, l)), 1: ((-o, -l), (-(o + s), -(l + s), -(h + s)))}
            def uscite(solo_nuove):
                for n, x in lati.items():
                    uo, uh, ul = vista[n][1]
                    for pos in list(x.aperte):
                        nuova = pos["quando"] == quando
                        if solo_nuove and not nuova:
                            continue
                        if ul <= pos["stop"]:
                            x.aperte.remove(pos); chiudi(n, pos, pos["stop"] if nuova else min(pos["stop"], uo), quando)
                        elif uh >= pos["obiettivo"]:
                            x.aperte.remove(pos); chiudi(n, pos, pos["obiettivo"], quando)
            uscite(False)
            scattati = False
            for n, x in lati.items():
                eo, eh = vista[n][0]
                if x.ordine and eh >= x.ordine["entrata"]:
                    q = x.ordine; x.ordine = None; scattati = True
                    for parte in (0, 1):
                        if q["lotti"][parte] > 0:
                            x.aperte.append({"entrata": max(q["entrata"], eo), "stop": q["stop"], "obiettivo": q["obiettivi"][parte],
                                             "lotti": q["lotti"][parte], "parte": parte, "quando": quando})
            if scattati:
                uscite(True)
        H.append(max(r[2] for r in gruppo)); L.append(min(r[3] for r in gruppo)); C.append(gruppo[-1][4])
        k, prezzo, s = len(C) - 1, C[-1], gruppo[-1][5]
        z = prezzo / 3650 if proporzionale else 1.0
        tolle += [0.0]
        if k >= 2:
            tolle[k - 2] = 3.0 * z                      # la tolleranza e' quella del momento in cui si conferma la seconda cima
        j = k - 2
        if j >= 2:
            if H[j] > max(H[j - 2], H[j - 1], H[j + 1], H[j + 2]):
                cime[0].append((j, H[j]))
            if L[j] < min(L[j - 2], L[j - 1], L[j + 1], L[j + 2]):
                cime[1].append((j, -L[j]))
        for n, x in lati.items():
            if x.ordine and x.segno * prezzo > x.ordine["livello"]:
                x.ordine = None
        roma = datetime.fromisoformat(gruppo[-1][0]).replace(tzinfo=timezone.utc).astimezone(ROMA)
        if fermo or s > 0.60 or (roma.weekday() == 4 and roma.hour >= 20):
            continue
        for n, x in lati.items():
            if x.aperte:
                continue
            base = max(0, k - 500)
            chiusure = [x.segno * v for v in C[base:]]
            trovati = livelli([q for q in cime[n][-300:] if q[0] >= base], chiusure, k, base, tolle, coppie[n])
            if not trovati:
                continue
            p = x.segno * prezzo
            doppio, lv, i = min(trovati, key=lambda v: (-v[0], v[1] - p, -v[2]))
            entrata = lv + 0.5 * z + s
            opposte = [q for q in cime[1 - n] if q[0] < i]
            if not opposte:
                continue
            stop = -opposte[-1][1] - 0.5 * z            # le cime dell'altro lato hanno il segno opposto
            d = entrata - stop
            acquisto = p + s if n == 0 else p
            if not (10 * z <= d <= 35 * z and entrata - acquisto >= 1.0 * z):
                continue
            if x.ordine and abs(lv - x.ordine["livello"]) <= 3.0 * z:
                continue
            lontani = [v[1] - entrata for v in trovati if v[1] - entrata >= 3 * d]
            lotti = [math.floor(saldo * 0.01 * quota / (d * 100) * 100 + 1e-7) / 100 for quota in (0.6, 0.4)]
            if max(lotti) > 0:
                x.ordine = {"livello": lv, "entrata": entrata, "stop": stop, "lotti": lotti,
                            "obiettivi": (entrata + 0.65 * d, entrata + (min(lontani) if lontani else 4 * d))}
    return fatte, saldo


if __name__ == "__main__":
    import numpy as np
    import oro
    cartella, archivio, dal, al = sys.argv[1:5]
    prop = len(sys.argv) > 5
    fatte, saldo = esegui(cartella, dal, al, prop)
    ops, _, conto = oro.simula(oro.carica(archivio, dal, al), prop, False)
    ore = lambda m: str(np.datetime64(int(m), "m")).replace("T", " ") + ":00"
    prime = sorted((ore(r[0]), ore(r[1]), int(r[2]), int(r[3]), round(float(r[7]), 6)) for r in ops)
    seconde = sorted(fatte)
    uguali = sum(a[:4] == b[:4] and abs(a[4] - b[4]) < 1e-3 for a, b in zip(prime, seconde))
    print(f"{'V34' if prop else 'V33'} {dal} - {al}: operazioni {len(prime)} e {len(seconde)}, uguali {uguali} | conto {conto[-1]:.2f} e {saldo:.2f} |",
          "COINCIDONO" if uguali == len(prime) == len(seconde) and abs(conto[-1] - saldo) < 0.05 else "DIVERSI")
    if uguali != len(prime):
        for a, b in zip(prime, seconde):
            if a[:4] != b[:4] or abs(a[4] - b[4]) >= 1e-3:
                print("prima differenza:", a, b)
                break
