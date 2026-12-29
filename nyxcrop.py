#!/usr/bin/python3
"""NyxCrop per Plustek SecureScan X-Mini 2000. Un avvio, una scansione."""

import argparse
import ctypes
import select
import signal
from contextlib import contextmanager
import os
import re
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime
from html import escape
from pathlib import Path

try:
    import cv2
    import numpy as np
except ImportError as exc:
    sys.exit(f"{exc}\nInstalla i pacchetti con sudo apt install python3-opencv python3-numpy v4l-utils")


VERSIONE = "NyxCrop 1.2.2"
SALVATO = "Documento Salvato"
FIRMA = "Sviluppato da Pawel Zorzan Urban 'okno' #happyhacking"
USB = ("07b3", "1a05")
PREDEFINITA = Path("/tmp")
RICHIESTA = "https://plustek.com/ita/solutions/sdk.php"
FORMATO = ("MJPG", "JPEG", "YUYV", "UYVY", "BGR3", "RGB3", "NV12",
           "YU12", "BA81", "RGGB", "GBRG", "GRBG", "GREY", "Y16 ")


class Errore(RuntimeError):
    """Problema recuperabile, da mostrare anche nel lanciatore grafico."""


def identita(percorso):
    try:
        return tuple((percorso / k).read_text().strip().lower()
                     for k in ("idVendor", "idProduct"))
    except OSError:
        return None


def indirizzi_usb():
    """Associa i nomi libusb al dispositivo fisico, senza leggerne il seriale."""
    trovati = set()
    for voce in Path("/sys/bus/usb/devices").glob("*"):
        if identita(voce) == USB:
            try:
                bus = int((voce / "busnum").read_text())
                porta = int((voce / "devnum").read_text())
                trovati.add((bus, porta))
            except (OSError, ValueError):
                continue
    return trovati


def elenca_sane():
    """Seleziona solo lo scanner richiesto, senza usare il primo dispositivo di sistema."""
    try:
        p = subprocess.run(["scanimage", "-f", "%d\t%v\t%m%n"], capture_output=True,
                           timeout=12, env=dict(os.environ, LC_ALL="C"))
    except FileNotFoundError:
        raise Errore("Manca scanimage. Installa sane-utils tramite APT.") from None
    except subprocess.TimeoutExpired:
        raise Errore("Ricerca SANE scaduta dopo 12 secondi.") from None
    if p.returncode:
        raise Errore(f"Ricerca SANE fallita (scanimage, codice {p.returncode}).")
    trovati = []
    usb = indirizzi_usb()
    for riga in p.stdout.decode("utf-8", "replace").splitlines():
        campi = riga.split("\t")
        if len(campi) != 3:
            continue
        nome, produttore, modello = (v.strip() for v in campi)
        backend = nome.split(":", 1)[0].lower()
        if not nome or backend in ("net", "airscan", "escl", "test", "v4l", "v4l2", "dll"):
            continue
        unita = re.search(r":libusb:(\d+):(\d+)$", nome)
        if unita and usb:
            compatibile = tuple(map(int, unita.groups())) in usb
        else:
            marca = "plustek" in (produttore + " " + modello + " " + backend).lower()
            modello = re.sub(r"[^a-z0-9]", "", modello.lower())
            compatibile = marca and re.search(r"(?:xmini2000|j1204)(?!\d)", modello)
        if compatibile and nome not in trovati:
            trovati.append(nome)
    return trovati


def acquisisci_sane(nome):
    """Delega l'acquisizione e l'eventuale gestione dei LED al backend del produttore."""
    try:
        p = subprocess.run(["scanimage", "-d", nome, "--format=png"],
                           capture_output=True, timeout=30, env=dict(os.environ, LC_ALL="C"))
    except FileNotFoundError:
        raise Errore("Manca scanimage. Installa sane-utils tramite APT.") from None
    except subprocess.TimeoutExpired:
        raise Errore("Il driver SANE non ha terminato la scansione entro 30 secondi.") from None
    if p.returncode:
        raise Errore(f"Acquisizione SANE fallita (scanimage, codice {p.returncode}). "
                     "Controlla i permessi USB e le istruzioni del driver Plustek.")
    if not p.stdout.startswith(b"\x89PNG\r\n\x1a\n"):
        raise Errore("Il driver SANE non ha restituito un PNG valido.")
    foto = cv2.imdecode(np.frombuffer(p.stdout, np.uint8), cv2.IMREAD_COLOR)
    if foto is None:
        raise Errore("Immagine SANE illeggibile.")
    verifica(cv2.cvtColor(foto, cv2.COLOR_BGR2GRAY))
    return foto


def pacchetti_plustek():
    # Un nome di pacchetto è un indizio. La compatibilità si controlla con SANE.
    formato = r"--showformat=${db:Status-Status}\t${Package}\t${Version}\t${Maintainer}\n"
    try:
        p = subprocess.run(["/usr/bin/dpkg-query", "-W", formato],
                           capture_output=True, timeout=10)
    except (OSError, subprocess.TimeoutExpired):
        return None
    if p.returncode:
        return None
    pacchetti = []
    for riga in p.stdout.decode("utf-8", "replace").splitlines():
        valori = riga.split("\t")
        if len(valori) != 4 or valori[0] != "installed":
            continue
        _, nome, versione, fornitore = valori
        if re.search(r"plustek|securescan|fxscan", nome + " " + fornitore, re.I):
            pacchetti.append(f"{nome} {versione}")
    return pacchetti


