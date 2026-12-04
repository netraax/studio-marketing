"""Préparation et validation de l'architecture éditoriale d'un projet.

Objectif : avant la première intégration d'article, une mission Devin inspecte le
projet sans rien modifier, propose une architecture factuelle, puis l'utilisateur
la valide ou la corrige. L'architecture validée est ensuite réutilisée pour les
articles suivants du même projet.
"""
from __future__ import annotations

import json
import re
import shutil
import sqlite3
import subprocess
import zipfile
from datetime import datetime, timezone
from pathlib import Path

from dashboard.backend import settings as proj_settings

ROOT = Path(__file__).resolve().parent.parent.parent
SNAPSHOT_ROOT = ROOT / "storage" / "architecture-inspection"

TAG = "architecture_editoriale_json"
ACTIVE_RUN_STATUSES = {"starting", "running", "queued", "awaiting_permission"}
FAILED_RUN_STATUSES = {"failed", "error", "cancelled", "interrupted"}


def utcnow() -> str:
    return datetime.now(timezone.utc).isoformat()


def ensure_table(conn: sqlite3.Connection) -> None:
    conn.execute("""CREATE TABLE IF NOT EXISTS editorial_architectures (
        project_id TEXT PRIMARY KEY,
        status TEXT NOT NULL,
        run_id TEXT,
        proposal_text TEXT,
        proposal_json TEXT,
        parse_error TEXT,
        route_base TEXT,
        user_notes TEXT,
        source_recommendation_id INTEGER,
        approved_at TEXT,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL
    )""")
    conn.commit()


def sanitize_route_base(value: str | None) -> str | None:
    if value is None:
        return None
    value = value.strip()
    if not value:
        return None
    if len(value) > 120 or not value.startswith("/") or ".." in value or re.search(r"[\s<>\"']", value):
        raise ValueError("route éditoriale invalide — exemple attendu : /blog")
    return value.rstrip("/") or "/"


def sanitize_article_slug(value: str | None) -> str | None:
    if value is None:
        return None
    value = value.strip().lower()
    if not value:
        return None
    if len(value) > 100 or not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", value):
        raise ValueError("slug invalide — minuscules, chiffres et tirets uniquement")
    return value


def _row_dict(row: sqlite3.Row | None) -> dict | None:
    if not row:
        return None
    d = dict(row)
    try:
        d["proposal"] = json.loads(d.get("proposal_json") or "null")
    except json.JSONDecodeError:
        d["proposal"] = None
    return d


def get_architecture(conn: sqlite3.Connection, project_id: str) -> dict | None:
    ensure_table(conn)
    row = conn.execute(
        "SELECT * FROM editorial_architectures WHERE project_id=?", (project_id,)).fetchone()
    return _row_dict(row)


def _message_text(events_json: str | None) -> str:
    try:
        events = json.loads(events_json or "[]")
    except json.JSONDecodeError:
        return ""
    return "".join(str(e.get("text") or "") for e in events if e.get("kind") == "message")


def extract_tagged_json(events_json: str | None, tag: str = TAG) -> tuple[str, dict | None, str | None]:
    """Extrait le bloc structuré final produit par la mission d'inspection."""
    text = _message_text(events_json)
    pattern = rf"<{re.escape(tag)}>\s*(.*?)\s*</{re.escape(tag)}>"
    matches = re.findall(pattern, text, flags=re.DOTALL)
    full_text = text[-6000:].strip()
    if not matches:
        return full_text, None, "bloc structuré introuvable dans la réponse Devin"
    raw = matches[-1].strip()
    cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw.strip(), flags=re.IGNORECASE).strip()
    try:
        parsed = json.loads(cleaned)
    except json.JSONDecodeError as exc:
        return raw, None, f"JSON invalide: {exc}"
    if not isinstance(parsed, dict):
        return raw, None, "le bloc structuré n'est pas un objet JSON"
    return full_text or raw, parsed, None


