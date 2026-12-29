#!/usr/bin/env python3
"""Doppio controllo della diretta: un secondo programma che parte dai file grezzi dell'archivio.

Rifa' a modo suo quello che diretta.py ha appena scritto: i 150 titoli piu' calmi, la scelta dei 20, il filtro sul
mercato, il guadagno del mese, l'S&P 500, la media degli stessi titoli e la quota di previsioni giuste.
L'unica cosa che non rifa' e' l'allenamento (scikit-learn): prende le previsioni dal file e ne controlla le conseguenze.

Uso: python3 doppio_controllo_diretta.py <cartella archivio> <cartella della diretta>
"""
import bisect
import csv
import datetime as dt
import json
import math
import os
import sys

import motore_b
from doppio_controllo import agitazione, leggi, scambiato

QUI = os.path.dirname(os.path.abspath(__file__))


def righe_del(cartella, giorno):
    with open(os.path.join(cartella, "previsioni", giorno + ".csv"), encoding="utf-8") as f:
        return list(csv.DictReader(f))


def nome_di_oggi(prezzi, giorno, riga):
    """La sigla con cui l'archivio chiama oggi il titolo scritto quel giorno."""
    n, v = riga["titolo"], float(riga["scambiato"])
    if n in prezzi and giorno in prezzi[n]:
        return n
    uguali = [k for k, s in prezzi.items() if v > 0 and giorno in s and s[giorno][2] and abs(s[giorno][2] / v - 1) < 1e-6]
    return uguali[0] if len(uguali) == 1 else None


def tassi(giorni):
    """Quanto rende ogni giorno la liquidita'; dopo la fine della tabella vale l'ultimo tasso conosciuto."""
    t = {r["data"]: float(r["liquidita"]) for r in csv.DictReader(open(os.path.join(QUI, "dati_fissi", "liquidita.csv")))}
    date = sorted(t)

    def quanti(a, b):
        return (dt.date.fromisoformat(b) - dt.date.fromisoformat(a)).days

    def indice(g):
        if g > date[-1]:
            return t[date[-1]] * math.exp(math.log(t[date[-1]] / t[date[-20]]) / quanti(date[-20], date[-1]) * quanti(date[-1], g))
        return t[date[bisect.bisect_right(date, g) - 1]]
    v = [indice(g) for g in giorni]
    return [0.0] + [b / a - 1 for a, b in zip(v, v[1:])]


def pendenza(serie, spy, giorni, k):
    """Quanto si muove il titolo quando l'S&P 500 si muove di 1, sugli ultimi 252 giorni (tra 0 e 3)."""
    r, rs, s = [], [], []
    for i in range(k - 251, k + 1):
        m = spy[giorni[i]][1] / spy[giorni[i - 1]][1] - 1
        s.append(m)
        a, b = serie.get(giorni[i - 1]), serie.get(giorni[i])
        if a and b:
            r.append(b[1] / a[1] - 1)
            rs.append(r[-1] * m)
    ms = sum(s) / len(s)
    var = sum((x - ms) ** 2 for x in s) / (len(s) - 1)
    return min(3.0, max(0.0, (sum(rs) / len(rs) - sum(r) / len(r) * ms) / var))


def posti(v):
    """Voto da 0 a 1 secondo il posto in classifica."""
    ordine = sorted(range(len(v)), key=lambda i: (v[i], i))
    fuori = [0.0] * len(v)
    for posto, i in enumerate(ordine):
        fuori[i] = posto / (len(v) - 1)
    return fuori