def verifica_sdk():
    pacchetti = pacchetti_plustek()
    print("Pacchetti Plustek (indizi):", "verifica non disponibile" if pacchetti is None
          else ", ".join(pacchetti) or "nessuno identificato")
    try:
        nomi = elenca_sane()
    except Errore as e:
        print(e)
        nomi = []
    if nomi:
        print(f"SANE riconosce {len(nomi)} dispositivo/i compatibile/i con il Plustek J1204.")
        if len(nomi) > 1:
            print("Lascia collegato un solo scanner di questo modello.")
        return len(nomi) == 1
    print("Nessun X-Mini 2000 rilevato da SANE. Collega lo scanner e verifica i permessi USB.")
    print("Se manca il driver, richiedi a Plustek il backend SANE Linux per 07b3:1a05.")
    print(RICHIESTA)
    print("Per installare i file ufficiali usa nyxcrop --installa-sdk FILE.deb")
    return False


def leggi_pacchetto(file, arch):
    """Controlli di formato e pertinenza. I metadati non attestano la provenienza."""
    if file.suffix.lower() != ".deb" or not file.is_file():
        raise Errore("Seleziona un file .deb locale fornito da Plustek per Linux.")
    campi = ["Package", "Architecture", "Version", "Maintainer", "Description"]
    p = subprocess.run(["/usr/bin/dpkg-deb", "--field", str(file), *campi],
                       capture_output=True, timeout=20)
    if p.returncode:
        raise Errore(f"Archivio Debian non valido: {file.name}")
    info = dict(re.findall(r"^([A-Za-z]+): (.*)$", p.stdout.decode("utf-8", "replace"), re.M))
    nome = info.get("Package", "")
    versione = info.get("Version", "")
    if not re.fullmatch(r"[a-z0-9][a-z0-9+.-]+", nome) or not versione or nome == "nyxcrop":
        raise Errore(f"Pacchetto SDK non valido: {file.name}")
    if not re.search(r"plustek|securescan|fxscan", " ".join(info.values()), re.I):
        raise Errore(f"{nome} non contiene riferimenti a Plustek nei metadati.")
    if info.get("Architecture") not in (arch, "all"):
        raise Errore(f"Architettura di {nome} incompatibile con {arch}.")
    return nome, versione


def installa_sdk(file_deb, simula=False):
    """Installa solo i file indicati. APT risolve le dipendenze dichiarate."""
    arch = subprocess.check_output(["/usr/bin/dpkg", "--print-architecture"],
                                   text=True, timeout=10).strip()
    pacchetti = {}
    for percorso in file_deb:
        file = Path(percorso).expanduser().resolve(strict=True)
        nome, versione = leggi_pacchetto(file, arch)
        if nome in pacchetti:
            raise Errore(f"Specifica una sola versione del pacchetto {nome}.")
        pacchetti[nome] = str(file)
        print(f"Pacchetto selezionato: {nome} {versione}", flush=True)
    apt = ["/usr/bin/apt-get", "--no-remove", "install", *pacchetti.values()]
    if subprocess.run([apt[0], "--simulate", *apt[1:]]).returncode:
        raise Errore("APT non ha risolto le dipendenze. Installazione annullata.")
    if simula:
        print("Simulazione completata. Nessun pacchetto installato.")
        return
    print("I metadati non provano l'autenticità del pacchetto. Usa solo file ufficiali Plustek.")
    if input("Installare i pacchetti indicati? [s/N] ").strip().lower() not in ("s", "si", "sì"):
        raise Errore("Installazione annullata.")
    prefisso = [] if os.geteuid() == 0 else ["/usr/bin/sudo", "--"]
    if subprocess.run(prefisso + apt).returncode:
        raise Errore("Installazione SDK fallita. Controlla i messaggi di APT.")
    print("APT ha completato l'operazione. Verifica del driver con lo scanner collegato…")
    verifica_sdk()


def dispositivi():
    # Un numero /dev/videoN può cambiare dopo ogni riconnessione USB.
    nodi = []
    for voce in Path("/sys/class/video4linux").glob("video[0-9]*"):
        for padre in voce.resolve().parents:
            ids = identita(padre)
            if ids is not None:
                if ids == USB:
                    nodi.append("/dev/" + voce.name)
                break
    if not nodi:
        if any(identita(p) == USB for p in Path("/sys/bus/usb/devices").glob("*")):
            raise Errore("Plustek USB presente, ma senza dispositivo video. Verifica il modulo uvcvideo.")
        raise Errore("Plustek 07b3:1a05 non trovato. Controlla il cavo USB e ricollega lo scanner.")
    return sorted(nodi, key=lambda n: int(n[len("/dev/video"):]))


