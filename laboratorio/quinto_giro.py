#!/usr/bin/env python3
"""Quinto giro: l'algoritmo che si riallena ogni mese (V35-V37 del protocollo).

Le funzioni di questo file sono le stesse che usa la diretta (diretta.py): quello che si prova sul passato e quello
che gira ogni mese da solo e' lo stesso programma.

Uso: python3 quinto_giro.py <allenamento.npz> [cartella risultati]
"""
import json
import os
import sys
import time
import warnings

import numpy as np

import apprendimento as ap
import correzioni as co
from motore import Cambi
from versioni import COSTO_AZIONI, _pesi, volatilita

warnings.filterwarnings("ignore")
QUI = os.path.dirname(os.path.abspath(__file__))
QUANTI, LARGHI, CALMI = 20, 40, 150


class Sapere:
    """Tutto quello che si sa di ogni azienda, giorno per giorno, piu' gli esempi gia' conclusi da studiare."""

    def __init__(self, m):
        self.m = m
        self.X = ap.informazioni(m)
        self.nomi = list(self.X)
        self.vol = volatilita(m.A["C"], 252)
        self.beta = np.clip(co.beta_vero(m), 0.0, 3.0)
        self.E, self.y, self.data, self.noto = self._esempi()

    def riga(self, t, c):
        return np.column_stack([self.X[k][t, c] for k in self.nomi])

    def scelti(self, t):
        """I titoli di cui si puo' dire qualcosa il giorno t."""
        return np.where(self.m.investibili[t] & np.isfinite(self.vol[t]) & np.isfinite(self.beta[t]))[0]

    def esito(self, a, b, c=None, compra=None):
        """Com'e' andata davvero tra la decisione a e la decisione b: rendimento dall'apertura dopo a (o del giorno
        "compra") alla chiusura di b, e voto da -0,5 a +0,5 tra tutti i titoli, tenendo conto del rischio. Chi sparisce
        conta al suo ultimo prezzo."""
        c = self.scelti(a) if c is None else c
        e = a + 1 if compra is None else compra
        with np.errstate(all="ignore"):
            r = ultimo_prezzo(self.m.A["C"][:, c], e, b) / self.m.A["E"][e, c] - 1
        buoni = np.isfinite(r) & np.isfinite(self.vol[a, c]) & np.isfinite(self.beta[a, c])
        c, r = c[buoni], r[buoni]
        z = (r - self.beta[a, c] * r.mean()) / self.vol[a, c]
        voto = (np.argsort(np.argsort(z, kind="stable"), kind="stable") / max(1, len(z) - 1) - 0.5).astype(np.float32)
        return c, r, voto

    def _esempi(self):
        date = np.where(self.m.fine_mese)[0]
        righe, ris, chi, noto = [], [], [], []
        for a, b in zip(date[:-1], date[1:]):
            if len(self.scelti(a)) < 50:
                continue
            c, _, voto = self.esito(a, b)
            righe.append(self.riga(a, c))
            ris.append(voto)
            chi.append(np.full(len(c), a))
            noto.append(np.full(len(c), b))
        return np.vstack(righe), np.concatenate(ris), np.concatenate(chi), np.concatenate(noto)

    def prevedi(self, t):
        """Riparte da zero, studia tutti i mesi gia' conclusi alla chiusura di t (l'ultimo compreso) e prevede.
        Restituisce i titoli, la previsione (da -0,5 il peggiore a +0,5 il migliore) e quanti esempi ha studiato."""
        studio = self.noto <= t
        if studio.sum() < ap.ESEMPI_MINIMI:
            return None
        c = self.scelti(t)
        Z = self.riga(t, c)
        p = np.zeros(len(c))
        for tipo in ("alberi", "lineare"):
            z = ap.modello(tipo).fit(self.E[studio], self.y[studio]).predict(Z)
            p += np.argsort(np.argsort(z, kind="stable"), kind="stable") / max(1, len(z) - 1) - 0.5
        # cinque decimali: due titoli alla pari restano alla pari e vanno in ordine alfabetico, su qualunque computer
        return c, np.round(p / 2, 5), int(studio.sum())

    def classifica_calmi(self, t, c, p):
        """I 150 titoli piu' calmi, dal piu' promettente al meno promettente."""
        k = np.argsort(self.vol[t, c], kind="stable")[:CALMI]
        k = np.sort(k)
        return c[k][np.argsort(-p[k], kind="stable")]


