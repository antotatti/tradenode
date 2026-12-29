#!/usr/bin/env python3
"""Il messaggio mensile su Telegram: il resoconto del laboratorio, diverso da quello della sera.

La sera arriva un testo con l'icona 📊. Questo arriva una volta al mese, ha un'immagine e comincia con 🧪.
Solo libreria standard; usa gli stessi due secret del bot serale (TELEGRAM_TOKEN e TELEGRAM_CHAT_ID).

Uso:
  python3 avviso.py mese <cartella della diretta> [immagine.png]     dopo che le previsioni sono state salvate
  python3 avviso.py esempio <cartella della diretta> [immagine.png]  lo stesso messaggio, segnato come esempio
  python3 avviso.py guasto                                           il lancio mensile si e' fermato
"""
import datetime as dt
import html
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
import uuid
from zoneinfo import ZoneInfo

import testi as tx

API = os.environ.get("TELEGRAM_API") or "https://api.telegram.org"
REPO = os.environ.get("GITHUB_REPOSITORY") or "antotatti/tradenode"
DIARIO = "https://github.com/%s/blob/main/laboratorio/diretta/DIARIO.md" % REPO
DIDASCALIA = 1024                       # quanti caratteri accetta Telegram sotto un'immagine


class Errore(Exception):
    pass


# ------------------------------------------------------------ le parole

def quante(n, una, tante):
    return "%d %s" % (n, una if n == 1 else tante)


def elenco(u):
    righe = ["%s: %s" % (nome, ", ".join(html.escape(n) for n in u[k])) for nome, k in
             (("Restano", "tieni"), ("Entrano", "entra"), ("Escono", "esce")) if u[k]]
    return "<blockquote expandable>%s</blockquote>" % "\n".join(righe) if righe else ""


def lunghezza(testo):
    """Come conta Telegram: senza le etichette, e le emoji valgono due."""
    return len(html.unescape(re.sub(r"<[^>]+>", "", testo)).encode("utf-16-le")) // 2


def fuori_dal_mercato(u):
    return "resta fuori: l'S&amp;P 500 è sotto la sua media a 200 giorni (%s). I soldi finti restano in liquidità." % tx.pc(u["sp500_su_media"])


def primo(reg, con_immagine):
    u = reg["mesi"][-1]
    per = tx.mese(u["vale_da"])
    t = ["🧪 <b>Laboratorio mensile: si comincia</b>", ""]
    if u["investito"]:
        t.append("L'algoritmo ha studiato %s esempi e ha scelto <b>%d azioni</b> per %s." % (tx.numero(u["esempi_studiati"]), len(u["entra"]), per))
        if not con_immagine:
            t.append(elenco(u))
        t.append("Valgono %s." % tx.dell_apertura(u["vale_da"]))
    else:
        t.append("L'algoritmo ha studiato %s esempi, ma per %s %s" % (tx.numero(u["esempi_studiati"]), per, fuori_dal_mercato(u)))
    t += ["", "Il primo risultato arriva a fine %s. Il resoconto del laboratorio arriva una volta al mese, sempre con un'immagine: "
          "il messaggio della sera resta com'è." % per.split()[0]]
    return t


def mensile(reg):
    r, u = tx.riassunto(reg), reg["mesi"][-1]
    a, b = round(r["algoritmo"], 3), round(r["sp500"], 3)
    quando = "In questo periodo" if "-" in r["periodo"] else "Questo mese"
    t = ["🧪 <b>Laboratorio mensile: %s</b>" % r["periodo"], "",
         "Algoritmo <b>%s</b>, S&amp;P 500 <b>%s</b>. %s %s." % (tx.pc(a), tx.pc(b), quando,
                                                                "ha fatto meglio l'algoritmo" if a > b else "ha fatto meglio l'indice" if a < b else "sono alla pari")]
    n = r["caso_meglio"]
    if n > tx.SOGLIA_CASO:
        t.append("Dall'inizio %s a caso su 1.000 %s fatto meglio: troppi per parlare di bravura." % (quante(n, "giocatore", "giocatori"), "ha" if n == 1 else "hanno"))
    else:
        t.append("Dall'inizio solo %s a caso su 1.000 %s fatto meglio: per ora non sembra fortuna." % (quante(n, "giocatore", "giocatori"), "ha" if n == 1 else "hanno"))
    t.append("")
    per = r["prossimo"].split()[0]
    if u["investito"]:
        pezzi = [p for n, p in ((r["restano"], quante(r["restano"], "azione resta", "azioni restano")), (r["entrano"], quante(r["entrano"], "entra", "entrano")),
                                (r["escono"], quante(r["escono"], "esce", "escono"))) if n]
        t += ["<b>Per %s:</b> %s." % (per, ", ".join(pezzi)), elenco(u)]
    else:
        t.append("<b>Per %s</b> %s" % (per, fuori_dal_mercato(u)))
    t += ["⚠️ " + html.escape(x) for x in r["note"]]
    if r["giudizio"]:
        c = r["giudizio"]
        fine = "<b>Giudizio dopo %d mesi: %s.</b> %s" % (tx.MESI_GIUDIZIO, "superato" if c["superato"] else "non superato",
                                                       "Non basta ancora per i soldi veri: parlane con Claude." if c["superato"] else
                                                       "Con questo algoritmo non si va avanti: parlane con Claude.")
    else:
        fine = "Mese %d di %d, soldi finti. Si giudica %s." % (r["chiusi"], tx.MESI_GIUDIZIO, tx.quando_si_giudica(reg))
    return t + [fine]


