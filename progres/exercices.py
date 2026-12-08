"""
Exercices tirés de TES fautes : chaque erreur ou gaffe notée (échiquier libre ou parties importées) devient une
position où il faut trouver le coup que Stockfish recommandait.

Répétition espacée (boîtes de Leitner) : réussi, l'exercice revient de plus en plus tard (1, 3, 7, 14, 30 jours) ;
raté, il revient demain. Stockfish juge ta réponse : le coup de la partie, ou tout autre coup presque aussi bon
(moins de 5 points de chances de gain perdus), est accepté.
"""

from __future__ import annotations

from datetime import date, timedelta

import chess

from moteur.faits import faits_du_coup
from rag.base import ERREUR_DU_COMPTE, Base, _lock

INTERVALLES = [0, 1, 3, 7, 14, 30]   # jours avant de revoir l'exercice, selon sa boîte
TOLERANCE = 5.0                      # perte (points de %) encore acceptée pour une autre solution
VERDICTS = ("erreur", "gaffe")       # les imprécisions ne font pas de bons exercices (souvent plusieurs coups)

SCHEMA = """
CREATE TABLE IF NOT EXISTS exercices (
    fen TEXT PRIMARY KEY, erreur_id INTEGER NOT NULL, boite INTEGER NOT NULL DEFAULT 0,
    prochaine TEXT NOT NULL, essais INTEGER NOT NULL DEFAULT 0, reussites INTEGER NOT NULL DEFAULT 0,
    dernier TEXT);
"""

INDICES = {  # type du premier fait du bon coup -> indice (sans donner le coup)
    "mat": "Il y a un mat : cherche les échecs.", "menace_mat": "Un coup crée une menace de mat.",
    "fourchette": "Une pièce peut attaquer deux cibles à la fois.", "clouage": "Un clouage est possible.",
    "prise": "Une pièce adverse est mal défendue.", "promotion": "Un pion peut aller au bout.",
    "echec_decouverte": "Un échec à la découverte est possible.", "fuite": "Une de tes pièces est attaquée.",
    "defense": "Une de tes pièces est attaquée.", "roque": "Pense à la sécurité de ton roi.",
    "menace": "Un coup crée une menace que l'adversaire doit parer.", "echec": "Un échec gêne l'adversaire.",
}


def _aujourdhui() -> date:
    return date.today()