def ultimo_prezzo(C, a, b):
    """Ultimo prezzo conosciuto di ogni titolo tra il giorno a e il giorno b, compresi."""
    F = C[a:b + 1]
    ok = np.isfinite(F)
    i = len(F) - 1 - np.argmax(ok[::-1], 0)
    return np.where(ok.any(0), F[i, np.arange(F.shape[1])], np.nan)


def cambia(ho, ordine):
    """La regola pigra: tiene chi e' ancora tra i primi 40 e riempie i posti vuoti dall'alto della classifica."""
    larghi = set(int(j) for j in ordine[:LARGHI])
    tieni = [j for j in ho if j in larghi]
    dentro = set(tieni)
    return tieni, [int(j) for j in ordine if int(j) not in dentro][:QUANTI - len(tieni)]


def decisioni(s, previsioni):
    """Le tre versioni a partire dalle stesse previsioni."""
    acceso = co.filtro_mercato(s.m)
    N = s.m.A["C"].shape[1]
    v35, v36, v37 = {}, {}, {}
    ho36, ho37 = [], []
    for t in sorted(previsioni):
        c, p, _ = previsioni[t]
        ordine = s.classifica_calmi(t, c, p)
        v35[t] = _pesi(N, ordine[:QUANTI])
        tieni, entra = cambia(ho36, ordine)
        v36[t], ho36 = Cambi(tieni, entra), tieni + entra
        tieni, entra = cambia(ho37, ordine) if acceso[t] else ([], [])
        v37[t], ho37 = Cambi(tieni, entra), tieni + entra
    return {"V35": v35, "V36": v36, "V37": v37}


def ciclo_mensile(s, anni_studio=ap.ANNI_DI_STUDIO, dico=None):
    """Prevedi, confronta, correggi, ripeti: una volta al mese. Restituisce le previsioni e il diario mese per mese."""
    m = s.m
    anno = m.cal.astype("datetime64[Y]").astype(int) + 1970
    date = np.where(m.fine_mese)[0]
    primo = int(anno[s.data.min()]) + anni_studio
    inizio = date[anno[date] < primo][-1] if (anno[date] < primo).any() else date[0]
    previsioni, diario = {}, []
    date = date[date >= inizio]
    for i, t in enumerate(date):
        x = s.prevedi(t)
        if x is None:
            continue
        previsioni[int(t)] = x
        if i + 1 < len(date):
            c, p, n = x
            diario.append(dict(misura(s, t, date[i + 1], c, p), decisione=str(m.cal[t]), esempi_studiati=n))
        if dico and i % 24 == 0:
            dico("  %s: %d esempi studiati" % (m.cal[t], x[2]))
    return previsioni, diario


def misura(s, a, b, c, p, compra=None):
    """Quante previsioni fatte il giorno a si sono rivelate giuste alla chiusura del giorno b."""
    c2, r, voto = s.esito(a, b, c, compra)
    q = p[np.isin(c, c2)]
    q = q - q.mean()
    # sopra o sotto la meta' della classifica; 0,0001 e' molto meno di un posto in classifica e assorbe gli arrotondamenti
    return {"previsioni": int(len(q)), "giuste": float(((q > 1e-4) == (voto > 1e-4)).mean()),
            "correlazione": float(np.corrcoef(q, voto)[0, 1])}


def conti_a_caso(m, mesi, algoritmo, giocatori=1000):
    """Valore finale di 1.000 conti che a ogni fine mese scelgono 20 titoli a caso tra gli stessi 150 e pagano gli stessi
    costi dell'algoritmo. mesi: elenco di (giorno in cui si compra, colonne dei 150 oppure None se si sta fuori, seme)."""
    valore, t = np.ones(giocatori), algoritmo["fine"]
    for i, (e, c, seme) in enumerate(mesi):
        dopo = mesi[i + 1][0] if i + 1 < len(mesi) else None
        valore *= 1 - algoritmo["scambi"][e - algoritmo["inizio"]] * COSTO_AZIONI
        if c is None:
            valore *= np.prod(1 + m.rf[e:dopo if dopo else t + 1])
            continue
        fine = ultimo_prezzo(m.A["C"][:, c], e, (dopo - 1) if dopo else t)
        if dopo:
            fine = np.where(np.isfinite(m.A["E"][dopo, c]), m.A["E"][dopo, c], fine)
        with np.errstate(all="ignore"):
            r = fine / m.A["E"][e, c]
        r = np.where(np.isfinite(r), r, 1.0)
        g = np.random.default_rng([2027, seme])
        valore *= r[np.argsort(g.random((giocatori, len(c))), 1)[:, :QUANTI]].mean(1)
    return valore


