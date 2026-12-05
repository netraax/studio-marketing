"""Persistance SQLite du Marketing Studio — section 11 de la mission.

Conventions :
- isolation multi-projets : project_id sur toutes les tables métier
- migrations versionnées dans MIGRATIONS (appliquées une fois, journalisées)
- prevention des doublons par contraintes UNIQUE
- aucune donnée supprimée par l'engine : historisation systematique
"""

from __future__ import annotations

import json
import os
import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DB_PATH = Path(os.environ["MARKETING_STUDIO_DB"]) if os.environ.get("MARKETING_STUDIO_DB") else ROOT / "storage" / "marketing-studio.db"

SCHEMA_VERSION = 1

MIGRATIONS = {
    1: """
    CREATE TABLE IF NOT EXISTS schema_migrations (
        version INTEGER PRIMARY KEY,
        applied_at TEXT NOT NULL
    );

    CREATE TABLE IF NOT EXISTS projects (
        project_id TEXT PRIMARY KEY,
        name TEXT NOT NULL,
        site_url TEXT NOT NULL,
        gsc_property TEXT,
        market TEXT,
        language TEXT DEFAULT 'fr',
        config_json TEXT,
        active INTEGER DEFAULT 1,
        created_at TEXT NOT NULL
    );

    CREATE TABLE IF NOT EXISTS keywords (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        project_id TEXT NOT NULL REFERENCES projects(project_id),
        query TEXT NOT NULL,
        first_seen TEXT NOT NULL,
        UNIQUE(project_id, query)
    );

    CREATE TABLE IF NOT EXISTS pages (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        project_id TEXT NOT NULL REFERENCES projects(project_id),
        url TEXT NOT NULL,
        first_seen TEXT NOT NULL,
        UNIQUE(project_id, url)
    );

    -- Statistiques GSC historisees : une ligne par periode x combinaison de dimensions
    CREATE TABLE IF NOT EXISTS gsc_stats (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        project_id TEXT NOT NULL REFERENCES projects(project_id),
        collected_at TEXT NOT NULL,
        start_date TEXT NOT NULL,
        end_date TEXT NOT NULL,
        dimensions TEXT NOT NULL,        -- ex: "query,page" ou "" pour totaux site
        dimension_keys TEXT NOT NULL,    -- ex: "vendre sur vinted|https://..." ou "_site_total"
        clicks REAL,
        impressions REAL,
        ctr REAL,
        position REAL,
        data_nature TEXT NOT NULL,       -- real | fixture | missing | error
        row_hash TEXT,
        UNIQUE(project_id, start_date, end_date, dimensions, dimension_keys, data_nature)
    );
    CREATE INDEX IF NOT EXISTS idx_gsc_stats_lookup
        ON gsc_stats(project_id, dimensions, end_date);

    CREATE TABLE IF NOT EXISTS missions (
        mission_id TEXT PRIMARY KEY,
        project_id TEXT NOT NULL REFERENCES projects(project_id),
        started_at TEXT NOT NULL,
        ended_at TEXT,
        status TEXT NOT NULL,            -- cf. StepStatus
        trigger_source TEXT,             -- manual | dashboard | scheduled
        notes TEXT
    );

    CREATE TABLE IF NOT EXISTS mission_steps (
        step_id TEXT NOT NULL,
        mission_id TEXT NOT NULL REFERENCES missions(mission_id),
        project_id TEXT NOT NULL,
        step TEXT NOT NULL,
        status TEXT NOT NULL,
        data_nature TEXT,
        envelope_json TEXT NOT NULL,     -- StepEnvelope complet
        created_at TEXT NOT NULL,
        PRIMARY KEY (mission_id, step)
    );

    CREATE TABLE IF NOT EXISTS audits (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        project_id TEXT NOT NULL REFERENCES projects(project_id),
        mission_id TEXT,
        page_url TEXT NOT NULL,
        audited_at TEXT NOT NULL,
        summary_json TEXT NOT NULL,      -- facts + findings du script
        report_path TEXT,
        data_nature TEXT NOT NULL
    );

    CREATE TABLE IF NOT EXISTS issues (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        project_id TEXT NOT NULL REFERENCES projects(project_id),
        audit_id INTEGER REFERENCES audits(id),
        finding_id TEXT NOT NULL,        -- ex: missing-canonical
        severity TEXT NOT NULL,
        page_url TEXT NOT NULL,
        evidence TEXT,
        status TEXT DEFAULT 'open',      -- open | fixed | wontfix | false_positive
        first_seen TEXT NOT NULL,
        UNIQUE(project_id, finding_id, page_url)
    );

    CREATE TABLE IF NOT EXISTS opportunities (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        project_id TEXT NOT NULL REFERENCES projects(project_id),
        mission_id TEXT,
        detected_at TEXT NOT NULL,
        query TEXT,
        page_url TEXT,
        intent TEXT,
        type TEXT NOT NULL,              -- quick_win | declining | ctr_gap | cannibalization | content_gap | technical
        score REAL,
        impact_estimate TEXT,
        effort_estimate TEXT,
        confidence TEXT,
        evidence_json TEXT,
        status TEXT DEFAULT 'proposed',  -- proposed | accepted | rejected | in_progress | done | expired
        UNIQUE(project_id, type, query, page_url)
    );

    CREATE TABLE IF NOT EXISTS recommendations (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        project_id TEXT NOT NULL REFERENCES projects(project_id),
        opportunity_id INTEGER REFERENCES opportunities(id),
        mission_id TEXT,
        created_at TEXT NOT NULL,
        action_type TEXT NOT NULL,       -- edit_page | new_article | technical_fix | internal_linking | metadata
        title TEXT NOT NULL,
        detail TEXT,
        priority TEXT,
        validation_status TEXT DEFAULT 'pending',  -- pending | approved | rejected | published
        validated_at TEXT,
        validated_by TEXT
    );

    CREATE TABLE IF NOT EXISTS articles (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        project_id TEXT NOT NULL REFERENCES projects(project_id),
        created_at TEXT NOT NULL,
        topic TEXT NOT NULL,
        target_keyword TEXT,
        intent TEXT,
        status TEXT DEFAULT 'brief',     -- brief | draft | review | approved | published | rejected
        brief_path TEXT,
        draft_path TEXT,
        final_url TEXT,                  -- renseigne SEULEMENT apres publication reelle
        published_at TEXT,
        UNIQUE(project_id, target_keyword)
    );

    CREATE TABLE IF NOT EXISTS measurements (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        project_id TEXT NOT NULL REFERENCES projects(project_id),
        recommendation_id INTEGER REFERENCES recommendations(id),
        measured_at TEXT NOT NULL,
        period_start TEXT NOT NULL,
        period_end TEXT NOT NULL,
        metric TEXT NOT NULL,            -- clicks | impressions | ctr | position
        scope TEXT NOT NULL,             -- query/page concernee
        value_before REAL,
        value_after REAL,
        data_nature TEXT NOT NULL,
        note TEXT                        -- prudence attribution : saisonnalite, recul
    );

    CREATE TABLE IF NOT EXISTS errors (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        project_id TEXT,
        mission_id TEXT,
        occurred_at TEXT NOT NULL,
        step TEXT,
        message TEXT NOT NULL,
        detail TEXT
    );

    CREATE TABLE IF NOT EXISTS costs (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        project_id TEXT,
        mission_id TEXT,
        occurred_at TEXT NOT NULL,
        provider TEXT NOT NULL,          -- google_api (gratuit) | dataforseo | devin | ...
        operation TEXT,
        cost_usd REAL DEFAULT 0.0,
        note TEXT
    );
    """,
    2: """
    -- cycle de vie des recommandations : statuts comprehensibles en francais,
    -- historique horodate de chaque transition avec preuves
    ALTER TABLE recommendations ADD COLUMN lifecycle TEXT;
    ALTER TABLE recommendations ADD COLUMN lifecycle_updated_at TEXT;

    CREATE TABLE IF NOT EXISTS recommendation_events (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        recommendation_id INTEGER NOT NULL REFERENCES recommendations(id),
        occurred_at TEXT NOT NULL,
        event_type TEXT NOT NULL,        -- validation | implementation | git | publication | mesure | revision | dedup | blocage
        status_from TEXT,
        status_to TEXT,
        evidence TEXT,                   -- preuves : diff, resultats tests, liens, details
        actor TEXT DEFAULT 'utilisateur' -- utilisateur | devin | moteur
    );
    CREATE INDEX IF NOT EXISTS idx_rec_events ON recommendation_events(recommendation_id, occurred_at);

    -- initialisation depuis l'existant : validation_status -> lifecycle
    UPDATE recommendations SET lifecycle = CASE validation_status
        WHEN 'pending' THEN 'en_attente'
        WHEN 'approved' THEN 'approuvee'
        WHEN 'rejected' THEN 'rejetee'
        WHEN 'published' THEN 'production_confirmee'
        ELSE 'en_attente' END,
        lifecycle_updated_at = COALESCE(validated_at, created_at)
    WHERE lifecycle IS NULL;
    """,
    3: """
    -- implementations : une mission d'implementation peut regrouper plusieurs
    -- recommandations compatibles, isolee dans un worktree git dedie
    CREATE TABLE IF NOT EXISTS implementations (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        project_id TEXT NOT NULL REFERENCES projects(project_id),
        run_id TEXT,                     -- mission Devin ACP ayant produit les modifications
        branch TEXT,
        worktree_path TEXT,
        base_branch TEXT,
        base_sha TEXT,
        created_at TEXT NOT NULL,
        status TEXT NOT NULL DEFAULT 'en_cours',  -- meme vocabulaire que le lifecycle
        diff_stat TEXT,
        test_results TEXT,
        commit_hash TEXT,
        pr_url TEXT,
        notes TEXT
    );

    CREATE TABLE IF NOT EXISTS implementation_recs (
        implementation_id INTEGER NOT NULL REFERENCES implementations(id),
        recommendation_id INTEGER NOT NULL REFERENCES recommendations(id),
        PRIMARY KEY (implementation_id, recommendation_id)
    );
    """,

    4: """
    -- versions d'articles : chaque redaction/revision conservee avec auteur et date
    CREATE TABLE IF NOT EXISTS article_versions (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        recommendation_id INTEGER NOT NULL REFERENCES recommendations(id),
        version_no INTEGER NOT NULL,
        content TEXT NOT NULL,
        author TEXT NOT NULL,            -- 'devin' ou 'utilisateur'
        note TEXT,
        created_at TEXT NOT NULL
    );

    CREATE INDEX IF NOT EXISTS idx_article_versions_rec ON article_versions(recommendation_id);

    -- date de publication prevue (calendrier editorial)
    ALTER TABLE recommendations ADD COLUMN scheduled_date TEXT;
    """,

    5: """
    -- plan de travail quotidien : missions guidees avec criteres de verification.
    -- les missions referencent les vraies entites (recs, implementations, runs, articles)
    -- sans dupliquer leurs donnees — la reconciliation recalcule les etats depuis les
    -- evenements reels a chaque lecture.
    CREATE TABLE IF NOT EXISTS workplan_missions (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        project_id TEXT NOT NULL REFERENCES projects(project_id),
        mission_key TEXT NOT NULL,       -- cle fonctionnelle stable (ex: 'tech:1,2,3') — anti-doublon
        plan_date TEXT NOT NULL,         -- date du jour ou la mission est apparue la premiere fois
        theme TEXT,
        title TEXT NOT NULL,
        mission_type TEXT NOT NULL,      -- template dont elle est issue
        priority TEXT NOT NULL DEFAULT 'moyenne',
        status TEXT NOT NULL DEFAULT 'a_faire',
        -- a_faire|en_cours|attente_validation|attente_donnees|terminee|bloquee|echouee|reportee|ignoree
        estimated_minutes INTEGER DEFAULT 15,
        reason TEXT,                     -- pourquoi cette mission est utile
        instructions_json TEXT,          -- etapes numerotees pedagoqiques (statiques)
        verify_spec_json TEXT,           -- criteres verifiables par le moteur (steps)
        links_json TEXT,                 -- references: rec_ids, implementation_id, run_id, article_id
        evidence_json TEXT,              -- preuves horodatees des validations automatiques
        completion_mode TEXT NOT NULL DEFAULT 'auto',  -- auto | manuel | mixte
        completed_steps INTEGER DEFAULT 0,
        total_steps INTEGER DEFAULT 1,
        ignore_reason TEXT,
        week_objective TEXT,             -- objectif hebdomadaire rattache
        roadmap_objective TEXT,          -- objectif 30 jours rattache
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL,
        status_updated_at TEXT
    );

    CREATE UNIQUE INDEX IF NOT EXISTS idx_workplan_key_active
        ON workplan_missions(project_id, mission_key);
    """,

    6: """
    -- validations manuelles d'etapes humaines (relecture diff, revue opportunites...)
    -- horodatees et distinguees des validations automatiques
    CREATE TABLE IF NOT EXISTS workplan_manual_steps (
        mission_id INTEGER NOT NULL REFERENCES workplan_missions(id),
        step_id TEXT NOT NULL,
        validated_at TEXT NOT NULL,
        actor TEXT NOT NULL DEFAULT 'utilisateur',
        PRIMARY KEY (mission_id, step_id)
    );
    """,

    7: """
    CREATE TABLE IF NOT EXISTS workplan_state (
        project_id TEXT PRIMARY KEY,
        active_mission_id INTEGER,
        guided INTEGER DEFAULT 0,
        budget_minutes INTEGER DEFAULT 30,
        updated_at TEXT
    );
    """,

    9: """
    -- Ads V1: offline only, no credentials, external campaign IDs or write capability.
    CREATE TABLE IF NOT EXISTS ads_project_policy (
        project_id TEXT PRIMARY KEY REFERENCES projects(project_id),
        enabled INTEGER NOT NULL DEFAULT 0 CHECK(enabled IN (0,1)),
        ceiling_minor INTEGER NOT NULL CHECK(ceiling_minor BETWEEN 1 AND 100000000)
    );
    CREATE TABLE IF NOT EXISTS ads_campaigns (
        project_id TEXT NOT NULL REFERENCES projects(project_id),
        campaign_id TEXT NOT NULL,
        created_at TEXT NOT NULL,
        PRIMARY KEY(project_id,campaign_id)
    );
    CREATE TABLE IF NOT EXISTS ads_campaign_versions (
        project_id TEXT NOT NULL,
        campaign_id TEXT NOT NULL,
        version INTEGER NOT NULL CHECK(version >= 1),
        digest TEXT NOT NULL CHECK(length(digest)=64),
        payload_json TEXT NOT NULL,
        created_at TEXT NOT NULL,
        PRIMARY KEY(project_id,campaign_id,version),
        UNIQUE(project_id,campaign_id,version,digest),
        FOREIGN KEY(project_id,campaign_id) REFERENCES ads_campaigns(project_id,campaign_id)
    );
    CREATE TABLE IF NOT EXISTS ads_review_events (
        project_id TEXT NOT NULL,
        campaign_id TEXT NOT NULL,
        version INTEGER NOT NULL,
        digest TEXT NOT NULL,
        decision TEXT NOT NULL CHECK(decision IN ('reviewed_local','rejected','revision_requested')),
        reviewer TEXT NOT NULL,
        reason TEXT NOT NULL,
        created_at TEXT NOT NULL,
        PRIMARY KEY(project_id,campaign_id,version),
        FOREIGN KEY(project_id,campaign_id,version,digest)
            REFERENCES ads_campaign_versions(project_id,campaign_id,version,digest)
    );
    CREATE TRIGGER IF NOT EXISTS ads_versions_immutable_update
        BEFORE UPDATE ON ads_campaign_versions BEGIN
        SELECT RAISE(ABORT,'Ads version immutable'); END;
    CREATE TRIGGER IF NOT EXISTS ads_versions_immutable_delete
        BEFORE DELETE ON ads_campaign_versions BEGIN
        SELECT RAISE(ABORT,'Ads version immutable'); END;
    CREATE TRIGGER IF NOT EXISTS ads_reviews_immutable_update
        BEFORE UPDATE ON ads_review_events BEGIN
        SELECT RAISE(ABORT,'Ads review immutable'); END;
    CREATE TRIGGER IF NOT EXISTS ads_reviews_immutable_delete
        BEFORE DELETE ON ads_review_events BEGIN
        SELECT RAISE(ABORT,'Ads review immutable'); END;
    """,

    10: """
    -- Ads V1 operationnelle : synchronisation lecture seule, recherche, rentabilite
    -- et journal des operations. Aucune donnee publicitaire simulee.
    -- La politique d'écriture est séparée pour conserver la table historique
    -- ads_project_policy strictement additive et compatible avec les données/tests existants.
    CREATE TABLE IF NOT EXISTS ads_write_policy (
        project_id TEXT PRIMARY KEY REFERENCES projects(project_id),
        write_enabled INTEGER NOT NULL DEFAULT 0 CHECK(write_enabled IN (0,1)),
        authorization_note TEXT,
        authorized_at TEXT,
        authorized_by TEXT
    );

    CREATE TABLE IF NOT EXISTS ads_sync_runs (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        project_id TEXT NOT NULL REFERENCES projects(project_id),
        customer_id TEXT,
        customer_json TEXT,
        started_at TEXT NOT NULL,
        ended_at TEXT,
        days INTEGER NOT NULL,
        status TEXT NOT NULL,            -- running | completed | error | blocked
        row_count INTEGER DEFAULT 0,
        upserted_count INTEGER DEFAULT 0,
        error TEXT,
        data_nature TEXT NOT NULL DEFAULT 'real'
    );
    CREATE INDEX IF NOT EXISTS idx_ads_sync_project ON ads_sync_runs(project_id, started_at);

    CREATE TABLE IF NOT EXISTS ads_performance_daily (
        project_id TEXT NOT NULL REFERENCES projects(project_id),
        customer_id TEXT NOT NULL,
        campaign_id TEXT NOT NULL,
        campaign_name TEXT,
        campaign_status TEXT,
        date TEXT NOT NULL,
        impressions INTEGER NOT NULL DEFAULT 0,
        clicks INTEGER NOT NULL DEFAULT 0,
        cost_micros INTEGER NOT NULL DEFAULT 0,
        conversions REAL NOT NULL DEFAULT 0,
        conversions_value REAL NOT NULL DEFAULT 0,
        collected_at TEXT NOT NULL,
        data_nature TEXT NOT NULL DEFAULT 'real',
        UNIQUE(project_id, customer_id, campaign_id, date, data_nature)
    );
    CREATE INDEX IF NOT EXISTS idx_ads_perf_project_date ON ads_performance_daily(project_id, date);
    CREATE INDEX IF NOT EXISTS idx_ads_perf_campaign ON ads_performance_daily(project_id, campaign_id, date);

    CREATE TABLE IF NOT EXISTS ads_keyword_metrics (
        project_id TEXT NOT NULL REFERENCES projects(project_id),
        keyword_normalized TEXT NOT NULL,
        keyword_text TEXT NOT NULL,
        language_id TEXT NOT NULL,
        location_id TEXT NOT NULL,
        avg_monthly_searches INTEGER,
        competition TEXT,
        competition_index INTEGER,
        low_top_of_page_bid_micros INTEGER,
        high_top_of_page_bid_micros INTEGER,
        collected_at TEXT NOT NULL,
        data_nature TEXT NOT NULL DEFAULT 'real',
        PRIMARY KEY(project_id, keyword_normalized, language_id, location_id)
    );
    CREATE INDEX IF NOT EXISTS idx_ads_keyword_project ON ads_keyword_metrics(project_id, keyword_normalized);

    CREATE TABLE IF NOT EXISTS ads_keyword_observations (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        project_id TEXT NOT NULL REFERENCES projects(project_id),
        keyword_normalized TEXT NOT NULL,
        keyword_text TEXT NOT NULL,
        language_id TEXT NOT NULL,
        location_id TEXT NOT NULL,
        avg_monthly_searches INTEGER,
        competition TEXT,
        competition_index INTEGER,
        low_top_of_page_bid_micros INTEGER,
        high_top_of_page_bid_micros INTEGER,
        metric_hash TEXT NOT NULL,
        collected_at TEXT NOT NULL,
        data_nature TEXT NOT NULL DEFAULT 'real',
        UNIQUE(project_id, keyword_normalized, language_id, location_id, metric_hash)
    );

    CREATE TABLE IF NOT EXISTS ads_conversion_facts (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        project_id TEXT NOT NULL REFERENCES projects(project_id),
        occurred_at TEXT NOT NULL,
        fact_type TEXT NOT NULL CHECK(fact_type IN ('signup_free','paid_subscription','revenue','refund')),
        source TEXT NOT NULL,            -- manual_unverified | site_backend | payment_provider | google_ads
        external_id TEXT NOT NULL DEFAULT '',
        campaign_id TEXT,
        value_minor INTEGER,
        currency TEXT DEFAULT 'EUR',
        attribution_note TEXT,
        data_nature TEXT NOT NULL DEFAULT 'manual_unverified',
        created_at TEXT NOT NULL,
        UNIQUE(project_id, fact_type, source, external_id)
    );
    CREATE INDEX IF NOT EXISTS idx_ads_conversion_project ON ads_conversion_facts(project_id, occurred_at);

    CREATE TABLE IF NOT EXISTS ads_operations (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        project_id TEXT NOT NULL REFERENCES projects(project_id),
        local_campaign_id TEXT,
        operation TEXT NOT NULL,
        status TEXT NOT NULL,            -- blocked | validate_only_ok | created_paused | error | activation_blocked
        validate_only INTEGER NOT NULL DEFAULT 1,
        payload_digest TEXT,
        request_json TEXT,
        response_json TEXT,
        error TEXT,
        actor TEXT NOT NULL,
        created_at TEXT NOT NULL,
        verified_at TEXT
    );
    CREATE INDEX IF NOT EXISTS idx_ads_operations_project ON ads_operations(project_id, created_at);

    CREATE TABLE IF NOT EXISTS ads_external_campaigns (
        project_id TEXT NOT NULL REFERENCES projects(project_id),
        local_campaign_id TEXT NOT NULL,
        customer_id TEXT NOT NULL,
        external_campaign_id TEXT,
        resource_name TEXT,
        status TEXT NOT NULL,
        last_verified_at TEXT,
        created_at TEXT NOT NULL,
        PRIMARY KEY(project_id, local_campaign_id)
    );
    """,
    11: """
    -- Module Influenceurs V1 — recherche/analyse YouTube, coordination multimarque,
    -- prospection manuelle et messagerie. Aucune donnée n'est simulée : les champs
    -- non publics restent NULL et l'interface affiche explicitement l'indisponibilité.
    CREATE TABLE IF NOT EXISTS influencers (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        youtube_channel_id TEXT UNIQUE,
        handle_normalized TEXT UNIQUE,
        handle TEXT,
        channel_name TEXT NOT NULL,
        channel_url TEXT NOT NULL,
        description TEXT,
        avatar_url TEXT,
        banner_url TEXT,
        subscribers INTEGER,
        subscribers_text TEXT,
        video_count INTEGER,
        video_count_text TEXT,
        total_views INTEGER,
        total_views_text TEXT,
        avg_views REAL,
        median_views REAL,
        min_views INTEGER,
        max_views INTEGER,
        videos_sampled INTEGER DEFAULT 0,
        last_video_published_at TEXT,
        country TEXT,
        language TEXT,
        joined_at_text TEXT,
        verified INTEGER DEFAULT 0,
        topics_json TEXT,
        external_links_json TEXT,
        socials_json TEXT,
        analysis_status TEXT NOT NULL DEFAULT 'discovered',
        analysis_error TEXT,
        first_seen_at TEXT NOT NULL,
        last_analyzed_at TEXT,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL
    );
    CREATE INDEX IF NOT EXISTS idx_influencers_name ON influencers(channel_name);

    CREATE TABLE IF NOT EXISTS influencer_videos (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        influencer_id INTEGER NOT NULL REFERENCES influencers(id) ON DELETE CASCADE,
        youtube_video_id TEXT NOT NULL,
        title TEXT NOT NULL,
        url TEXT NOT NULL,
        thumbnail_url TEXT,
        published_at TEXT,
        published_text TEXT,
        duration_seconds INTEGER,
        view_count INTEGER,
        like_count INTEGER,
        comment_count INTEGER,
        description TEXT,
        tags_json TEXT,
        data_nature TEXT NOT NULL DEFAULT 'real',
        fetched_at TEXT NOT NULL,
        UNIQUE(influencer_id, youtube_video_id)
    );
    CREATE INDEX IF NOT EXISTS idx_influencer_videos ON influencer_videos(influencer_id, published_at);

    CREATE TABLE IF NOT EXISTS influencer_stats_snapshots (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        influencer_id INTEGER NOT NULL REFERENCES influencers(id) ON DELETE CASCADE,
        captured_at TEXT NOT NULL,
        subscribers INTEGER,
        video_count INTEGER,
        total_views INTEGER,
        avg_views REAL,
        median_views REAL,
        min_views INTEGER,
        max_views INTEGER,
        videos_sampled INTEGER,
        data_nature TEXT NOT NULL DEFAULT 'real',
        source TEXT NOT NULL DEFAULT 'youtube_public',
        UNIQUE(influencer_id, captured_at)
    );

    CREATE TABLE IF NOT EXISTS influencer_emails (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        influencer_id INTEGER NOT NULL REFERENCES influencers(id) ON DELETE CASCADE,
        email TEXT NOT NULL,
        email_normalized TEXT NOT NULL,
        source_type TEXT NOT NULL,
        source_url TEXT,
        context_snippet TEXT,
        status TEXT NOT NULL DEFAULT 'found',
        syntax_valid INTEGER NOT NULL DEFAULT 1,
        is_primary INTEGER NOT NULL DEFAULT 0,
        first_seen_at TEXT NOT NULL,
        last_seen_at TEXT NOT NULL,
        UNIQUE(influencer_id, email_normalized)
    );
    CREATE INDEX IF NOT EXISTS idx_influencer_emails ON influencer_emails(email_normalized);

    CREATE TABLE IF NOT EXISTS influencer_brand_associations (
        project_id TEXT NOT NULL REFERENCES projects(project_id),
        influencer_id INTEGER NOT NULL REFERENCES influencers(id) ON DELETE CASCADE,
        relevance_score INTEGER,
        relevance_method TEXT,
        relevance_reasons_json TEXT,
        themes_json TEXT,
        fit_notes TEXT,
        prospect_status TEXT NOT NULL DEFAULT 'new',
        favorite INTEGER NOT NULL DEFAULT 0,
        archived INTEGER NOT NULL DEFAULT 0,
        notes TEXT,
        first_associated_at TEXT NOT NULL,
        updated_at TEXT NOT NULL,
        last_contacted_at TEXT,
        PRIMARY KEY(project_id, influencer_id)
    );
    CREATE INDEX IF NOT EXISTS idx_influencer_brand ON influencer_brand_associations(project_id, relevance_score);

    CREATE TABLE IF NOT EXISTS influencer_searches (
        search_id TEXT PRIMARY KEY,
        project_id TEXT NOT NULL REFERENCES projects(project_id),
        status TEXT NOT NULL,
        config_json TEXT NOT NULL,
        created_at TEXT NOT NULL,
        started_at TEXT,
        finished_at TEXT,
        progress_percent REAL DEFAULT 0,
        total_targets INTEGER DEFAULT 0,
        discovered_count INTEGER DEFAULT 0,
        analyzed_count INTEGER DEFAULT 0,
        emails_found_count INTEGER DEFAULT 0,
        relevant_count INTEGER DEFAULT 0,
        errors_count INTEGER DEFAULT 0,
        errors_json TEXT,
        current_step TEXT,
        message TEXT,
        error TEXT,
        cancel_requested INTEGER DEFAULT 0,
        data_nature TEXT NOT NULL DEFAULT 'real'
    );
    CREATE INDEX IF NOT EXISTS idx_influencer_searches_project ON influencer_searches(project_id, created_at);

    CREATE TABLE IF NOT EXISTS influencer_search_results (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        search_id TEXT NOT NULL REFERENCES influencer_searches(search_id) ON DELETE CASCADE,
        influencer_id INTEGER NOT NULL REFERENCES influencers(id) ON DELETE CASCADE,
        source_query TEXT,
        discovery_type TEXT NOT NULL,
        seed_video_id TEXT,
        seed_video_title TEXT,
        rank_position INTEGER,
        created_at TEXT NOT NULL
    );
    CREATE INDEX IF NOT EXISTS idx_influencer_search_results ON influencer_search_results(search_id);

    CREATE TABLE IF NOT EXISTS influencer_search_presets (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        project_id TEXT NOT NULL REFERENCES projects(project_id),
        name TEXT NOT NULL,
        config_json TEXT NOT NULL,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL,
        UNIQUE(project_id, name)
    );

    CREATE TABLE IF NOT EXISTS influencer_events (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        project_id TEXT,
        influencer_id INTEGER REFERENCES influencers(id) ON DELETE CASCADE,
        occurred_at TEXT NOT NULL,
        event_type TEXT NOT NULL,
        actor TEXT NOT NULL DEFAULT 'system',
        summary TEXT NOT NULL,
        detail_json TEXT
    );
    CREATE INDEX IF NOT EXISTS idx_influencer_events ON influencer_events(project_id, influencer_id, occurred_at);

    CREATE TABLE IF NOT EXISTS influencer_exclusions (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        project_id TEXT NOT NULL REFERENCES projects(project_id),
        exclusion_type TEXT NOT NULL,
        exclusion_value TEXT NOT NULL,
        influencer_id INTEGER REFERENCES influencers(id) ON DELETE SET NULL,
        reason TEXT,
        created_at TEXT NOT NULL,
        UNIQUE(project_id, exclusion_type, exclusion_value)
    );

    CREATE TABLE IF NOT EXISTS influencer_email_accounts (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        project_id TEXT NOT NULL REFERENCES projects(project_id),
        label TEXT NOT NULL,
        email_address TEXT NOT NULL,
        username TEXT NOT NULL,
        password_encrypted TEXT NOT NULL,
        smtp_host TEXT NOT NULL,
        smtp_port INTEGER NOT NULL,
        smtp_security TEXT NOT NULL DEFAULT 'starttls',
        imap_host TEXT NOT NULL,
        imap_port INTEGER NOT NULL,
        imap_security TEXT NOT NULL DEFAULT 'ssl',
        from_name TEXT,
        signature TEXT,
        enabled INTEGER NOT NULL DEFAULT 1,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL,
        last_tested_at TEXT,
        smtp_test_status TEXT,
        imap_test_status TEXT,
        test_error TEXT,
        UNIQUE(project_id, email_address)
    );

    CREATE TABLE IF NOT EXISTS influencer_email_templates (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        project_id TEXT NOT NULL REFERENCES projects(project_id),
        name TEXT NOT NULL,
        language TEXT NOT NULL DEFAULT 'fr',
        subject TEXT NOT NULL,
        body TEXT NOT NULL,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL,
        UNIQUE(project_id, name, language)
    );

    CREATE TABLE IF NOT EXISTS influencer_conversations (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        project_id TEXT NOT NULL REFERENCES projects(project_id),
        influencer_id INTEGER REFERENCES influencers(id) ON DELETE SET NULL,
        email_account_id INTEGER NOT NULL REFERENCES influencer_email_accounts(id),
        recipient_email TEXT NOT NULL,
        thread_key TEXT NOT NULL,
        subject TEXT NOT NULL,
        status TEXT NOT NULL DEFAULT 'open',
        created_at TEXT NOT NULL,
        last_message_at TEXT,
        last_direction TEXT,
        unread_count INTEGER NOT NULL DEFAULT 0,
        UNIQUE(project_id, email_account_id, thread_key)
    );
    CREATE INDEX IF NOT EXISTS idx_influencer_conversations ON influencer_conversations(project_id, last_message_at);

    CREATE TABLE IF NOT EXISTS influencer_messages (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        conversation_id INTEGER NOT NULL REFERENCES influencer_conversations(id) ON DELETE CASCADE,
        direction TEXT NOT NULL,
        kind TEXT NOT NULL,
        subject TEXT,
        body_text TEXT,
        body_html TEXT,
        from_email TEXT,
        to_email TEXT,
        message_id_header TEXT,
        in_reply_to_header TEXT,
        references_header TEXT,
        imap_uid TEXT,
        dedupe_hash TEXT UNIQUE,
        status TEXT NOT NULL,
        error TEXT,
        generation_method TEXT,
        created_at TEXT NOT NULL,
        updated_at TEXT,
        sent_at TEXT,
        received_at TEXT
    );
    CREATE INDEX IF NOT EXISTS idx_influencer_messages ON influencer_messages(conversation_id, created_at);

    CREATE TABLE IF NOT EXISTS influencer_mail_sync_runs (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        email_account_id INTEGER NOT NULL REFERENCES influencer_email_accounts(id),
        started_at TEXT NOT NULL,
        finished_at TEXT,
        status TEXT NOT NULL,
        imported_count INTEGER DEFAULT 0,
        duplicate_count INTEGER DEFAULT 0,
        error TEXT
    );
    """,
    12: """
    -- Validation V1 : distinction Shorts/vidéos longues, méthode de langue et temps d'analyse.
    ALTER TABLE influencers ADD COLUMN regular_videos_count INTEGER DEFAULT 0;
    ALTER TABLE influencers ADD COLUMN short_videos_count INTEGER DEFAULT 0;
    ALTER TABLE influencers ADD COLUMN avg_regular_views REAL;
    ALTER TABLE influencers ADD COLUMN avg_short_views REAL;
    ALTER TABLE influencers ADD COLUMN language_method TEXT;
    ALTER TABLE influencer_videos ADD COLUMN is_short INTEGER DEFAULT 0;
    ALTER TABLE influencer_videos ADD COLUMN video_format TEXT DEFAULT 'unknown';
    ALTER TABLE influencer_search_results ADD COLUMN analysis_ms INTEGER;
    """,
    13: """
    ALTER TABLE influencers ADD COLUMN language_secondary_json TEXT;
    ALTER TABLE influencers ADD COLUMN language_confidence INTEGER;
    ALTER TABLE influencers ADD COLUMN language_sources_json TEXT;
    ALTER TABLE influencers ADD COLUMN language_analyzed_at TEXT;
    ALTER TABLE influencers ADD COLUMN language_manual INTEGER DEFAULT 0;
    CREATE TABLE IF NOT EXISTS influencer_language_settings (
        project_id TEXT PRIMARY KEY REFERENCES projects(project_id),
        target_languages_json TEXT NOT NULL,
        exclude_other_languages INTEGER NOT NULL DEFAULT 0,
        exclude_unknown_language INTEGER NOT NULL DEFAULT 0,
        updated_at TEXT NOT NULL
    );
    INSERT OR IGNORE INTO influencer_language_settings (project_id,target_languages_json,exclude_other_languages,exclude_unknown_language,updated_at)
    SELECT 'vintalyze','["fr"]',1,1,datetime('now') WHERE EXISTS (SELECT 1 FROM projects WHERE project_id='vintalyze');
    INSERT OR IGNORE INTO influencer_language_settings (project_id,target_languages_json,exclude_other_languages,exclude_unknown_language,updated_at)
    SELECT 'pianity','["fr","en"]',0,0,datetime('now') WHERE EXISTS (SELECT 1 FROM projects WHERE project_id='pianity');
    """,
    14: """
    -- CRM Influenceurs et assistant Devin : relations commerciales, sécurité d'envoi,
    -- synchronisation IMAP planifiée, résultats structurés et actions recommandées.
    ALTER TABLE influencer_brand_associations ADD COLUMN is_contact INTEGER NOT NULL DEFAULT 0;
    ALTER TABLE influencer_brand_associations ADD COLUMN contact_created_at TEXT;
    ALTER TABLE influencer_brand_associations ADD COLUMN contact_source TEXT;
    ALTER TABLE influencer_brand_associations ADD COLUMN contact_missing_info INTEGER NOT NULL DEFAULT 0;
    ALTER TABLE influencer_brand_associations ADD COLUMN do_not_contact INTEGER NOT NULL DEFAULT 0;
    ALTER TABLE influencer_brand_associations ADD COLUMN commercial_priority TEXT;
    ALTER TABLE influencer_brand_associations ADD COLUMN crm_status TEXT NOT NULL DEFAULT 'discovered';
    ALTER TABLE influencer_brand_associations ADD COLUMN next_action_at TEXT;
    ALTER TABLE influencer_brand_associations ADD COLUMN next_action_type TEXT;
    ALTER TABLE influencer_brand_associations ADD COLUMN last_response_at TEXT;
    ALTER TABLE influencer_brand_associations ADD COLUMN followup_count INTEGER NOT NULL DEFAULT 0;
    ALTER TABLE influencer_brand_associations ADD COLUMN followup_enabled INTEGER NOT NULL DEFAULT 1;
    ALTER TABLE influencer_brand_associations ADD COLUMN archived_reason TEXT;

    ALTER TABLE influencer_conversations ADD COLUMN crm_status TEXT NOT NULL DEFAULT 'open';
    ALTER TABLE influencer_conversations ADD COLUMN next_action_at TEXT;
    ALTER TABLE influencer_conversations ADD COLUMN next_action_type TEXT;
    ALTER TABLE influencer_conversations ADD COLUMN followup_count INTEGER NOT NULL DEFAULT 0;
    ALTER TABLE influencer_conversations ADD COLUMN followup_enabled INTEGER NOT NULL DEFAULT 1;
    ALTER TABLE influencer_conversations ADD COLUMN followup_stopped_reason TEXT;
    ALTER TABLE influencer_conversations ADD COLUMN last_inbound_at TEXT;
    ALTER TABLE influencer_conversations ADD COLUMN last_outbound_at TEXT;
    ALTER TABLE influencer_conversations ADD COLUMN sync_suspended INTEGER NOT NULL DEFAULT 0;
    ALTER TABLE influencer_conversations ADD COLUMN do_not_contact INTEGER NOT NULL DEFAULT 0;
    ALTER TABLE influencer_conversations ADD COLUMN closed_reason TEXT;

    ALTER TABLE influencer_messages ADD COLUMN template_id INTEGER;
    ALTER TABLE influencer_messages ADD COLUMN template_variant TEXT;
    ALTER TABLE influencer_messages ADD COLUMN commercial_angle TEXT;
    ALTER TABLE influencer_messages ADD COLUMN ai_mission_id TEXT;
    ALTER TABLE influencer_messages ADD COLUMN validation_hash TEXT;
    ALTER TABLE influencer_messages ADD COLUMN validated_at TEXT;
    ALTER TABLE influencer_messages ADD COLUMN validated_by TEXT;
    ALTER TABLE influencer_messages ADD COLUMN validation_invalidated_at TEXT;
    ALTER TABLE influencer_messages ADD COLUMN send_started_at TEXT;
    ALTER TABLE influencer_messages ADD COLUMN send_attempt_count INTEGER NOT NULL DEFAULT 0;
    ALTER TABLE influencer_messages ADD COLUMN delivery_status TEXT;

    ALTER TABLE influencer_email_accounts ADD COLUMN sync_enabled INTEGER NOT NULL DEFAULT 1;
    ALTER TABLE influencer_email_accounts ADD COLUMN sync_frequency_minutes INTEGER NOT NULL DEFAULT 15;
    ALTER TABLE influencer_email_accounts ADD COLUMN next_sync_at TEXT;
    ALTER TABLE influencer_email_accounts ADD COLUMN last_sync_started_at TEXT;
    ALTER TABLE influencer_email_accounts ADD COLUMN last_sync_finished_at TEXT;
    ALTER TABLE influencer_email_accounts ADD COLUMN last_sync_status TEXT;
    ALTER TABLE influencer_email_accounts ADD COLUMN last_sync_error TEXT;
    ALTER TABLE influencer_email_accounts ADD COLUMN sync_lock_token TEXT;
    ALTER TABLE influencer_email_accounts ADD COLUMN sync_lock_until TEXT;

    ALTER TABLE influencer_email_templates ADD COLUMN category TEXT NOT NULL DEFAULT 'generic';
    ALTER TABLE influencer_email_templates ADD COLUMN approach TEXT;
    ALTER TABLE influencer_email_templates ADD COLUMN variant_key TEXT;
    ALTER TABLE influencer_email_templates ADD COLUMN version INTEGER NOT NULL DEFAULT 1;
    ALTER TABLE influencer_email_templates ADD COLUMN is_active INTEGER NOT NULL DEFAULT 1;
    ALTER TABLE influencer_email_templates ADD COLUMN created_from_message_id INTEGER;

    CREATE TABLE IF NOT EXISTS influencer_followup_settings (
        project_id TEXT PRIMARY KEY REFERENCES projects(project_id),
        followups_enabled INTEGER NOT NULL DEFAULT 1,
        first_delay_days INTEGER NOT NULL DEFAULT 4,
        second_delay_days INTEGER NOT NULL DEFAULT 7,
        max_followups INTEGER NOT NULL DEFAULT 2,
        ai_enabled INTEGER NOT NULL DEFAULT 1,
        auto_analyze_contacts INTEGER NOT NULL DEFAULT 0,
        auto_analyze_replies INTEGER NOT NULL DEFAULT 0,
        auto_prepare_followups INTEGER NOT NULL DEFAULT 0,
        updated_at TEXT NOT NULL
    );

    CREATE TABLE IF NOT EXISTS influencer_devin_missions (
        mission_id TEXT PRIMARY KEY,
        project_id TEXT NOT NULL REFERENCES projects(project_id),
        influencer_id INTEGER REFERENCES influencers(id) ON DELETE CASCADE,
        conversation_id INTEGER REFERENCES influencer_conversations(id) ON DELETE SET NULL,
        mission_type TEXT NOT NULL,
        objective TEXT,
        status TEXT NOT NULL,
        mode TEXT NOT NULL DEFAULT 'plan',
        session_id TEXT,
        model TEXT,
        thought_level TEXT,
        input_hash TEXT,
        input_json TEXT,
        result_json TEXT,
        result_valid INTEGER NOT NULL DEFAULT 0,
        validation_errors TEXT,
        error TEXT,
        usage_json TEXT,
        created_at TEXT NOT NULL,
        started_at TEXT,
        ended_at TEXT,
        cancel_requested INTEGER NOT NULL DEFAULT 0
    );
    CREATE INDEX IF NOT EXISTS idx_influencer_devin_missions ON influencer_devin_missions(project_id, influencer_id, mission_type, created_at);

    CREATE TABLE IF NOT EXISTS influencer_ai_results (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        project_id TEXT NOT NULL REFERENCES projects(project_id),
        influencer_id INTEGER REFERENCES influencers(id) ON DELETE CASCADE,
        conversation_id INTEGER REFERENCES influencer_conversations(id) ON DELETE SET NULL,
        mission_id TEXT NOT NULL REFERENCES influencer_devin_missions(mission_id) ON DELETE CASCADE,
        result_type TEXT NOT NULL,
        schema_version TEXT NOT NULL DEFAULT '1',
        structured_json TEXT NOT NULL,
        summary TEXT,
        is_current INTEGER NOT NULL DEFAULT 1,
        superseded_by INTEGER,
        created_at TEXT NOT NULL
    );
    CREATE INDEX IF NOT EXISTS idx_influencer_ai_results ON influencer_ai_results(project_id, influencer_id, result_type, is_current);

    CREATE TABLE IF NOT EXISTS influencer_actions (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        project_id TEXT NOT NULL REFERENCES projects(project_id),
        influencer_id INTEGER REFERENCES influencers(id) ON DELETE CASCADE,
        conversation_id INTEGER REFERENCES influencer_conversations(id) ON DELETE CASCADE,
        action_type TEXT NOT NULL,
        title TEXT NOT NULL,
        reason TEXT,
        payload_json TEXT,
        status TEXT NOT NULL DEFAULT 'open',
        due_at TEXT,
        source TEXT NOT NULL DEFAULT 'system',
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL,
        completed_at TEXT
    );
    CREATE INDEX IF NOT EXISTS idx_influencer_actions ON influencer_actions(project_id, status, due_at);

    CREATE TABLE IF NOT EXISTS influencer_send_audit (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        project_id TEXT NOT NULL REFERENCES projects(project_id),
        message_id INTEGER,
        conversation_id INTEGER,
        action TEXT NOT NULL,
        actor TEXT NOT NULL DEFAULT 'system',
        payload_json TEXT,
        created_at TEXT NOT NULL
    );
    CREATE INDEX IF NOT EXISTS idx_influencer_send_audit ON influencer_send_audit(project_id, message_id, created_at);

    CREATE TABLE IF NOT EXISTS influencer_chat_messages (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        project_id TEXT NOT NULL REFERENCES projects(project_id),
        influencer_id INTEGER REFERENCES influencers(id) ON DELETE CASCADE,
        conversation_id INTEGER REFERENCES influencer_conversations(id) ON DELETE SET NULL,
        mission_id TEXT REFERENCES influencer_devin_missions(mission_id) ON DELETE SET NULL,
        role TEXT NOT NULL,
        content TEXT NOT NULL,
        created_at TEXT NOT NULL
    );
    CREATE INDEX IF NOT EXISTS idx_influencer_chat ON influencer_chat_messages(project_id, influencer_id, created_at);

    CREATE TABLE IF NOT EXISTS influencer_email_template_versions (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        template_id INTEGER REFERENCES influencer_email_templates(id) ON DELETE CASCADE,
        project_id TEXT NOT NULL REFERENCES projects(project_id),
        name TEXT NOT NULL,
        language TEXT NOT NULL,
        subject TEXT NOT NULL,
        body TEXT NOT NULL,
        version INTEGER NOT NULL,
        source_mission_id TEXT,
        created_at TEXT NOT NULL
    );

    CREATE TABLE IF NOT EXISTS influencer_commercial_offers (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        project_id TEXT NOT NULL REFERENCES projects(project_id),
        influencer_id INTEGER REFERENCES influencers(id) ON DELETE CASCADE,
        conversation_id INTEGER REFERENCES influencer_conversations(id) ON DELETE SET NULL,
        offer_type TEXT NOT NULL,
        amount REAL,
        currency TEXT,
        terms_json TEXT,
        status TEXT NOT NULL DEFAULT 'mentioned',
        proposed_by TEXT,
        source_excerpt TEXT,
        created_at TEXT NOT NULL,
        validated_at TEXT,
        validated_by TEXT
    );
    """,
    15: """
    -- Distinction explicite des templates réutilisables : portée, angle commercial
    -- et angle commercial dans l'historique de versions. Les valeurs restent informatives ;
    -- l'enregistrement final est toujours manuel.
    ALTER TABLE influencer_email_template_versions ADD COLUMN category TEXT NOT NULL DEFAULT 'brand';
    ALTER TABLE influencer_email_template_versions ADD COLUMN approach TEXT;
    """,

}

