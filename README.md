# NyxCrop

## Aggiorna NyxCrop

**Versione attesa dopo l'aggiornamento: 1.2.2** · [Ultima release](https://github.com/okno/NyxCrop/releases/latest)

Su Linux Mint o Debian, apri il terminale come utente normale in una cartella
scrivibile. Copia e incolla l'intero blocco. Funziona anche per la prima
installazione. Il file locale `nyxcrop.deb` viene sostituito.

```bash
wget -O nyxcrop.deb https://github.com/okno/NyxCrop/releases/latest/download/nyxcrop.deb &&
sudo apt install ./nyxcrop.deb &&
nyxcrop --version
```

Il link resta lo stesso. Se manca `wget`, esegui `sudo apt install wget`.
Il programma conserva la cartella già configurata e usa `/tmp` per impostazione predefinita.

### Salvataggio

Se hai già configurato lo scanner, dopo l'aggiornamento puoi avviare subito
**NyxCrop** dal menu o usare `nyxcrop --gui`. La versione 1.2.2 mantiene le
impostazioni della luce e della cartella.

A salvataggio riuscito compare **Documento Salvato** con il percorso del file.
La firma appare in piccolo sotto il testo delle finestre di avanzamento,
conferma ed errore. L'immagine salvata resta priva di scritte aggiunte.

Dal terminale la conferma e la firma sono inviate a `stderr`. L'uscita
standard della scansione contiene il percorso del documento, come prima.
Le prove senza salvataggio e gli errori non mostrano la conferma.

### Prova sullo scanner

Appoggia sul vetro una tessera di prova senza dati personali, lato stampato
verso il basso, contro la barra di allineamento. Chiudi gli altri programmi
che usano lo scanner. Copia il blocco seguente come utente normale.
La prova richiede una breve accensione della luce bianca e non salva immagini.

```bash
LOG=$(mktemp /tmp/nyxcrop-XXXXXX.log) && {
    { nyxcrop --diagnosi -o /tmp; nyxcrop --prova-luce --luce; } 2>&1 | tee "$LOG"
    echo "Log salvato in $LOG"
}
```

Segnala **se la luce si è accesa e poi spenta** e manda il log indicato
nell'ultima riga, dopo aver controllato che non contenga dati personali.
Se la luce resta accesa dopo la prova, scollega il cavo USB.

Se ottieni `Immagine utilizzabile`, prova una scansione con il ritaglio
automatico. Il comando stampa il percorso del PNG.

```bash
nyxcrop --luce -o /tmp
```

### Avvio dal menu con la luce bianca

Se la prova ha prodotto un'immagine utilizzabile e hai visto il LED accendersi
e spegnersi, puoi memorizzare la modalità per il tuo utente. Lascia la
tessera sul vetro e incolla questo comando una volta.

```bash
nyxcrop --attiva-luce
```

Il programma ripete la prova senza salvare l'immagine. Memorizza la
preferenza solo dopo un'acquisizione riuscita. Ogni avvio successivo dal
menu **NyxCrop** o con `nyxcrop` controlla di nuovo il modello e i controlli
USB e acquisisce una pagina a luce bianca. I controlli restano attivi anche
se cambi porta USB. L'aggiornamento conserva questa preferenza e la cartella
di destinazione.

Per tornare alla selezione automatica SANE/V4L2 usa

```bash
nyxcrop --disattiva-luce
```

La preferenza è in `~/.config/nyxcrop/luce` oppure `$XDG_CONFIG_HOME/nyxcrop/luce`.
Non contiene numeri di serie. Per una misura di confronto senza inviare
comandi luce usa `nyxcrop --prova-luce --backend v4l2`.

### Come leggere il log

