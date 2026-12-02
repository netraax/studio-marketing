"""Resolveur ProjectContext unique — point d'entree valide de toute operation projet.

Contrat (roadmap lot A) :
- identifiant stable et non traversable (pas de "..", separateurs ou formes exotiques)
- coherence obligatoire entre la base SQLite et clients/<id>/config.json —
  une divergence est un refus explicite, jamais un arbitrage silencieux
- capacites declarees avec raisons honnetes (gsc, git, ads, planner) — une operation
  exigeant une capacite absente est refusee avec la raison, sans fallback vers un
  autre projet ni valeurs implicites
- aucune invention : les domaines autorisés derivent du site_url configure,
  le depot est normalise, la branche est explicite

Ce module ne remplace pas les verifications operationnelles (verify_worktree,
implementation_target) — il les precede : on ne commence meme pas sans contexte valide.
"""
from __future__ import annotations

import re
import sqlite3
from dataclasses import dataclass, field
from urllib.parse import urlparse

from engine.project_target import normalize_repo

ID_PATTERN = re.compile(r"[a-z0-9][a-z0-9_-]{0,63}")


class UnknownProjectError(ValueError):
    """Projet inconnu ou identifiant invalide — refus explicite, pas de fallback."""


class ProjectConfigError(ValueError):
    """Configuration incoherente ou capacite requise absente."""


@dataclass(frozen=True)
class ProjectContext:
    project_id: str
    name: str
    site_url: str
    hosts: frozenset
    gsc_property: str | None
    market: str | None
    language: str
    languages: tuple
    objectives: tuple
    competitors: tuple
    capabilities: dict = field(default_factory=dict)
    source: dict | None = None
    raw_config: dict = field(default_factory=dict, repr=False)

    def require(self, capability: str) -> None:
        """Exige une capacite. Refus explicite avec la raison configuree — le prix
        de l'honnetete : une operation impossible doit echouer ici, pas plus tard."""
        cap = self.capabilities.get(capability) or {"available": False, "reason": "capacite inconnue"}
        if not cap["available"]:
            raise ProjectConfigError(
                f"capacite '{capability}' indisponible pour {self.project_id} : {cap['reason']}")

    def has(self, capability: str) -> bool:
        return bool((self.capabilities.get(capability) or {}).get("available"))


def validate_project_id(project_id: str) -> str:
    """ID stable, non traversable. Toute autre forme est refusee avant tout acces disque."""
    if not isinstance(project_id, str) or not ID_PATTERN.fullmatch(project_id):
        raise UnknownProjectError("identifiant projet invalide")
    return project_id


def _hosts_for(site_url: str) -> frozenset:
    host = (urlparse(site_url).netloc or "").lower()
    if not host:
        return frozenset()
    hosts = {host}
    if host.startswith("www."):
        hosts.add(host[4:])
    else:
        hosts.add("www." + host)
    return frozenset(hosts)


def _capabilities(cfg: dict) -> dict:
    caps = {}
    gsc_prop = cfg.get("gsc_property")
    caps["gsc"] = {"available": bool(gsc_prop),
                   "reason": None if gsc_prop else "propriete Search Console non configuree"}

    src = cfg.get("source") or {}
    git_missing = [k for k in ("local_path", "github_repo", "main_branch") if not src.get(k)]
    caps["git"] = {"available": not git_missing,
                   "reason": None if not git_missing else "source incomplet : " + ", ".join(git_missing)}

    ads = cfg.get("google_ads") or {}
    customer = ads.get("customer_id")
    caps["ads"] = {"available": bool(customer),
                   "reason": None if customer else "aucun compte Google Ads associe explicitement"}

    kd = cfg.get("keyword_discovery") or {}
    kd_customer = kd.get("customer_id") or customer
    caps["planner"] = {"available": bool(kd.get("enabled") and kd_customer),
                       "reason": None if (kd.get("enabled") and kd_customer)
                       else "decouverte non activee ou compte Keyword Planner explicite absent"}
    return caps


def resolve_project(conn: sqlite3.Connection, project_id: str) -> ProjectContext:
    """Resolution unique : DB + config fichier, coherence exigee, capacites calculees.

    Leve UnknownProjectError si le projet n'existe pas (nulle part ailleurs chercher),
    ProjectConfigError si DB et config se contredisent sur l'identite du site.
    """
    validate_project_id(project_id)

    row = conn.execute(
        "SELECT project_id, name, site_url, gsc_property, market, language, active "
        "FROM projects WHERE project_id=?", (project_id,)).fetchone()

    from dashboard.backend.settings import load_config
    cfg = load_config(project_id)

    if row is None and cfg is None:
        raise UnknownProjectError(f"projet inconnu: {project_id}")
    if cfg is None:
        raise ProjectConfigError(f"configuration fichier absente pour {project_id} — refus de deviner")
    if cfg.get("project_id") != project_id:
        raise ProjectConfigError("la configuration declare un autre project_id — incoherence majeure")
    if row is None:
        raise ProjectConfigError(f"projet {project_id} absent de la base — enregistrement incomplet")

    cfg_url = (cfg.get("site_url") or "").rstrip("/").lower()
    db_url = (row["site_url"] or "").rstrip("/").lower()
    if cfg_url and db_url and cfg_url != db_url:
        raise ProjectConfigError(
            f"site_url diverge entre base ({db_url}) et configuration ({cfg_url}) — arbitrage manuel requis")

    src = cfg.get("source") or {}
    source = None
    if src.get("github_repo"):
        try:
            source = {"repo": normalize_repo(src["github_repo"]),
                      "branch": src.get("main_branch"),
                      "local_path": src.get("local_path"),
                      "frontend_dir": src.get("frontend_dir"),
                      "deploy_system": src.get("deploy_system")}
        except ValueError as exc:
            raise ProjectConfigError(f"depot source invalide: {exc}") from exc

    business = cfg.get("business") or {}
    lang = cfg.get("language") or row["language"] or "fr"
    languages = tuple(cfg.get("languages") or [lang])

    return ProjectContext(
        project_id=project_id,
        name=cfg.get("name") or row["name"],
        site_url=cfg.get("site_url") or row["site_url"],
        hosts=_hosts_for(cfg.get("site_url") or row["site_url"] or ""),
        gsc_property=cfg.get("gsc_property") or row["gsc_property"],
        market=cfg.get("market") or row["market"],
        language=lang,
        languages=languages,
        objectives=tuple(business.get("objectives") or []),
        competitors=tuple(business.get("competitors") or []),
        capabilities=_capabilities(cfg),
        source=source,
        raw_config=cfg,
    )