# statuts canoniques du cycle de vie — cles techniques, libelles francais dans l'UI
LIFECYCLE_STATUSES = [
    "en_attente", "approuvee", "rejetee", "en_cours", "modifications_pretes",
    "tests_valides", "correction_demandee", "commit_effectue", "push_effectue",
    "production_confirmee", "mesure_en_cours", "terminee", "bloquee", "fusionnee",
]

LIFECYCLE_LABELS = {
    "en_attente": "En attente",
    "approuvee": "Approuvée",
    "rejetee": "Rejetée",
    "en_cours": "En cours de réalisation",
    "modifications_pretes": "Modifications prêtes",
    "tests_valides": "Tests validés",
    "correction_demandee": "En attente de correction",
    "commit_effectue": "Commit effectué",
    "push_effectue": "Push effectué",
    "production_confirmee": "Mise en production confirmée",
    "mesure_en_cours": "Mesure des résultats en cours",
    "terminee": "Terminée",
    "bloquee": "Bloquée ou en échec",
    "fusionnee": "Fusionnée (doublon)",
}


def set_lifecycle(conn: sqlite3.Connection, rec_id: int, new_status: str,
                  event_type: str, evidence: str | None = None,
                  actor: str = "utilisateur") -> None:
    """Transition de cycle de vie — enregistre l'evenement horodate avec preuves.
    Chaque changement est trace : qui, quand, quoi, pourquoi."""
    if new_status not in LIFECYCLE_STATUSES:
        raise ValueError(f"statut inconnu: {new_status}")
    row = conn.execute("SELECT lifecycle FROM recommendations WHERE id=?", (rec_id,)).fetchone()
    if not row:
        raise KeyError(f"recommandation #{rec_id} inconnue")
    now = datetime.now(timezone.utc).isoformat()
    conn.execute(
        "UPDATE recommendations SET lifecycle=?, lifecycle_updated_at=? WHERE id=?",
        (new_status, now, rec_id))
    conn.execute(
        """INSERT INTO recommendation_events
           (recommendation_id, occurred_at, event_type, status_from, status_to, evidence, actor)
           VALUES (?, ?, ?, ?, ?, ?, ?)""",
        (rec_id, now, event_type, row["lifecycle"], new_status, evidence, actor))
    conn.commit()


