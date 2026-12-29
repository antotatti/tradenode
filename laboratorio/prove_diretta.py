#!/usr/bin/env python3
"""Prove automatiche della diretta, su un mercato inventato. Uso: python3 prove_diretta.py

Si rifa' la diretta mese per mese dando al programma solo i giorni gia' passati, e si controlla che scelte, conto e
previsioni giuste siano gli stessi che il laboratorio trova guardando tutto il periodo in una volta.
"""
import copy
import datetime as dt
import json
import os
import tempfile
import warnings

import numpy as np

import apprendimento as ap
import diretta as di
import motore as mo
import quando as q
import testi as tx
import versioni as ve
from dati import Mercato
from prove import controlla, mercato_finto
from quinto_giro import Sapere, ciclo_mensile, decisioni, misura

warnings.filterwarnings("ignore")
UTC = dt.timezone.utc


def taglia(m, t):
    """Lo stesso mercato, ma il giorno dopo t non esiste ancora."""
    g = [{k: (list(v) if k == "nomi" else v[:t + 1].copy()) for k, v in x.items()} for x in (m.F, m.A)]
    return Mercato(m.cal[:t + 1].copy(), g[0], g[1], m.membri[:t + 1].copy(), m.rf[:t + 1].copy(), m.da)


def mercato_ny(seme, T):
    """Il mercato inventato, ma con le sedute vere di New York."""
    m = mercato_finto(seme, T=T)
    giorni, g = [], dt.date(2001, 1, 1)
    while len(giorni) < T:
        g = q.prossima(g)
        giorni.append(g)
    return Mercato(np.array(giorni, "datetime64[D]"), m.F, m.A, m.membri, m.rf)


def sera(m, t):
    """L'ora in cui gira il programma: la mattina dopo la seduta t, prima dell'apertura."""
    return dt.datetime.combine(m.cal[t + 1].astype(object), dt.time(8, 0), tzinfo=UTC)


def prova_calendario():
    veri = "2026-01-01 2026-01-19 2026-02-16 2026-04-03 2026-05-25 2026-06-19 2026-07-03 2026-09-07 2026-11-26 2026-12-25 " \
           "2027-01-01 2027-01-18 2027-02-15 2027-03-26 2027-05-31 2027-06-18 2027-07-05 2027-09-06 2027-11-25 2027-12-24"
    controlla("calendario: festivi di Wall Street 2026 e 2027", {str(x) for a in (2026, 2027) for x in q.festivi(a)} == set(veri.split()))

    def quando(testo, scritti=()):
        g = q.mese_da_fare(dt.datetime.fromisoformat(testo).replace(tzinfo=UTC), set(scritti))[0]
        return str(g) if g else None
    controlla("prima della chiusura del 31 dicembre non c'e' niente da fare", quando("2026-12-31T20:59") is None)
    controlla("dopo la chiusura tocca al 31 dicembre", quando("2027-01-01T06:00") == "2026-12-31")
    controlla("un mese gia' scritto non si rifa'", quando("2027-01-02T06:00", ["2026-12"]) is None)
    controlla("dopo 10 giorni il mese si salta", quando("2027-01-12T06:00") is None)
    v = [str(q.vale_da(dt.datetime.fromisoformat(x).replace(tzinfo=UTC))) for x in
         ("2027-01-01T06:00", "2027-01-04T13:59", "2027-01-04T14:01", "2027-04-01T12:59", "2027-04-01T13:01")]
    controlla("le previsioni valgono dalla prima apertura con 30 minuti di margine, ora legale compresa",
              v == ["2027-01-04", "2027-01-04", "2027-01-05", "2027-04-01", "2027-04-02"])