def controlla(archivio, cartella):
    reg = json.load(open(os.path.join(cartella, "registro.json"), encoding="utf-8"))
    mesi = reg["mesi"]
    nuovo, oggi = mesi[-1], mesi[-1]["decisione"]
    prezzi, periodi, fermi = leggi(archivio, mesi[0]["decisione"], oggi)
    spy = prezzi["SPY"]
    giorni = sorted(spy)
    t = len(giorni) - 1
    esiti = []

    def di(nome, vero, dettaglio=""):
        esiti.append(bool(vero))
        print(("ok      " if vero else "DIVERSO ") + nome + ("  " + dettaglio if dettaglio else ""))

    # 1) i titoli calmi, la classifica e la scelta
    di("l'ultimo giorno dei prezzi e' quello della decisione", giorni[t] == oggi, oggi)
    righe = righe_del(cartella, oggi)
    agit = {r["titolo"]: agitazione(prezzi[r["titolo"]], giorni, t) for r in righe}
    calmi = sorted(agit, key=lambda n: (agit[n], n))[:150]
    scritti = {r["titolo"] for r in righe if r["calma"] == "1"}
    di("i 150 titoli piu' calmi", set(calmi) == scritti, "%d in comune su %d" % (len(set(calmi) & scritti), len(scritti)))
    classifica = [n for _, n in sorted((-float(r["previsione"]), r["titolo"]) for r in righe if r["titolo"] in calmi)]
    ho = []
    if len(mesi) > 1:
        prima = mesi[-2]
        per_nome = {r["titolo"]: r for r in righe_del(cartella, prima["decisione"])}
        ho = [nome_di_oggi(prezzi, prima["decisione"], per_nome[n]) for n in prima["tieni"] + prima["entra"]]
    ultimi = [spy[g][1] for g in giorni[t - 199:t + 1]]
    acceso = ultimi[-1] > sum(ultimi) / 200
    tieni = [n for n in ho if n in classifica[:40]] if acceso else []
    entra = [n for n in classifica if n not in tieni][:20 - len(tieni)] if acceso else []
    di("filtro sul mercato", acceso == nuovo["investito"], "S&P 500 %+.1f%% rispetto alla media a 200 giorni" % (100 * (ultimi[-1] * 200 / sum(ultimi) - 1)))
    di("i 20 titoli scelti", set(tieni) == set(nuovo["tieni"]) and entra == nuovo["entra"], "%d restano, %d entrano" % (len(tieni), len(entra)))
    chiusi = [x for x in mesi[:-1]]
    if not chiusi or not chiusi[-1]["esito"]:
        return all(esiti)

    # 2) il conto dall'inizio
    class Riga(dict):
        def __missing__(self, k):
            return None
    ap = [Riga({n: s[g][0] for n, s in prezzi.items() if g in s}) for g in giorni]
    ch = [Riga({n: s[g][1] for n, s in prezzi.items() if g in s}) for g in giorni]
    dec, medie, nomi, compra = {}, {}, {}, {}
    for x in chiusi:
        g = x["decisione"]
        e = bisect.bisect_left(giorni, x["vale_da"])
        k = bisect.bisect_left(giorni, g)
        nomi[g] = {r["titolo"]: nome_di_oggi(prezzi, g, r) for r in righe_del(cartella, g)}
        compra[g] = e
        dec[e - 1] = ({nomi[g][n] for n in x["tieni"]} - {None}, [nomi[g][n] for n in x["entra"] if nomi[g][n]])
        tutti = [n for n, p in periodi.items() if n in prezzi and g in prezzi[n] and (n, g) not in fermi and any(a <= g < b for a, b in p)]
        tutti = [n for n in tutti if (scambiato(prezzi[n], giorni, k) or 5e6) >= 5e6]
        medie[e - 1] = {n: 1 / len(tutti) for n in tutti}
    liq = tassi(giorni)
    inizio = min(dec)
    ultimo = chiusi[-1]
    da = inizio if len(chiusi) == 1 else bisect.bisect_left(giorni, ultimo["decisione"])
    for nome, chiave, piano, costo in (("guadagno dell'algoritmo", "algoritmo", dec, 0.001), ("guadagno dell'S&P 500", "sp500", {inizio: {"SPY": 1.0}}, 0.0005),
                                       ("guadagno della media dei titoli", "media", medie, 0.001)):
        v = motore_b.conto(ap, ch, piano, costo, liq, inizio, t)
        mio, suo = v[-1] / v[da - inizio] - 1, ultimo["esito"][chiave]
        di(nome, abs(mio - suo) < 2e-4, "%.3f%% contro %.3f%%" % (100 * mio, 100 * suo))

    # 3) le previsioni giuste
    g = ultimo["decisione"]
    k, e = bisect.bisect_left(giorni, g), compra[g]
    dati = []
    for r in righe_del(cartella, g):
        n = nomi[g][r["titolo"]]
        if n is None or giorni[e] not in prezzi[n]:
            continue
        fine = next(prezzi[n][giorni[i]][1] for i in range(t, e - 1, -1) if giorni[i] in prezzi[n])
        dati.append((n, float(r["previsione"]), fine / prezzi[n][giorni[e]][0] - 1))
    dati.sort()
    media = sum(x[2] for x in dati) / len(dati)
    voti = posti([(x[2] - pendenza(prezzi[x[0]], spy, giorni, k) * media) / agitazione(prezzi[x[0]], giorni, k) for x in dati])
    centro = sum(x[1] for x in dati) / len(dati)
    giuste = sum((x[1] - centro > 1e-4) == (v - 0.5 > 1e-4) for x, v in zip(dati, voti)) / len(dati)
    di("previsioni giuste", abs(giuste - ultimo["esito"]["giuste"]) < 0.005, "%.2f%% contro %.2f%% su %d" % (100 * giuste, 100 * ultimo["esito"]["giuste"], len(dati)))
    return all(esiti)


if __name__ == "__main__":
    bene = controlla(sys.argv[1], sys.argv[2])
    print("COINCIDONO" if bene else "I due programmi non sono d'accordo: non si salva niente.")
    raise SystemExit(0 if bene else 1)
