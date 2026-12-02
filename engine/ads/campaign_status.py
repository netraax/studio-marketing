"""Explicit owner-controlled status changes for campaigns created by this Studio."""
from __future__ import annotations

import re

from .drafts import log_operation, now_iso, read_draft
from .google_api import fetch_customer_info, load_client, public_error, resolve_customer_id


def read_remote_campaign(client, customer_id, resource):
    if not re.fullmatch(r"customers/" + re.escape(customer_id) + r"/campaigns/[0-9]+", resource):
        raise ValueError("Ressource Google Ads non reconnue")
    fields = "campaign.start_date_time, campaign.end_date_time" if hasattr(
        client.get_type("Campaign"), "start_date_time") else "campaign.start_date, campaign.end_date"
    rows = list(client.get_service("GoogleAdsService").search(
        customer_id=customer_id,
        query=f"""SELECT campaign.resource_name, campaign.name, campaign.status,
                  campaign.advertising_channel_type, campaign_budget.amount_micros,
                  campaign_budget.explicitly_shared, {fields}
                  FROM campaign WHERE campaign.resource_name = '{resource}'""",
    ))
    if len(rows) != 1 or rows[0].campaign.resource_name != resource:
        raise ValueError("Campagne distante introuvable ou ambiguë")
    return rows[0]


def verify_activation(client, row, draft, ceiling_minor):
    campaign = row.campaign
    if campaign.advertising_channel_type != client.enums.AdvertisingChannelTypeEnum.SEARCH:
        raise ValueError("Seules les campagnes Search sont autorisées")
    if campaign.name != draft["campaign_name"]:
        raise ValueError("Nom distant modifié depuis la création")
    amount = int(row.campaign_budget.amount_micros)
    if (row.campaign_budget.explicitly_shared or
            amount != draft["daily_budget_minor"] * 10_000 or
            not 0 < amount <= ceiling_minor * 10_000):
        raise ValueError("Budget distant différent du budget validé, partagé ou hors plafond")
    start = getattr(campaign, "start_date_time", "") or getattr(campaign, "start_date", "")
    end = getattr(campaign, "end_date_time", "") or getattr(campaign, "end_date", "")
    if str(start)[:10] != draft["start_date"]:
        raise ValueError("Date de début distante différente")
    if draft.get("end_date") and str(end)[:10] != draft["end_date"]:
        raise ValueError("Date de fin distante différente")
    if not draft.get("end_date") and str(end)[:10] not in ("", "2037-12-30"):
        raise ValueError("Date de fin distante non prévue")


def change_campaign_status(conn, config, campaign_id, *, action, version, digest):
    """Mutate only status, never budget or targeting. Called by the owner API.

    Pause is permitted for a mapped campaign even if its draft has since changed.
    Activation requires the exact reviewed version originally created by the Studio.
    """
    if action not in ("enable", "pause"):
        raise ValueError("Action publicitaire inconnue")
    project = config["project_id"]
    operation = "enable_campaign" if action == "enable" else "pause_campaign"
    sent = False
    try:
        head = read_draft(conn, config, campaign_id)
        if not head:
            raise ValueError("Brouillon introuvable")
        customer_id = resolve_customer_id(config)
        # Serialize status changes on this local database. Never retry a mutation.
        with conn:
            conn.execute("BEGIN IMMEDIATE")
            policy = conn.execute(
                """SELECT w.write_enabled, a.ceiling_minor, a.enabled, p.active
                   FROM ads_write_policy w JOIN ads_project_policy a USING(project_id)
                   JOIN projects p USING(project_id) WHERE w.project_id=?""",
                (project,),
            ).fetchone()
            if not policy or policy[0] != 1:
                raise ValueError("Écriture Google Ads non autorisée")
            mapped = conn.execute(
                """SELECT customer_id, resource_name, status FROM ads_external_campaigns
                   WHERE project_id=? AND local_campaign_id=?""",
                (project, campaign_id),
            ).fetchone()
            if not mapped or mapped[0] != customer_id or not mapped[1]:
                raise ValueError("Aucune campagne distante confirmée pour ce compte")
            resource = mapped[1]
            if action == "enable":
                current = conn.execute(
                    """SELECT v.version, v.digest, e.decision FROM ads_campaign_versions v
                       LEFT JOIN ads_review_events e ON e.project_id=v.project_id
                       AND e.campaign_id=v.campaign_id AND e.version=v.version AND e.digest=v.digest
                       WHERE v.project_id=? AND v.campaign_id=? ORDER BY v.version DESC LIMIT 1""",
                    (project, campaign_id),
                ).fetchone()
                created = conn.execute(
                    """SELECT payload_digest FROM ads_operations WHERE project_id=?
                       AND local_campaign_id=? AND operation='create_search_campaign'
                       AND status='created_paused' AND validate_only=0 ORDER BY id DESC LIMIT 1""",
                    (project, campaign_id),
                ).fetchone()
                if (not policy[2] or not policy[3] or not current or
                        tuple(current) != (version, digest, "reviewed_local") or
                        head["version"] != version or head["digest"] != digest or
                        not created or created[0] != digest or
                        mapped[2] not in ("created_paused", "paused", "enabled")):
                    raise ValueError("Version créée non confirmée ou activation non autorisée")
            client = load_client()
            row = read_remote_campaign(client, customer_id, resource)
            statuses = client.enums.CampaignStatusEnum
            if row.campaign.status not in (statuses.PAUSED, statuses.ENABLED):
                raise ValueError("Statut Google Ads incompatible")
            desired = statuses.ENABLED if action == "enable" else statuses.PAUSED
            if action == "enable":
                if fetch_customer_info(client, customer_id).get("currency_code") != head["draft"]["currency"]:
                    raise ValueError("Devise du compte différente")
                verify_activation(client, row, head["draft"], policy[1])
            if row.campaign.status != desired:
                op = client.get_type("CampaignOperation")
                op.update.resource_name = resource
                op.update.status = desired
                op.update_mask.paths.append("status")
                service = client.get_service("CampaignService")
                request = {"customer_id": customer_id, "operations": [op],
                           "partial_failure": False, "validate_only": True}
                service.mutate_campaigns(request=request, retry=None, timeout=20)
                request["validate_only"] = False
                sent = True
                service.mutate_campaigns(request=request, retry=None, timeout=20)
                if read_remote_campaign(client, customer_id, resource).campaign.status != desired:
                    raise RuntimeError("Statut distant non confirmé")
            status = "enabled" if action == "enable" else "paused"
            conn.execute(
                """UPDATE ads_external_campaigns SET status=?, last_verified_at=?
                   WHERE project_id=? AND local_campaign_id=?""",
                (status, now_iso(), project, campaign_id),
            )
        response = {"status": status, "resource_name": resource}
        op_id = log_operation(conn, project, local_campaign_id=campaign_id, operation=operation,
                              status=status, validate_only=False, payload_digest=digest, response=response)
        return {**response, "operation_id": op_id}
    except Exception as exc:
        status = "status_change_uncertain" if sent else "blocked"
        if sent:
            with conn:
                conn.execute(
                    "UPDATE ads_external_campaigns SET status=? WHERE project_id=? AND local_campaign_id=?",
                    (status, project, campaign_id),
                )
        message = public_error(exc)
        op_id = log_operation(conn, project, local_campaign_id=campaign_id, operation=operation,
                              status=status, validate_only=False, payload_digest=digest, error=message)
        return {"status": status, "reasons": [message], "operation_id": op_id}