def connect(db_path: Path | None = None) -> sqlite3.Connection:
    path = db_path or DB_PATH
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def migrate(conn: sqlite3.Connection) -> int:
    """Applique les migrations manquantes. Retourne la version finale."""
    conn.execute(
        "CREATE TABLE IF NOT EXISTS schema_migrations "
        "(version INTEGER PRIMARY KEY, applied_at TEXT NOT NULL)"
    )
    row = conn.execute("SELECT MAX(version) AS v FROM schema_migrations").fetchone()
    current = row["v"] or 0
    for version in sorted(MIGRATIONS):
        if version > current:
            conn.executescript(MIGRATIONS[version])
            conn.execute(
                "INSERT INTO schema_migrations (version, applied_at) VALUES (?, ?)",
                (version, datetime.now(timezone.utc).isoformat()),
            )
    conn.commit()
    row = conn.execute("SELECT MAX(version) AS v FROM schema_migrations").fetchone()
    return row["v"] or 0


def _ensure_column(conn, table, column, decl):
    exists = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (table,)).fetchone()
    if not exists:
        return
    cols = [r[1] for r in conn.execute(f"PRAGMA table_info({table})").fetchall()]
    if column not in cols:
        try:
            conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {decl}")
            conn.commit()
        except sqlite3.OperationalError as exc:
            if "duplicate column name" not in str(exc).lower():
                raise


