"""Single local Devin preference store shared by both mission managers.

No network request on GET or preference resolution. Discovery is explicit, uses
a disposable ACP session without a prompt, and does not change global CLI config.
"""
from __future__ import annotations

import json
import re
import sqlite3
import threading
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from .acp import AcpConnection, AcpError, DEVIN_CLI

INHERIT = None
CLI_DEFAULT = "__cli_default__"
DEFAULTS = {"model": None, "thought_level": None}
CATEGORIES = ("model", "thought_level")
ALIASES = {"model": {"model"}, "thought_level": {"thought_level", "thinking_budget", "reasoning_effort", "thinking"}}
_probe_lock = threading.Lock()
SCHEMA = """CREATE TABLE IF NOT EXISTS studio_devin_settings(
    key TEXT PRIMARY KEY, value_json TEXT NOT NULL
)"""
EVIDENCE_SCHEMA = """CREATE TABLE IF NOT EXISTS studio_devin_run_config(
    manager TEXT NOT NULL, run_id TEXT NOT NULL, requested_json TEXT NOT NULL,
    confirmed_json TEXT, PRIMARY KEY(manager,run_id)
)"""

def ident(value):
    return value if isinstance(value, str) and re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.:-]{0,127}", value) else None

def catalog(options):
    result = {}
    for category in CATEGORIES:
        matches = [o for o in options if isinstance(o, dict) and o.get("type","select") == "select"
                   and (o.get("category") == category or
                        (not o.get("category") and o.get("id") in ALIASES[category]))] if isinstance(options,list) else []
        if len(matches) != 1:
            continue
        option = matches[0]
        if not ident(option.get("id")):
            continue
        choices = {}
        raw = option.get("options")
        for group in raw if isinstance(raw,list) else []:
            if not isinstance(group,dict):
                continue
            nested = group.get("options")
            for item in nested if isinstance(nested,list) else [group]:
                if not isinstance(item,dict) or not ident(item.get("value")):
                    continue
                value = item["value"]
                label = item.get("name")
                choices[value] = label[:120] if isinstance(label,str) else value
        result[category] = {"id": option["id"], "current": ident(option.get("currentValue")),
                            "choices": [{"value":v,"name":n} for v,n in choices.items()]}
    return result

def _read(conn,key,default):
    if not conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='studio_devin_settings'").fetchone():
        return default
    row=conn.execute("SELECT value_json FROM studio_devin_settings WHERE key=?",(key,)).fetchone()
    return json.loads(row[0]) if row else default

def _write(conn,key,value):
    conn.execute(SCHEMA)
    conn.execute("INSERT INTO studio_devin_settings VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value_json=excluded.value_json",
                 (key,json.dumps(value,ensure_ascii=False)))

def preferences(conn):
    return _read(conn,"preferences",dict(DEFAULTS))

def state(conn):
    return {"preferences":preferences(conn),"catalogs":_read(conn,"catalogs",{}),
            "models":_read(conn,"models",[]),"cli_found":Path(DEVIN_CLI).is_file()}

def resolve(conn,model=None,thought=None):
    """Snapshot defaults at launch; different model does not inherit foreign effort."""
    prefs=preferences(conn)
    for value in (model,thought):
        if value is not None and value != CLI_DEFAULT and not ident(value):
            raise ValueError("Identifiant Devin invalide")
    effective_model = prefs["model"] if model is None else None if model == CLI_DEFAULT else model
    effective_thought = (prefs["thought_level"] if effective_model == prefs["model"] and model != CLI_DEFAULT else None) if thought is None else None if thought == CLI_DEFAULT else thought
    return {"model":effective_model,"thought_level":effective_thought}

