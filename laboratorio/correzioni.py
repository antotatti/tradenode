#!/usr/bin/env python3
"""Secondo giro: le correzioni V21-V29 descritte nel protocollo."""
import numpy as np

import apprendimento as ap
from motore import Cambi
from versioni import _pesi, liquidita_resa, media, resa, v14, volatilita


def filtro_mercato(m, n=200):
    """Vero nei giorni in cui l'S&P 500 chiude sopra la sua media a 200 giorni."""
    j = m.f["spy"]
    return m.F["C"][:, j] > media(m.F["C"], n)[:, j]


def con_filtro(m, dec):
    acceso = filtro_mercato(m)
    return {t: (w if acceso[t] else np.zeros_like(w)) for t, w in dec.items()}


def v21(m):
    C = m.F["C"]
    j = m.f["spy"]
    ore = (63, 126, 189, 252)
    R = np.column_stack([resa(C, n)[:, j] - liquidita_resa(m.rf, n) for n in ore])
    dec = {t: _pesi(C.shape[1], [j], (R[t] > 0).mean())
           for t in np.where(m.fine_mese & np.isfinite(R).all(1))[0]}
    return dec, min(dec)


def v22(m):
    dec, i = v14(m)
    return con_filtro(m, dec), i


def v23(m, n=20, soglia=40):
    vol = volatilita(m.A["C"], 252)
    dec, ho = {}, []
    for t in np.where(m.fine_mese)[0]:
        c = np.where(m.investibili[t] & np.isfinite(vol[t]))[0]
        if len(c) < n:
            continue
        ordine = c[np.argsort(vol[t, c], kind="stable")]
        larghi = set(ordine[:soglia].tolist())
        tieni = [j for j in ho if j in larghi]
        entra = [int(j) for j in ordine if j not in set(tieni)][:n - len(tieni)]
        dec[t] = Cambi(tieni, entra)
        ho = tieni + entra
    return dec, min(dec)


def esempi_a_rischio(m, X, nomi, quando):
    """Come gli esempi del primo giro, ma il risultato e' il rendimento in piu' rispetto al rischio di mercato del
    titolo (beta), diviso per la sua agitazione, e poi messo in classifica."""
    O, C = m.A["E"], m.A["C"]
    vol = volatilita(C, 252)
    beta = np.clip(X["_beta_vero"], 0.0, 3.0)
    date = np.where(quando)[0]
    righe, ris, chi, noto = [], [], [], []
    for a, b in zip(date[:-1], date[1:]):
        c = np.where(m.investibili[a] & np.isfinite(vol[a]) & np.isfinite(beta[a]))[0]
        if len(c) < 50 or b + 1 >= m.T:
            continue
        with np.errstate(all="ignore"):
            y = O[b + 1, c] / O[a + 1, c] - 1
        buoni = np.isfinite(y)
        c, y = c[buoni], y[buoni]
        z = (y - beta[a, c] * y.mean()) / vol[a, c]
        righe.append(np.column_stack([X[k][a, c] for k in nomi]))
        ris.append((np.argsort(np.argsort(z)) / max(1, len(z) - 1) - 0.5).astype(np.float32))
        chi.append(np.full(len(c), a))
        noto.append(np.full(len(c), b + 1))
    return np.vstack(righe), np.concatenate(ris), np.concatenate(chi), np.concatenate(noto)


def beta_vero(m):
    C = m.A["C"]
    r = resa(C, 1)
    spy = resa(m.F["C"], 1)[:, m.f["spy"]]
    s = np.repeat(spy[:, None], C.shape[1], 1)
    cov = ap.mobile(r * s, 252, "mean") - ap.mobile(r, 252, "mean") * ap.mobile(s, 252, "mean")
    return cov / ap.mobile(spy[:, None], 252, "var")


def ciclo_a_rischio(m, X, diario=None, anni_studio=ap.ANNI_DI_STUDIO):
    """Stesso ciclo prevedi-confronta-correggi, con alberi e lineare insieme e il nuovo obiettivo."""
    nomi = [k for k in X if not k.startswith("_")]
    return ap.ciclo(m, X, nomi, m.fine_mese, ["alberi", "lineare"], diario, anni_studio, esempi_a_rischio)


def solo_calme(m, P, quante=150):
    vol = volatilita(m.A["C"], 252)
    Q = np.full(P.shape, np.nan)
    for t in np.where(m.fine_mese)[0]:
        c = np.where(m.investibili[t] & np.isfinite(vol[t]) & np.isfinite(P[t]))[0]
        k = c[np.argsort(vol[t, c], kind="stable")[:quante]]
        Q[t, k] = P[t, k]
    return Q
