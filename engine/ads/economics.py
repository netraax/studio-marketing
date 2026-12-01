"""Deterministic EUR minor-unit calculations. No inferred conversion or revenue."""
from decimal import Decimal, ROUND_HALF_UP

from .policy import require_offline_operation


def _count(value, label):
    if type(value) is not int or not 0 <= value <= 10**12:
        raise ValueError(f"Invalid {label}")
    return value


def _ratio(numerator, denominator):
    if denominator == 0:
        return None
    return str((Decimal(numerator) / Decimal(denominator)).quantize(
        Decimal("0.0001"), rounding=ROUND_HALF_UP))


def observed_metrics(*, spend_minor, clicks, paid_subscribers, attributed_revenue_minor=None):
    """Inputs are supplied observations; this function does not authenticate them.
    Monetary ratios are in EUR, never minor units. No conversions means unknown CAC.
    """
    require_offline_operation("calculate")
    spend = _count(spend_minor, "spend_minor")
    clicks = _count(clicks, "clicks")
    subscribers = _count(paid_subscribers, "paid_subscribers")
    revenue = None if attributed_revenue_minor is None else _count(
        attributed_revenue_minor, "attributed_revenue_minor")
    return {
        "currency": "EUR",
        "cpc_eur": _ratio(spend, clicks * 100),
        "cac_eur": _ratio(spend, subscribers * 100),
        "paid_subscribers_per_click": _ratio(subscribers, clicks),
        "roas": None if revenue is None else _ratio(revenue, spend),
    }


def break_even_cpc(*, contribution_minor, conversion_rate_bps):
    """Hypothesis, not forecast. 100 basis points = 1 percent."""
    contribution = _count(contribution_minor, "contribution_minor")
    rate = _count(conversion_rate_bps, "conversion_rate_bps")
    if rate > 10000:
        raise ValueError("Rate above 100 percent")
    return {"currency": "EUR", "nature": "hypothesis",
            "break_even_cpc_eur": _ratio(contribution * rate, 1000000)}
