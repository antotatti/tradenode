# Laboratorio storico TradeNode

Mette alla prova un'idea di trading su 21 anni di borsa americana, costi compresi, prima di rischiare anche solo un euro. E' separato dal paper trading serale e non lo tocca.

**Risultato dei primi cinque giri (29 dicembre 2026): 37 versioni provate, nessun algoritmo batte l'indice.** Tutti i numeri sono in [risultati/RISULTATI.md](risultati/RISULTATI.md), le regole fissate prima in [PROTOCOLLO.md](PROTOCOLLO.md).

Dal 31 dicembre 2026 una di queste versioni, la V37, va avanti da sola una volta al mese su dati nuovi: il [diario della diretta](diretta/DIARIO.md) dice come va.

## Come lavora

1. **Prevedi:** ogni versione decide con i soli dati conosciuti quel giorno. Una prova automatica cambia il futuro a caso e controlla che le decisioni passate restino identiche.
2. **Confronta:** compra all'apertura del giorno dopo, paga i costi e si misura con l'S&P 500 e con la media degli stessi titoli.
3. **Correggi:** gli algoritmi che imparano ripartono ogni anno studiando anche gli errori appena fatti. Le correzioni alle versioni si scrivono nel protocollo prima di provarle.
4. **Esame:** una volta sola, su anni mai visti.
5. **Doppio controllo:** un secondo programma, scritto a parte, deve arrivare allo stesso risultato.

## La diretta mensile

A ogni fine mese, da solo e senza computer acceso, GitHub:

1. **confronta** le previsioni del mese prima con quello che e' successo, contro l'S&P 500, la media degli stessi titoli e 1.000 giocatori che scelgono a caso;
2. **riallena** l'algoritmo da zero su tutti i mesi conosciuti, ultimo compreso;
3. **prevede** il mese dopo e salva le previsioni prima che Wall Street apra: la data del salvataggio e' la prova;
4. fa rifare i conti a un **secondo programma**: se i due non sono d'accordo non si salva niente.

Il risultato e' in [diretta/DIARIO.md](diretta/DIARIO.md). Il programma cambia da solo quello che ha imparato, non le regole. Il primo giudizio e' dopo 24 mesi.

Per vedere un'anteprima in qualsiasi momento: **Actions** > **TradeNode diretta mensile** > **Run workflow**, lasciando la spunta su "Prova generale". Il diario di prova compare nella pagina dell'esecuzione e nel repository non cambia niente.

Quando le previsioni nuove sono salvate arriva un **resoconto su Telegram**, dallo stesso bot della sera ma con un aspetto diverso: un'immagine con il risultato del mese e un testo che comincia con 🧪. Se il lancio si blocca arriva un avviso, uno al giorno al massimo. Per rivedere l'esempio: lancia la prova generale con la spunta anche sulla seconda casella.

Per fermarla: nella stessa pagina, menu con i tre puntini > **Disable workflow**.

## Quanto costa

Zero, in ogni passaggio:

| Cosa | Servizio | Costo |
| --- | --- | --- |
| Prezzi di tutte le aziende dell'S&P 500, anche quelle fallite | archivio pubblico github.com/Johnbrick123/sp500-data | gratis, senza iscrizione |
| Dati sull'economia americana | FRED-MD, copia pubblica in github.com/rymitri/bond-risk-premia-ml | gratis, senza iscrizione |
| Prezzi dell'oro al minuto (quarto giro) | archivio pubblico github.com/Best6626840/xauusd-m1-data | gratis, senza iscrizione |
| Calcoli | GitHub Actions su repository pubblico | gratis |
| Programmi | Python, numpy, pandas, scikit-learn, pyarrow, numba, pillow | gratis |

Il laboratorio non chiama nessuna intelligenza artificiale a pagamento e funziona anche senza abbonamento a Claude. L'archivio dei prezzi e' tenuto da un privato: se un giorno smettesse di aggiornarsi, i risultati gia' ottenuti restano validi e andrebbe trovata un'altra fonte.

## Rifare tutto da GitHub, anche dal telefono

**Actions** > **TradeNode laboratorio** > **Run workflow**. Rifa' da zero prove, allenamento e doppio controllo e mostra i risultati nella pagina dell'esecuzione. Non scrive nel repository. L'esame 2021-2026 non si puo' rifare.

## Provare una nuova idea

Scrivi a Claude l'idea in parole semplici ("compra le azioni che...") o manda il video da cui viene. Claude la annota nel protocollo con il suo motivo, la aggiunge come nuova versione e la prova sugli anni 2000-2020. Se passa, si giudica in diretta: gli anni 2021-2026 sono gia' stati usati.

## I file

| File | Cosa fa |
| --- | --- |
| `PROTOCOLLO.md` | regole, periodi, costi, versioni e correzioni, scritti prima dei risultati |
| `versioni.py` | le 16 versioni a regola fissa |
| `apprendimento.py` | gli algoritmi che imparano |
| `correzioni.py` | le versioni nate dagli errori del primo giro |
| `terzo_giro.py` | le tre versioni che guardano anche l'economia |
| `quinto_giro.py` | l'algoritmo che si riallena ogni mese, usato sia sul passato sia in diretta |
| `diretta.py`, `quando.py` | la diretta mensile: i conti e le previsioni; il calendario di Wall Street e i controlli prima di salvare |
| `avviso.py`, `scheda.py`, `testi.py` | il messaggio mensile su Telegram: testo e invio, immagine, numeri e date |
| `caratteri/`, `esempio_diretta/` | il carattere Manrope (licenza libera OFL) e i mesi veri del 2019-2020 usati per l'esempio e le prove |
| `doppio_controllo_diretta.py`, `prove_diretta.py`, `prove_avviso.py` | il secondo programma e le prove automatiche della diretta |
| `diretta/` | diario, registro e previsioni di ogni mese |
| `oro.py`, `doppio_controllo_oro.py` | la regola sull'oro vista in un video, con il suo secondo programma. Non fanno parte del lancio da GitHub |
| `motore.py` | contabilita' e misure |
| `motore_b.py`, `doppio_controllo.py`, `doppio_controllo_v30.py` | i secondi programmi, indipendenti |
| `prepara_archivio.py`, `prepara_economia.py`, `dati.py` | scaricano e preparano prezzi e dati economici |
| `allena.py`, `esame.py`, `esporta.py` | allenamento, esame unico, esportazione per il doppio controllo |
| `prove.py` | prove automatiche |
| `SCHEDA_GEMINI.md` | per far rifare i conti a Gemini o ChatGPT |

Soldi finti. Non e' consulenza finanziaria.