| Cosa compare nella prova con `--luce` | Significato |
|---|---|
| `Nessun X-Mini 2000 rilevato da SANE` durante la diagnosi | La prova UVC seguente funziona indipendentemente da SANE. Continua a leggere il log. |
| `GET_LEN 35` seguito da `GET_INFO` | Linux ha trovato il controllo previsto. |
| `richieste luce e spegnimento accettate dal driver` | La comunicazione USB è riuscita. Annota se il LED si è acceso e poi spento. |
| `Immagine troppo buia` | I pixel sono sotto soglia. Confronta la prima misura P99,9 con quelle successive. |
| `Immagine uniforme o vuota` | Usa una tessera con scritte o disegni di prova ben visibili, appoggiata sul vetro. |
| `Immagine utilizzabile` | Prova `nyxcrop --luce -o /tmp` per salvare il risultato. |

Per avviare la scansione con il messaggio grafico usa `nyxcrop --luce --gui`.
Se la foto è capovolta, prova `nyxcrop --luce --ruota 180`.

## Come funziona

**Un clic per acquisire, raddrizzare e salvare un documento su Linux.**

NyxCrop cerca il Plustek SecureScan X-Mini 2000 (J1204, USB `07b3:1a05`)
tramite SANE e, se il modello non è disponibile, prova Video4Linux2.
Elabora le immagini sul computer e salva un PNG ritagliato con data e ora.

> **Luce bianca J1204.** L'opzione `--luce` usa il controllo USB
> del Plustek anche senza SDK. Il funzionamento è stato confermato sullo scanner J1204 della postazione di prova.
> Senza una preferenza salvata o l'opzione `--luce`, la modalità automatica
> cerca SANE e poi prova V4L2 senza inviare comandi di illuminazione.

### Come funziona la prova della luce

NyxCrop riconosce un solo J1204 USB `07b3:1a05` con revisione `8310` e
modalità MJPG 2592×1944. Legge i descrittori da sysfs, identifica l'unità
di estensione EM27595 e interroga i controlli UVC con `GET_LEN` e `GET_INFO`.
Solo se corrispondono invia al selettore 2 la richiesta di luce bianca.
Attende fino a 4 secondi per la raffica, poi invia lo spegnimento anche in
caso di errore. Un esito USB positivo indica che il driver ha accettato la
richiesta. Per confermare l'accensione servono il riscontro visivo e i
livelli di luminosità nel log.

