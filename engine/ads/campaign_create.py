"""Création contrôlée Google Search via l'API officielle Google Ads.

Le chemin d'écriture est composé de plusieurs verrous: brouillon relu,
politique d'écriture provisionnée, validation préalable validate_only, statut
PAUSED obligatoire, plafond backend et journalisation. Le compte actuel reste
bloqué tant que ads_write_policy.write_enabled n'est pas explicitement activé
hors code par le propriétaire.
"""
from __future__ import annotations

from .drafts import log_operation, read_draft, write_policy_status
from .google_api import fetch_customer_info, load_client, public_error, resolve_customer_id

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


def build_search_operations(client, customer_id: str, draft: dict):
    """Build a single atomic mutation with unique negative temporary IDs."""
    operations = []
    group_indexes = []

    def create(field):
        op = client.get_type("MutateOperation")
        operations.append(op)
        return getattr(op, field).create

    budget_resource = f"customers/{customer_id}/campaignBudgets/-1"
    campaign_resource = f"customers/{customer_id}/campaigns/-2"
    budget = create("campaign_budget_operation")
    budget.resource_name = budget_resource
    budget.name = f"{draft['campaign_name']} — budget Marketing Studio"
    budget.delivery_method = client.enums.BudgetDeliveryMethodEnum.STANDARD
    budget.amount_micros = int(draft["daily_budget_minor"]) * 10_000
    budget.explicitly_shared = False

    campaign = create("campaign_operation")
    campaign.resource_name = campaign_resource
    campaign.name = draft["campaign_name"]
    campaign.status = client.enums.CampaignStatusEnum.PAUSED
    campaign.advertising_channel_type = client.enums.AdvertisingChannelTypeEnum.SEARCH
    campaign.campaign_budget = budget_resource
    if hasattr(campaign, "contains_eu_political_advertising"):
        campaign.contains_eu_political_advertising = client.enums.EuPoliticalAdvertisingStatusEnum.DOES_NOT_CONTAIN_EU_POLITICAL_ADVERTISING
    if draft["bidding_strategy"] == "manual_cpc":
        campaign.manual_cpc = client.get_type("ManualCpc")
    elif draft["bidding_strategy"] == "maximize_clicks":
        campaign.target_spend = client.get_type("TargetSpend")
    elif draft["bidding_strategy"] == "maximize_conversions":
        campaign.maximize_conversions = client.get_type("MaximizeConversions")
    else:
        raise ValueError("Stratégie d'enchères non supportée")
    # v23+ uses local account date-times; earlier SDK versions use dates.
    if hasattr(campaign, "start_date_time"):
        campaign.start_date_time = draft["start_date"] + " 00:00:00"
        if draft["end_date"]:
            campaign.end_date_time = draft["end_date"] + " 23:59:59"
    else:
        campaign.start_date = draft["start_date"].replace("-", "")
        if draft["end_date"]:
            campaign.end_date = draft["end_date"].replace("-", "")
    campaign.network_settings.target_google_search = True
    campaign.network_settings.target_search_network = False
    campaign.network_settings.target_content_network = False
    campaign.network_settings.target_partner_search_network = False

    for target in draft["geo_targets"]:
        criterion = create("campaign_criterion_operation")
        criterion.campaign = campaign_resource
        criterion.location.geo_target_constant = f"geoTargetConstants/{target['location_id']}"
    for target in draft["language_targets"]:
        criterion = create("campaign_criterion_operation")
        criterion.campaign = campaign_resource
        criterion.language.language_constant = f"languageConstants/{target['language_id']}"

    group_resources = []
    for i, group in enumerate(draft["ad_groups"]):
        resource = f"customers/{customer_id}/adGroups/{-3-i}"
        group_indexes.append((group["name"], len(operations)))
        group_resources.append(resource)
        adgroup = create("ad_group_operation")
        adgroup.resource_name = resource
        adgroup.name = group["name"]
        adgroup.campaign = campaign_resource
        adgroup.status = client.enums.AdGroupStatusEnum.PAUSED
        adgroup.type = client.enums.AdGroupTypeEnum.SEARCH_STANDARD
        if group.get("cpc_bid_micros"):
            adgroup.cpc_bid_micros = group["cpc_bid_micros"]

    for group, resource in zip(draft["ad_groups"], group_resources):
        for keyword in group["keywords"]:
            criterion = create("ad_group_criterion_operation")
            criterion.ad_group = resource
            criterion.status = client.enums.AdGroupCriterionStatusEnum.PAUSED
            criterion.keyword.text = keyword["text"]
            criterion.keyword.match_type = getattr(client.enums.KeywordMatchTypeEnum, MATCH_TYPES[keyword["match_type"]])

    for group, resource in zip(draft["ad_groups"], group_resources):
        group_ad = create("ad_group_ad_operation")
        group_ad.status = client.enums.AdGroupAdStatusEnum.PAUSED
        group_ad.ad_group = resource
        group_ad.ad.final_urls.append(group["landing_url"])
        for text in group["headlines"]:
            asset = client.get_type("AdTextAsset")
            asset.text = text
            group_ad.ad.responsive_search_ad.headlines.append(asset)
        for text in group["descriptions"]:
            asset = client.get_type("AdTextAsset")
            asset.text = text
            group_ad.ad.responsive_search_ad.descriptions.append(asset)
    return operations, group_indexes


def create_search_campaign(conn, config: dict, campaign_id: str, *, validate_only: bool = True) -> dict:
    """Crée une campagne PAUSED. Avec validate_only=True, aucune ressource n'est créée."""
    if type(validate_only) is not bool:
        raise ValueError("validate_only doit être un booléen explicite")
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
        if fetch_customer_info(client, customer_id).get("currency_code") != draft["currency"]:
            raise ValueError("La devise du compte Google Ads ne correspond pas au brouillon")
        operations, group_indexes = build_search_operations(client, customer_id, draft)
        service = client.get_service("GoogleAdsService")
        request = {
            "customer_id": customer_id,
            "mutate_operations": operations,
            "partial_failure": False,
            "validate_only": True,
        }
        # Validate the complete graph first; never use fabricated resource IDs
        # from a validation response to construct a second request.
        service.mutate(request=request, retry=None)
        if validate_only:
            response = {"customer_id": customer_id, "status": "validate_only_ok"}
        else:
            request["validate_only"] = False
            result = service.mutate(request=request, retry=None)
            results = result.mutate_operation_responses
            response = {
                "customer_id": customer_id,
                "status": "created_paused",
                "budget_resource_name": results[0].campaign_budget_result.resource_name,
                "campaign_resource_name": results[1].campaign_result.resource_name,
                "ad_groups": [
                    {"name": name, "resource_name": results[index].ad_group_result.resource_name}
                    for name, index in group_indexes
                ],
            }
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
