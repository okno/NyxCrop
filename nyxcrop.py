#!/usr/bin/python3
"""NyxCrop per Plustek SecureScan X-Mini 2000. Un avvio, una scansione."""

import argparse
import os
import re
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime
from pathlib import Path

try:
    import cv2
    import numpy as np
except ImportError as exc:
    sys.exit(f"{exc}\nInstalla i pacchetti con sudo apt install python3-opencv python3-numpy v4l-utils")


VERSIONE = "NyxCrop 1.0.1"
USB = ("07b3", "1a05")
PREDEFINITA = Path("/tmp")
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


def verifica(grigio):
    minimo, massimo = np.percentile(grigio, (0.1, 99.9))
    if massimo < 48:
        raise Errore("Immagine troppo buia. Verifica la posizione del documento e i LED. "
                     "Per accendere la luce potrebbe servire l'SDK Linux di Plustek.")
    if massimo - minimo < 22:
        raise Errore("Immagine uniforme o vuota. Posiziona il documento sul vetro e riprova.")


def acquisisci(nodi):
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
    for nodo, fmt, w, h in tentativi[:4]:
        try:
            print(f"Acquisizione da {nodo} · {fmt} {w}×{h}", file=sys.stderr, flush=True)
            dati = v4l(nodo, f"--set-fmt-video=width={w},height={h},pixelformat={fmt}",
                       "--stream-mmap=3", "--stream-count=5", "--stream-to=-",
                       tempo=10, passo=int(w * h * conversione(fmt)[0]))
            migliore, punteggio = None, -1
            problema = "Nessun fotogramma decodificabile."
            for frame in decodifica(dati, fmt, w, h):
                mini = cv2.resize(frame, (512, 384), interpolation=cv2.INTER_AREA)
                grigio = cv2.cvtColor(mini, cv2.COLOR_BGR2GRAY)
                try:
                    verifica(grigio)
                except Errore as e:
                    problema = str(e)
                    continue
                nitidezza = cv2.Laplacian(grigio, cv2.CV_32F).var()
                luce = np.percentile(grigio, 90)
                voto = nitidezza**0.5 * min(luce / 180, 1)
                if voto >= punteggio:
                    migliore, punteggio = frame, voto
            if migliore is not None:
                return migliore
            raise Errore(problema)
        except (Errore, cv2.error, ValueError) as e:
            errori.append(str(e))
    raise Errore("\n".join(dict.fromkeys(errori)) + "\nEsegui nyxcrop --diagnosi per i dettagli.")


def diagnosi(nodi):
    print("Plustek SecureScan X-Mini 2000 · USB 07b3:1a05")
    for nodo in nodi:
        print(f"\n{nodo}")
        for opzione in ("--list-formats-ext", "--list-ctrls-menus"):
            try:
                print(v4l(nodo, opzione).decode("utf-8", "replace").strip())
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
    gruppo.add_argument("--imposta-cartella", metavar="DIR", help="memorizza la destinazione per questo utente")
    gruppo.add_argument("--scegli-cartella", action="store_true", help="scegli la destinazione con una finestra")
    gruppo.add_argument("--da-file", metavar="FOTO", help="ritaglia una foto locale senza usare lo scanner")
    p.add_argument("-o", "--cartella", metavar="DIR", help=f"destinazione solo per questa scansione (predefinita {PREDEFINITA})")
    p.add_argument("--formato", choices=["png", "jpg"], default="png", help="formato di uscita (predefinito png)")
    p.add_argument("--ruota", type=int, choices=[0, 90, 180, 270], default=0, help="rotazione oraria in gradi")
    p.add_argument("--specchio", action="store_true", help="correggi un'immagine speculare in orizzontale")
    p.add_argument("--intero", action="store_true", help="salva tutto il piano senza ritagliare")
    p.add_argument("--gui", action="store_true", help="mostra avanzamento ed esito tramite Zenity")
    return p.parse_args()


def esegui(args):
    cartella = destinazione(args.cartella)
    prepara(cartella)
    if args.da_file is not None:
        foto = cv2.imread(args.da_file, cv2.IMREAD_COLOR)
        if foto is None:
            raise Errore(f"Impossibile leggere {args.da_file}")
    else:
        foto = acquisisci(dispositivi())
    if not args.intero:
        foto = ritaglia(foto)
    if args.specchio:
        foto = cv2.flip(foto, 1)
    if args.ruota:
        foto = np.rot90(foto, -(args.ruota // 90)).copy()
    return salva(foto, cartella, args.formato)


def main():
    args = argomenti()
    grafica = args.gui or args.scegli_cartella
    if grafica and not shutil.which("zenity"):
        sys.exit("Per la finestra grafica esegui sudo apt install zenity")
    dialogo = ["zenity", "--title=NyxCrop"]
    try:
        if args.diagnosi:
            print(f"{VERSIONE} · Python {sys.version.split()[0]} · OpenCV {cv2.__version__}")
            print(f"Destinazione: {destinazione(args.cartella)}", flush=True)
            diagnosi(dispositivi())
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
                                      "--no-cancel", "--text=Acquisizione del documento in corso…"],
                                      stdin=subprocess.PIPE)
        try:
            file = esegui(args)
        finally:
            if attesa is not None:
                attesa.communicate(b"100\n")
        print(file)
        if grafica:
            subprocess.run(dialogo + ["--info", "--no-markup", "--width=420",
                                      f"--text=Scansione salvata in\n{file}"])
        return 0
    except (Errore, OSError, cv2.error, ValueError) as e:
        print(f"NyxCrop — {e}", file=sys.stderr)
        if grafica:
            subprocess.run(dialogo + ["--error", "--no-markup", "--width=440", f"--text={e}"])
        return 1


if __name__ == "__main__":
    sys.exit(main())
