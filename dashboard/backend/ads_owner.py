"""Explicit local owner credential, separate from the Google Ads connection.

This is a UI/API gate, not isolation from arbitrary local code with access
to the database, process environment or Google credentials.
"""
import hashlib
import hmac
import os
import re


def verify_owner_token(token: str) -> bool:
    # Store only the SHA-256 hash of a high-entropy random owner token.
    expected = os.environ.get("MARKETING_STUDIO_ADS_OWNER_TOKEN_SHA256", "")
    if not re.fullmatch(r"[0-9a-f]{64}", expected):
        return False
    if not isinstance(token, str) or not 32 <= len(token) <= 256:
        return False
    return hmac.compare_digest(hashlib.sha256(token.encode("utf-8")).hexdigest(), expected)
