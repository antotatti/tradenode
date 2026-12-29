#!/usr/bin/env python3
"""Prove automatiche del laboratorio, su un mercato inventato. Uso: python3 prove.py

La piu' importante e' "niente futuro": si cambiano a caso tutti i prezzi dopo un certo giorno e si controlla
che nessuna decisione presa prima cambi. Se cambiasse, il programma starebbe sbirciando.
"""
import warnings

import numpy as np

import apprendimento as ap
import correzioni as co
import motore as mo
import motore_b as mb
import oro
import quinto_giro as qg
import terzo_giro as tg
import versioni as ve
from dati import FONDI, Mercato

warnings.filterwarnings("ignore")


def mercato_finto(seme=1, T=2300, N=70, rumore_dopo=None):
    g = np.random.default_rng(seme)
    cal = np.arange("2001-01-01", "2030-01-01", dtype="datetime64[D]")
    cal = cal[np.is_busday(cal)][:T]

    def gruppo(n, s):
        q = np.random.default_rng(s)
        r = q.normal(0.0003, 0.012, (T, n)) + q.normal(0, 0.008, (T, 1))
        C = 50 * np.exp(np.cumsum(r, 0))
        O = np.vstack([C[:1], C[:-1]]) * np.exp(q.normal(0, 0.004, (T, n)))
        H = np.maximum(O, C) * (1 + np.abs(q.normal(0, 0.004, (T, n))))
        L = np.minimum(O, C) * (1 - np.abs(q.normal(0, 0.004, (T, n))))
        V = 5e7 * np.exp(q.normal(0, 0.4, (T, n)))
        if rumore_dopo is not None:
            k = rumore_dopo + 1
            z = np.exp(np.cumsum(g.normal(0, 0.02, (T - k, n)), 0))
            apertura_vera = O[k].copy()
            for M in (O, H, L, C):
                M[k:] *= z
            V[k:] *= np.exp(g.normal(0, 1, (T - k, n)))
            O[k] = apertura_vera            # l'apertura del giorno dopo resta vera: V20 ha il diritto di vederla
        return {"nomi": None, "O": O, "H": H, "L": L, "C": C, "VAL": V}
    F, A = gruppo(len(FONDI), seme + 100), gruppo(N, seme + 200)
    F["nomi"] = list(FONDI)
    A["nomi"] = ["t%02d" % i for i in range(N)]
    membri = np.ones((T, N), bool)
    membri[:400, :5] = False
    membri[1500:, 5:10] = False
    return Mercato(cal, F, A, membri, np.full(T, 0.00008))


def controlla(nome, vero, dettaglio=""):
    print(("ok    " if vero else "ERRORE") + "  " + nome + ("  " + dettaglio if dettaglio else ""))
    if not vero:
        raise SystemExit(1)


def prova_a_mano():
    """Un titolo da 100 a 110 all'apertura, 121 alla chiusura: conti rifatti a mano."""
    O = np.array([[100.0], [110.0], [121.0]])
    C = np.array([[100.0], [121.0], [121.0]])
    s = mo.simula(O, C, {0: np.array([1.0])}, 0.01, np.zeros(3), 0, 2)
    # deciso alla chiusura del giorno 0, comprato a 110 pagando l'1%, chiude a 121: 0,99 x 1,1 = 1,089
    controlla("conto a mano: compro a 110, costo 1%, chiudo a 121", abs(s["valore"][1] - 0.99 * 1.1) < 1e-12)
    s = mo.simula(O, C, {}, 0.01, np.array([0, 0.001, 0.001]), 0, 2)
    controlla("conto a mano: tutto in liquidita'", abs(s["valore"][2] - 1.001 ** 2) < 1e-12)
    g = mo.simula_giornata(O, C, {1: np.array([0])}, 0.001, np.zeros(3), 0, 2)
    controlla("conto a mano: apro a 110 e chiudo a 121 in giornata", abs(g["valore"][1] - (1 + 0.1 - 0.002)) < 1e-12)


