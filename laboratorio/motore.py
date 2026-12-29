#!/usr/bin/env python3
"""Motore del laboratorio storico TradeNode.

Regole contabili (uguali per tutte le versioni):
- si decide alla chiusura del giorno t con i soli dati fino a t;
- si compra e si vende all'apertura del giorno t+1, pagando un costo su ogni euro comprato o venduto;
- tra una decisione e l'altra le quote non si toccano (i pesi si muovono con i prezzi);
- niente leva e niente vendite allo scoperto: i pesi sono >= 0 e la loro somma e' <= 1;
- la parte non investita rende quanto i titoli di Stato USA a 3 mesi.

Non invia ordini e non usa servizi a pagamento.
"""
import math

import numpy as np

GIORNI_ANNO = 252


# ---------------------------------------------------------------- simulazione

class Cambi:
    """Decisione "pigra": cosa tenere e cosa far entrare; il resto si vende."""

    def __init__(self, tieni, entra):
        self.tieni = np.asarray(sorted(tieni), int)
        self.entra = np.asarray(list(entra), int)

    def __eq__(self, altro):
        return (isinstance(altro, Cambi) and np.array_equal(self.tieni, altro.tieni)
                and np.array_equal(self.entra, altro.entra))

def simula(O, C, decisioni, costo, rf, inizio, fine, banda=0.0):
    """Conto simulato con esecuzione all'apertura successiva.

    decisioni: dizionario {t: vettore dei pesi (N,)} deciso alla chiusura di t, oppure {t: Cambi(tieni, entra)}:
    vende chi non e' da tenere, divide l'incasso in parti uguali tra chi entra e non tocca gli altri.
    costo: quota pagata su ogni euro scambiato (numero, oppure vettore di N numeri).
    banda: se la somma degli scostamenti dai pesi voluti e' sotto la banda, non si tocca nulla.
    Restituisce il valore del conto (1,0 all'inizio), gli scambi per giorno, gli ordini e la quota investita.
    """
    N = C.shape[1]
    costo = np.broadcast_to(np.asarray(costo, float), (N,))
    quote = np.zeros(N)
    cassa = 1.0
    n = fine - inizio + 1
    valore = np.ones(n)
    scambi = np.zeros(n)
    ordini = np.zeros(n, int)
    investito = np.zeros(n)
    for g in range(inizio + 1, fine + 1):
        i = g - inizio
        tenuti = np.nonzero(quote)[0]
        if len(tenuti):
            notte = O[g, tenuti] / C[g - 1, tenuti]
            quote[tenuti] *= np.where(np.isfinite(notte), notte, 1.0)
        w = decisioni.get(g - 1)
        if isinstance(w, Cambi):
            tot = quote.sum() + cassa
            quota_ok = np.isfinite(O[g]) & np.isfinite(C[g])
            fuori = quote.copy()
            fuori[w.tieni] = 0.0
            incasso = float((fuori * (1 - costo)).sum())
            quote = quote - fuori
            cassa += incasso
            entra = np.array([j for j in w.entra if quota_ok[j]], int)
            comprato = 0.0
            if len(entra) and cassa > 1e-9:
                per_uno = cassa / len(entra)
                quote[entra] += per_uno / (1 + costo[entra])
                comprato = float((per_uno / (1 + costo[entra])).sum())
                cassa = 0.0
            scambi[i] = (fuori.sum() + comprato) / tot
            ordini[i] = int((fuori > 0).sum() + len(entra))
        elif w is not None:
            tot = quote.sum() + cassa
            w = np.where(np.isfinite(O[g]) & np.isfinite(C[g]), w, 0.0)  # chi non quota oggi non si compra
            delta = w * tot - quote
            if np.abs(delta).sum() > banda * tot:
                spesa = float((np.abs(delta) * costo).sum())
                obiettivo = w * (tot - spesa)
                scambi[i] = np.abs(obiettivo - quote).sum() / tot
                ordini[i] = int((np.abs(obiettivo - quote) > 1e-4 * tot).sum())
                quote = obiettivo
                cassa = tot - spesa - obiettivo.sum()
        tenuti = np.nonzero(quote)[0]
        if len(tenuti):
            giorno = C[g, tenuti] / O[g, tenuti]
            quote[tenuti] *= np.where(np.isfinite(giorno), giorno, 1.0)
            # chi smette di quotare resta al suo ultimo prezzo fino alla decisione successiva
            fermo = ~np.isfinite(C[g, tenuti])
            if fermo.any():
                cassa += quote[tenuti[fermo]].sum()
                quote[tenuti[fermo]] = 0.0
        cassa *= 1.0 + rf[g]
        valore[i] = quote.sum() + cassa
        investito[i] = quote.sum() / valore[i]
    return {"valore": valore, "scambi": scambi, "ordini": ordini, "investito": investito,
            "inizio": inizio, "fine": fine}


