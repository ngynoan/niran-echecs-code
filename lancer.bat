@echo off
rem Niran Echecs : installe ce qui manque (une seule fois) puis ouvre l'application.
cd /d "%~dp0"
python -c "import chess, sqlite_vec, flask, webview" 2>nul || python -m pip install -r requirements.txt
python -c "from moteur import stockfish; raise SystemExit(0 if stockfish.installed() else 1)" 2>nul || python -m outils.installer --stockfish-seul
start "" pythonw desktop.py