def save(conn,values):
    if not isinstance(values,dict) or set(values) != set(CATEGORIES):
        raise ValueError("Préférences IA invalides")
    current=state(conn)
    model,effort=values["model"],values["thought_level"]
    if model is not None and (not ident(model) or model not in {x["value"] for x in current["models"]}):
        raise ValueError("Modèle absent du catalogue ACP observé")
    choices=current["catalogs"].get(model or "",{}).get("options",{}).get("thought_level",{}).get("choices",[])
    if effort is not None and (not ident(effort) or effort not in {x["value"] for x in choices}):
        raise ValueError("Réflexion non observée pour ce modèle : actualiser le catalogue")
    _write(conn,"preferences",values)
    return state(conn)

def apply(conn,session_id,options,requested):
    """Verify every requested option, using IDs returned by ACP, before prompt."""
    for category in CATEGORIES:
        wanted=requested.get(category)
        if wanted is None:
            continue
        observed=catalog(options).get(category,{})
        if wanted not in {x["value"] for x in observed.get("choices",[])}:
            raise AcpError("Option Devin indisponible : "+category)
        if observed.get("current") != wanted:
            response=conn.set_config_option(session_id,observed["id"],wanted)
            options=response.get("configOptions") if isinstance(response,dict) else None
            if catalog(options).get(category,{}).get("current") != wanted:
                raise AcpError("Sélection Devin non confirmée : "+category)
    final=catalog(options)
    for category in CATEGORIES:
        if requested.get(category) is not None and final.get(category,{}).get("current") != requested[category]:
            raise AcpError("Configuration finale Devin différente : "+category)
    return options

def confirmed(options):
    c=catalog(options)
    return {k:c.get(k,{}).get("current") for k in CATEGORIES}

def discover(db_path,root,model=None,factory=None):
    if model is not None and not ident(model):
        raise ValueError("Identifiant Devin invalide")
    if not _probe_lock.acquire(blocking=False):
        raise ValueError("Une découverte ACP est déjà en cours")
    try:
        # Discovery never borrows a real mission's connection or session.
        client=(factory or AcpConnection)(cwd=str(root))
        session=None
        try:
            client.on_request=lambda msg: client.respond(msg["id"],{"outcome":{"outcome":"cancelled"}}) if msg.get("method")=="session/request_permission" else None
            initialized=client.initialize()
            if initialized.get("protocolVersion") != 1:
                raise AcpError("Version ACP non confirmée")
            session=client.new_session(str(root))
            sid=session.get("sessionId")
            if not sid:
                raise AcpError("Session de découverte non confirmée")
            initial=session.get("configOptions")
            options=apply(client,sid,initial,{"model":model,"thought_level":None})
        finally:
            client.close()
        if client.alive or (factory is None and client.proc.poll() is None):
            raise AcpError("Fermeture de la session de découverte non confirmée")
        with closing(sqlite3.connect(str(db_path),timeout=10)) as db:
            with db:
                db.execute("BEGIN IMMEDIATE")
                current=state(db)
                models={x["value"]:x for x in catalog(initial).get("model",{}).get("choices",[])}
                models.update({x["value"]:x for x in catalog(options).get("model",{}).get("choices",[])})
                # Preserve actual variants in the authoritative initial list.
                _write(db,"models",list(models.values()))
                catalogs=current["catalogs"]
                catalogs[model or ""]={"at":datetime.now(timezone.utc).isoformat(),"options":catalog(options)}
                _write(db,"catalogs",catalogs)
            return state(db)
    finally:
        _probe_lock.release()

def record(conn,manager,run_id,requested,actual=None):
    conn.execute(EVIDENCE_SCHEMA)
    conn.execute("""INSERT INTO studio_devin_run_config VALUES(?,?,?,?)
        ON CONFLICT(manager,run_id) DO UPDATE SET confirmed_json=excluded.confirmed_json""",
        (manager,run_id,json.dumps(requested),json.dumps(actual) if actual is not None else None))

def evidence(conn,manager,run_id):
    if not conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='studio_devin_run_config'").fetchone():
        return {}
    row=conn.execute("SELECT requested_json,confirmed_json FROM studio_devin_run_config WHERE manager=? AND run_id=?",(manager,run_id)).fetchone()
    return {"requested_config":json.loads(row[0]),"confirmed_config":json.loads(row[1]) if row[1] else None} if row else {}
