#!/usr/bin/env python3
"""Prepara i dati partendo dall'archivio pubblico e gratuito github.com/Johnbrick123/sp500-data.

L'archivio contiene, per ogni giorno, TUTTE le aziende che erano nell'S&P 500 quel giorno, comprese quelle poi
fallite o comprate da altri: cosi' l'algoritmo non si allena solo sui sopravvissuti. Si aggiorna ogni notte.

Uso:
  python3 prepara_archivio.py scarica <cartella>                         scarica i file pubblicati
  python3 prepara_archivio.py prepara <cartella> <prima decisione> <al> <uscita.npz>

Si caricano anche i 19 mesi prima della prima decisione, che servono solo a calcolare medie e andamenti.
"al" taglia i dati: per l'allenamento e' il 10 novembre 2020.

In dati_fissi/ ci sono due serie che l'archivio non ha: la liquidita' (titoli di Stato USA a 3 mesi, da
github.com/SteelCerberus/us-market-data; dopo dicembre 2025 e' tenuto fermo l'ultimo tasso) e il fondo sulle
materie prime DBC fino al 2020, che serve solo alla versione V08.
"""
import csv
import os
import sys
import urllib.request

import numpy as np

from dati import FONDI, salva

QUI = os.path.dirname(os.path.abspath(__file__))
BASE = "https://github.com/Johnbrick123/sp500-data/releases/download/data/"
FILE = ["prices.parquet", "membership_intervals.parquet", "no_trade_days.csv", "exit_gaps.csv"]


