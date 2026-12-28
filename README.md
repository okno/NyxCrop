# NyxCrop

**Un clic per acquisire, raddrizzare e salvare un documento su Linux.**

NyxCrop usa il Plustek SecureScan X-Mini 2000 tramite Video4Linux2.
Cerca il dispositivo USB `07b3:1a05` (J1204), sceglie un fotogramma nitido
e salva un PNG con data e ora. Elabora le immagini sul computer e tiene
i fotogrammi intermedi in memoria.

> **Compatibilità hardware da verificare.** Il driver Linux `uvcvideo`
> riconosce il dispositivo. L'acquisizione di immagini illuminate senza
> l'SDK del produttore dipende dal firmware. I test su Debian 13 coprono
> il ritaglio e i flussi simulati. Manca la prova con lo scanner fisico.

## Installazione su Linux Mint e Debian

### Pacchetto pronto

Scarica [nyxcrop_1.0.1_all.deb](https://github.com/okno/NyxCrop/releases/download/v1.0.1/nyxcrop_1.0.1_all.deb)
e aprilo con il gestore pacchetti. In alternativa, apri un terminale nella
cartella del file ed esegui

```bash
sudo apt install ./nyxcrop_1.0.1_all.deb
```

APT scarica le dipendenze dai repository della distribuzione. Il pacchetto
aggiunge **NyxCrop** al menu delle applicazioni e installa il comando `nyxcrop`.

### Dal repository Git

Per costruire la stessa versione dai sorgenti, esegui questi comandi una sola volta.

```bash
sudo apt update
sudo apt install git python3 dpkg
git clone --branch v1.0.1 --depth 1 https://github.com/okno/NyxCrop.git
cd NyxCrop
sh build-deb.sh
sudo apt install ./dist/nyxcrop_1.0.1_all.deb
```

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

Per registrare la diagnosi e una scansione di prova, appoggia una tessera
senza dati personali e incolla questi comandi nel terminale.

```bash
log=$(mktemp /tmp/nyxcrop-XXXXXX.log) && {
    { nyxcrop --diagnosi -o /tmp; nyxcrop -o /tmp; } 2>&1 | tee "$log"
    echo "Log salvato in $log"
}
```

Il file `.log` contiene l'output testuale e gli eventuali errori. Se la
scansione riesce, il PNG viene salvato separatamente in `/tmp`.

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
