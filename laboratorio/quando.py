#!/usr/bin/env python3
"""Quando tocca alla diretta: calendario di Wall Street e controlli prima di salvare. Solo libreria standard.

Uso:
  python3 quando.py                                  c'e' qualcosa da fare adesso? stampa serve=si oppure serve=no
  python3 quando.py salva <cartella nuova> [--prova] controlla i file nuovi e li mette al loro posto in diretta/
"""
import datetime as dt
import json
import os
import re
import shutil
import sys
from zoneinfo import ZoneInfo

QUI = os.path.dirname(os.path.abspath(__file__))
CARTELLA = os.path.join(QUI, "diretta")
NEW_YORK = ZoneInfo("America/New_York")
PRIMA = dt.date(2026, 12, 31)           # la prima decisione della diretta
MARGINE = dt.timedelta(minutes=30)      # tra le previsioni scritte e l'apertura in cui valgono
RITARDO_MASSIMO = 10                    # giorni: oltre, il mese resta senza previsioni nuove
TARDI = "troppo tardi"


# ------------------------------------------------------------ calendario

def pasqua(a):
    g, c = a % 19, a // 100
    h = (c - c // 4 - (8 * c + 13) // 25 + 19 * g + 15) % 30
    i = h - h // 28 * (1 - 29 // (h + 1) * ((21 - g) // 11))
    j = (a + a // 4 + i + 2 - c + c // 4) % 7
    m = 3 + (i - j + 40) // 44
    return dt.date(a, m, i - j + 28 - 31 * (m // 4))


def _n_esimo(a, m, giorno, n):
    """n-esimo lunedi' (0), giovedi' (3)... del mese; n = -1 per l'ultimo."""
    if n > 0:
        d = dt.date(a, m, 1)
        return d + dt.timedelta(days=(giorno - d.weekday()) % 7 + 7 * (n - 1))
    d = dt.date(a, m + 1, 1) - dt.timedelta(days=1)
    return d - dt.timedelta(days=(d.weekday() - giorno) % 7)


def _spostato(d):
    return d - dt.timedelta(days=1) if d.weekday() == 5 else d + dt.timedelta(days=1) if d.weekday() == 6 else d


def festivi(a):
    """Le chiusure programmate della borsa di New York. Quelle straordinarie (lutti, uragani) non si possono prevedere."""
    x = {_n_esimo(a, 1, 0, 3), _n_esimo(a, 2, 0, 3), pasqua(a) - dt.timedelta(days=2), _n_esimo(a, 5, 0, -1),
         _spostato(dt.date(a, 7, 4)), _n_esimo(a, 9, 0, 1), _n_esimo(a, 11, 3, 4), _spostato(dt.date(a, 12, 25))}
    capodanno = dt.date(a, 1, 1)
    if capodanno.weekday() != 5:        # se cade di sabato la borsa non recupera il venerdi' prima
        x.add(_spostato(capodanno))
    if a >= 2022:
        x.add(_spostato(dt.date(a, 6, 19)))
    return x


def seduta(d):
    return d.weekday() < 5 and d not in festivi(d.year)


def prossima(d):
    d += dt.timedelta(days=1)
    while not seduta(d):
        d += dt.timedelta(days=1)
    return d


def ultima_del_mese(a, m):
    d = dt.date(a + m // 12, m % 12 + 1, 1) - dt.timedelta(days=1)
    while not seduta(d):
        d -= dt.timedelta(days=1)
    return d


def apertura(d):
    return dt.datetime(d.year, d.month, d.day, 9, 30, tzinfo=NEW_YORK).astimezone(dt.timezone.utc)


def chiusura(d):
    return dt.datetime(d.year, d.month, d.day, 16, 0, tzinfo=NEW_YORK).astimezone(dt.timezone.utc)


def vale_da(scritta):
    """La prima seduta che apre almeno 30 minuti dopo che le previsioni sono state scritte."""
    d = scritta.astimezone(NEW_YORK).date()
    while not seduta(d) or apertura(d) < scritta + MARGINE:
        d += dt.timedelta(days=1)
    return d


def mese_da_fare(adesso, mesi_scritti, prima=PRIMA):
    """L'ultima seduta dell'ultimo mese finito, se mancano ancora le sue previsioni. Restituisce (giorno o None, motivo)."""
    oggi = adesso.astimezone(NEW_YORK).date()
    u = ultima_del_mese(oggi.year, oggi.month)
    if adesso < chiusura(u):
        fine = oggi.replace(day=1) - dt.timedelta(days=1)
        u = ultima_del_mese(fine.year, fine.month)
    if u < prima:
        return None, "la diretta comincia con le previsioni del %s" % prima
    if str(u)[:7] in mesi_scritti:
        return None, "le previsioni di fine %s ci sono gia'" % str(u)[:7]
    if (oggi - u).days > RITARDO_MASSIMO:
        return None, "sono passati piu' di %d giorni dal %s: il mese resta senza previsioni nuove" % (RITARDO_MASSIMO, u)
    return u, "tocca alle previsioni del %s" % u


# ------------------------------------------------------------ registro

def leggi_registro(cartella=CARTELLA):
    p = os.path.join(cartella, "registro.json")
    if not os.path.exists(p):
        return {"mesi": []}
    with open(p, encoding="utf-8") as f:
        return json.load(f)


def controlla_novita(vecchio, nuovo, adesso, prova=False):
    """Il registro si puo' solo allungare: un mese nuovo e l'esito di quello prima. Il resto deve restare identico."""
    a, b = vecchio["mesi"], nuovo["mesi"]
    if len(b) != len(a) + 1:
        return "attesi %d mesi, trovati %d" % (len(a) + 1, len(b))
    for i, x in enumerate(a):
        y = dict(b[i])
        if i == len(a) - 1:
            if x.get("esito") is not None or (y.get("esito") is None and not prova):
                return "l'esito dell'ultimo mese non e' quello atteso"
            y["esito"] = None
        if x != y:
            return "il mese %s e' stato cambiato" % x["decisione"]
    n = b[-1]
    if n.get("esito") is not None:
        return "il mese nuovo ha gia' un esito"
    if a and n["decisione"] <= a[-1]["decisione"]:
        return "il mese nuovo non viene dopo l'ultimo"
    if apertura(dt.date.fromisoformat(n["vale_da"])) < adesso + dt.timedelta(minutes=5):
        return TARDI + " per l'apertura del %s: si rifa' al prossimo lancio" % n["vale_da"]
    return None


def salva(nuova, prova=False, cartella=CARTELLA, adesso=None):
    """Copia solo i file attesi, dopo aver controllato che i mesi gia' scritti non siano cambiati."""
    adesso = adesso or dt.datetime.now(dt.timezone.utc)
    r = leggi_registro(nuova)
    errore = controlla_novita(leggi_registro(cartella), r, adesso, prova)
    if errore and errore.startswith(TARDI):     # non e' un guasto: il prossimo lancio rifa' tutto per la seduta dopo
        print("Non salvo: " + errore)
        return False
    if errore:
        raise SystemExit("Non salvo: " + errore)
    g = r["mesi"][-1]["decisione"]
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", g):
        raise SystemExit("Non salvo: data non valida")
    for f in ("registro.json", "DIARIO.md", os.path.join("previsioni", g + ".csv")):
        da, a = os.path.join(nuova, f), os.path.join(cartella, f)
        if os.path.islink(da) or os.path.getsize(da) > 2_000_000:
            raise SystemExit("Non salvo: %s non e' come dovrebbe" % f)
        os.makedirs(os.path.dirname(a), exist_ok=True)
        shutil.copyfile(da, a)
    print("%s previsioni del %s, valgono dall'apertura del %s" % ("prova:" if prova else "salvate le", g, r["mesi"][-1]["vale_da"]))
    return True


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "salva":
        salva(sys.argv[2], "--prova" in sys.argv)
    else:
        giorno, motivo = mese_da_fare(dt.datetime.now(dt.timezone.utc), {x["decisione"][:7] for x in leggi_registro()["mesi"]})
        print("serve=" + ("si" if giorno else "no"))
        print(motivo, file=sys.stderr)
