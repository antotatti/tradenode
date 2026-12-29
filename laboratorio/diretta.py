#!/usr/bin/env python3
"""La diretta: una volta al mese controlla com'e' andato il mese finito, si riallena e scrive le previsioni nuove.

Le regole sono in PROTOCOLLO.md (quinto giro). Il programma cambia da solo quello che ha imparato, mai le regole.
Soldi finti, nessun ordine, nessuna intelligenza artificiale a pagamento.

Uso: python3 diretta.py <cartella archivio> <cartella di uscita> [--prova]
  --prova: fa finta che l'ultima seduta dell'archivio sia una fine mese; serve a vedere che tutto funzioni.
Nella cartella di uscita finiscono registro.json, DIARIO.md e previsioni/<data>.csv; per metterli nel repository
c'e' quando.py, che prima controlla che i mesi gia' scritti non siano cambiati.
"""
import csv
import datetime as dt
import hashlib
import json
import os
import re
import shutil
import sys
import tempfile
import warnings
from zoneinfo import ZoneInfo

import numpy as np

import correzioni as co
import motore as mo
import quando
import versioni as ve
from quinto_giro import Sapere, cambia, conti_a_caso, misura, seme

warnings.filterwarnings("ignore")
VERSIONE, CAPITALE, DAL = "V37", 5000.0, "1999-12-31"
MESI_GIUDIZIO, GIOCATORI, SOGLIA_CASO = 24, 1000, 50
GIUSTE_PASSATO = 51.9                   # previsioni giuste su 100 nell'allenamento 2004-2020
MESI = ("gennaio febbraio marzo aprile maggio giugno luglio agosto settembre ottobre novembre dicembre").split()


class DaRiprovare(Exception):
    """L'archivio dei prezzi non e' ancora arrivato all'ultima seduta del mese."""


# ------------------------------------------------------------ dati

def ultimo_giorno(archivio):
    """L'ultima seduta presente nell'archivio."""
    import pyarrow.compute as pc
    import pyarrow.parquet as pq
    t = pq.read_table(os.path.join(archivio, "prices.parquet"), columns=["date"], filters=[("ticker", "=", "SPY")])
    return pc.max(t["date"]).as_py().date()


def impronta(percorso):
    h = hashlib.sha256()
    with open(percorso, "rb") as f:
        for pezzo in iter(lambda: f.read(1 << 20), b""):
            h.update(pezzo)
    return h.hexdigest()


def controlla_dati(m, minimo=480):
    """Se i prezzi dell'ultimo giorno non sono credibili ci si ferma: meglio nessuna previsione che una inventata."""
    t = m.T - 1
    con = m.membri[t] & np.isfinite(m.A["C"][t]) & np.isfinite(m.A["C"][t - 1])
    r = m.A["C"][t, con] / m.A["C"][t - 1, con] - 1
    spy = m.F["C"][t - 1:t + 1, m.f["spy"]]
    problemi = []
    if con.sum() < minimo:
        problemi.append("solo %d aziende con il prezzo" % con.sum())
    if len(r) and (r == 0).mean() > 0.10:
        problemi.append("%.0f%% dei prezzi uguali al giorno prima" % (100 * (r == 0).mean()))
    if len(r) and abs(np.median(r)) > 0.15:
        problemi.append("movimento mediano del %.0f%% in un giorno" % (100 * np.median(r)))
    if not np.isfinite(spy).all():
        problemi.append("manca il prezzo dell'S&P 500")
    if not all(re.fullmatch(r"[A-Za-z0-9.\-]{1,15}", n) for n in m.A["nomi"]):
        problemi.append("sigle di titoli con caratteri strani")
    if problemi:
        raise SystemExit("Dati non credibili, mi fermo: " + "; ".join(problemi))


def indice(m, giorno):
    """Posizione della prima seduta uguale o successiva al giorno."""
    return int(np.searchsorted(m.cal, np.datetime64(str(giorno))))


def leggi_previsioni(cartella, giorno):
    with open(os.path.join(cartella, "previsioni", giorno + ".csv"), encoding="utf-8") as f:
        return [dict(r, previsione=float(r["previsione"]), calma=r["calma"] == "1", scambiato=float(r["scambiato"]))
                for r in csv.DictReader(f)]


