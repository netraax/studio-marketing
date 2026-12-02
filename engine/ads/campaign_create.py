"""Création contrôlée Google Search via l'API officielle Google Ads.

Le chemin d'écriture est composé de plusieurs verrous: brouillon relu,
politique d'écriture provisionnée, validation préalable validate_only, statut
PAUSED obligatoire, plafond backend et journalisation. Le compte actuel reste
bloqué tant que ads_write_policy.write_enabled n'est pas explicitement activé
hors code par le propriétaire.
"""
from __future__ import annotations

from .drafts import log_operation, read_draft, write_policy_status
from .google_api import load_client, public_error, resolve_customer_id

MATCH_TYPES = {"exact": "EXACT", "phrase": "PHRASE"}


def creation_precheck(conn, config: dict, campaign_id: str) -> dict:
    head = read_draft(conn, config, campaign_id)
    if not head:
        return {"ok": False, "reasons": ["brouillon introuvable"], "stage": "draft"}
    draft = head["draft"]
    reasons = []
    if head["status"] != "reviewed_local":
        reasons.append("validation humaine locale du brouillon requise")
    if draft.get("schema_version") != 2:
        reasons.append("seuls les brouillons Search schema_version=2 sont créables")
    if draft.get("measurement_status") == "missing":
        reasons.append("mesure des conversions à définir avant création réelle")
    write = write_policy_status(conn, config["project_id"])
    if not write["write_enabled"]:
        reasons.append(write.get("reason") or "écriture Google Ads non autorisée")
    return {"ok": not reasons, "reasons": reasons, "campaign": head, "write_policy": write}


def _mutate(service, method, customer_id, operations, validate_only):
    # Never retry a mutation without its safety flags. A TypeError is a
    # contract failure, not permission to perform a different operation.
    if type(validate_only) is not bool:
        raise ValueError("validate_only doit être un booléen explicite")
    fn = getattr(service, method)
    return fn(request={
        "customer_id": customer_id,
        "operations": operations,
        "partial_failure": False,
        "validate_only": validate_only,
    })


