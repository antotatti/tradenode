# Laboratorio storico TradeNode - regole fissate prima dei risultati

Scritto il 29 dicembre 2026, **prima** di lanciare qualsiasi prova. Da qui in poi si possono aggiungere note datate, ma non cambiare periodi, costi e criteri.

Soldi finti. Non e' consulenza finanziaria e nessun risultato sul passato garantisce guadagni.

## A cosa serve

Il paper trading serale controlla una regola gia' scelta, 3 operazioni al giorno: per cercarne una nuova e' lentissimo. Qui si cerca sullo storico, dove in pochi minuti passano decine di anni. Il ciclo e' quello chiesto da Antonio: **prevedi, confronta con quello che e' successo davvero, correggi, ripeti**.

## I tre periodi

| Periodo | Date | A cosa serve | Quante volte si usa |
| --- | --- | --- | --- |
| Allenamento | 3 gennaio 2000 - 10 novembre 2020 | cercare e correggere | quanto serve, entro 30 versioni |
| Esame | 4 gennaio 2021 - 31 dicembre 2026 | giudicare i finalisti | **una volta sola** |
| Diretta | dal 4 gennaio 2027 | conferma su giorni che nessuno conosce | sempre |

I dati dell'allenamento finiscono a novembre 2020: durante l'allenamento quelli dell'esame non sono nemmeno presenti sul computer. Le settimane tra novembre 2020 e gennaio 2021 restano fuori apposta, per non far toccare i due periodi.

Se l'esame va male, **non si ritocca e non si riprova**: quel periodo e' bruciato e l'unica prova rimasta e' la diretta.

## Un limite da dichiarare

Claude conosce gia' a grandi linee la storia dei mercati fino a ottobre 2026. Per questo:

- le previsioni le fa il programma, mai Claude guardando i grafici;
- le regole del primo giro vengono da studi pubblicati, con i valori scritti negli studi o quelli piu' comuni, non scelti guardando i risultati;
- l'esame vale come filtro, la conferma vera e' la diretta.

## Dati (tutti gratuiti)

- Allenamento: archivio pubblico su GitHub con prezzi giornalieri USA da Yahoo (circa 9.000 titoli e fondi) e composizione dell'S&P 500 giorno per giorno.
- Esame e diretta: Yahoo Finance, scaricato da GitHub Actions.
- Liquidita' ferma: rendimento dei titoli di Stato USA a 3 mesi.

Difetto noto: nell'archivio mancano molti titoli poi spariti dalla borsa. Si usano solo i titoli che **in quel momento** erano nell'S&P 500, si misura ogni anno quanti ne mancano e le versioni sulle azioni devono battere anche la media degli stessi titoli, che ha lo stesso difetto.

## Regole uguali per tutti

