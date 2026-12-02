import hashlib

from dashboard.backend.ads_owner import verify_owner_token


def test_owner_token_fails_closed(monkeypatch):
    monkeypatch.delenv("MARKETING_STUDIO_ADS_OWNER_TOKEN_SHA256", raising=False)
    assert not verify_owner_token("a" * 48)
    monkeypatch.setenv("MARKETING_STUDIO_ADS_OWNER_TOKEN_SHA256", "invalid")
    assert not verify_owner_token("a" * 48)


def test_owner_token_requires_exact_secret(monkeypatch):
    token = "test-only-token-" + "a" * 40
    monkeypatch.setenv("MARKETING_STUDIO_ADS_OWNER_TOKEN_SHA256",
                       hashlib.sha256(token.encode()).hexdigest())
    assert verify_owner_token(token)
    assert not verify_owner_token(token + "x")
    assert not verify_owner_token("")