def sync_from_run(conn: sqlite3.Connection, project_id: str) -> dict:
    """Synchronisation paresseuse : si la mission d'inspection est finie, conserve sa proposition."""
    ensure_table(conn)
    row = conn.execute(
        "SELECT * FROM editorial_architectures WHERE project_id=?", (project_id,)).fetchone()
    if not row:
        return {"status": "absente", "proposal": None}
    current = dict(row)
    if current["status"] != "preparation_en_cours" or not current.get("run_id"):
        return _row_dict(row)
    has_runs = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='devin_runs'").fetchone()
    if not has_runs:
        return _row_dict(row)
    run = conn.execute(
        "SELECT status, events_json, error FROM devin_runs WHERE run_id=? AND project_id=?",
        (current["run_id"], project_id)).fetchone()
    if not run:
        return _row_dict(row)
    now = utcnow()
    if run["status"] in ("completed", "done"):
        raw, parsed, parse_error = extract_tagged_json(run["events_json"])
        route_base = None
        if parsed:
            try:
                route_base = sanitize_route_base(parsed.get("route_index"))
            except ValueError:
                route_base = None
        conn.execute(
            """UPDATE editorial_architectures
               SET status='a_valider', proposal_text=?, proposal_json=?, parse_error=?,
                   route_base=COALESCE(?, route_base), updated_at=?
               WHERE project_id=?""",
            (raw, json.dumps(parsed, ensure_ascii=False) if parsed else None,
             parse_error, route_base, now, project_id))
        conn.commit()
    elif run["status"] in FAILED_RUN_STATUSES:
        conn.execute(
            """UPDATE editorial_architectures
               SET status='erreur', parse_error=?, updated_at=? WHERE project_id=?""",
            (run["error"] or f"mission {run['status']}", now, project_id))
        conn.commit()
    row = conn.execute(
        "SELECT * FROM editorial_architectures WHERE project_id=?", (project_id,)).fetchone()
    return _row_dict(row) or {"status": "absente", "proposal": None}


def upsert_preparation(conn: sqlite3.Connection, project_id: str, run_id: str,
                       recommendation_id: int | None) -> None:
    ensure_table(conn)
    now = utcnow()
    conn.execute(
        """INSERT INTO editorial_architectures
           (project_id, status, run_id, proposal_text, proposal_json, parse_error,
            route_base, user_notes, source_recommendation_id, approved_at, created_at, updated_at)
           VALUES (?,?,?,?,?,?,?,?,?,?,?,?)
           ON CONFLICT(project_id) DO UPDATE SET
             status=excluded.status, run_id=excluded.run_id,
             proposal_text=NULL, proposal_json=NULL, parse_error=NULL,
             source_recommendation_id=excluded.source_recommendation_id,
             approved_at=NULL, updated_at=excluded.updated_at""",
        (project_id, "preparation_en_cours", run_id, None, None, None, None, None,
         recommendation_id, None, now, now))
    conn.commit()


def validate(conn: sqlite3.Connection, project_id: str,
             route_base: str | None, notes: str | None) -> dict:
    """Validation humaine de l'architecture proposée, avec corrections explicites."""
    state = sync_from_run(conn, project_id)
    if state.get("status") not in ("a_valider", "approuvee"):
        return {"ok": False, "error": "aucune proposition d'architecture à valider — lancez d'abord l'inspection"}
    if not state.get("proposal") and not (state.get("proposal_text") or "").strip():
        return {"ok": False, "error": "rapport d'inspection vide ou inexploitable — relancez l'inspection avant de valider"}
    clean_route = sanitize_route_base(route_base) or state.get("route_base") or "/blog"
    now = utcnow()
    conn.execute(
        """UPDATE editorial_architectures
           SET status='approuvee', route_base=?, user_notes=?, approved_at=?, updated_at=?
           WHERE project_id=?""",
        (clean_route, (notes or "").strip() or None, now, now, project_id))
    conn.commit()
    return {"ok": True, "architecture": sync_from_run(conn, project_id)}