- Si decide alla chiusura e si compra o vende **all'apertura del giorno dopo**. Fa eccezione la versione "giornata", che usa solo quello che si sa all'apertura.
- Niente leva, niente vendite allo scoperto, niente opzioni.
- Costi per ogni acquisto e per ogni vendita: 0,05% sui fondi indicizzati, 0,10% sulle azioni USA. Prova di resistenza con costi moltiplicati per 2,5.
- Azioni italiane: se verranno usate, si aggiunge la Tobin tax sugli acquisti (0,2% nel 2026, 0,4% dal 2027 se la manovra e' confermata).

## Primo giro: 20 versioni

| N. | Versione | Da dove viene |
| --- | --- | --- |
| V01 | S&P 500 solo quando e' sopra la media a 200 giorni, controllo mensile | Faber 2007 |
| V02 | Nasdaq 100 con la stessa regola | Faber 2007 |
| V03 | S&P 500 solo se in 12 mesi ha reso piu' della liquidita', controllo mensile | Moskowitz, Ooi, Pedersen 2012 |
| V04 | S&P 500 con meno soldi investiti quando il mercato e' agitato (obiettivo 15% di volatilita', controllo settimanale) | Moreira, Muir 2017 |
| V05 | S&P 500 solo a cavallo di fine mese (ultimo giorno e primi tre) | McConnell, Xu 2008 |
| V06 | S&P 500, compra i ribassi brevi dentro un trend in salita (RSI a 2 giorni sotto 10) | Connors, Alvarez 2009 |
| V07 | Il migliore tra USA e resto del mondo su 12 mesi, altrimenti obbligazioni | Antonacci 2014 |
| V08 | Cinque tipi di investimento, ognuno solo se sopra la media a 10 mesi | Faber 2007 |
| V09 | I 3 settori migliori su 12 mesi | Moskowitz, Grinblatt 1999 |
| V10 | Come V09, ma solo se l'S&P 500 e' sopra la media a 200 giorni | Faber 2010 |
| V11 | Le 20 azioni migliori su 12 mesi, escluso l'ultimo | Jegadeesh, Titman 1993 |
| V12 | Le 20 azioni piu' vicine al massimo di un anno | George, Hwang 2004 |
| V13 | Le 20 azioni peggiori dell'ultima settimana (rimbalzo) | Lehmann 1990 |
| V14 | Le 20 azioni meno agitate | Blitz, van Vliet 2007 |
| V15 | Le 20 azioni con il volume piu' anomalo | Gervais, Kaniel, Mingelgrin 2001 |
| V16 | Tra le 100 meno agitate, le 20 con l'andamento migliore | Blitz, van Vliet 2018 |
| V17 | **Algoritmo che impara**, lineare, mensile, tutte le informazioni | Gu, Kelly, Xiu 2020 |
| V18 | **Algoritmo che impara**, ad alberi, mensile, tutte le informazioni | Gu, Kelly, Xiu 2020 |
| V19 | **Algoritmo che impara** solo dall'andamento dell'ultimo giorno e dell'ultima settimana, prevede i 5 giorni dopo | idea di Antonio |
| V20 | **Algoritmo che impara**, compra all'apertura e vende alla chiusura dello stesso giorno, 5 azioni | idea di Antonio, come il bot attuale |

Gli algoritmi che imparano studiano almeno 5 anni, prevedono l'anno dopo senza vederlo, poi aggiungono quell'anno (errori compresi) e ripartono: 16 cicli tra il 2005 e il 2020.

## Giri di correzione: al massimo altre 10 versioni

Dopo il primo giro si guardano gli errori **solo sui dati di allenamento** e si scrivono le correzioni, ognuna con il suo motivo. Ogni versione provata resta contata, anche quelle scartate.

## Chi va all'esame

Al massimo 3 versioni, tra quelle che nell'allenamento, dopo i costi, rispettano **tutte** queste condizioni:

1. rendimento annuo almeno pari all'S&P 500 comprato e tenuto; oppure al massimo 1 punto in meno, ma con un calo massimo non superiore a due terzi di quello dell'indice;
2. rendimento rispetto al rischio (indice di Sharpe) migliore dell'S&P 500; per le azioni, migliore anche della media degli stessi titoli;
3. la condizione 2 vale in entrambe le meta' del periodo;
4. la condizione 2 vale anche con i costi moltiplicati per 2,5.

Se sono piu' di 3 passano quelle con il vantaggio statisticamente piu' solido (t di Newey-West sul rendimento in piu' a parita' di rischio di mercato). Nel rapporto si scrive sempre quanto quel vantaggio puo' essere fortuna, tenendo conto di quante versioni sono state provate.

## Chi supera l'esame

Le stesse condizioni 1, 2 e 4 sul periodo d'esame. Se non passa nessuno si scrive "nessun algoritmo batte l'indice" e non si va avanti con quelli.

## Doppio controllo

Ogni finalista viene ricalcolato da un **secondo programma scritto in modo diverso**. Se i due risultati non coincidono, non si va avanti finche' non si capisce perche'. Per chi vuole un parere esterno c'e' anche una scheda da dare a Gemini o ChatGPT, versione gratuita, con le regole ma senza i risultati.

## Note aggiunte (sempre prima dei risultati)

