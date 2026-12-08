"""Le serveur local ne sert que la page de l'application : ni un autre site (CSRF), ni un nom de domaine qui pointe
vers 127.0.0.1 (DNS rebinding), ni des requêtes mal formées."""

from __future__ import annotations

import unittest

import app as serveur


class TestSecurite(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.c = serveur.app.test_client()

    @classmethod
    def tearDownClass(cls):
        serveur.fermer()

    def test_page_locale(self):
        r = self.c.get("/", base_url="http://127.0.0.1:5050")
        self.assertEqual(r.status_code, 200)
        self.assertIn("frame-ancestors 'none'", r.headers["Content-Security-Policy"])
        self.assertEqual(r.headers["X-Content-Type-Options"], "nosniff")
        self.assertEqual(r.headers["X-Frame-Options"], "DENY")

    def test_dns_rebinding(self):
        self.assertEqual(self.c.get("/", base_url="http://attaquant.example:5050").status_code, 403)
        self.assertEqual(self.c.get("/", base_url="http://localhost:5050").status_code, 200)
        self.assertEqual(self.c.get("/", base_url="http://[::1]:5050").status_code, 200)

    def test_autre_site(self):
        r = self.c.post("/api/reglages", json={"langue": "en"}, base_url="http://127.0.0.1:5050",
                        headers={"Origin": "https://attaquant.example", "Content-Type": "text/plain"})
        self.assertEqual(r.status_code, 403)
        r = self.c.get("/api/parties", base_url="http://127.0.0.1:5050", headers={"Sec-Fetch-Site": "cross-site"})
        self.assertEqual(r.status_code, 403)
        # une autre application locale (autre port) : même « site », mais pas la nôtre
        r = self.c.post("/api/jouer", json={"coups": []}, base_url="http://127.0.0.1:5050",
                        headers={"Origin": "http://127.0.0.1:8000"})
        self.assertEqual(r.status_code, 403)

    def test_page_elle_meme(self):
        r = self.c.post("/api/etat", json={"coups": ["e2e4"]}, base_url="http://127.0.0.1:5050",
                        headers={"Origin": "http://127.0.0.1:5050", "Sec-Fetch-Site": "same-origin"})
        self.assertEqual(r.status_code, 200, r.get_json())

    def test_requetes_mal_formees(self):
        for corps in ("[]", '"texte"', "pas du json"):
            r = self.c.post("/api/etat", data=corps, content_type="application/json")
            self.assertEqual(r.status_code, 400, corps)
        self.assertEqual(self.c.post("/api/etat", json={"coups": "e2e4"}).status_code, 400)
        self.assertEqual(self.c.post("/api/etat", json={"coups": ["e2e4"] * 5000}).status_code, 400)
        self.assertEqual(self.c.post("/api/etat", json={"fen_depart": 12}).status_code, 400)
        self.assertEqual(self.c.post("/api/discussion", json={"question": "", "historique": "x"}).status_code, 400)

    def test_taille_maximale(self):
        r = self.c.post("/api/etat", data="x" * (3 * 1024 * 1024), content_type="application/json")
        self.assertEqual(r.status_code, 413)


if __name__ == "__main__":
    unittest.main()
