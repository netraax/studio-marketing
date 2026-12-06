"""Client ACP (Agent Client Protocol) en Python pur — newline-delimited JSON-RPC sur stdio.

Protocole verifie reellement contre devin.exe v3000.15.14 :
- initialize -> protocolVersion 1, capacites (loadSession, image, list)
- session/new -> sessionId + modes (accept-edits/smart/ask/plan/bypass) + configOptions
  (model: swe-2-*/claude-*/gpt-*, thought_level: medium/high/max, speed)
- session/prompt -> streaming via notifications session/update
  (agent_message_chunk, agent_thought_chunk, tool_call, tool_call_update, usage_update)
- session/cancel, session/load, reponses d'erreur JSON-RPC standard
- demandes entrantes: session/request_permission (approbation humaine)

Inspire des patterns de ue-studio (apps/agent/src/devin/session.ts, MIT) —
reecrit en Python pour le backend FastAPI du Marketing Studio.
"""

from __future__ import annotations

import json
import os
import subprocess
import threading
import time
from pathlib import Path
from typing import Callable, Optional

DEVIN_CLI = os.environ.get("MARKETING_STUDIO_DEVIN_CLI") or str(
    Path(os.environ.get("LOCALAPPDATA", str(Path.home() / "AppData" / "Local"))) /
    "Programs" / "Devin" / "resources" / "app" / "extensions" / "windsurf" / "devin" / "bin" / "devin.exe"
)

PROTOCOL_VERSION = 1


class AcpError(Exception):
    def __init__(self, message: str, code: int | None = None):
        super().__init__(message)
        self.code = code


