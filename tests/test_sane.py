"""Prove SANE con scanner e fotogrammi simulati in memoria."""
import subprocess
import unittest
from unittest.mock import patch

import cv2
import numpy as np

import nyxcrop as s


NOME = "securescan:libusb:001:011"
ALTRO = "securescan:libusb:001:012"


def png(foto):
    return cv2.imencode(".png", foto)[1].tobytes()


@patch.object(s, "indirizzi_usb", return_value=set())
class ScansioneSane(unittest.TestCase):
    def test_solo_modelli_compatibili_locali_senza_duplicati(self, _):
        elenco = (
            f"{NOME}\tPlustek\tSecureScan X-Mini 2000\n"
            "v4l:/dev/video2\tPlustek\tUSB2.0 Scanner(J1204)\n"
            "net:server:scanner\tPlustek\tSecureScan X-Mini 2000\n"
            "airscan:e0:ufficio\tPlustek\tSecureScan X-Mini 2000\n"
            "test:0\tPlustek\tJ1204\n"
            "scanner:1\tPlustek\tSecureScan X100\n"
            "scanner:2\tAltro produttore\tJ1204\n"
            f"{ALTRO}\tPlustek\tJ1204\n"
            f"{NOME}\tPlustek\tSecureScan X-Mini 2000\n"
        )

        def descrivi(cmd, **opzioni):
            self.assertIn("%d\t%v\t%m%n", cmd)
            testo = opzioni.get("text") or opzioni.get("encoding")
            return subprocess.CompletedProcess(cmd, 0, elenco if testo else elenco.encode(),
                                               "" if testo else b"")

        with patch("subprocess.run", side_effect=descrivi):
            self.assertCountEqual(s.elenca_sane(), [NOME, ALTRO])

    def test_png_dal_dispositivo_selezionato(self, _):
        foto = np.full((480, 640, 3), (210, 230, 245), dtype=np.uint8)
        foto[80:240, 100:400] = (75, 35, 10)
        risposta = subprocess.CompletedProcess([], 0, png(foto), b"")
        with patch("subprocess.run", return_value=risposta) as esegui:
            immagine = s.acquisisci_sane(NOME)
        cmd = esegui.call_args[0][0]
        self.assertEqual(str(cmd[0]).split("/")[-1], "scanimage")
        self.assertIn("--format=png", cmd)
        self.assertTrue(f"--device-name={NOME}" in cmd or
                        any(arg in ("-d", "--device-name") and nome == NOME
                            for arg, nome in zip(cmd, cmd[1:])))
        np.testing.assert_array_equal(immagine, foto)

    def test_immagine_nera_o_assente(self, _):
        nero = png(np.zeros((480, 640, 3), dtype=np.uint8))
        for dati in (nero, b""):
            with self.subTest(byte=len(dati)):
                risposta = subprocess.CompletedProcess([], 0, dati, b"")
                with patch("subprocess.run", return_value=risposta):
                    with self.assertRaises(s.Errore):
                        s.acquisisci_sane(NOME)

    def test_errore_senza_dati_del_documento(self, _):
        risposta = subprocess.CompletedProcess([], 1, b"\xffDATI_DEL_DOCUMENTO", b"Device busy")
        with patch("subprocess.run", return_value=risposta):
            with self.assertRaises(s.Errore) as errore:
                s.acquisisci_sane(NOME)
        self.assertNotIn("DATI_DEL_DOCUMENTO", str(errore.exception))

    def test_timeout(self, _):
        timeout = subprocess.TimeoutExpired("scanimage", 30, output=b"DATI_PARZIALI")
        with patch("subprocess.run", side_effect=timeout):
            with self.assertRaises(s.Errore) as errore:
                s.acquisisci_sane(NOME)
        self.assertNotIn("DATI_PARZIALI", str(errore.exception))


if __name__ == "__main__":
    unittest.main()