def prova_replica():
    """Il cuore della prova: la diretta un mese alla volta contro il laboratorio tutto insieme."""
    ap.ESEMPI_MINIMI = 500
    m = mercato_ny(9, 1400)
    m.A["VAL"] *= np.random.default_rng(5).uniform(0.9, 1.1, m.A["VAL"].shape)
    s = Sapere(m)
    previsioni, _ = ciclo_mensile(s, anni_studio=2)
    fine = [int(t) for t in np.where(m.fine_mese)[0] if t in previsioni and t > 760][:27]   # servono tre anni di storia
    dec = decisioni(s, {t: previsioni[t] for t in fine})["V37"]
    conto = mo.simula(m.A["E"], m.A["C"], {t: dec[t] for t in fine[:-1]}, ve.COSTO_AZIONI, m.rf, fine[0], fine[-1])["valore"]
    cambio, vecchio = 12, None          # a meta' strada un'azienda cambia sigla
    with tempfile.TemporaryDirectory() as d:
        copie = []
        for i, t in enumerate(fine):
            x = taglia(m, t)
            if i >= cambio:
                x.A["nomi"][vecchio] = "NUOVA"
            r = di.passo(x, sera(m, t), d, minimo=30)
            if i == cambio - 1:
                vecchio = m.A["nomi"].index(r["mesi"][-1]["entra"][0] if r["mesi"][-1]["entra"] else r["mesi"][-1]["tieni"][0])
            copie.append(copy.deepcopy(r["mesi"]))
        nomi = m.A["nomi"]
        nuovi = list(nomi)
        nuovi[vecchio] = "NUOVA"
        mesi = r["mesi"]
        bene = all(set((nuovi if i >= cambio else nomi)[j] for j in dec[t].tieni) == set(mesi[i]["tieni"])
                   and [(nuovi if i >= cambio else nomi)[j] for j in dec[t].entra] == mesi[i]["entra"] for i, t in enumerate(fine))
        controlla("diretta e laboratorio fanno le stesse scelte", bene, "%d mesi, %d con il conto investito" % (
            len(fine), sum(x["investito"] for x in mesi)))
        a = np.array([x["esito"]["algoritmo"] for x in mesi[:-1]])
        b = np.array([conto[u - fine[0]] / conto[t - fine[0]] - 1 for t, u in zip(fine, fine[1:])])
        controlla("diretta e laboratorio trovano lo stesso guadagno ogni mese", np.abs(a - b).max() < 2e-6,
                  "scarto massimo %.7f, sigla cambiata a meta' strada compresa" % np.abs(a - b).max())
        g = [misura(s, t, u, previsioni[t][0], previsioni[t][1])["giuste"] for t, u in zip(fine, fine[1:])]
        controlla("e la stessa quota di previsioni giuste", np.abs(np.array(g) - [x["esito"]["giuste"] for x in mesi[:-1]]).max() < 1e-4)
        fermi = all(x == y for i in range(len(copie) - 1) for x, y in zip(copie[i][:-1], copie[i + 1]))
        controlla("i mesi gia' scritti non cambiano piu'", fermi)
        controlla("il giudizio arriva solo al mese 24", [i for i, x in enumerate(mesi) if x["esito"] and "giudizio" in x["esito"]] == [23])
        caso = [x["esito"]["caso_meglio"] for x in mesi[:-1]]
        controlla("i giocatori a caso non stanno tutti da una parte", min(caso) > 0 and max(caso) < 1000, "da %d a %d su 1.000" % (min(caso), max(caso)))
        testo = open(os.path.join(d, "DIARIO.md"), encoding="utf-8").read()
        controlla("il diario ha tutti i mesi e il giudizio", testo.count("%** |") == 0 and "Giudizio dopo 24 mesi" in testo
                  and sum(testo.count("| %s " % tx.mese(x["vale_da"])) for x in mesi[:-1]) >= 26)
        try:
            di.passo(taglia(m, fine[-1]), sera(m, fine[-1]), d, minimo=30)
            rifiuta = False
        except SystemExit:
            rifiuta = True
        controlla("lo stesso mese non si scrive due volte", rifiuta)
    return m, fine


def prova_salvataggio(m, fine):
    """Il controllo prima di salvare: accetta un mese nuovo, rifiuta chi ritocca il passato o arriva tardi."""
    with tempfile.TemporaryDirectory() as d:
        a, b = os.path.join(d, "repo"), os.path.join(d, "nuovo")
        os.makedirs(b)
        ora = sera(m, fine[0])
        di.passo(taglia(m, fine[0]), ora, b, minimo=30)
        q.salva(b, cartella=a, adesso=ora)
        controlla("si salva il primo mese", sorted(os.listdir(a)) == ["DIARIO.md", "previsioni", "registro.json"])
        ora = sera(m, fine[1])
        di.passo(taglia(m, fine[1]), ora, b, minimo=30)
        r = json.load(open(os.path.join(b, "registro.json")))
        v = q.leggi_registro(a)
        controlla("un mese nuovo va bene", q.controlla_novita(v, r, ora) is None)
        storto = copy.deepcopy(r)
        storto["mesi"][0]["entra"][0] = "ALTRA"
        controlla("una scelta vecchia ritoccata viene rifiutata", "cambiato" in q.controlla_novita(v, storto, ora))
        controlla("chi arriva dopo l'apertura viene rifiutato", "tardi" in q.controlla_novita(v, r, ora + dt.timedelta(days=5)))
        q.salva(b, cartella=a, adesso=ora)
        controlla("un esito gia' scritto non si riscrive", q.controlla_novita(q.leggi_registro(a), r, ora) is not None)


