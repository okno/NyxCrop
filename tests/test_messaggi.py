"""Conferma di salvataggio, firma e compatibilità con gli script da terminale."""
import contextlib
import io
from pathlib import Path
import sys
import unittest
from unittest.mock import patch
from xml.etree import ElementTree

import nyxcrop as app


FIRMA = "Sviluppato da Pawel Zorzan Urban 'okno' #happyhacking"


class Messaggi(unittest.TestCase):
    def setUp(self):
        stack = contextlib.ExitStack()
        self.addCleanup(stack.close)
        self.out = stack.enter_context(contextlib.redirect_stdout(io.StringIO()))
        self.err = stack.enter_context(contextlib.redirect_stderr(io.StringIO()))
        stack.enter_context(patch.object(app.shutil, "which", return_value="/usr/bin/zenity"))
        self.popup = stack.enter_context(patch.object(app.subprocess, "run"))
        self.attesa = stack.enter_context(patch.object(app.subprocess, "Popen"))

    def avvia(self, *argomenti):
        with patch.object(sys, "argv", ["nyxcrop", *argomenti]):
            return app.main()

    def messaggio(self, processo, tipo):
        opzioni = processo.call_args[0][0]
        self.assertIn(tipo, opzioni)
        self.assertNotIn("--no-markup", opzioni)
        testo = next(o[7:] for o in opzioni if o.startswith("--text="))
        self.assertTrue(testo.endswith(f"\n\n<small>{FIRMA}</small>"))
        return ElementTree.fromstring(f"<markup>{testo}</markup>")

    def test_conferma_e_firma_in_fondo(self):
        percorso = Path("/tmp/Accettazione & <prove>/Tessera.png")
        with patch.object(app, "esegui", return_value=percorso):
            self.assertEqual(self.avvia("--gui"), 0)
        progresso = self.messaggio(self.attesa, "--progress")
        self.assertNotIn("Documento Salvato", "".join(progresso.itertext()))
        conferma = self.messaggio(self.popup, "--info")
        self.assertEqual(conferma.findtext("b"), "Documento Salvato")
        self.assertEqual("".join(conferma.itertext()), f"Documento Salvato\n{percorso}\n\n{FIRMA}")
        self.assertEqual(self.out.getvalue().strip(), str(percorso))
        self.assertEqual(self.err.getvalue().splitlines(), ["Documento Salvato", FIRMA])

    def test_errore_non_conferma(self):
        motivo = r"Scrittura fallita in a\nuova & <b>nome</b>"
        with patch.object(app, "esegui", side_effect=OSError(motivo)):
            self.assertEqual(self.avvia("--gui"), 1)
        errore = self.messaggio(self.popup, "--error")
        self.assertEqual("".join(errore.itertext()), f"{motivo}\n\n{FIRMA}")
        self.assertIsNone(errore.find("b"))
        self.assertNotIn("Documento Salvato", self.err.getvalue() + self.out.getvalue())

    def test_terminale_percorso_separato_dalla_conferma(self):
        for formato in ("png", "jpg"):
            with self.subTest(formato=formato):
                file = Path(f"/tmp/esempio.{formato}")
                with patch.object(app, "esegui", return_value=file):
                    self.assertEqual(self.avvia("--formato", formato), 0)
                self.assertEqual(self.out.getvalue().splitlines()[-1], str(file))
                self.assertEqual(self.err.getvalue().splitlines()[-2:], ["Documento Salvato", FIRMA])
        self.assertEqual(self.out.getvalue().count("\n"), 2)
        self.popup.assert_not_called()

    def test_informazione_senza_salvataggio(self):
        with patch.object(app, "verifica_sdk", return_value=True):
            self.assertEqual(self.avvia("--verifica-sdk"), 0)
        self.assertEqual(self.err.getvalue().strip(), FIRMA)
        self.assertNotIn("Documento Salvato", self.out.getvalue())

    def test_versione_leggibile_dagli_script(self):
        with self.assertRaises(SystemExit) as uscita:
            self.avvia("--version")
        self.assertEqual(uscita.exception.code, 0)
        self.assertEqual(self.out.getvalue().strip(), app.VERSIONE)
        self.assertEqual(self.err.getvalue().strip(), FIRMA)
