#!/usr/bin/env python3
"""Le versioni a regola fissa del primo giro (V01-V16). I valori sono quelli degli studi citati nel protocollo.

Ogni funzione restituisce (decisioni, primo giorno utile): decisioni[t] = pesi decisi alla chiusura di t.
"""
import numpy as np

COSTO_FONDI = 0.0005
COSTO_AZIONI = 0.0010


def media(C, n):
    """Media degli ultimi n giorni (NaN finche' non ci sono tutti)."""
    X = np.where(np.isfinite(C), C, 0.0)
    ok = np.isfinite(C).astype(float)
    s = np.cumsum(np.vstack([np.zeros((1, C.shape[1])), X]), 0)
    k = np.cumsum(np.vstack([np.zeros((1, C.shape[1])), ok]), 0)
    M = np.full(C.shape, np.nan)
    pieni = (k[n:] - k[:-n]) == n
    M[n - 1:] = np.where(pieni, (s[n:] - s[:-n]) / n, np.nan)
    return M


def resa(C, da, a=0):
    """Rendimento tra t-da e t-a."""
    R = np.full(C.shape, np.nan)
    fine = C[da - a:len(C) - a] if a else C[da:]
    with np.errstate(all="ignore"):
        R[da:] = fine / C[:-da] - 1
    return R


def liquidita_resa(rf, n):
    s = np.cumsum(np.log1p(rf))
    R = np.full(len(rf), np.nan)
    R[n:] = np.expm1(s[n:] - s[:-n])
    return R


def _pesi(N, scelti, w=None):
    x = np.zeros(N)
    if len(scelti):
        x[list(scelti)] = (1.0 / len(scelti)) if w is None else w
    return x


# ------------------------------------------------------------ fondi

def sopra_media(m, nome, n=200):
    C = m.F["C"]
    j = m.f[nome]
    M = media(C, n)
    dec = {t: _pesi(C.shape[1], [j] if C[t, j] > M[t, j] else [])
           for t in np.where(m.fine_mese & np.isfinite(M[:, j]))[0]}
    return dec, min(dec)


def v01(m):
    return sopra_media(m, "spy")


def v02(m):
    return sopra_media(m, "qqq")


def v03(m):
    C = m.F["C"]
    j = m.f["spy"]
    R, L = resa(C, 252)[:, j], liquidita_resa(m.rf, 252)
    dec = {t: _pesi(C.shape[1], [j] if R[t] > L[t] else []) for t in np.where(m.fine_mese & np.isfinite(R))[0]}
    return dec, min(dec)


def v04(m, obiettivo=0.15, n=21):
    C = m.F["C"]
    j = m.f["spy"]
    r = resa(C, 1)[:, j]
    dec = {}
    for t in np.where(m.fine_settimana)[0]:
        if t >= n:
            vol = r[t - n + 1:t + 1].std(ddof=1) * np.sqrt(252)
            dec[t] = _pesi(C.shape[1], [j], min(1.0, obiettivo / vol))
    return dec, min(dec)


def v05(m):
    """In borsa nell'ultimo giorno del mese e nei primi tre del successivo."""
    C = m.F["C"]
    j = m.f["spy"]
    T = m.T
    mese = m.cal.astype("datetime64[M]")
    dentro = np.zeros(T, bool)
    fm = np.where(m.fine_mese)[0]
    for t in fm:
        dentro[t:min(T, t + 4)] = True
    # il primo mese dell'archivio e l'ultimo (incompleto) non contano come "fine mese" se mancano i giorni dopo
    dec = {}
    prima = None
    for t in range(21, T - 1):
        ora = bool(dentro[t + 1]) and mese[t + 1] is not None
        if ora != prima:
            dec[t] = _pesi(C.shape[1], [j] if ora else [])
            prima = ora
    return dec, min(dec)


def rsi(c, n):
    """RSI di Wilder."""
    d = np.diff(c, prepend=c[0])
    su, giu = np.maximum(d, 0), np.maximum(-d, 0)
    a = b = 0.0
    R = np.full(len(c), np.nan)
    for t in range(1, len(c)):
        if t <= n:
            a += su[t] / n
            b += giu[t] / n
        else:
            a = (a * (n - 1) + su[t]) / n
            b = (b * (n - 1) + giu[t]) / n
        if t >= n:
            R[t] = 100.0 if b == 0 else 100 - 100 / (1 + a / b)
    return R


def v06(m):
    C = m.F["C"]
    j = m.f["spy"]
    M200, M5, R = media(C, 200)[:, j], media(C, 5)[:, j], rsi(C[:, j], 2)
    dec, dentro = {}, False
    inizio = 199
    dec[inizio] = _pesi(C.shape[1], [])
    for t in range(inizio, m.T):
        c = C[t, j]
        if not dentro and c > M200[t] and R[t] < 10:
            dentro = True
            dec[t] = _pesi(C.shape[1], [j])
        elif dentro and c > M5[t]:
            dentro = False
            dec[t] = _pesi(C.shape[1], [])
    return dec, inizio