class AcpConnection:
    """Connexion JSON-RPC ndjson vers un processus `devin acp`."""

    def __init__(self, cwd: str, cli: str = DEVIN_CLI, extra_args: list[str] | None = None):
        args = [cli] + (extra_args or []) + ["acp", "--process-model", "in-process"]
        # sous Windows, masquer la fenetre console du processus devin —
        # une fermeture manuelle de cette fenetre tuerait la mission en cours
        popen_kwargs = {}
        if hasattr(subprocess, "CREATE_NO_WINDOW"):
            popen_kwargs["creationflags"] = subprocess.CREATE_NO_WINDOW
        self.proc = subprocess.Popen(
            args, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            cwd=cwd, **popen_kwargs,
        )
        self._id = 0
        self._lock = threading.Lock()
        self._pending: dict[int, dict] = {}
        self._notifications: list[dict] = []
        self._requests_in: list[dict] = []
        self.on_notification: Optional[Callable[[dict], None]] = None
        self.on_request: Optional[Callable[[dict], None]] = None
        self._closed = False
        self._reader = threading.Thread(target=self._read_loop, daemon=True)
        self._reader.start()

    def _read_loop(self):
        for raw in self.proc.stdout:
            line = raw.strip()
            if not line:
                continue
            try:
                # Devin/ACP émet généralement de l'UTF-8, mais certains chunks Windows
                # arrivent en encodage console. Décoder strictement UTF-8 puis, si nécessaire,
                # retomber sur cp1252 évite de perdre définitivement les accents en U+FFFD.
                try:
                    decoded = line.decode("utf-8")
                except UnicodeDecodeError:
                    decoded = line.decode("cp1252", errors="replace")
                msg = json.loads(decoded)
            except (json.JSONDecodeError, UnicodeDecodeError):
                continue
            if "id" in msg and ("result" in msg or "error" in msg) and "method" not in msg:
                with self._lock:
                    waiter = self._pending.get(msg["id"])
                    if waiter is not None:
                        waiter["response"] = msg
                        waiter["event"].set()
            elif "method" in msg and "id" in msg:
                # requete entrante de l'agent (ex: session/request_permission)
                self._requests_in.append(msg)
                if self.on_request:
                    try:
                        self.on_request(msg)
                    except Exception:
                        pass
            elif "method" in msg:
                self._notifications.append(msg)
                if self.on_notification:
                    try:
                        self.on_notification(msg)
                    except Exception:
                        pass
        self._closed = True

    def request(self, method: str, params: dict, timeout: float = 30.0) -> dict:
        with self._lock:
            self._id += 1
            rid = self._id
            waiter = {"event": threading.Event(), "response": None}
            self._pending[rid] = waiter
        payload = {"jsonrpc": "2.0", "id": rid, "method": method, "params": params}
        try:
            self.proc.stdin.write((json.dumps(payload) + "\n").encode())
            self.proc.stdin.flush()
        except (BrokenPipeError, OSError) as exc:
            with self._lock:
                self._pending.pop(rid, None)
            raise AcpError(f"processus devin injoignable: {exc}") from exc
        if not waiter["event"].wait(timeout):
            with self._lock:
                self._pending.pop(rid, None)
            raise AcpError(f"timeout {timeout}s sur {method}")
        with self._lock:
            self._pending.pop(rid, None)
        msg = waiter["response"]
        if "error" in msg:
            err = msg["error"]
            raise AcpError(err.get("message", str(err)), err.get("code"))
        return msg.get("result", {})

    def respond(self, request_id, result: dict):
        """Repond a une requete entrante de l'agent (ex: permission)."""
        payload = {"jsonrpc": "2.0", "id": request_id, "result": result}
        self.proc.stdin.write((json.dumps(payload) + "\n").encode())
        self.proc.stdin.flush()

    def initialize(self) -> dict:
        return self.request("initialize", {
            "protocolVersion": PROTOCOL_VERSION,
            "clientCapabilities": {"fs": {"readTextFile": False, "writeTextFile": False}, "terminal": False},
            "clientInfo": {"name": "marketing-studio", "version": "1.0.0"},
        })

    def new_session(self, cwd: str) -> dict:
        return self.request("session/new", {"cwd": cwd, "mcpServers": []})

    def load_session(self, session_id: str, cwd: str) -> dict:
        return self.request("session/load", {"sessionId": session_id, "cwd": cwd, "mcpServers": []})

    def list_sessions(self, cwd: str) -> dict:
        return self.request("session/list", {"cwd": cwd})

    def set_config_option(self, session_id: str, config_id: str, value) -> dict:
        return self.request("session/set_config_option",
                            {"sessionId": session_id, "configId": config_id, "value": value})

    def set_mode(self, session_id: str, mode: str) -> dict:
        return self.request("session/set_mode", {"sessionId": session_id, "modeId": mode})

    def prompt_async(self, session_id: str, text: str) -> int:
        """Envoie session/prompt SANS attendre la fin (la reponse arrive a la fin du tour).
        Retourne l'id de la requete pour suivi."""
        with self._lock:
            self._id += 1
            rid = self._id
            waiter = {"event": threading.Event(), "response": None}
            self._pending[rid] = waiter
        payload = {"jsonrpc": "2.0", "id": rid, "method": "session/prompt",
                   "params": {"sessionId": session_id, "prompt": [{"type": "text", "text": text}]}}
        self.proc.stdin.write((json.dumps(payload) + "\n").encode())
        self.proc.stdin.flush()
        return rid

    def wait_prompt(self, rid: int, timeout: float | None = None) -> dict:
        """Attend la fin d'un prompt lance avec prompt_async.
        En cas de timeout, la requete RESTE en attente (le tour continue cote agent)
        et AcpError('timeout') est levee — l'appelant peut re-attendre."""
        with self._lock:
            waiter = self._pending.get(rid)
        if waiter is None:
            raise AcpError(f"requete {rid} inconnue ou deja consommee")
        signaled = waiter["event"].wait(timeout)
        if not signaled:
            raise AcpError("timeout")
        with self._lock:
            self._pending.pop(rid, None)
        msg = waiter["response"]
        if msg is None:
            raise AcpError("prompt interrompu sans reponse")
        if "error" in msg:
            err = msg["error"]
            raise AcpError(err.get("message", str(err)), err.get("code"))
        return msg.get("result", {})

    def cancel(self, session_id: str):
        """Annulation — notification sans reponse attendue."""
        payload = {"jsonrpc": "2.0", "method": "session/cancel", "params": {"sessionId": session_id}}
        try:
            self.proc.stdin.write((json.dumps(payload) + "\n").encode())
            self.proc.stdin.flush()
        except (BrokenPipeError, OSError):
            pass

    def close(self):
        try:
            self.proc.kill()
            self.proc.wait(timeout=2)
        except Exception:
            pass

    @property
    def alive(self) -> bool:
        return self.proc.poll() is None and not self._closed