class Exercices:
    def __init__(self, base: Base):
        self.base = base
        with base.tx() as c:
            c.executescript(SCHEMA)

    def synchroniser(self) -> int:
        """Crée les exercices des nouvelles fautes (une position = un exercice). Renvoie le nombre ajouté."""
        jour = _aujourdhui().isoformat()
        with self.base.tx() as c:
            cur = c.execute(
                "INSERT OR IGNORE INTO exercices (fen, erreur_id, prochaine) "
                "SELECT fen, MAX(id), ? FROM erreurs WHERE verdict IN (?, ?) AND meilleur_uci IS NOT NULL "
                "GROUP BY fen", (jour, *VERDICTS))
            return cur.rowcount

    def _ligne(self, r) -> dict:
        b = chess.Board(r["fen"])
        return {"fen": r["fen"], "boite": r["boite"], "prochaine": r["prochaine"], "essais": r["essais"],
                "reussites": r["reussites"], "trait": "blancs" if b.turn == chess.WHITE else "noirs",
                "origine": r["origine"], "partie": r["partie_id"], "date": r["date"], "coup_joue": r["san"],
                "verdict": r["verdict"], "etiquettes": r["etiquettes"].split()}

    def a_faire(self, n: int = 20, motif: str | None = None) -> list[dict]:
        """Les exercices à revoir aujourd'hui (les plus en retard d'abord), éventuellement d'un seul motif."""
        self.synchroniser()
        jour = _aujourdhui().isoformat()
        with _lock:
            rows = self.base.c.execute(
                "SELECT x.*, e.origine, e.partie_id, e.date, e.san, e.verdict, e.etiquettes FROM exercices x "
                f"JOIN erreurs e ON e.id = x.erreur_id WHERE x.prochaine <= ? AND {ERREUR_DU_COMPTE} "
                "AND (? IS NULL OR (' ' || e.etiquettes || ' ') LIKE ?) ORDER BY x.prochaine, x.boite, e.perte DESC "
                "LIMIT ?", (jour, self.base.pseudo_actif(), motif, f"% {motif} %", n)).fetchall()
        return [self._ligne(r) for r in rows]

    def exercice(self, fen: str) -> dict | None:
        self.synchroniser()
        with _lock:
            r = self.base.c.execute(
                "SELECT x.*, e.origine, e.partie_id, e.date, e.san, e.verdict, e.etiquettes, e.meilleur, "
                "e.meilleur_uci FROM exercices x JOIN erreurs e ON e.id = x.erreur_id WHERE x.fen = ?",
                (fen,)).fetchone()
        if not r:
            return None
        d = self._ligne(r)
        d["solution"], d["solution_uci"] = r["meilleur"], r["meilleur_uci"]
        return d

    def bilan(self) -> dict:
        self.synchroniser()
        jour = _aujourdhui().isoformat()
        # les exercices du compte lié (et de l'échiquier libre) seulement
        du_compte = f"FROM exercices x JOIN erreurs e ON e.id = x.erreur_id WHERE {ERREUR_DU_COMPTE}"
        p = self.base.pseudo_actif()
        with _lock:
            total, dus = self.base.c.execute(
                f"SELECT COUNT(*), SUM(x.prochaine <= ?) {du_compte}", (jour, p)).fetchone()
            boites = dict(self.base.c.execute(f"SELECT x.boite, COUNT(*) {du_compte} GROUP BY x.boite",
                                              (p,)).fetchall())
            essais, reussites = self.base.c.execute(
                f"SELECT COALESCE(SUM(x.essais), 0), COALESCE(SUM(x.reussites), 0) {du_compte}", (p,)).fetchone()
        return {"total": total, "a_faire": dus or 0, "boites": {str(k): v for k, v in boites.items()},
                "maitrises": sum(v for k, v in boites.items() if k >= 4), "essais": essais, "reussites": reussites}

    @staticmethod
    def indice(fen: str, solution_uci: str) -> str:
        b = chess.Board(fen)
        m = chess.Move.from_uci(solution_uci)
        for f in sorted(faits_du_coup(b, m), key=lambda f: -f.poids):
            if f.effet == "apporte" and f.type in INDICES:
                return INDICES[f.type]
        piece = b.piece_at(m.from_square)
        nom = {chess.PAWN: "un pion", chess.KNIGHT: "un cavalier", chess.BISHOP: "un fou", chess.ROOK: "une tour",
               chess.QUEEN: "la dame", chess.KING: "le roi"}[piece.piece_type]
        return f"Le bon coup se joue avec {nom}."

    def reponse(self, fen: str, reussi: bool) -> dict:
        """Enregistre la réponse et renvoie la nouvelle échéance."""
        self.synchroniser()
        with _lock:
            r = self.base.c.execute("SELECT boite FROM exercices WHERE fen = ?", (fen,)).fetchone()
        if r is None:
            raise KeyError(fen)
        boite = min(r["boite"] + 1, len(INTERVALLES) - 1) if reussi else 0
        jours = INTERVALLES[boite] if reussi else 1
        prochaine = (_aujourdhui() + timedelta(days=jours)).isoformat()
        with self.base.tx() as c:
            c.execute("UPDATE exercices SET boite = ?, prochaine = ?, essais = essais + 1, "
                      "reussites = reussites + ?, dernier = ? WHERE fen = ?",
                      (boite, prochaine, int(reussi), _aujourdhui().isoformat(), fen))
        return {"boite": boite, "prochaine": prochaine, "jours": jours}
