"""
Crée « Niran Echecs - Installation.exe » dans le dossier Téléchargements, à donner à des amis : un vrai
installateur Windows (Suivant -> Installer, icônes Bureau et menu Démarrer, désinstallation dans Paramètres >
Applications). L'application compilée est incluse : l'ami n'a rien d'autre à installer. Au premier lancement,
elle lui propose de télécharger Stockfish, Niran et Maia (bouton « Installer », fichiers vérifiés par SHA-256).

Seuls l'application compilée et les fiches sont copiées : JAMAIS le dossier data/ (tes parties, ton compte, ta
base, Niran déjà téléchargée). La copie contient partage.json : elle ne suit aucun compte Chess.com tant que l'ami
n'a pas lié le sien, et elle cherche ses mises à jour sur GitHub (majauto.py).

Mises à jour automatiques (comme Discord) : avec GitHub CLI connecté (« gh auth login », une fois), chaque
lancement publie la nouvelle version sur le dépôt public gratuit <ton-compte>/niran-echecs ; les copies déjà
installées la proposent au démarrage suivant.

Outils gratuits utilisés : PyInstaller et Inno Setup (jrsoftware.org).
    python -m outils.partager                       crée l'installateur et publie la mise à jour
    python -m outils.partager "Nouveautés…"         avec un petit message dans la fenêtre de mise à jour
    python -m outils.partager --sans-publier        crée seulement l'installateur (rien n'est envoyé)
    python -m outils.partager --publier             publie tel quel l'installateur créé avec --sans-publier
    python -m outils.partager --langues             un installateur par langue (version.txt), pour les salons Discord

Numéros de version : 1.0 pour la première, puis 1.1, 1.2… (version.txt garde la dernière distribuée ; GitHub est
consulté aussi, la plus récente des deux compte).
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import majauto
from config import NO_WINDOW
from outils import compiler

RACINE = Path(__file__).resolve().parent.parent   # la racine du projet (ce fichier est dans outils/)
SCRIPT_INNO = Path(__file__).resolve().parent / "installateur.iss"
NOM_INSTALLATEUR = "Niran Echecs - Installation.exe"   # écrit par installateur.iss (OutputBaseFilename)
DEPOT_NOM = "niran-echecs"                            # dépôt GitHub public (gratuit) des mises à jour
PARTAGE_DIR = RACINE / "partage"                      # fichiers temporaires (ignorés, effacés à la fin)
VERSION_FICHIER = RACINE / "version.txt"              # numéro de la dernière version distribuée (1.0, 1.1…)
STAGE = PARTAGE_DIR / "installation"                  # ce qui sera installé chez l'ami


def etape(texte: str) -> None:
    print(f"- {texte}", flush=True)


def iscc() -> Path:
    """Compilateur d'Inno Setup."""
    for racine in (os.environ.get("LOCALAPPDATA", "") + r"\Programs", os.environ.get("ProgramFiles(x86)", ""),
                   os.environ.get("ProgramFiles", "")):
        exe = Path(racine) / "Inno Setup 6" / "ISCC.exe"
        if racine and exe.exists():
            return exe
    sys.exit("Inno Setup (gratuit) n'est pas installé. Installe-le avec :\n"
             "  winget install -e --id JRSoftware.InnoSetup --scope user\npuis relance partager.bat.")


def dossier_telechargements() -> Path:
    """Le dossier Téléchargements de Windows (même s'il a été déplacé)."""
    try:
        import winreg
        cle = r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders"
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, cle) as k:
            valeur = winreg.QueryValueEx(k, "{374DE290-123F-4565-9164-39C4925E467B}")[0]
        return Path(os.path.expandvars(valeur))
    except OSError:
        return Path.home() / "Downloads"