def v07(m):
    C = m.F["C"]
    s, e, b = m.f["spy"], m.f["efa"], m.f["ief"]
    R, L = resa(C, 252), liquidita_resa(m.rf, 252)
    dec = {}
    for t in np.where(m.fine_mese & np.isfinite(R[:, e]) & np.isfinite(R[:, b]))[0]:
        meglio = s if R[t, s] >= R[t, e] else e
        dec[t] = _pesi(C.shape[1], [meglio if R[t, meglio] > L[t] else b])
    return dec, min(dec)


def v08(m, n=210):
    C = m.F["C"]
    js = [m.f[x] for x in ("spy", "efa", "ief", "dbc", "vnq")]
    M = media(C, n)
    dec = {}
    for t in np.where(m.fine_mese & np.isfinite(M[:, m.f["ief"]]) & np.isfinite(M[:, m.f["efa"]]))[0]:
        dec[t] = _pesi(C.shape[1], [j for j in js if np.isfinite(M[t, j]) and C[t, j] > M[t, j]], 0.2)
    return dec, min(dec)


def _settori(m, filtro):
    from dati import SETTORI
    C = m.F["C"]
    js = np.array([m.f[x] for x in SETTORI])
    R = resa(C, 252, 21)
    M = media(C, 200)[:, m.f["spy"]]
    dec = {}
    for t in np.where(m.fine_mese & np.isfinite(R[:, js]).all(1))[0]:
        primi = js[np.argsort(-R[t, js])[:3]]
        dec[t] = _pesi(C.shape[1], [] if (filtro and C[t, m.f["spy"]] <= M[t]) else primi)
    return dec, min(dec)


def v09(m):
    return _settori(m, False)


def v10(m):
    return _settori(m, True)


# ------------------------------------------------------------ azioni

def _primi(m, punteggio, quando, n=20, ammessi=None):
    """Ogni volta le n azioni con il punteggio piu' alto tra quelle investibili quel giorno."""
    N = m.A["C"].shape[1]
    dec = {}
    for t in np.where(quando)[0]:
        ok = m.investibili[t] & np.isfinite(punteggio[t])
        if ammessi is not None:
            ok &= ammessi[t]
        c = np.where(ok)[0]
        if len(c) >= n:
            dec[t] = _pesi(N, c[np.argsort(-punteggio[t, c], kind="stable")[:n]])
    return dec, min(dec)


def volatilita(C, n):
    import pandas as pd
    r = resa(C, 1)
    return pd.DataFrame(r).rolling(n, min_periods=int(n * 0.9)).std().values


def v11(m):
    return _primi(m, resa(m.A["C"], 252, 21), m.fine_mese)


def v12(m):
    import pandas as pd
    C = m.A["C"]
    mx = pd.DataFrame(C).rolling(252, min_periods=240).max().values
    return _primi(m, C / mx, m.fine_mese)


def v13(m):
    return _primi(m, -resa(m.A["C"], 5), m.fine_settimana)


def v14(m):
    return _primi(m, -volatilita(m.A["C"], 252), m.fine_mese)


def v15(m):
    import pandas as pd
    V = pd.DataFrame(m.A["VAL"] / m.A["C"])
    with np.errstate(all="ignore"):
        rapporto = V.rolling(5, min_periods=5).mean().values / V.rolling(60, min_periods=40).median().values
    return _primi(m, rapporto, m.fine_mese)


def v16(m):
    C = m.A["C"]
    vol = volatilita(C, 252)
    calmi = np.zeros(C.shape, bool)
    for t in np.where(m.fine_mese)[0]:
        c = np.where(m.investibili[t] & np.isfinite(vol[t]))[0]
        calmi[t, c[np.argsort(vol[t, c], kind="stable")[:100]]] = True
    return _primi(m, resa(C, 252, 21), m.fine_mese, ammessi=calmi)


def media_titoli(m, quando=None):
    """Riferimento: tutte le azioni investibili in parti uguali, ribilanciate ogni mese."""
    N = m.A["C"].shape[1]
    quando = m.fine_mese if quando is None else quando
    return {t: _pesi(N, np.where(m.investibili[t])[0]) for t in np.where(quando)[0]}


ELENCO = {
    "V01": ("S&P 500 sopra la media a 200 giorni", "fondi", v01),
    "V02": ("Nasdaq 100 sopra la media a 200 giorni", "fondi", v02),
    "V03": ("S&P 500 con andamento a 12 mesi positivo", "fondi", v03),
    "V04": ("S&P 500 con volatilita' controllata", "fondi", v04),
    "V05": ("S&P 500 solo a fine mese", "fondi", v05),
    "V06": ("S&P 500 ribassi brevi (RSI 2)", "fondi", v06),
    "V07": ("USA o mondo, altrimenti obbligazioni", "fondi", v07),
    "V08": ("Cinque investimenti sopra la media", "fondi", v08),
    "V09": ("3 settori migliori", "fondi", v09),
    "V10": ("3 settori migliori con filtro", "fondi", v10),
    "V11": ("20 azioni migliori su 12 mesi", "azioni", v11),
    "V12": ("20 azioni vicine al massimo annuale", "azioni", v12),
    "V13": ("20 azioni peggiori della settimana", "azioni", v13),
    "V14": ("20 azioni meno agitate", "azioni", v14),
    "V15": ("20 azioni con volume anomalo", "azioni", v15),
    "V16": ("20 azioni calme e in salita", "azioni", v16),
}