def scrivi_previsioni(cartella, giorno, righe):
    os.makedirs(os.path.join(cartella, "previsioni"), exist_ok=True)
    with open(os.path.join(cartella, "previsioni", giorno + ".csv"), "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["titolo", "previsione", "calma", "scelta", "scambiato"])
        for r in righe:
            w.writerow([r["titolo"], "%.5f" % r["previsione"], int(r["calma"]), r["scelta"], "%.0f" % r["scambiato"]])


def ritrova(m, t, righe):
    """{titolo scritto quel giorno: colonna di oggi}. Se nel frattempo l'azienda ha cambiato sigla la si riconosce dal
    controvalore scambiato il giorno t, che e' praticamente unico. Chi non si ritrova resta fuori ed e' segnalato."""
    col = {n: j for j, n in enumerate(m.A["nomi"])}
    scritti = {r["titolo"] for r in righe}
    fuori = {}
    for r in righe:
        j = col.get(r["titolo"])
        if j is None and r["scambiato"] > 0:
            with np.errstate(all="ignore"):
                k = np.where(np.abs(m.A["VAL"][t] / r["scambiato"] - 1) < 1e-6)[0]
            k = [int(x) for x in k if m.A["nomi"][x] not in scritti]
            j = k[0] if len(k) == 1 else None
        if j is not None:
            fuori[r["titolo"]] = j
    return fuori


# ------------------------------------------------------------ il conto

class Percorso:
    """Il conto dall'inizio della diretta fino all'ultimo giorno dei dati, rifatto con le scelte scritte nel registro."""

    def __init__(self, m, reg, cartella, k=1.0):
        self.m, self.t = m, m.T - 1
        self.tappe, self.note = [], []
        N = m.A["C"].shape[1]
        dec, dec_media = {}, {}
        for x in reg["mesi"]:
            a, e = indice(m, x["decisione"]), indice(m, x["vale_da"])
            if e > self.t:
                break
            righe = leggi_previsioni(cartella, x["decisione"])
            col = ritrova(m, a, righe)
            persi = [n for n in x["tieni"] + x["entra"] if n not in col]
            self.note = ["non più trovati nell'archivio, esclusi dal conto: " + ", ".join(persi)] if persi else []
            self.tappe.append({"mese": x, "a": a, "e": e, "righe": righe, "col": col})
            dec[e - 1] = mo.Cambi([col[n] for n in x["tieni"] if n in col], [col[n] for n in x["entra"] if n in col])
            c = np.where(m.investibili[a])[0]
            w = np.zeros(N)
            w[c] = 1 / len(c)
            dec_media[e - 1] = w
        if not self.tappe:
            return
        self.inizio = self.tappe[0]["e"] - 1
        spy = np.zeros(m.F["C"].shape[1])
        spy[m.f["spy"]] = 1.0
        A = (m.A["E"], m.A["C"])
        self.algoritmo = mo.simula(*A, dec, ve.COSTO_AZIONI * k, m.rf, self.inizio, self.t)
        self.media = mo.simula(*A, dec_media, ve.COSTO_AZIONI * k, m.rf, self.inizio, self.t)
        self.sp500 = mo.simula(m.F["E"], m.F["C"], {self.inizio: spy}, ve.COSTO_FONDI * k, m.rf, self.inizio, self.t)

    def ultimo_mese(self, conto):
        """Quanto ha reso il conto nell'ultimo mese: dalla chiusura della decisione prima alla chiusura di oggi."""
        da = self.inizio if len(self.tappe) == 1 else self.tappe[-1]["a"]
        v = conto["valore"]
        return float(v[-1] / v[da - self.inizio] - 1)

    def giocatori_a_caso(self):
        """Valore finale di 1.000 conti che scelgono a caso tra gli stessi titoli calmi."""
        def calmi(x):
            return np.sort([x["col"][r["titolo"]] for r in x["righe"] if r["calma"] and r["titolo"] in x["col"]])
        mesi = [(x["e"], calmi(x) if x["mese"]["investito"] else None, seme(x["mese"]["decisione"])) for x in self.tappe]
        return conti_a_caso(self.m, mesi, self.algoritmo, GIOCATORI)


def giudizio(m, reg, cartella, meglio):
    """Le condizioni 1, 2 e 4 dell'esame sui mesi di diretta, piu' il confronto con chi sceglie a caso."""
    from allena import RESISTENZA, condizioni
    p, q = Percorso(m, reg, cartella), Percorso(m, reg, cartella, RESISTENZA)
    c = condizioni({"spy": mo.pagella(p.algoritmo, p.sp500, m.rf), "resistenza": mo.pagella(q.algoritmo, p.sp500, m.rf),
                    "media": mo.pagella(p.algoritmo, p.media, m.rf), "resistenza_media": mo.pagella(q.algoritmo, p.media, m.rf)})
    c = {k: c[k] for k in ("1_rendimento", "2_rischio", "4_costi")}
    c["caso"] = bool(meglio <= SOGLIA_CASO)
    return dict(c, superato=all(c.values()))


# ------------------------------------------------------------ un mese di diretta

def controlla_mese(m, s, reg, cartella):
    """L'esito dell'ultimo mese scritto nel registro, misurato alla chiusura dell'ultimo giorno dei dati."""
    p = Percorso(m, reg, cartella)
    if not p.tappe or p.tappe[-1]["mese"] is not reg["mesi"][-1]:
        return None
    x = p.tappe[-1]
    righe = [r for r in x["righe"] if r["titolo"] in x["col"]]
    c = np.array([x["col"][r["titolo"]] for r in righe], int)
    o = np.argsort(c)
    g = misura(s, x["a"], p.t, c[o], np.array([r["previsione"] for r in righe])[o], x["e"])
    meglio = int((p.giocatori_a_caso() > p.algoritmo["valore"][-1]).sum())
    fuori = {"fino_al": str(m.cal[p.t]), "algoritmo": round(p.ultimo_mese(p.algoritmo), 6),
             "sp500": round(p.ultimo_mese(p.sp500), 6), "media": round(p.ultimo_mese(p.media), 6),
             "previsioni": g["previsioni"], "giuste": round(g["giuste"], 5), "correlazione": round(g["correlazione"], 5),
             "caso_meglio": meglio, "scambi": round(float(p.algoritmo["scambi"][x["e"] - p.inizio]), 4)}
    if p.note:
        fuori["note"] = p.note
    if len(reg["mesi"]) == MESI_GIUDIZIO:
        fuori["giudizio"] = giudizio(m, reg, cartella, meglio)
    return fuori


def passo(m, adesso, cartella, dati=None, minimo=480):
    """Un mese di diretta. L'ultimo giorno di m e' l'ultima seduta del mese finito."""
    controlla_dati(m, minimo)
    reg = quando.leggi_registro(cartella)
    reg.setdefault("versione", VERSIONE)
    t = m.T - 1
    giorno = str(m.cal[t])
    m.fine_mese[t] = True               # il mese e' finito, anche se nei dati non c'e' ancora il giorno dopo
    mesi = reg["mesi"]
    if mesi and mesi[-1]["decisione"][:7] >= giorno[:7]:
        raise SystemExit("Le previsioni di fine %s ci sono gia'." % mesi[-1]["decisione"][:7])
    s = Sapere(m)
    ho = []
    if mesi:
        mesi[-1]["esito"] = controlla_mese(m, s, reg, cartella)
        ultimo = mesi[-1]
        col = ritrova(m, indice(m, ultimo["decisione"]), leggi_previsioni(cartella, ultimo["decisione"]))
        ho = [col[n] for n in ultimo["tieni"] + ultimo["entra"] if n in col]
    c, p, studiati = s.prevedi(t)
    ordine = s.classifica_calmi(t, c, p)
    acceso = bool(co.filtro_mercato(m)[t])
    tieni, entra = cambia(ho, ordine) if acceso else ([], [])
    nomi, calmi = m.A["nomi"], set(int(j) for j in ordine)
    scelta = {**{j: "tiene" for j in tieni}, **{j: "entra" for j in entra}}
    val = m.A["VAL"][t]
    scrivi_previsioni(cartella, giorno, [
        {"titolo": nomi[j], "previsione": q, "calma": int(j) in calmi, "scelta": scelta.get(int(j), ""),
         "scambiato": val[j] if np.isfinite(val[j]) else 0.0}
        for j, q in ((c[i], p[i]) for i in np.argsort(-p, kind="stable"))])
    adesso = adesso.replace(microsecond=0)
    mesi.append({"decisione": giorno, "scritta_il": adesso.isoformat(), "vale_da": str(quando.vale_da(adesso)),
                 "investito": acceso, "tieni": [nomi[j] for j in tieni], "entra": [nomi[j] for j in entra],
                 "esce": sorted(nomi[j] for j in ho if j not in scelta), "esempi_studiati": studiati,
                 "dati": dati or {}, "esito": None})
    with open(os.path.join(cartella, "registro.json"), "w", encoding="utf-8") as f:
        json.dump(reg, f, indent=1, ensure_ascii=False)
        f.write("\n")
    with open(os.path.join(cartella, "DIARIO.md"), "w", encoding="utf-8") as f:
        f.write(diario(reg))
    return reg


# ------------------------------------------------------------ il diario, da leggere sul telefono

def _data(g):
    g = dt.date.fromisoformat(str(g)[:10])
    return "%s %s %d" % ("1°" if g.day == 1 else g.day, MESI[g.month - 1], g.year)


def _mese(g):
    g = dt.date.fromisoformat(str(g)[:10])
    return "%s %d" % (MESI[g.month - 1], g.year)


def _ora(iso):
    x = dt.datetime.fromisoformat(iso).astimezone(ZoneInfo("Europe/Rome"))
    return "%s alle %d:%02d" % (_data(x.date()), x.hour, x.minute)


def _pc(x):
    x = round(100 * x, 1)
    return "0,0%" if x == 0 else ("%+.1f%%" % x).replace(".", ",").replace("-", "−")


def _numero(x):
    return "{:,.0f}".format(x).replace(",", ".")


def _periodo(x):
    """Il mese (o i mesi, se uno e' saltato) in cui le previsioni sono state in gioco."""
    da, al = _mese(x["vale_da"]), _mese(x["esito"]["fino_al"])
    return da if da == al else "da %s a %s" % (da, al)


def diario(reg):
    mesi = reg["mesi"]
    chiusi = [x for x in mesi if x["esito"]]
    u = mesi[-1]
    righe = ["# Diario della diretta", "",
             "Aggiornato il %s, ora italiana. Soldi finti, nessun ordine vero, non è consulenza finanziaria." % _ora(u["scritta_il"]), "",
             "## Come sta andando", ""]
    a, b = divmod(int(u["decisione"][:4]) * 12 + int(u["decisione"][5:7]) - 1 + max(0, MESI_GIUDIZIO - len(chiusi)), 12)
    fine = "a fine %s %d" % (MESI[b], a)
    if not chiusi:
        righe += ["Le prime previsioni sono scritte. Il primo risultato arriva dopo la fine di %s." % _mese(u["vale_da"]), ""]
    else:
        conto = {k: CAPITALE * float(np.prod([1 + x["esito"][k] for x in chiusi])) for k in ("algoritmo", "sp500", "media")}
        g = next((x["esito"]["giudizio"] for x in chiusi if "giudizio" in x["esito"]), None)
        n = len(chiusi)
        if g:
            righe += ["**Giudizio dopo %d mesi: %s.** %s" % (MESI_GIUDIZIO, "superato" if g["superato"] else "non superato",
                      "Non basta per parlare di soldi veri: può ancora essere fortuna." if g["superato"] else
                      "Con questo algoritmo non si va avanti."), ""]
        else:
            righe += ["%s di diretta su %d. Un mese buono o cattivo non dice niente: si giudica %s." % (
                "Un mese" if n == 1 else "%d mesi" % n, MESI_GIUDIZIO, fine), ""]
        righe += ["| Dal %s | 5.000 $ sono diventati | In tutto |" % _data(mesi[0]["vale_da"]), "| --- | --- | --- |"]
        for nome, k in (("Algoritmo", "algoritmo"), ("S&P 500 comprato e tenuto", "sp500"), ("Media degli stessi titoli", "media")):
            righe.append("| %s | %s $ | %s |" % (nome, _numero(conto[k]), _pc(conto[k] / CAPITALE - 1)))
        righe += ["", "**Quanto può essere fortuna:** su 1.000 giocatori che scelgono a caso tra gli stessi titoli, hanno fatto meglio "
                  "dell'algoritmo in %s. Perché conti come bravura devono essere al massimo %d." % (
                      _numero(chiusi[-1]["esito"]["caso_meglio"]), SOGLIA_CASO), "",
                  "## Mese per mese", "", "| Mese | Algoritmo | S&P 500 | Media titoli | Previsioni giuste |", "| --- | --- | --- | --- | --- |"]
        for x in reversed(chiusi):
            e = x["esito"]
            righe.append("| %s | %s | %s | %s | %s%% |" % (_periodo(x), _pc(e["algoritmo"]), _pc(e["sp500"]), _pc(e["media"]),
                                                            ("%.1f" % (100 * e["giuste"])).replace(".", ",")))
        media = sum(x["esito"]["giuste"] * x["esito"]["previsioni"] for x in chiusi) / sum(x["esito"]["previsioni"] for x in chiusi)
        righe += ["", "Previsioni giuste finora: %s%%. Nell'allenamento sul passato erano il %s%%, una monetina fa 50%%." % (
            ("%.1f" % (100 * media)).replace(".", ","), str(GIUSTE_PASSATO).replace(".", ",")), ""]
        note = ["- %s: %s" % (_periodo(x), n) for x in chiusi for n in x["esito"].get("note", [])]
        if note:
            righe += ["**Note**", ""] + note + [""]
    righe += ["## Previsioni in corso", "",
              "Scritte il %s con i prezzi del %s, dopo aver studiato %s esempi. Valgono dall'apertura di Wall Street del %s." % (
                  _ora(u["scritta_il"]), _data(u["decisione"]), _numero(u["esempi_studiati"]), _data(u["vale_da"])), ""]
    if not u["investito"]:
        righe += ["L'S&P 500 è sotto la sua media a 200 giorni: il conto resta tutto in liquidità fino al prossimo controllo.", ""]
    for titolo, k in (("Restano", "tieni"), ("Entrano", "entra"), ("Escono", "esce")):
        if u[k]:
            righe += ["**%s (%d):** %s" % (titolo, len(u[k]), ", ".join(u[k])), ""]
    righe += ["La classifica di tutti i titoli è in [previsioni/%s.csv](previsioni/%s.csv)." % (u["decisione"], u["decisione"]), "",
              "## Come funziona", "",
              "A ogni fine mese il programma controlla com'è andata, si riallena su tutti i mesi conosciuti, ultimo compreso, e scrive le "
              "previsioni prima che la borsa apra. I mesi già scritti non si toccano più. Le regole sono in [PROTOCOLLO.md](../PROTOCOLLO.md), "
              "quinto giro.", ""]
    return "\n".join(righe)


# ------------------------------------------------------------ dal terminale

def main(archivio, uscita, prova=False, adesso=None):
    from dati import carica
    from prepara_archivio import prepara
    adesso = adesso or dt.datetime.now(dt.timezone.utc)
    ultimo = ultimo_giorno(archivio)
    atteso, motivo = quando.mese_da_fare(adesso, {x["decisione"][:7] for x in quando.leggi_registro()["mesi"]})
    if prova:
        giorno = ultimo
        fatti = quando.leggi_registro()["mesi"]
        if fatti and fatti[-1]["decisione"][:7] >= str(ultimo)[:7]:
            raise DaRiprovare("le previsioni di questo mese ci sono gia', il diario e' in laboratorio/diretta/DIARIO.md")
    elif atteso is None:
        raise SystemExit("Niente da fare: " + motivo)
    elif ultimo < atteso:
        raise DaRiprovare("l'archivio e' fermo al %s, serve il %s" % (ultimo, atteso))
    else:
        giorno = atteso                 # se quel giorno la borsa e' rimasta chiusa a sorpresa, vale l'ultima seduta prima
    shutil.rmtree(uscita, ignore_errors=True)
    if os.path.isdir(quando.CARTELLA):
        shutil.copytree(quando.CARTELLA, uscita)
    os.makedirs(uscita, exist_ok=True)
    with tempfile.TemporaryDirectory() as d:
        npz = os.path.join(d, "dati.npz")
        prepara(archivio, DAL, str(giorno), npz)
        m = carica(npz)
    return passo(m, adesso, uscita, {"al": str(m.cal[-1]), "impronta": impronta(os.path.join(archivio, "prices.parquet"))[:16]})


if __name__ == "__main__":
    prova = "--prova" in sys.argv
    pronto = "no"
    try:
        main(sys.argv[1], sys.argv[2], prova)
        pronto = "si"
        with open(os.path.join(sys.argv[2], "DIARIO.md"), encoding="utf-8") as f:
            print(f.read())
    except DaRiprovare as x:
        print("Riprovo al prossimo lancio:", x)
        ferma = quando.mese_da_fare(dt.datetime.now(dt.timezone.utc), {y["decisione"][:7] for y in quando.leggi_registro()["mesi"]})[0]
        if not prova and ferma and (dt.date.today() - ferma).days >= 5:
            raise SystemExit("L'archivio dei prezzi e' fermo da troppi giorni: serve un controllo.")
    if os.environ.get("GITHUB_OUTPUT"):
        with open(os.environ["GITHUB_OUTPUT"], "a") as f:
            f.write("pronto=%s\n" % pronto)
