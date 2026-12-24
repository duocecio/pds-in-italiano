# Panzer Dragoon Saga – Traduzione italiana

Traduzione amatoriale in italiano di *Panzer Dragoon Saga* per Sega Saturn, **versione europea (PAL), 4 dischi**.

> **Stato: beta.** I testi sono completi e il gioco parte in italiano (provato su Yaba Sanshiro 2), ma la patch non è ancora stata provata fino alla fine. Se trovi un errore apri una *Issue*, meglio se con una schermata.

**Patch realizzata da duocecio** (mi trovate così su tutti i social).

Non ho avuto l'occasione di testarla a fondo, quindi mi piacerebbe ricevere tanti feedback. Buon gioco a tutti i miei amichetti italiani che odiano i giochi mainstream e vogliono il niche!

## Schermate

| | | |
|---|---|---|
| ![Non vuoi saperlo?](immagini/01-non-vuoi-saperlo.png) | ![No davvero.](immagini/02-no-davvero.png) | ![So per esperienza](immagini/03-so-per-esperienza.png) |
| ![che meno sai dell'Impero,](immagini/04-meno-sai-dell-impero.png) | ![meglio stai.](immagini/05-meglio-stai.png) | ![Però c'è qualcosa che non va.](immagini/06-pero-c-e-qualcosa.png) |

## Cosa è tradotto

- Tutti i sottotitoli dei filmati
- Dialoghi, menu, negozi, salvataggi e tutorial
- Messaggi di battaglia
- Libri, diari ed enciclopedia dei mostri
- Lettere accentate à è é ì ò ù È nel font del gioco

Restano in inglese i nomi di oggetti, tecniche, mostri e navi, gli stati (STUN, POISON...), i punteggi e le scritte disegnate come immagini.

## Applicare la patch

Servono i **propri** dischi PAL in formato BIN/CUE a tracce separate.

1. Scarica i file `.xdelta` dalla pagina **Releases**.
2. Fai una copia della cartella del disco.
3. Apri [Delta Patcher](https://github.com/marco-calautti/DeltaPatcher/releases).
4. *Original file*: il file `(Track 1).bin`. *XDelta patch*: la patch con lo stesso numero di disco.
5. Premi **Apply patch**. Il file finale deve avere lo stesso nome della traccia 1 originale.
6. Apri il `.cue` della copia. Ripeti per gli altri dischi.

Inizia una nuova partita o usa un salvataggio del gioco: i salvataggi rapidi dell'emulatore conservano i testi inglesi.

Le patch funzionano solo su tracce 1 identiche a queste (SHA-1):

| Disco | SHA-1 |
|---|---|
| 1 | `54abf937fe17851423f3cd1ad09cac5c2166cc00` |
| 2 | `bbf0be526029eb2a635d6dac325e21822b5b13cc` |
| 3 | `486bec9f3d966f1be2e1deecac849394bf5cd9dc` |
| 4 | `cabf3b3cb7f83a4d57f2af2157e3a413be5f30bb` |

## Creare le patch da soli

Serve Python 3.8 o successivo, senza librerie aggiuntive.

1. Metti questa cartella accanto alle cartelle dei 4 dischi. Le tracce devono chiamarsi `... (Disc N) (Track 1).bin`.
2. Su Windows apri `CREA PATCH.bat`. Altrove: `python3 pds_ita.py xdelta traduzione.csv`

Il programma crea i dischi tradotti, le patch `.xdelta` e un `LEGGIMI.txt`. Gli originali non vengono modificati.

## Correggere i testi

`traduzione.csv` contiene solo l'italiano: ogni riga è collegata al testo originale da un'impronta (`chiave`). Per lavorare con l'inglese a fronte, estrailo dai propri dischi:

```
python3 pds_ita.py estrai "Disc 1 (Track 1).bin" testi.csv
python3 pds_ita.py controlla testi.csv
```

La colonna `max` è la lunghezza massima. I codici come `%c6`, `%a1` e `\n` non vanno tolti.

## Come funziona

- **Dialoghi e menu:** stringhe ASCII terminate da zero, sostituite sul posto senza superare la lunghezza originale.
- **Filmati:** `MOVIE.DAT` viene ricompattato e i puntatori aggiornati.
- **Font:** `ASCII.CGZ` viene decompresso, modificato e ricompresso. Gli accenti occupano i simboli `^ ~ [ | ] {` e l'accento grave.
- **Disco:** i codici EDC/ECC dei settori modificati vengono ricalcolati.

## Crediti

- **duocecio**: patch e revisione dei testi
- [FreakItOut / pds-auf-deutsch](https://github.com/FreakItOut/pds-auf-deutsch): ricerca su formati, font e testi
- [yaz0r / Azel](https://github.com/yaz0r/Azel): reverse engineering del motore
- Holy_3051 e SEGASaturno: la traduzione spagnola che ha aperto la strada
- Traduzione e strumenti realizzati con Claude (IA). I testi sono stati poi rivisti da una seconda istanza di Claude, che aveva come riferimento un documento di circa 50 pagine sul gioco

## Note legali

Progetto amatoriale e gratuito, non collegato a SEGA. *Panzer Dragoon Saga* e i relativi marchi appartengono a SEGA. Il repository non contiene immagini dei dischi né file del gioco. Non distribuire i dischi, originali o tradotti.

---

**English:** Italian fan translation of *Panzer Dragoon Saga* (Sega Saturn, PAL, 4 discs). Get the xdelta patches from **Releases** and apply each one to `(Track 1).bin` of your own disc image. Beta: full text translated, in-game testing still in progress. Patch by **duocecio**, made with AI (Claude): one instance translated, a second one reviewed the text against a ~50-page document about the game. Feedback welcome!
