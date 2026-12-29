# NyxCrop

## Aggiorna NyxCrop

**Versione attesa dopo l'aggiornamento: 1.1.0** · [Ultima release](https://github.com/okno/NyxCrop/releases/latest)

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

### Prova sullo scanner

Appoggia una tessera di prova contro la barra di allineamento. Esegui senza
sudo. Questo controllo misura la luce senza salvare immagini.

```bash
LOG=$(mktemp /tmp/nyxcrop-XXXXXX.log) && {
    { nyxcrop --diagnosi -o /tmp; nyxcrop --prova-luce; } 2>&1 | tee "$LOG"
    echo "Log salvato in $LOG"
}
```

Condividi il file indicato nell'ultima riga e segnala se si è accesa la luce
bianca sul vetro. Controlla prima che il testo sia privo di dati personali.

## Come funziona

**Un clic per acquisire, raddrizzare e salvare un documento su Linux.**

NyxCrop cerca il Plustek SecureScan X-Mini 2000 (J1204, USB `07b3:1a05`)
tramite SANE e, se il modello non è disponibile, prova Video4Linux2.
Elabora le immagini sul computer e salva un PNG ritagliato con data e ora.

> **Stato dei LED nella versione 1.1.0.** Sul J1204 provato, V4L2 ha
> restituito immagini nere in MJPG e YUYV e non espone un interruttore
> della luce. NyxCrop può usare un driver SANE compatibile per delegargli
> acquisizione e illuminazione. Il driver proprietario richiede l'accesso
> di Plustek. La verifica della luce su hardware resta aperta.

## Installazione su Linux Mint e Debian

### Pacchetto pronto

Scarica [nyxcrop_1.1.0_all.deb](https://github.com/okno/NyxCrop/releases/download/v1.1.0/nyxcrop_1.1.0_all.deb)
e aprilo con il gestore pacchetti. In alternativa, apri un terminale nella
cartella del file ed esegui

```bash
sudo apt install ./nyxcrop_1.1.0_all.deb
```

APT scarica le dipendenze dai repository della distribuzione. Il pacchetto
aggiunge **NyxCrop** al menu delle applicazioni e installa il comando `nyxcrop`.

### Dal repository Git

Per costruire la stessa versione dai sorgenti, esegui questi comandi una sola volta.

```bash
sudo apt update
sudo apt install git python3 dpkg
git clone --branch v1.1.0 --depth 1 https://github.com/okno/NyxCrop.git
cd NyxCrop
sh build-deb.sh
sudo apt install ./dist/nyxcrop_1.1.0_all.deb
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
- **Immagine scura o vuota.** Riposiziona il documento e verifica se i LED si accendono. NyxCrop scarta le immagini troppo scure o uniformi. Per l'illuminazione potrebbe servire l'SDK Linux fornito da Plustek agli integratori.

Per segnalare un problema bastano il messaggio di errore, la versione
di Linux e i dati tecnici della diagnosi. Prima di pubblicarli rimuovi
eventuali percorsi personali. Evita di allegare immagini di documenti.

## Test e rimozione

Per eseguire i test nella cartella del repository con le dipendenze installate

```bash
/usr/bin/python3 -m unittest discover -s tests -v
```

Per rimuovere l'applicazione esegui `sudo apt remove nyxcrop`. I documenti
salvati restano nella cartella scelta.

## Riferimenti

- [Specifiche Plustek e supporto Linux](https://plustek.com/esd/products/customized-scan-modules/securescan-x-mini2000/spec.php)
- [Dispositivi video e metadati in Linux](https://docs.kernel.org/userspace-api/media/v4l/open.html)
- [Manuale Debian di v4l2-ctl](https://manpages.debian.org/bookworm/v4l-utils/v4l2-ctl.1.en.html)
- [Manuale Debian di scanimage](https://manpages.debian.org/trixie/sane-utils/scanimage.1.en.html)
