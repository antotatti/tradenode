#!/usr/bin/env python3
"""Quarto giro: la regola di breakout sull'oro a 15 minuti vista in un video (V33 e V34).

Le regole sono scritte in PROTOCOLLO.md, "Quarto giro". Qui c'e' solo il calcolo.

Uso:
  python3 oro.py prepara <cartella con XAUUSDm_M1_AAAA.csv.gz> <uscita.npz>
  python3 oro.py conta   <oro.npz>                      sceglie la lettura ambigua contando le operazioni
  python3 oro.py prova   <oro.npz> <allenamento.npz> [ultimi anni .npz]

I prezzi dell'archivio sono in lettera "bid": chi compra paga bid + spread, chi vende incassa il bid.
"""
import glob
import json
import os
import sys

import numpy as np
from numba import njit

QUI = os.path.dirname(os.path.abspath(__file__))
PREZZO_VIDEO = 3650.0
# buffer entrata, buffer stop, tolleranza doppi, stop minimo, stop massimo, distanza minima dal prezzo, soglia sostituzione
SOGLIE = np.array([0.50, 0.50, 3.00, 10.0, 35.0, 1.00, 3.00])
SPREAD_MASSIMO = 0.60
INDIETRO = 500
DISTANZA_DOPPI = 8


# ---------------------------------------------------------------- dati

