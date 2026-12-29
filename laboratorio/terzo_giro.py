#!/usr/bin/env python3
"""Terzo giro (V30, V31, V32): la tendenza insieme allo stato dell'economia. Regole nel protocollo."""
import csv
import os

import numpy as np

from versioni import _pesi, media, resa, v10

QUI = os.path.dirname(os.path.abspath(__file__))
PRIMO_MESE_DI_STUDIO = "1960-02"      # da qui ci sono tutte le informazioni


def leggi_economia(nome="economia.csv"):
    """{mese: indicatori noti alla fine di quel mese}. economia.csv si ferma a novembre 2020."""
    percorso = os.path.join(QUI, "dati_fissi", nome)
    return {r["mese"]: {k: (float(v) if v else np.nan) for k, v in r.items() if k != "mese"}
            for r in csv.DictReader(open(percorso))}


def leggi_indice(percorso=os.path.join(QUI, "dati_fissi", "indice_lungo.csv")):
    """S&P 500 con dividendi e liquidita', giorno per giorno dal 1947 (solo chiusure)."""
    r = list(csv.DictReader(open(percorso)))
    return (np.array([x["data"] for x in r], dtype="datetime64[D]"), np.array([float(x["valore"]) for x in r]),
            np.array([float(x["liquidita"]) for x in r]))


def economia_peggiora(eco, mese):
    """Vero se la disoccupazione conosciuta a fine mese e' sopra la sua media a 12 mesi."""
    x = eco.get(mese)
    if x is None or not np.isfinite(x["disocc"]) or not np.isfinite(x["disocc_media"]):
        raise ValueError("manca la disoccupazione nota a fine %s" % mese)
    return x["disocc"] > x["disocc_media"]


def v30(m, eco):
    """Fuori dal mercato solo se prezzo sotto la media a 200 giorni E disoccupazione in salita."""
    C = m.F["C"]
    j = m.f["spy"]
    M = media(C, 200)[:, j]
    dec = {}
    for t in np.where(m.fine_mese & np.isfinite(M))[0]:
        fuori = C[t, j] <= M[t] and economia_peggiora(eco, str(m.cal[t])[:7])
        dec[t] = _pesi(C.shape[1], [] if fuori else [j])
    return dec, min(dec)


def v31(m, eco):
    """Come V10 (3 settori migliori), ma il filtro scatta solo se anche l'economia peggiora."""
    from versioni import v09
    dec, inizio = v09(m)
    C = m.F["C"]
    j = m.f["spy"]
    M = media(C, 200)[:, j]
    for t in dec:
        if C[t, j] <= M[t] and economia_peggiora(eco, str(m.cal[t])[:7]):
            dec[t] = np.zeros_like(dec[t])
    return dec, inizio


# ------------------------------------------------------------ V32: impara quando stare fuori

INFORMAZIONI = ("tendenza", "andamento_12m", "agitazione_3m", "disocc_in_salita", "curva", "credito", "inflazione")


def tabella_mensile(eco, indice=None):
    """Una riga per fine mese: cosa si sapeva quel giorno e quanto ha reso il mese dopo oltre la liquidita'."""
    g, v, liq = indice or leggi_indice()
    mesi = g.astype("datetime64[M]")
    fine = np.where(mesi[1:] != mesi[:-1])[0]
    V = v[:, None]
    M200, R252 = media(V, 200)[:, 0], resa(V, 252)[:, 0]
    r = np.append(np.nan, v[1:] / v[:-1] - 1)
    righe = []
    for k, t in enumerate(fine):
        mese = str(mesi[t])
        e = eco.get(mese)
        if mese < PRIMO_MESE_DI_STUDIO or e is None or t < 252:
            continue
        x = [v[t] / M200[t] - 1, R252[t] - (liq[t] / liq[t - 252] - 1), r[t - 62:t + 1].std(ddof=1) * np.sqrt(252),
             e["disocc"] - e["disocc_media"], e["curva"], e["credito"], e["inflazione"]]
        dopo = np.nan
        if k + 1 < len(fine) and t + 1 < len(v):
            u = min(fine[k + 1] + 1, len(v) - 1)      # dal giorno dopo la decisione al giorno dopo la successiva
            dopo = v[u] / v[t + 1] - liq[u] / liq[t + 1]
        righe.append((mese, x, dopo))
    return [r[0] for r in righe], np.array([r[1] for r in righe]), np.array([r[2] for r in righe])