def simula_giornata(O, C, scelte, costo, rf, inizio, fine):
    """Compra all'apertura e vende alla chiusura dello stesso giorno: due costi al giorno."""
    n = fine - inizio + 1
    valore = np.ones(n)
    ordini = np.zeros(n, int)
    scambi = np.zeros(n)
    inv = np.zeros(n)
    for g in range(inizio + 1, fine + 1):
        i = g - inizio
        r = rf[g]
        s = scelte.get(g)
        if s is not None and len(s):
            x = C[g, s] / O[g, s] - 1
            x = x[np.isfinite(x)]
            if len(x):
                r = x.mean() - 2 * costo
                ordini[i], scambi[i], inv[i] = 2 * len(x), 2.0, 1.0
        valore[i] = valore[i - 1] * (1 + r)
    return {"valore": valore, "scambi": scambi, "ordini": ordini, "investito": inv, "inizio": inizio, "fine": fine}


def unisci(conti, costo, cal):
    """Piu' conti tenuti in parti uguali, riportate alla pari a ogni inizio d'anno pagando il costo sugli spostamenti."""
    inizio = max(s["inizio"] for s in conti)
    fine = conti[0]["fine"]
    pezzi = [s["valore"][inizio - s["inizio"]:] for s in conti]
    n = len(pezzi[0])
    k = len(conti)
    parti = np.full(k, 1.0 / k)
    valore, scambi, ordini, inv = np.ones(n), np.zeros(n), np.zeros(n, int), np.zeros(n)
    anno = cal.astype("datetime64[Y]")
    for i in range(1, n):
        g = inizio + i
        parti = parti * np.array([p[i] / p[i - 1] for p in pezzi])
        if anno[g] != anno[g - 1]:
            tot = parti.sum()
            mossi = np.abs(tot / k - parti).sum()
            parti = np.full(k, (tot - mossi * costo) / k)
            scambi[i] += mossi / tot
            ordini[i] += k
        valore[i] = parti.sum()
        peso = parti / valore[i]
        for a, s in zip(peso, conti):
            q = i + inizio - s["inizio"]
            scambi[i] += a * s["scambi"][q]
            ordini[i] += s["ordini"][q]
            inv[i] += a * s["investito"][q]
    return {"valore": valore, "scambi": scambi, "ordini": ordini, "investito": inv, "inizio": inizio, "fine": fine}


# ---------------------------------------------------------------- misure

def rendimenti(valore):
    return valore[1:] / valore[:-1] - 1


def calo_massimo(valore):
    m = np.maximum.accumulate(valore)
    return float((1 - valore / m).max())


def annuo(valore):
    anni = (len(valore) - 1) / GIORNI_ANNO
    return float(valore[-1] ** (1 / anni) - 1) if anni > 0 else 0.0


def sharpe(r, rf):
    e = r - rf
    s = e.std(ddof=1)
    return float(e.mean() / s * math.sqrt(GIORNI_ANNO)) if s > 0 else 0.0


def t_newey_west(x, ritardi=21):
    """t della media tenendo conto che giorni vicini si somigliano."""
    x = np.asarray(x, float)
    n = len(x)
    e = x - x.mean()
    s = (e @ e) / n
    for k in range(1, ritardi + 1):
        s += 2 * (1 - k / (ritardi + 1)) * (e[k:] @ e[:-k]) / n
    return float(x.mean() / math.sqrt(max(s, 1e-18) / n))


def vantaggio(r, b, rf):
    """Rendimento in piu' a parita' di rischio di mercato: r = alfa + beta * indice + resto.
    Restituisce beta, alfa annuo, t di Newey-West e la serie giornaliera 'alfa + resto'."""
    y, x = r - rf, b - rf
    vx = x.var()
    beta = float(((x - x.mean()) * (y - y.mean())).mean() / vx) if vx > 0 else 0.0
    a = y - beta * x
    return beta, float(a.mean() * GIORNI_ANNO), t_newey_west(a), a


