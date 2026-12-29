#!/usr/bin/env python3
"""L'algoritmo che impara: prevedi, confronta con quello che e' successo, correggi, ripeti.

Ogni inizio d'anno riparte da zero e studia TUTTI gli anni gia' passati (errori compresi), poi prevede
l'anno nuovo senza vederlo. Un esempio entra nello studio solo quando il suo risultato e' gia' noto.

Le informazioni di ogni titolo sono trasformate in una classifica tra i titoli dello stesso giorno
(da -0,5 a +0,5): cosi' l'algoritmo impara "chi fara' meglio degli altri", non "la borsa salira'".
"""
import numpy as np

from versioni import _pesi, media, resa, volatilita

ANNI_DI_STUDIO = 5
ESEMPI_MINIMI = 5000


def classifica(X, ok):
    """Classifica per giorno tra -0,5 e +0,5; dove manca il dato 0 (la meta')."""
    import pandas as pd
    Y = pd.DataFrame(np.where(ok & np.isfinite(X), X, np.nan)).rank(axis=1, pct=True).values - 0.5
    return np.where(np.isfinite(Y), Y, 0.0).astype(np.float32)


def mobile(X, n, cosa, minimo=None):
    import pandas as pd
    r = pd.DataFrame(X).rolling(n, min_periods=minimo or int(n * 0.9))
    return getattr(r, cosa)().values


def informazioni(m):
    """Tutto quello che si sa di ogni azione alla chiusura del giorno t."""
    A = m.A
    O, H, L, C = A["O"], A["H"], A["L"], A["C"]
    T, N = C.shape
    ok = m.investibili
    ieri = np.vstack([np.full((1, N), np.nan), C[:-1]])
    with np.errstate(all="ignore"):
        r1 = C / ieri - 1
        notte = O / ieri - 1
        giorno = C / O - 1
        chiusura_nel_range = (C - L) / np.where(H > L, H - L, np.nan)
        ampiezza = (H - L) / C
        volume = A["VAL"] / C
        shock1 = volume / mobile(volume, 60, "median", 40)
        shock5 = mobile(volume, 5, "mean", 5) / mobile(volume, 60, "median", 40)
        spy = m.F["C"][:, m.f["spy"]]
        rs = np.append(np.nan, spy[1:] / spy[:-1] - 1)
        # beta a 252 giorni rispetto all'S&P 500
        rs2 = np.repeat(rs[:, None], N, 1)
        cov = mobile(r1 * rs2, 252, "mean") - mobile(r1, 252, "mean") * mobile(rs2, 252, "mean")
        beta = cov / mobile(rs[:, None], 252, "var")
        ill = mobile(np.abs(r1) / A["VAL"], 21, "mean")
        # stesso mese negli anni passati (Heston, Sadka 2008): media dei rendimenti a 21 giorni di 1-5 anni fa
        r21 = resa(C, 21)
        stag = np.nanmean(np.stack([np.vstack([np.full((252 * k - 21, N), np.nan), r21[:T - (252 * k - 21)]])
                                    for k in (1, 2, 3)]), 0)
    X = {
        "andamento_12_1": resa(C, 252, 21), "andamento_6_1": resa(C, 126, 21), "andamento_1m": r21,
        "andamento_1s": resa(C, 5), "andamento_1g": r1, "notte_1g": notte, "giorno_1g": giorno,
        "chiusura_nel_range": chiusura_nel_range,
        "ampiezza_rel": ampiezza / mobile(ampiezza, 21, "mean"),
        "massimo_annuale": C / mobile(C, 252, "max"), "minimo_annuale": C / mobile(C, 252, "min"),
        "sopra_media_50": C / media(C, 50), "sopra_media_200": C / media(C, 200),
        "agitazione_1m": volatilita(C, 21), "agitazione_3m": volatilita(C, 63), "agitazione_12m": volatilita(C, 252),
        "giorno_migliore_1m": mobile(r1, 21, "max"), "giorno_peggiore_1m": mobile(r1, 21, "min"),
        "volume_1g": shock1, "volume_1s": shock5, "dimensione": mobile(A["VAL"], 60, "median", 40),
        "illiquidita": ill, "beta": beta,
        "notti_1m": mobile(notte, 21, "sum"), "giorni_1m": mobile(giorno, 21, "sum"), "stesso_mese": stag,
    }
    return {k: classifica(v, ok) for k, v in X.items()}


