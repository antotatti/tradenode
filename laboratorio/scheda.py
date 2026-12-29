#!/usr/bin/env python3
"""La scheda-immagine del messaggio mensile su Telegram (1080 x 1350).

Il messaggio della sera e' solo testo: questo arriva come immagine, cosi' si riconosce senza leggerlo.
Usa solo i numeri gia' scritti nel registro e la curva del conto calcolata da diretta.py.

Uso: python3 scheda.py <cartella della diretta> <uscita.png> [--esempio]
"""
import json
import os
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFont

import testi as tx

QUI = os.path.dirname(os.path.abspath(__file__))
L, A, S = 1080, 1350, 2                 # larghezza, altezza, ingrandimento con cui si disegna
M = 64                                  # margine
ACCENTO, INDICE = (45, 212, 191), (124, 142, 148)
TESTO, SECONDO, FONDO = (240, 247, 246), (163, 181, 181), (9, 15, 17)
PESI = {}


def carattere(peso, misura):
    k = (peso, misura)
    if k not in PESI:
        PESI[k] = ImageFont.truetype(os.path.join(QUI, "caratteri", "Manrope-%s.ttf" % peso), int(misura * S))
    return PESI[k]


class Foglio:
    """Un foglio disegnato al doppio della misura e poi ridotto: bordi e curve vengono puliti."""

    def __init__(self):
        y = np.linspace(0, 1, A * S)[:, None]
        x = np.linspace(0, 1, L * S)[None, :]
        alto, basso = np.array([17.0, 78.0, 74.0]), np.array(FONDO, float)
        t = np.clip(1 - y / 0.62, 0, 1) ** 1.7
        luce = np.exp(-(((x - 0.18) / 0.55) ** 2 + ((y + 0.02) / 0.30) ** 2))
        g = (basso + (alto - basso) * (0.62 * t + 0.0 * x)[..., None] + np.array([20.0, 92.0, 86.0]) * (0.45 * luce)[..., None])
        g += np.random.default_rng(0).normal(0, 1.1, g.shape[:2])[..., None]      # grana finissima: niente righe nella sfumatura
        self.im = Image.fromarray(np.clip(g, 0, 255).astype(np.uint8), "RGB").convert("RGBA")
        self.d = ImageDraw.Draw(self.im)

    def vetro(self, x, y, w, h, r=36, forza=15):
        """Una lastra chiara appena visibile, con un filo di luce sul bordo alto."""
        s = Image.new("RGBA", self.im.size, (0, 0, 0, 0))
        q = ImageDraw.Draw(s)
        box = [x * S, y * S, (x + w) * S, (y + h) * S]
        q.rounded_rectangle(box, r * S, fill=(255, 255, 255, forza))
        q.rounded_rectangle(box, r * S, outline=(255, 255, 255, 30), width=S)
        filo = Image.new("L", self.im.size, 0)
        ImageDraw.Draw(filo).rounded_rectangle(box, r * S, outline=90, width=S)
        sfuma = Image.fromarray(np.repeat(np.clip(1 - (np.arange(A * S) - y * S) / (0.35 * h * S + 1), 0, 1)[:, None] * 255, L * S, 1).astype(np.uint8), "L")
        filo = Image.composite(filo, Image.new("L", self.im.size, 0), sfuma)
        s.alpha_composite(Image.merge("RGBA", [Image.new("L", self.im.size, 255)] * 3 + [filo]))
        self.im.alpha_composite(s)
        self.d = ImageDraw.Draw(self.im)

    def scrivi(self, x, y, testo, misura, peso="Bold", colore=TESTO, ancora="ls", massimo=None):
        """Scrive sulla linea di base y. Se non ci sta in "massimo" pixel, rimpicciolisce."""
        while massimo and self.lunga(testo, misura, peso) > massimo and misura > 16:
            misura -= 1
        testo = testo.replace("'", "’")
        self.d.text((x * S, y * S), testo, font=carattere(peso, misura), fill=colore, anchor=ancora)
        return self.lunga(testo, misura, peso)

    def lunga(self, testo, misura, peso="Bold"):
        return self.d.textlength(testo.replace("'", "’"), font=carattere(peso, misura)) / S

    def punto(self, x, y, r, colore, anello=None):
        if anello:
            self.d.ellipse([(x - r - 4) * S, (y - r - 4) * S, (x + r + 4) * S, (y + r + 4) * S], fill=anello)
        self.d.ellipse([(x - r) * S, (y - r) * S, (x + r) * S, (y + r) * S], fill=colore)

    def linea(self, punti, spessore, colore):
        p = [(x * S, y * S) for x, y in punti]
        self.d.line(p, fill=colore, width=int(spessore * S), joint="curve")
        for x, y in (punti[0], punti[-1]):
            self.punto(x, y, spessore / 2, colore)

    def ampolla(self, x, y, k):
        """Il segno del laboratorio: un'ampolla fatta con tre numeri (collo, base, altezza)."""
        c, b, h = 0.17 * k, 0.46 * k, 0.92 * k
        spalla = y + 0.36 * h
        sinistra = [(x - c, y), (x - c, spalla), (x - b, y + h - 0.07 * k), (x - b + 0.09 * k, y + h), (x, y + h)]
        contorno = sinistra + [(2 * x - a, q) for a, q in reversed(sinistra[:-1])]
        livello = y + 0.63 * h
        t = (livello - spalla) / (y + h - 0.07 * k - spalla)
        largo = c + (b - c) * t
        self.d.polygon([(a * S, q * S) for a, q in [(x - largo, livello)] + sinistra[2:] + [(2 * x - a, q) for a, q in reversed(sinistra[2:-1])]
                        + [(x + largo, livello)]], fill=ACCENTO)
        self.linea(contorno, 0.075 * k, TESTO)
        self.linea([(x - c - 0.09 * k, y), (x + c + 0.09 * k, y)], 0.085 * k, TESTO)

    def salva(self, percorso):
        self.im.convert("RGB").resize((L, A), Image.LANCZOS).save(percorso, optimize=True)


