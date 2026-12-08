"""
Finales à connaître, à jouer contre Stockfish (pleine force). Chaque finale a un objectif : gagner ou faire nulle.
Les positions sont vérifiées par les tests (Stockfish confirme le résultat attendu).

Réussite :
  - « gagner » : mater (ou promouvoir avec une position toujours gagnante, voir app.py) ;
  - « annuler » : nulle par les règles (pat, répétition, 50 coups, matériel insuffisant) ou tenir TENIR coups
    sans que Stockfish ne trouve de gain.
"""

from __future__ import annotations

import chess

TENIR = 25   # coups à tenir dans une finale « annuler »

FINALES = [
    {"id": "roi_dame", "titre": "Mat avec la dame", "niveau": 1, "objectif": "gagner", "camp": "blancs",
     "fen": "8/8/8/4k3/8/8/8/3QK3 w - - 0 1", "etiquettes": ["finale:dame", "motif:mat"],
     "methode": "Avec la dame, fais un « saut de cavalier » par rapport au roi adverse pour le repousser bande par "
                "bande vers le bord. Quand il est au bord, amène TON roi pour soutenir la dame. Attention au pat : "
                "laisse toujours une case au roi adverse tant que tu ne donnes pas mat."},
    {"id": "roi_tour", "titre": "Mat avec la tour", "niveau": 1, "objectif": "gagner", "camp": "blancs",
     "fen": "8/8/8/4k3/8/8/8/R3K3 w - - 0 1", "etiquettes": ["finale:tours", "motif:mat"],
     "methode": "La tour coupe le roi adverse sur une rangée ou une colonne ; ton roi vient en face du sien "
                "(opposition), puis la tour donne échec pour gagner une rangée. Si ta tour est attaquée, "
                "éloigne-la le long de la même ligne. Recommence jusqu'au bord, puis mat."},
    {"id": "deux_tours", "titre": "Mat de l'escalier (deux tours)", "niveau": 1, "objectif": "gagner",
     "camp": "blancs", "fen": "8/8/8/4k3/8/8/8/RR2K3 w - - 0 1", "etiquettes": ["finale:tours", "motif:mat"],
     "methode": "Les deux tours avancent l'une après l'autre : une coupe le roi, l'autre donne échec sur la rangée "
                "suivante. Si le roi s'approche d'une tour, éloigne-la à l'autre bout de sa rangée."},
    {"id": "pion_sixieme", "titre": "Roi et pion : le roi devant son pion", "niveau": 2, "objectif": "gagner",
     "camp": "blancs", "fen": "4k3/8/4K3/4P3/8/8/8/8 w - - 0 1", "etiquettes": ["finale:pions", "motif:opposition"],
     "methode": "Ton roi est sur la 6e rangée devant son pion : c'est gagné quel que soit le trait. Garde "
                "l'opposition (les rois face à face avec une case entre eux, l'adversaire au trait) ; avance le pion "
                "seulement quand ton roi contrôle sa case d'arrivée. Attention au pat en fin de route."},
    {"id": "opposition_defense", "titre": "Roi contre roi et pion : tenir la nulle", "niveau": 2,
     "objectif": "annuler", "camp": "noirs", "fen": "8/4k3/8/8/4P3/4K3/8/8 b - - 0 1",
     "etiquettes": ["finale:pions", "motif:opposition"],
     "methode": "Reste devant le pion et prends l'opposition : quand le roi blanc avance, place ton roi juste en "
                "face de lui. Si le pion arrive sur la 7e rangée avec ton roi devant lui, c'est pat ou nulle. "
                "Recule tout droit, jamais en diagonale."},
    {"id": "lucena", "titre": "Position de Lucena (construire un pont)", "niveau": 3, "objectif": "gagner",
     "camp": "blancs", "fen": "1K1k4/1P6/8/8/8/8/r7/2R5 w - - 0 1", "etiquettes": ["finale:tours", "finale:pions"],
     "methode": "Le roi blanc est enfermé devant son pion. Ta tour doit couper le roi noir d'au moins une colonne, "
                "puis aller sur la 4e rangée : c'est le « pont ». Ton roi sort ensuite, et quand les échecs de la "
                "tour noire arrivent, ta tour s'interpose sur la 4e rangée pour les arrêter."},
    {"id": "philidor", "titre": "Position de Philidor (défense en 3e rangée)", "niveau": 3, "objectif": "annuler",
     "camp": "noirs", "fen": "4k3/8/r7/4PK2/8/8/8/1R6 b - - 0 1", "etiquettes": ["finale:tours", "finale:pions"],
     "methode": "Ta tour reste sur la 6e rangée (ta 3e) pour empêcher le roi blanc d'avancer. Dès que le pion "
                "avance sur cette rangée, le roi blanc n'a plus d'abri : ta tour va tout au fond et donne des échecs "
                "par derrière, sans fin."},
]