BREVI = ["andamento_1g", "notte_1g", "giorno_1g", "chiusura_nel_range", "ampiezza_rel", "volume_1g",
         "andamento_1s", "volume_1s"]


def esempi(m, X, nomi, quando):
    """Un esempio per ogni titolo e ogni data di decisione. Il risultato e' il rendimento dall'apertura del giorno
    dopo la decisione all'apertura del giorno dopo la decisione successiva, in classifica tra i titoli."""
    O = m.A["E"]
    date = np.where(quando)[0]
    righe, ris, chi, quando_noto = [], [], [], []
    for a, b in zip(date[:-1], date[1:]):
        c = np.where(m.investibili[a])[0]
        if len(c) < 50 or b + 1 >= m.T:
            continue
        with np.errstate(all="ignore"):
            y = O[b + 1, c] / O[a + 1, c] - 1
        buoni = np.isfinite(y)
        c, y = c[buoni], y[buoni]
        ordine = np.argsort(np.argsort(y)) / max(1, len(y) - 1) - 0.5
        righe.append(np.column_stack([X[k][a, c] for k in nomi]))
        ris.append(ordine.astype(np.float32))
        chi.append(np.full(len(c), a))
        quando_noto.append(np.full(len(c), b + 1))
    return np.vstack(righe), np.concatenate(ris), np.concatenate(chi), np.concatenate(quando_noto)


def modello(tipo):
    if tipo == "lineare":
        from sklearn.linear_model import Ridge
        return Ridge(alpha=100.0)
    from sklearn.ensemble import HistGradientBoostingRegressor
    return HistGradientBoostingRegressor(max_depth=3, learning_rate=0.05, max_iter=200, min_samples_leaf=500,
                                         l2_regularization=1.0, random_state=0)


def ciclo(m, X, nomi, quando, tipi, diario=None, anni_studio=ANNI_DI_STUDIO, fa_esempi=None):
    """Il ciclo prevedi-confronta-correggi. Restituisce la matrice dei punteggi previsti (NaN dove non prevede)."""
    E, y, data, noto = (fa_esempi or esempi)(m, X, nomi, quando)
    P = np.full(m.A["C"].shape, np.nan)
    anno = m.cal.astype("datetime64[Y]").astype(int) + 1970
    primo = anno[data.min()]
    for a in range(primo + anni_studio, anno[-1] + 1):
        inizio = int(np.argmax(anno == a))
        studio = noto < inizio                       # solo risultati gia' noti prima dell'anno da prevedere
        if studio.sum() < ESEMPI_MINIMI:
            continue
        mod = [modello(t).fit(E[studio], y[studio]) for t in tipi]
        date = np.where(quando & (anno == a))[0]
        # la decisione dell'ultimo giorno dell'anno prima vale per i primi giorni del nuovo
        prec = np.where(quando[:inizio])[0]
        if len(prec):
            date = np.append(prec[-1], date)
        giusti = tot = 0
        for t in date:
            c = np.where(m.investibili[t])[0]
            if len(c) < 50:
                continue
            Z = np.column_stack([X[k][t, c] for k in nomi])
            p = np.zeros(len(c))
            for q in mod:
                z = q.predict(Z)
                p += (np.argsort(np.argsort(z)) / max(1, len(z) - 1) - 0.5)
            P[t, c] = p / len(mod)
        if diario is not None:
            prova = (data >= inizio) & (anno[data] == a)
            if prova.any():
                z = np.mean([q.predict(E[prova]) for q in mod], 0)
                z = z - np.array([z[data[prova] == t].mean() for t in np.unique(data[prova])])[
                    np.searchsorted(np.unique(data[prova]), data[prova])]
                giusti, tot = int((np.sign(z) == np.sign(y[prova])).sum()), int(prova.sum())
                ic = np.mean([np.corrcoef(z[data[prova] == t], y[prova][data[prova] == t])[0, 1]
                              for t in np.unique(data[prova])])
                diario.append({"anno": int(a), "esempi_studiati": int(studio.sum()), "previsioni": tot,
                               "giuste": giusti / tot, "correlazione": float(ic)})
    return P


