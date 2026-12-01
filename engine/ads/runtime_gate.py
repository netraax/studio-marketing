"""Fail-closed boundary for Ads. No live connector or ACP runner is installed.

This is not a sandbox: an arbitrary Python/OS caller can bypass Python code.
Do not expose these modules through API or ACP before real isolation is verified.
"""


class AdsAccessDenied(PermissionError):
    pass


class DisabledAuthority:
    """Production default until an independently protected human authority exists."""

    def authorize(self, *, project_id, operation, campaign_id, version, digest, decision=None, reason=None):
        raise AdsAccessDenied("Ads authority is not configured")


def require_live_runtime():
    raise AdsAccessDenied("Live Ads runtime unavailable; isolation not verified")


def runtime_status():
    return {"offline_foundations": True, "human_authority": "unavailable",
            "agent_runner": "disabled", "live_read": "disabled",
            "live_write": "disabled", "reason": "OS isolation not verified"}
