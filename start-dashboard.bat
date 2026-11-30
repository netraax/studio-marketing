@echo off
REM Marketing Studio — lancement du dashboard local (backend FastAPI + frontend React builde)
REM Une seule commande : le backend sert l'API ET l'interface sur http://127.0.0.1:8765
cd /d "%~dp0"
echo Demarrage du Marketing Studio sur http://127.0.0.1:8765
echo (Ctrl+C pour arreter)
.venv\Scripts\python.exe -m uvicorn dashboard.backend.app:app --host 127.0.0.1 --port 8765