PAR_ID = {f["id"]: f for f in FINALES}
GAIN_CP = 500        # après une promotion : gagné si Stockfish voit encore au moins +5 (ou un mat)
PLUS_GAGNANT = 150   # « gagner » : sous +1,5 (et sans mat), le gain a échappé
GAIN_ADVERSE = 300   # « annuler » : au-delà de +3 pour l'adversaire (ou un mat), la nulle est perdue


def liste() -> list[dict]:
    return [{k: f[k] for k in ("id", "titre", "niveau", "objectif", "camp", "etiquettes", "fen", "methode")}
            for f in FINALES]


def _pour(cp: int | None, mate: int | None, blancs: bool) -> tuple[int | None, int | None]:
    """Évaluation (vue des Blancs) ramenée au point de vue d'un camp."""
    s = 1 if blancs else -1
    return (cp * s if cp is not None else None), (mate * s if mate is not None else None)


def bilan(f: dict, b: chess.Board, cp: int | None, mate: int | None, coups_joueur: int, promu: bool) -> dict:
    """Où en est la finale ? cp / mate : évaluation de Stockfish (vue des Blancs) de la position b.
    Renvoie {fini, reussi, message}."""
    joueur_blanc = f["camp"] == "blancs"
    moi = chess.WHITE if joueur_blanc else chess.BLACK
    c, m = _pour(cp, mate, joueur_blanc)
    if b.is_checkmate():
        if b.turn != moi:
            return {"fini": True, "reussi": f["objectif"] == "gagner", "message": "Échec et mat : bravo !"}
        return {"fini": True, "reussi": False, "message": "Tu es maté. Revois la méthode et recommence."}
    if b.is_game_over(claim_draw=True):
        if f["objectif"] == "annuler":
            return {"fini": True, "reussi": True, "message": "Nulle obtenue : objectif atteint !"}
        return {"fini": True, "reussi": False, "message": "Nulle : le gain a échappé (pat, répétition ou "
                                                         "50 coups). Recommence !"}
    if f["objectif"] == "gagner":
        if promu and (m is not None and m > 0 or (c is not None and c >= GAIN_CP)):
            return {"fini": True, "reussi": True, "message": "Pion promu avec une position gagnante : la suite, "
                                                              "c'est le mat que tu connais. Bravo !"}
        if (m is None or m < 0) and (c is None or c < PLUS_GAGNANT):
            return {"fini": True, "reussi": False, "message": "Stockfish ne voit plus de gain : la victoire a "
                                                              "échappé. Recommence, la méthode est rappelée."}
    else:
        if (m is not None and m < 0) or (c is not None and c <= -GAIN_ADVERSE):
            return {"fini": True, "reussi": False, "message": "Stockfish a trouvé le gain : la défense a cédé. "
                                                              "Recommence !"}
        if coups_joueur >= TENIR:
            return {"fini": True, "reussi": True, "message": f"Tu as tenu {TENIR} coups : la nulle est acquise !"}
    return {"fini": False, "reussi": False, "message": ""}