- 29 dicembre 2026, prima di lanciare le prove: per le azioni la solidita' del vantaggio e' la piu' bassa tra quella misurata contro l'S&P 500 e quella contro la media degli stessi titoli. V04 non fa operazioni se il peso cambierebbe di meno di 10 punti. Pulizia dei dati e contabilita' sono in `motore.py`, provate su un mercato inventato con `prove.py`.

## Secondo giro: gli errori trovati e le correzioni (scritte prima di provarle, 29 dicembre 2026)

Cosa hanno detto gli errori del primo giro, guardando solo l'allenamento:

- **V01, V02, V03 e V10** (filtri di tendenza) dimezzano i crolli, ma dal 2010 in poi rientrano tardi dopo ogni ribasso breve: tutto dipende da una sola media.
- **V11, V13, V15, V17, V18, V19** battono l'indice ma non la media degli stessi titoli, e perdono piu' del 60% nel 2008: scelgono azioni troppo agitate. L'algoritmo ad alberi aveva imparato soprattutto a comprare le piu' piccole e meno scambiate.
- **V14** (azioni calme) passa tutte le condizioni. Difetti: -22% nel 2008 e circa 257 ordini l'anno, troppi per un conto piccolo.
- **V20** (apre e chiude in giornata) sembra rendere il 66% l'anno, ma e' un'illusione: compra titoli che aprono in forte calo e il rimbalzo avviene nei primi minuti. Con un ingresso peggiore dello 0,2% il guadagno sparisce. Lo confermano i dati a 5 minuti raccolti da TradeNode: sul 5% di titoli con il calo piu' forte in apertura, +0,36% fino alle 9:50 e solo +0,07% da li' alla chiusura. Bocciata dalla condizione 4.

| N. | Correzione | Errore che vuole correggere |
| --- | --- | --- |
| V21 | S&P 500 con quattro orologi (3, 6, 9 e 12 mesi): investito per un quarto per ogni orologio positivo | dipendere da una sola media |
| V22 | V14 solo quando l'S&P 500 e' sopra la media a 200 giorni | il -22% del 2008 |
| V23 | V14 "pigra": un titolo si vende solo se esce dai 40 piu' calmi, gli altri non si toccano | troppi ordini |
| V24 | Algoritmo che impara a cercare il rendimento **in rapporto al rischio** (alberi e lineare insieme), 20 azioni | azioni troppo agitate |
| V25 | Come V24, ma sceglie solo tra le 150 azioni piu' calme | azioni troppo agitate, piu' deciso |
| V26 | V25 solo quando l'S&P 500 e' sopra la media a 200 giorni | i crolli |
| V27 | V20 senza usare il prezzo di apertura | verifica che il guadagno di V20 fosse solo l'apertura |
| V28 | Meta' V21 e meta' V23, riportate in parti uguali una volta l'anno | errori che capitano in momenti diversi |
| V29 | Un terzo V21, un terzo V23, un terzo V25 | come sopra, con dentro l'algoritmo che impara |

V30 resta di riserva. Totale versioni provate: 29.

## Cambio di archivio (29 dicembre 2026, prima di rifare le prove)

Dopo il secondo giro e' stato trovato un archivio gratuito migliore: github.com/Johnbrick123/sp500-data. Contiene **tutte** le aziende dell'S&P 500 giorno per giorno, anche quelle fallite o comprate da altri, con i prezzi controllati contro la banca dati universitaria CRSP. Il primo archivio ne perdeva fino a 4 su 10 nei primi anni: era il difetto dichiarato sopra, e gonfiava i risultati.

L'allenamento viene quindi **rifatto da capo sull'archivio nuovo**, con le stesse 29 versioni, gli stessi periodi, costi e criteri. Non si aggiungono versioni. Valgono solo i risultati nuovi; quelli vecchi restano annotati per confronto.