def preparer(version: str, depot: str) -> None:
    """Le dossier installé chez l'ami : l'application compilée, les fiches et partage.json."""
    etape("Compilation de l'application (PyInstaller, 1 à 3 minutes)…")
    compiler.compiler(STAGE)
    etape("Ajout des fiches et de la version…")
    shutil.copytree(RACINE / "fiches", STAGE / "fiches", ignore=shutil.ignore_patterns("__pycache__", "*.tmp"))
    # version installée + dépôt GitHub où la copie cherche ses mises à jour (majauto.py)
    (STAGE / "partage.json").write_text(json.dumps({"partage": True, "version": version, "depot": depot}),
                                        encoding="utf-8")
    interdit = [p for p in STAGE.rglob("*") if p.is_dir() and p.name == "data"]
    if interdit:  # garde-fou : tes données ne partent jamais
        raise RuntimeError(f"Un dossier data/ s'est glissé dans l'installation : {interdit[0]}")


LANGUES_INSTALLATEUR = ("fr", "en", "de", "nl", "es", "pt", "ru", "zh", "ja")  # = i18n.LANGUES
SETUP_LANGUE = {"zh": "en"}  # Inno Setup n'a pas de traduction chinoise officielle : fenêtres en anglais


def nom_installateur_langue(langue: str) -> str:
    """« Niran-Echecs-Installation-ja.exe » : installateur dans cette langue, application dans cette langue."""
    return f"Niran-Echecs-Installation-{langue}.exe"


def _iscc(compilateur: Path, version: str, depot: str, sortie: Path, *options: str) -> None:
    infos = [f"/DPUBLISHER={depot.split('/')[0]}", f"/DURL=https://github.com/{depot}"] if depot else []
    subprocess.run([str(compilateur), "/Q", f"/DSTAGE={STAGE}", f"/DOUT={sortie}", f"/DVERSION={version}", *infos,
                    *options, str(SCRIPT_INNO)], check=True, creationflags=NO_WINDOW)


def construire(version: str, depot: str, sortie: Path) -> Path:
    compilateur = iscc()
    preparer(version, depot)
    etape("Création de l'installateur (compression, environ 1 minute)…")
    sortie.mkdir(parents=True, exist_ok=True)
    _iscc(compilateur, version, depot, sortie)
    shutil.rmtree(PARTAGE_DIR, ignore_errors=True)
    return sortie / NOM_INSTALLATEUR


def construire_langues(version: str, depot: str, sortie: Path,
                       langues: tuple[str, ...] = LANGUES_INSTALLATEUR) -> list[Path]:
    """Un installateur par langue (à poster dans le salon de chaque langue) : ses fenêtres sont dans cette langue,
    sans question, et l'application s'ouvre dans cette langue au premier lancement (langue.ini). Même programme
    et même version que l'installateur publié : les mises à jour automatiques fonctionnent pareil."""
    compilateur = iscc()
    preparer(version, depot)
    sortie.mkdir(parents=True, exist_ok=True)
    chemins = []
    try:
        for langue in langues:
            etape(f"Installateur en {langue} (compression, environ 1 minute)…")
            nom = nom_installateur_langue(langue)
            _iscc(compilateur, version, depot, sortie, f"/DLANGUE_SETUP={SETUP_LANGUE.get(langue, langue)}",
                  f"/DLANGUE_APP={langue}", f"/F{nom.removesuffix('.exe')}")
            chemins.append(sortie / nom)
    finally:
        shutil.rmtree(PARTAGE_DIR, ignore_errors=True)
    return chemins


# --------------------------------------------------------------------------
# Publication des mises à jour sur GitHub (gratuit) avec GitHub CLI (« gh »)
# --------------------------------------------------------------------------
def gh_exe() -> str | None:
    trouve = shutil.which("gh")
    if trouve:
        return trouve
    local = Path(os.environ.get("LOCALAPPDATA", "")) / "Microsoft" / "WinGet" / "Packages"
    for exe in [*local.glob("GitHub.cli_*/bin/gh.exe"), Path(os.environ.get("ProgramFiles", "")) / "GitHub CLI" / "gh.exe"]:
        if exe.exists():
            return str(exe)
    return None


