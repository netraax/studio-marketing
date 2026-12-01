"""V1 offline capability contract, not an OS sandbox or authentication layer."""
from enum import Enum


class AdsPolicyError(ValueError):
    pass


class Operation(str, Enum):
    VALIDATE_DRAFT = "validate_draft"
    CALCULATE = "calculate"
    SAVE_OFFLINE_DRAFT = "save_offline_draft"


def require_offline_operation(operation: str) -> Operation:
    """Default deny. No approval argument, flags, remote or shell operations."""
    try:
        return Operation(operation)
    except (ValueError, TypeError):
        raise AdsPolicyError("Operation unavailable in offline Ads foundations") from None