- Dove manca il prezzo di apertura (aziende sparite prima del 2015) l'ordine si esegue alla chiusura dello stesso giorno.
- Quando un titolo dell'indice viene sospeso e non si riesce a vendere, si contabilizza il primo prezzo a cui si e' scambiato davvero.
- Il file scaricato contiene anche gli anni dell'esame: viene tagliato al 10 novembre 2020 appena arriva e il resto viene cancellato senza essere letto.
- V20 e V27 contano nel numero delle versioni provate, ma non nella misura di quanto le versioni sono diverse tra loro: comprano e vendono ogni giorno e falserebbero il conto della fortuna.

## Finalisti congelati (29 dicembre 2026, prima di aprire l'esame)

Sull'archivio completo passano tutte e quattro le condizioni solo **V14** (20 azioni meno agitate) e **V23** (la stessa idea in versione pigra, circa 23 ordini l'anno). V22 resta fuori: nella seconda meta' dell'allenamento il suo rendimento per il rischio e' appena sotto l'indice (0,82 contro 0,84). La regola e' la regola.

Tenendo conto delle 29 versioni provate, la probabilita' che il vantaggio sia vero e non fortuna e' stimata al 45% per V14 e al 35% per V23: l'esame serve proprio a questo.

- Il secondo programma (`doppio_controllo.py`), partendo dai file grezzi, ha rifatto le stesse scelte in 251 mesi su 251 e lo stesso conto.
- L'esame va dal 4 gennaio 2021 all'ultimo giorno disponibile oggi, il 28 dicembre 2026.
- Liquidita' durante l'esame: titoli di Stato USA a 3 mesi fino a dicembre 2025, poi l'ultimo tasso conosciuto (3,5% annuo). I finalisti sono sempre investiti, quindi pesa pochissimo.

## Esito dell'esame (29 dicembre 2026)

Aperto una volta sola alle 10:34 UTC, con il programma gia' congelato. **Nessuna versione promossa**: S&P 500 +13,5% l'anno, V23 +8,0%, V14 +6,5%. Il secondo programma ha rifatto le stesse scelte in 72 mesi su 72. Tutti i numeri sono in `risultati/RISULTATI.md`.

## Regole da qui in avanti

- V14 e V23 non vanno avanti.
- Il periodo 2021-2026 e' consumato. Una nuova idea si allena sul 2000-2020 e poi si giudica **solo in diretta**, su giorni dal 4 gennaio 2027 in poi.
- Le versioni nuove si contano a partire dalla 30, e prima di provarle si scrive qui da dove vengono e perche' dovrebbero funzionare.

## Terzo giro: un ingrediente nuovo (29 dicembre 2026, scritto prima di provarlo)

**Errore da correggere.** I filtri di tendenza (V01, V10, V21) dimezzano i crolli, ma negli anni di salita escono per falsi allarmi e rientrano tardi. Guardano solo il prezzo, e il prezzo da solo non distingue uno spavento da una recessione.

**Ingrediente nuovo.** I dati sull'economia americana, gratuiti e senza iscrizione (FRED, la banca dati della Federal Reserve di St. Louis). A fine mese si usa solo il dato del mese prima, l'unico gia' pubblicato.

| N. | Versione | Perche' dovrebbe funzionare |
| --- | --- | --- |
| V30 | S&P 500 sempre investito, tranne quando a fine mese sono vere insieme due cose: prezzo sotto la media a 200 giorni **e** disoccupazione sopra la sua media a 12 mesi | uscire solo quando peggiora anche l'economia (idea pubblicata nel 2016 da Philosophical Economics, "growth-trend timing") |
| V31 | V10 (3 settori migliori) con questo filtro al posto di quello semplice | stesso motivo |
| V32 | **Algoritmo che impara** quando stare fuori dal mercato: studia tutti i mesi dal 1954 in poi con 7 informazioni (tendenza, andamento a 12 mesi, agitazione, disoccupazione, differenza tra tassi a 10 anni e 3 mesi, rischio di credito, inflazione), riparte ogni gennaio, resta fuori quando prevede un rendimento sotto la liquidita' | imparare da nove recessioni invece che da due |