def prepara(cartella, uscita):
    import pandas as pd
    pezzi = []
    for f in sorted(glob.glob(os.path.join(cartella, "XAUUSDm_M1_*.csv.gz"))):
        d = pd.read_csv(f, usecols=["time_utc", "open", "high", "low", "close", "spread_avg"])
        d["time_utc"] = pd.to_datetime(d["time_utc"], utc=True)
        pezzi.append(d)
    d = pd.concat(pezzi, ignore_index=True).sort_values("time_utc").drop_duplicates("time_utc")
    v = d[["open", "high", "low", "close"]].to_numpy(float)
    assert (v[:, 1] >= v.max(1) - 1e-9).all() and (v[:, 2] <= v.min(1) + 1e-9).all(), "massimi o minimi impossibili"
    minuto = (d["time_utc"].astype("int64") // (60 * 10 ** (9 if d["time_utc"].dt.unit == "ns" else 6 if d["time_utc"].dt.unit == "us" else 0))).to_numpy()
    roma = d["time_utc"].dt.tz_convert("Europe/Rome")
    # venerdi' dopo le 20 italiane (e sabato e domenica prima della riapertura): niente ordini nuovi
    tardi = ((roma.dt.weekday == 4) & (roma.dt.hour >= 20)).to_numpy()
    np.savez_compressed(uscita, minuto=minuto, o=v[:, 0], h=v[:, 1], l=v[:, 2], c=v[:, 3],
                        s=d["spread_avg"].to_numpy(float) / 1000.0, tardi=tardi)
    print("minuti", len(d), d["time_utc"].iloc[0], d["time_utc"].iloc[-1])


def carica(percorso, dal=None, al=None, k_spread=1.0):
    z = np.load(percorso)
    m = z["minuto"]
    a = 0 if dal is None else int(np.searchsorted(m, np.datetime64(dal, "m").astype("int64")))
    b = len(m) if al is None else int(np.searchsorted(m, np.datetime64(al, "m").astype("int64") + 1440))
    return {"minuto": m[a:b], "o": z["o"][a:b], "h": z["h"][a:b], "l": z["l"][a:b], "c": z["c"][a:b],
            "s": z["s"][a:b] * k_spread, "s_vero": z["s"][a:b], "tardi": z["tardi"][a:b]}


def quarti(d):
    """Raggruppa i minuti in candele da 15; restituisce l'inizio di ogni candela nei minuti."""
    q = d["minuto"] // 15
    return np.append(np.flatnonzero(np.append(True, q[1:] != q[:-1])), len(q)).astype(np.int64)


# ---------------------------------------------------------------- motore

@njit(cache=True)
def _simula(minuto, o, h, l, c, s, s_vero, tardi, ini, soglie, proporzionale, avanti, capitale, rischio, perdita_giorno, lotto_minimo):
    """Una passata completa. Restituisce operazioni e conto a fine giornata.

    lato 0 = acquisto, lato 1 = vendita. parte 0 = A (obiettivo corto), parte 1 = B (obiettivo lungo).
    """
    K = len(ini) - 1
    MAX = 4000
    # livelli attivi: [lato][n] -> prezzo, candela, doppio, candela piu' vecchia (nei doppi la prima delle due)
    liv_p = np.zeros((2, MAX)); liv_i = np.zeros((2, MAX), np.int64); liv_d = np.zeros((2, MAX), np.int64); liv_v = np.zeros((2, MAX), np.int64)
    liv_n = np.zeros(2, np.int64)
    # tutti i massimi (0) e minimi (1) in ordine di tempo, per lo stop
    est_p = np.zeros((2, K + 1)); est_i = np.zeros((2, K + 1), np.int64); est_n = np.zeros(2, np.int64)
    H = np.zeros(K); L = np.zeros(K); C = np.zeros(K)
    # ordini in attesa e posizioni
    att = np.zeros(2, np.bool_); a_liv = np.zeros(2); a_ent = np.zeros(2); a_sl = np.zeros(2)
    a_tp = np.zeros((2, 2)); a_lotti = np.zeros((2, 2)); a_q = np.zeros(2, np.int64); a_dop = np.zeros(2, np.int64)
    pos = np.zeros((2, 2), np.bool_); p_ent = np.zeros((2, 2)); p_sl = np.zeros((2, 2)); p_tp = np.zeros((2, 2))
    p_lotti = np.zeros((2, 2)); p_m = np.zeros((2, 2), np.int64); p_rischio = np.zeros((2, 2)); p_dop = np.zeros((2, 2), np.int64)
    ops = np.zeros((400000, 11)); n_ops = 0
    giorni = np.zeros(K + 1, np.int64); conto = np.zeros(K + 1); n_g = 0
    saldo = capitale
    giorno = (minuto[0] + 120) // 1440
    saldo_inizio = saldo
    fermo = False

    for k in range(K):
        a, b = ini[k], ini[k + 1]
        hh = h[a]; ll = l[a]; smax = s[a]
        for m in range(a + 1, b):
            if h[m] > hh: hh = h[m]
            if l[m] < ll: ll = l[m]
            if s[m] > smax: smax = s[m]
        H[k] = hh; L[k] = ll; C[k] = c[b - 1]

        # cambio di giornata: 22:00 UTC, mezzanotte sul server dei broker
        g = (minuto[a] + 120) // 1440
        if g != giorno:
            eq = saldo; ult = a - 1
            for p in range(2):
                if pos[0, p]: eq += (c[ult] - p_ent[0, p]) * p_lotti[0, p] * 100
                if pos[1, p]: eq += (p_ent[1, p] - c[ult] - s[ult]) * p_lotti[1, p] * 100
            giorni[n_g] = giorno; conto[n_g] = eq; n_g += 1
            giorno = g; saldo_inizio = saldo; fermo = False

        # serve guardare i minuti? solo se il prezzo ha toccato qualcosa
        tocca = False
        if att[0] and hh + smax >= a_ent[0]: tocca = True
        if att[1] and ll <= a_ent[1]: tocca = True
        for p in range(2):
            if pos[0, p] and (ll <= p_sl[0, p] or hh >= p_tp[0, p]): tocca = True
            if pos[1, p] and (hh + smax >= p_sl[1, p] or ll <= p_tp[1, p]): tocca = True
        if tocca:
            for m in range(a, b):
                ask_o = o[m] + s[m]; ask_h = h[m] + s[m]; ask_l = l[m] + s[m]
                for passo in range(2):
                    if passo == 1:
                        # ordini che scattano in questo minuto
                        nuovo = False
                        for lato in range(2):
                            if not att[lato]: continue
                            if lato == 0 and ask_h >= a_ent[0]:
                                prezzo = max(a_ent[0], ask_o)
                            elif lato == 1 and l[m] <= a_ent[1]:
                                prezzo = min(a_ent[1], o[m])
                            else:
                                continue
                            att[lato] = False; nuovo = True
                            for p in range(2):
                                if a_lotti[lato, p] > 0:
                                    pos[lato, p] = True; p_ent[lato, p] = prezzo; p_sl[lato, p] = a_sl[lato]
                                    p_tp[lato, p] = a_tp[lato, p]; p_lotti[lato, p] = a_lotti[lato, p]; p_m[lato, p] = m
                                    p_rischio[lato, p] = abs(a_ent[lato] - a_sl[lato]); p_dop[lato, p] = a_dop[lato]
                        if not nuovo: break
                    # uscite: prima lo stop, poi l'obiettivo
                    for lato in range(2):
                        for p in range(2):
                            if not pos[lato, p]: continue
                            appena = p_m[lato, p] == m
                            if passo == 1 and not appena: continue
                            esce = False; motivo = 0; prezzo = 0.0
                            if lato == 0:
                                if l[m] <= p_sl[0, p]:
                                    esce = True; motivo = -1; prezzo = p_sl[0, p] if appena else min(p_sl[0, p], o[m])
                                elif h[m] >= p_tp[0, p]:
                                    esce = True; motivo = 1; prezzo = p_tp[0, p]
                                guad = (prezzo - p_ent[0, p]) * p_lotti[0, p] * 100
                            else:
                                if ask_h >= p_sl[1, p]:
                                    esce = True; motivo = -1; prezzo = p_sl[1, p] if appena else max(p_sl[1, p], ask_o)
                                elif ask_l <= p_tp[1, p]:
                                    esce = True; motivo = 1; prezzo = p_tp[1, p]
                                guad = (p_ent[1, p] - prezzo) * p_lotti[1, p] * 100
                            if esce:
                                pos[lato, p] = False; saldo += guad
                                r = ops[n_ops]
                                r[0] = minuto[p_m[lato, p]]; r[1] = minuto[m]; r[2] = lato; r[3] = p; r[4] = p_ent[lato, p]; r[5] = prezzo
                                r[6] = p_lotti[lato, p]; r[7] = guad; r[8] = p_rischio[lato, p]; r[9] = motivo; r[10] = p_dop[lato, p]
                                n_ops += 1
                                if saldo - saldo_inizio <= -perdita_giorno * saldo_inizio:
                                    fermo = True; att[0] = False; att[1] = False

        # ---- fine candela: aggiorna i livelli
        prezzo = C[k]
        scala = prezzo / PREZZO_VIDEO if proporzionale else 1.0
        be, bs, tol, dmin, dmax, vicino, sost = soglie * scala
        for lato in range(2):
            n = 0
            for i in range(liv_n[lato]):
                vivo = k - liv_v[lato, i] <= INDIETRO and ((lato == 0 and prezzo <= liv_p[0, i]) or (lato == 1 and prezzo >= liv_p[1, i]))
                if vivo:
                    liv_p[lato, n] = liv_p[lato, i]; liv_i[lato, n] = liv_i[lato, i]; liv_d[lato, n] = liv_d[lato, i]; liv_v[lato, n] = liv_v[lato, i]; n += 1
            liv_n[lato] = n
        j = k - 2
        if j >= 2:
            for lato in range(2):
                if lato == 0:
                    e = H[j] > H[j - 1] and H[j] > H[j - 2] and H[j] > H[j + 1] and H[j] > H[j + 2]; v = H[j]
                else:
                    e = L[j] < L[j - 1] and L[j] < L[j - 2] and L[j] < L[j + 1] and L[j] < L[j + 2]; v = L[j]
                if not e: continue
                est_p[lato, est_n[lato]] = v; est_i[lato, est_n[lato]] = j; est_n[lato] += 1
                n = liv_n[lato]; n0 = n
                for i in range(n0):
                    if liv_d[lato, i] == 0 and j - liv_i[lato, i] >= DISTANZA_DOPPI and abs(liv_p[lato, i] - v) <= tol:
                        liv_p[lato, n] = max(v, liv_p[lato, i]) if lato == 0 else min(v, liv_p[lato, i])
                        liv_i[lato, n] = j; liv_d[lato, n] = 1; liv_v[lato, n] = liv_i[lato, i]; n += 1
                liv_p[lato, n] = v; liv_i[lato, n] = j; liv_d[lato, n] = 0; liv_v[lato, n] = j; n += 1
                liv_n[lato] = n

        # ---- ordini
        for lato in range(2):
            if att[lato] and ((lato == 0 and prezzo > a_liv[0]) or (lato == 1 and prezzo < a_liv[1])):
                att[lato] = False                       # chiusura oltre il livello senza attivare l'ordine
        if fermo or tardi[b - 1] or s_vero[b - 1] > SPREAD_MASSIMO: continue
        sp = s[b - 1]
        for lato in range(2):
            if pos[lato, 0] or pos[lato, 1]: continue
            verso = 1.0 if lato == 0 else -1.0
            usati = np.zeros(liv_n[lato], np.bool_)
            for _ in range(liv_n[lato]):
                # sceglie il livello: prima i doppi, poi il piu' vicino, poi il piu' recente
                best = -1
                for i in range(liv_n[lato]):
                    if usati[i]: continue
                    if best < 0: best = i; continue
                    di = (liv_p[lato, i] - prezzo) * verso; db = (liv_p[lato, best] - prezzo) * verso
                    if liv_d[lato, i] > liv_d[lato, best] or (liv_d[lato, i] == liv_d[lato, best] and (di < db or (di == db and liv_i[lato, i] > liv_i[lato, best]))):
                        best = i
                if best < 0: break
                usati[best] = True
                lv = liv_p[lato, best]; li = liv_i[lato, best]
                ent = lv + verso * (be + sp)
                # ultimo minimo (massimo) formato prima della candela del livello
                op = 1 - lato; q = est_n[op] - 1
                while q >= 0 and est_i[op, q] >= li: q -= 1
                buono = q >= 0
                if buono:
                    sl = est_p[op, q] - verso * bs
                    dist = (ent - sl) * verso
                    ask = prezzo + sp if lato == 0 else prezzo
                    buono = dmin <= dist <= dmax and (ent - ask) * verso >= vicino
                if buono:
                    if att[lato] and abs(lv - a_liv[lato]) <= sost: break     # stesso livello: l'ordine resta
                    lontano = np.inf
                    for i in range(liv_n[lato]):
                        dd = (liv_p[lato, i] - ent) * verso
                        if dd >= 3 * dist and dd < lontano: lontano = dd
                    if lontano == np.inf: lontano = 4 * dist
                    la = np.floor(saldo * rischio * 0.6 / (dist * 100) / lotto_minimo + 1e-9) * lotto_minimo
                    lb = np.floor(saldo * rischio * 0.4 / (dist * 100) / lotto_minimo + 1e-9) * lotto_minimo
                    if la > 0 or lb > 0:
                        att[lato] = True; a_liv[lato] = lv; a_ent[lato] = ent; a_sl[lato] = sl; a_q[lato] = k; a_dop[lato] = liv_d[lato, best]
                        a_tp[lato, 0] = ent + verso * 0.65 * dist; a_tp[lato, 1] = ent + verso * lontano
                        a_lotti[lato, 0] = la; a_lotti[lato, 1] = lb
                    break
                if not avanti: break
    giorni[n_g] = giorno; conto[n_g] = saldo; n_g += 1
    return ops[:n_ops].copy(), giorni[:n_g].copy(), conto[:n_g].copy()


def simula(d, proporzionale, avanti, capitale=10000.0, rischio=0.01, lotto_minimo=0.01, soglie=SOGLIE):
    return _simula(d["minuto"], d["o"], d["h"], d["l"], d["c"], d["s"], d["s_vero"], d["tardi"], quarti(d),
                   np.asarray(soglie, float), proporzionale, avanti, capitale, rischio, 0.02, lotto_minimo)


# ---------------------------------------------------------------- misure

def riassunto(ops, conto, capitale=10000.0):
    if len(ops) == 0:
        return {"operazioni": 0}
    g = ops[:, 7]; r = g / (ops[:, 8] * ops[:, 6] * 100)
    # guadagno per livello: A e B insieme, pesati come il rischio
    chiavi = ops[:, 0] * 2 + ops[:, 2]
    _, inv = np.unique(chiavi, return_inverse=True)
    guad = np.bincount(inv, g); risc = np.bincount(inv, ops[:, 8] * ops[:, 6] * 100); rl = guad / risc
    picco = np.maximum.accumulate(np.append(capitale, conto))
    return {"operazioni": int(len(ops)), "acquisti": int((ops[:, 2] == 0).sum()), "vendite": int((ops[:, 2] == 1).sum()), "livelli": int(len(rl)),
            "risultato": float(conto[-1] / capitale - 1), "vincenti": float((g > 0).mean()),
            "profit_factor": float(g[g > 0].sum() / -g[g < 0].sum()) if (g < 0).any() else float("inf"),
            "calo": float((1 - np.append(capitale, conto) / picco).max()),
            "r_medio": float(rl.mean()), "r_errore": float(rl.std(ddof=1) / np.sqrt(len(rl))) if len(rl) > 1 else float("nan"),
            "vincenti_A": float((g[ops[:, 3] == 0] > 0).mean()), "vincenti_B": float((g[ops[:, 3] == 1] > 0).mean()) if (ops[:, 3] == 1).any() else float("nan"),
            "r_A": float(r[ops[:, 3] == 0].mean()), "r_B": float(r[ops[:, 3] == 1].mean()) if (ops[:, 3] == 1).any() else float("nan"),
            "stop_medio": float(ops[:, 8].mean())}


VIDEO = [("2022-11-30", "2024-11-29", 478, "confronto"), ("2024-11-30", "2026-11-30", 1300, "ultimi 2 anni")]


def conta(percorso):
    """Sceglie la lettura del punto ambiguo guardando solo quante operazioni escono."""
    for avanti in (False, True):
        pezzi = []
        for dal, al, atteso, nome in VIDEO:
            ops, _, _ = simula(carica(percorso, dal, al), False, avanti)
            pezzi.append(f"{nome}: {len(ops)} operazioni (video {atteso})")
        print("passa al livello dopo" if avanti else "resta fermo su quel lato", "|", " | ".join(pezzi))


def _allinea(giorni, valori, cal):
    """Ultimo valore noto a ogni chiusura di Wall Street."""
    k = np.searchsorted(giorni, cal.astype("datetime64[D]").astype("int64"), side="right") - 1
    return np.where(k >= 0, valori[np.maximum(k, 0)], np.nan)


def oro_tenuto(d):
    """Prezzo dell'oro alla fine di ogni giornata (22:00 UTC)."""
    g = (d["minuto"] + 120) // 1440
    u = np.flatnonzero(np.append(g[1:] != g[:-1], True))
    return g[u], d["c"][u]


def confronta(ops, giorni, conto, m, d):
    """Le misure del laboratorio, contro l'S&P 500 e contro l'oro comprato e tenuto, sugli stessi giorni di borsa."""
    import motore
    cal = m.cal
    a = int(np.searchsorted(cal, np.datetime64(int(giorni[0]), "D"))); b = int(np.searchsorted(cal, np.datetime64(int(giorni[-1]), "D"), side="right")) - 1
    v = _allinea(giorni, conto, cal[a:b + 1])
    v = v / v[0]
    spy = m.F["C"][a:b + 1, m.f["spy"]]; spy = spy / spy[0]
    og, op = oro_tenuto(d); oro_v = _allinea(og, op, cal[a:b + 1]); oro_v = oro_v / oro_v[0]
    zeri = np.zeros(len(v))
    sim = {"valore": v, "inizio": a, "fine": b, "ordini": zeri, "scambi": zeri, "investito": zeri}
    return motore.pagella(sim, {"valore": spy}, m.rf), motore.pagella(sim, {"valore": oro_v}, m.rf)


def scrivi(nome, r, p=None, po=None):
    riga = (f"{nome:44s} {r['operazioni']:5d} op | conto {100*r['risultato']:+7.1f}% | calo {100*r['calo']:4.1f}% | profit factor {r['profit_factor']:.2f} | "
            f"vincenti {100*r['vincenti']:.1f}% (A {100*r['vincenti_A']:.0f}%, B {100*r['vincenti_B']:.0f}%) | per livello {r['r_medio']:+.3f} R (errore {r['r_errore']:.3f})")
    if p:
        riga += (f"\n{'':44s} all'anno {100*p['annuo']:+.1f}% | S&P 500 {100*p['annuo_rif']:+.1f}% | oro {100*po['annuo_rif']:+.1f}% | "
                 f"rischio {p['sharpe']:.2f} contro {p['sharpe_rif']:.2f} e {po['sharpe_rif']:.2f}")
    print(riga)


def prova(percorso, allenamento, ultimi=None, uscita=None):
    import dati
    from allena import condizioni
    m = dati.carica(allenamento)
    fine = str(m.cal[-1])
    esiti = {}

    def giro(nome, dal, al, prop, k, merc=None, soglie=SOGLIE):
        d = carica(percorso, dal, al, k)
        ops, g, c = simula(d, prop, False, soglie=soglie)
        r = riassunto(ops, c); p = po = None
        if merc is not None and r["operazioni"]:
            p, po = confronta(ops, g, c, merc, d)
        scrivi(nome, r, p, po)
        esiti[nome] = {**r, **({"annuo": p["annuo"], "sp500": p["annuo_rif"], "oro": po["annuo_rif"], "sharpe": p["sharpe"], "sharpe_sp500": p["sharpe_rif"],
                               "sharpe_oro": po["sharpe_rif"], "calo_sp500": p["calo_rif"], "calo_oro": po["calo_rif"]} if p else {})}
        return p, ops

    print("== I due periodi mostrati nel video (atteso: +34,5% e -10,6%)")
    for dal, al, _, nome in VIDEO:
        giro(f"V33 {nome}", dal, al, False, 1.0)
        d = carica(percorso, dal, al); _, op = oro_tenuto(d)
        print(f"{'':44s} oro comprato e tenuto negli stessi giorni: {100 * (op[-1] / op[0] - 1):+.1f}% ({op[0]:.0f} -> {op[-1]:.0f} $)")
        esiti[f"oro {nome}"] = op[-1] / op[0] - 1
    print(f"== Allenamento: 2 gennaio 2011 - {fine}")
    for sigla, prop in (("V33", False), ("V34", True)):
        p, _ = giro(f"{sigla} allenamento", "2011-01-02", fine, prop, 1.0, m)
        pr, _ = giro(f"{sigla} allenamento, spread x2,5", "2011-01-02", fine, prop, 2.5, m)
        giro(f"{sigla} allenamento, senza costi", "2011-01-02", fine, prop, 0.0, m)
        if p and pr:
            c = condizioni({"spy": p, "resistenza": pr})
            print(sigla, "condizioni", c, "PROMOSSA" if all(c.values()) else "non promossa")
            esiti[sigla + " condizioni"] = c
    if ultimi:
        u = dati.carica(ultimi)
        print("== Solo per informazione: dal 2021 al 30 novembre 2026")
        for sigla, prop in (("V33", False), ("V34", True)):
            giro(f"{sigla} 2021-2026", "2021-01-04", "2026-11-30", prop, 1.0, u)
            giro(f"{sigla} 2021-2026, senza costi", "2021-01-04", "2026-11-30", prop, 0.0, u)
    print("== Anno per anno (V34, un conto nuovo ogni anno)")
    for anno in range(2011, 2027):
        giro(f"V34 {anno}", f"{anno}-01-01", f"{anno}-12-31", True, 1.0)
    if uscita:
        with open(uscita, "w") as f:
            json.dump(esiti, f, indent=1, default=float)


if __name__ == "__main__":
    if sys.argv[1] == "prepara":
        prepara(sys.argv[2], sys.argv[3])
    elif sys.argv[1] == "conta":
        conta(sys.argv[2])
    elif sys.argv[1] == "prova":
        prova(sys.argv[2], sys.argv[3], sys.argv[4] if len(sys.argv) > 4 else None, os.path.join(QUI, "risultati", "oro_video.json"))
