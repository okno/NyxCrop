"""Test senza hardware del solo profilo Plustek J1204."""
import contextlib
import ctypes
import io
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

import cv2
import numpy as np

import nyxcrop as nx
from test_xu import configurazione, interfaccia, xu


class Luce(unittest.TestCase):
    def setUp(self):
        stack = contextlib.ExitStack()
        self.addCleanup(stack.close)
        self.fcntl = Mock(LOCK_EX=2, LOCK_NB=4)
        stack.enter_context(patch.dict(sys.modules, {"fcntl": self.fcntl}))
        for nome in ("SIG_BLOCK", "SIG_SETMASK", "SIGHUP", "SIGQUIT", "pthread_sigmask"):
            stack.enter_context(patch.object(signal, nome, create=True))
        stack.enter_context(contextlib.redirect_stdout(io.StringIO()))
        stack.enter_context(contextlib.redirect_stderr(io.StringIO()))

    def test_struttura_ioctl_e_dati(self):
        invii = []

        def ioctl(fd, richiesta, query):
            self.assertEqual(fd, 9)
            self.assertEqual(richiesta, 0xc0107521 if ctypes.sizeof(ctypes.c_void_p) == 8 else 0xc00c7521)
            self.assertEqual((query.unit, query.selector), (7, 2))
            invii.append((query.query, ctypes.string_at(query.data, query.size)))
            if query.query == 0x85:
                ctypes.memmove(query.data, b"\x23\x00", 2)

        self.fcntl.ioctl.side_effect = ioctl
        self.assertEqual(nx.comando_luce(9, 7, 0x85, bytes(2)), b"\x23\x00")
        with nx.luce_bianca(9, 7):
            self.assertEqual(len(invii), 2)
        self.assertEqual(invii, [(0x85, bytes(2))] + [
            (1, prefisso + bytes(33)) for prefisso in (b"\xf1\x01", b"\xf1\0", b"\xf2\0")])
        with self.assertRaises(nx.Errore):
            nx.comando_luce(9, 7, 1, bytes(35))
        self.assertEqual(len(invii), 4)

    def test_spegnimento_se_fallisce_il_flusso(self):
        with patch.object(nx, "comando_luce") as invia:
            with self.assertRaises(KeyboardInterrupt):
                with nx.luce_bianca(7, 8):
                    raise KeyboardInterrupt
            self.assertEqual([x[0][3] for x in invia.call_args_list],
                             [nx.BIANCA_ON, nx.BIANCA_OFF, nx.IR_OFF])

    def test_spegnimento_se_fallisce_accensione(self):
        self.fcntl.ioctl.side_effect = [OSError("errore USB"), 0, 0]
        with self.assertRaisesRegex(nx.Errore, "SET_CUR"):
            with nx.luce_bianca(7, 8):
                self.fail("Non doveva iniziare la cattura")
        self.assertEqual(self.fcntl.ioctl.call_count, 3)

    def test_errore_spegnimento(self):
        self.fcntl.ioctl.side_effect = [0, OSError("errore USB"), 0]
        with self.assertRaisesRegex(nx.Errore, "Scollega il cavo"):
            with nx.luce_bianca(7, 8):
                pass
        self.assertEqual(self.fcntl.ioctl.call_count, 3)

    def test_rifiuta_ogni_profilo_inatteso(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            nodo = root / "int" / "video4linux" / "video2"
            nodo.mkdir(parents=True)
            (root / "descriptors").write_bytes(configurazione(interfaccia(), xu()))
            (root / "idVendor").write_text("07b3")
            casi = [("1234", "8310", 35, 3, 0), ("1a05", "8210", 35, 3, 0),
                    ("1a05", "8310", 32, 3, 1), ("1a05", "8310", 35, 1, 2),
                    ("1a05", "8310", 35, 7, 2), ("1a05", "8310", 35, 3, 2)]
            for pid, rev, lung, info, n in casi:
                (root / "idProduct").write_text(pid)
                (root / "bcdDevice").write_text(rev + "\n")
                with self.subTest(pid=pid, rev=rev, lung=lung, info=info), \
                        patch.object(Path, "resolve", return_value=nodo), \
                        patch.object(os, "fstat"), patch.object(os, "major", create=True), \
                        patch.object(os, "minor", create=True), \
                        patch.object(nx, "comando_luce", side_effect=[
                            lung.to_bytes(2, "little"), bytes([info])]) as com:
                    if (pid, rev, lung, info) == ("1a05", "8310", 35, 3):
                        self.assertEqual(nx.verifica_luce(9), 7)
                    else:
                        with self.assertRaises(nx.Errore):
                            nx.verifica_luce(9)
                    self.assertEqual([c[0][2] for c in com.call_args_list], [0x85, 0x86][:n])

    def test_flusso_in_ritardo(self):
        for timeout in (True, False):
            with self.subTest(timeout=timeout), patch("builtins.open"), \
                    patch.object(nx, "verifica_luce", return_value=7), \
                    patch.object(nx, "comando_luce") as com, \
                    patch("select.select", return_value=(["pronto"], [], [])), \
                    patch("subprocess.Popen") as popen:
                proc = popen.return_value.__enter__.return_value
                proc.returncode = 0
                proc.stdout.read.return_value = b"\xff"
                proc.poll.return_value = None if timeout else 0
                if timeout:
                    proc.communicate.side_effect = subprocess.TimeoutExpired("ctl", 4, output=b"\xd8")
                else:
                    proc.communicate.return_value = (b"\xd8", b"")
                self.assertEqual(nx.flusso_luce("/dev/video2", "config"), b"\xff\xd8")
                self.assertEqual(proc.kill.call_count, int(timeout))
                self.assertEqual(com.call_count, 3)

    def test_mai_luce_su_flusso_assente(self):
        with patch("builtins.open"), patch.object(nx, "verifica_luce", return_value=7), \
                patch.object(nx, "comando_luce") as com, \
                patch("select.select", return_value=([], [], [])), patch("subprocess.Popen"):
            with self.assertRaises(nx.Errore):
                nx.flusso_luce("/dev/video2", "config")
            com.assert_not_called()

    def test_scelta_fotogramma(self):
        formato = b"[0]: 'MJPG'\n Size: Discrete 2592x1944\n"
        scuro = np.zeros((240, 320, 3), np.uint8)
        chiaro = scuro.copy()
        chiaro[30:200, 30:300] = 220
        dati = lambda *foto: b"".join(cv2.imencode(".jpg", f)[1].tobytes() for f in foto)
        with patch.object(nx, "v4l", return_value=formato), \
                patch.object(nx, "flusso_luce", side_effect=[dati(chiaro, scuro), dati(scuro, chiaro)]) as flusso:
            with self.assertRaisesRegex(nx.Errore, "troppo buia"):
                nx.acquisisci(["/dev/video2"], luce=True)
            foto = nx.acquisisci(["/dev/video2"], luce=True, prova=True)
            self.assertGreater(foto.mean(), 80)
            with self.assertRaisesRegex(nx.Errore, "un solo Plustek"):
                nx.acquisisci(["/dev/video2", "/dev/video4"], luce=True)
            self.assertEqual(flusso.call_count, 2)
