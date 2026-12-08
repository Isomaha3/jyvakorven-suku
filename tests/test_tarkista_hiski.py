"""Testaa tarkista_hiski.py:n ilman verkkoa."""
import csv
import os
import shutil
import sys
import tempfile
import unittest

JUURI = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, JUURI)
import tarkista_hiski as th  # noqa: E402


class TarkistaHiskiTesti(unittest.TestCase):
    def setUp(self):
        self.kansio = tempfile.mkdtemp()
        self.vanha = os.getcwd()
        os.chdir(JUURI)

    def tearDown(self):
        os.chdir(self.vanha)
        shutil.rmtree(self.kansio)

    def test_vertailu(self):
        teksti = th.sivun_teksti('<td>Syntynyt 12.8.1804</td><td>Kastettu 14.8.1804</td>')
        self.assertEqual(th.vertaa((12, 8, 1804), teksti)[0], 'täsmää')
        self.assertEqual(th.vertaa((1, 1, 1804), teksti)[0], 'vuosi täsmää, päivä ei')
        self.assertEqual(th.vertaa((12, 8, 1805), teksti)[0], 'EI TÄSMÄÄ')
        self.assertEqual(th.vertaa((None, None, 1804), teksti)[0], 'vuosi täsmää')
        self.assertEqual(th.vertaa((12, 8, 1804), 'ei tietoja')[0], 'tyhjä')

    def test_viitteet_loytyvat(self):
        lista = th.viitteet(th.lue_data())
        self.assertGreater(len(lista), 0)
        self.assertTrue(all(v[2] in th.TAPAHTUMA_KENTTA for v in lista))

    def test_ajo_ja_hakuvirhe(self):
        kutsut = []

        def hakija(url):
            kutsut.append(url)
            if len(kutsut) == 2:
                raise RuntimeError('HTTP 500')
            return '<html>1.1.1800</html>'

        self.assertEqual(th.main([self.kansio, '--max', '5'], hakija=hakija, tauko=0), 0)
        with open(os.path.join(self.kansio, 'tulokset.csv'), encoding='utf-8') as f:
            rivit = list(csv.DictReader(f))
        self.assertEqual(len(rivit), 5)
        self.assertTrue(any(r['tila'].startswith('hakuvirhe') for r in rivit))
        self.assertTrue(os.path.exists(os.path.join(self.kansio, 'raportti.md')))


if __name__ == '__main__':
    unittest.main()