**Come si giudicano.** Stesso allenamento 2000-2020 e stesse quattro condizioni. Gli anni 2021-2026 non si possono usare per promuovere niente. In piu', per V30 c'e' un periodo che non abbiamo mai guardato: **l'S&P 500 dal 1949 al 1999**. Vale come esame nel passato, con le condizioni 1, 2 e 4. E' un esame piu' facile di quello del 2021-2026, perche' chi ha pubblicato l'idea aveva gia' studiato quegli anni: superarlo e' necessario, non sufficiente.

Chi passa va in diretta dal 4 gennaio 2027, con soldi finti. Versioni provate in tutto: 32.

**Limiti dichiarati.** La disoccupazione viene corretta di qualche decimo negli anni successivi e qui si usa la serie corretta. Prima del 2000 dell'indice esiste solo il prezzo di chiusura, quindi l'ordine si esegue alla chiusura del giorno dopo.

**Precisazioni decise prima di lanciare le prove.**

- Trovato un archivio pubblico con tutte le edizioni mensili dei dati economici (FRED-MD). Nel 2000-2020 si usano quindi i numeri **come erano noti in quel momento**, senza le correzioni successive: il limite dichiarato sopra resta solo per gli anni prima del 1999.
- Quell'archivio parte dal 1959, quindi V32 studia dal febbraio 1960 e non dal 1954: le recessioni prima del 2000 sono sei, non nove.
- V32 e' un modello lineare che resta fuori quando prevede, per il mese dopo, un rendimento dell'indice sotto la liquidita'.

### Esito dell'allenamento del terzo giro (29 dicembre 2026)

- **V30**: 10,0% l'anno contro 6,2% dell'indice, calo massimo 34% contro 55%. Rispetta le condizioni 1, 2 e 4 ma **non la 3**: nella seconda meta' (2010-2020) il rendimento per il rischio e' 0,81 contro 0,84, per due falsi allarmi (gennaio 2019 e aprile 2020). Non promossa.
- **V31**: 10,9% l'anno, calo 30%. Stesso difetto, piu' marcato (0,69 contro 0,84). Non promossa.
- **V32**: in 251 mesi non ha mai previsto un rendimento sotto la liquidita', quindi e' rimasta sempre investita: uguale all'indice. Non ha imparato niente di utile. Non promossa.

**Prima di aprire il periodo 1949-1999.** V30 resta non promossa qualunque cosa succeda. L'esame nel passato si fa lo stesso, una volta sola, per rispondere a una domanda diversa e utile: in anni mai guardati, protegge dai crolli a un costo accettabile? Condizioni gia' scritte: rendimento almeno pari all'indice, oppure al massimo 1 punto in meno con un calo massimo non oltre i due terzi (1); rendimento per il rischio migliore dell'indice (2), anche con costi moltiplicati per 2,5 (4).

### Esito del 1949-1999 e conclusione su V30 (29 dicembre 2026)

- **Superato:** 14,0% l'anno contro 13,6% dell'indice, calo massimo 33% contro 45%, 14 uscite in 51 anni. Un secondo programma scritto a parte (`doppio_controllo_v30.py`) da' gli stessi numeri.
- **Non dipende da un numero fortunato:** cambiando la media dei prezzi (150, 200, 250 giorni) e quella della disoccupazione (6, 9, 12, 15 mesi) il rendimento per il rischio resta migliore dell'indice in 24 prove su 24.
- **Solo per informazione, gli ultimi anni.** Nel 2021-2026: 8,4% l'anno contro 13,5%, con lo stesso calo massimo (24%). Quattro uscite, tutte falsi allarmi. Da quando l'idea e' stata pubblicata, a gennaio 2016: 10,6% contro 14,5%.
- **Conclusione:** V30 non e' promossa e non va in diretta. Ha protetto nelle recessioni di settant'anni, ma da quando tutti la conoscono ha solo fatto perdere rimbalzi. In diretta darebbe circa un segnale l'anno: servirebbero decenni per giudicarla.

Versioni provate in tutto: 32. Promosse: nessuna.