def export_source_snapshot(project_id: str) -> dict:
    """Exporte le code COMMITÉ de la branche principale vers storage/architecture-inspection/.

    L'inspection Devin travaille alors dans le workspace du studio — aucune permission
    hors-workspace n'est demandée — et sur l'état exact dont partira l'implémentation,
    sans être polluée par le travail local non commité du développeur.
    """
    cfg = proj_settings.load_config(project_id) or {}
    source = cfg.get("source") or {}
    local_path = source.get("local_path")
    if not local_path or not Path(local_path).exists():
        raise ValueError(f"chemin source introuvable pour {project_id} — vérifiez Paramètres")
    branch = source.get("main_branch") or "main"
    frontend_dir = (source.get("frontend_dir") or "").strip().strip("/")
    if not re.fullmatch(r"[a-zA-Z0-9_-]+", project_id or ""):
        raise ValueError("project_id invalide pour l'export d'inspection")

    def git(*args):
        result = subprocess.run(
            ["git", "-C", local_path, *args],
            capture_output=True, text=True, timeout=120)
        if result.returncode != 0:
            raise ValueError(f"git {' '.join(args)} a échoué : {(result.stderr or result.stdout).strip()[:300]}")
        return result.stdout.strip()

    try:
        sha = git("rev-parse", branch)
    except ValueError as exc:
        raise ValueError(f"branche {branch} introuvable dans le dépôt source") from exc

    dest = SNAPSHOT_ROOT / project_id
    zip_path = SNAPSHOT_ROOT / f"{project_id}.zip"
    SNAPSHOT_ROOT.mkdir(parents=True, exist_ok=True)
    paths = [frontend_dir] if frontend_dir else []
    archive_args = ["archive", "--format=zip", "-o", str(zip_path), branch, "--", *paths] if paths else \
        ["archive", "--format=zip", "-o", str(zip_path), branch]
    result = subprocess.run(
        ["git", "-C", local_path, *archive_args], capture_output=True, text=True, timeout=180)
    if result.returncode != 0:
        raise ValueError(f"export git archive impossible : {(result.stderr or result.stdout).strip()[:300]}")
    if dest.exists():
        shutil.rmtree(dest)
    dest.mkdir(parents=True)
    count = 0
    with zipfile.ZipFile(zip_path) as zf:
        zf.extractall(dest)
        count = len([n for n in zf.namelist() if not n.endswith("/")])
    zip_path.unlink(missing_ok=True)
    return {
        "path": str(dest), "branch": branch, "commit": sha,
        "frontend_dir": frontend_dir, "file_count": count,
    }


def build_preparation_prompt(project_id: str, recommendation: dict | None = None,
                             snapshot: dict | None = None) -> str:
    """Prompt d'inspection READ-ONLY — aucune modification du projet n'est permise."""
    cfg = proj_settings.load_config(project_id) or {}
    source = cfg.get("source") or {}
    framework = source.get("framework") or "inconnu"
    article_line = ""
    if recommendation:
        article_line = (
            f"\nARTICLE CONCERNE : #{recommendation.get('id')} — {recommendation.get('title')}\n"
            f"Brief : {(recommendation.get('detail') or '')[:700]}\n")
    if snapshot:
        snap = snapshot
        inspect_path = str(Path(snap["path"]) / snap["frontend_dir"]) if snap.get("frontend_dir") else snap["path"]
        project_block = f"""PROJET À INSPECTER — COPIE EN LECTURE SEULE DU CODE COMMITÉ :
- dossier à inspecter : {inspect_path}
- racine de l'export : {snap['path']}
- branche commitée exportée : {snap['branch']} (commit {str(snap.get('commit'))[:12]})
- framework configuré : {framework}

Cette copie est un export exact du code commité sur la branche principale — c'est l'état
dont partira la future intégration. Elle est dans le workspace du studio : tu peux tout
lire librement, aucune permission externe n'est nécessaire. Les chemins relatifs que tu
citeras dans tes preuves doivent être ceux du projet (ex. front/pages/index.vue), pas le
chemin absolu de l'export."""
    else:
        local_path = source.get("local_path") or "(chemin local non configuré)"
        frontend_dir = source.get("frontend_dir") or ""
        front_path = f"{local_path}\\{frontend_dir}" if frontend_dir else local_path
        project_block = f"""PROJET À INSPECTER :
- chemin local : {local_path}
- dossier frontend probable : {front_path}
- framework configuré : {framework}
- branche principale configurée : {source.get('main_branch') or 'inconnue'}"""
    return f"""Tu es Devin, en mission d'INSPECTION EDITORIALE pour le projet {project_id}.

OBJECTIF : déterminer factuellement comment intégrer des articles de blog dans ce site.
Cette mission est STRICTEMENT READ-ONLY : tu inspectes, tu ne modifies rien.

{project_block}
{article_line}
INTERDICTIONS STRICTES :
1. N'écris, ne renomme, ne supprime et ne formate AUCUN fichier.
2. N'installe aucune dépendance et ne lance aucune mutation git.
3. Ne touche à aucun secret, backend privé ou fichier exclu par la configuration.

INSPECTION ATTENDUE — sois factuel et cite les fichiers (sois efficace : arborescence
ciblée puis lectures précises, pas d'exploration exhaustive ; vise une dizaine de commandes) :
1. Existe-t-il déjà une architecture éditoriale (blog, articles, guides, ressources, contenu,
   CMS local, routes dynamiques, fichiers markdown) ?
2. Quelles routes existent ou semblent prévues ? Quels fichiers le prouvent ?
3. Quels layout, header, footer, composants, tokens CSS ou conventions visuelles doivent être réutilisés ?
4. Le site est-il multilingue ou soumis à des contraintes de routing particulières ?
5. Comment le sitemap/robots sont-ils maintenus ?
6. Faut-il une dépendance nouvelle pour rendre du markdown, ou les conventions actuelles suffisent-elles ?
7. Si aucun blog n'existe, propose le minimum maintenable : index, route article, navigation raisonnable.

FORMAT DE RÉPONSE OBLIGATOIRE — dans ton message final, produis exactement un bloc :
<{TAG}>
{{
  "blog_existant": true,
  "niveau_confiance": "eleve|moyen|faible",
  "preuves": ["chemins de fichiers ou routes observées"],
  "route_index": "/blog",
  "route_article": "/blog/<slug>",
  "slug_propose": "slug-descriptif-si-article-fourni",
  "layout_a_reutiliser": "fichiers/composants précis",
  "styles_a_reutiliser": "fichiers/classes/tokens précis",
  "navigation": "lien à ajouter ou non, avec justification",
  "sitemap": "action recommandée",
  "dependances": "aucune ou justification précise",
  "risques": ["incertitudes ou conflits éventuels"],
  "resume": "proposition courte en français"
}}
</{TAG}>

N'écris aucun texte après la balise fermante. Si une information est incertaine, utilise null
ou "incertain" plutôt que d'inventer."""


