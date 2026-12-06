"""Pont Devin — gestion des missions pilotees par ACP depuis le dashboard.

Chaque mission = un processus devin acp dedie, un prompt construit sur les
skills/moteur du projet, un journal d'evenements streamé (SSE), et la gestion
des permissions humaines (demandes forwarded au dashboard).

HONNETETE : aucune progression simulee — seuls les evenements ACP reels sont
journalises. Les tokens d'usage viennent des usage_update reels de l'agent.
"""

from __future__ import annotations

import json
import os
import sqlite3
import threading
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

from .acp import AcpConnection, AcpError
from . import devin_settings as ai

ROOT = Path(__file__).resolve().parent.parent.parent
DB_PATH = Path(os.environ["MARKETING_STUDIO_DB"]) if os.environ.get("MARKETING_STUDIO_DB") else ROOT / "storage" / "marketing-studio.db"

# Missions disponibles — chaque prompt utilise les skills/moteur REELS du projet.
# {project} est remplace par l'id projet. Mode par defaut : plan (lecture seule,
# aucune permission requise) sauf indication contraire explicite de l'utilisateur.
MISSION_TYPES = {
    "cycle_complet": {
        "label": "Cycle SEO complet",
        "default_mode": "plan",
        "prompt": """Execute le skill /seo-cycle pour le projet {project}. Lis d'abord .devin/skills/seo-cycle/SKILL.md et suis-le integralement. Utilise les donnees GSC reelles (elles sont configurees — PAS de fixture). Produis le rapport de mission dans reports/{project}/.""",
    },
    "audit_technique": {
        "label": "Audit technique",
        "default_mode": "plan",
        "prompt": """Execute le skill /seo-audit sur le site du projet {project} (config: clients/{project}/config.json). Lis .devin/skills/seo-audit/SKILL.md et suis-le. Sauvegarde les preuves dans reports/{project}/.""",
    },
    "refresh_gsc": {
        "label": "Actualisation Google Search Console",
        "default_mode": "accept-edits",
        "prompt": """Actualise les donnees GSC du projet {project} avec le script PYTHONIOENCODING=utf-8 .venv/Scripts/python.exe engine/missions.py run {project} --no-fixture puis verifie en SQLite que les lignes reelles ont ete inserees. Rapporte le nombre de lignes et les periodes. Ne touche a rien d'autre.""",
    },
    "analyse_concurrentielle": {
        "label": "Analyse concurrentielle",
        "default_mode": "plan",
        "prompt": """Analyse concurrentielle SEO pour {project} : pour les 3 requetes hors marque les plus importantes en impressions (table gsc_stats ou reports recents), examine la SERP publique avec web_search, identifie les concurrents qui rankent, leurs angles, et les gaps de contenu. Sauvegarde l'analyse dans reports/{project}/<date>/CONCURRENTS.md avec sources citees.""",
    },
    "opportunites": {
        "label": "Recherche d'opportunités SEO",
        "default_mode": "accept-edits",
        "prompt": """Recalcule les opportunites SEO de {project} a partir des donnees reelles SQLite (tables gsc_stats, dimensions query,page). Utilise engine/opportunities.py et la logique striking-distance. Mets a jour la table opportunities et produis le top 10 justifie dans reports/{project}/<date>/OPPORTUNITES.md. Aucune donnee fixture.""",
    },
    "decouverte_mots_cles": {
        "label": "Découverte de nouveaux mots-clés",
        "default_mode": "plan",
        "prompt": """Pour {project}, lis le contexte client et le skill .devin/skills/seo-discovery/SKILL.md. Examine les mots-clés GSC réels et les pages existantes, puis les idées Keyword Planner déjà disponibles ; si une collecte réelle en lecture seule est autorisée et configurée, demande-la selon le skill. Qualifie les intentions et les opportunités sans inventer de volumes ni de concurrents. Ne publie rien et ne crée aucune campagne. Présente les pistes, preuves, limites et prochaines actions à valider.""",
    },
    "nouvel_article": {
        "label": "Création d'un article",
        "default_mode": "plan",
        "prompt": """Prepare le brief d'un article SEO pour {project} en te basant sur les opportunites reelles en base (table opportunities) et le contexte clients/{project}/context.md. Le brief doit inclure: requete cible, intention, plan Hn, angles differenciants vs SERP reelle, preuves GSC. Sauvegarde dans reports/{project}/<date>/BRIEF-<sujet>.md. NE redige pas l'article complet — le brief sera valide d'abord.""",
    },
    "optimisation_page": {
        "label": "Optimisation d'une page existante",
        "default_mode": "plan",
        "prompt": """Propose l'optimisation d'une page existante de {project}: choisis la page au plus fort CTR gap mesure en base, analyse son contenu actuel avec les scripts de adapters/claude_seo/scripts, et produis les propositions concretes (title, meta, Hn, contenu) dans reports/{project}/<date>/OPTIMISATION-<page>.md. Aucune modification du site — propositions uniquement.""",
    },
    "analyse_impact": {
        "label": "Analyse des résultats après modification",
        "default_mode": "plan",
        "prompt": """Compare les performances GSC reelles de {project} entre les periodes disponibles en SQLite (avant/apres si des modifications ont ete publiees). Rappelle les precautions: correlations non causales, recul necessaire, saisonnalite. Sauvegarde dans reports/{project}/<date>/IMPACT.md.""",
    },
    "rapport_hebdo": {
        "label": "Rapport SEO hebdomadaire",
        "default_mode": "plan",
        "prompt": """Produis le rapport SEO hebdomadaire de {project} avec le skill /seo-report: evolution 7j vs periode precedente, top requetes en progression/baisse, actions de la semaine, decisions en attente de validation, prochaines priorites. Sauvegarde dans reports/{project}/<date>/HEBDO.md. Donnees reelles uniquement.""",
    },
    "custom": {
        "label": "Mission personnalisée",
        "default_mode": "plan",
        "prompt": "{custom}",
    },
}


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class DevinMissionRun:
    """Une mission en cours — processus ACP dedie, journal reel."""

    def __init__(self, run_id: str, project_id: str, mission_type: str,
                 prompt_text: str, mode: str, model: str | None, thought: str | None):
        self.run_id = run_id
        self.project_id = project_id
        self.mission_type = mission_type
        self.prompt_text = prompt_text
        self.mode = mode
        self.model = model
        self.thought = thought
        self.requested_config = {"model": model, "thought_level": thought}
        self.confirmed_config = None
        self.session_id: str | None = None
        self.status = "starting"  # starting | running | awaiting_permission | completed | failed | cancelled
        self.started_at = now_iso()
        self.ended_at: str | None = None
        self.events: list[dict] = []
        self.error: str | None = None
        self.usage: dict = {}
        self.conn: AcpConnection | None = None
        self.thread: threading.Thread | None = None
        self.pending_permission: dict | None = None
        self._prompt_rid: int | None = None

    def log(self, kind: str, data: dict):
        self.events.append({"t": now_iso(), "kind": kind, **data})
        if len(self.events) > 2000:
            self.events = self.events[-1000:]

    def to_dict(self, events_since: int = 0) -> dict:
        return {
            "run_id": self.run_id, "project_id": self.project_id, "mission_type": self.mission_type,
            "label": MISSION_TYPES.get(self.mission_type, {}).get("label", self.mission_type),
            "status": self.status, "mode": self.mode, "session_id": self.session_id,
            "started_at": self.started_at, "ended_at": self.ended_at,
            "error": self.error, "usage": self.usage,
            "requested_config": self.requested_config, "confirmed_config": self.confirmed_config,
            "events": self.events[events_since:], "event_count": len(self.events),
            "pending_permission": self.pending_permission,
        }


