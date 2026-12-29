#!/usr/bin/env python3
"""Numeri, date e frasi della diretta, uguali nel diario, nel messaggio e nella scheda. Solo libreria standard."""
import datetime as dt
from zoneinfo import ZoneInfo

CAPITALE, MESI_GIUDIZIO, SOGLIA_CASO = 5000.0, 24, 50
GIUSTE_PASSATO = 51.9                   # previsioni giuste su 100 nell'allenamento 2004-2020
MESI = ("gennaio febbraio marzo aprile maggio giugno luglio agosto settembre ottobre novembre dicembre").split()


def data(g):
    g = dt.date.fromisoformat(str(g)[:10])
    return "%s %s %d" % ("1°" if g.day == 1 else g.day, MESI[g.month - 1], g.year)


def dal(g):
    """"dal 4 gennaio" ma "dall'8 marzo": l'apostrofo davanti a 8 e 11."""
    return ("dall'" if dt.date.fromisoformat(str(g)[:10]).day in (8, 11) else "dal ") + data(g)


def dell_apertura(g):
    return ("dall'apertura di Wall Street dell'" if dt.date.fromisoformat(str(g)[:10]).day in (8, 11)
            else "dall'apertura di Wall Street del ") + data(g)


def mese(g):
    g = dt.date.fromisoformat(str(g)[:10])
    return "%s %d" % (MESI[g.month - 1], g.year)


def mese_corto(g):
    return "%s %s" % (mese(g)[:3], str(g)[:4])


def ora(iso):
    x = dt.datetime.fromisoformat(iso).astimezone(ZoneInfo("Europe/Rome"))
    return "%s alle %d:%02d" % (data(x.date()), x.hour, x.minute)


def pc(x, segno=True):
    x = round(100 * x, 1)
    if x == 0:
        return "0,0%"
    return (("%+.1f%%" if segno else "%.1f%%") % x).replace(".", ",").replace("-", "−")


def numero(x):
    return "{:,.0f}".format(x).replace(",", ".")


def maiuscola(t):
    return t[:1].upper() + t[1:]


def periodo(x):
    """Il mese (o i mesi, se uno e' saltato) in cui le previsioni sono state in gioco."""
    da, al = mese(x["vale_da"]), mese(x["esito"]["fino_al"])
    if da == al:
        return da
    return "%s-%s" % (da if da[-4:] != al[-4:] else da[:-5], al)


def quando_si_giudica(reg):
    """L'ultima fine mese che serve per arrivare a 24 mesi, contando quelli gia' chiusi."""
    u = reg["mesi"][-1]["decisione"]
    chiusi = sum(1 for x in reg["mesi"] if x["esito"])
    a, b = divmod(int(u[:4]) * 12 + int(u[5:7]) - 1 + max(0, MESI_GIUDIZIO - chiusi), 12)
    return "a fine %s %d" % (MESI[b], a)


def conto(reg):
    """5.000 $ dall'inizio della diretta, moltiplicando i mesi gia' scritti."""
    fuori = {}
    for k in ("algoritmo", "sp500", "media"):
        v = CAPITALE
        for x in reg["mesi"]:
            if x["esito"]:
                v *= 1 + x["esito"][k]
        fuori[k] = v
    return fuori


def riassunto(reg):
    """Tutto quello che serve per raccontare l'ultimo mese chiuso."""
    chiusi = [x for x in reg["mesi"] if x["esito"]]
    e, u = chiusi[-1]["esito"], reg["mesi"][-1]
    g = next((x["esito"]["giudizio"] for x in chiusi if "giudizio" in x["esito"]), None)
    if g:
        piede = "Giudizio dopo %d mesi: %s. Soldi finti." % (MESI_GIUDIZIO, "superato" if g["superato"] else "non superato")
    else:
        piede = "Soldi finti. Un mese solo non dice niente: si giudica %s." % quando_si_giudica(reg)
    return {"chiusi": len(chiusi), "periodo": periodo(chiusi[-1]), "algoritmo": e["algoritmo"], "sp500": e["sp500"],
            "media": e["media"], "giuste": e["giuste"], "caso_meglio": e["caso_meglio"], "note": e.get("note", []),
            "conto": conto(reg), "investito": u["investito"], "restano": len(u["tieni"]), "entrano": len(u["entra"]),
            "escono": len(u["esce"]), "prossimo": mese(u["vale_da"]), "giudizio": g, "piede": piede}
