import contextlib
import io
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import cv2
import numpy as np

import nyxcrop as s
from test_ritaglio import tessera

FORMATS = b"""ioctl: VIDIOC_ENUM_FMT
    Type: Video Capture

    [0]: 'YUYV' (YUYV 4:2:2)
        Size: Discrete 640x480
            Interval: Discrete 0.033s (30.000 fps)
    [1]: 'MJPG' (Motion-JPEG, compressed)
        Size: Discrete 640x480
        Size: Discrete 1200x900
"""

def frame():
    return tessera(760, 480, 210, 170, 6)[0]


class Acquisizione(unittest.TestCase):
    def test_formati(self):
        self.assertEqual(list(s.formati(FORMATS.decode())),
                         [("YUYV", 640, 480), ("MJPG", 640, 480), ("MJPG", 1200, 900)])
        self.assertEqual(list(s.formati("[0]: 'UVCH' (UVC Header Metadata)\n")), [])

    def test_plustek(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for idx, vendor, product in [(0,"0000","1111"), (1,"07b3","0002"), (12,*s.USB), (2,*s.USB)]:
                d = root / str(idx)
                (d / "int" / ("video%d" % idx)).mkdir(parents=True)
                (d/"idVendor").write_text(vendor+"\n")
                (d/"idProduct").write_text(product+"\n")
            nodes = list(root.glob("*/int/video*"))
            with patch.object(Path,"glob",return_value=nodes):
                self.assertEqual(s.dispositivi(),["/dev/video2","/dev/video12"])

    def test_mjpeg(self):
        foto = frame()
        compresso = lambda img: cv2.imencode(".jpg", img)[1].tobytes()
        primi = compresso(np.zeros_like(foto)) + compresso(cv2.GaussianBlur(foto, (19,19), 4))
        flusso = primi + compresso(foto) + b"manca un altro frame\xff\xd8"
        def simula(comando, **kwargs):
            if "--list-formats-ext" in comando:
                res = FORMATS if comando[2] == "/dev/video8" else b"Type: Metadata Capture\n"
            else:
                self.assertIn("--set-fmt-video=width=1200,height=900,pixelformat=MJPG", comando)
                self.assertIn("--stream-to=-", comando)
                self.assertEqual(comando[2],"/dev/video8")
                res = flusso
            return subprocess.CompletedProcess(comando, 0, stdout=res, stderr=b"")
        with patch.object(subprocess,"run",side_effect=simula):
            result = s.acquisisci(["/dev/video8","/dev/video9"])
        self.assertLess(float(cv2.absdiff(result,foto).mean()),3)

    def test_senza_luce(self):
        nero_yuyv = bytes([16,128,16,128]) * (640*480//2)
        with patch.object(s,"v4l",side_effect=[FORMATS.split(b"[1]")[0], nero_yuyv]):
            with self.assertRaisesRegex(s.Errore, "buia"):
                s.acquisisci(["/dev/video3"])

    def test_timeout_parziale(self):
        intero = b"1234567890"
        with patch.object(subprocess,"run",side_effect=subprocess.TimeoutExpired("v4l2-ctl",10,output=intero+b"123")):
            self.assertEqual(s.v4l("/dev/video2","--stream-to=-",passo=10),intero)

    def test_nessun_byte_in_chiaro(self):
        esito = subprocess.CompletedProcess("v4l2-ctl",1,stdout=b"DATI_PERSONALI",stderr=b"")
        with patch.object(subprocess,"run",return_value=esito), patch.object(os,"access",return_value=True):
            with self.assertRaises(s.Errore) as errore:
                s.v4l("/dev/video2","--stream-to=-")
            self.assertNotIn("DATI_PERSONALI",str(errore.exception))

    def test_raw(self):
        gray = np.full((300, 400), 220, np.uint8)
        packed = np.dstack((gray, np.full_like(gray, 128)))
        rgb = next(s.decodifica(packed.tobytes(),"YUYV",400,300))
        self.assertGreater(rgb.mean(),225)
        for fmt in s.FORMATO[2:]:
            with self.subTest(fmt=fmt):
                images = list(s.decodifica(bytes(16*12*6), fmt, 16, 12))
                self.assertGreater(len(images),0)
                self.assertEqual(images[0].shape,(12,16,3))

    def test_ripiego(self):
        with patch.object(s,"v4l",side_effect=[FORMATS, s.Errore("MJPG non disponibile"),
                     np.tile([60,128,240,128],640*480//2).astype("uint8").tobytes()]):
            self.assertEqual(s.acquisisci(["/dev/video10"]).shape, (480,640,3))

    def test_diagnosi(self):
        with patch.object(s,"v4l",return_value=FORMATS) as v, contextlib.redirect_stdout(io.StringIO()):
            s.diagnosi(["/dev/video8"])
            for chiamata in v.call_args_list:
                self.assertNotIn("--stream-to=-", chiamata.args)


class File(unittest.TestCase):
    def test_precedenza_cartelle(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, {"XDG_CONFIG_HOME": tmp}):
            root = Path(tmp).resolve()
            self.assertEqual(s.destinazione(), Path("/tmp"))
            vecchia = root / "scandoc" / "cartella"
            vecchia.parent.mkdir()
            vecchia.write_text(str(root / "vecchia") + "\n", encoding="utf-8")
            self.assertEqual(s.destinazione(), root / "vecchia")
            s.imposta(str(root / "nuova"))
            self.assertEqual(s.destinazione(str(root / "singola")), root / "singola")
            self.assertEqual(s.destinazione(), root / "nuova")

    @patch.object(s, "descrittori_usb", return_value=None)
    @patch.object(s, "verifica_sdk", return_value=False)
    def test_diagnosi_senza_usb(self, sdk, usb):
        out = io.StringIO()
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, {"XDG_CONFIG_HOME": tmp}):
            with patch.object(sys, "argv", ["nyxcrop", "--diagnosi"]), \
                 patch.object(s, "dispositivi", side_effect=s.Errore("Scollegato")), \
                 contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(s.main(), 1)
            self.assertIn(s.VERSIONE, out.getvalue())
            self.assertIn("Destinazione: " + str(Path("/tmp")), out.getvalue())

    @unittest.skipUnless(sys.platform.startswith("linux"), "Destinazione Linux")
    def test_salvataggio_in_tmp(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, {"XDG_CONFIG_HOME": tmp}):
            foto = Path(tmp) / "prova.png"
            self.assertTrue(cv2.imwrite(str(foto), frame()))
            with patch.object(sys, "argv", ["nyxcrop", "--da-file", str(foto)]):
                file = s.esegui(s.argomenti())
            self.addCleanup(file.unlink)
            self.assertEqual(file.parent, Path("/tmp"))
            self.assertEqual(file.stat().st_mode & 0o777, 0o600)
            self.assertIsNotNone(cv2.imread(str(file)))

    def test_configurazione(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, {"XDG_CONFIG_HOME": tmp}):
            out = Path(tmp, "destinazione con spazi")
            self.assertEqual(s.destinazione(), Path("/tmp"))
            s.imposta(str(out))
            self.assertEqual(s.destinazione(), out.resolve())
            self.assertTrue(out.is_dir())
            src = Path(tmp, "prova.png")
            cv2.imwrite(str(src), frame())
            originale = src.read_bytes()
            for altri in ([],[],["--cartella",tmp,"--formato","jpg","--specchio","--ruota","90"]):
                with patch.object(sys, "argv", ["nyxcrop","--da-file",str(src)] + altri):
                    self.assertEqual(s.main(),0)
            self.assertEqual(originale, src.read_bytes())
            self.assertEqual(len(list(out.glob("*.png"))), 2)
            nome = list(out.glob("*.png"))[0]
            if os.name == "posix" and not str(nome).startswith("/mnt/"):
                self.assertEqual(nome.stat().st_mode & 0o777, 0o600)
            foto = cv2.imread(str(nome))
            self.assertGreater(foto.shape[1],740)
            self.assertLess(foto.shape[1],810)
            self.assertEqual(cv2.imread(str(next(Path(tmp).glob("*.jpg")))).shape[:2],foto.shape[1::-1])
            self.assertEqual(s.destinazione(), out.resolve())
            cv2.imwrite(str(src), np.zeros_like(frame()))
            with patch.object(sys, "argv", ["nyxcrop","--da-file",str(src)]):
                self.assertEqual(s.main(),1)
            self.assertEqual(len(list(out.glob("*.png"))), 2)


if __name__ == "__main__":
    unittest.main()