class MissionManager:
    """Gestionnaire singleton — missions actives en memoire + persistance SQLite."""

    def __init__(self):
        self.runs: dict[str, DevinMissionRun] = {}
        self._lock = threading.Lock()

    def _persist(self, run: DevinMissionRun):
        try:
            conn = sqlite3.connect(str(DB_PATH))
            conn.execute(
                """CREATE TABLE IF NOT EXISTS devin_runs (
                    run_id TEXT PRIMARY KEY, project_id TEXT, mission_type TEXT,
                    status TEXT, mode TEXT, session_id TEXT, started_at TEXT, ended_at TEXT,
                    usage_json TEXT, error TEXT, events_json TEXT)"""
            )
            conn.execute(
                """INSERT INTO devin_runs (run_id, project_id, mission_type, status, mode, session_id, started_at, ended_at, usage_json, error, events_json)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                   ON CONFLICT(run_id) DO UPDATE SET status=excluded.status, ended_at=excluded.ended_at,
                     usage_json=excluded.usage_json, error=excluded.error, events_json=excluded.events_json,
                     session_id=excluded.session_id""",
                (run.run_id, run.project_id, run.mission_type, run.status, run.mode, run.session_id,
                 run.started_at, run.ended_at, json.dumps(run.usage), run.error,
                 json.dumps(run.events[-200:], ensure_ascii=False)))
            ai.record(conn,"marketing",run.run_id,run.requested_config,run.confirmed_config)
            conn.commit()
            conn.close()
        except Exception:
            pass  # la persistance ne doit jamais casser la mission

    def history(self, project_id: str | None = None) -> list[dict]:
        conn = sqlite3.connect(str(DB_PATH))
        conn.row_factory = sqlite3.Row
        try:
            conn.execute(
                """CREATE TABLE IF NOT EXISTS devin_runs (
                    run_id TEXT PRIMARY KEY, project_id TEXT, mission_type TEXT,
                    status TEXT, mode TEXT, session_id TEXT, started_at TEXT, ended_at TEXT,
                    usage_json TEXT, error TEXT, events_json TEXT)"""
            )
            q = "SELECT run_id, project_id, mission_type, status, mode, started_at, ended_at, usage_json, error FROM devin_runs"
            params: tuple = ()
            if project_id:
                q += " WHERE project_id=?"
                params = (project_id,)
            q += " ORDER BY started_at DESC LIMIT 50"
            rows = [dict(r) for r in conn.execute(q, params).fetchall()]
            for row in rows:
                row.update(ai.evidence(conn,"marketing",row["run_id"]))
        finally:
            conn.close()
        return rows

    def start(self, project_id: str, mission_type: str, mode: str | None,
              model: str | None, thought: str | None, custom_prompt: str | None) -> DevinMissionRun:
        # Resolution unique : coherence DB/config exigee avant toute mission.
        # Une divergence d'identite est un refus, jamais un arbitrage silencieux.
        from engine.project_context import resolve_project
        conn = sqlite3.connect(str(DB_PATH))
        conn.row_factory = sqlite3.Row
        try:
            ctx = resolve_project(conn, project_id)
            selected = ai.resolve(conn,model,thought)
            model,thought = selected["model"],selected["thought_level"]
        finally:
            conn.close()
        cfg = ctx.raw_config
        spec = MISSION_TYPES.get(mission_type)
        if not spec:
            raise ValueError(f"type de mission inconnu: {mission_type}")
        if mission_type == "custom":
            if not custom_prompt or len(custom_prompt.strip()) < 10:
                raise ValueError("prompt personnalise requis (10 caracteres min)")
            prompt_text = custom_prompt.strip()
        else:
            prompt_text = spec["prompt"].replace("{project}", project_id)
        # Explicit project context also applies to custom missions. This is guidance, not OS isolation.
        scope = {"project_id": project_id, "site_url": cfg.get("site_url"),
                 "gsc_property": cfg.get("gsc_property"),
                 "hosts": sorted(ctx.hosts), "language": ctx.language, "languages": list(ctx.languages),
                 "capabilities": {k: v["available"] for k, v in ctx.capabilities.items()},
                 "source": {k: (cfg.get("source") or {}).get(k) for k in ("github_repo", "main_branch", "frontend_dir")}}
        prompt_text = ("CONTEXTE PROJET IMPERATIF : " + json.dumps(scope, ensure_ascii=False) + "\n"
                       + "Ne lis ni ne modifie les donnees des autres projets. Utilise uniquement les ressources de ce projet. Aucun acces aux secrets Ads, aucune mutation publicitaire, aucun push ni fusion.\n\n" + prompt_text)
        chosen_mode = mode or spec["default_mode"]
        if chosen_mode not in ("plan", "ask", "accept-edits", "smart"):
            raise ValueError("mode Devin non autorise")
        run = DevinMissionRun(
            run_id=uuid.uuid4().hex[:12], project_id=project_id, mission_type=mission_type,
            prompt_text=prompt_text, mode=chosen_mode, model=model, thought=thought)
        with self._lock:
            if mission_type == "cycle_complet":
                for existing in self.runs.values():
                    if (existing.project_id == project_id and existing.mission_type == mission_type
                            and existing.status in ("starting", "running", "awaiting_permission")):
                        return existing
            self.runs[run.run_id] = run
        self._persist(run)
        run.thread = threading.Thread(target=self._execute, args=(run,), daemon=True)
        run.thread.start()
        return run

    def _execute(self, run: DevinMissionRun):
        try:
            cwd = str(ROOT)
            conn = AcpConnection(cwd=cwd)
            run.conn = conn

            def on_notif(msg):
                if msg.get("method") != "session/update":
                    return
                upd = msg.get("params", {}).get("update", {})
                kind = upd.get("sessionUpdate")
                if kind == "agent_message_chunk":
                    run.log("message", {"text": upd.get("content", {}).get("text", "")})
                elif kind == "agent_thought_chunk":
                    run.log("thought", {"text": upd.get("content", {}).get("text", "")})
                elif kind == "tool_call":
                    run.log("tool_call", {"title": upd.get("title", ""), "kind": upd.get("kind", ""),
                                          "toolCallId": upd.get("toolCallId", "")})
                elif kind == "tool_call_update":
                    run.log("tool_update", {"toolCallId": upd.get("toolCallId", ""),
                                            "status": upd.get("status", "")})
                elif kind == "usage_update":
                    usage = upd.get("usage") or upd.get("_meta", {}).get("usage") or {}
                    if usage:
                        run.usage = usage
                        run.log("usage", {"usage": usage})
                elif kind in ("current_mode_update", "config_option_update", "session_info_update",
                              "available_commands_update"):
                    pass  # bruit de protocole — non pertinent pour le suivi metier
                else:
                    run.log("notification", {"type": kind})

            def on_request(msg):
                # demande de permission de l'agent — forwarded au dashboard
                if msg.get("method") == "session/request_permission":
                    req = msg.get("params", {})
                    run.pending_permission = {
                        "request_id": msg.get("id"),
                        "tool_call": req.get("toolCall", {}).get("title", "action"),
                        "options": [{"id": o.get("optionId"), "name": o.get("name")}
                                    for o in req.get("options", [])],
                    }
                    run.status = "awaiting_permission"
                    run.log("permission_request", {"tool": run.pending_permission["tool_call"]})

            conn.on_notification = on_notif
            conn.on_request = on_request

            init = conn.initialize()
            run.log("init", {"protocolVersion": init.get("protocolVersion")})
            sess = conn.new_session(cwd)
            run.session_id = sess.get("sessionId")
            run.log("session", {"sessionId": run.session_id})

            # configuration: mode + modele + niveau de reflexion
            try:
                conn.set_mode(run.session_id, run.mode)
                run.log("config", {"mode": run.mode})
            except AcpError as exc:
                run.log("warning", {"text": f"mode {run.mode} refuse: {exc}"})
            options = ai.apply(conn,run.session_id,sess.get("configOptions"),run.requested_config)
            run.confirmed_config = ai.confirmed(options)
            run.log("model_config", {"requested":run.requested_config,"confirmed":run.confirmed_config})

            run.status = "running"
            run.log("prompt", {"text": run.prompt_text[:500]})
            self._persist(run)
            rid = conn.prompt_async(run.session_id, run.prompt_text)

            # attente active — wait_prompt leve AcpError("timeout") toutes les 2s,
            # ce qui rythme la surveillance du processus et des permissions
            deadline = time.time() + 60 * 45  # 45 min max
            last_checkpoint = time.monotonic()
            while time.time() < deadline:
                if time.monotonic() - last_checkpoint >= 5:
                    self._persist(run)
                    last_checkpoint = time.monotonic()
                if not conn.alive:
                    raise AcpError("processus devin termine prematurement")
                try:
                    result = conn.wait_prompt(rid, timeout=2.0)
                except AcpError as exc:
                    if str(exc) == "timeout":
                        continue
                    raise
                usage = result.get("usage")
                if usage:
                    run.usage = usage
                stop = result.get("stopReason", "end_turn")
                run.status = "completed" if stop != "cancelled" else "cancelled"
                run.log("done", {"stopReason": stop, "usage": run.usage})
                break
            else:
                run.status = "failed"
                run.error = "timeout 45 minutes"
        except AcpError as exc:
            run.status = "failed"
            run.error = str(exc)
            run.log("error", {"text": str(exc)})
        except Exception as exc:
            run.status = "failed"
            run.error = f"erreur inattendue: {exc}"
            run.log("error", {"text": run.error})
        finally:
            run.ended_at = now_iso()
            if run.conn:
                run.conn.close()
            self._persist(run)

    def get(self, run_id: str) -> DevinMissionRun | None:
        with self._lock:
            return self.runs.get(run_id)

    def cancel(self, run_id: str) -> bool:
        run = self.get(run_id)
        if not run or not run.conn:
            return False
        run.conn.cancel(run.session_id or "")
        run.log("cancel_requested", {})
        return True

    def answer_permission(self, run_id: str, option_id: str) -> bool:
        run = self.get(run_id)
        if not run or not run.conn or not run.pending_permission:
            return False
        req_id = run.pending_permission.get("request_id")
        try:
            run.conn.respond(req_id, {"outcome": {"outcome": "selected", "optionId": option_id}})
            run.log("permission_answer", {"optionId": option_id})
            run.pending_permission = None
            run.status = "running"
            return True
        except Exception:
            return False


manager = MissionManager()
