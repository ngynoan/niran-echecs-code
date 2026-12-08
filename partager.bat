@echo off
rem Niran Echecs : cree l'installateur a donner aux amis (et publie la mise a jour sur GitHub).
cd /d "%~dp0"
python -m outils.partager %*
pause
