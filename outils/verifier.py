"""Vérification du socle : Stockfish évalue une position, Maia joue un coup et Niran répond depuis ce projet.
Lancer depuis la racine du projet : python -m outils.verifier   (--sans-niran : Stockfish seulement)"""

from __future__ import annotations

import sys
import time

import chess

import niran_client
from moteur import maia, stockfish

FEN = "r1bqkbnr/pppp1ppp/2n5/4p3/2B1P3/5N2/PPPP1PPP/RNBQK2R b KQkq - 3 3"  # Italienne, les Noirs jouent


def check_stockfish() -> bool:
    with stockfish.Engine() as eng:
        t0 = time.time()
        lines = eng.analyse(FEN, depth=18, multipv=3)
        board = chess.Board(FEN)
        print(f"{eng.name} — profondeur {lines[0].depth} en {time.time() - t0:.1f} s")
        for ln in lines:
            ev = f"mat en {ln.mate}" if ln.mate is not None else f"{ln.cp / 100:+.2f}"
            print(f"  {board.san(chess.Move.from_uci(ln.best)):6} {ev}")
        mate = eng.analyse("6k1/5ppp/8/8/8/8/8/R5K1 w - - 0 1", depth=10)[0]  # mat du couloir
        print(f"  Mat en 1 trouvé : {mate.best} (mat en {mate.mate})")
        return mate.best == "a1a8" and mate.mate == 1


def check_maia() -> bool:
    if not maia.installed():
        print("Maia : pas encore installée (python -m outils.installer)")
        return False
    with maia.Maia() as m:
        b = chess.Board()
        b.push_uci("e2e4")
        p = m.probabilites(b, 1500)
        top = sorted(p.items(), key=lambda kv: -kv[1])[:3]
        print("Maia 1500 après 1.e4 : " + ", ".join(f"{b.san(chess.Move.from_uci(u))} {v:.0f} %" for u, v in top))
        return set(p) == {mv.uci() for mv in b.legal_moves} and m.coup(b, 1500) in p


def check_niran() -> bool:
    if not niran_client.installed():
        raise niran_client.NiranError("pas encore installée (python -m outils.installer)")
    for msg in niran_client.wait_ready():
        print(msg)
    t0 = time.time()
    rep = niran_client.chat_json(
        [{"role": "system", "content": "Tu es Niran, coach d'échecs. Tu réponds en JSON."},
         {"role": "user", "content": "Faits calculés : après 1.e4, le pion e4 contrôle d5 et f5 et libère le "
                                     "Fou f1 et la Dame. Explique en une phrase ce que ce coup apporte."}],
        {"type": "object", "properties": {"apporte": {"type": "string"}}, "required": ["apporte"]}, 200)
    print(f"Niran ({time.time() - t0:.1f} s) : {rep['apporte']}")
    return bool(rep["apporte"].strip())


def main() -> int:
    ok = check_stockfish()
    print("Stockfish :", "OK" if ok else "ÉCHEC")
    ok_m = check_maia()
    print("Maia :", "OK" if ok_m else "ÉCHEC")
    ok = ok and ok_m
    if "--sans-niran" in sys.argv:
        return 0 if ok else 1
    try:
        ok_n = check_niran()
    except niran_client.NiranError as e:
        print(f"Niran : {e}")
        ok_n = False
    finally:
        niran_client.stop()
    print("Niran :", "OK" if ok_n else "ÉCHEC")
    return 0 if ok and ok_n else 1


if __name__ == "__main__":
    sys.exit(main())
