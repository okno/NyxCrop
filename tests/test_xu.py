"""Descrittori USB sintetici per il riconoscimento delle Extension Unit UVC."""

import unittest

import nyxcrop as nx


GUID_LUCE = bytes.fromhex("52f2b8aad18e72498ced96b17f04408b")
GUID_ALTRO = bytes.fromhex("101112131415161718191a1b1c1d1e1f")


def interfaccia(numero=0, classe=0x0E, sottoclasse=1):
    return bytes([9, 4, numero, 0, 0, classe, sottoclasse, 0, 0])


def configurazione(*descrittori):
    corpo = b"".join(descrittori)
    totale = (9 + len(corpo)).to_bytes(2, "little")
    numero = sum(d[1:2] == b"\x04" for d in descrittori)
    return bytes([9, 2]) + totale + bytes([numero, 1, 0, 0x80, 250]) + corpo


def xu(unita=7, guid=GUID_LUCE, bitmap=b"\x03", sorgenti=b"\x02"):
    # bDescriptorType CS_INTERFACE, bDescriptorSubtype VC_EXTENSION_UNIT.
    corpo = bytes([0x24, 6, unita]) + guid
    corpo += bytes([8 * len(bitmap), len(sorgenti)]) + sorgenti
    corpo += bytes([len(bitmap)]) + bitmap + b"\x00"
    return bytes([len(corpo) + 1]) + corpo


class EstensioniVideo(unittest.TestCase):
    def test_unita_valida(self):
        dati = configurazione(interfaccia(), xu())
        self.assertEqual(nx.estensioni(dati), [(7, GUID_LUCE, b"\x03")])
        self.assertEqual(nx.unita_luce(dati), 7)

    def test_piu_sorgenti_e_bitmap_multibyte(self):
        dati = configurazione(interfaccia(), xu(4, GUID_ALTRO),
                              xu(11, bitmap=b"\x02\x80", sorgenti=b"\x03\x04"))
        self.assertEqual(nx.estensioni(dati), [(4, GUID_ALTRO, b"\x03"),
                                               (11, GUID_LUCE, b"\x02\x80")])
        self.assertEqual(nx.unita_luce(dati), 11)

    def test_non_interpreta_altre_interfacce(self):
        for classe, sottoclasse in ((0x0E, 2), (0x03, 1), (0xFF, 1)):
            with self.subTest(classe=classe, sottoclasse=sottoclasse):
                dati = configurazione(interfaccia(), xu(4, GUID_ALTRO),
                                      interfaccia(1, classe, sottoclasse), xu(5))
                self.assertEqual(nx.estensioni(dati), [(4, GUID_ALTRO, b"\x03")])
                with self.assertRaises(nx.Errore):
                    nx.unita_luce(dati)

    def test_rifiuta_luce_assente_non_riconosciuta_o_ambigua(self):
        casi = {
            "nessuna unità": (),
            "GUID diverso": (xu(guid=GUID_ALTRO),),
            "GUID in ordine inverso": (xu(guid=GUID_LUCE[::-1]),),
            "selettore due assente": (xu(bitmap=b"\x01"),),
            "bit nel secondo byte": (xu(bitmap=b"\x01\x02"),),
            "due unità compatibili": (xu(7), xu(8)),
        }
        for nome, descrittori in casi.items():
            with self.subTest(caso=nome), self.assertRaises(nx.Errore):
                nx.unita_luce(configurazione(interfaccia(), *descrittori))

    def test_rifiuta_lunghezze_malformate(self):
        valida = xu()
        casi = {
            "lunghezza zero": b"\x00\x24",
            "lunghezza uno": b"\x01\x24",
            "interfaccia troncata": interfaccia(1)[:-1],
            "unità troncata": valida[:-1],
            "GUID incompleto": b"\x0a" + valida[1:10],
            "numero sorgenti eccessivo": valida[:21] + b"\xff" + valida[22:],
            "bitmap oltre il descrittore": valida[:23] + b"\xff" + valida[24:],
        }
        for nome, errato in casi.items():
            with self.subTest(caso=nome), self.assertRaises(nx.Errore):
                nx.estensioni(configurazione(interfaccia(), errato))


if __name__ == "__main__":
    unittest.main()
