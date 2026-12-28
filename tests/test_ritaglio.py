"""Prove in memoria con documenti sintetici. Eseguire con nyxcrop nel PYTHONPATH."""

import unittest

import cv2
import numpy as np

import nyxcrop


def tessera(larghezza, altezza, x, y, angolo=0):
    """Quattro segni di colore diverso rivelano anche tagli su un solo lato."""
    foto = np.full((900, 1200, 3), 16, np.uint8)
    carta = foto[y:y + altezza, x:x + larghezza]
    carta[:] = (218, 228, 238)
    colori = [(30, 30, 190), (30, 165, 30), (195, 40, 35), (185, 35, 185)]
    for (cx, cy), colore in zip(
        [(19, 19), (larghezza - 20, 19), (19, altezza - 20),
         (larghezza - 20, altezza - 20)], colori
    ):
        cv2.circle(carta, (cx, cy), 11, colore, -1)
    cv2.putText(carta, "ESEMPIO", (55, 100), cv2.FONT_HERSHEY_SIMPLEX,
                1.5, (36, 36, 36), 3)
    for riga in range(150, altezza - 60, 42):
        cv2.line(carta, (55, riga), (larghezza - 70, riga), (95, 95, 95), 5)
    if angolo:
        centro = (x + larghezza / 2, y + altezza / 2)
        matrice = cv2.getRotationMatrix2D(centro, angolo, 1)
        foto = cv2.warpAffine(foto, matrice, (1200, 900), borderValue=(16, 16, 16))
    return foto, colori


class Ritaglio(unittest.TestCase):
    def test_tessera_e_pagina(self):
        casi = [
            ("centrata", 760, 480, 220, 210, 0),
            ("ruotata", 760, 480, 220, 210, 11),
            ("in alto a sinistra", 760, 480, 0, 0, 0),
            ("a destra", 760, 480, 440, 145, 0),
            ("pagina quasi piena", 1150, 820, 25, 40, 0),
        ]
        for nome, w, h, x, y, gradi in casi:
            with self.subTest(caso=nome):
                foto, colori = tessera(w, h, x, y, gradi)
                risultato = nyxcrop.ritaglia(foto)
                corto, lungo = sorted(risultato.shape[:2])
                self.assertAlmostEqual(lungo, w, delta=w * 0.09)
                self.assertAlmostEqual(corto, h, delta=h * 0.12)
                for colore in colori:
                    minimo = tuple(c - 24 for c in colore)
                    massimo = tuple(c + 24 for c in colore)
                    segno = cv2.inRange(risultato, minimo, massimo)
                    self.assertGreater(cv2.countNonZero(segno), 200, str(colore))

    def test_testo_su_bianco_con_rumore(self):
        foto = np.full((900, 1200, 3), 245, np.uint8)
        for y in (320, 410, 500, 590):
            cv2.putText(foto, "DOCUMENTO DI PROVA", (245, y),
                        cv2.FONT_HERSHEY_SIMPLEX, 2, (32, 32, 32), 4)
        nero = cv2.inRange(foto, (0, 0, 0), (100, 100, 100))
        _, _, w, h = cv2.boundingRect(nero)
        rng = np.random.default_rng(42)
        rumore = rng.normal(0, 3, foto.shape)
        foto = np.clip(foto + rumore, 0, 255).astype(np.uint8)
        foto[17, 15] = foto[880, 1130] = 0  # Granelli distanti dal testo.
        risultato = nyxcrop.ritaglia(foto)
        self.assertLess(risultato.shape[1], w + 160)
        self.assertLess(risultato.shape[0], h + 160)
        residuo = cv2.inRange(risultato, (0, 0, 0), (100, 100, 100))
        self.assertGreater(cv2.countNonZero(residuo), cv2.countNonZero(nero) * 0.97)

    def test_nessun_documento(self):
        for livello in (0, 250):
            with self.subTest(livello=livello):
                vuoto = np.full((900, 1200, 3), livello, np.uint8)
                with self.assertRaises(nyxcrop.Errore):
                    nyxcrop.ritaglia(vuoto)

    def test_pagina_senza_bordo_con_fotografia_e_testo(self):
        foto = np.full((900,1200,3),235,np.uint8)
        foto[135:660,90:470] = (60, 85, 145)
        cv2.putText(foto,"TESTO", (530,360),cv2.FONT_HERSHEY_SIMPLEX,3,(30,60,30),7)
        cv2.putText(foto,"RIGA IN BASSO", (95,765),cv2.FONT_HERSHEY_SIMPLEX,2,(20,20,20),4)
        crop = nyxcrop.ritaglia(foto)
        self.assertGreater(crop.shape[1],690)
        self.assertGreater(crop.shape[0],610)
        self.assertGreater(cv2.countNonZero(cv2.inRange(crop, (0,0,0), (50,100,50))),3000)

    def test_prospettiva(self):
        foto, colori = tessera(760,480,220,210)
        matrice = cv2.getPerspectiveTransform(np.float32([[220,210],[980,210],[980,690],[220,690]]),
                                             np.float32([[225,175],[1000,215],[945,720],[200,645]]))
        inclinata = cv2.warpPerspective(foto, matrice, (1200,900),borderValue=(16,16,16))
        crop = nyxcrop.ritaglia(inclinata)
        for colore in colori:
            mask = cv2.inRange(crop,tuple(c-25 for c in colore),tuple(c+25 for c in colore))
            self.assertGreater(cv2.countNonZero(mask),190)


if __name__ == "__main__":
    unittest.main()
