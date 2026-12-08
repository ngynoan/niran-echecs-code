"""Compile Niran Échecs en application Windows : « Niran Echecs\\Niran Échecs.exe » (PyInstaller, sans console).

    python -m outils.compiler                  (depuis la racine du projet ; --sans-raccourci possible)

- Le programme (Python, Flask, pywebview, l'interface templates/ + static/, le livre d'ouvertures) est dans
  « Niran Echecs\\ » ; plus besoin de Python pour lancer l'application.
- Les données restent dans le dossier du projet : data/ (Stockfish, Niran, Maia, base, avatar…) et fiches/.
  L'application les retrouve en remontant depuis son dossier (config._dossier_application).
- Un raccourci « Niran Échecs » est créé sur le Bureau et dans le menu Démarrer.
- Après une modification du code ou de l'interface : relancer « python -m outils.compiler ».
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent   # la racine du projet (ce fichier est dans outils/)
NOM = "Niran Échecs"
DOSSIER = RACINE / "Niran Echecs"           # l'application compilée
TRAVAIL = RACINE / "build"                  # fichiers temporaires de PyInstaller
ICONE = RACINE / "static" / "niran.ico"
SEP = os.pathsep


def compiler(dossier: Path = DOSSIER) -> Path:
    """Compile dans « dossier » (par défaut l'application de ce PC ; partager.py en donne un autre)."""
    import PyInstaller.__main__  # outil de compilation (pip install pyinstaller)

    if dossier.exists():
        shutil.rmtree(dossier)
    dossier.parent.mkdir(parents=True, exist_ok=True)
    PyInstaller.__main__.run([
        str(RACINE / "desktop.py"), "--name", NOM, "--icon", str(ICONE), "--windowed", "--noconfirm", "--clean",
        "--distpath", str(dossier.parent), "--workpath", str(TRAVAIL), "--specpath", str(TRAVAIL),
        "--contents-directory", "programme",
        "--add-data", f"{RACINE / 'templates'}{SEP}templates",
        "--add-data", f"{RACINE / 'static'}{SEP}static",
        "--add-data", f"{RACINE / 'ouvertures' / 'donnees'}{SEP}ouvertures/donnees",
        "--collect-all", "sqlite_vec",       # l'extension SQLite (DLL) de la recherche par vecteurs
        "--collect-all", "webview",          # la fenêtre (WebView2) et ses fichiers
        "--paths", str(RACINE),
    ])
    # PyInstaller nomme le dossier comme le programme : on lui donne un nom sans accent
    sortie = dossier.parent / NOM
    sortie.rename(dossier)
    shutil.rmtree(TRAVAIL, ignore_errors=True)
    return dossier / f"{NOM}.exe"


def raccourcis(exe: Path) -> list[Path]:
    """Raccourci sur le Bureau et dans le menu Démarrer (via PowerShell / WScript.Shell, sans rien installer)."""
    faits = []
    for dossier in ("Desktop", "Programs"):
        ps = ("$d=[Environment]::GetFolderPath('" + ("Desktop" if dossier == "Desktop" else "Programs") + "');"
              "$s=(New-Object -ComObject WScript.Shell).CreateShortcut((Join-Path $d '" + NOM + ".lnk'));"
              f"$s.TargetPath='{exe}';$s.WorkingDirectory='{exe.parent}';$s.IconLocation='{exe},0';"
              "$s.Description='Coach d''échecs local et gratuit';$s.Save();Join-Path $d '" + NOM + ".lnk'")
        r = subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, text=True)
        if r.returncode == 0 and r.stdout.strip():
            faits.append(Path(r.stdout.strip()))
    return faits


if __name__ == "__main__":
    exe = compiler()
    print(f"\nApplication : {exe}")
    if "--sans-raccourci" not in sys.argv:
        for lnk in raccourcis(exe):
            print(f"Raccourci : {lnk}")
