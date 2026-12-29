#!/usr/bin/env python3
"""Prove automatiche del messaggio mensile. Uso: python3 prove_avviso.py

Niente parte davvero: l'invio si prova contro un Telegram finto acceso su questo computer. I numeri vengono da
esempio_diretta/, tredici mesi veri del 2019-2020 rifatti dal programma.
"""
import contextlib
import copy
import http.server
import io
import json
import os
import re
import tempfile
import threading

import avviso as av
import testi as tx
from prove import controlla

QUI = os.path.dirname(os.path.abspath(__file__))
ESEMPIO = os.path.join(QUI, "esempio_diretta")
CHIAVE = "123456:chiave-finta-per-le-prove"


def registro():
    with open(os.path.join(ESEMPIO, "registro.json"), encoding="utf-8") as f:
        return json.load(f)


def situazioni():
    """Tutti i messaggi che possono partire."""
    r = registro()
    fuori = {"esempio": r}
    x = copy.deepcopy(r)
    x["mesi"] = x["mesi"][:1]
    x["mesi"][0]["esito"] = None
    fuori["primo"] = x
    y = copy.deepcopy(x)
    y["mesi"][0].update(investito=False, entra=[], sp500_su_media=-0.02)
    fuori["primo, fuori dal mercato"] = y
    z = copy.deepcopy(r)
    z["mesi"][-1].update(investito=False, tieni=[], entra=[], sp500_su_media=-0.08)
    z["mesi"][-2]["esito"].update(caso_meglio=1, note=["non più trovati nell'archivio, esclusi dal conto: AB&C <x>"])
    fuori["si esce, con una nota"] = z
    g = copy.deepcopy(r)
    g["mesi"][-2]["esito"].update(giudizio={"superato": False}, algoritmo=0.01, sp500=0.01)
    fuori["giudizio"] = g
    s = copy.deepcopy(r)
    s["mesi"][-2]["vale_da"] = "2019-11-01"
    fuori["mesi saltati"] = s
    return fuori


def prova_testi():
    for nome, r in situazioni().items():
        for immagine in (True, False):
            t, b = av.messaggio(r, immagine, nome == "esempio")
            bene = t.startswith("🧪 <b>") and "📊" not in t and "None" not in t and "nan" not in t and "  " not in t
            senza = re.sub(r"</?(b|i|blockquote|blockquote expandable)>", "", t)
            bene = bene and "<" not in senza and ">" not in senza and not re.search(r"&(?!amp;|lt;|gt;|quot;|#x27;)", senza)
            bene = bene and all(t.count("<%s" % e) == t.count("</%s" % e) for e in ("b>", "i>", "blockquote"))
            controlla("messaggio: %s%s" % (nome, "" if immagine else ", senza immagine"), bene and av.lunghezza(t) <= (1024 if immagine else 4096)
                      and b[1].startswith("https://github.com/"), "%d caratteri" % av.lunghezza(t))
    lungo = copy.deepcopy(registro())
    lungo["mesi"][-1]["tieni"] = ["TITOLO%d" % i for i in range(200)]
    controlla("se il testo e' troppo lungo per l'immagine si toglie l'elenco", av.lunghezza(av.messaggio(lungo, True)[0]) <= 1024)
    controlla("date: 1° del mese, dall'8 e dall'11", (tx.dal("2027-02-01"), tx.dal("2027-03-08"), tx.dell_apertura("2027-01-11"))
              == ("dal 1° febbraio 2027", "dall'8 marzo 2027", "dall'apertura di Wall Street dell'11 gennaio 2027"))
    controlla("numeri: niente meno zero, virgola e punto all'italiana", (tx.pc(-0.0001), tx.pc(-0.0234), tx.numero(12345.6)) == ("0,0%", "−2,3%", "12.346"))