def seme(giorno):
    return int(str(giorno)[:7].replace("-", ""))


NOMI = {"V35": "Impara ogni mese, tra le azioni calme", "V36": "Come V35, versione pigra",
        "V37": "Come V36 con filtro di mercato"}


def finestre(p, mesi=24):
    """In quante finestre di 24 mesi la versione avrebbe battuto l'S&P 500 e la media degli stessi titoli."""
    n = mesi * 21
    v = np.append(0, np.cumsum(np.log1p(p["spy"]["_r"])))
    fuori = {}
    for k, x in (("sp500", p["_spy"]), ("media", p["_media"])):
        b = np.log(x["valore"] / x["valore"][0])
        d = (v[n:] - v[:-n]) - (b[n:] - b[:-n])
        fuori[k] = float((d > 0).mean())
    return fuori


def main(percorso, cartella):
    from allena import Banco, controlla_periodo, riga, stampa
    from dati import carica
    m = carica(percorso)
    controlla_periodo(m)
    t0 = time.time()
    s = Sapere(m)
    print("informazioni e esempi pronti: %d esempi, %.0fs" % (len(s.y), time.time() - t0))
    previsioni, diario = ciclo_mensile(s, dico=print)
    print("%d riallenamenti in %.0fs" % (len(previsioni), time.time() - t0))
    b = Banco(m)
    righe, fuori = [], {}
    for sigla, dec in decisioni(s, previsioni).items():
        p = b.prova("azioni", dec, min(dec))
        p["_spy"], p["_media"] = b.spy(min(dec), m.T - 1), b.media(min(dec), m.T - 1)
        r = riga(sigla, NOMI[sigla], m, p)
        r["finestre_24_mesi"] = finestre(p)
        acceso = co.filtro_mercato(m)
        mesi = [(t + 1, np.sort(s.classifica_calmi(t, *previsioni[t][:2])) if sigla != "V37" or acceso[t] else None, seme(m.cal[t]))
                for t in sorted(previsioni)]
        r["caso_meglio"] = int((conti_a_caso(m, mesi, p["_sim"]) > p["_sim"]["valore"][-1]).sum())
        righe.append(r)
        fuori[sigla] = p
    stampa(righe)
    g = sum(d["giuste"] * d["previsioni"] for d in diario) / sum(d["previsioni"] for d in diario)
    ic = np.array([d["correlazione"] for d in diario])
    print("previsioni giuste %.2f%% su %d | correlazione media %.3f, t %.1f, mesi positivi %.0f%%" % (
        100 * g, sum(d["previsioni"] for d in diario), ic.mean(), ic.mean() / ic.std(ddof=1) * len(ic) ** 0.5, 100 * (ic > 0).mean()))
    for r in righe:
        print(r["versione"], "costi alti: annuo %.1f%% Sharpe %.2f | meta': %.2f/%.2f e %.2f/%.2f | media titoli %.2f | finestre di "
              "24 mesi meglio dell'S&P 500 %.0f%%, della media %.0f%% | a caso meglio %d su 1.000" % (
                  100 * r["annuo_costi_alti"], r["sharpe_costi_alti"], r["sharpe_1"], r["sharpe_1_rif"], r["sharpe_2"], r["sharpe_2_rif"],
                  r["sharpe_media"], 100 * r["finestre_24_mesi"]["sp500"], 100 * r["finestre_24_mesi"]["media"], r["caso_meglio"]))
    ordine = sorted(righe, key=lambda r: (-sum(r["condizioni"].values()), -r["sharpe_costi_alti"]))
    print("va in diretta:", ordine[0]["versione"], "| condizioni rispettate:", sum(ordine[0]["condizioni"].values()), "su 4")
    os.makedirs(cartella, exist_ok=True)
    with open(os.path.join(cartella, "quinto_giro.json"), "w") as h:
        json.dump({"periodo": [str(m.cal[0]), str(m.cal[-1])], "righe": righe, "in_diretta": ordine[0]["versione"],
                   "giuste": round(g, 5), "correlazione": round(float(ic.mean()), 5), "diario": diario}, h, indent=1, ensure_ascii=False)
    return s, previsioni, fuori, righe


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else os.path.join(QUI, "risultati"))