def ensure_columns(conn):
    """Ajouts de colonnes idempotents — contrairement aux migrations scriptees."""
    _ensure_column(conn, "recommendations", "article_run_id", "TEXT")
    _ensure_column(conn, "implementations", "pr_number", "INTEGER")
    _ensure_column(conn, "implementations", "pr_url", "TEXT")
    _ensure_column(conn, "implementations", "target_repo", "TEXT")
    _ensure_column(conn, "implementations", "target_local_path", "TEXT")
    _ensure_column(conn, "implementations", "base_commit", "TEXT")
    _ensure_column(conn, "implementations", "base_sha", "TEXT")



def upsert_project(conn: sqlite3.Connection, config: dict) -> None:
    conn.execute(
        """INSERT INTO projects (project_id, name, site_url, gsc_property, market, language, config_json, created_at)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?)
           ON CONFLICT(project_id) DO UPDATE SET
             name=excluded.name, site_url=excluded.site_url,
             gsc_property=excluded.gsc_property, config_json=excluded.config_json""",
        (
            config["project_id"], config["name"], config["site_url"],
            config.get("gsc_property"), config.get("market"),
            config.get("language", "fr"), json.dumps(config, ensure_ascii=False),
            datetime.now(timezone.utc).isoformat(),
        ),
    )
    conn.commit()


