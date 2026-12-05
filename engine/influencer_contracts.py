"""Contrats de sortie structurés des missions Devin Influenceurs.

Les objets validés sont des données métier exploitables par le backend et le
frontend — jamais des commandes exécutées automatiquement.
"""
from __future__ import annotations

from typing import Any

SCHEMA_VERSION = "1"

ALLOWED_PRIORITIES = {"low", "medium", "high", "avoid"}
ALLOWED_ACTIONS = {
    "none", "first_contact", "send_reply", "prepare_followup", "review_partnership",
    "manual_verification", "archive", "do_not_contact",
}
ALLOWED_INTENTS = {
    "interested", "question", "premium_access_request", "paid_collaboration",
    "commercial_proposal", "counter_proposal", "refusal", "unsubscribe",
    "automatic_reply", "ambiguous", "needs_verification", "other",
}


def _is_str_list(value) -> bool:
    return isinstance(value, list) and all(isinstance(x, str) for x in value)


def _require(obj: dict, path: str, key: str, typ, errors: list[str]):
    if key not in obj:
        errors.append(f"{path}.{key}: champ manquant")
        return None
    value = obj[key]
    if typ == "str" and not isinstance(value, str):
        errors.append(f"{path}.{key}: chaîne requise")
    elif typ == "str_list" and not _is_str_list(value):
        errors.append(f"{path}.{key}: liste de chaînes requise")
    elif typ == "dict" and not isinstance(value, dict):
        errors.append(f"{path}.{key}: objet requis")
    elif typ == "list" and not isinstance(value, list):
        errors.append(f"{path}.{key}: liste requise")
    elif typ == "bool" and not isinstance(value, bool):
        errors.append(f"{path}.{key}: booléen requis")
    return value


def validate_draft(item: Any, path: str, errors: list[str]) -> None:
    if not isinstance(item, dict):
        errors.append(f"{path}: objet requis")
        return
    for key in ("label", "subject", "body", "language", "approach"):
        _require(item, path, key, "str", errors)
    if item.get("body") and len(item["body"]) > 12000:
        errors.append(f"{path}.body: contenu trop long")
    if item.get("language") and not isinstance(item.get("language"), str):
        errors.append(f"{path}.language: code langue invalide")


def validate_suggested_action(value: Any, path: str, errors: list[str]) -> None:
    if value is None:
        return
    if not isinstance(value, dict):
        errors.append(f"{path}: objet requis")
        return
    typ = _require(value, path, "type", "str", errors)
    if typ and typ not in ALLOWED_ACTIONS:
        errors.append(f"{path}.type: valeur non autorisée ({typ})")
    _require(value, path, "reason", "str", errors)
    if "requires_human_validation" in value and not isinstance(value["requires_human_validation"], bool):
        errors.append(f"{path}.requires_human_validation: booléen requis")
    else:
        value["requires_human_validation"] = True


def validate_analysis(payload: dict, errors: list[str]) -> None:
    analysis = _require(payload, "analysis", "analysis", "dict", errors)
    if not isinstance(analysis, dict):
        return
    for key in ("summary", "recommended_angle", "priority", "language"):
        _require(analysis, "analysis", key, "str", errors)
    for key in ("strengths", "concerns", "recommended_features", "uncertainties", "missing_information"):
        if key not in analysis:
            analysis[key] = []
        _require(analysis, "analysis", key, "str_list", errors)
    if analysis.get("priority") not in ALLOWED_PRIORITIES:
        errors.append("analysis.priority: doit être low, medium, high ou avoid")
    validate_suggested_action(payload.get("suggested_action"), "suggested_action", errors)
    if "drafts" in payload:
        if not isinstance(payload["drafts"], list):
            errors.append("drafts: liste requise")
        else:
            for i, item in enumerate(payload["drafts"][:6]):
                validate_draft(item, f"drafts[{i}]", errors)