# ------------------------------------------------------------ i pezzi della scheda

def testata(f, destra):
    f.vetro(M, 60, 76, 76, 24, 24)
    f.ampolla(M + 38, 74, 50)
    f.scrivi(M + 96, 94, "Laboratorio", 30)
    f.scrivi(M + 96, 128, "resoconto del mese", 24, "Medium", SECONDO)
    w = f.lunga(destra, 26) + 48
    f.vetro(L - M - w, 72, w, 52, 26, 24)
    f.scrivi(L - M - w / 2, 107, destra, 26, colore=TESTO, ancora="ms")


def curva(f, c, x, y, w, h):
    """Il conto giorno per giorno, algoritmo in evidenza e indice in grigio, sulla stessa scala."""
    alg, ind = np.array(c["algoritmo"]) * tx.CAPITALE, np.array(c["sp500"]) * tx.CAPITALE
    basso, alto = min(alg.min(), ind.min(), tx.CAPITALE), max(alg.max(), ind.max(), tx.CAPITALE)
    aria = max(alto - basso, 0.01 * tx.CAPITALE) * 0.08
    basso, alto = basso - aria, alto + aria
    X = np.linspace(x, x + w, len(alg))

    def Y(v):
        return y + h - (v - basso) / (alto - basso) * h
    base = float(Y(tx.CAPITALE))
    f.d.line([(x * S, base * S), ((x + w) * S, base * S)], fill=(58, 74, 78), width=S * 2)
    lavata = Image.new("RGBA", f.im.size, (0, 0, 0, 0))
    q = ImageDraw.Draw(lavata)
    q.polygon([(a * S, b * S) for a, b in zip(X, Y(alg))] + [((x + w) * S, base * S), (x * S, base * S)], fill=ACCENTO + (30,))
    f.im.alpha_composite(lavata)
    f.d = ImageDraw.Draw(f.im)
    f.linea(list(zip(X, Y(ind))), 5, INDICE)
    f.linea(list(zip(X, Y(alg))), 7, ACCENTO)
    f.punto(X[-1], float(Y(ind[-1])), 9, INDICE, (20, 28, 31))
    f.punto(X[-1], float(Y(alg[-1])), 11, ACCENTO, (20, 28, 31))
    return base