def v32(m, eco, diario=None, indice=None):
    """Ogni gennaio ristudia tutti i mesi passati; resta fuori quando prevede un rendimento sotto la liquidita'."""
    from sklearn.linear_model import Ridge
    mesi, X, y = tabella_mensile(eco, indice)
    posto = {k: i for i, k in enumerate(mesi)}
    j = m.f["spy"]
    N = m.F["C"].shape[1]
    dec, modelli = {}, {}
    for t in np.where(m.fine_mese)[0]:
        mese = str(m.cal[t])[:7]
        i = posto[mese]
        # il modello di gennaio dell'anno: conosce solo gli esiti gia' finiti prima di quel gennaio
        anno = mese[:4]
        if anno not in modelli:
            n = sum(1 for k in mesi if k < "%d-12" % (int(anno) - 1))
            A, b = X[:n], y[:n]
            ok = np.isfinite(A).all(1) & np.isfinite(b)
            mu, sd = A[ok].mean(0), A[ok].std(0)
            modelli[anno] = (Ridge(alpha=100.0).fit((A[ok] - mu) / sd, b[ok]), mu, sd, int(ok.sum()))
        q, mu, sd, n = modelli[anno]
        previsto = float(q.predict(((X[i] - mu) / sd)[None, :])[0])
        dec[t] = _pesi(N, [j] if previsto > 0 else [])
        if diario is not None:
            diario.append({"mese": mese, "previsto": round(previsto, 5), "successo": None if not np.isfinite(y[i]) else round(float(y[i]), 5),
                           "esempi_studiati": n})
    return dec, min(dec)


# ------------------------------------------------------------ esame nel passato (1949-1999)

def mercato_lungo(prima, al):
    """L'S&P 500 dal 1947 nella forma usata dal laboratorio. Esiste solo la chiusura: si esegue alla chiusura dopo."""
    from dati import FONDI, Mercato
    g, v, liq = leggi_indice()
    k = g <= np.datetime64(al)
    g, v, liq = g[k], v[k], liq[k]
    T = len(g)
    vuoto = np.full((T, len(FONDI)), np.nan)
    C = vuoto.copy()
    C[:, FONDI.index("spy")] = v
    F = {"nomi": list(FONDI), "O": vuoto.copy(), "H": vuoto.copy(), "L": vuoto.copy(), "C": C, "VAL": vuoto.copy()}
    A = {"nomi": ["nessuna"], **{x: np.full((T, 1), np.nan) for x in ("O", "H", "L", "C", "VAL")}}
    rf = np.append(0.0, liq[1:] / liq[:-1] - 1)
    da = int(np.searchsorted(g, np.datetime64(prima), side="right")) - 1
    return Mercato(g, F, A, np.zeros((T, 1), bool), rf, da)


# ------------------------------------------------------------ prove

def allenamento(m, dico=print):
    """V30, V31 e V32 sul 2000-2020, con le stesse quattro condizioni delle altre versioni."""
    import allena as al
    al.controlla_periodo(m)
    eco = leggi_economia()
    b = al.Banco(m)
    diario = []
    esiti = {}
    for s, nome, f in (("V30", "S&P 500, tendenza ed economia", lambda: v30(m, eco)),
                       ("V31", "3 settori, tendenza ed economia", lambda: v31(m, eco)),
                       ("V32", "Impara quando stare fuori", lambda: v32(m, eco, diario))):
        dec, inizio = f()
        esiti[s] = (nome, b.prova("fondi", dec, inizio), dec)
    righe = [al.riga(s, n, m, p) for s, (n, p, _) in esiti.items()]
    return esiti, righe, diario


def esame_nel_passato(prima="1949-01-31", al_="1999-12-31"):
    """Solo V30, sul periodo mai guardato 1949-1999. Condizioni 1, 2 e 4. La prima decisione possibile e' a fine
    gennaio 1949: prima mancano i 12 mesi di disoccupazione che servono alla media."""
    import allena as al
    m = mercato_lungo(prima, al_)
    dec, inizio = v30(m, leggi_economia())
    p = al.Banco(m).prova("fondi", dec, inizio)
    d = al.riga("V30", "S&P 500, tendenza ed economia", m, p)
    d["condizioni"] = {k: v for k, v in d["condizioni"].items() if not k.startswith("3")}
    d["promossa"] = all(d["condizioni"].values())
    return m, dec, p, d


def ultimi_anni(m):
    """SOLO PER INFORMAZIONE: V30 sul 2021-2026. Non serve a promuovere niente, quegli anni sono gia' stati usati."""
    import allena as al
    dec, inizio = v30(m, leggi_economia("economia_dopo_2020.csv"))
    p = al.Banco(m).prova("fondi", dec, inizio)
    return dec, p, al.riga("V30", "S&P 500, tendenza ed economia", m, p)


def main(allenati, ultimi=None, uscita=None):
    import json
    import warnings

    import allena as al
    from dati import carica
    warnings.filterwarnings("ignore")
    _, righe, _ = allenamento(carica(allenati))
    print("ALLENAMENTO 2000-2020")
    al.stampa(righe)
    print("\nESAME NEL PASSATO 1949-1999, gia' fatto il 29 dicembre 2026: qui si rilegge soltanto")
    _, _, _, passato = esame_nel_passato()
    al.stampa([passato])
    fuori = {"allenamento": righe, "passato": passato}
    if ultimi:
        m = carica(ultimi)
        dec, _, d = ultimi_anni(m)
        print("\nULTIMI ANNI, solo per informazione")
        al.stampa([d])
        d["mesi_fuori"] = [str(m.cal[t])[:7] for t in sorted(dec) if dec[t].sum() == 0]
        print("mesi fuori dal mercato:", ", ".join(d["mesi_fuori"]))
        fuori["ultimi_anni"] = d
    if uscita:
        json.dump(fuori, open(uscita, "w"), indent=1, ensure_ascii=False)


if __name__ == "__main__":
    import sys
    main(*sys.argv[1:4])
