"""Contrats de données du Marketing Studio — section 12 de la mission.

Chaque étape de mission produit une enveloppe JSON conforme à StepEnvelope.
Aucune étape en échec ne peut être considérée comme réussie : le statut est
validé à la construction et les erreurs sont propagées explicitement.
"""

from __future__ import annotations

import json
import uuid
from dataclasses import dataclass, field, asdict
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Optional

SCHEMA_VERSION = "1.0"


class StepStatus(str, Enum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    PARTIAL = "partial"
    ERROR = "error"
    BLOCKED = "blocked"
    AWAITING_VALIDATION = "awaiting_validation"
    CANCELLED = "cancelled"

    @property
    def is_success(self) -> bool:
        """Seuls completed/partial sont des succès — jamais error/blocked."""
        return self in (StepStatus.COMPLETED, StepStatus.PARTIAL)


class DataNature(str, Enum):
    """Distinction impérative exigée par la mission."""
    REAL = "real"                # mesuré sur l'API/le site réel
    FIXTURE = "fixture"          # données de test clairement identifiées
    SIMULATED = "simulated"      # générées — jamais présentées comme réelles
    MISSING = "missing"          # donnée absente (ex: requête anonymisée GSC)
    ERROR = "error"              # erreur de collecte
    DERIVED = "derived"          # calculé à partir de données réelles


# Étapes canoniques du cycle SEO — section 8 de la mission
CYCLE_STEPS = [
    "init",           # A — chargement contexte, mission_id, vérification outils
    "gsc_collect",    # B — statistiques Search Console
    "audit",          # C — audit SEO technique/contenu
    "competitors",    # D — recherche concurrentielle
    "opportunities",  # E — détection et scoring des opportunités
    "actions",        # F — préparation des actions (aucune publication)
    "quality",        # G — contrôle qualité
    "record",         # H — enregistrement durable
    "measure",        # I — comparaison avec missions précédentes
]


@dataclass
class StepEnvelope:
    """Enveloppe structurée d'un résultat d'étape de mission."""
    project_id: str
    mission_id: str
    step: str
    status: str
    data_nature: str
    results: dict = field(default_factory=dict)
    evidence: list = field(default_factory=list)
    errors: list = field(default_factory=list)
    warnings: list = field(default_factory=list)
    next_action: str = ""
    data_source: str = ""
    timestamp: str = ""
    schema_version: str = SCHEMA_VERSION
    step_id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])

    def __post_init__(self):
        if not self.timestamp:
            self.timestamp = datetime.now(timezone.utc).isoformat()
        # Invariant métier : une étape en erreur ne peut pas porter le statut completed
        if self.errors and self.status == StepStatus.COMPLETED.value:
            raise ValueError(
                f"Etape {self.step}: erreurs presentes avec statut completed — incoherent"
            )
        if self.data_nature not in [e.value for e in DataNature]:
            raise ValueError(f"data_nature invalide: {self.data_nature}")

    def to_dict(self) -> dict:
        return asdict(self)

    def to_json(self) -> str:
        return json.dumps(self.to_dict(), ensure_ascii=False, indent=2)

    @classmethod
    def from_dict(cls, data: dict) -> "StepEnvelope":
        known = {f for f in cls.__dataclass_fields__}
        return cls(**{k: v for k, v in data.items() if k in known})

    def mark_error(self, message: str) -> "StepEnvelope":
        """Propage une erreur : statut error, nature error, message enregistré."""
        self.status = StepStatus.ERROR.value
        self.data_nature = DataNature.ERROR.value
        self.errors.append(message)
        return self


def new_mission_id(project_id: str) -> str:
    """Identifiant unique de mission, triable par date."""
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    return f"{project_id}-{stamp}-{uuid.uuid4().hex[:8]}"


def envelope(project_id: str, mission_id: str, step: str, **kwargs) -> StepEnvelope:
    """Constructeur raccourci avec valeurs par défaut sûres."""
    kwargs.setdefault("status", StepStatus.PENDING.value)
    kwargs.setdefault("data_nature", DataNature.MISSING.value)
    return StepEnvelope(project_id=project_id, mission_id=mission_id, step=step, **kwargs)