def casella(f, x, y, w, nome, valore, sotto):
    f.vetro(x, y, w, 176, 32)
    f.scrivi(x + 28, y + 46, nome, 24, "Medium", SECONDO, massimo=w - 56)
    f.scrivi(x + 28, y + 112, valore, 52, "ExtraBold", massimo=w - 56)
    f.scrivi(x + 28, y + 150, sotto, 23, "Medium", SECONDO, massimo=w - 56)


def scheda_mese(f, reg, c, esempio):
    r = tx.riassunto(reg)
    testata(f, "esempio" if esempio else "mese %d di %d" % (r["chiusi"], tx.MESI_GIUDIZIO) if r["chiusi"] <= tx.MESI_GIUDIZIO
            else "mese %d" % r["chiusi"])
    f.scrivi(M, 222, tx.maiuscola(r["periodo"]), 66, "ExtraBold", massimo=L - 2 * M)
    # il numero del mese, e accanto l'avversario, allineato alla terza casella in basso
    w = (L - 2 * M - 2 * 24) / 3
    x = M + 2 * (w + 24)
    f.punto(M + 9, 280, 9, ACCENTO)
    f.scrivi(M + 30, 290, "Algoritmo", 30, "Medium", SECONDO)
    f.scrivi(M - 6, 436, tx.pc(r["algoritmo"]), 168, "ExtraBold", massimo=x - M - 40)
    f.punto(x + 9, 344, 9, INDICE)
    f.scrivi(x + 30, 354, "S&P 500", 28, "Medium", SECONDO)
    f.scrivi(x, 424, tx.pc(r["sp500"]), 64, "ExtraBold", massimo=L - M - x)
    # il conto dall'inizio
    f.vetro(M, 484, L - 2 * M, 544, 44)
    f.scrivi(M + 40, 542, "5.000 $ finti dall'inizio della prova", 28, "Medium", SECONDO)
    y = 604
    f.punto(M + 49, y - 11, 9, ACCENTO)
    w = f.scrivi(M + 70, y, "Algoritmo ", 30, "Medium")
    w += f.scrivi(M + 70 + w, y, "%s $" % tx.numero(r["conto"]["algoritmo"]), 34, "ExtraBold")
    x = M + 70 + w + 60
    f.punto(x + 9, y - 11, 9, INDICE)
    w = f.scrivi(x + 30, y, "S&P 500 ", 30, "Medium")
    f.scrivi(x + 30 + w, y, "%s $" % tx.numero(r["conto"]["sp500"]), 34, "ExtraBold")
    curva(f, c, M + 40, 640, L - 2 * M - 80 - 12, 316)
    da, a = (tx.mese_corto(c["dal"]), tx.mese_corto(c["al"])) if c["dal"][:7] != c["al"][:7] else (tx.data(c["dal"])[:-5], tx.data(c["al"])[:-5])
    f.scrivi(M + 40, 1000, da, 24, "Medium", SECONDO)
    f.scrivi(L - M - 40, 1000, a, 24, "Medium", SECONDO, "rs")
    # tre numeri per capire se e' bravura
    w = (L - 2 * M - 2 * 24) / 3
    casella(f, M, 1052, w, "Previsioni giuste", tx.pc(r["giuste"], segno=False), "una moneta fa 50%")
    casella(f, M + w + 24, 1052, w, "Giocatori a caso", tx.numero(r["caso_meglio"]), "su 1.000 fanno meglio")
    if r["investito"]:
        casella(f, M + 2 * (w + 24), 1052, w, "Azioni nuove", str(r["entrano"]), "su 20 per %s" % r["prossimo"].split()[0])
    else:
        casella(f, M + 2 * (w + 24), 1052, w, "Adesso", "Fuori", "conto in liquidità")
    piede = "Esempio con mesi veri del 2019-2020. Soldi finti." if esempio else r["piede"]
    f.scrivi(L / 2, 1290, piede, 25, "Medium", SECONDO, "ms", massimo=L - 2 * M)


