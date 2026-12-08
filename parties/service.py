"""
Service « Mes parties » :
  - importe les parties TERMINÉES de Chess.com dans data/coach.db ;
  - les analyse une par une en arrière-plan (Stockfish sur 2 cœurs : le PC reste fluide) ;
  - note les fautes du joueur (profil, rappels de Niran, futurs exercices) ;
  - suit en silence Chess.com : les parties « daily » en cours pour la garde fair-play (rien n'en est montré), et
    les parties qui viennent de finir, importées tout de suite pour que le débrief soit prêt.
"""

from __future__ import annotations

import json
import threading
import time
from datetime import datetime

from coach.explication import MAUVAIS
from moteur.stockfish import Engine
from ouvertures.livre import livre
from parties import sources
from parties.analyse import VERSION_ANALYSE, AnalyseInterrompue, analyser, bilan
from parties.fairplay import Garde
from rag.base import PARTIE_DU_COMPTE, PSEUDO_DEFAUT as PSEUDO_CHESSCOM, Base, _lock

PSEUDO_DEFAUT = {"chesscom": PSEUDO_CHESSCOM}
AUTO_ANALYSE = 5            # après un import, les 5 parties les plus récentes s'analysent toutes seules
TIC_SUIVI = 5               # s entre deux tours de la boucle de suivi (réactif quand on le coupe)
INTERVALLE_CHESSCOM = 20    # s entre deux regards sur Chess.com : une partie finie arrive en moins d'une minute
                            # (requêtes conditionnelles : « rien de neuf » ne coûte qu'une réponse vide)
SUIVI_AUTORISE = True       # les tests le coupent : jamais de réseau pendant les tests
COLONNES_LISTE = ("id, source, joueur, couleur, date, blancs, noirs, elo_blancs, elo_noirs, resultat, score, fin, "
                  "cadence, controle, ouverture, url, bilan, analysee_le")