Il profilo deriva dall'analisi di interoperabilità del
[driver Plustek SecureScan](https://plustek.com/ita/products/customized-scan-modules/securescan-x-mini2000/support.php)
6.4.7.1. Il pacchetto Linux non contiene file del produttore e non scrive
firmware, EEPROM o dati di calibrazione.
`nyxcrop --prova-luce --backend v4l2`
resta disponibile per la misura di confronto.

## Installazione su Linux Mint e Debian

### Pacchetto pronto

Scarica [nyxcrop_1.2.2_all.deb](https://github.com/okno/NyxCrop/releases/download/v1.2.2/nyxcrop_1.2.2_all.deb)
e aprilo con il gestore pacchetti. In alternativa, apri un terminale nella
cartella del file ed esegui

```bash
sudo apt install ./nyxcrop_1.2.2_all.deb
```

APT scarica le dipendenze dai repository della distribuzione. Il pacchetto
aggiunge **NyxCrop** al menu delle applicazioni e installa il comando `nyxcrop`.

### Dal repository Git

Per costruire la stessa versione dai sorgenti, esegui questi comandi una sola volta.

```bash
sudo apt update
sudo apt install git python3 dpkg
git clone --branch v1.2.2 --depth 1 https://github.com/okno/NyxCrop.git
cd NyxCrop
sh build-deb.sh
sudo apt install ./dist/nyxcrop_1.2.2_all.deb
```

## Controllo e installazione del driver Plustek

Collega lo scanner e avvia `nyxcrop --verifica-sdk` come utente normale.
Il comando verifica i nomi dei pacchetti installati e chiede a SANE se
riconosce lo scanner. Il codice di uscita è 0 se SANE trova un solo modello
compatibile, 1 altrimenti. La presenza di un pacchetto da sola non prova
che il driver funzioni. `sane-utils` installa lo strumento `scanimage`.

[Plustek Italia](https://plustek.com/ita/support/os-compatibility/) indica
il supporto SANE per gli integratori. Se ti manca il componente, usa il
[modulo ufficiale](https://plustek.com/ita/solutions/sdk.php) per chiedere il
backend SANE e l'SDK Linux per SecureScan X-Mini 2000 J1204, USB `07b3:1a05`.
Specifica la tua distribuzione, l'architettura da `dpkg --print-architecture`
e chiedi le istruzioni per la calibrazione e la scansione a luce bianca.

Se ricevi uno o più `.deb` ufficiali, sostituisci il percorso di esempio
con quello del file ricevuto. Puoi indicare più percorsi separati da spazi.

```bash
nyxcrop --installa-sdk ./driver-plustek.deb --simula
nyxcrop --installa-sdk ./driver-plustek.deb
nyxcrop --verifica-sdk
nyxcrop --prova-luce --backend sane
```

NyxCrop controlla formato, architettura e riferimenti a Plustek nei metadati.
Simula l'operazione con APT, chiede conferma per installare i file e le
dipendenze dichiarate, poi ricontrolla SANE. Questi controlli non certificano
la provenienza. Usa esclusivamente i file ricevuti dal produttore. Se ricevi
un archivio o un SDK con API proprietarie senza SANE, occorre integrare
quella specifica interfaccia. Il programma non esegue installer Windows.

## Prima scansione

1. Collega lo scanner e appoggia una tessera di prova con il lato da acquisire verso il vetro.
2. Apri **NyxCrop** dal menu o esegui `nyxcrop` senza sudo.
3. Controlla l'immagine salvata, in particolare luce, orientamento e bordi. Per il retro, gira la tessera e avvia di nuovo il programma.

La destinazione predefinita è **`/tmp`**. I nuovi file hanno nomi come
`/tmp/Scansione_2026-12-28_14-30-00_123456.png` e permessi `0600`
sui file system che supportano i permessi Unix.

**La cartella `/tmp` è temporanea.** Il sistema può svuotarla al riavvio
o durante la pulizia periodica. Sposta le scansioni da conservare in una
cartella permanente.

## Scegliere dove salvare

Apri il selettore grafico con `nyxcrop --scegli-cartella` oppure imposta
un percorso nel terminale.

```bash
nyxcrop --imposta-cartella "$HOME/Documenti/Scansioni"
```

La preferenza vale anche per gli avvii dal menu. Viene salvata in
`~/.config/nyxcrop/cartella` o in `$XDG_CONFIG_HOME/nyxcrop/cartella`.
Se manca, NyxCrop cerca la precedente impostazione di ScanDoc.
L'aggiornamento mantiene le preferenze esistenti. Se avevi scelto una
cartella e vuoi passare a `/tmp`, esegui `nyxcrop --imposta-cartella /tmp`.

## Opzioni per una singola scansione

| Comando | Risultato |
|---|---|
| `nyxcrop -o "$HOME/Documenti"` | Cambia cartella per una sola scansione |
| `nyxcrop --formato jpg` | Salva un JPEG di qualità 96 |
| `nyxcrop --intero` | Mantiene il piano completo, utile per controllare i margini |
| `nyxcrop --luce` | Usa il controllo della luce bianca con V4L2 |
| `nyxcrop --backend sane` | Usa solo il driver SANE per il Plustek |
| `nyxcrop --backend v4l2` | Usa solo il flusso video UVC |
| `nyxcrop --prova-luce` | Acquisisce in memoria e misura la luminosità senza salvare il documento |
| `nyxcrop --ruota 180` | Raddrizza un documento capovolto |
| `nyxcrop --specchio` | Corregge il testo speculare |
| `nyxcrop --da-file prova.jpg -o ./prove` | Ritaglia una foto locale senza usare lo scanner |

Il ritaglio conserva un piccolo margine lungo il contorno del documento.
In assenza di bordi netti cerca i dettagli della pagina. Riflessi e
contrasto ridotto possono rendere il ritaglio impreciso.

## Diagnosi

```bash
nyxcrop --diagnosi
```

Il comando mostra le versioni di NyxCrop, Python e OpenCV e la destinazione
effettiva anche se lo scanner è scollegato. Se il Plustek è collegato, elenca
anche i formati e i controlli V4L2. La diagnosi non acquisisce immagini.

Per raccogliere un log segui la [prova sullo scanner](#prova-sullo-scanner).

Il file `.log` contiene l'output testuale e gli eventuali errori.
La prova non scrive immagini. Per V4L2 riporta il livello di luminosità
del percentile 99,9 di ciascun fotogramma su scala 0–255.

- **Scanner assente.** Ricollega il cavo. Se Linux vede il dispositivo USB ma manca il nodo video, verifica che sia disponibile il modulo `uvcvideo`.
- **Accesso negato.** Controlla i permessi dell'utente sul nodo `/dev/videoN` indicato nel messaggio e sulla cartella di destinazione.
- **Dispositivo occupato.** Chiudi le altre applicazioni che usano il Plustek.
- **Immagine scura o vuota.** Riposiziona il documento e verifica se i LED si accendono. NyxCrop scarta le immagini troppo scure o uniformi. Sul J1204 esegui la [prova della luce](#prova-sullo-scanner).

Per segnalare un problema bastano il messaggio di errore, la versione
di Linux e i dati tecnici della diagnosi. Prima di pubblicarli rimuovi
eventuali percorsi personali. Evita di allegare immagini di documenti.

## Test e rimozione

La versione 1.2.2 ha superato 60 test su Debian 13 con OpenCV 4.10.
Cinque test verificano i messaggi, la firma e la compatibilità con gli script.
Le prove di integrazione usano un flusso video sintetico a 2592×1944.
Verificano il ritaglio, lo spegnimento e il rifiuto delle immagini nere.
La prova prolungata della 1.2.1, con un ciclo al minuto, ha completato
128 simulazioni senza errori. Ha prodotto 86 ritagli, eseguito 21 misure
senza salvataggio e scartato 21 immagini nere. Il numero di descrittori
aperti alla fine era uguale a quello iniziale.
La verifica del LED fisico richiede lo scanner collegato.

APT ha risolto le dipendenze in simulazione su amd64 con gli indici
Debian 11, 12 e 13 e Ubuntu 22.04 e 24.04. Questa verifica riguarda i
pacchetti richiesti. Le prove di acquisizione su Linux usano Debian 13.

Per eseguire i test nella cartella del repository con le dipendenze installate

```bash
/usr/bin/python3 -m unittest discover -s tests -v
```

Il ramo `main` include una prova di durata facoltativa per Linux. Simula
ritagli, misure e immagini nere su tessere artificiali con posizione,
inclinazione e contrasto variabili. I comandi vanno eseguiti dalla radice
del repository. Non occorre collegare lo scanner. Il test esegue sei cicli
e verifica che il numero di descrittori aperti resti costante.

```bash
/usr/bin/python3 -B tests/prova_durata.py
```

Per ripetere una prova al minuto per un'ora aggiungi `--cicli 60 --intervallo 60`.

Per rimuovere l'applicazione esegui `sudo apt remove nyxcrop`. I documenti
salvati restano nella cartella scelta.

## Riferimenti

- [Controlli delle estensioni UVC su Linux](https://docs.kernel.org/userspace-api/media/drivers/uvcvideo.html)
- [Specifiche Plustek e supporto Linux](https://plustek.com/esd/products/customized-scan-modules/securescan-x-mini2000/spec.php)
- [Dispositivi video e metadati in Linux](https://docs.kernel.org/userspace-api/media/v4l/open.html)
- [Manuale Debian di v4l2-ctl](https://manpages.debian.org/bookworm/v4l-utils/v4l2-ctl.1.en.html)
- [Manuale Debian di scanimage](https://manpages.debian.org/trixie/sane-utils/scanimage.1.en.html)

---

<small>Sviluppato da Pawel Zorzan Urban 'okno' #happyhacking</small>
