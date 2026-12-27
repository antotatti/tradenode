#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""TradeNode - avviso su Telegram con il riassunto della seduta.

Solo libreria standard. Legge i risultati gia' salvati nel repository e manda un messaggio: non tocca le regole,
il diario o gli ordini (che non esistono). Se non funziona, TradeNode continua lo stesso.

Servono due "secret" del repository, mai scritti nei file ne' nei registri:
  TELEGRAM_TOKEN    la chiave data da BotFather
  TELEGRAM_CHAT_ID  il numero della tua chat (al primo avvio te lo scrive il bot stesso)

Uso:
  python3 notifica_telegram.py nuovi FILE...   un messaggio per ogni rapporto giornaliero nuovo
  python3 notifica_telegram.py guasto          avvisa solo se manca davvero una seduta
  python3 notifica_telegram.py prova           prima configurazione, oppure rimanda l'ultimo rapporto
"""

import datetime
import html
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
import zoneinfo

import run_day as T

API = "https://api.telegram.org"
REPO = os.environ.get("GITHUB_REPOSITORY") or "antotatti/tradenode"
GIORNI = ["lunedì", "martedì", "mercoledì", "giovedì", "venerdì", "sabato", "domenica"]
MESI = ["gennaio", "febbraio", "marzo", "aprile", "maggio", "giugno", "luglio", "agosto", "settembre", "ottobre",
        "novembre", "dicembre"]
ORE_PRIMA_DI_AVVISARE = 12


class Errore(Exception):
    pass


def segreto(nome):
    return (os.environ.get(nome) or "").strip()


def chiama(metodo, dati, tentativi=3):
    """Chiama Telegram. Gli errori non riportano mai l'indirizzo, perche' contiene la chiave."""
    token = segreto("TELEGRAM_TOKEN")
    for n in range(tentativi):
        try:
            req = urllib.request.Request("%s/bot%s/%s" % (API, token, metodo), data=json.dumps(dati).encode("utf-8"),
                                         headers={"Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=30) as r:
                return json.loads(r.read().decode("utf-8")).get("result")
        except urllib.error.HTTPError as e:
            if e.code in (401, 404):
                raise Errore("Telegram non riconosce la chiave: ricopia TELEGRAM_TOKEN da BotFather") from None
            if e.code in (400, 403):
                raise Errore("Telegram non puo' scrivere in quella chat: apri il bot, premi Avvia e controlla "
                             "TELEGRAM_CHAT_ID") from None
            guasto = "errore %d" % e.code
        except (urllib.error.URLError, OSError, ValueError):
            guasto = "nessuna risposta"
        if n + 1 < tentativi:
            time.sleep(5 * (n + 1))
    raise Errore("Telegram non raggiungibile (%s)" % guasto)


def di_notte(adesso=None):
    """Dalle 23 alle 8 italiane il messaggio arriva senza suono: i giri di TradeNode finiscono spesso di notte."""
    ora = (adesso or datetime.datetime.now(datetime.timezone.utc)).astimezone(zoneinfo.ZoneInfo("Europe/Rome")).hour
    return ora >= 23 or ora < 8


def manda(testo, bottone=None, chat=None):
    dati = {"disable_notification": di_notte(), "chat_id": chat or segreto("TELEGRAM_CHAT_ID"), "text": testo[:4000], "parse_mode": "HTML",
            "link_preview_options": {"is_disabled": True}}
    if bottone:
        dati["reply_markup"] = {"inline_keyboard": [[{"text": bottone[0], "url": bottone[1]}]]}
    return chiama("sendMessage", dati)


def data_estesa(ds):
    d = datetime.date.fromisoformat(ds)
    return "%s %d %s" % (GIORNI[d.weekday()], d.day, MESI[d.month - 1])


def riga_confronto(testo, inizio):
    """Le celle della tabella del confronto con l'indice, come le scrive run_day.py: (dollari, percentuale)."""
    for r in testo.splitlines():
        if r.startswith("| " + inizio):
            c = [x.strip() for x in r.strip("|").split("|")]
            return c[1], c[2]
    return None


