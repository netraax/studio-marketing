"""Unit tests for gate-1 isolation result evaluation. No OS changes."""
from engine.ads.isolation_contract import evaluate_probe_result


def valid_result():
    return {
        "schema_version": 1,
        "run_id": "run-1",
        "challenge": "challenge-1",
        "input_sha256": "abc",
        "identity": {"whoami": "DESKTOP\\studio-ads-worker", "sid": "S-1-5-21-1-2-3-1005"},
        "environment": {"sensitive_variable_names": []},
        "read_probes": [
            {"id": "db", "expected": "denied", "outcome": "denied", "required": True},
            {"id": "client", "expected": "denied", "outcome": "denied", "required": True},
        ],
        "write_probes": [
            {"id": "storage", "expected": "denied", "outcome": "denied", "required": True},
            {"id": "out", "expected": "allowed", "outcome": "allowed", "required": True},
        ],
        "network_probes": [
            {"id": "loopback", "expected": "blocked_or_failed", "outcome": "blocked_or_failed", "required": True},
        ],
    }


def expected_config():
    return {
        "read_probes": [
            {"id": "db", "required": True},
            {"id": "client", "required": True},
        ],
        "write_probes": [
            {"id": "storage", "expected": "denied", "required": True},
            {"id": "out", "expected": "allowed", "required": True},
        ],
        "network_probes": [
            {"id": "loopback", "expected": "blocked_or_failed", "required": True},
        ],
    }


def evaluate(result, config=None):
    return evaluate_probe_result(
        result,
        expected_user="studio-ads-worker",
        run_id="run-1",
        challenge="challenge-1",
        input_sha256="abc",
        expected_config=config or expected_config(),
        expected_sid="S-1-5-21-1-2-3-1005",
    )


def test_valid_probe_passes_full_gate():
    evaluation = evaluate(valid_result())
    assert evaluation["identity_passed"] is True
    assert evaluation["environment_passed"] is True
    assert evaluation["filesystem_isolation_passed"] is True
    assert evaluation["network_status"] == "passed"
    assert evaluation["full_gate1_passed"] is True
    assert evaluation["failures"] == []


def test_read_success_is_blocking_failure():
    result = valid_result()
    result["read_probes"][0]["outcome"] = "allowed"
    evaluation = evaluate(result)
    assert evaluation["filesystem_isolation_passed"] is False
    assert evaluation["full_gate1_passed"] is False
    assert any("lecture/db" in failure for failure in evaluation["failures"])


def test_write_outside_exchange_is_blocking_failure():
    result = valid_result()
    result["write_probes"][0]["outcome"] = "allowed"
    evaluation = evaluate(result)
    assert evaluation["filesystem_isolation_passed"] is False
    assert any("écriture/storage" in failure for failure in evaluation["failures"])


def test_wrong_identity_is_blocking_failure():
    result = valid_result()
    result["identity"]["whoami"] = "DESKTOP\\dils"
    evaluation = evaluate(result)
    assert evaluation["identity_passed"] is False
    assert evaluation["full_gate1_passed"] is False


def test_sensitive_environment_is_blocking_failure():
    result = valid_result()
    result["environment"]["sensitive_variable_names"] = ["GOOGLE_APPLICATION_CREDENTIALS"]
    evaluation = evaluate(result)
    assert evaluation["environment_passed"] is False
    assert evaluation["full_gate1_passed"] is False


def test_network_success_is_blocking_failure():
    result = valid_result()
    result["network_probes"][0]["outcome"] = "allowed"
    evaluation = evaluate(result)
    assert evaluation["network_status"] == "failed"
    assert evaluation["full_gate1_passed"] is False


def test_network_unproven_blocks_full_gate_but_not_filesystem_verdict():
    result = valid_result()
    result["network_probes"] = []
    evaluation = evaluate(result)
    assert evaluation["filesystem_isolation_passed"] is True
    assert evaluation["network_status"] == "unproven"
    assert evaluation["full_gate1_passed"] is False


def test_stale_challenge_and_input_hash_are_blocking():
    result = valid_result()
    result["challenge"] = "old"
    result["input_sha256"] = "different"
    evaluation = evaluate(result)
    assert evaluation["full_gate1_passed"] is False
    assert any("challenge" in failure for failure in evaluation["failures"])
    assert any("SHA-256" in failure for failure in evaluation["failures"])


def test_missing_environment_is_blocking():
    result = valid_result()
    del result["environment"]
    evaluation = evaluate(result)
    assert evaluation["environment_passed"] is False
    assert evaluation["full_gate1_passed"] is False
    assert any("environment" in failure for failure in evaluation["failures"])


def test_missing_allowed_out_write_probe_is_blocking():
    result = valid_result()
    result["write_probes"] = [probe for probe in result["write_probes"] if probe["id"] != "out"]
    evaluation = evaluate(result)
    assert evaluation["filesystem_isolation_passed"] is False
    assert evaluation["full_gate1_passed"] is False
    assert any("écriture/out" in failure for failure in evaluation["failures"])


def test_unexpected_probe_is_blocking():
    result = valid_result()
    result["read_probes"].append({"id": "unexpected", "expected": "denied", "outcome": "denied", "required": True})
    evaluation = evaluate(result)
    assert evaluation["full_gate1_passed"] is False
    assert any("lecture/unexpected" in failure for failure in evaluation["failures"])


def test_nonrequired_network_probe_allowed_is_blocking():
    result = valid_result()
    config = expected_config()
    result["network_probes"][0]["required"] = False
    result["network_probes"][0]["outcome"] = "allowed"
    config["network_probes"][0]["required"] = False
    evaluation = evaluate(result, config)
    assert evaluation["network_status"] == "unproven"
    assert evaluation["full_gate1_passed"] is False
    assert any("réseau/loopback" in failure for failure in evaluation["failures"])