def _phi(z):
    return 0.5 * (1 + math.erf(z / math.sqrt(2)))


def _phi_inv(p):
    lo, hi = -10.0, 10.0
    for _ in range(200):
        m = (lo + hi) / 2
        if _phi(m) < p:
            lo = m
        else:
            hi = m
    return (lo + hi) / 2


def sharpe_sgonfiato(a, tutti_gli_sharpe, n_prove):
    """Probabilita' che il vantaggio sia vero dopo aver provato n_prove versioni (Bailey, Lopez de Prado 2014).
    'a' e' la serie giornaliera del vantaggio; tutti_gli_sharpe sono quelli giornalieri di tutte le versioni."""
    a = np.asarray(a, float)
    n = len(a)
    s = a.std(ddof=1)
    if s <= 0 or n < 30:
        return 0.0
    sr = a.mean() / s
    z = (a - a.mean()) / s
    asim, curt = float((z ** 3).mean()), float((z ** 4).mean())
    g = 0.5772156649
    N = max(2, n_prove)
    var = float(np.var(tutti_gli_sharpe, ddof=1)) if len(tutti_gli_sharpe) > 1 else 0.0
    sr0 = math.sqrt(var) * ((1 - g) * _phi_inv(1 - 1 / N) + g * _phi_inv(1 - 1 / (N * math.e)))
    den = math.sqrt(max(1e-12, 1 - asim * sr + (curt - 1) / 4 * sr * sr))
    return _phi((sr - sr0) * math.sqrt(n - 1) / den)


def prob_sovradattamento(M, blocchi=12):
    """Quante volte la versione migliore su meta' dei dati finisce sotto la mediana sull'altra meta'
    (Bailey, Borwein, Lopez de Prado, Zhu 2017). M: giorni x versioni."""
    from itertools import combinations
    T = M.shape[0] // blocchi * blocchi
    parti = np.array_split(np.arange(T), blocchi)
    somme = np.array([M[p].sum(0) for p in parti])
    quadr = np.array([(M[p] ** 2).sum(0) for p in parti])
    conta = np.array([len(p) for p in parti])[:, None]
    male = tot = 0
    tutti = set(range(blocchi))
    for dentro in combinations(range(blocchi), blocchi // 2):
        fuori = list(tutti - set(dentro))
        dentro = list(dentro)

        def sr(ix):
            n = conta[ix].sum()
            m = somme[ix].sum(0) / n
            v = quadr[ix].sum(0) / n - m * m
            return m / np.sqrt(np.maximum(v, 1e-18))
        a, b = sr(dentro), sr(fuori)
        k = int(np.argmax(a))
        male += (b < b[k]).sum() < (len(b) - 1) / 2
        tot += 1
    return male / tot


def pagella(sim, bench, rf, costo_testo=""):
    """Tutte le misure di una versione rispetto a un riferimento sugli stessi giorni."""
    v, b = sim["valore"], bench["valore"]
    r, rb = rendimenti(v), rendimenti(b)
    f = rf[sim["inizio"] + 1:sim["fine"] + 1]
    beta, alfa, t, serie = vantaggio(r, rb, f)
    m = len(r) // 2
    anni = (len(r)) / GIORNI_ANNO
    return {
        "annuo": annuo(v), "annuo_rif": annuo(b),
        "calo": calo_massimo(v), "calo_rif": calo_massimo(b),
        "sharpe": sharpe(r, f), "sharpe_rif": sharpe(rb, f),
        "sharpe_1": sharpe(r[:m], f[:m]), "sharpe_1_rif": sharpe(rb[:m], f[:m]),
        "sharpe_2": sharpe(r[m:], f[m:]), "sharpe_2_rif": sharpe(rb[m:], f[m:]),
        "volatilita": float(r.std(ddof=1) * math.sqrt(GIORNI_ANNO)),
        "beta": beta, "alfa": alfa, "t": t,
        "ordini_anno": float(sim["ordini"].sum() / anni),
        "scambi_anno": float(sim["scambi"].sum() / anni),
        "investito": float(sim["investito"][1:].mean()),
        "anni": anni, "_vantaggio": serie, "_r": r,
    }