def v4l(nodo, *opzioni, tempo=5, passo=0):
    try:
        p = subprocess.run(["v4l2-ctl", "-d", nodo, *opzioni],
                           capture_output=True, timeout=tempo,
                           env=dict(os.environ, LC_ALL="C"))
    except FileNotFoundError:
        raise Errore("Manca v4l2-ctl. Esegui sudo apt install v4l-utils") from None
    except subprocess.TimeoutExpired as e:
        # Alcuni dispositivi forniscono solo una breve sequenza all'inserimento.
        if "--stream-to=-" in opzioni and e.stdout:
            if not passo:
                return e.stdout
            if len(e.stdout) >= passo:
                return e.stdout[:len(e.stdout) // passo * passo]
        raise Errore(f"{nodo} non risponde. Riposiziona il documento e riprova.") from None
    if p.returncode:
        # stdout può contenere dati del documento. Non includerli negli errori.
        testo = p.stderr or (b"" if "--stream-to=-" in opzioni else p.stdout[:300])
        msg = testo.decode("utf-8", "replace").strip().strip("<>").strip()
        if "Permission denied" in msg or not os.access(nodo, os.R_OK | os.W_OK):
            raise Errore(f"Accesso negato a {nodo}. Verifica i permessi del gruppo video.")
        if "busy" in msg.lower():
            raise Errore(f"{nodo} occupato. Chiudi le altre applicazioni di acquisizione.")
        raise Errore(f"{nodo} — {msg or 'flusso non disponibile, verifica se lo scanner è occupato'}")
    return p.stdout


def formati(elenco):
    """Estrae le modalità dichiarate dal driver, ignorando i nodi di metadati."""
    fmt = None
    for riga in elenco.splitlines():
        tipo = re.search(r"\[\d+\]\s*:\s*'(.{4})'", riga)
        if tipo:
            fmt = tipo[1]
        elif "Size:" in riga and fmt in FORMATO:
            misure = re.findall(r"(\d+)x(\d+)", riga.split("with step")[0])
            if misure:
                w, h = map(int, misure[-1])
                if 0 < w * h <= 12000000:
                    yield fmt, w, h


def conversione(fmt):
    return {
        "YUYV": (2, cv2.COLOR_YUV2BGR_YUY2), "UYVY": (2, cv2.COLOR_YUV2BGR_UYVY),
        "BGR3": (3, None), "RGB3": (3, cv2.COLOR_RGB2BGR),
        "NV12": (1.5, cv2.COLOR_YUV2BGR_NV12), "YU12": (1.5, cv2.COLOR_YUV2BGR_I420),
        "GREY": (1, cv2.COLOR_GRAY2BGR), "Y16 ": (2, cv2.COLOR_GRAY2BGR),
        "BA81": (1, cv2.COLOR_BayerRG2BGR), "RGGB": (1, cv2.COLOR_BayerBG2BGR),
        "GBRG": (1, cv2.COLOR_BayerGR2BGR), "GRBG": (1, cv2.COLOR_BayerGB2BGR),
        "MJPG": (0, None), "JPEG": (0, None),
    }[fmt]


def decodifica(dati, fmt, w, h):
    """Legge in RAM il flusso V4L2, senza copie temporanee dei documenti."""
    if fmt in ("MJPG", "JPEG"):
        pos = 0
        while True:
            inizio = dati.find(b"\xff\xd8", pos)
            fine = dati.find(b"\xff\xd9", inizio + 2)
            if inizio < 0 or fine < 0:
                return
            pos = fine + 2
            jpeg = np.frombuffer(dati, np.uint8, pos - inizio, inizio)
            frame = cv2.imdecode(jpeg, cv2.IMREAD_COLOR)
            if frame is not None:
                yield frame
    bpp, codice = conversione(fmt)
    passo = int(w * h * bpp)
    if len(dati) % passo:
        raise Errore(f"Flusso {fmt} incompleto o con dimensioni diverse da {w}×{h}.")
    for pos in range(0, len(dati), passo):
        blocco = np.frombuffer(dati, np.uint8, passo, pos)
        if fmt == "Y16 ":
            livelli = blocco.view("<u2").reshape(h, w)
            picco = np.percentile(livelli[::4, ::4], 99.99)
            bit = next(n for n in (10, 12, 14, 16) if picco < 2**n)
            img = cv2.convertScaleAbs(livelli, alpha=255 / (2**bit - 1))
        elif bpp == 1.5:
            img = blocco.reshape(h * 3 // 2, w)
        else:
            img = blocco.reshape(h, w, bpp)
        yield img if codice is None else cv2.cvtColor(img, codice)


def verifica(grigio, luce=False):
    minimo, massimo = np.percentile(grigio, (0.1, 99.9))
    if massimo < 48:
        guida = ("Controlla se la luce bianca si è accesa e poi spenta."
                 if luce else "Controlla il documento e i LED. Per il J1204 prova nyxcrop --prova-luce --luce.")
        raise Errore(f"Immagine troppo buia. {guida}")
    if massimo - minimo < 22:
        raise Errore("Immagine uniforme o vuota. Posiziona il documento sul vetro e riprova.")


# SecureScan J1204, firmware 83.10. GUID in ordine USB, non in ordine testuale UUID.
GUID_EM27595 = bytes.fromhex("52f2b8aad18e72498ced96b17f04408b")
DIM_LUCE = 35
BIANCA_ON = b"\xf1\x01".ljust(DIM_LUCE, b"\0")
BIANCA_OFF = b"\xf1\x00".ljust(DIM_LUCE, b"\0")
IR_OFF = b"\xf2\x00".ljust(DIM_LUCE, b"\0")


def estensioni(dati):
    """Estrae solo le Extension Unit dell'interfaccia USB VideoControl."""
    risultato, video, pos = [], False, 0
    while pos < len(dati):
        n = dati[pos]
        if n < 2 or pos + n > len(dati):
            raise Errore("Descrittore USB troncato o di lunghezza non valida.")
        d = dati[pos:pos+n]
        pos += n
        if d[1] == 2:
            video = False
        elif d[1] == 4:
            if n < 9:
                raise Errore("Interfaccia USB incompleta.")
            video = d[5:7] == b"\x0e\x01"
        elif video and d[1:3] == b"\x24\x06":
            if n < 24 or d[3] == 0:
                raise Errore("Unità di estensione UVC incompleta.")
            indice = 22 + d[21]  # bNrInPins e baSourceID
            if indice >= n or indice + d[indice] + 2 > n:
                raise Errore("Dimensione della mappa controlli UVC non valida.")
            risultato.append((d[3], d[4:20], d[indice+1:indice+1+d[indice]]))
    return risultato


def unita_luce(dati):
    candidati = [(u, m) for u, g, m in estensioni(dati) if g == GUID_EM27595]
    if len(candidati) != 1:
        raise Errore(f"Attesa una sola unità UVC EM27595, trovate {len(candidati)}.")
    unita, mappa = candidati[0]
    if not mappa or not mappa[0] & 2:
        raise Errore("Il controllo 2 della luce non compare nella mappa UVC.")
    return unita


class QueryUVC(ctypes.Structure):
    """struct uvc_xu_control_query di linux/uvcvideo.h, allineamento nativo."""
    _fields_ = [("unit", ctypes.c_uint8), ("selector", ctypes.c_uint8),
                ("query", ctypes.c_uint8), ("size", ctypes.c_uint16),
                ("data", ctypes.c_void_p)]


def comando_luce(fd, unita, codice, dati):
    import fcntl
    if (codice, dati) not in ((0x85, bytes(2)), (0x86, bytes(1)),
                              (1, BIANCA_ON), (1, BIANCA_OFF), (1, IR_OFF)):
        raise Errore("Richiesta UVC non prevista.")
    buf = ctypes.create_string_buffer(dati, len(dati))
    query = QueryUVC(unita, 2, codice, len(dati), ctypes.addressof(buf))
    # _IOWR('u', 0x21, struct uvc_xu_control_query)
    ioctl = 0xc0007521 | (ctypes.sizeof(query) << 16)
    try:
        fcntl.ioctl(fd, ioctl, query)
    except OSError as e:
        nome = {0x85: "GET_LEN", 0x86: "GET_INFO", 1: "SET_CUR"}[codice]
        raise Errore(f"UVC {nome} unità {unita} selettore 2 — {e}") from None
    return buf.raw


def verifica_luce(fd):
    # Legge il dispositivo effettivamente aperto. Il numero video può essere
    # riassegnato dal kernel durante una disconnessione o una riconnessione.
    numero = os.fstat(fd).st_rdev
    percorso = Path(f"/sys/dev/char/{os.major(numero)}:{os.minor(numero)}").resolve(strict=True)
    usb = next((p for p in percorso.parents if (p / "idVendor").is_file()), None)
    if usb is None or identita(usb) != USB:
        raise Errore("Il nodo aperto non appartiene al Plustek 07b3:1a05.")
    revisione = (usb / "bcdDevice").read_text().strip().lower()
    dati = (usb / "descriptors").read_bytes()
    print(f"UVC · bcdDevice {revisione}", flush=True)
    for u, guid, mappa in estensioni(dati):
        print(f"UVC · unità {u} · GUID USB {guid.hex()} · controlli {mappa.hex()}", flush=True)
    unita = unita_luce(dati)
    if revisione != "8310":
        raise Errore(f"Revisione {revisione} diversa da 8310, luce non abilitata.")
    lunghezza = int.from_bytes(comando_luce(fd, unita, 0x85, bytes(2)), "little")
    print(f"UVC · EM27595 unità {unita} · selettore 2 · GET_LEN {lunghezza}", flush=True)
    if lunghezza != DIM_LUCE:
        raise Errore(f"Attesi {DIM_LUCE} byte per il controllo luce.")
    info = comando_luce(fd, unita, 0x86, bytes(1))[0]
    print(f"UVC · GET_INFO 0x{info:02x}", flush=True)
    if not info & 2 or info & 4:
        raise Errore("Il controllo UVC non consente l'accensione in questo stato.")
    return unita


@contextmanager
def luce_bianca(fd, unita):
    # Rimanda i segnali di terminazione alla fine del breve intervallo di luce.
    prima = signal.pthread_sigmask(signal.SIG_BLOCK,
                                   {signal.SIGINT, signal.SIGTERM, signal.SIGHUP, signal.SIGQUIT})
    try:
        try:
            comando_luce(fd, unita, 1, BIANCA_ON)
            yield
        finally:
            errori = []
            for spento in (BIANCA_OFF, IR_OFF):
                try:
                    comando_luce(fd, unita, 1, spento)
                except Errore as e:
                    errori.append(str(e))
            if errori:
                raise Errore("Spegnimento non confermato. Scollega il cavo USB. " + " / ".join(errori))
    finally:
        signal.pthread_sigmask(signal.SIG_SETMASK, prima)


def flusso_luce(nodo, configurazione):
    """Avvia MJPEG, attende il primo frame, poi chiede luce bianca per una sola raffica."""
    import fcntl
    with open(nodo, "r+b", buffering=0) as video:
        fd = video.fileno()
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise Errore("Una prova della luce è già in corso.") from None
        unita = verifica_luce(fd)
        comando = ["v4l2-ctl", "-d", nodo, configurazione, "--stream-mmap=3",
                   "--stream-count=18", "--stream-to=-"]
        parziale = False
        with subprocess.Popen(comando, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                              bufsize=0, env=dict(os.environ, LC_ALL="C")) as processo:
            try:
                if not select.select([processo.stdout], [], [], 5)[0]:
                    raise Errore("Flusso MJPG assente. Chiudi le app che usano lo scanner.")
                inizio = processo.stdout.read(1)
                if not inizio:
                    raise Errore("Lo scanner ha chiuso il flusso prima del primo fotogramma.")
                print("UVC · flusso avviato, richiedo luce bianca.", flush=True)
                with luce_bianca(fd, unita):
                    try:
                        dati, _ = processo.communicate(timeout=4)
                    except subprocess.TimeoutExpired as e:
                        parziale = True
                        dati = e.output or b""
            finally:
                if processo.poll() is None:
                    processo.kill()
        if parziale:
            print("UVC · tempo di cattura scaduto, verifico i fotogrammi completi.", flush=True)
        elif processo.returncode:
            raise Errore(f"Errore del flusso v4l2-ctl (codice {processo.returncode}).")
        print("UVC · richieste luce e spegnimento accettate dal driver.", flush=True)
        return inizio + dati


def acquisisci(nodi, prova=False, luce=False):
    modi, errori = [], []
    for nodo in nodi:
        try:
            elenco = v4l(nodo, "--list-formats-ext").decode("utf-8", "replace")
            modi.extend((nodo, *modo) for modo in formati(elenco))
        except Errore as e:
            errori.append(str(e))
    if not modi:
        raise Errore("\n".join(errori) or "Nessun formato video utilizzabile. Esegui nyxcrop --diagnosi.")

    # A parità di risoluzione si preferisce MJPEG per limitare il traffico USB.
    modi.sort(key=lambda m: (m[1] in ("GREY", "Y16 "), -m[2]*m[3], FORMATO.index(m[1])))
    tentativi = []
    for modo in modi:
        if modo[:2] not in [m[:2] for m in tentativi]:
            tentativi.append(modo)
    tentativi.extend(m for m in modi if m not in tentativi)
    tentativi.sort(key=lambda m: m[1] in ("GREY", "Y16 "))
    if luce:
        tentativi = [m for m in tentativi if m[1:] == ("MJPG", 2592, 1944)]
        if len(tentativi) != 1:
            raise Errore("Per --luce serve un solo Plustek con modalità MJPG 2592×1944.")
    for nodo, fmt, w, h in tentativi[:4]:
        try:
            print(f"Acquisizione da {nodo} · {fmt} {w}×{h}", file=sys.stderr, flush=True)
            configurazione = f"--set-fmt-video=width={w},height={h},pixelformat={fmt}"
            if luce:
                dati = flusso_luce(nodo, configurazione)
            else:
                dati = v4l(nodo, configurazione, "--stream-mmap=3", "--stream-count=5",
                           "--stream-to=-", tempo=10, passo=int(w * h * conversione(fmt)[0]))
            migliore, punteggio = None, -1
            problema = "Nessun fotogramma decodificabile."
            livelli = []
            for indice, frame in enumerate(decodifica(dati, fmt, w, h)):
                mini = cv2.resize(frame, (512, 384), interpolation=cv2.INTER_AREA)
                grigio = cv2.cvtColor(mini, cv2.COLOR_BGR2GRAY)
                if prova:
                    livelli.append(round(float(np.percentile(grigio, 99.9))))
                if luce and indice == 0:
                    problema = "Mancano fotogrammi dopo la richiesta di accensione."
                    continue
                try:
                    verifica(grigio, luce=luce)
                except Errore as e:
                    problema = str(e)
                    continue
                nitidezza = cv2.Laplacian(grigio, cv2.CV_32F).var()
                luminosita = np.percentile(grigio, 90)
                voto = nitidezza**0.5 * min(luminosita / 180, 1)
                if voto >= punteggio:
                    migliore, punteggio = frame, voto
            if prova:
                print(f"V4L2 {fmt} {w}×{h} · luminosità P99,9 per fotogramma (0–255): {livelli}",
                      flush=True)
            if migliore is not None:
                return migliore
            raise Errore(problema)
        except (Errore, cv2.error, ValueError) as e:
            errori.append(str(e))
    raise Errore("\n".join(dict.fromkeys(errori)) + "\nEsegui nyxcrop --diagnosi per i dettagli.")


def scansiona(backend="auto", prova=False, luce=False):
    if luce:
        return acquisisci(dispositivi(), prova=prova, luce=True)
    if backend != "v4l2":
        try:
            nomi = elenca_sane()
        except Errore as e:
            if backend == "sane":
                raise
            print(e, file=sys.stderr)
            nomi = []
        if len(nomi) > 1:
            raise Errore("SANE segnala più Plustek compatibili. Lascia collegato un solo X-Mini 2000.")
        if nomi:
            print("Acquisizione tramite il driver SANE del Plustek.", file=sys.stderr, flush=True)
            # Evita una seconda acquisizione se il driver ha già attivato il dispositivo.
            return acquisisci_sane(nomi[0])
        if backend == "sane":
            raise Errore("SANE non rileva il J1204. Esegui nyxcrop --verifica-sdk.")
        print("Driver SANE per J1204 non rilevato. Provo V4L2.", file=sys.stderr)
    return acquisisci(dispositivi(), prova=prova)


def descrittori_usb():
    """Mostra soltanto classi USB ed estensioni UVC, senza seriali o altri dispositivi."""
    try:
        p = subprocess.run(["lsusb", "-v", "-d", ":".join(USB)], capture_output=True,
                           timeout=6, env=dict(os.environ, LC_ALL="C"))
    except (OSError, subprocess.TimeoutExpired):
        return
    testo = p.stdout.decode("utf-8", "replace")
    classi = sorted(set(re.findall(r"^\s*bInterfaceClass\s+(\d+)", testo, re.M)))
    if classi:
        print("Classi interfacce USB:", ", ".join(classi))
    for riga in testo.splitlines():
        campo = re.match(r"\s*(bcdDevice|bUnitID|guidExtensionCode|bNumControls|bControlSize|"
                         r"bmControls(?:\(\s*\d+\))?|baSourceID\(\s*\d+\))\s+([\da-fA-Fx.{}-]+)", riga)
        if campo:
            print("USB", campo[1], campo[2])


def diagnosi(nodi):
    print("Plustek SecureScan X-Mini 2000 · USB 07b3:1a05")
    for nodo in nodi:
        print(f"\n{nodo}")
        for opzione in ("--list-formats-ext", "--list-ctrls-menus"):
            try:
                testo = v4l(nodo, opzione).decode("utf-8", "replace").strip()
                print(testo)
                if opzione == "--list-ctrls-menus" and testo:
                    luce = re.findall(r"^\s*(\w*(?:flash|torch|led_mode|illuminat|lamp)\w*)\s+0x",
                                      testo, re.I | re.M)
                    print("Controlli luce V4L2:", ", ".join(luce) or "nessuno identificato")
            except Errore as e:
                print(e)


def contorno_documento(grigio):
    """Cerca un supporto rettangolare, anche se tocca il bordo del piano."""
    h, w = grigio.shape
    piano = h * w
    sfocata = cv2.GaussianBlur(grigio, (5, 5), 0)
    _, chiaro = cv2.threshold(sfocata, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    bordi = cv2.Canny(sfocata, 35, 105)
    nucleo = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (9, 9))
    migliore, record = None, 0
    for maschera in (chiaro, cv2.bitwise_not(chiaro), bordi):
        chiusa = cv2.morphologyEx(maschera, cv2.MORPH_CLOSE, nucleo)
        contorni = cv2.findContours(chiusa, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)[-2]
        for c in contorni:
            area = cv2.contourArea(c)
            if area < max(0.10 * piano, record):
                continue
            rett = cv2.minAreaRect(c)
            a, b = rett[1]
            if min(a, b) < 0.16 * min(h, w) or max(a, b) > 3.2 * min(a, b):
                continue
            # Il fondo può circondare completamente la tessera.
            if a * b >= 0.985 * piano or area < 0.76 * a * b:
                continue
            inviluppo = cv2.convexHull(c)
            poli = cv2.approxPolyDP(inviluppo, 0.018 * cv2.arcLength(inviluppo, True), True)
            if len(poli) == 4 and cv2.contourArea(poli) >= 0.89 * area:
                vertici = poli.reshape(4, 2).astype(np.float32)
            elif area > 0.87 * a * b:
                vertici = cv2.boxPoints(rett)
            else:
                continue
            migliore, record = vertici, area
    if migliore is not None:
        # Su una pagina piena, una foto o un riquadro di testo possono sembrare
        # il documento. Se il foglio prosegue con altri segni, conserva anche quelli.
        esterno = np.full_like(grigio, 255)
        poligono = np.rint(migliore).astype(np.int32)
        cv2.fillConvexPoly(esterno, poligono, 0)
        cv2.polylines(esterno, [poligono], True, 0, max(8, round(min(w, h) * 0.04)))
        if cv2.mean(grigio, mask=esterno)[0] > 125:
            if cv2.countNonZero(cv2.bitwise_and(esterno, bordi)) > 0.0007 * piano:
                return None
    return migliore


def raddrizza(foto, punti):
    # Ordine orario a partire dal vertice in alto a sinistra.
    dx, dy = (punti - punti.mean(axis=0)).T
    punti = punti[np.argsort(np.arctan2(dy, dx))]
    punti = np.roll(punti, -int(np.argmin(punti.sum(axis=1))), axis=0)
    lati = np.linalg.norm(punti - np.roll(punti, -1, axis=0), axis=1)
    w, h = (int(round(max(lati[i], lati[i+2]))) + 1 for i in (0, 1))
    margine = max(2, round(min(w, h) * 0.009))
    dst = np.float32([[0, 0], [w-1, 0], [w-1, h-1], [0, h-1]]) + margine
    matrice = cv2.getPerspectiveTransform(punti, dst)
    return cv2.warpPerspective(foto, matrice, (w+2*margine, h+2*margine),
                               flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)


def ritaglia(foto):
    """Rimuove il piano dello scanner o i margini vuoti di una pagina piena."""
    h, w = foto.shape[:2]
    scala = min(1.0, 1100 / max(w, h))
    mini = cv2.resize(foto, None, fx=scala, fy=scala, interpolation=cv2.INTER_AREA)
    grigio = cv2.cvtColor(mini, cv2.COLOR_BGR2GRAY)
    verifica(grigio)
    punti = contorno_documento(grigio)
    if punti is not None:
        return raddrizza(foto, punti / scala)

    # In assenza del bordo della carta, usa l'insieme dei dettagli locali.
    # Filtra i puntini isolati senza scartare firme, timbri o righe distanti.
    pulita = cv2.GaussianBlur(grigio, (3, 3), 0)
    dettagli = cv2.absdiff(pulita, cv2.GaussianBlur(pulita, (0, 0), 5))
    _, segni = cv2.threshold(dettagli, 16, 255, cv2.THRESH_BINARY)
    statistiche = cv2.connectedComponentsWithStats(segni, connectivity=8)[2][1:]
    validi = statistiche[statistiche[:, cv2.CC_STAT_AREA] >= 12]
    if not len(validi) or validi[:, 4].sum() < 0.00025 * grigio.size:
        raise Errore("Nessun contenuto riconoscibile. Controlla il documento e l'illuminazione.")
    x, y = validi[:, :2].min(axis=0)
    dx, dy = (validi[:, :2] + validi[:, 2:4]).max(axis=0)
    m = round(0.014 * min(h, w))
    return foto[max(0, int(y/scala)-m):min(h, int(dy/scala)+m+1),
                max(0, int(x/scala)-m):min(w, int(dx/scala)+m+1)]


def configurazione():
    base = os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config"
    return Path(base) / "nyxcrop" / "cartella"


PROFILO_LUCE = "j1204-8310-em27595"


def preferenza_luce():
    return configurazione().with_name("luce")


def luce_predefinita():
    try:
        return preferenza_luce().read_bytes().strip() == PROFILO_LUCE.encode("ascii")
    except FileNotFoundError:
        return False


def imposta_luce(attiva):
    file = preferenza_luce()
    if not attiva:
        try:
            file.unlink()
        except FileNotFoundError:
            pass
        print("Preferenza luce rimossa. Ripristinata la selezione automatica SANE/V4L2.")
        return
    file.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=file.parent, delete=False) as tmp:
        tmp.write((PROFILO_LUCE + "\n").encode("ascii"))
    try:
        os.replace(tmp.name, file)
    except OSError:
        Path(tmp.name).unlink()
        raise
    print("Luce bianca memorizzata. Da ora puoi usare NyxCrop dal menu o eseguire nyxcrop.")


def usa_luce(args):
    # Le opzioni esplicite permettono il confronto con un altro backend.
    return args.luce or args.attiva_luce or (args.backend == "auto" and luce_predefinita())


def destinazione(percorso=None):
    if percorso is None:
        try:
            percorso = configurazione().read_text(encoding="utf-8").rstrip("\r\n")
        except FileNotFoundError:
            # Al primo avvio conserva la preferenza di chi usava ScanDoc.
            vecchia = configurazione().parent.parent / "scandoc" / "cartella"
            try:
                percorso = vecchia.read_text(encoding="utf-8").rstrip("\r\n")
            except FileNotFoundError:
                return PREDEFINITA
    if not percorso.strip() or "\n" in percorso or "\r" in percorso:
        raise Errore("Percorso della cartella non valido.")
    return Path(percorso).expanduser().resolve()


def prepara(cartella):
    try:
        cartella.mkdir(parents=True, mode=0o700, exist_ok=True)
        if not os.access(cartella, os.W_OK | os.X_OK):
            raise PermissionError
    except OSError as e:
        raise Errore(f"Impossibile scrivere in {cartella}. Verifica i permessi o scegli "
                     f"un'altra cartella con nyxcrop --imposta-cartella PERCORSO. {e}") from e


def imposta(percorso):
    cartella = destinazione(percorso)
    prepara(cartella)
    conf = configurazione()
    conf.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=conf.parent, delete=False) as f:
        f.write((str(cartella) + "\n").encode("utf-8"))
    os.replace(f.name, conf)
    print(f"Cartella di scansione impostata su {cartella}")


