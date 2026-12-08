"""
Plan de la semaine : 20 à 30 minutes par jour, choisies d'après le profil (fautes qui reviennent, phase la plus
faible, ouvertures, finales pas encore réussies). Le plan est fixé pour la semaine (lundi à dimanche) et garde les
tâches cochées ; il est refait la semaine suivante avec les nouvelles données.
"""

from __future__ import annotations

from datetime import date

JOURS = ["Lundi", "Mardi", "Mercredi", "Jeudi", "Vendredi", "Samedi", "Dimanche"]


def semaine(d: date | None = None) -> str:
    a, s, _ = (d or date.today()).isocalendar()
    return f"{a}-S{s:02d}"


def generer(sem: str, profil: dict, repertoire: dict, finales: list[dict], fiche_motif: dict | None) -> dict:
    """profil : progres.profil.profil ; repertoire : ouvertures.repertoire ; finales : liste avec « reussie » ;
    fiche_motif : {id, titre} de la fiche qui parle de la faute la plus fréquente (ou None)."""
    jours: list[list[dict]] = [[] for _ in JOURS]
    ex = profil["exercices"]
    a_finir = [f for f in finales if not f.get("reussie")] or finales
    finale = iter(sorted(a_finir, key=lambda f: f["niveau"]))

    def tache(j: int, titre: str, detail: str, action: dict, minutes: int) -> None:
        jours[j].append({"id": f"{j}-{len(jours[j])}", "titre": titre, "detail": detail, "action": action,
                         "minutes": minutes, "fait": False})

    def finale_suivante(j: int) -> None:
        f = next(finale, None)
        if f:
            tache(j, f"Finale : {f['titre']}", "Lis la méthode, puis joue-la contre Stockfish jusqu'à réussir.",
                  {"type": "finale", "id": f["id"]}, 15)

    def ouverture(j: int, couleur: str) -> None:
        fams = [g for g in repertoire.get(couleur, []) if g.get("etiquette")]
        if not fams:
            tache(j, f"Ouverture avec les {couleur}", "Choisis une ouverture et entraîne-toi sur ses lignes "
                  "principales.", {"type": "ouverture", "couleur": couleur}, 15)
            return
        # la plus jouée, sauf si une autre (≥ 2 parties) a un score nettement moins bon
        g = fams[0]
        faibles = [x for x in fams if x["parties"] >= 2 and x["score"] <= 40]
        if faibles:
            g = min(faibles, key=lambda x: x["score"])
        pourquoi = (f"ton score y est de {g['score']} %" if g in faibles else f"ton ouverture la plus jouée "
                    f"({g['parties']} parties)")
        tache(j, f"Ouverture : {g['famille']} ({couleur})", f"Entraîne-toi sur ses lignes : {pourquoi}.",
              {"type": "ouverture", "famille_en": g["famille_en"], "couleur": couleur}, 15)

    # chaque jour : les exercices (répétition espacée)
    for j in range(7):
        if ex["total"]:
            tache(j, "Exercices du jour", "Retrouve les bons coups dans les positions où tu t'es trompé.",
                  {"type": "exercices"}, 10)
    # lundi : la faute qui revient le plus
    if profil["motifs"]:
        m = profil["motifs"][0]
        detail = f"Ta faute la plus fréquente : {m['libelle']} ({m['fois']} fois)."
        if fiche_motif:
            tache(0, f"Lire : {fiche_motif['titre']}", detail, {"type": "fiche", "id": fiche_motif["id"]}, 10)
        tache(0, "Exercices sur ce motif", detail, {"type": "exercices", "motif": m["motif"]}, 10)
    else:
        finale_suivante(0)
    # mardi : la phase la plus faible
    faible = profil.get("phase_faible")
    if faible == "ouverture":
        ouverture(1, "blancs")
    elif faible == "milieu":
        tache(1, "Milieu de partie : tactique", "Tes erreurs viennent surtout du milieu de partie : avant chaque "
              "coup, cherche les échecs, prises et menaces des deux camps.", {"type": "exercices"}, 15)
    else:
        finale_suivante(1)
    ouverture(2, "blancs")
    finale_suivante(3)
    # vendredi : revoir une partie
    revoir = (profil["non_converties"] or [None])[-1]
    if revoir:
        tache(4, "Revoir une partie gagnante non gagnée", "Où l'avantage a-t-il filé ? Regarde la courbe et les "
              "moments clés.", {"type": "partie", "id": revoir["id"]}, 15)
    else:
        tache(4, "Revoir ta dernière partie", "Débrief : les moments clés et ce que Niran en dit.",
              {"type": "parties"}, 15)
    tache(5, "Jouer 2 parties", "Cadence conseillée : 15 min + 10 s, pour avoir le temps de vérifier chaque coup. "
          "Importe-les ensuite pour le débrief.", {"type": "jouer"}, 40)
    ouverture(6, "noirs")
    tache(6, "Bilan de la semaine", "Regarde ton profil : qu'est-ce qui a progressé ?", {"type": "profil"}, 5)
    return {"semaine": sem, "jours": [{"jour": JOURS[j], "taches": t} for j, t in enumerate(jours)]}
