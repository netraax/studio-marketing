"""Importe les recommandations de l'audit Pianity (reports/pianity/2026-12-01/AUDIT.md)
dans la table recommendations — idempotent, sans doublon (cle titre+projet).

Usage : .venv/Scripts/python.exe scripts/import_pianity_audit_recs.py
"""
import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from engine.db import DB_PATH

AUDIT_REF = "audit reports/pianity/2026-12-01/AUDIT.md (47 controles x 10 pages, mesures reelles)"

RECS = [
    {
        "action_type": "edit_page", "priority": "haute",
        "title": "Enrichir /alternative-simply-piano-flowkey-sans-partition (FR)",
        "detail": ("Page money a 767 mots, position ~18 (page 2) sur le cluster alternatives "
                   "(flowkey alternative 120 imp, simply piano alternative pos 11 — intention commerciale forte). "
                   "Ajouter tableau comparatif pianity/flowkey/simply piano, prix, avantages/inconvenients, "
                   "pour qui, FAQ — objectif 1800-2200 mots. Aucun texte de comparaison invente : "
                   "verifier chaque affirmation produit. Source : " + AUDIT_REF),
    },
    {
        "action_type": "edit_page", "priority": "moyenne",
        "title": "Decliner la page alternative enrichie dans les 4 autres langues",
        "detail": ("Apres validation humaine de la version FR : adaptation en/en/es/de/it "
                   "(hreflang deja parfait, tout est pret). Controler le contenu duplique entre langues "
                   "(point non verifie de l'audit). Sequencage : depend de l'enrichissement FR. "
                   "Source : " + AUDIT_REF),
    },
    {
        "action_type": "technical_fix", "priority": "moyenne",
        "title": "Ajouter l'attribut lang dynamique au <html>",
        "detail": ("Absent sur 10/10 pages auditees. Google s'appuie sur le hreflang (correct) mais pas "
                   "les autres moteurs/outils. Correctif trivial : un seul endroit du layout Nuxt, "
                   "benefice site entier x5 langues. Source : " + AUDIT_REF),
    },
    {
        "action_type": "technical_fix", "priority": "moyenne",
        "title": "Ajouter dimensions width/height aux images",
        "detail": ("images-missing-dimensions detecte sur les 10 pages — decalages de layout (CLS, "
                   "Core Web Vitals). Meme defaut que Vintalyze avait corrige. Petit commit, benefice "
                   "site entier. Source : " + AUDIT_REF),
    },
    {
        "action_type": "metadata", "priority": "moyenne",
        "title": "Raccourcir titles et meta descriptions trop longs",
        "detail": ("5/10 pages auditees ont des titles/descriptions trop longs — troncation dans les SERP. "
                   "Cible : title ~50-60c, description ~150-155c. Detail par page dans les JSON bruts "
                   "page_checks_*.json du dossier d'audit. Source : " + AUDIT_REF),
    },
    {
        "action_type": "new_article", "priority": "basse",
        "title": "Programme blog : 1 article/semaine requetes informationnelles piano",
        "detail": ("Blog quasi vide : index 67-71 mots, un seul article par langue. Le recit fondateur "
                   "(1133 mots) prouve que le format tient. Cible : requetes informationnelles piano "
                   "en lien avec les pages alternatives. Rythme hebdomadaire, chaque article valide "
                   "humainement avant publication. Source : " + AUDIT_REF),
    },
]


def main() -> int:
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    now = datetime.now(timezone.utc).isoformat()
    inserted, skipped = 0, 0
    for rec in RECS:
        exists = conn.execute(
            "SELECT id FROM recommendations WHERE project_id='pianity' AND title=?", (rec["title"],)
        ).fetchone()
        if exists:
            skipped += 1
            print(f"  deja presente (#{exists['id']}) : {rec['title'][:60]}")
            continue
        conn.execute(
            """INSERT INTO recommendations
               (project_id, created_at, action_type, title, detail, priority,
                validation_status, lifecycle, lifecycle_updated_at)
               VALUES ('pianity', ?, ?, ?, ?, ?, 'pending', 'en_attente', ?)""",
            (now, rec["action_type"], rec["title"], rec["detail"], rec["priority"], now))
        inserted += 1
        print(f"  inseree : [{rec['priority']}] {rec['title'][:60]}")
    conn.commit()
    total = conn.execute("SELECT COUNT(*) FROM recommendations WHERE project_id='pianity'").fetchone()[0]
    conn.close()
    print(f"\n{inserted} inseree(s), {skipped} deja presente(s) — total pianity : {total}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
