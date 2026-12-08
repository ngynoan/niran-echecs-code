"""
Installation des composants depuis l'application (comme installer.py, mais avec un bouton) : Stockfish, Niran
(moteur llama.cpp + Gemma 4), Maia (lc0 + réseaux) et EmbeddingGemma (recherche par le sens dans la bibliothèque).

Une copie installée chez un ami arrive avec un dossier data/ vide : l'application lui propose ces téléchargements
au premier lancement. Rien n'est téléchargé sans un clic du joueur ; chaque fichier est vérifié par SHA-256
(telechargement.py) et un fichier abîmé n'est jamais utilisé.
"""

from __future__ import annotations

import threading
from typing import Callable

import niran_client
from config import NIRAN_DIR
from moteur import maia, stockfish
from rag import embeddings

# Dans l'ordre d'installation : Stockfish d'abord (sans lui, rien n'est jugé).
COMPOSANTS = [
    {"id": "stockfish", "nom": "Stockfish", "role": "le juge : il note chaque coup"},
    {"id": "niran", "nom": "Niran", "role": "ton IA : elle explique les coups (moteur + Gemma 4)"},
    {"id": "maia", "nom": "Maia", "role": "l'adversaire qui joue comme un humain"},
    {"id": "bibliotheque", "nom": "Bibliothèque", "role": "la recherche par le sens dans les fiches"},
]
ERREURS = (stockfish.StockfishError, niran_client.NiranError, maia.MaiaError, embeddings.EmbeddingError, OSError)


def _modules() -> dict:
    """installe(), taille et installation de chaque composant (lu à chaque appel : les tests les remplacent)."""
    return {
        "stockfish": (stockfish.installed, lambda: stockfish.RELEASE["size"], lambda p: stockfish.install(p(None))),
        "niran": (niran_client.installed, niran_client.install_size, niran_client.install),
        "maia": (maia.installed, maia.install_size, maia.install),
        "bibliotheque": (lambda: (NIRAN_DIR / embeddings.MODEL["name"]).exists(),
                         lambda: embeddings.MODEL["size"], lambda p: embeddings.install(p(None))),
    }


_lock = threading.Lock()
_etat = {"etat": "rien", "composant": "", "fichier": "", "fait": 0, "total": 0, "erreur": ""}


def liste() -> dict:
    """Ce qui est installé, ce qui manque (et sa taille), et l'installation en cours."""
    mods = _modules()
    out = []
    for c in COMPOSANTS:
        installe, taille, _ = mods[c["id"]]
        ok = bool(installe())
        out.append({**c, "installe": ok, "taille": 0 if ok else int(taille())})
    with _lock:
        en_cours = dict(_etat)
    return {"composants": out, "manque": sum(c["taille"] for c in out), "tout": all(c["installe"] for c in out),
            "installation": en_cours}


def _regler(**kw) -> None:
    with _lock:
        _etat.update(kw)


def lancer(apres: Callable[[], None] | None = None) -> dict:
    """Installe en arrière-plan tout ce qui manque (une seule installation à la fois)."""
    with _lock:
        if _etat["etat"] == "en_cours":
            return dict(_etat)
        _etat.update(etat="en_cours", composant="", fichier="", fait=0, total=0, erreur="")
    threading.Thread(target=_installer, args=(apres,), daemon=True, name="composants").start()
    return dict(_etat)


def _installer(apres: Callable[[], None] | None) -> None:
    mods = _modules()
    for c in COMPOSANTS:
        installe, _, installer = mods[c["id"]]
        if installe():
            continue
        _regler(composant=c["id"], fichier="", fait=0, total=0)

        def progres(fichier: str | None):
            _regler(fichier=fichier or "")
            return lambda fait, total: _regler(fait=int(fait), total=int(total))

        try:
            installer(progres)
        except ERREURS as e:
            _regler(etat="erreur", erreur=str(e))
            return
    _regler(etat="fini", composant="", fichier="", fait=0, total=0)
    if apres:
        try:
            apres()
        except Exception as e:  # noqa: BLE001 - l'installation est faite : la suite peut attendre le prochain lancement
            print("Après l'installation :", e)
