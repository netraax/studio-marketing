"""Lanceur de demarrage Windows pour le Marketing Studio.

Au login Windows :
1. si le serveur ne tourne pas deja, le demarre en tache de fond (sans fenetre)
2. attend qu'il reponde
3. ouvre le dashboard dans le navigateur par defaut

Invoque par la cle de registre HKCU\\...\\Run\\MarketingStudio via pythonw.exe
(aucune fenetre console visible).
"""
import os
import socket
import subprocess
import sys
import time
import webbrowser

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PYW = os.path.join(BASE, ".venv", "Scripts", "pythonw.exe")
URL = "http://127.0.0.1:8765"


def port_open():
    s = socket.socket()
    s.settimeout(1)
    try:
        s.connect(("127.0.0.1", 8765))
        return True
    except OSError:
        return False
    finally:
        s.close()


def main():
    if not port_open():
        storage = os.path.join(BASE, "storage")
        os.makedirs(storage, exist_ok=True)
        log = open(os.path.join(storage, "uvicorn.log"), "ab")
        kwargs = {}
        if sys.platform == "win32":
            kwargs["creationflags"] = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP
        subprocess.Popen(
            [PYW if os.path.exists(PYW) else sys.executable,
             "-m", "uvicorn", "dashboard.backend.app:app",
             "--host", "127.0.0.1", "--port", "8765"],
            cwd=BASE, stdout=log, stderr=subprocess.STDOUT, **kwargs,
        )
        # attendre que le serveur soit pret (30 s max)
        for _ in range(60):
            if port_open():
                break
            time.sleep(0.5)

    webbrowser.open(URL)


if __name__ == "__main__":
    main()
