"""Arret manuel du serveur Marketing Studio local, sans fenetre console.

Le script cible uniquement les processus python/pythonw dont la ligne de commande
est le serveur uvicorn du studio sur le port 8765. Il ne touche ni au navigateur,
ni aux autres applications Python.
"""
import os
import subprocess
import sys
import time
from datetime import datetime

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LOG = os.path.join(BASE, "storage", "studio-stop.log")
CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)

PS_COMMAND = (
    "Get-CimInstance Win32_Process | "
    r"Where-Object { $_.Name -match '^pythonw?\.exe$' "
    "-and $_.CommandLine -match 'uvicorn' "
    r"-and $_.CommandLine -match 'dashboard\.backend\.app:app' "
    "-and $_.CommandLine -match '--port 8765' } | "
    "ForEach-Object { $_.ProcessId }"
)


def log(message):
    os.makedirs(os.path.dirname(LOG), exist_ok=True)
    with open(LOG, "a", encoding="utf-8") as fh:
        fh.write(f"{datetime.now().isoformat(timespec='seconds')} {message}\n")


def studio_pids():
    proc = subprocess.run(
        ["powershell.exe", "-NoProfile", "-Command", PS_COMMAND],
        capture_output=True, text=True, timeout=15,
        creationflags=CREATE_NO_WINDOW if sys.platform == "win32" else 0,
    )
    pids = []
    for token in (proc.stdout or "").split():
        try:
            pids.append(int(token))
        except ValueError:
            pass
    return sorted(set(pids))


def main():
    pids = studio_pids()
    if not pids:
        log("aucun serveur Marketing Studio actif sur le port 8765")
        return
    for pid in pids:
        subprocess.run(
            ["taskkill.exe", "/PID", str(pid), "/T", "/F"],
            capture_output=True, timeout=10,
            creationflags=CREATE_NO_WINDOW if sys.platform == "win32" else 0,
        )
    time.sleep(0.8)
    remaining = studio_pids()
    if remaining:
        log(f"arret incomplet; pid restants: {remaining}")
    else:
        log(f"serveur arrete; pid arretes: {pids}")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        log(f"erreur arret: {exc}")
