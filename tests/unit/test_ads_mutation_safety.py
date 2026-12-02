"""Regression tests for the Google Ads mutation safety boundary (offline)."""
import pytest

from engine.ads.campaign_create import _mutate


@pytest.mark.parametrize("validate_only", [True, False])
def test_mutate_preserves_explicit_safety_flags(validate_only):
    calls = []

    class Service:
        def mutate_campaigns(self, *, request):
            calls.append(request)
            return "response"

    operations = [object()]
    assert _mutate(Service(), "mutate_campaigns", "1234567890",
                   operations, validate_only) == "response"
    assert calls == [{
        "customer_id": "1234567890",
        "operations": operations,
        "partial_failure": False,
        "validate_only": validate_only,
    }]


def test_simulation_type_error_never_retries_without_flags():
    calls = []

    class Service:
        def mutate_campaigns(self, **kwargs):
            calls.append(kwargs)
            raise TypeError("simulated SDK contract failure")

    with pytest.raises(TypeError):
        _mutate(Service(), "mutate_campaigns", "1234567890", [], True)
    assert len(calls) == 1
    assert calls[0]["request"]["validate_only"] is True
    assert calls[0]["request"]["partial_failure"] is False


@pytest.mark.parametrize("value", [None, 0, 1, "false"])
def test_non_boolean_simulation_mode_is_rejected_before_call(value):
    class Service:
        def mutate_campaigns(self, **kwargs):
            pytest.fail("Unexpected remote call")

    with pytest.raises(ValueError):
        _mutate(Service(), "mutate_campaigns", "1234567890", [], value)