def create_search_campaign(conn, config: dict, campaign_id: str, *, validate_only: bool = True) -> dict:
    """Crée une campagne PAUSED. Avec validate_only=True, aucune ressource n'est créée."""
    check = creation_precheck(conn, config, campaign_id)
    if not check["ok"]:
        op_id = log_operation(conn, config["project_id"], local_campaign_id=campaign_id,
                              operation="create_search_campaign", status="blocked",
                              validate_only=validate_only, error="; ".join(check["reasons"]))
        return {"status": "blocked", "reasons": check["reasons"], "operation_id": op_id}
    head = check["campaign"]
    draft = head["draft"]
    customer_id = resolve_customer_id(config)
    try:
        client = load_client()
        budget_service = client.get_service("CampaignBudgetService")
        campaign_service = client.get_service("CampaignService")
        adgroup_service = client.get_service("AdGroupService")
        criterion_service = client.get_service("AdGroupCriterionService")
        campaign_criterion_service = client.get_service("CampaignCriterionService")
        ad_service = client.get_service("AdGroupAdService")

        budget_op = client.get_type("CampaignBudgetOperation")
        budget = budget_op.create
        budget.name = f"{draft['campaign_name']} — budget Marketing Studio"
        budget.delivery_method = client.enums.BudgetDeliveryMethodEnum.STANDARD
        budget.amount_micros = int(draft["daily_budget_minor"]) * 10_000
        budget.explicitly_shared = False
        budget_response = _mutate(budget_service, "mutate_campaign_budgets", customer_id, [budget_op], validate_only)
        budget_resource = budget_response.results[0].resource_name if budget_response.results else "customers/validate-only/campaignBudgets/validate"

        campaign_op = client.get_type("CampaignOperation")
        campaign = campaign_op.create
        campaign.name = draft["campaign_name"]
        campaign.status = client.enums.CampaignStatusEnum.PAUSED
        campaign.advertising_channel_type = client.enums.AdvertisingChannelTypeEnum.SEARCH
        campaign.campaign_budget = budget_resource
        if hasattr(campaign, "contains_eu_political_advertising"):
            campaign.contains_eu_political_advertising = client.enums.EuPoliticalAdvertisingStatusEnum.DOES_NOT_CONTAIN_EU_POLITICAL_ADVERTISING
        if draft["bidding_strategy"] == "manual_cpc":
            campaign.manual_cpc.enhanced_cpc_enabled = False
        elif draft["bidding_strategy"] == "maximize_clicks":
            campaign.maximize_clicks.CopyFrom(client.get_type("MaximizeClicks")())
        elif draft["bidding_strategy"] == "maximize_conversions":
            campaign.maximize_conversions.CopyFrom(client.get_type("MaximizeConversions")())
        campaign.network_settings.target_google_search = True
        campaign.network_settings.target_search_network = False
        campaign.network_settings.target_content_network = False
        campaign.network_settings.target_partner_search_network = False
        campaign_response = _mutate(campaign_service, "mutate_campaigns", customer_id, [campaign_op], validate_only)
        campaign_resource = campaign_response.results[0].resource_name if campaign_response.results else "customers/validate-only/campaigns/validate"

        criterion_ops = []
        for target in draft["geo_targets"]:
            op = client.get_type("CampaignCriterionOperation")
            criterion = op.create
            criterion.campaign = campaign_resource
            criterion.location.geo_target_constant = f"geoTargetConstants/{target['location_id']}"
            criterion_ops.append(op)
        for target in draft["language_targets"]:
            op = client.get_type("CampaignCriterionOperation")
            criterion = op.create
            criterion.campaign = campaign_resource
            criterion.language.language_constant = f"languageConstants/{target['language_id']}"
            criterion_ops.append(op)
        if criterion_ops:
            _mutate(campaign_criterion_service, "mutate_campaign_criteria", customer_id, criterion_ops, validate_only)

        created_groups = []
        for group in draft["ad_groups"]:
            group_op = client.get_type("AdGroupOperation")
            adgroup = group_op.create
            adgroup.name = group["name"]
            adgroup.campaign = campaign_resource
            adgroup.status = client.enums.AdGroupStatusEnum.PAUSED
            adgroup.type = client.enums.AdGroupTypeEnum.SEARCH_STANDARD
            if group.get("cpc_bid_micros"):
                adgroup.cpc_bid_micros = group["cpc_bid_micros"]
            group_response = _mutate(adgroup_service, "mutate_ad_groups", customer_id, [group_op], validate_only)
            group_resource = group_response.results[0].resource_name if group_response.results else f"{campaign_resource}/adGroups/validate-{len(created_groups)}"

            kw_ops = []
            for keyword in group["keywords"]:
                op = client.get_type("AdGroupCriterionOperation")
                criterion = op.create
                criterion.ad_group = group_resource
                criterion.status = client.enums.AdGroupCriterionStatusEnum.PAUSED
                criterion.keyword.text = keyword["text"]
                criterion.keyword.match_type = getattr(client.enums.KeywordMatchTypeEnum, MATCH_TYPES[keyword["match_type"]])
                kw_ops.append(op)
            if kw_ops:
                _mutate(criterion_service, "mutate_ad_group_criteria", customer_id, kw_ops, validate_only)

            ad_op = client.get_type("AdGroupAdOperation")
            group_ad = ad_op.create
            group_ad.status = client.enums.AdGroupAdStatusEnum.PAUSED
            group_ad.ad_group = group_resource
            group_ad.ad.final_urls.append(group["landing_url"])
            for text in group["headlines"]:
                asset = client.get_type("AdTextAsset")
                asset.text = text
                group_ad.ad.responsive_search_ad.headlines.append(asset)
            for text in group["descriptions"]:
                asset = client.get_type("AdTextAsset")
                asset.text = text
                group_ad.ad.responsive_search_ad.descriptions.append(asset)
            _mutate(ad_service, "mutate_ad_group_ads", customer_id, [ad_op], validate_only)
            created_groups.append({"name": group["name"], "resource_name": group_resource})

        response = {"customer_id": customer_id, "campaign_resource_name": campaign_resource,
                    "budget_resource_name": budget_resource, "ad_groups": created_groups,
                    "status": "validate_only_ok" if validate_only else "created_paused"}
        op_id = log_operation(conn, config["project_id"], local_campaign_id=campaign_id,
                              operation="create_search_campaign", status=response["status"],
                              validate_only=validate_only, payload_digest=head["digest"], response=response)
        return {"status": response["status"], "operation_id": op_id, "response": response}
    except Exception as exc:
        message = public_error(exc)
        op_id = log_operation(conn, config["project_id"], local_campaign_id=campaign_id,
                              operation="create_search_campaign", status="error",
                              validate_only=validate_only, payload_digest=head["digest"], error=message)
        return {"status": "error", "operation_id": op_id, "error": message}