def salva(foto, cartella, formato):
    param = [cv2.IMWRITE_JPEG_QUALITY, 96] if formato == "jpg" else [cv2.IMWRITE_PNG_COMPRESSION, 3]
    ok, dati = cv2.imencode("." + formato, foto, param)
    if not ok:
        raise Errore("Codifica dell'immagine non riuscita.")
    nome = datetime.now().strftime("Scansione_%Y-%m-%d_%H-%M-%S_%f")
    file = cartella / f"{nome}.{formato}"
    # Creazione esclusiva e permessi privati anche con una umask permissiva.
    fd = os.open(file, os.O_CREAT | os.O_EXCL | os.O_WRONLY | getattr(os, "O_BINARY", 0), 0o600)
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(dati)
            f.flush()
            os.fsync(f.fileno())
    except BaseException:
        file.unlink()
        raise
    return file


def argomenti():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--version", action="version", version=VERSIONE)
    gruppo = p.add_mutually_exclusive_group()
    gruppo.add_argument("--diagnosi", action="store_true", help="elenca formati e controlli senza acquisire")
    gruppo.add_argument("--verifica-sdk", action="store_true", help="controlla pacchetti e driver SANE Plustek")
    gruppo.add_argument("--installa-sdk", nargs="+", metavar="FILE.deb", help="installa i pacchetti Linux forniti da Plustek")
    gruppo.add_argument("--prova-luce", action="store_true", help="prova lo scanner senza salvare immagini")
    gruppo.add_argument("--attiva-luce", action="store_true", help="prova il LED senza salvare immagini e memorizza la modalità se riesce")
    gruppo.add_argument("--disattiva-luce", action="store_true", help="rimuovi la preferenza di illuminazione")
    p.add_argument("--luce", action="store_true", help="prova il LED bianco del J1204 con V4L2 (sperimentale)")
    p.add_argument("--simula", action="store_true", help="verifica l'installazione SDK senza modificare il sistema")
    p.add_argument("--backend", choices=["auto", "sane", "v4l2"], default="auto", help="interfaccia di acquisizione")
    gruppo.add_argument("--imposta-cartella", metavar="DIR", help="memorizza la destinazione per questo utente")
    gruppo.add_argument("--scegli-cartella", action="store_true", help="scegli la destinazione con una finestra")
    gruppo.add_argument("--da-file", metavar="FOTO", help="ritaglia una foto locale senza usare lo scanner")
    p.add_argument("-o", "--cartella", metavar="DIR", help=f"destinazione solo per questa scansione (predefinita {PREDEFINITA})")
    p.add_argument("--formato", choices=["png", "jpg"], default="png", help="formato di uscita (predefinito png)")
    p.add_argument("--ruota", type=int, choices=[0, 90, 180, 270], default=0, help="rotazione oraria in gradi")
    p.add_argument("--specchio", action="store_true", help="correggi un'immagine speculare in orizzontale")
    p.add_argument("--intero", action="store_true", help="salva tutto il piano senza ritagliare")
    p.add_argument("--gui", action="store_true", help="mostra avanzamento ed esito tramite Zenity")
    args = p.parse_args()
    if args.attiva_luce and args.backend == "sane":
        p.error("--attiva-luce richiede V4L2")
    if args.luce and (args.disattiva_luce or args.backend == "sane" or args.da_file or args.diagnosi or args.verifica_sdk
                      or args.installa_sdk or args.scegli_cartella or args.imposta_cartella):
        p.error("--luce richiede una scansione V4L2 o --prova-luce")
    if args.simula and not args.installa_sdk:
        p.error("--simula richiede --installa-sdk FILE.deb")
    if args.installa_sdk and args.gui:
        p.error("Per installare il driver usa il terminale senza --gui.")
    return args


