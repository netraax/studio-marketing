"""Exercise the atomic Google Ads request path without credentials or network."""
from types import SimpleNamespace

import pytest

from engine.ads import campaign_create as module


@pytest.fixture
def scenario(monkeypatch):
    calls = []
    logs = []
    draft = {"currency": "EUR", "daily_budget_minor": 500}
    head = {"draft": draft, "digest": "test-digest", "version": 1}
    operations = [object(), object(), object()]
    result = SimpleNamespace(mutate_operation_responses=[
        SimpleNamespace(campaign_budget_result=SimpleNamespace(resource_name="budget")),
        SimpleNamespace(campaign_result=SimpleNamespace(resource_name="campaign")),
        SimpleNamespace(ad_group_result=SimpleNamespace(resource_name="group")),
    ])

    class Service:
        fail_validation = False

        def mutate(self, *, request, retry):
            calls.append(dict(request))
            assert retry is None
            if request["validate_only"] and self.fail_validation:
                raise RuntimeError("validation failure")
            return result

    service = Service()
    client = SimpleNamespace(get_service=lambda name: service)
    monkeypatch.setattr(module, "creation_precheck", lambda *a: {"ok": True, "campaign": head})
    monkeypatch.setattr(module, "resolve_customer_id", lambda *a: "1234567890")
    monkeypatch.setattr(module, "load_client", lambda: client)
    monkeypatch.setattr(module, "fetch_customer_info", lambda *a: {"currency_code": "EUR"})
    monkeypatch.setattr(module, "build_search_operations", lambda *a: (operations, [("Main", 2)]))
    monkeypatch.setattr(module, "reserve_remote_creation", lambda *a: True)
    monkeypatch.setattr(module, "record_remote_creation", lambda *a: None)
    monkeypatch.setattr(module, "log_operation", lambda *a, **kw: logs.append(kw) or 1)
    monkeypatch.setattr(module, "public_error", lambda exc: str(exc))
    return calls, service, operations


def run(validate_only):
    return module.create_search_campaign(None, {"project_id": "test"}, "draft",
                                         validate_only=validate_only)


def test_validation_only_sends_one_atomic_request(scenario):
    calls, _, operations = scenario
    assert run(True)["status"] == "validate_only_ok"
    assert calls == [{"customer_id": "1234567890", "mutate_operations": operations,
                      "partial_failure": False, "validate_only": True}]


def test_creation_requires_successful_validation_first(scenario):
    calls, _, operations = scenario
    result = run(False)
    assert result["status"] == "created_paused"
    assert result["response"]["campaign_resource_name"] == "campaign"
    assert [request["validate_only"] for request in calls] == [True, False]
    assert all(request["partial_failure"] is False for request in calls)
    assert all(request["mutate_operations"] is operations for request in calls)


def test_failed_validation_never_writes(scenario):
    calls, service, _ = scenario
    service.fail_validation = True
    assert run(False)["status"] == "error"
    assert len(calls) == 1
    assert calls[0]["validate_only"] is True


def test_wrong_currency_never_mutates(scenario, monkeypatch):
    calls, _, _ = scenario
    monkeypatch.setattr(module, "fetch_customer_info", lambda *a: {"currency_code": "USD"})
    assert run(False)["status"] == "error"
    assert calls == []


def test_duplicate_reservation_never_writes(scenario, monkeypatch):
    calls, _, _ = scenario
    monkeypatch.setattr(module, "reserve_remote_creation", lambda *a: False)
    assert run(False)["status"] == "blocked"
    assert [request["validate_only"] for request in calls] == [True]


def test_uncertain_remote_write_is_not_retried(scenario, monkeypatch):
    calls, service, _ = scenario
    original = service.mutate

    def fail_after_validation(*, request, retry):
        result = original(request=request, retry=retry)
        if not request["validate_only"]:
            raise TimeoutError("response lost")
        return result

    monkeypatch.setattr(service, "mutate", fail_after_validation)
    assert run(False)["status"] == "creation_uncertain"
    assert [request["validate_only"] for request in calls] == [True, False]


def test_stale_confirmed_version_never_contacts_google(scenario):
    calls, _, _ = scenario
    result = module.create_search_campaign(None, {"project_id": "test"}, "draft",
                                           validate_only=False, expected_version=2,
                                           expected_digest="test-digest")
    assert result["status"] == "blocked"
    assert calls == []