def prova_calcoli():
    v = np.array([1, 1.2, 0.9, 1.0, 1.5])
    controlla("calo massimo", abs(mo.calo_massimo(v) - 0.25) < 1e-12)
    g = np.random.default_rng(3)
    b = g.normal(0.0004, 0.01, 4000)
    r = 0.0002 + 0.5 * b + g.normal(0, 0.002, 4000)
    beta, alfa, t, _ = mo.vantaggio(r, b, np.zeros(4000))
    controlla("vantaggio: ritrova beta 0,5 e alfa 5% annuo", abs(beta - 0.5) < 0.02 and abs(alfa - 0.0504) < 0.02 and t > 3)
    M = g.normal(0, 0.01, (2400, 20))
    p = mo.prob_sovradattamento(M)
    controlla("sovradattamento: versioni a caso danno circa 50%", 0.25 < p < 0.75, "%.2f" % p)
    M[:, 0] += 0.002
    controlla("sovradattamento: con una versione davvero buona scende", mo.prob_sovradattamento(M) < 0.05)
    sr = [x.mean() / x.std() for x in g.normal(0, 0.01, (30, 2400))]
    caso = g.normal(0, 0.01, 2400)
    controlla("sharpe sgonfiato: il caso non passa", mo.sharpe_sgonfiato(caso, sr, 30) < 0.95)
    controlla("sharpe sgonfiato: un vantaggio vero passa", mo.sharpe_sgonfiato(caso + 0.0015, sr, 30) > 0.95)


def uguale(a, b):
    return a == b if isinstance(a, mo.Cambi) else np.array_equal(a, b)


def decisioni_di(m, sigla):
    if sigla in ve.ELENCO:
        return ve.ELENCO[sigla][2](m)[0]
    X = ap.informazioni(m)
    if sigla == "V17":
        q = m.fine_mese
        return ap.scegli(m, ap.ciclo(m, X, list(X), q, ["lineare"], anni_studio=3), q)[0]
    if sigla == "V19":
        q = m.fine_settimana
        return ap.scegli(m, ap.ciclo(m, X, ap.BREVI, q, ["alberi"], anni_studio=3), q)[0]
    if sigla in ("V21", "V22", "V23"):
        return getattr(co, sigla.lower())(m)[0]
    if sigla in ("V24", "V25", "V26"):
        X["_beta_vero"] = co.beta_vero(m)
        P = co.ciclo_a_rischio(m, X, anni_studio=3)
        dec = ap.scegli(m, P if sigla == "V24" else co.solo_calme(m, P, 40), m.fine_mese)[0]
        return co.con_filtro(m, dec) if sigla == "V26" else dec


def prova_niente_futuro():
    ap.ESEMPI_MINIMI = 500                  # il mercato finto ha solo 70 titoli
    a = mercato_finto(5)
    # il giorno del taglio e' insieme fine mese e fine settimana: cosi' si vede anche chi sbircia di un solo giorno
    t0 = int(np.where(a.fine_mese & a.fine_settimana & (np.arange(a.T) > 1700))[0][0])
    b = mercato_finto(5, rumore_dopo=t0)
    controlla("i due mercati sono diversi dopo il giorno scelto", not np.allclose(a.A["C"][t0 + 1:], b.A["C"][t0 + 1:]))
    for s in list(ve.ELENCO) + ["V17", "V19", "V21", "V22", "V23", "V24", "V25", "V26"]:
        x, y = decisioni_di(a, s), decisioni_di(b, s)
        gx, gy = sorted(t for t in x if t <= t0), sorted(t for t in y if t <= t0)
        uguali = gx == gy and all(uguale(x[t], y[t]) for t in gx)
        dopo = any(t > t0 for t in x)
        controlla("niente futuro: " + s, uguali and len(gx) > 0 and dopo, "%d decisioni" % len(gx))

    def bara(m):                            # una versione che sbircia il giorno dopo deve essere scoperta
        R = ve.resa(m.A["C"], 5)
        return ve._primi(m, np.vstack([R[1:], R[-1:]]), m.fine_mese)[0]
    x, y = bara(a), bara(b)
    controlla("la prova scopre chi sbircia di un giorno", not np.array_equal(x[t0], y[t0]))
    old = ap.ANNI_DI_STUDIO
    ap.ANNI_DI_STUDIO = 3
    x, y = ap.ciclo_giornata(a), ap.ciclo_giornata(b)
    ap.ANNI_DI_STUDIO = old
    gx = sorted(t for t in x if t <= t0 + 1)
    controlla("niente futuro: V20", len(gx) > 0 and all(np.array_equal(x[t], y[t]) for t in gx), "%d giornate" % len(gx))