def gh(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run([gh_exe(), *args], capture_output=True, text=True, encoding="utf-8",
                          creationflags=NO_WINDOW)


def compte_github() -> str:
    """Nom du compte GitHub connecté avec « gh auth login » ("" si gh n'est pas prêt)."""
    if not gh_exe():
        return ""
    out = gh("api", "user", "--jq", ".login")
    return out.stdout.strip() if out.returncode == 0 else ""


def publier(exe: Path, version: str, depot: str, notes: str) -> None:
    """Publie l'installateur comme nouvelle version : les copies installées la proposeront au démarrage."""
    if gh("repo", "view", depot).returncode != 0:
        etape(f"Création du dépôt public {depot} (une seule fois)…")
        out = gh("repo", "create", depot, "--public", "--add-readme",
                 "--description", "Mises à jour de l'application Niran Échecs (coach d'échecs local et gratuit)")
        if out.returncode != 0:
            raise RuntimeError(out.stderr.strip())
    etape("Publication de la mise à jour sur GitHub…")
    fichier = PARTAGE_DIR / majauto.ASSET  # nom fixe, sans espaces, cherché par l'application
    fichier.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(exe, fichier)
    sha = hashlib.sha256(fichier.read_bytes()).hexdigest()
    out = gh("release", "create", f"v{version}", str(fichier), "--repo", depot, "--title", f"Version {version}",
             "--notes", f"{notes}\n\nsha256: {sha}".strip(), "--latest")
    shutil.rmtree(PARTAGE_DIR, ignore_errors=True)
    if out.returncode != 0:
        raise RuntimeError(out.stderr.strip())


# --------------------------------------------------------------------------
# Numéro de version : 1.0 pour la première, puis 1.1, 1.2… (version.txt garde la dernière distribuée)
# --------------------------------------------------------------------------
PREMIERE = "1.0"


def _cle(v: str) -> tuple[int, ...]:
    return tuple(int(x) for x in re.findall(r"\d+", v))


def suivante(v: str) -> str:
    """1.0 -> 1.1 -> … -> 1.9 -> 1.10 (comparées nombre par nombre : 1.10 vient bien après 1.9)."""
    majeur, mineur = (_cle(v) + (0, 0))[:2]
    return f"{majeur}.{mineur + 1}"


def derniere_publiee(depot: str) -> str:
    """Le numéro de la dernière version publiée sur GitHub ("" si aucune, ou si GitHub ne répond pas)."""
    if not (depot and gh_exe()):
        return ""
    out = gh("release", "view", "--repo", depot, "--json", "tagName", "--jq", ".tagName")
    v = out.stdout.strip().lstrip("vV") if out.returncode == 0 else ""
    return v if re.fullmatch(r"\d+(\.\d+)*", v) else ""


def prochaine_version(depot: str) -> str:
    """La version qui suit la plus récente de version.txt et de GitHub ; 1.0 s'il n'y en a encore aucune.
    (Une ancienne version datée, 2026.12.08.1300, n'a jamais été distribuée : elle est ignorée.)"""
    connues = [v for v in (VERSION_FICHIER.read_text(encoding="utf-8").strip() if VERSION_FICHIER.exists() else "",
                           derniere_publiee(depot)) if v and _cle(v)[:1] < (1000,)]
    return suivante(max(connues, key=_cle)) if connues else PREMIERE


def publier_existant(depot: str, notes: str) -> int:
    """--publier : publie tel quel l'installateur déjà créé (celui des Téléchargements, version de version.txt)."""
    chemin = dossier_telechargements() / NOM_INSTALLATEUR
    version = VERSION_FICHIER.read_text(encoding="utf-8").strip() if VERSION_FICHIER.exists() else ""
    if not (depot and version and chemin.exists()):
        print("Rien à publier : il faut GitHub connecté (gh auth login) et un installateur créé avec "
              "« python -m outils.partager --sans-publier ».")
        return 1
    if derniere_publiee(depot) and _cle(derniere_publiee(depot)) >= _cle(version):
        print(f"La version {version} (ou une plus récente) est déjà publiée.")
        return 1
    try:
        publier(chemin, version, depot, notes)
    except RuntimeError as e:
        print(f"La publication sur GitHub a échoué ({e}).")
        return 1
    print(f"Version {version} publiée : https://github.com/{depot}/releases/latest")
    return 0


def installateurs_langues(depot: str) -> int:
    """--langues : un installateur par langue pour la version déjà distribuée (version.txt). Rien n'est publié."""
    version = VERSION_FICHIER.read_text(encoding="utf-8").strip() if VERSION_FICHIER.exists() else ""
    if not version:
        print("Aucune version distribuée (version.txt) : crée d'abord l'installateur avec « python -m outils.partager ».")
        return 1
    sortie = dossier_telechargements() / "Niran Echecs - installateurs par langue"
    try:
        chemins = construire_langues(version, depot, sortie)
    except (subprocess.CalledProcessError, RuntimeError, OSError) as e:
        print(f"La création des installateurs a échoué ({e}).")
        return 1
    print(f"\nVersion {version}, un installateur par langue (rien n'est publié) :")
    for c in chemins:
        print(f"  {c.name}  ({c.stat().st_size / 1e6:.1f} Mo)")
    if not os.environ.get("NIRAN_SANS_DOSSIER"):
        os.startfile(sortie)
    return 0


def main(args: list[str]) -> int:
    sans_publier = "--sans-publier" in args
    notes = " ".join(a for a in args if not a.startswith("--")).strip()
    compte = compte_github()
    depot = f"{compte}/{DEPOT_NOM}" if compte else ""
    if "--publier" in args:
        return publier_existant(depot, notes)
    if "--langues" in args:
        return installateurs_langues(depot)
    version = prochaine_version(depot)
    if not compte and not sans_publier:
        print("ATTENTION : GitHub n'est pas configuré. Sans lui, cette version ne pourra JAMAIS se mettre à jour\n"
              "toute seule chez tes amis. Une seule fois : crée un compte gratuit sur https://github.com, puis dans\n"
              "un terminal tape :  gh auth login   (GitHub.com, HTTPS, connexion par le navigateur).\n")
        if input("Créer quand même un installateur sans mises à jour ? (o/N) ").strip().lower() not in ("o", "oui"):
            print("Annulé : configure GitHub puis relance partager.bat.")
            return 1
    try:
        chemin = construire(version, depot, dossier_telechargements())
    except (subprocess.CalledProcessError, RuntimeError, OSError) as e:
        print(f"La création de l'installateur a échoué ({e}).")
        return 1
    print(f"\nPrêt à partager : {chemin}  ({chemin.stat().st_size / 1e6:.0f} Mo, version {version})")
    VERSION_FICHIER.write_text(version + "\n", encoding="utf-8")  # la prochaine sera la suivante
    if depot and sans_publier:
        print(f"Pas encore publiée : « python -m outils.partager --publier » publiera la version {version} telle quelle.")
    if depot and not sans_publier:
        try:
            publier(chemin, version, depot, notes)
            print("Mise à jour publiée : les amis qui ont déjà l'application la verront au prochain démarrage "
                  "(bouton « Mettre à jour »).\n\nLien à envoyer aux nouveaux amis (plutôt que le fichier : Discord "
                  f"n'affiche pas d'avertissement) :\n  https://github.com/{depot}/releases/latest")
        except RuntimeError as e:
            print(f"\nATTENTION : la publication sur GitHub a échoué ({e}).\nRelance partager.bat pour réessayer.")
            return 1
    if not os.environ.get("NIRAN_SANS_DOSSIER"):
        os.startfile(chemin.parent)  # ouvre le dossier pour l'envoyer facilement
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