def validate_outreach(payload: dict, errors: list[str]) -> None:
    _require(payload, "strategy", "strategy", "dict", errors)
    drafts = _require(payload, "drafts", "drafts", "list", errors)
    if isinstance(drafts, list):
        if not drafts:
            errors.append("drafts: au moins une proposition requise")
        if len(drafts) > 6:
            errors.append("drafts: maximum 6 propositions")
        for i, item in enumerate(drafts):
            validate_draft(item, f"drafts[{i}]", errors)
    validate_suggested_action(payload.get("suggested_action"), "suggested_action", errors)


def validate_reply_analysis(payload: dict, errors: list[str]) -> None:
    analysis = _require(payload, "reply_analysis", "reply_analysis", "dict", errors)
    if not isinstance(analysis, dict):
        return
    for key in ("summary", "intent", "confidence", "next_action"):
        _require(analysis, "reply_analysis", key, "str", errors)
    for key in ("questions", "conditions", "verification_needed", "source_excerpts"):
        if key not in analysis:
            analysis[key] = []
        _require(analysis, "reply_analysis", key, "str_list", errors)
    if analysis.get("intent") not in ALLOWED_INTENTS:
        errors.append(f"reply_analysis.intent: valeur non autorisée ({analysis.get('intent')})")
    if "proposed_price" in analysis and analysis["proposed_price"] is not None:
        price = analysis["proposed_price"]
        if not isinstance(price, dict) or not isinstance(price.get("amount"), (int, float)) or not isinstance(price.get("currency"), str):
            errors.append("reply_analysis.proposed_price: {amount:number,currency:string} requis")
        elif not price.get("source_excerpt"):
            errors.append("reply_analysis.proposed_price.source_excerpt: passage source requis")
    if "draft_reply" in payload and payload["draft_reply"] is not None:
        validate_draft(payload["draft_reply"], "draft_reply", errors)
    validate_suggested_action(payload.get("suggested_action"), "suggested_action", errors)


def validate_chat(payload: dict, errors: list[str]) -> None:
    _require(payload, "answer", "answer", "str", errors)
    if "facts" in payload:
        _require(payload, "facts", "facts", "str_list", errors)
    if "uncertainties" in payload:
        _require(payload, "uncertainties", "uncertainties", "str_list", errors)
    validate_suggested_action(payload.get("suggested_action"), "suggested_action", errors)
    if "draft" in payload and payload["draft"] is not None:
        validate_draft(payload["draft"], "draft", errors)


def validate_performance(payload: dict, errors: list[str]) -> None:
    for key in ("summary",):
        _require(payload, key, key, "str", errors)
    for key in ("insights", "recommendations", "limitations"):
        _require(payload, key, key, "str_list", errors)


def validate_structured_result(mission_type: str, payload: Any,
                               expected_project: str | None = None,
                               expected_influencer: int | None = None) -> tuple[bool, list[str]]:
    errors: list[str] = []
    if not isinstance(payload, dict):
        return False, ["le résultat doit être un objet JSON"]
    if expected_project and payload.get("project_id") not in (None, expected_project):
        errors.append("project_id: ne correspond pas à la marque de la mission")
    if expected_influencer and payload.get("influencer_id") not in (None, expected_influencer):
        errors.append("influencer_id: ne correspond pas au contact de la mission")
    if mission_type == "influencer_analysis":
        validate_analysis(payload, errors)
    elif mission_type in ("influencer_outreach_draft", "influencer_reply_draft", "influencer_followup", "influencer_negotiation_assist", "influencer_template_assist"):
        validate_outreach(payload, errors)
    elif mission_type == "influencer_reply_analysis":
        validate_reply_analysis(payload, errors)
    elif mission_type == "influencer_chat":
        validate_chat(payload, errors)
    elif mission_type == "influencer_performance_review":
        validate_performance(payload, errors)
    else:
        errors.append(f"type de mission inconnu: {mission_type}")
    return not errors, errors