def scarica(cartella):
    os.makedirs(cartella, exist_ok=True)
    for f in FILE:
        dove = os.path.join(cartella, f)
        r = urllib.request.Request(BASE + f, headers={"User-Agent": "TradeNode-laboratorio"})
        with urllib.request.urlopen(r, timeout=300) as da, open(dove + ".parte", "wb") as a:
            while True:
                pezzo = da.read(1 << 20)
                if not pezzo:
                    break
                a.write(pezzo)
        os.replace(dove + ".parte", dove)
        print(f, os.path.getsize(dove) // 1024, "KB")


def leggi_prezzi(percorso, dal, al, titoli):
    """Legge a pezzi e tiene solo i giorni e i titoli richiesti."""
    import pandas as pd
    import pyarrow as pa
    import pyarrow.compute as pc
    import pyarrow.parquet as pq
    pezzi = []
    colonne = ["date", "ticker", "open", "high", "low", "close", "volume", "adj_close"]
    for b in pq.ParquetFile(percorso).iter_batches(batch_size=400000, columns=colonne):
        t = pa.Table.from_batches([b])
        g = pc.cast(t["date"], pa.date32())
        t = t.filter(pc.and_(pc.greater_equal(g, pa.scalar(np.datetime64(dal).astype(object))),
                             pc.less_equal(g, pa.scalar(np.datetime64(al).astype(object)))))
        t = t.filter(pc.is_in(t["ticker"], pa.array(titoli, t["ticker"].type)))
        if t.num_rows:
            pezzi.append(t)
    d = pa.concat_tables(pezzi).to_pandas()
    d["date"] = pd.to_datetime(d["date"]).values.astype("datetime64[D]")
    d["ticker"] = d["ticker"].astype(str)
    return d


def matrici(d, cal, nomi):
    """Matrici giorno x titolo. I prezzi sono portati sulla base corretta per dividendi e frazionamenti."""
    T, N = len(cal), len(nomi)
    riga = np.searchsorted(cal, d["date"].values.astype("datetime64[D]"))
    col = {n: j for j, n in enumerate(nomi)}
    j = d["ticker"].map(col).values
    f = (d["adj_close"] / d["close"]).values
    fuori = {}
    for k, c in (("O", "open"), ("H", "high"), ("L", "low")):
        M = np.full((T, N), np.nan)
        M[riga, j] = d[c].values * f
        M[~(M > 0)] = np.nan
        fuori[k] = M
    C = np.full((T, N), np.nan)
    C[riga, j] = d["adj_close"].values
    C[~(C > 0)] = np.nan
    V = np.full((T, N), np.nan)
    V[riga, j] = (d["close"] * d["volume"]).values
    V[~(V > 0)] = np.nan
    fuori.update(C=C, VAL=V, nomi=np.array(nomi))
    return fuori


def liquidita(cal, percorso=os.path.join(QUI, "dati_fissi", "liquidita.csv")):
    """Rendimento giornaliero dei titoli di Stato USA a 3 mesi, da un indice con colonne data,liquidita.
    Oltre la fine della tabella (diretta) si va avanti con l'ultimo tasso conosciuto."""
    liq = {r["data"]: float(r["liquidita"]) for r in csv.DictReader(open(percorso))}
    s = np.array([liq.get(str(g), np.nan) for g in cal])
    prima, ultima = sorted(liq)[-20], max(liq)
    giorni = float((np.datetime64(ultima) - np.datetime64(prima)).astype(int))
    al_giorno = (liq[ultima] / liq[prima]) ** (1 / giorni)
    for i in np.where(cal > np.datetime64(ultima))[0]:
        s[i] = liq[ultima] * al_giorno ** float((cal[i] - np.datetime64(ultima)).astype(int))
    for i in range(1, len(s)):
        if np.isnan(s[i]):
            s[i] = s[i - 1]
    r = np.zeros(len(cal))
    r[1:] = s[1:] / s[:-1] - 1
    r[~np.isfinite(r)] = 0.0
    return r


def prepara(cartella, prima, al, uscita):
    import pandas as pd
    prima, al = np.datetime64(prima), np.datetime64(al)
    dal = prima - np.timedelta64(580, "D")
    m = pd.read_parquet(os.path.join(cartella, "membership_intervals.parquet"))
    m["ticker"] = m["ticker"].astype(str)
    inizio = m["start"].values.astype("datetime64[D]")
    fine = np.where(m["end"].isna(), np.datetime64("2099-12-31"), m["end"].values.astype("datetime64[D]"))
    m = m.assign(a=inizio, b=fine)
    m = m[(m.a <= al) & (m.b >= dal)]
    azioni = sorted(set(m.ticker))
    d = leggi_prezzi(os.path.join(cartella, "prices.parquet"), dal, al, azioni + [f.upper() for f in FONDI])
    cal = np.unique(d.loc[d.ticker == "SPY", "date"].values.astype("datetime64[D]"))
    d = d[np.isin(d["date"].values.astype("datetime64[D]"), cal)]
    A = matrici(d[d.ticker.isin(azioni)], cal, azioni)
    F = matrici(d[d.ticker.isin([f.upper() for f in FONDI])], cal, [f.upper() for f in FONDI])
    F["nomi"] = np.array(FONDI)
    j = FONDI.index("dbc")
    for r in csv.DictReader(open(os.path.join(QUI, "dati_fissi", "materie_prime.csv"))):
        i = int(np.searchsorted(cal, np.datetime64(r["data"])))
        if i < len(cal) and cal[i] == np.datetime64(r["data"]):
            F["O"][i, j], F["C"][i, j] = float(r["O"]), float(r["C"])
    membri = np.zeros((len(cal), len(azioni)), bool)
    col = {n: j for j, n in enumerate(azioni)}
    for t, a, b in zip(m.ticker, m.a, m.b):
        membri[(cal >= np.datetime64(a, "D")) & (cal < np.datetime64(b, "D")), col[t]] = True
    # giorni senza scambi: il prezzo e' solo ricopiato, quindi quel giorno il titolo non si puo' scegliere
    fermi = 0
    with open(os.path.join(cartella, "no_trade_days.csv")) as f:
        for r in csv.DictReader(f):
            g = np.datetime64(r["date"])
            if r["ticker"] in col and cal[0] <= g <= cal[-1]:
                i = int(np.searchsorted(cal, g))
                if cal[i] == g:
                    membri[i, col[r["ticker"]]] = False
                    fermi += 1
    # uscite in cui non si riusciva a vendere (es. SVB nel 2023): si contabilizza il primo prezzo a cui si e' scambiato davvero
    crolli = []
    with open(os.path.join(cartella, "exit_gaps.csv")) as f:
        for r in csv.DictReader(f):
            g = np.datetime64(r["removed"])
            if r["ticker"] in col and cal[0] <= g <= cal[-1]:
                i, j = int(np.searchsorted(cal, g)), col[r["ticker"]]
                storia = A["C"][:i, j]
                ultimo = storia[np.isfinite(storia)][-1]
                for k in "OHLC":
                    A[k][i:, j] = np.nan
                A["C"][i, j] = A["O"][i, j] = ultimo * (1 + float(r["change"]))
                crolli.append(r["ticker"])
    da = int(np.searchsorted(cal, prima, side="right")) - 1
    salva(uscita, {"cal": cal, "rf": liquidita(cal), "membri": membri, "da": da, "F": F, "A": A})
    con = np.isfinite(A["C"])
    print("prima decisione %s |" % cal[da], end=" ")
    print("giorni %d (%s - %s) | aziende %d | membri al giorno %.1f, con prezzo %.2f%% | giorni fermi %d | uscite senza "
          "scambi: %s" % (len(cal), cal[0], cal[-1], len(azioni), membri.sum(1).mean(),
                          100 * (membri & con).sum() / membri.sum(), fermi, ", ".join(crolli) or "nessuna"))


if __name__ == "__main__":
    if sys.argv[1] == "scarica":
        scarica(sys.argv[2])
    else:
        prepara(*sys.argv[2:6])
