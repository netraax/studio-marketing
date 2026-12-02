"""Authentification Git non-interactive pour les operations reseau du studio.

Probleme resolu : quand Git Credential Manager (GCM) doit demander quelque chose,
chaque operation git ouvre sa propre popup GUI — les operations concurrentes
produisent une avalanche de fenetres. Pire : la popup est un processus petit-fils
qui herite les pipes stdout/stderr de git — subprocess.run ne revient alors JAMAIS,
meme apres le timeout (le pipe reste ouvert tant que la popup existe).

Solution en deux volets :

1. Sorties vers fichiers temporaires au lieu de pipes — un petit-fils ne peut
   plus bloquer le parent, le timeout redevient reel quoi qu'il arrive.
2. Le token stocke est recupere UNE fois par processus (credential fill,
   silencieux quand l'identifiant Windows est valide) puis injecte dans chaque
   operation reseau via http.extraheader en variables GIT_CONFIG_* — le
   credential helper est desactive pour ces appels, donc git n'invoque JAMAIS
   GCM : soit l'authentification porte, soit l'echec est rapide et explicite.

Le token ne transite ni en ligne de commande ni dans les logs — uniquement dans
l'environnement des processus enfants, comme en CI.
"""
from __future__ import annotations

import base64
import os
import subprocess
import tempfile
import threading

_LOCK = threading.Lock()
_TOKEN: str | None = None
_NEGATIVE_UNTIL = 0.0  # echec mis en cache 5 min — evite une popup par operation
_NEGATIVE_TTL = 300.0


def run_isolated(args: list[str], input_text: str | None = None, timeout: int = 60,
                 cwd: str | None = None, env: dict | None = None) -> dict:
    """subprocess.run insensible au blocage par petits-fils.

    Les sorties vont dans des fichiers temporaires plutot que des pipes :
    meme si un processus enfant lance une popup GUI qui survit a sa mort,
    le timeout s'applique reellement et la fonction revient toujours.
    Retourne {ok, stdout, stderr} — meme contrat que worktrees.git historique.
    """
    out = tempfile.TemporaryFile()
    err = tempfile.TemporaryFile()
    try:
        kw = {"stdout": out, "stderr": err, "timeout": timeout,
              "cwd": cwd, "env": env}
        # sous Windows, empecher l'allocation d'une console au processus enfant —
        # sinon chaque operation git fait clignoter une fenetre noire puisque
        # le backend tourne sous pythonw (sans console propre)
        if hasattr(subprocess, "CREATE_NO_WINDOW"):
            kw["creationflags"] = subprocess.CREATE_NO_WINDOW
        if input_text is not None:
            kw["input"] = input_text.encode("utf-8")
        else:
            kw["stdin"] = subprocess.DEVNULL
        try:
            proc = subprocess.run(args, **kw)
            rc = proc.returncode
        except subprocess.TimeoutExpired:
            return {"ok": False, "stdout": "", "stderr": f"timeout {timeout}s", "returncode": None}
        except OSError as exc:
            return {"ok": False, "stdout": "", "stderr": str(exc), "returncode": None}
        out.seek(0)
        err.seek(0)
        stdout = out.read().decode("utf-8", "replace").strip()
        stderr = err.read().decode("utf-8", "replace").strip()
        return {"ok": rc == 0, "stdout": stdout, "stderr": stderr, "returncode": rc}
    finally:
        out.close()
        err.close()


def get_stored_token() -> str | None:
    """Token GitHub — GITHUB_TOKEN/GH_TOKEN en priorite, sinon l'identifiant
    stocke dans le gestionnaire Windows (via git credential fill).

    Silencieux quand l'identifiant est valide. Si une interactive est requise,
    UNE seule popup controlee peut apparaitre ici (au lieu d'une par operation
    git) — single-flight garanti par verrou. Le resultat positif est memorise
    pour toute la duree du processus ; un echec est memorise 5 minutes pour
    eviter une avalanche de popups, puis la tentative est reessayee au cas ou
    l'utilisateur aurait complete l'authentification entre-temps.
    """
    global _TOKEN, _NEGATIVE_UNTIL
    tok = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    if tok:
        return tok.strip()
    import time as _time
    with _LOCK:
        if _TOKEN:
            return _TOKEN
        if _time.time() < _NEGATIVE_UNTIL:
            return None
        res = run_isolated(["git", "credential", "fill"],
                           input_text="protocol=https\nhost=github.com\n\n",
                           timeout=90)
        for line in res["stdout"].splitlines():
            if line.startswith("password=") and line[len("password="):].strip():
                _TOKEN = line[len("password="):].strip()
                break
        if not _TOKEN:
            _NEGATIVE_UNTIL = _time.time() + _NEGATIVE_TTL
        return _TOKEN


def git_env() -> dict:
    """Environnement pour les operations git du studio.

    Avec token : injection via http.<url>.extraheader + credential helper vide —
    git n'appelle jamais GCM, aucune popup possible, echec rapide si le token
    est rejete. Sans token : helper vide et prompts terminaux interdits — les
    operations echouent vite et clairement au lieu de figer le backend.
    """
    env = os.environ.copy()
    for k in list(env):
        if k == "GIT_CONFIG_COUNT" or k.startswith(("GIT_CONFIG_KEY_", "GIT_CONFIG_VALUE_")):
            del env[k]
    tok = get_stored_token()
    if tok:
        raw = base64.b64encode(("x-access-token:" + tok).encode()).decode()
        env.update({
            "GIT_CONFIG_COUNT": "2",
            "GIT_CONFIG_KEY_0": "credential.helper",
            "GIT_CONFIG_VALUE_0": "",
            "GIT_CONFIG_KEY_1": "http.https://github.com.extraheader",
            "GIT_CONFIG_VALUE_1": "AUTHORIZATION: basic " + raw,
        })
    else:
        env.update({
            "GIT_CONFIG_COUNT": "1",
            "GIT_CONFIG_KEY_0": "credential.helper",
            "GIT_CONFIG_VALUE_0": "",
            "GIT_TERMINAL_PROMPT": "0",
        })
    return env


AUTH_HINT = ("authentification GitHub impossible — ouvrez un terminal dans le depot "
             "et lancez 'git fetch' une fois pour renouveler l'identifiant, puis reessayez")