def scheda_inizio(f, reg, esempio):
    u = reg["mesi"][-1]
    testata(f, "esempio" if esempio else "si comincia")
    f.scrivi(M, 222, "Prime previsioni", 66, "ExtraBold")
    f.scrivi(M, 276, "per %s" % tx.mese(u["vale_da"]), 32, "Medium", SECONDO)
    if u["investito"]:
        f.scrivi(M - 4, 440, "20 azioni", 128, "ExtraBold")
        f.vetro(M, 500, L - 2 * M, 620, 44)
        titoli, col = u["entra"], 4
        w, h, sp = (L - 2 * M - 80 - 3 * 20) / col, 92, 20
        for i, n in enumerate(titoli):
            x, y = M + 40 + (i % col) * (w + sp), 540 + (i // col) * (h + sp)
            f.vetro(x, y, w, h, 28, 20)
            f.scrivi(x + w / 2, y + 58, n, 34, "Bold", ancora="ms", massimo=w - 24)
    else:
        f.scrivi(M - 4, 440, "Resta fuori", 128, "ExtraBold")
        f.vetro(M, 500, L - 2 * M, 620, 44)
        f.scrivi(M + 40, 570, "L'S&P 500 rispetto alla sua media a 200 giorni", 30, "Medium", SECONDO, massimo=L - 2 * M - 80)
        f.scrivi(M + 36, 706, tx.pc(u["sp500_su_media"]), 128, "ExtraBold")
        # dove sta l'indice: al centro la media, a sinistra sotto, a destra sopra (da -10% a +10%)
        a, b, y = M + 40, L - M - 40, 818
        dove = (a + b) / 2 + max(-1.0, min(1.0, u["sp500_su_media"] / 0.10)) * (b - a) / 2
        f.linea([(a, y), (b, y)], 6, (58, 74, 78))
        f.linea([(dove, y), ((a + b) / 2, y)], 6, INDICE)
        f.linea([((a + b) / 2, y - 22), ((a + b) / 2, y + 22)], 5, TESTO)
        f.punto(dove, y, 14, INDICE, (20, 28, 31))
        f.scrivi(a, y + 62, "−10%", 24, "Medium", SECONDO)
        f.scrivi((a + b) / 2, y + 62, "media", 24, "Medium", SECONDO, "ms")
        f.scrivi(b, y + 62, "+10%", 24, "Medium", SECONDO, "rs")
        for i, riga in enumerate(("Quando l'indice è sotto la media il conto resta", "in liquidità. Il programma ricontrolla a fine %s." % tx.mese(u["vale_da"]).split()[0])):
            f.scrivi(M + 40, 984 + 52 * i, riga, 34, "Medium", massimo=L - 2 * M - 80)
    f.scrivi(M, 1202, tx.maiuscola("valgono " if u["investito"] else "vale ") + tx.dell_apertura(u["vale_da"]).replace(" di Wall Street", "") + ".",
             32, "Bold", massimo=L - 2 * M)
    f.scrivi(M, 1254, "Primo risultato a fine %s. Soldi finti, nessun ordine vero." % tx.mese(u["vale_da"]).split()[0], 27, "Medium", SECONDO,
             massimo=L - 2 * M)


def disegna(cartella, uscita, esempio=False):
    with open(os.path.join(cartella, "registro.json"), encoding="utf-8") as h:
        reg = json.load(h)
    f = Foglio()
    if any(x["esito"] for x in reg["mesi"]):
        with open(os.path.join(cartella, "curva.json"), encoding="utf-8") as h:
            scheda_mese(f, reg, json.load(h), esempio)
    else:
        scheda_inizio(f, reg, esempio)
    f.salva(uscita)


if __name__ == "__main__":
    disegna(sys.argv[1], sys.argv[2], "--esempio" in sys.argv)