def messaggio(reg, con_immagine=True, esempio=False):
    """Il testo del mese e il pulsante."""
    righe = mensile(reg) if any(x["esito"] for x in reg["mesi"]) else primo(reg, con_immagine)
    if esempio:
        righe[0] = righe[0].replace("🧪 <b>L", "🧪 <b>Esempio, l")
        righe += ["", "<i>È solo un esempio, con mesi veri del 2019-2020 rifatti dal programma. Il primo messaggio vero arriva dopo il 31 dicembre.</i>"]
    testo = "\n".join(righe)
    if con_immagine and lunghezza(testo) > DIDASCALIA:
        testo = "\n".join(r for r in righe if not r.startswith("<blockquote"))
    return testo, ("Apri il diario", DIARIO)


def guasto():
    return ("⚠️🧪 <b>Laboratorio mensile: il lancio di oggi non è riuscito</b>\n\nLe previsioni di fine mese non sono ancora state salvate. "
            "Il programma riprova da solo nelle prossime ore. Se domani non è arrivato niente, scrivi a Claude \"controlla il laboratorio mensile\"."
            "\n\nIl paper trading della sera non c'entra e continua.", ("Apri Actions", "https://github.com/%s/actions/workflows/tradenode-diretta.yml" % REPO))


# ------------------------------------------------------------ l'invio

def segreto(nome):
    return (os.environ.get(nome) or "").strip()


def di_notte(adesso=None):
    """Dalle 23 alle 8 italiane arriva senza suono, come i messaggi della sera."""
    x = (adesso or dt.datetime.now(dt.timezone.utc)).astimezone(ZoneInfo("Europe/Rome")).hour
    return x >= 23 or x < 8


def modulo(campi, immagine):
    """I dati di un modulo web con un file dentro."""
    b = uuid.uuid4().hex
    pezzi = [("--%s\r\nContent-Disposition: form-data; name=\"%s\"\r\n\r\n%s\r\n" % (b, k, v)).encode("utf-8") for k, v in campi.items()]
    if immagine:
        with open(immagine, "rb") as f:
            pezzi += [("--%s\r\nContent-Disposition: form-data; name=\"photo\"; filename=\"laboratorio.png\"\r\nContent-Type: image/png\r\n\r\n" % b).encode(),
                      f.read(), b"\r\n"]
    return b"".join(pezzi) + ("--%s--\r\n" % b).encode(), "multipart/form-data; boundary=" + b


def chiama(metodo, campi, immagine=None, tentativi=5, pausa=10):
    """Chiama Telegram. Gli errori non riportano mai l'indirizzo, perche' contiene la chiave."""
    corpo, tipo = modulo(campi, immagine)
    guasto_ = ""
    for n in range(tentativi):
        try:
            r = urllib.request.Request("%s/bot%s/%s" % (API, segreto("TELEGRAM_TOKEN"), metodo), data=corpo, headers={"Content-Type": tipo})
            with urllib.request.urlopen(r, timeout=60) as x:
                return json.loads(x.read().decode("utf-8")).get("result")
        except urllib.error.HTTPError as e:
            guasto_ = "errore %d" % e.code
            if e.code in (400, 401, 403, 404, 413):
                break
        except (urllib.error.URLError, OSError, ValueError):
            guasto_ = "nessuna risposta"
        if n + 1 < tentativi:
            time.sleep(pausa * (n + 1))
    raise Errore("Telegram: " + guasto_) from None


def manda(testo, bottone, immagine=None, pausa=10):
    campi = {"chat_id": segreto("TELEGRAM_CHAT_ID"), "parse_mode": "HTML", "disable_notification": "true" if di_notte() else "false",
             "reply_markup": json.dumps({"inline_keyboard": [[{"text": bottone[0], "url": bottone[1]}]]})}
    if immagine:
        try:
            chiama("sendPhoto", dict(campi, caption=testo), immagine, pausa=pausa)
            return "con immagine"
        except Errore as e:             # meglio il testo senza immagine che niente
            print("immagine non inviata (%s): mando solo il testo" % e)
    chiama("sendMessage", dict(campi, text=testo, link_preview_options='{"is_disabled": true}'), pausa=pausa)
    return "solo testo"


def main(argv):
    if not segreto("TELEGRAM_TOKEN") or not segreto("TELEGRAM_CHAT_ID"):
        print("bot non ancora configurato: non mando niente")
        return 0
    try:
        if argv[0] == "guasto":
            come = manda(*guasto())
        else:
            with open(os.path.join(argv[1], "registro.json"), encoding="utf-8") as f:
                reg = json.load(f)
            immagine = argv[2] if len(argv) > 2 and os.path.exists(argv[2]) else None
            come = manda(*messaggio(reg, bool(immagine), argv[0] == "esempio"), immagine)
        print("messaggio inviato, " + come)
        return 0
    except Errore as e:
        print("ERRORE: %s" % e, file=sys.stderr)
        return 1


if __name__ == "__main__":
    if len(sys.argv) < 2 or sys.argv[1] not in ("mese", "esempio", "guasto"):
        print(__doc__)
        raise SystemExit(1)
    raise SystemExit(main(sys.argv[1:]))
