"""Niran (l'IA locale) vue du serveur : son réveil en arrière-plan, son état pour la page, les explications déjà
données (gardées pour les 👍/👎) et le verrou qui ne lui pose qu'une question à la fois."""

from __future__ import annotations

import threading

import niran_client

verrou = threading.Lock()          # une seule question à la fois (le moteur n'a qu'une place)
_reveil = {"en_cours": False, "erreur": ""}
_explications: dict[tuple, dict] = {}

ATTENTE = "Niran se réveille (30 s à 2 min la première fois)…"


def reveiller() -> None:
    """Charge Niran en mémoire en arrière-plan (30 s à 2 min la première fois)."""
    if _reveil["en_cours"] or not niran_client.installed():
        return
    _reveil.update(en_cours=True, erreur="")

    def run():
        try:
            for _ in niran_client.wait_ready():
                pass
        except niran_client.NiranError as e:
            _reveil["erreur"] = str(e)
        finally:
            _reveil["en_cours"] = False

    threading.Thread(target=run, daemon=True).start()


def etat() -> dict:
    st = niran_client.status()
    return {"installee": st["installed"], "prete": st["running"],
            "reveil": _reveil["en_cours"] or st["loading"], "erreur": _reveil["erreur"]}


def explication(cle: tuple) -> dict | None:
    return _explications.get(cle)


def garder(cle: tuple, reponse: dict) -> None:
    _explications[cle] = reponse


def oublier(cle: tuple) -> None:
    _explications.pop(cle, None)
