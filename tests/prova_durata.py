#!/usr/bin/python3
"""Prova ripetuta del flusso video sintetico di NyxCrop. Non usa hardware."""
import argparse
import gc
import os
from pathlib import Path
import random
import resource
import sys
import time
from unittest.mock import patch

import cv2

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import test_integrazione_linux as video


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cicli", type=int, default=6, help="numero di acquisizioni simulate")
    parser.add_argument("--intervallo", type=float, default=0, help="secondi tra gli inizi delle prove")
    args = parser.parse_args()
    if args.cicli < 1 or args.intervallo < 0:
        parser.error("Servono almeno un ciclo e un intervallo non negativo")
    if not sys.platform.startswith("linux") or not Path("/proc/self/fd").is_dir():
        parser.error("Avvia il test su Linux con /proc disponibile")

    cv2.setNumThreads(1)
    rng = random.Random(8310)
    originale = video.tessera
    esiti = {"ritagli": 0, "misure": 0, "immagini nere": 0}
    iniziali = len(os.listdir("/proc/self/fd"))
    for ciclo in range(1, args.cicli + 1):
        inizio = time.monotonic()
        contrasto = rng.uniform(0.65, 1.05)
        fondo = rng.randint(0, 20)
        angolo = rng.randint(-12, 12)
        x = rng.randint(150, 270)
        y = rng.randint(135, 260)

        def tessera_variabile(w, h, *_):
            foto, colori = originale(w, h, x, y, angolo)
            return cv2.convertScaleAbs(foto, alpha=contrasto, beta=fondo), colori

        modo = {0: "immagini nere", 3: "misure"}.get(ciclo % 6, "ritagli")
        with patch.object(video, "tessera", side_effect=tessera_variabile):
            video.IntegrazioneLinux().prova(buio=(modo == "immagini nere"),
                                            solo_misura=(modo == "misure"))
        esiti[modo] += 1
        gc.collect()
        aperti = len(os.listdir("/proc/self/fd"))
        if aperti != iniziali:
            raise RuntimeError(f"Ciclo {ciclo}, descrittori aperti da {iniziali} a {aperti}")
        if ciclo == 1 or ciclo % 10 == 0 or ciclo == args.cicli:
            picco = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss // 1024
            print(f"{ciclo}/{args.cicli} · {esiti} · descrittori {aperti} · picco {picco} MiB",
                  flush=True)
        if ciclo < args.cicli:
            time.sleep(max(0, inizio + args.intervallo - time.monotonic()))


if __name__ == "__main__":
    main()
