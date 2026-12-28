import contextlib
import io
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import numpy as np

import nyxcrop as app


class Driver(unittest.TestCase):
    def test_sane_ha_la_precedenza(self):
        with patch.object(app, "elenca_sane", return_value=["esempio:0"]), \
             patch.object(app, "acquisisci_sane", return_value="pagina") as scan, \
             patch.object(app, "dispositivi") as webcam:
            self.assertEqual(app.scansiona(), "pagina")
            scan.assert_called_once_with("esempio:0")
            webcam.assert_not_called()

    def test_usb_con_nome_generico(self):
        righe = (b"esempio:libusb:001:011\tPlustek\tUSB scanner\n"
                 b"esempio:libusb:001:012\tPlustek\tJ1204\n"
                 b"v4l:/dev/video0\tLogitech\tWebcam\n")
        with patch.object(app, "indirizzi_usb", return_value={(1, 11)}), \
             patch.object(subprocess, "run", return_value=subprocess.CompletedProcess([], 0, righe)):
            self.assertEqual(app.elenca_sane(), ["esempio:libusb:001:011"])

    def test_nessun_altro_scanner(self):
        with patch.object(app, "elenca_sane", return_value=[]), \
             patch.object(app, "dispositivi", return_value=["/dev/video2"]) as uvc, \
             patch.object(app, "acquisisci", return_value="uvc"):
            with self.assertRaises(app.Errore):
                app.scansiona("sane")
            uvc.assert_not_called()
            self.assertEqual(app.scansiona(), "uvc")
            uvc.assert_called_once()

    def test_prova_senza_file(self):
        with patch.object(sys, "argv", ["nyxcrop", "--prova-luce"]), \
             patch.object(app, "scansiona", return_value=np.full((50, 50, 3), 110, np.uint8)), \
             patch.object(app, "salva") as salva:
            self.assertEqual(app.main(), 0)
            salva.assert_not_called()

    def test_due_scanner(self):
        with patch.object(app, "elenca_sane", return_value=["uno", "due"]), \
             patch.object(app, "acquisisci_sane") as scan:
            with self.assertRaises(app.Errore):
                app.scansiona()
            scan.assert_not_called()

    def test_un_pacchetto_non_prova_che_il_driver_funziona(self):
        with patch.object(app, "pacchetti_plustek", return_value=["plustek-prova 1"]), \
             patch.object(app, "elenca_sane", return_value=[]), \
             contextlib.redirect_stdout(io.StringIO()):
            self.assertFalse(app.verifica_sdk())

    def test_dpkg_filtra_pacchetti(self):
        righe = (b"installed\tplustek-prova\t1.1\tEsempio\n"
                 b"installed\taltro\t1.0\tAltro\n"
                 b"config-files\tplustek-rimosso\t1.0\tEsempio\n")
        with patch.object(subprocess, "run", return_value=subprocess.CompletedProcess([], 0, righe)):
            self.assertEqual(app.pacchetti_plustek(), ["plustek-prova 1.1"])


class Installazione(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.p = Path(tmp.name, "pacchetto di prova.deb").resolve()
        self.p.touch()

    def test_archivio_errato(self):
        for dati in (b"Package: plustek-demo\nArchitecture: arm64\nVersion: 1.0\n",
                     b"Package: altro\nArchitecture: all\nVersion: 1.0\n",
                     b"Package: nyxcrop\nArchitecture: all\nVersion: 1.0\nDescription: Plustek\n"):
            with patch.object(subprocess, "run", return_value=subprocess.CompletedProcess([], 0, dati)):
                with self.assertRaises(app.Errore):
                    app.leggi_pacchetto(self.p, "amd64")

    def test_installazione_con_dipendenze(self):
        for simula, risposta, atteso in ((True, "", 1), (False, "n", 1), (False, "s", 2)):
            with self.subTest(simula=simula, risposta=risposta), \
                 patch.object(subprocess, "check_output", return_value="amd64"), \
                 patch.object(app, "leggi_pacchetto", return_value=("plustek-prova", "1.0")), \
                 patch("builtins.input", return_value=risposta), \
                 patch.object(app.os, "geteuid", create=True, return_value=1000), \
                 patch.object(app, "verifica_sdk") as verifica, \
                 patch.object(subprocess, "run", return_value=subprocess.CompletedProcess([], 0)) as run:
                if risposta == "n":
                    with self.assertRaises(app.Errore):
                        app.installa_sdk([self.p])
                else:
                    app.installa_sdk([self.p], simula)
                self.assertEqual(run.call_count, atteso)
                self.assertEqual(verifica.called, atteso == 2)
                self.assertIn("--simulate", run.call_args_list[0][0][0])
                if atteso == 2:
                    self.assertEqual(run.call_args[0][0], [
                        "/usr/bin/sudo", "--", "/usr/bin/apt-get", "--no-remove", "install", str(self.p)])

    def test_simulazione_fallita_blocca_installazione(self):
        with patch.object(subprocess, "check_output", return_value="amd64"), \
             patch.object(app, "leggi_pacchetto", return_value=("plustek-prova", "1.0")), \
             patch.object(subprocess, "run", return_value=subprocess.CompletedProcess([], 1)) as run:
            with self.assertRaises(app.Errore):
                app.installa_sdk([self.p])
            self.assertEqual(run.call_count, 1)
