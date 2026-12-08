"""Serveur local de Niran Échecs (Flask), utilisé par la fenêtre de l'application (desktop.py).

- application.py : l'application Flask et les protections du serveur local ;
- services.py : Stockfish, Maia, base et bibliothèque, parties, compte, exercices, garde fair-play ;
- requete.py / plateau.py : lecture des requêtes de la page, description d'une position ;
- niran.py : état et réveil de Niran, explications gardées ;
- routes/ : l'API, un module par domaine."""

from serveur.application import PORT, app
from serveur.services import fermer

__all__ = ["PORT", "app", "fermer"]
