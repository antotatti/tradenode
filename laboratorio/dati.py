#!/usr/bin/env python3
"""Contenitore dei dati del laboratorio: stessa forma per l'archivio di allenamento e per Yahoo.

Ogni matrice e' giorni x titoli. I prezzi sono corretti per dividendi e frazionamenti; VAL e' il
controvalore scambiato in dollari, che non cambia con i frazionamenti.
"""
import numpy as np

from motore import pulisci

FONDI = ["spy", "qqq", "efa", "ief", "dbc", "vnq", "xlk", "xlf", "xle", "xlv", "xli", "xlp", "xly", "xlu", "xlb"]
SETTORI = ["xlk", "xlf", "xle", "xlv", "xli", "xlp", "xly", "xlu", "xlb"]
CONTROVALORE_MINIMO = 5e6  # dollari al giorno, mediana di 60 giorni


def mediana_mobile(X, n, minimo):
    import pandas as pd
    return pd.DataFrame(X).rolling(n, min_periods=minimo).median().values


class Mercato:
    """Fondi indicizzati (F) e azioni (A) sullo stesso calendario."""

    def __init__(self, cal, fondi, azioni, membri, rf):
        self.cal = np.asarray(cal, dtype="datetime64[D]")
        self.rf = np.asarray(rf, float)
        self.F = fondi      # dict: nomi, O, H, L, C, VAL
        self.A = azioni
        self.membri = membri  # maschera: il titolo era nell'S&P 500 quel giorno
        self.T = len(self.cal)
        self.f = {n: i for i, n in enumerate(fondi["nomi"])}
        self._prepara()

    def _prepara(self):
        # per le azioni servono solo i giorni nell'indice, i 260 prima (per calcolare gli andamenti) e i 25 dopo
        serve = np.zeros_like(self.membri)
        for j in range(self.membri.shape[1]):
            giorni = np.where(self.membri[:, j])[0]
            if len(giorni):
                for blocco in np.split(giorni, np.where(np.diff(giorni) > 1)[0] + 1):
                    serve[max(0, blocco[0] - 260):blocco[-1] + 26, j] = True
        for gruppo, quando in ((self.F, None), (self.A, serve)):
            O, H, L, C, ok = pulisci(gruppo["O"], gruppo["H"], gruppo["L"], gruppo["C"], gruppo["VAL"], quando)
            gruppo.update(O=O, H=H, L=L, C=C, ok=ok)
        liquido = mediana_mobile(self.A["VAL"], 60, 40) >= CONTROVALORE_MINIMO
        self.investibili = self.membri & liquido & self.A["ok"][None, :] & np.isfinite(self.A["C"])
        m = self.cal.astype("datetime64[M]")
        self.fine_mese = np.append(m[1:] != m[:-1], False)
        # settimana = lunedi'-venerdi'; l'ultimo giorno di borsa della settimana e' quello prima di un cambio di settimana
        sett = (self.cal.astype("datetime64[D]").astype(int) + 3) // 7
        self.fine_settimana = np.append(sett[1:] != sett[:-1], False)

    def giorno(self, d):
        """Primo giorno di borsa uguale o successivo alla data."""
        return int(np.searchsorted(self.cal, np.datetime64(d)))


def salva(percorso, m):
    np.savez_compressed(percorso, cal=m["cal"], rf=m["rf"], membri=m["membri"],
                        **{"F_" + k: np.asarray(v) for k, v in m["F"].items()},
                        **{"A_" + k: np.asarray(v) for k, v in m["A"].items()})


def carica(percorso):
    z = np.load(percorso, allow_pickle=False)
    F = {k[2:]: z[k] for k in z.files if k.startswith("F_")}
    A = {k[2:]: z[k] for k in z.files if k.startswith("A_")}
    F["nomi"] = [str(x) for x in F["nomi"]]
    A["nomi"] = [str(x) for x in A["nomi"]]
    return Mercato(z["cal"], F, A, z["membri"], z["rf"])