class ServiceParties:
    def __init__(self, base: Base, garde: Garde, fabrique_moteur=None):
        self.base, self.garde = base, garde
        self._fabrique = fabrique_moteur or (lambda: Engine(threads=2))
        self._engine: Engine | None = None
        self._cv = threading.Condition()
        self._file: list[str] = []
        self._en_cours: dict | None = None
        self._echecs: dict[str, str] = {}
        self._arret = threading.Event()
        self._reveil = threading.Event()
        self._worker: threading.Thread | None = None
        self._suivi: threading.Thread | None = None
        self.suivi = {"actif": False, "erreur": "", "termine": None, "vu": None}

    # ------------------------------------------------------------------ réglages
    def pseudos(self) -> dict:
        return {s: self.base.reglage(f"pseudo_{s}", d) for s, d in PSEUDO_DEFAUT.items()}

    def suivi_voulu(self) -> bool:
        return self.base.reglage("suivi", "1") == "1"

    # ------------------------------------------------------------------ stockage
    def enregistrer(self, parties: list[sources.Partie]) -> list[str]:
        """Ajoute les nouvelles parties (terminées uniquement) ; renvoie les identifiants ajoutés."""
        nouvelles = []
        with self.base.tx() as c:
            for p in parties:
                if p.resultat not in ("1-0", "0-1", "1/2-1/2"):
                    continue  # garde-fou : une partie sans résultat n'est jamais stockée
                cur = c.execute(
                    "INSERT OR IGNORE INTO parties (id, source, joueur, couleur, date, blancs, noirs, elo_blancs, "
                    "elo_noirs, resultat, score, fin, cadence, controle, ouverture, url, fen_depart, coups) "
                    "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (p.id, p.source, p.joueur, p.couleur, p.date, p.blancs, p.noirs, p.elo_blancs, p.elo_noirs,
                     p.resultat, p.score, p.fin, p.cadence, p.controle, p.ouverture, p.url, p.fen_depart,
                     " ".join(p.coups)))
                if cur.rowcount:
                    nouvelles.append(p.id)
        return nouvelles

    @staticmethod
    def _bilan_a_jour(texte: str | None) -> dict | None:
        """Le bilan s'il vient de l'analyse actuelle ; None pour une analyse d'une version précédente."""
        b = json.loads(texte) if texte else None
        return b if b and b.get("version") == VERSION_ANALYSE else None

    def relancer_anciennes(self) -> int:
        """Refait (en arrière-plan) les analyses faites par une version précédente de l'application."""
        with _lock:
            rows = self.base.c.execute("SELECT id, bilan FROM parties WHERE analysee_le IS NOT NULL "
                                       "ORDER BY date DESC").fetchall()
        anciennes = [r["id"] for r in rows if self._bilan_a_jour(r["bilan"]) is None]
        for pid in anciennes:
            self.demander(pid, prioritaire=False)
        return len(anciennes)

    @classmethod
    def _resume(cls, r) -> dict:
        d = dict(r)
        b = cls._bilan_a_jour(d.pop("bilan"))
        d["adversaire"] = d["noirs"] if d["couleur"] == "blancs" else d["blancs"]
        d.pop("analysee_le")
        d["analysee"] = b is not None
        if b:
            moi = b["camps"][d["couleur"]]
            d["precision"] = moi["precision"]
            d["fautes"] = {v: moi[v] for v in ("gaffe", "erreur", "imprecision")}
        return d

    def liste(self, n: int = 200) -> list[dict]:
        """Les parties du compte lié (celles d'un autre compte restent dans la base, pour le jour où on y revient)."""
        with _lock:
            rows = self.base.c.execute(f"SELECT {COLONNES_LISTE}, fen_depart, coups FROM parties "
                                       f"WHERE {PARTIE_DU_COMPTE} ORDER BY date DESC LIMIT ?",
                                       (self.base.pseudo_actif(), n)).fetchall()
        out = []
        for r in rows:
            d = self._resume(r)
            fen, coups = d.pop("fen_depart"), d.pop("coups")
            o = livre().reconnaitre(fen, coups.split() if coups else [])
            if o:  # le nom du livre, en français (le site donne le sien, en anglais)
                d["ouverture"], d["eco"] = o["nom"], o["eco"]
            out.append(d)
        return out

    def pour_repertoire(self) -> list[dict]:
        """Les parties du compte lié avec leurs coups et l'analyse à jour (None si pas encore analysée)."""
        with _lock:
            rows = self.base.c.execute("SELECT id, date, couleur, score, cadence, fin, fen_depart, coups, bilan, "
                                       f"analyse FROM parties WHERE {PARTIE_DU_COMPTE}",
                                       (self.base.pseudo_actif(),)).fetchall()
        out = []
        for r in rows:
            b = self._bilan_a_jour(r["bilan"])
            out.append({"id": r["id"], "date": r["date"], "couleur": r["couleur"], "score": r["score"],
                        "cadence": r["cadence"], "fin": r["fin"], "fen_depart": r["fen_depart"],
                        "coups": r["coups"].split() if r["coups"] else [], "bilan": b,
                        "analyse": json.loads(r["analyse"]) if b and r["analyse"] else None})
        return out

    def pour_compte(self) -> list[dict]:
        """Les parties Chess.com importées du compte lié, pour l'onglet Profil (sans l'analyse)."""
        with _lock:
            rows = self.base.c.execute("SELECT id, source, url, date, couleur, blancs, noirs, elo_blancs, elo_noirs, "
                                       "score, fin, cadence, coups FROM parties WHERE source = 'chesscom' "
                                       f"AND {PARTIE_DU_COMPTE}", (self.base.pseudo_actif(),)).fetchall()
        return [dict(r) for r in rows]

    def classement_chesscom(self) -> dict | None:
        """Ton dernier classement Chess.com dans la cadence où tu joues le plus (d'après les parties importées) :
        {classement, cadence, date, parties}, ou None sans partie Chess.com classée."""
        with _lock:
            rows = self.base.c.execute("SELECT date, cadence, couleur, elo_blancs, elo_noirs FROM parties "
                                       f"WHERE source = 'chesscom' AND {PARTIE_DU_COMPTE} ORDER BY date DESC",
                                       (self.base.pseudo_actif(),)).fetchall()
        par_cadence: dict[str, dict] = {}
        for r in rows:
            elo = r["elo_blancs"] if r["couleur"] == "blancs" else r["elo_noirs"]
            if not elo:
                continue
            c = par_cadence.setdefault(r["cadence"] or "?", {"classement": elo, "cadence": r["cadence"],
                                                             "date": r["date"], "parties": 0})
            c["parties"] += 1  # (la première ligne vue est la plus récente : son classement est gardé)
        return max(par_cadence.values(), key=lambda c: (c["parties"], c["date"])) if par_cadence else None

    def partie(self, pid: str) -> dict | None:
        with _lock:
            r = self.base.c.execute("SELECT * FROM parties WHERE id = ?", (pid,)).fetchone()
        if not r:
            return None
        d = dict(r)
        d["coups"] = d["coups"].split() if d["coups"] else []
        d["bilan"] = self._bilan_a_jour(d["bilan"])
        d["analyse"] = json.loads(d["analyse"]) if d["analyse"] and d["bilan"] else None
        d["adversaire"] = d["noirs"] if d["couleur"] == "blancs" else d["blancs"]
        return d

    # ------------------------------------------------------------------ import
    def importer(self, source: str, pseudo: str) -> dict:
        if source not in PSEUDO_DEFAUT:
            raise sources.SourceError("Site inconnu.")
        pseudo = sources.pseudo_valide(pseudo)
        parties = sources.chesscom_parties(pseudo)
        self.base.regler(f"pseudo_{source}", pseudo)
        nouvelles = self.enregistrer(parties)
        # les plus récentes, pas encore analysées, s'analysent toutes seules
        recentes = [p for p in self.liste() if p["source"] == source][:AUTO_ANALYSE]
        for pid in [p["id"] for p in recentes if not p["analysee"]]:
            self.demander(pid, prioritaire=False)
        return {"trouvees": len(parties), "nouvelles": len(nouvelles)}

    # ------------------------------------------------------------------ analyse en arrière-plan
    def demander(self, pid: str, prioritaire: bool = True) -> None:
        with self._cv:
            if self._en_cours and self._en_cours["id"] == pid:
                return
            if pid in self._file:
                if not prioritaire:
                    return
                self._file.remove(pid)
            self._echecs.pop(pid, None)
            self._file.insert(0, pid) if prioritaire else self._file.append(pid)
            self._cv.notify()
        if self._worker is None or not self._worker.is_alive():
            self._worker = threading.Thread(target=self._boucle, daemon=True, name="analyse-parties")
            self._worker.start()

    def moteur(self) -> Engine:
        if self._engine is None:
            self._engine = self._fabrique()
        return self._engine

    def _boucle(self) -> None:
        while not self._arret.is_set():
            with self._cv:
                while not self._file and not self._arret.is_set():
                    self._cv.wait(timeout=1)
                if self._arret.is_set():
                    return
                pid = self._file.pop(0)
                self._en_cours = {"id": pid, "fait": 0, "total": 0}
            try:
                self.analyser_maintenant(pid)
            except AnalyseInterrompue:
                return
            except Exception as e:  # noqa: BLE001 - une partie illisible ne bloque pas les autres
                self._echecs[pid] = str(e)
            finally:
                self._en_cours = None

    def analyser_maintenant(self, pid: str) -> dict:
        p = self.partie(pid)
        if p is None:
            raise KeyError(pid)

        def progres(fait, total):
            if self._en_cours is not None:
                self._en_cours.update(fait=fait, total=total)

        coups = analyser(self.moteur(), p, progres, self._arret)
        b = bilan(p, coups)
        with self.base.tx() as c:
            c.execute("UPDATE parties SET analyse = ?, bilan = ?, analysee_le = ? WHERE id = ?",
                      (json.dumps(coups, ensure_ascii=False), json.dumps(b, ensure_ascii=False),
                       datetime.now().isoformat(timespec="seconds"), pid))
        for d in coups:  # les fautes du joueur nourrissent son profil et les rappels de Niran
            if d["couleur"] == p["couleur"] and d["verdict"] in MAUVAIS:
                self.base.noter_erreur(p["source"], d["fen_avant"], d["coup_uci"], d["coup"], d["verdict"],
                                       d["perte"], d["meilleur"], d["meilleur_uci"], d["motifs"] + [f"phase:{d['phase']}"],
                                       partie_id=pid, date=p["date"])
        return b

    def etat(self) -> dict:
        with self._cv:
            return {"en_cours": dict(self._en_cours) if self._en_cours else None, "file": list(self._file),
                    "echecs": dict(self._echecs)}

    # ------------------------------------------------------------------ suivi silencieux des parties en cours
    def demarrer_suivi(self) -> None:
        if not SUIVI_AUTORISE or not self.suivi_voulu():
            return
        if self._suivi is None or not self._suivi.is_alive():
            self._suivi = threading.Thread(target=self._boucle_suivi, daemon=True, name="suivi-parties")
            self._suivi.start()

    def _boucle_suivi(self) -> None:
        self.suivi["actif"] = True
        prochain_cc = 0.0
        try:
            while not self._arret.is_set() and self.suivi_voulu():
                ps = self.pseudos()
                try:
                    if ps["chesscom"] and time.time() >= prochain_cc:
                        prochain_cc = time.time() + INTERVALLE_CHESSCOM
                        self._regarder_chesscom(ps["chesscom"])
                    self.suivi["erreur"] = ""
                except sources.SourceError as e:
                    self.suivi["erreur"] = str(e)  # la garde garde son dernier état connu
                self.suivi["vu"] = datetime.now().isoformat(timespec="seconds")
                if self._reveil.wait(TIC_SUIVI):  # tu reviens sur l'application : on regarde tout de suite
                    self._reveil.clear()
                    prochain_cc = 0.0
        finally:
            self.suivi["actif"] = False

    def regarder_maintenant(self) -> None:
        """Regarder Chess.com sans attendre (l'application revient au premier plan : une partie vient de finir ?)."""
        self._reveil.set()
        self.demarrer_suivi()

    def _regarder_chesscom(self, pseudo: str) -> None:
        self.garde.mettre_a_jour("chesscom", sources.chesscom_en_cours(pseudo))
        parties = sources.chesscom_recentes(pseudo)  # rien si Chess.com n'a rien de neuf (réponse 304)
        nouvelles = set(self.enregistrer(parties))
        maintenant = time.time()
        for p in sorted(parties, key=lambda p: p.date):
            if p.id not in nouvelles:
                continue
            age = maintenant - datetime.fromisoformat(p.date).timestamp()
            if age < 6 * 3600:  # partie de la journée : débrief prioritaire
                self.demander(p.id)
                if age < 30 * 60:
                    self.suivi["termine"] = p.id  # « ta partie est finie, ton débrief arrive »

    # ------------------------------------------------------------------ arrêt
    def arreter(self) -> None:
        self._arret.set()
        self._reveil.set()
        with self._cv:
            self._cv.notify_all()
        if self._engine:
            self._engine.close()
            self._engine = None