def insert_step(conn: sqlite3.Connection, envelope_dict: dict) -> None:
    conn.execute(
        """INSERT INTO mission_steps (step_id, mission_id, project_id, step, status, data_nature, envelope_json, created_at)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?)
           ON CONFLICT(mission_id, step) DO UPDATE SET
             status=excluded.status, data_nature=excluded.data_nature,
             envelope_json=excluded.envelope_json, created_at=excluded.created_at""",
        (
            envelope_dict["step_id"], envelope_dict["mission_id"], envelope_dict["project_id"],
            envelope_dict["step"], envelope_dict["status"], envelope_dict["data_nature"],
            json.dumps(envelope_dict, ensure_ascii=False),
            datetime.now(timezone.utc).isoformat(),
        ),
    )
    conn.commit()


def insert_gsc_rows(conn: sqlite3.Connection, project_id: str, collected_at: str,
                    start_date: str, end_date: str, dimensions: str,
                    rows: list[dict], data_nature: str) -> int:
    """Insere des lignes de stats GSC. Idempotent via la contrainte UNIQUE.

    data_nature doit etre 'real' ou 'fixture' — jamais confondus grace a la cle unique.
    """
    import hashlib
    count = 0
    for row in rows:
        keys = row.get("keys") or []
        dim_keys = "|".join(keys) if keys else "_site_total"
        row_hash = hashlib.sha256(
            f"{project_id}{start_date}{end_date}{dimensions}{dim_keys}".encode()
        ).hexdigest()[:16]
        try:
            conn.execute(
                """INSERT INTO gsc_stats
                   (project_id, collected_at, start_date, end_date, dimensions, dimension_keys,
                    clicks, impressions, ctr, position, data_nature, row_hash)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (project_id, collected_at, start_date, end_date, dimensions, dim_keys,
                 row.get("clicks"), row.get("impressions"), row.get("ctr"), row.get("position"),
                 data_nature, row_hash),
            )
            count += 1
        except sqlite3.IntegrityError:
            pass  # doublon — deja collecte, ne pas re-inserer (reprise sans doublon)
    conn.commit()
    return count


def get_connection(db_path: Path | None = None) -> sqlite3.Connection:
    conn = connect(db_path)
    migrate(conn)
    ensure_columns(conn)
    return conn


if __name__ == "__main__":
    conn = get_connection()
    version = conn.execute("SELECT MAX(version) AS v FROM schema_migrations").fetchone()["v"]
    tables = [r["name"] for r in conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")]
    print(f"schema version: {version}")
    print(f"tables ({len(tables)}): {', '.join(tables)}")
    conn.close()
    sys.exit(0)