def prova_ritardo_e_salto(m, fine):
    """Previsioni scritte a seduta aperta: si compra il giorno dopo. Un mese saltato: si misura tutto il periodo."""
    with tempfile.TemporaryDirectory() as d:
        t = fine[3]
        tardi = q.apertura(m.cal[t + 1].astype(object)) + dt.timedelta(minutes=5)
        r = di.passo(taglia(m, t), tardi, d, minimo=30)
        controlla("scritte ad apertura passata, valgono dalla seduta dopo", r["mesi"][0]["vale_da"] == str(q.prossima(m.cal[t + 1].astype(object))))
        u = fine[5]                     # il mese fine[4] manca
        r = di.passo(taglia(m, u), sera(m, u), d, minimo=30)
        e = int(np.searchsorted(m.cal, np.datetime64(r["mesi"][0]["vale_da"])))
        w = [m.A["nomi"].index(n) for n in r["mesi"][0]["entra"]]
        atteso = 0.0
        if w:
            atteso = float((m.A["C"][u, w] / m.A["E"][e, w]).mean() / (1 + ve.COSTO_AZIONI) - 1)
        controlla("con un mese saltato il guadagno copre tutto il periodo", abs(r["mesi"][0]["esito"]["algoritmo"] - atteso) < 1e-6 or not w,
                  "%.4f" % atteso)
        controlla("e il diario lo dice", "-" in tx.periodo(r["mesi"][0]))


def prova_giocatori(m, fine):
    """Se i titoli tra cui scegliere sono proprio i 20 dell'algoritmo, ogni giocatore deve avere il suo stesso conto."""
    with tempfile.TemporaryDirectory() as d:
        t = next(x for x in fine if x > 760)
        r = di.passo(taglia(m, t), sera(m, t), d, minimo=30)
        g = r["mesi"][0]["decisione"]
        di.scrivi_previsioni(d, g, [dict(x, calma=bool(x["scelta"])) for x in di.leggi_previsioni(d, g)])
        u = next(x for x in fine if x > t)
        p = di.Percorso(taglia(m, u), r, d)
        v = p.giocatori_a_caso()
        controlla("un giocatore con gli stessi 20 titoli ha lo stesso conto dell'algoritmo", r["mesi"][0]["investito"]
                  and np.abs(v / p.algoritmo["valore"][-1] - 1).max() < 5e-6, "scarto massimo %.7f" % np.abs(v / p.algoritmo["valore"][-1] - 1).max())


def prova_azienda_sparita():
    m = mercato_ny(9, 900)
    t = int([x for x in np.where(m.fine_mese)[0] if x > 760][0])
    with tempfile.TemporaryDirectory() as d:
        r = di.passo(taglia(m, t), sera(m, t), d, minimo=30)
        scelti = r["mesi"][0]["entra"]
        controlla("il mese di prova e' investito", len(scelti) == 20)
        j = m.A["nomi"].index(scelti[0])
        for k in "OHLCE":
            m.A[k][t + 6:, j] = np.nan
        m.A["VAL"][t + 6:, j] = np.nan
        u = int([x for x in np.where(m.fine_mese)[0] if x > t][0])
        r = di.passo(taglia(m, u), sera(m, u), d, minimo=30)
        w = [m.A["nomi"].index(n) for n in scelti]
        P = np.array([m.A["C"][t + 5 if x == j else u, x] / m.A["E"][t + 1, x] for x in w])
        atteso = P.mean() / (1 + ve.COSTO_AZIONI) - 1
        controlla("chi sparisce dalla borsa conta al suo ultimo prezzo", abs(r["mesi"][0]["esito"]["algoritmo"] - atteso) < 2e-4, "%.4f" % atteso)


def prova_dati_rotti():
    m = taglia(mercato_ny(9, 900), 800)
    m.A["C"][-1] = m.A["C"][-2]
    try:
        di.controlla_dati(m, 30)
        ok = False
    except SystemExit:
        ok = True
    controlla("prezzi fermi al giorno prima: il programma si rifiuta", ok)


if __name__ == "__main__":
    prova_calendario()
    mercato, date = prova_replica()
    prova_salvataggio(mercato, date)
    prova_ritardo_e_salto(mercato, date)
    prova_giocatori(mercato, date)
    prova_azienda_sparita()
    prova_dati_rotti()
    print("tutte le prove della diretta superate")
