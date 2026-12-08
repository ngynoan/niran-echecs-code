"""Installe ce qu'il faut au coach d'échecs, dans son dossier data/ (téléchargements vérifiés par SHA-256) :
Stockfish, puis Niran (moteur llama.cpp + Gemma 4), puis Maia (lc0 + réseaux), puis EmbeddingGemma (bibliothèque).
Lancer depuis la racine du projet : python -m outils.installer  (--stockfish-seul possible)"""

from __future__ import annotations

import sys

import niran_client
from moteur import maia, stockfish
from rag import embeddings


def progress(label: str):
    print(f"  {label}")
    last = [-1]

    def show(done: int, total: int) -> None:
        if done * 10 // total != last[0]:
            last[0] = done * 10 // total
            print(f"    {done * 100 // total} %  ({done / 1e6:.0f} / {total / 1e6:.0f} Mo)")
    return show


def main() -> int:
    if stockfish.installed():
        print(f"Stockfish : déjà installé ({stockfish.find_exe()})")
    else:
        print("Stockfish : téléchargement (vérifié par SHA-256)…")
        try:
            print(f"Stockfish installé : {stockfish.install(progress(stockfish.RELEASE['name']))}")
        except stockfish.StockfishError as e:
            print(f"ERREUR : {e}")
            return 1
    if "--stockfish-seul" in sys.argv:
        return 0
    if niran_client.installed():
        print("Niran : déjà installée")
    else:
        print(f"Niran : téléchargement d'environ {niran_client.install_size() / 1e9:.1f} Go "
              f"(moteur {niran_client.variant().upper()} + Gemma 4), vérifié par SHA-256…")
        try:
            niran_client.install(progress)
        except niran_client.NiranError as e:
            print(f"ERREUR : {e}")
            return 1
        print("Niran installée.")
    if maia.installed():
        print("Maia : déjà installée")
    else:
        print(f"Maia (adversaire qui joue comme un humain) : téléchargement de {maia.install_size() / 1e6:.0f} Mo "
              "(lc0 + 9 niveaux, de 1100 à 1900), vérifié par SHA-256…")
        try:
            maia.install(progress)
        except maia.MaiaError as e:
            print(f"ERREUR : {e}")
            return 1
        print("Maia installée.")
    if embeddings.installed():
        print("Bibliothèque (EmbeddingGemma) : déjà installée")
        return 0
    print(f"Bibliothèque : téléchargement d'EmbeddingGemma ({embeddings.MODEL['size'] / 1e6:.0f} Mo, "
          "recherche par le sens dans les fiches)…")
    try:
        embeddings.install(progress)
    except embeddings.EmbeddingError as e:
        print(f"ERREUR : {e}  (le coach marche quand même, avec la recherche par étiquettes et mots)")
        return 1
    print("EmbeddingGemma installé.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
