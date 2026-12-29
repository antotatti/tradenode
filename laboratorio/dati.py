#!/usr/bin/env python3
"""Contenitore dei dati del laboratorio: stessa forma per allenamento, esame e diretta.

Ogni matrice e' giorni x titoli. I prezzi sono corretti per dividendi e frazionamenti; VAL e' il
controvalore scambiato in dollari, che non cambia con i frazionamenti.
"""
import numpy as np

FONDI = ["spy", "qqq", "efa", "ief", "dbc", "vnq", "xlk", "xlf", "xle", "xlv", "xli", "xlp", "xly", "xlu", "xlb"]
SETTORI = ["xlk", "xlf", "xle", "xlv", "xli", "xlp", "xly", "xlu", "xlb"]
CONTROVALORE_MINIMO = 5e6  # dollari al giorno, mediana di 60 giorni


def mediana_mobile(X, n, minimo):
    import pandas as pd
    return pd.DataFrame(X).rolling(n, min_periods=minimo).median().values


class Mercato:
    """Fondi indicizzati (F) e azioni (A) sullo stesso calendario.

    O, H, L, C: prezzi corretti; O puo' mancare (NaN) per alcune aziende sparite prima del 2015.
    E: prezzo a cui si esegue l'ordine: l'apertura, oppure la chiusura dello stesso giorno se l'apertura manca.
    """

    def __init__(self, cal, fondi, azioni, membri, rf, da=0):
        self.cal = np.asarray(cal, dtype="datetime64[D]")
        self.rf = np.asarray(rf, float)
        self.F = fondi      # dict: nomi, O, H, L, C, VAL
        self.A = azioni
        self.membri = membri  # maschera: il titolo era nell'S&P 500 quel giorno
        self.T = len(self.cal)
        self.f = {n: i for i, n in enumerate(fondi["nomi"])}
        self.da = int(da)     # prima decisione ammessa; i giorni precedenti servono solo a calcolare medie e andamenti
        for g in (self.F, self.A):
            g["E"] = np.where(np.isfinite(g["O"]), g["O"], g["C"])
        scambi = mediana_mobile(self.A["VAL"], 60, 40)
        liquido = ~(scambi < CONTROVALORE_MINIMO)   # senza volumi si considera scambiabile: era nell'S&P 500
        self.investibili = self.membri & liquido & np.isfinite(self.A["C"])
        m = self.cal.astype("datetime64[M]")
        self.fine_mese = np.append(m[1:] != m[:-1], False)
        # settimana = lunedi'-venerdi'; l'ultimo giorno di borsa della settimana e' quello prima di un cambio di settimana
        sett = (self.cal.astype(int) + 3) // 7
        self.fine_settimana = np.append(sett[1:] != sett[:-1], False)
        self.fine_mese[:self.da] = False
        self.fine_settimana[:self.da] = False

    def giorno(self, d):
        """Primo giorno di borsa uguale o successivo alla data."""
        return int(np.searchsorted(self.cal, np.datetime64(d)))


def salva(percorso, m):
    np.savez_compressed(percorso, cal=m["cal"], rf=m["rf"], membri=m["membri"], da=m["da"],
                        **{"F_" + k: np.asarray(v) for k, v in m["F"].items()},
                        **{"A_" + k: np.asarray(v) for k, v in m["A"].items()})


def carica(percorso):
    z = np.load(percorso, allow_pickle=False)
    F = {k[2:]: z[k] for k in z.files if k.startswith("F_")}
    A = {k[2:]: z[k] for k in z.files if k.startswith("A_")}
    F["nomi"] = [str(x) for x in F["nomi"]]
    A["nomi"] = [str(x) for x in A["nomi"]]
    return Mercato(z["cal"], F, A, z["membri"], z["rf"], int(z["da"]))