def scegli(m, P, quando, n=20):
    N = P.shape[1]
    dec = {}
    for t in np.where(quando)[0]:
        c = np.where(np.isfinite(P[t]) & m.investibili[t])[0]
        if len(c) >= n:
            dec[t] = _pesi(N, c[np.argsort(-P[t, c], kind="stable")[:n]])
    return dec, min(dec)


# ------------------------------------------------------------ la versione "giornata" (apre e chiude nello stesso giorno)

def informazioni_giornata(m):
    """Quello che si sa all'apertura del giorno t: tutto fino alla chiusura di ieri piu' il prezzo di apertura."""
    O, H, L, C = (m.A[k] for k in ("O", "H", "L", "C"))
    N = C.shape[1]

    def ieri(Z):
        return np.vstack([np.full((1, N), np.nan), Z[:-1]])
    with np.errstate(all="ignore"):
        r1 = C / ieri(C) - 1
        volume = m.A["VAL"] / C
        X = {
            "salto_apertura": O / ieri(C) - 1,
            "ieri_totale": ieri(r1), "ieri_notte": ieri(O / ieri(C) - 1), "ieri_giorno": ieri(C / O - 1),
            "ieri_chiusura_nel_range": ieri((C - L) / np.where(H > L, H - L, np.nan)),
            "ieri_ampiezza": ieri((H - L) / C / mobile((H - L) / C, 21, "mean")),
            "ieri_volume": ieri(volume / mobile(volume, 60, "median", 40)),
            "settimana": ieri(resa(C, 5)), "mese": ieri(resa(C, 21)), "agitazione_1m": ieri(volatilita(C, 21)),
            "massimo_annuale": ieri(C / mobile(C, 252, "max")),
        }
    ok = np.vstack([np.zeros((1, N), bool), m.investibili[:-1]]) & np.isfinite(O)
    ok[:m.da + 1] = False
    return {k: classifica(v, ok) for k, v in X.items()}, ok


def ciclo_giornata(m, n=5, diario=None, passo=1, senza=()):
    """Riparte ogni anno come ciclo(). passo=2 studia un giorno si' e uno no (piu' veloce); senza: informazioni da togliere."""
    X, ok = informazioni_giornata(m)
    nomi = [k for k in X if k not in senza]
    O, C = m.A["O"], m.A["C"]
    anno = m.cal.astype("datetime64[Y]").astype(int) + 1970
    with np.errstate(all="ignore"):
        G = C / O - 1
    Y = classifica(np.where(np.isfinite(G), G, np.nan), ok & np.isfinite(G))
    primo = anno[int(np.argmax(ok.sum(1) >= 50))]
    scelte = {}
    for a in range(primo + ANNI_DI_STUDIO, anno[-1] + 1):
        inizio = int(np.argmax(anno == a))
        righe = np.argwhere(ok[:inizio:passo] & np.isfinite(G[:inizio:passo]))
        righe[:, 0] *= passo
        E = np.column_stack([X[k][righe[:, 0], righe[:, 1]] for k in nomi])
        q = modello("alberi").fit(E, Y[righe[:, 0], righe[:, 1]])
        giusti = tot = 0
        for t in np.where(anno == a)[0]:
            c = np.where(ok[t])[0]
            if len(c) < 50:
                continue
            z = q.predict(np.column_stack([X[k][t, c] for k in nomi]))
            scelte[t] = c[np.argsort(-z, kind="stable")[:n]]
            b = np.isfinite(G[t, c])
            giusti += int((np.sign(z[b] - z[b].mean()) == np.sign(Y[t, c][b])).sum())
            tot += int(b.sum())
        if diario is not None and tot:
            diario.append({"anno": int(a), "esempi_studiati": int(len(righe)), "previsioni": tot,
                           "giuste": giusti / tot, "correlazione": None})
    return scelte
