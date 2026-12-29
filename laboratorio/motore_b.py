#!/usr/bin/env python3
"""Secondo programma, indipendente dal primo.

Rifa' i conti tenendo il numero di quote di ogni titolo, un giorno alla volta, senza numpy e senza usare
nemmeno una riga di motore.py. Se i due risultati coincidono, un errore di contabilita' e' molto improbabile.
"""


def numero(x):
    return x is not None and x == x and x not in (float("inf"), float("-inf"))


def conto(aperture, chiusure, decisioni, costo, liquidita, inizio, fine, banda=0.0):
    """aperture[g][j] e chiusure[g][j]: liste di liste. decisioni[g]: dizionario {titolo: peso}.
    costo: numero o lista per titolo. Restituisce la lista dei valori del conto."""
    quote = {}            # titolo -> numero di quote
    ultimo = {}           # titolo -> ultimo prezzo conosciuto
    cassa = 1.0
    valori = [1.0]

    def c(j):
        return costo[j] if isinstance(costo, (list, tuple)) else costo

    for g in range(inizio + 1, fine + 1):
        piano = decisioni.get(g - 1)
        if isinstance(piano, tuple):       # decisione "pigra": (da tenere, da far entrare)
            tieni, entra = piano
            for j in list(quote):
                if j not in tieni:
                    p = aperture[g][j]
                    cassa += quote[j] * (p if numero(p) else ultimo[j]) * (1 - c(j))
                    del quote[j]
            nuovi = [j for j in entra if numero(aperture[g][j]) and numero(chiusure[g][j])]
            if nuovi and cassa > 1e-9:
                parte = cassa / len(nuovi)
                for j in nuovi:
                    quote[j] = quote.get(j, 0.0) + parte / (1 + c(j)) / aperture[g][j]
                cassa = 0.0
        elif piano is not None:
            prezzi = {}
            for j in set(quote) | set(piano):
                p = aperture[g][j]
                prezzi[j] = p if numero(p) else ultimo.get(j)
            possiedo = {j: q * prezzi[j] for j, q in quote.items()}
            totale = cassa + sum(possiedo.values())
            voluti = {j: w for j, w in piano.items() if w > 0 and numero(aperture[g][j]) and numero(chiusure[g][j])}
            distanza = sum(abs(voluti.get(j, 0.0) * totale - possiedo.get(j, 0.0)) for j in set(voluti) | set(possiedo))
            if distanza > banda * totale:
                netto = totale
                for _ in range(60):       # quanto resta davvero dopo aver pagato i costi
                    spesa = sum(abs(voluti.get(j, 0.0) * netto - possiedo.get(j, 0.0)) * c(j)
                                for j in set(voluti) | set(possiedo))
                    netto = totale - spesa
                quote = {j: w * netto / prezzi[j] for j, w in voluti.items()}
                cassa = netto - sum(w * netto for w in voluti.values())
        cassa *= 1.0 + liquidita[g]
        valore = cassa
        for j in list(quote):
            p = chiusure[g][j]
            if numero(p):
                ultimo[j] = p
                valore += quote[j] * p
            else:                          # non quota piu': incassato all'ultimo prezzo visto
                p = ultimo.get(j)
                if p is None:
                    p = aperture[g][j]
                cassa += quote[j] * p
                valore += quote[j] * p
                del quote[j]
        valori.append(valore)
    return valori


def in_liste(M):
    return [[float(x) for x in riga] for riga in M]


def confronta(valore_a, valore_b):
    """Scarto massimo tra le due curve, in proporzione."""
    return max(abs(a - b) / a for a, b in zip(valore_a, valore_b))
