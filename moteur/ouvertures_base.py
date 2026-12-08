"""Les ouvertures du catalogue (onglet « Ouvertures ») et du menu de l'échiquier libre. Classées comme dans
l'application : avec les Blancs (attaque), contre 1.e4 et contre 1.d4 (défense, avec les Noirs).

Chaque ligne est vérifiée par les tests : coups légaux, reconnue par le livre (base Lichess chess-openings),
noms uniques. Le nom affiché est le nom usuel en français ; le livre donne en plus son code ECO et ses variantes."""

from __future__ import annotations

ATTAQUE, CONTRE_E4, CONTRE_D4 = "Avec les Blancs", "Contre 1.e4", "Contre 1.d4"
CONTRE_AUTRES = "Contre les autres coups"  # les familles du livre contre 1.c4, 1.Cf3, 1.f4… (catalogue complet)

OUVERTURES = [
    # (groupe, nom, coups en notation anglaise SAN)
    # ---- avec les Blancs : 1.e4 e5
    (ATTAQUE, "Partie italienne", "e4 e5 Nf3 Nc6 Bc4"),
    (ATTAQUE, "Giuoco piano", "e4 e5 Nf3 Nc6 Bc4 Bc5 c3"),
    (ATTAQUE, "Gambit Evans", "e4 e5 Nf3 Nc6 Bc4 Bc5 b4"),
    (ATTAQUE, "Attaque Fegatello (Fried Liver)", "e4 e5 Nf3 Nc6 Bc4 Nf6 Ng5 d5 exd5 Nxd5 Nxf7"),
    (ATTAQUE, "Partie espagnole (Ruy Lopez)", "e4 e5 Nf3 Nc6 Bb5"),
    (ATTAQUE, "Espagnole, variante d'échange", "e4 e5 Nf3 Nc6 Bb5 a6 Bxc6"),
    (ATTAQUE, "Partie écossaise", "e4 e5 Nf3 Nc6 d4"),
    (ATTAQUE, "Gambit écossais", "e4 e5 Nf3 Nc6 d4 exd4 Bc4"),
    (ATTAQUE, "Partie des quatre cavaliers", "e4 e5 Nf3 Nc6 Nc3 Nf6"),
    (ATTAQUE, "Ouverture Ponziani", "e4 e5 Nf3 Nc6 c3"),
    (ATTAQUE, "Partie viennoise", "e4 e5 Nc3"),
    (ATTAQUE, "Gambit viennois", "e4 e5 Nc3 Nf6 f4"),
    (ATTAQUE, "Gambit du roi", "e4 e5 f4"),
    (ATTAQUE, "Gambit danois", "e4 e5 d4 exd4 c3"),
    (ATTAQUE, "Partie du centre", "e4 e5 d4 exd4 Qxd4"),
    (ATTAQUE, "Ouverture du fou", "e4 e5 Bc4"),
    # ---- avec les Blancs : contre les défenses à 1.e4
    (ATTAQUE, "Sicilienne Alapin", "e4 c5 c3"),
    (ATTAQUE, "Gambit Smith-Morra", "e4 c5 d4 cxd4 c3"),
    (ATTAQUE, "Sicilienne fermée", "e4 c5 Nc3 Nc6 g3"),
    (ATTAQUE, "Attaque Grand Prix", "e4 c5 Nc3 Nc6 f4"),
    (ATTAQUE, "Sicilienne Rossolimo", "e4 c5 Nf3 Nc6 Bb5"),
    (ATTAQUE, "Française, variante d'avance", "e4 e6 d4 d5 e5"),
    (ATTAQUE, "Française, variante Tarrasch", "e4 e6 d4 d5 Nd2"),
    (ATTAQUE, "Caro-Kann, variante d'avance", "e4 c6 d4 d5 e5"),
    (ATTAQUE, "Pirc, attaque autrichienne", "e4 d6 d4 Nf6 Nc3 g6 f4"),
    # ---- avec les Blancs : 1.d4
    (ATTAQUE, "Gambit dame", "d4 d5 c4"),
    (ATTAQUE, "Système de Londres", "d4 d5 Nf3 Nf6 Bf4"),
    (ATTAQUE, "Attaque Jobava-Londres", "d4 d5 Nc3 Nf6 Bf4"),
    (ATTAQUE, "Système Colle", "d4 d5 Nf3 Nf6 e3 e6 Bd3"),
    (ATTAQUE, "Attaque Trompowsky", "d4 Nf6 Bg5"),
    (ATTAQUE, "Attaque Torre", "d4 Nf6 Nf3 e6 Bg5"),
    (ATTAQUE, "Gambit Blackmar-Diemer", "d4 d5 e4 dxe4 Nc3"),
    (ATTAQUE, "Ouverture catalane", "d4 Nf6 c4 e6 g3"),
    (ATTAQUE, "Gambit dame, variante d'échange", "d4 d5 c4 e6 Nc3 Nf6 cxd5"),
    (ATTAQUE, "Est-indienne, variante Sämisch", "d4 Nf6 c4 g6 Nc3 Bg7 e4 d6 f3"),
    # ---- avec les Blancs : les autres premiers coups
    (ATTAQUE, "Ouverture anglaise", "c4"),
    (ATTAQUE, "Ouverture Réti", "Nf3 d5 c4"),
    (ATTAQUE, "Attaque est-indienne (KIA)", "Nf3 d5 g3"),
    (ATTAQUE, "Ouverture Bird", "f4"),
    (ATTAQUE, "Ouverture Larsen", "b3"),
    (ATTAQUE, "Ouverture hongroise", "g3"),

    # ---- contre 1.e4 : la sicilienne
    (CONTRE_E4, "Défense sicilienne (Najdorf)", "e4 c5 Nf3 d6 d4 cxd4 Nxd4 Nf6 Nc3 a6"),
    (CONTRE_E4, "Sicilienne Dragon", "e4 c5 Nf3 d6 d4 cxd4 Nxd4 Nf6 Nc3 g6"),
    (CONTRE_E4, "Sicilienne Dragon accéléré", "e4 c5 Nf3 Nc6 d4 cxd4 Nxd4 g6"),
    (CONTRE_E4, "Sicilienne classique", "e4 c5 Nf3 d6 d4 cxd4 Nxd4 Nf6 Nc3 Nc6"),
    (CONTRE_E4, "Sicilienne Scheveningen", "e4 c5 Nf3 d6 d4 cxd4 Nxd4 Nf6 Nc3 e6"),
    (CONTRE_E4, "Sicilienne Sveshnikov", "e4 c5 Nf3 Nc6 d4 cxd4 Nxd4 Nf6 Nc3 e5"),
    (CONTRE_E4, "Sicilienne Taimanov", "e4 c5 Nf3 e6 d4 cxd4 Nxd4 Nc6"),
    (CONTRE_E4, "Sicilienne Kan", "e4 c5 Nf3 e6 d4 cxd4 Nxd4 a6"),
    # ---- contre 1.e4 : 1...e5
    (CONTRE_E4, "Défense Petrov", "e4 e5 Nf3 Nf6"),
    (CONTRE_E4, "Défense Philidor", "e4 e5 Nf3 d6"),
    (CONTRE_E4, "Défense des deux cavaliers", "e4 e5 Nf3 Nc6 Bc4 Nf6"),
    (CONTRE_E4, "Espagnole, défense berlinoise", "e4 e5 Nf3 Nc6 Bb5 Nf6"),
    (CONTRE_E4, "Espagnole fermée", "e4 e5 Nf3 Nc6 Bb5 a6 Ba4 Nf6 O-O Be7"),
    (CONTRE_E4, "Attaque Marshall", "e4 e5 Nf3 Nc6 Bb5 a6 Ba4 Nf6 O-O Be7 Re1 b5 Bb3 O-O c3 d5"),
    (CONTRE_E4, "Gambit letton", "e4 e5 Nf3 f5"),
    (CONTRE_E4, "Gambit Stafford", "e4 e5 Nf3 Nf6 Nxe5 Nc6"),
    # ---- contre 1.e4 : les autres défenses
    (CONTRE_E4, "Défense française", "e4 e6 d4 d5"),
    (CONTRE_E4, "Française Winawer", "e4 e6 d4 d5 Nc3 Bb4"),
    (CONTRE_E4, "Française classique", "e4 e6 d4 d5 Nc3 Nf6"),
    (CONTRE_E4, "Défense Caro-Kann", "e4 c6 d4 d5"),
    (CONTRE_E4, "Caro-Kann classique", "e4 c6 d4 d5 Nc3 dxe4 Nxe4 Bf5"),
    (CONTRE_E4, "Défense scandinave", "e4 d5 exd5 Qxd5"),
    (CONTRE_E4, "Scandinave moderne", "e4 d5 exd5 Nf6"),
    (CONTRE_E4, "Défense Pirc", "e4 d6 d4 Nf6 Nc3 g6"),
    (CONTRE_E4, "Défense moderne", "e4 g6"),
    (CONTRE_E4, "Défense Alekhine", "e4 Nf6"),
    (CONTRE_E4, "Défense Nimzowitsch", "e4 Nc6"),
    (CONTRE_E4, "Défense Owen", "e4 b6"),

    # ---- contre 1.d4 : 1...d5
    (CONTRE_D4, "Gambit dame refusé", "d4 d5 c4 e6"),
    (CONTRE_D4, "Gambit dame accepté", "d4 d5 c4 dxc4"),
    (CONTRE_D4, "Défense slave", "d4 d5 c4 c6"),
    (CONTRE_D4, "Défense semi-slave", "d4 d5 c4 c6 Nc3 Nf6 Nf3 e6"),
    (CONTRE_D4, "Défense Tarrasch", "d4 d5 c4 e6 Nc3 c5"),
    (CONTRE_D4, "Défense Ragozine", "d4 d5 c4 e6 Nc3 Nf6 Nf3 Bb4"),
    (CONTRE_D4, "Contre-gambit Albin", "d4 d5 c4 e5"),
    (CONTRE_D4, "Défense Tchigorine", "d4 d5 c4 Nc6"),
    # ---- contre 1.d4 : les défenses indiennes
    (CONTRE_D4, "Défense est-indienne", "d4 Nf6 c4 g6 Nc3 Bg7 e4 d6"),
    (CONTRE_D4, "Défense nimzo-indienne", "d4 Nf6 c4 e6 Nc3 Bb4"),
    (CONTRE_D4, "Défense ouest-indienne", "d4 Nf6 c4 e6 Nf3 b6"),
    (CONTRE_D4, "Défense bogo-indienne", "d4 Nf6 c4 e6 Nf3 Bb4"),
    (CONTRE_D4, "Défense Grünfeld", "d4 Nf6 c4 g6 Nc3 d5"),
    (CONTRE_D4, "Défense vieille-indienne", "d4 Nf6 c4 d6"),
    (CONTRE_D4, "Gambit Benko", "d4 Nf6 c4 c5 d5 b5"),
    (CONTRE_D4, "Benoni moderne", "d4 Nf6 c4 c5 d5 e6 Nc3 exd5 cxd5 d6"),
    (CONTRE_D4, "Gambit Budapest", "d4 Nf6 c4 e5"),
    # ---- contre 1.d4 : les autres
    (CONTRE_D4, "Défense hollandaise", "d4 f5"),
    (CONTRE_D4, "Hollandaise Leningrad", "d4 f5 c4 Nf6 g3 g6"),
    (CONTRE_D4, "Hollandaise Stonewall", "d4 f5 c4 Nf6 g3 e6 Bg2 Be7 Nf3 O-O O-O d5"),
    (CONTRE_D4, "Gambit Englund", "d4 e5"),
]