def prova_invio():
    ricevuti, risposte = [], []

    class Finto(http.server.BaseHTTPRequestHandler):
        def do_POST(self):
            corpo = self.rfile.read(int(self.headers["Content-Length"]))
            ricevuti.append((self.path, self.headers["Content-Type"], corpo))
            codice = risposte.pop(0) if risposte else 200
            self.send_response(codice)
            self.end_headers()
            self.wfile.write(b'{"ok": true, "result": {}}')

        def log_message(self, *a):
            pass
    s = http.server.HTTPServer(("127.0.0.1", 0), Finto)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    vecchi = {k: os.environ.get(k) for k in ("TELEGRAM_TOKEN", "TELEGRAM_CHAT_ID")}
    os.environ.update(TELEGRAM_TOKEN=CHIAVE, TELEGRAM_CHAT_ID="42")
    indirizzo, av.API = av.API, "http://127.0.0.1:%d" % s.server_port
    try:
        with tempfile.TemporaryDirectory() as d:
            foto = os.path.join(d, "x.png")
            dati = b"\x89PNG\r\n\x1a\n" + bytes(range(256)) * 20
            open(foto, "wb").write(dati)
            t, b = av.messaggio(registro())
            come = av.manda(t, b, foto, pausa=0)
            p, tipo, corpo = ricevuti[-1]
            campo = re.search(rb'name="caption"\r\n\r\n(.*?)\r\n--', corpo, re.S).group(1).decode()
            controlla("l'immagine parte intera, con il testo sotto e il pulsante", come == "con immagine" and p.endswith("/sendPhoto") and tipo.startswith("multipart/form-data")
                      and dati in corpo and campo == t and b"Apri il diario" in corpo and b'name="chat_id"\r\n\r\n42' in corpo)
            risposte[:] = [400, 200]
            n = len(ricevuti)
            with contextlib.redirect_stdout(io.StringIO()):
                come = av.manda(t, b, foto, pausa=0)
            controlla("se l'immagine viene rifiutata parte il solo testo", come == "solo testo" and [x[0].rsplit("/", 1)[1] for x in ricevuti[n:]] == ["sendPhoto", "sendMessage"])
            risposte[:] = [500, 429, 200]
            n = len(ricevuti)
            av.manda(t, b, None, pausa=0)
            controlla("se Telegram e' occupato riprova", len(ricevuti) - n == 3)
            risposte[:] = [401] * 5
            uscita = io.StringIO()
            with contextlib.redirect_stdout(uscita), contextlib.redirect_stderr(uscita):
                codice = av.main(["guasto"])
            controlla("un errore non scrive mai la chiave", codice == 1 and CHIAVE not in uscita.getvalue() and "401" in uscita.getvalue())
            risposte[:] = []
    finally:
        s.shutdown()
        av.API = indirizzo
        for k, v in vecchi.items():
            os.environ.pop(k, None) if v is None else os.environ.__setitem__(k, v)
    with contextlib.redirect_stdout(io.StringIO()):
        controlla_zero = av.main(["guasto"]) if not vecchi["TELEGRAM_TOKEN"] else 0
    controlla("senza chiave non manda niente e non si blocca", controlla_zero == 0)


def prova_schede():
    from PIL import Image

    import scheda
    with tempfile.TemporaryDirectory() as d:
        curva = open(os.path.join(ESEMPIO, "curva.json")).read()
        for i, (nome, r) in enumerate(situazioni().items()):
            c = os.path.join(d, str(i))
            os.makedirs(c)
            json.dump(r, open(os.path.join(c, "registro.json"), "w"))
            open(os.path.join(c, "curva.json"), "w").write(curva)
            scheda.disegna(c, os.path.join(c, "x.png"), nome == "esempio")
            im = Image.open(os.path.join(c, "x.png"))
            controlla("scheda: " + nome, im.size == (1080, 1350) and os.path.getsize(os.path.join(c, "x.png")) < 5e6)


if __name__ == "__main__":
    prova_testi()
    prova_invio()
    prova_schede()
    print("tutte le prove del messaggio superate")