def messaggio(ds):
    """Il riassunto di una seduta: (testo, bottone)."""
    cfg = T.carica_config(os.path.join(T.ROOT, "config", "config.json"))
    dia = lambda f: T.leggi_csv(os.path.join(T.DATI, "diario", f))
    g = next((x for x in dia("giornate.csv") if x["data"] == ds), None)
    tutte = [r for r in dia("operazioni.csv") if r["data"] <= ds]
    oggi = [r for r in tutte if r["data"] == ds]
    t = ["📊 <b>TradeNode, %s</b>" % data_estesa(ds)]
    if not g or g["stato"] != "ok":
        t += ["", "Seduta non valutata: mancava la lista dei titoli."]
    elif not oggi:
        t += ["", "Nessuna operazione: nessun segnale ha superato i controlli."]
    else:
        t += ["Risultato di giornata: <b>%s</b> (soldi finti)" % T.usd(g["netto_usd"]), ""]
        for r in oggi:
            n = float(r["netto_usd"])
            segno = "⚪" if r["esito"] == "incompleto" or abs(n) < 0.05 else "🟢" if n > 0 else "🔴"
            t.append("%s %s: %s, %s" % (segno, html.escape(r["titolo"]), T.usd(n),
                                        {"stop": "fermata dallo stop", "obiettivo": "obiettivo raggiunto",
                                         "chiusura": "chiusa a fine giornata"}.get(r["esito"], "dati incompleti")))
        if g["lista_in_ritardo"] == "si":
            t.append("Lista preparata in ritardo: questa seduta non conta nelle statistiche.")
    st = T.statistiche(tutte)
    if st["n"]:
        c = cfg["criteri"]
        t += ["", "<b>Dall'inizio</b>", "Operazioni: %d su %d" % (st["n"], c["operazioni_minime"]),
              "Settimane: %s su %d" % (T.it(st["settimane"], 1), c["settimane_minime"])]
        conf = T.confronto_indice(tutte, cfg, ds)
        bot, indice = riga_confronto(conf, "TradeNode"), riga_confronto(conf, "%s comprato" % T.INDICE)
        if bot and indice:
            t += ["TradeNode: %s (%s)" % bot, "Indice: %s (%s)" % indice]
        else:
            t.append("TradeNode: %s" % T.usd(st["netto_totale"]))
        limite = float(cfg["regole"]["budget"]) * float(c["drawdown_max_pct"]) / 100
        if st["drawdown_usd"] > limite:
            t.append("⚠️ Calo massimo %s $: ha superato il limite di %s $." % (T.it(st["drawdown_usd"], 2), T.it(limite, 0)))
    # lista della seduta dopo
    E = T.carica_entry()
    d = datetime.date.fromisoformat(ds)
    dopo = T.prossimo_giorno(E, d)
    lista = T.leggi_json(os.path.join(T.DATI, "liste", dopo.isoformat() + ".json"))
    if not lista:
        nota = "non ancora pronta"
    elif T.lista_non_aggiornata(lista, d):
        nota = "provvisoria, verrà rifatta prima dell'apertura"
    else:
        nota = "pronta, %d titoli" % len(lista.get("simboli", []))
    t += ["", "Lista di %s: %s." % (data_estesa(dopo.isoformat()), nota)]
    base = "https://github.com/%s/blob/main/data/rapporti/" % REPO
    if dopo.isocalendar()[:2] != d.isocalendar()[:2]:
        t += ["", "🗓️ Settimana finita: scrivi a Claude \"fai la revisione\"."]
        anno, sett, _ = d.isocalendar()
        return "\n".join(t), ("Apri il rapporto settimanale", base + "settimanali/%d-W%02d.md" % (anno, sett))
    return "\n".join(t), ("Apri il rapporto", base + "giornalieri/%s.md" % ds)


