#!/usr/bin/env python3
"""Prepara dati_fissi/economia.csv: gli indicatori sull'economia americana COM'ERANO NOTI alla fine di ogni mese.

Fonti, tutte pubbliche e gratuite:
- FRED-MD (Federal Reserve di St. Louis), con tutte le edizioni mensili dal 1999 in poi: per ogni mese si usa l'edizione
  di quel mese, senza le correzioni arrivate dopo. Copia usata: github.com/rymitri/bond-risk-premia-ml, cartella data/snapshot.
- Disoccupazione dal 1948: github.com/martapauksta/us_gdp_unrate_since_1920 (origine FRED, serie UNRATE), solo prima del 1999.

Uso: python3 prepara_economia.py <data/snapshot di bond-risk-premia-ml> <unrate_since_1948_mly_bls.csv> <ultimo mese AAAA-MM> <uscita>

Colonne, tutte riferite a quello che si sapeva a fine mese:
  disocc, disocc_media: ultimo tasso pubblicato (quello del mese prima) e media dei suoi ultimi 12 valori
  curva: tasso a 10 anni meno tasso a 3 mesi;  credito: rendimento BAA meno AAA;  inflazione: prezzi, ultimi 12 mesi
"""
import csv
import gzip
import os
import sys

SERIE = ("UNRATE", "GS10", "TB3MS", "AAA", "BAA", "CPIAUCSL")
PRIMA_EDIZIONE = "1999-08"


def piu(mese, n):
    a, m = int(mese[:4]), int(mese[5:7]) - 1 + n
    return "%04d-%02d" % (a + m // 12, m % 12 + 1)


def numero(x):
    try:
        v = float(x)
        return v if v == v else None
    except ValueError:
        return None


def indicatori(foto, fine):
    """foto: {serie: {mese: valore}} noto a fine mese 'fine'. Si usano solo dati fino al mese prima.
    Se un mese di disoccupazione non e' mai uscito (ottobre 2025, uffici chiusi) si usa l'ultimo pubblicato e la
    media dei mesi disponibili, che devono essere almeno 10 su 12."""
    d = piu(fine, -1)

    def v(s, m):
        return foto.get(s, {}).get(m)
    u = [v("UNRATE", piu(d, -k)) for k in range(12)]
    noti = [x for x in u if x is not None]
    r = {"mese": fine, "disocc": next((x for x in u[:3] if x is not None), None),
         "disocc_media": sum(noti) / len(noti) if len(noti) >= 10 and (len(noti) == 12 or fine >= "2025-10") else None}
    a, b = v("GS10", d), v("TB3MS", d)
    r["curva"] = a - b if None not in (a, b) else None
    a, b = v("BAA", d), v("AAA", d)
    r["credito"] = a - b if None not in (a, b) else None
    a, b = v("CPIAUCSL", d), v("CPIAUCSL", piu(d, -12))
    r["inflazione"] = a / b - 1 if None not in (a, b) else None
    return r


def prepara(cartella, lunga, ultimo, uscita):
    foto = {s: {} for s in SERIE}
    for r in csv.DictReader(open(lunga)):
        if r["DATE"] and r["DATE"][:7] < "1959-01":
            foto["UNRATE"][r["DATE"][:7]] = numero(r["UNRATE"])
    righe, edizione = [], None

    def scrivi_fino(limite):
        """Righe dei mesi precedenti alla prima edizione: valori noti nel 1999."""
        m = "1949-01"
        while m < limite:
            righe.append(indicatori(foto, m))
            m = piu(m, 1)
    with gzip.open(os.path.join(cartella, "fredmd_vintage_changes.csv.gz"), "rt") as h:
        for r in csv.DictReader(h):
            if r["vintage"] != edizione:
                if edizione == PRIMA_EDIZIONE:
                    scrivi_fino(PRIMA_EDIZIONE)
                if edizione:
                    righe.append(indicatori(foto, edizione))
                edizione = r["vintage"]
                if edizione > ultimo:
                    break
            if r["series"] in foto:
                foto[r["series"]][r["date"]] = numero(r["value"])
        else:
            righe.append(indicatori(foto, edizione))
    righe = [r for r in righe if r["mese"] <= ultimo]
    with open(uscita, "w", newline="") as h:
        w = csv.DictWriter(h, ["mese", "disocc", "disocc_media", "curva", "credito", "inflazione"])
        w.writeheader()
        for r in righe:
            w.writerow({k: (x if isinstance(x, str) else "" if x is None else "%.4f" % x) for k, x in r.items()})
    print("economia: %d mesi, da %s a %s" % (len(righe), righe[0]["mese"], righe[-1]["mese"]))


if __name__ == "__main__":
    prepara(*sys.argv[1:5])