def architecture_prompt_block(architecture: dict, article_options: dict | None = None) -> str:
    """Bloc injecté dans l'implémentation après validation humaine."""
    proposal = dict(architecture.get("proposal") or {})
    validated_route = architecture.get("route_base")
    if validated_route:
        original_route = proposal.get("route_index")
        proposal["route_index"] = validated_route
        route_article = proposal.get("route_article")
        if original_route and isinstance(route_article, str):
            prefix = original_route.rstrip("/") + "/"
            if route_article.startswith(prefix):
                proposal["route_article"] = validated_route.rstrip("/") + "/" + route_article[len(prefix):]
    try:
        proposal_text = json.dumps(proposal, ensure_ascii=False, indent=2)
    except (TypeError, ValueError):
        proposal_text = ""
    if not proposal_text or proposal_text == "null":
        proposal_text = (architecture.get("proposal_text") or "")[:2500]
    else:
        proposal_text = proposal_text[:3500]
    lines = [
        "ARCHITECTURE EDITORIALE VALIDEE PAR L'UTILISATEUR — DECISION A RESPECTER :",
        f"route editoriale validee : {architecture.get('route_base') or '/blog'}",
    ]
    if architecture.get("user_notes"):
        lines.append("consignes utilisateur prioritaires : " + architecture["user_notes"])
    if proposal_text:
        lines.extend(["analyse d'architecture validee (donnees factuelles) :", proposal_text])
    options = article_options or {}
    if options.get("article_slug"):
        lines.append("slug impose pour cet article : " + options["article_slug"])
    elif proposal.get("slug_propose"):
        try:
            proposed_slug = sanitize_article_slug(str(proposal["slug_propose"]))
        except ValueError:
            proposed_slug = None
        if proposed_slug:
            lines.append("slug propose pour cet article : " + proposed_slug)
    if options.get("article_instructions"):
        lines.append("consignes ponctuelles pour cet article : " + options["article_instructions"])
    lines.append(
        "En cas de contradiction, la route validée et les consignes humaines ci-dessus priment sur la proposition brute. "
        "Si une partie de cette architecture est techniquement inapplicable, ne choisis pas "
        "silencieusement une autre structure : implémente au plus proche et signale explicitement "
        "l'écart dans le rapport final.")
    return "\n".join(lines)
