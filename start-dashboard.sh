#!/usr/bin/env bash
# Marketing Studio — lancement du dashboard local
cd "$(dirname "$0")"
echo "Marketing Studio sur http://127.0.0.1:8765 (Ctrl+C pour arreter)"
.venv/Scripts/python.exe -m uvicorn dashboard.backend.app:app --host 127.0.0.1 --port 8765
