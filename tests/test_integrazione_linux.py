"""Prova il processo video e il ritaglio su Linux, senza accedere a un dispositivo USB."""
import contextlib
import io
from pathlib import Path
import stat
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import cv2
import numpy as np

import nyxcrop as app
from test_ritaglio import tessera


# Il processo figlio scrive nella vera pipe. Il secondo fotogramma arriva
# solo dopo il segnale di accensione del processo che esegue NyxCrop.
VIDEO = """
import sys
import time
from pathlib import Path

root = Path(__file__).parent
if "--list-formats-ext" in sys.argv:
    print("[0]: 'MJPG'")
    print("  Size: Discrete 2592x1944")
    sys.exit(0)

assert "--stream-to=-" in sys.argv
assert "--set-fmt-video=width=2592,height=1944,pixelformat=MJPG" in sys.argv
sys.stdout.buffer.write((root / "nero.jpg").read_bytes())
sys.stdout.buffer.flush()
for _ in range(300):
    if (root / "accesa").exists():
        break
    time.sleep(0.01)
else:
    sys.exit(2)
sys.stdout.buffer.write((root / "dopo.jpg").read_bytes())
"""


@unittest.skipUnless(sys.platform.startswith("linux"), "Pipe video e segnali di Linux")
class IntegrazioneLinux(unittest.TestCase):
    def prova(self, buio=False, solo_misura=False):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            nodo = root / "video2"
            nodo.touch()
            figlio = root / "video.py"
            figlio.write_text(VIDEO)
            destinazione = root / "output"
            nero = np.zeros((1944, 2592, 3), np.uint8)
            carta = cv2.resize(tessera(760, 480, 210, 170, 6)[0], (2592, 1944))
            self.assertTrue(cv2.imwrite(str(root / "nero.jpg"), nero))
            self.assertTrue(cv2.imwrite(str(root / "dopo.jpg"), nero if buio else carta))
            originale = subprocess.Popen
            richieste = []

            def avvia(argv, **kwargs):
                self.assertEqual(argv[:3], ["v4l2-ctl", "-d", str(nodo)])
                # Il simulatore usa solo la libreria standard. L'avvio isolato evita
                # di importare pacchetti o di consultare mount lenti da PYTHONPATH.
                return originale([sys.executable, "-I", "-S", str(figlio), *argv[1:]], **kwargs)

            def scrivi(fd, unita, codice, dati):
                self.assertEqual((unita, codice), (7, 1))
                richieste.append(dati)
                if dati == app.BIANCA_ON:
                    (root / "accesa").touch()
                elif dati == app.BIANCA_OFF:
                    (root / "accesa").unlink()

            log = io.StringIO()
            args = ["nyxcrop", "--luce", "-o", str(destinazione)]
            if solo_misura:
                args.append("--prova-luce")
            with patch.object(app, "dispositivi", return_value=[str(nodo)]), \
                    patch.object(app, "verifica_luce", return_value=7), \
                    patch.object(app, "comando_luce", side_effect=scrivi), \
                    patch.object(subprocess, "Popen", side_effect=avvia), \
                    patch.object(sys, "argv", args), contextlib.redirect_stderr(log), \
                    contextlib.redirect_stdout(log):
                esito = app.main()
            self.assertEqual(richieste, [app.BIANCA_ON, app.BIANCA_OFF, app.IR_OFF], log.getvalue())
            self.assertFalse((root / "accesa").exists())
            self.assertEqual(esito, int(buio), log.getvalue())
            file = list(destinazione.glob("*"))
            if solo_misura or buio:
                self.assertEqual(file, [])
                self.assertIn("troppo buia" if buio else "Immagine utilizzabile", log.getvalue())
                return
            self.assertEqual(len(file), 1)
            self.assertEqual(file[0].suffix, ".png")
            self.assertEqual(stat.S_IMODE(file[0].stat().st_mode), 0o600)
            h, w = cv2.imread(str(file[0])).shape[:2]
            self.assertTrue(1550 < w < 1850 and 950 < h < 1250, (w, h))

    def test_scansione_con_ritaglio(self):
        self.prova()

    def test_prova_senza_file(self):
        self.prova(solo_misura=True)

    def test_buio_senza_file(self):
        self.prova(buio=True)
