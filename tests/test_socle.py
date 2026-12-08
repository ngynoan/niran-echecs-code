"""Tests du socle. Le vrai moteur de Niran n'est JAMAIS lancé ici (subprocess et HTTP simulés).
Lancer : python -m unittest discover -s tests -t ."""

from __future__ import annotations

import hashlib
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

import niran_client
import telechargement
from moteur import stockfish


class TestTelechargement(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.src = self.tmp / "src.bin"
        self.src.write_bytes(b"x" * 5000)

    def _f(self, sha):
        return {"name": "src.bin", "url": self.src.as_uri(), "sha256": sha, "size": 5000}

    def test_empreinte_correcte(self):
        dest = self.tmp / "out" / "f.bin"
        telechargement.download(self._f(hashlib.sha256(b"x" * 5000).hexdigest()), dest)
        self.assertEqual(dest.read_bytes(), b"x" * 5000)

    def test_empreinte_fausse_supprime_le_fichier(self):
        dest = self.tmp / "out" / "f.bin"
        with self.assertRaises(telechargement.DownloadError):
            telechargement.download(self._f("0" * 64), dest)
        self.assertFalse(dest.exists())
        self.assertFalse(dest.with_name("f.bin.part").exists())

    def test_archive_qui_sort_du_dossier_refusee(self):
        z = self.tmp / "piege.zip"
        with zipfile.ZipFile(z, "w") as zf:
            zf.writestr("../evade.txt", "x")
        with self.assertRaises(telechargement.DownloadError):
            telechargement.extract(z, self.tmp / "cible")
        self.assertFalse((self.tmp / "evade.txt").exists())


@unittest.skipUnless(stockfish.installed(), "Stockfish pas installé (python -m outils.installer)")
class TestStockfish(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.eng = stockfish.Engine()

    @classmethod
    def tearDownClass(cls):
        cls.eng.close()

    def test_mat_en_un(self):
        ln = self.eng.analyse("6k1/5ppp/8/8/8/8/8/R5K1 w - - 0 1", depth=10)[0]
        self.assertEqual((ln.best, ln.mate), ("a1a8", 1))
        self.assertGreater(ln.score, 90_000)

    def test_point_de_vue_des_blancs(self):
        # Les Noirs ont une Dame de plus et c'est à eux : l'éval doit rester négative (vue des Blancs)
        ln = self.eng.analyse("4k3/8/8/8/3q4/8/8/4K3 b - - 0 1", depth=8)[0]
        self.assertLess(ln.score, -500)

    def test_position_illegale_refusee_sans_planter(self):
        with self.assertRaises(stockfish.StockfishError):  # Blancs en échec alors que c'est aux Noirs
            self.eng.analyse("4k3/8/8/8/8/8/3q4/4K3 b - - 0 1")
        with self.assertRaises(stockfish.StockfishError):
            self.eng.analyse("pas une fen")
        self.assertTrue(self.eng.analyse("4k3/8/8/8/8/8/8/R3K3 w - - 0 1", depth=5))  # toujours vivant

    def test_multipv_trie(self):
        lines = self.eng.analyse("rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1", depth=10, multipv=3)
        self.assertEqual(len(lines), 3)
        self.assertGreaterEqual(lines[0].score, lines[2].score)

    def test_partie_finie(self):
        self.assertEqual(self.eng.analyse("7k/6Q1/6K1/8/8/8/8/8 b - - 0 1"), [])  # mat


class TestNiranClient(unittest.TestCase):
    def test_pid_lu_dans_l_encodage_de_la_console(self):
        # tasklist d'un Windows français : octets OEM (pas UTF-8), ne doit pas planter le nettoyage
        rien = mock.Mock(stdout=b"INFO\xff: Aucune t\x83che ne correspond.")
        nous = mock.Mock(stdout=b'"niran-echecs-server.exe","123","Console","1","900\xff000 Ko"')
        with mock.patch.object(niran_client.subprocess, "run", side_effect=[rien, nous]):
            self.assertFalse(niran_client.pid_is_ours(123))
            self.assertTrue(niran_client.pid_is_ours(123))

    def test_moteur_d_une_autre_session_pas_pret(self):
        # un moteur resté d'une session fermée brutalement a une autre clé : pas « prêt » pour nous
        with mock.patch.object(niran_client, "_proc", None), mock.patch.object(niran_client, "installed",
                                                                                return_value=True), \
             mock.patch.object(niran_client, "_health", return_value="ok"):
            self.assertFalse(niran_client.status()["running"])

    def setUp(self):
        niran_client._proc = None
        self.runs = []
        self.dir = Path(tempfile.mkdtemp())
        (self.dir / "moteur").mkdir()
        p = [mock.patch.object(niran_client.subprocess, "Popen"),
             mock.patch.object(niran_client.subprocess, "run",
                               side_effect=lambda a, **k: self.runs.append(a) or mock.Mock(stdout="")),
             mock.patch.object(niran_client, "NIRAN_DIR", self.dir),
             mock.patch.object(niran_client, "ENGINE_DIR", self.dir / "moteur"),
             mock.patch.object(niran_client, "PID_FILE", self.dir / "moteur.pid"),
             mock.patch.object(niran_client, "LOG_FILE", self.dir / "moteur.log")]
        for x in p:
            x.start()
            self.addCleanup(x.stop)
        self.popen = niran_client.subprocess.Popen
        self.popen.return_value.pid = 999

    def _installe(self):
        (self.dir / "moteur" / niran_client.EXE_NAME).write_bytes(b"")
        for f in niran_client.FILES:
            (self.dir / f["name"]).write_bytes(b"")

    def tearDown(self):
        niran_client._proc = None

    def test_tout_est_dans_son_propre_dossier(self):
        from config import BASE_DIR
        import config
        self.assertTrue(config.NIRAN_DIR.is_relative_to(BASE_DIR))
        self.assertTrue(config.STOCKFISH_DIR.is_relative_to(BASE_DIR))

    def test_aucune_reference_a_l_assistant_de_cours(self):
        from config import BASE_DIR
        for py in BASE_DIR.rglob("*.py"):
            if {"tests", "data", "Niran Echecs", "build"} & set(py.parts):  # pas le programme compilé
                continue
            txt = py.read_text(encoding="utf-8").lower()
            for mot in ("claude code", "11435", "assistant de cours"):
                self.assertNotIn(mot, txt, f"{py.name} mentionne « {mot} »")

    def test_pas_installee_pas_de_lancement(self):
        with mock.patch.object(niran_client, "_health", return_value="off"):
            with self.assertRaises(niran_client.NiranError):
                niran_client.start()
        self.popen.assert_not_called()

    def test_lancement_port_11436_exe_renomme(self):
        self._installe()
        with mock.patch.object(niran_client, "_health", return_value="off"):
            niran_client.start()
        args = self.popen.call_args[0][0]
        self.assertTrue(args[0].endswith(niran_client.EXE_NAME))
        self.assertEqual(args[args.index("--port") + 1], "11436")
        self.assertNotIn("--mmproj", args)
        self.assertEqual(niran_client.PID_FILE.read_text(), "999")

    def test_jamais_de_taskkill_global(self):
        self._installe()
        niran_client.PID_FILE.write_text("4242")
        states = iter(["ok"] + ["off"] * 50)  # notre port occupé par une ancienne session, puis libéré
        with mock.patch.object(niran_client, "_health", side_effect=lambda: next(states)), \
             mock.patch.object(niran_client, "pid_is_ours", return_value=True):
            niran_client.start()
        kills = [a for a in self.runs if a and a[0] == "taskkill"]
        self.assertEqual(kills, [["taskkill", "/PID", "4242", "/F"]])
        self.assertFalse(any("/IM" in a for a in self.runs))

    def test_pid_d_un_autre_programme_jamais_tue(self):
        niran_client.PID_FILE.write_text("4242")
        with mock.patch.object(niran_client, "pid_is_ours", return_value=False):
            niran_client._kill_orphan()
        self.assertFalse(any(a[0] == "taskkill" for a in self.runs))

    def test_port_pris_par_un_autre_programme(self):
        self._installe()
        with mock.patch.object(niran_client, "_health", return_value="ok"):
            with self.assertRaises(niran_client.NiranError):
                niran_client.start()
        self.popen.assert_not_called()


if __name__ == "__main__":
    unittest.main()