def prova_terzo_giro():
    """V30-V32: si rovinano prezzi, indice ed economia dopo un certo mese; le decisioni fino a quel mese non devono cambiare."""
    eco, (g, v, liq) = tg.leggi_economia(), tg.leggi_indice()
    taglio = "2008-06"
    q = np.random.default_rng(4)
    eco2 = {k: (dict(x) if k <= taglio else {a: b + q.normal(0, 3) for a, b in x.items()}) for k, x in eco.items()}
    dopo = g > np.datetime64("2008-06-30")
    v2 = v.copy()
    v2[dopo] *= np.exp(np.cumsum(q.normal(0, 0.02, dopo.sum())))
    m1 = tg.mercato_lungo("1999-12-31", "2020-10-30")
    m2 = tg.mercato_lungo("1999-12-31", "2020-10-30")
    j = m2.f["spy"]
    m2.F["C"][:, j] = m2.F["E"][:, j] = v2[:m2.T]
    for nome, f in (("V30", lambda m, e, i: tg.v30(m, e)), ("V32", lambda m, e, i: tg.v32(m, e, indice=i))):
        x, y = f(m1, eco, (g, v, liq))[0], f(m2, eco2, (g, v2, liq))[0]
        t0 = int(np.where(m1.cal <= np.datetime64("2008-06-30"))[0][-1])
        gx = [t for t in x if t <= t0]
        cambiate = sum(not np.array_equal(x[t], y[t]) for t in x if t > t0)
        controlla("niente futuro: " + nome, gx == [t for t in y if t <= t0] and all(np.array_equal(x[t], y[t]) for t in gx)
                  and cambiate > 0, "%d decisioni prima del taglio uguali, %d dopo cambiate" % (len(gx), cambiate))
    # la tabella mensile non deve contenere esiti non ancora finiti quando si studia a gennaio
    mesi, X, y = tg.tabella_mensile(eco, (g, v, liq))
    i = mesi.index("2007-11")
    u = int(np.where(g.astype("datetime64[M]") == np.datetime64("2007-12"))[0][-1])
    controlla("l'ultimo esito studiato a gennaio finisce entro il primo giorno dell'anno",
              abs((v[u + 1] / v[int(np.where(g.astype('datetime64[M]') == np.datetime64('2007-11'))[0][-1]) + 1]
                   - liq[u + 1] / liq[int(np.where(g.astype('datetime64[M]') == np.datetime64('2007-11'))[0][-1]) + 1]) - y[i]) < 1e-12)


def prova_quinto_giro():
    """V35-V37: si rovina tutto quello che succede dopo un certo giorno; le decisioni fino a quel giorno non cambiano,
    anche se l'algoritmo studia il mese appena finito."""
    ap.ESEMPI_MINIMI = 500
    a = mercato_finto(5, T=1900)
    t0 = int(np.where(a.fine_mese & (np.arange(a.T) > 1500))[0][0])
    b = mercato_finto(5, T=1900, rumore_dopo=t0)
    x, y = [qg.decisioni(s, qg.ciclo_mensile(s, anni_studio=3)[0]) for s in (qg.Sapere(a), qg.Sapere(b))]
    for v in ("V35", "V36", "V37"):
        g = [t for t in x[v] if t <= t0]
        dopo = sum(not uguale(x[v][t], y[v][t]) for t in x[v] if t > t0)
        controlla("niente futuro: " + v, t0 in g and g == [t for t in y[v] if t <= t0] and all(uguale(x[v][t], y[v][t]) for t in g)
                  and dopo > 0, "%d decisioni uguali prima del taglio, %d cambiate dopo" % (len(g), dopo))
    s = qg.Sapere(a)
    controlla("studia anche il mese appena finito, ma niente di piu'", s.noto[s.noto <= t0].max() == t0 and (s.data < s.noto).all())