## Quarto giro: la regola precisa trovata nei video (29 dicembre 2026, scritto prima di provarla)

Antonio ha mandato otto video. Uno solo mostra una regola completa, leggibile a schermo riga per riga: il breakout sull'oro a 15 minuti di @salvatore_damico (Sinergy Club). Gli altri non danno regole che si possano provare.

**Cosa dice gia' il video.** Il test di MetaTrader mostrato a schermo guadagna il 34,5% tra il 30 novembre 2024 e il 30 novembre 2026 (1.300 operazioni) e perde il 10,6% nei due anni prima (478 operazioni). Quindi l'esito degli ultimi quattro anni e' noto in partenza e non puo' promuovere niente. Quello che nessuno ha mostrato sono gli anni precedenti.

| N. | Versione | Da dove viene |
| --- | --- | --- |
| V33 | La regola del video, con le soglie in dollari del video | video "Trading Automatico con l'IA in 23 minuti" |
| V34 | La stessa regola con le soglie in proporzione al prezzo (quelle del video divise per 3.650 $, il prezzo dell'oro quel giorno) | adattamento nostro: con l'oro a 1.200 $ uno stop di 10-35 $ non scatta quasi mai |

**La regola, come si legge nel video.**

- Oro (XAUUSD), candele da 15 minuti, dal lunedi' al venerdi', 24 ore su 24. Venerdi' niente ordini nuovi dopo le 20 italiane.
- Un massimo e' una candela con il massimo piu' alto delle due prima e delle due dopo; un minimo e' il contrario. Si guarda indietro di 500 candele. Un livello vale finche' nessuna candela chiude oltre.
- Doppio massimo o doppio minimo: due massimi (o minimi) entro 3 $, distanti almeno 8 candele. I doppi hanno la precedenza sui singoli; a parita' di tipo vince il livello piu' vicino.
- Ordine di acquisto 0,50 $ piu' lo spread sopra il livello, ordine di vendita allo stesso modo sotto. Almeno 1 $ di distanza dal prezzo e spread non oltre 0,60 $.
- Stop 0,50 $ oltre l'ultimo minimo (o massimo) formato prima del livello. Se la distanza non e' tra 10 e 35 $, su quel livello niente ordini.
- Rischio 1% del conto per livello, diviso in due: il 60% esce a 0,65 volte lo stop, il 40% al primo livello che dista almeno 3 volte lo stop, altrimenti a 4 volte.
- Un livello per lato alla volta. L'ordine si sposta se il livello scelto cambia di piu' di 3 $. Perso il 2% in un giorno, ci si ferma fino al giorno dopo.
- Il filtro sulle notizie non e' applicato, come nel test del video.

**Dati.** Prezzi al minuto dell'oro, archivio pubblico github.com/Best6626840/xauusd-m1-data: prezzi e spread veri del broker Exness dal 10 agosto 2015, prima ricostruiti da quelli di Dukascopy. Costo: lo spread vero di ogni minuto. Non si contano gli interessi per le posizioni tenute la notte, a favore della strategia.

**Se nello stesso minuto il prezzo tocca sia lo stop sia l'obiettivo, conta lo stop.** Se il prezzo salta oltre l'ordine, si entra al prezzo peggiore.

**Un punto ambiguo.** La regola non dice se, quando lo stop del livello scelto e' fuori misura, si passa al livello successivo o si resta fermi su quel lato. Si provano tutte e due le letture **solo per contare le operazioni** negli stessi due periodi del video e si tiene quella che ci va piu' vicino; il guadagno non si guarda per scegliere.

**Come si giudica.** Allenamento dal 2 gennaio 2011 al 10 novembre 2020, stesse quattro condizioni contro l'S&P 500, piu' il confronto con l'oro comprato e tenuto. Costi moltiplicati per 2,5: spread per 2,5. In piu' una prova **senza costi**, per capire se nella regola c'e' un vantaggio qualsiasi. Gli anni 2021-2026 solo per informazione. Un secondo programma scritto a parte rifa' le stesse operazioni.

Versioni provate in tutto: 34.

### Esito del quarto giro (29 dicembre 2026)

- **Lettura scelta contando le operazioni.** Restando fermi sul lato quando lo stop e' fuori misura escono 517 e 1.455 operazioni, contro le 478 e 1.300 del video; passando al livello successivo sono di piu' in tutti e due i periodi. Si tiene la prima. I livelli del 30 novembre 2026 alle 11 coincidono con quelli mostrati nel video.
- **Correzione fatta dal secondo programma.** All'inizio il primo programma teneva buoni i doppi massimi anche quando la prima delle due cime era uscita dalle 500 candele. Corretto prima di tenere qualsiasi numero.
- **V33** (soglie del video), 2011-2020: 3,1% l'anno contro 13,2% dell'S&P 500, rendimento per il rischio 0,48 contro 0,77. Con lo spread moltiplicato per 2,5 perde il 35% in totale. Non rispetta nessuna delle quattro condizioni. **Non promossa.**
- **V34** (soglie in proporzione al prezzo), 2011-2020: perde il 70% del conto. **Non promossa.**
- **Senza costi** nel 2011-2020 la regola renderebbe il 6,9% l'anno (V33) o il 10,6% (V34), comunque meno dell'S&P 500. Con lo spread vero di quel broker, in media 0,50 $ o piu', il guadagno sparisce quasi tutto (V33) o diventa una perdita (V34). Un broker meno caro starebbe a meta' strada.
- **I due periodi del video, con i prezzi di un altro broker:** +6,2% invece di -10,6% e +18,3% invece di +34,5%. Stessa regola, risultati molto diversi: e' il segno che conta piu' il caso della regola.
- **Il programma non inventa guadagni:** su prezzi creati a caso e senza costi il guadagno medio e' zero, entro l'errore (`prove.py`). Il secondo programma (`doppio_controllo_oro.py`) rifa' le stesse operazioni una per una.

Versioni provate in tutto: 34. Promosse: nessuna.

## Quinto giro: la diretta che si riallena da sola (29 dicembre 2026, scritto prima di provarla)

Antonio ha chiesto che l'algoritmo continui a migliorarsi da solo e ha approvato un lancio automatico al mese. Ripetere sugli stessi anni non insegna piu' niente: servono mesi nuovi, previsti prima e controllati dopo.

**Da dove si parte.** Dagli algoritmi che imparano a cercare il rendimento in rapporto al rischio (V25 e V26), i due che nell'allenamento si sono avvicinati di piu' a battere l'indice. Tre errori da correggere:

- si riallenano solo a gennaio, quindi gli errori degli ultimi mesi entrano tardi;
- fanno tra 320 e 390 ordini l'anno e i costi si mangiano il vantaggio;
- V25 resta investito anche nei crolli.

| N. | Versione | Errore che vuole correggere |
| --- | --- | --- |
| V35 | V25 che si riallena **ogni mese**, studiando anche il mese appena finito | impara tardi |
| V36 | V35 "pigra", con la stessa regola di V23: un titolo si vende solo se esce dai primi 40 della classifica, gli altri non si toccano | troppi ordini |
| V37 | V36 solo quando l'S&P 500 e' sopra la media a 200 giorni | i crolli |

**Un dettaglio che cambia rispetto a V25.** Per poter studiare anche l'ultimo mese, il risultato di un esempio va dall'apertura dopo la decisione alla **chiusura** della decisione successiva (prima: all'apertura del giorno dopo, che a fine mese non si conosce ancora). Chi sparisce dalla borsa a meta' mese conta al suo ultimo prezzo.

**Chi va in diretta: una sola.** Stesso allenamento 2000-2020 e stesse quattro condizioni. Va in diretta quella che ne rispetta di piu'; a parita', quella con il rendimento per il rischio piu' alto quando i costi sono moltiplicati per 2,5. Se nessuna le rispetta tutte la diretta parte lo stesso, perche' serve a vedere se l'algoritmo migliora, ma la versione resta **non promossa**.

**Regole della diretta, uguali per sempre.**

- A fine mese, con i prezzi dell'ultima chiusura, il programma controlla com'e' andato il mese finito, si riallena su tutti i mesi conosciuti e scrive le previsioni nuove.
- Le previsioni si salvano su GitHub **prima** dell'apertura della seduta in cui si compra: la data del salvataggio e' la prova. Se arrivano tardi valgono dalla prima apertura successiva, con almeno 30 minuti di margine. Mai retrodatate.
- Se i prezzi non arrivano non si inventa niente: il mese resta senza previsioni nuove e le azioni gia' scelte restano ferme.
- Costi: 0,10% per ogni acquisto e ogni vendita. Si parte da 5.000 $ finti, con frazioni di azione.
- Tre confronti: S&P 500 comprato e tenuto, media degli stessi titoli, e **1.000 giocatori che scelgono a caso** 20 titoli al mese tra gli stessi 150, pagando gli stessi costi. Il terzo dice quanto un risultato puo' essere fortuna.
- I mesi gia' scritti non si toccano piu'. Una correzione si aggiunge come nota con la data.
- Il programma cambia da solo quello che ha imparato, non le regole. Informazioni usate, obiettivo, numero di titoli e costi restano questi. Un'idea nuova e' una versione nuova, con un conto suo che parte da zero.

**Quando si giudica.** La prima volta dopo **24 mesi** di diretta, quindi a fine dicembre 2028. Passa se rispetta le condizioni 1, 2 e 4 dell'esame e fa meglio di almeno 950 dei 1.000 giocatori a caso. Prima di allora i numeri servono solo a guardare come va: un mese buono o cattivo non dice niente. Superare il giudizio e' necessario, non sufficiente, per parlare di soldi veri.

Versioni provate in tutto: 37.

### Esito del quinto giro (29 dicembre 2026)

- **V35** (si riallena ogni mese), 2004-2020: 9,0% l'anno contro 9,2% dell'S&P 500, rendimento per il rischio 0,52 contro 0,49. Rispetta solo la condizione 2.
- **V36** (pigra): 9,3% l'anno, 210 ordini l'anno invece di 391. Rispetta le condizioni 1 e 2.
- **V37** (pigra, con filtro di mercato): 8,4% l'anno, calo massimo 20% contro 55%, rendimento per il rischio 0,71 contro 0,49. Rispetta le condizioni 1, 2 e 4 ma non la 3: dalla meta' del 2012 in poi sta a 0,69 contro 0,88. **Va in diretta, non promossa.**
- **Riallenarsi piu' spesso non ha migliorato le previsioni:** 51,9% giuste, come le 52,0% di chi si riallenava una volta l'anno.
- **Quanto conta il caso:** nel 2004-2020, 376 giocatori su 1.000 avrebbero fatto meglio di V37 scegliendo a caso tra gli stessi titoli. Il vantaggio veniva dalle azioni calme e dal filtro, non da quello che l'algoritmo aveva imparato. In diretta la soglia e' 50.
- **Serve pazienza:** nel passato V37 avrebbe battuto l'S&P 500 in 40 periodi di 24 mesi su 100.

**Controlli prima di accendere la diretta.** Rifatta un mese alla volta su 14 mesi veri (settembre 2019 - ottobre 2020, crollo del Covid compreso), dando al programma solo i giorni gia' passati, fa le stesse scelte e lo stesso guadagno del laboratorio. Il secondo programma e' d'accordo in 14 mesi su 14. Al primo tentativo aveva trovato una differenza: due titoli con la stessa previsione finivano in ordine diverso. Corretta arrotondando le previsioni, e rifatto tutto da capo: i numeri qui sopra sono quelli dopo la correzione.

**Correzione a una riga del primo giro.** Con l'archivio nuovo gli esempi cominciano a fine 1999, quindi gli algoritmi che decidono ogni mese o ogni settimana prevedono dal 2004: i cicli sono 17, non 16. Restano 16, dal 2005, solo per V20 e V27.

Versioni provate in tutto: 37. Promosse: nessuna.
