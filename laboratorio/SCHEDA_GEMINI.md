# Scheda per un controllo esterno (Gemini o ChatGPT, versione gratuita)

Copia tutto il testo qui sotto in Gemini o ChatGPT. Contiene le regole ma non i risultati, cosi' non puo' farsi influenzare. Serve uno strumento che esegua Python e possa scaricare un file da circa 240 MB; se non ci riesce, il controllo esterno non si puo' fare e resta quello del secondo programma.

---

Scrivi ed esegui un programma Python che simuli questa strategia, senza usare codice gia' pronto. Dimmi anche ogni punto in cui hai dovuto fare una scelta che le regole non chiariscono.

**Dati.** Scarica da `https://github.com/Johnbrick123/sp500-data/releases/download/data/` i file `prices.parquet`, `membership_intervals.parquet`, `no_trade_days.csv` ed `exit_gaps.csv`. Prezzo di apertura corretto = `open` x `adj_close` / `close`; se `open` manca, usa `adj_close`. I giorni di borsa sono quelli in cui e' presente SPY.

**Aziende ammesse in un giorno.** Quelle con `start` <= giorno < `end` (o `end` vuoto), con un prezzo quel giorno, non elencate quel giorno in `no_trade_days.csv`, e con mediana di `close` x `volume` degli ultimi 60 giorni di almeno 5 milioni di dollari (se ci sono meno di 40 giorni con volume, l'azienda e' ammessa).

**Agitazione.** Deviazione standard campionaria dei rendimenti giornalieri di `adj_close` degli ultimi 252 giorni di borsa; ne servono almeno 226.

**Decisioni.** Alla chiusura dell'ultimo giorno di borsa di ogni mese, dalla meno agitata alla piu' agitata:

- la prima volta compra le 20 meno agitate, in parti uguali;
- poi vende un'azienda solo se non e' piu' tra le 40 meno agitate o non e' piu' ammessa, e la sostituisce con la meno agitata che non possiede, fino a tornare a 20. L'incasso si divide in parti uguali tra le nuove. Le altre non si toccano.

**Esecuzione.** All'apertura corretta del giorno di borsa dopo la decisione, con un costo dello 0,10% su ogni acquisto e su ogni vendita. Un'azienda che smette di avere prezzi viene incassata all'ultimo prezzo conosciuto. Per le uscite elencate in `exit_gaps.csv`, dal giorno `removed` usa come unico prezzo l'ultimo disponibile moltiplicato per (1 + `change`).

**Periodo.** Prima decisione alla chiusura del 31 dicembre 2020, ultimo giorno 28 dicembre 2026.

**Dammi:** quanto diventano 5.000 dollari, il rendimento annuo (252 giorni per anno), il calo massimo, e le stesse tre cose per SPY comprato all'apertura del 4 gennaio 2021 con un costo dello 0,05%.

---

Poi confronta con `risultati/RISULTATI.md`, riga "V23, azioni calme (pigra)". Differenze di pochi decimi di punto sono normali; se sono piu' grandi, mandale a Claude.