def oro_finto(seme, minuti=1440 * 200, passi=30):
    """Prezzi al minuto inventati: a caso, senza tendenza."""
    g = np.random.default_rng(seme)
    agitazione = 0.6 + 0.8 * np.abs(np.sin(np.arange(minuti) * np.pi / 1440))
    p = 3650 + np.cumsum((g.standard_normal((minuti, passi)) * 0.75 / np.sqrt(passi) * agitazione[:, None]).ravel()).reshape(minuti, passi)
    o = np.append(3650.0, p[:-1, -1])
    z = np.zeros(minuti)
    return {"minuto": np.arange(minuti, dtype=np.int64) + 29000000, "o": o, "h": np.maximum(o, p.max(1)), "l": np.minimum(o, p.min(1)),
            "c": p[:, -1], "s": z, "s_vero": z.copy(), "tardi": np.zeros(minuti, bool)}


def prova_oro():
    """V33: niente futuro, e nessun guadagno inventato dal programma."""
    a, b = oro_finto(11), oro_finto(12)
    t = 1440 * 120
    misto = {k: np.concatenate([a[k][:t], b[k][t:] + (a["c"][t - 1] - b["o"][t] if k in "ohlc" else 0)]) for k in a}
    x, y = oro.simula(a, False, False)[0], oro.simula(misto, False, False)[0]
    limite = a["minuto"][t]
    gx, gy = x[x[:, 1] < limite], y[y[:, 1] < limite]
    controlla("niente futuro: V33", len(gx) > 100 and np.array_equal(gx, gy) and not np.array_equal(x, y),
              "%d operazioni chiuse prima del taglio, identiche" % len(gx))
    m = [oro.riassunto(*[r[0], r[2]]) for r in (oro.simula(oro_finto(100 + i), False, False) for i in range(20))]
    pesi = np.array([1 / r["r_errore"] ** 2 for r in m])
    media, errore = float((np.array([r["r_medio"] for r in m]) * pesi).sum() / pesi.sum()), float(1 / np.sqrt(pesi.sum()))
    controlla("V33 su prezzi a caso e senza costi non guadagna", abs(media) < 3 * errore,
              "%.3f per livello, errore %.3f, %d livelli" % (media, errore, sum(r["livelli"] for r in m)))


def prova_due_motori():
    m = mercato_finto(7)
    g = np.random.default_rng(0)
    N = m.A["C"].shape[1]
    dec = {}
    for t in range(300, 2200, 9):
        w = np.zeros(N)
        s = g.choice(N, 12, replace=False)
        w[s] = g.dirichlet(np.ones(12)) * g.choice([1.0, 0.7])
        dec[t] = w
    O, C = m.A["O"].copy(), m.A["C"].copy()
    C[1700:, 3] = np.nan                    # un titolo che sparisce mentre lo si possiede
    O[1700:, 3] = np.nan
    a = mo.simula(O, C, dec, 0.001, m.rf, 300, 2250)["valore"]
    b = mb.conto(mb.in_liste(O), mb.in_liste(C), {t: {j: float(w[j]) for j in np.nonzero(w)[0]} for t, w in dec.items()},
                 0.001, m.rf.tolist(), 300, 2250)
    controlla("i due motori coincidono", mb.confronta(a, b) < 1e-3, "scarto massimo %.5f%%" % (100 * mb.confronta(a, b)))
    dec, i = co.v23(m)
    a = mo.simula(O, C, dec, 0.001, m.rf, i, 2250)
    b = mb.conto(mb.in_liste(O), mb.in_liste(C), {t: (set(c.tieni.tolist()), c.entra.tolist()) for t, c in dec.items()},
                 0.001, m.rf.tolist(), i, 2250)
    controlla("i due motori coincidono anche con le decisioni pigre", mb.confronta(a["valore"], b) < 1e-3,
              "scarto massimo %.5f%%, %d ordini" % (100 * mb.confronta(a["valore"], b), a["ordini"].sum()))
    u = mo.unisci([a, a], 0.0, m.cal)
    controlla("unire un conto con se stesso non cambia nulla", np.allclose(u["valore"], a["valore"]))


if __name__ == "__main__":
    prova_a_mano()
    prova_calcoli()
    prova_due_motori()
    prova_niente_futuro()
    prova_terzo_giro()
    prova_oro()
    prova_quinto_giro()
    print("tutte le prove superate")