def esegui(args):
    cartella = destinazione(args.cartella)
    prepara(cartella)
    if args.da_file is not None:
        foto = cv2.imread(args.da_file, cv2.IMREAD_COLOR)
        if foto is None:
            raise Errore(f"Impossibile leggere {args.da_file}")
    else:
        foto = scansiona(args.backend, luce=usa_luce(args))
    if not args.intero:
        foto = ritaglia(foto)
    if args.specchio:
        foto = cv2.flip(foto, 1)
    if args.ruota:
        foto = np.rot90(foto, -(args.ruota // 90)).copy()
    return salva(foto, cartella, args.formato)


def testo_finestra(messaggio, titolo=None):
    """Zenity interpreta prima gli escape con backslash, poi il markup Pango."""
    testo = escape(str(messaggio), quote=False).replace("\\", "&#92;")
    if titolo:
        testo = f"<b>{escape(titolo, quote=False)}</b>\n{testo}"
    return f"--text={testo}\n\n<small>{FIRMA}</small>"


def main():
    try:
        return avvia()
    finally:
        # Anche in un log combinato la firma segue l'ultima riga di output.
        # stdout resta utilizzabile per leggere il percorso o la versione.
        sys.stdout.flush()
        print(FIRMA, file=sys.stderr)


def avvia():
    args = argomenti()
    grafica = args.gui or args.scegli_cartella
    if grafica and not shutil.which("zenity"):
        sys.exit("Per la finestra grafica esegui sudo apt install zenity")
    dialogo = ["zenity", "--title=NyxCrop"]
    try:
        if args.installa_sdk:
            installa_sdk(args.installa_sdk, args.simula)
            return 0
        if args.disattiva_luce:
            imposta_luce(False)
            return 0
        if args.diagnosi or args.verifica_sdk or args.prova_luce or args.attiva_luce:
            print(f"{VERSIONE} · Python {sys.version.split()[0]} · OpenCV {cv2.__version__}")
        if args.verifica_sdk:
            return 0 if verifica_sdk() else 1
        if args.prova_luce or args.attiva_luce:
            foto = scansiona(args.backend, prova=True, luce=usa_luce(args))
            grigio = cv2.cvtColor(foto, cv2.COLOR_BGR2GRAY)
            print(f"Immagine utilizzabile {foto.shape[1]}×{foto.shape[0]} · "
                  f"P99,9 {np.percentile(grigio, 99.9):.0f}/255. Nessun file immagine salvato.")
            if args.attiva_luce:
                imposta_luce(True)
            return 0
        if args.diagnosi:
            print(f"Destinazione: {destinazione(args.cartella)}", flush=True)
            print("Avvio dal menu:", "luce bianca J1204" if luce_predefinita() else "automatico SANE/V4L2")
            sano = verifica_sdk()
            descrittori_usb()
            try:
                diagnosi(dispositivi())
            except Errore as e:
                if not sano:
                    raise
                print(f"V4L2 non disponibile: {e}")
            return 0
        if args.imposta_cartella is not None:
            imposta(args.imposta_cartella)
            return 0
        if args.scegli_cartella:
            scelta = subprocess.run(dialogo + ["--file-selection", "--directory"],
                                    stdout=subprocess.PIPE, text=True)
            if scelta.returncode == 0:
                imposta(scelta.stdout.rstrip("\n"))
            return 0
        attesa = None
        if grafica:
            attesa = subprocess.Popen(dialogo + ["--progress", "--pulsate", "--auto-close",
                                      "--no-cancel", testo_finestra("Acquisizione del documento in corso…")],
                                      stdin=subprocess.PIPE)
        try:
            file = esegui(args)
        finally:
            if attesa is not None:
                attesa.communicate(b"100\n")
        print(SALVATO, file=sys.stderr)
        print(file, flush=True)
        if grafica:
            subprocess.run(dialogo + ["--info", "--width=480",
                                      testo_finestra(file, SALVATO)])
        return 0
    except (Errore, OSError, cv2.error, ValueError, EOFError, subprocess.SubprocessError) as e:
        print(f"NyxCrop — {e}", file=sys.stderr)
        if grafica:
            subprocess.run(dialogo + ["--error", "--width=480", testo_finestra(e)])
        return 1


if __name__ == "__main__":
    sys.exit(main())