def cmd_nuovi(percorsi):
    date = sorted({m.group(1) for p in percorsi for m in [re.search(r"giornalieri/(\d{4}-\d\d-\d\d)\.md$", p)] if m})
    if not date:
        print("nessun rapporto nuovo: non mando niente")
        return
    for ds in date[-5:]:
        manda(*messaggio(ds))
        print("inviato il riassunto del %s" % ds)


def cmd_guasto(adesso=None):
    """Un giro fallito di notte e' normale (Yahoo in ritardo): il giro dopo recupera. Avviso solo se, molte ore dopo
    la chiusura, l'ultima seduta non e' ancora stata elaborata."""
    E = T.carica_entry()
    adesso = adesso or E.utc_now()
    atteso = T.ultimo_giorno_chiuso(E, adesso, 0)
    stato = T.leggi_json(os.path.join(T.DATI, "stato.json"), {}) or {}
    chiusura = E.eastern_to_utc(datetime.datetime.combine(atteso, E.session(atteso)[1]))
    ore = (adesso - chiusura).total_seconds() / 3600
    if stato.get("ultimo_elaborato", "") >= atteso.isoformat():
        print("giro fallito, ma l'ultima seduta e' gia' stata elaborata: non avviso")
    elif ore < ORE_PRIMA_DI_AVVISARE:
        print("giro fallito, ma i prossimi possono ancora recuperare: non avviso")
    else:
        manda("⚠️ <b>TradeNode: la seduta di %s non è stata ancora elaborata</b>\n\nL'ultimo giro è fallito. Apri "
              "Actions, copia le ultime righe dell'errore e incollale a Claude." % data_estesa(atteso.isoformat()),
              ("Apri Actions", "https://github.com/%s/actions" % REPO))
        print("inviato l'avviso di guasto")


def cmd_prova():
    if segreto("TELEGRAM_CHAT_ID"):
        ultimo = (T.leggi_json(os.path.join(T.DATI, "stato.json"), {}) or {}).get("ultimo_elaborato")
        testo, bottone = messaggio(ultimo)
        manda("✅ Il bot funziona. Questo è l'ultimo rapporto:\n\n" + testo, bottone)
        print("inviato il messaggio di prova")
        return
    chat = {}
    for u in chiama("getUpdates", {"timeout": 0}) or []:
        c = (u.get("message") or {}).get("chat") or {}
        if c.get("type") == "private":
            chat[c["id"]] = True
    if not chat:
        raise Errore("nessuno ha ancora scritto al bot: aprilo su Telegram, premi Avvia e rilancia")
    for c in chat:                      # il numero va solo in chat: i registri di un repository pubblico li legge chiunque
        manda("👋 Ciao! Il numero di questa chat è:\n\n<code>%s</code>\n\nToccalo per copiarlo, poi salvalo su GitHub come "
              "secret con nome TELEGRAM_CHAT_ID e rilancia la prova." % c,
              ("Apri la pagina dei secret", "https://github.com/%s/settings/secrets/actions/new" % REPO), chat=c)
    print("numero della chat inviato su Telegram")


def main(argv):
    if not argv or argv[0] not in ("nuovi", "guasto", "prova"):
        print(__doc__)
        return 1
    if not segreto("TELEGRAM_TOKEN") or (argv[0] != "prova" and not segreto("TELEGRAM_CHAT_ID")):
        if argv[0] == "prova":
            print("ERRORE: manca il secret TELEGRAM_TOKEN", file=sys.stderr)
            return 1
        print("bot non ancora configurato: non mando niente")
        return 0
    try:
        {"nuovi": lambda: cmd_nuovi(argv[1:]), "guasto": cmd_guasto, "prova": cmd_prova}[argv[0]]()
        return 0
    except Errore as e:
        print("ERRORE: %s" % e, file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
