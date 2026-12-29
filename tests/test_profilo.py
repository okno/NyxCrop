"""Le prove generiche non devono mai attivare il profilo in modo implicito."""
import contextlib
import io
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

import nyxcrop as app
from test_programma import frame


class Profilo(unittest.TestCase):
    def setUp(self):
        stack = contextlib.ExitStack()
        self.addCleanup(stack.close)
        self.root = Path(stack.enter_context(tempfile.TemporaryDirectory())).resolve()
        stack.enter_context(patch.dict(os.environ, {"XDG_CONFIG_HOME": str(self.root / "prefs")}))
        stack.enter_context(contextlib.redirect_stdout(io.StringIO()))
        stack.enter_context(contextlib.redirect_stderr(io.StringIO()))
        self.scan = stack.enter_context(patch.object(app, "scansiona", return_value=frame()))

    def avvia(self, *args):
        with patch.object(sys, "argv", ["nyxcrop", *args]):
            return app.main()

    def test_attiva_solo_dopo_prova_poi_scansiona(self):
        self.assertFalse(app.luce_predefinita())
        cartella = self.root / "scansioni"
        app.imposta(str(cartella))
        self.assertEqual(self.avvia("--attiva-luce"), 0)
        self.scan.assert_called_once_with("auto", prova=True, luce=True)
        self.assertEqual(list(cartella.iterdir()), [])
        self.assertTrue(app.luce_predefinita())
        self.assertEqual(self.avvia(), 0)
        self.scan.assert_called_with("auto", luce=True)
        self.assertEqual(len(list(cartella.glob("*.png"))), 1)
        self.assertEqual(self.avvia("--disattiva-luce"), 0)
        self.assertFalse(app.luce_predefinita())
        self.assertEqual(app.destinazione(), cartella)
        self.assertEqual(self.avvia("--disattiva-luce"), 0)

    def test_prova_fallita_non_attiva(self):
        self.scan.side_effect = app.Errore("Immagine troppo buia")
        self.assertEqual(self.avvia("--attiva-luce"), 1)
        self.assertFalse(app.preferenza_luce().exists())

    def test_prova_semplice_non_memorizza(self):
        self.assertEqual(self.avvia("--prova-luce", "--luce"), 0)
        self.scan.assert_called_with("auto", prova=True, luce=True)
        self.assertFalse(app.luce_predefinita())

    def test_backend_esplicito_ha_precedenza(self):
        app.imposta_luce(True)
        for backend in ("sane", "v4l2"):
            with self.subTest(backend=backend):
                self.assertEqual(self.avvia("--backend", backend, "--prova-luce"), 0)
                self.scan.assert_called_with(backend, prova=True, luce=False)
        self.assertTrue(app.luce_predefinita())

    def test_ignora_preferenza_sconosciuta(self):
        file = app.preferenza_luce()
        file.parent.mkdir(parents=True)
        file.write_bytes(b"ignoto")
        self.assertFalse(app.luce_predefinita())

    def test_non_combina_sane_e_luce(self):
        with self.assertRaises(SystemExit):
            self.avvia("--attiva-luce", "--backend", "sane")
        self.scan.assert_not_called()
