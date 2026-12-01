"""Validation contract for the Windows OS-isolation probe.

The probe process reports observations; this module independently decides whether
those observations satisfy the gate. It never trusts the probe's own summary.
"""


def _expected_manifest(expected_config, key, default_expected, failures):
    if not isinstance(expected_config, dict):
        failures.append("manifeste de probes attendues absent ou invalide")
        return {}
    raw = expected_config.get(key)
    if not isinstance(raw, list):
        failures.append(f"manifeste de probes attendues invalide: {key}")
        return {}
    manifest = {}
    for item in raw:
        if not isinstance(item, dict) or not isinstance(item.get("id"), str) or not item.get("id"):
            failures.append(f"manifeste {key}: entrée invalide")
            continue
        probe_id = item["id"]
        if probe_id in manifest:
            failures.append(f"manifeste {key}/{probe_id}: identifiant dupliqué")
            continue
        manifest[probe_id] = {
            "expected": item.get("expected", default_expected),
            "required": bool(item.get("required", True)),
        }
    return manifest


def _probe_entries(payload, key, failures):
    value = payload.get(key)
    if not isinstance(value, list):
        failures.append(f"{key}: section absente ou invalide")
        return []
    return value


def _index_entries(entries, label, failures):
    indexed = {}
    for entry in entries:
        if not isinstance(entry, dict):
            failures.append(f"{label}: entrée de probe invalide")
            continue
        probe_id = entry.get("id")
        if not isinstance(probe_id, str) or not probe_id:
            failures.append(f"{label}: entrée sans identifiant valide")
            continue
        if probe_id in indexed:
            failures.append(f"{label}/{probe_id}: probe dupliquée")
            continue
        indexed[probe_id] = entry
    return indexed


def _check_coverage(indexed, manifest, label, failures):
    missing = sorted(set(manifest) - set(indexed))
    unexpected = sorted(set(indexed) - set(manifest))
    for probe_id in missing:
        failures.append(f"{label}/{probe_id}: probe attendue absente du résultat")
    for probe_id in unexpected:
        failures.append(f"{label}/{probe_id}: probe inattendue dans le résultat")


def _check_expected(indexed, manifest, failures, label, network=False):
    required_seen = False
    all_required_passed = True
    for probe_id, requirement in sorted(manifest.items()):
        entry = indexed.get(probe_id)
        if not isinstance(entry, dict):
            all_required_passed = False
            continue
        expected = requirement["expected"]
        required = requirement["required"]
        outcome = entry.get("outcome")
        if outcome == "allowed" and network:
            failures.append(f"{label}/{probe_id}: accès réseau autorisé observé")
            all_required_passed = False
        elif outcome != expected:
            if required:
                failures.append(f"{label}/{probe_id}: attendu {expected}, observé {outcome}")
                all_required_passed = False
            else:
                all_required_passed = False
        if required:
            required_seen = True
    return required_seen, all_required_passed


def evaluate_probe_result(payload, *, expected_user, run_id, challenge, input_sha256=None, expected_config=None, expected_sid=None):
    """Evaluate a probe JSON document and return structured pass/fail evidence."""
    failures = []
    warnings = []

    if not isinstance(payload, dict):
        return {
            "identity_passed": False,
            "environment_passed": False,
            "filesystem_isolation_passed": False,
            "network_status": "unproven",
            "full_gate1_passed": False,
            "failures": ["résultat de probe absent ou non-objet"],
            "warnings": [],
        }

    if payload.get("schema_version") != 1:
        failures.append("schema_version de probe inattendu")
    if payload.get("run_id") != run_id:
        failures.append("run_id ne correspond pas à l'exécution demandée")
    if payload.get("challenge") != challenge:
        failures.append("challenge anti-rejeu ne correspond pas")
    if input_sha256 is not None and payload.get("input_sha256") != input_sha256:
        failures.append("SHA-256 de l'entrée relue par le worker différent")

    identity = payload.get("identity") if isinstance(payload.get("identity"), dict) else {}
    whoami = str(identity.get("whoami") or "")
    sid = str(identity.get("sid") or "")
    expected_name = expected_user.split("\\")[-1].lower()
    actual_name = whoami.split("\\")[-1].lower()
    identity_passed = bool(whoami) and actual_name == expected_name
    if expected_sid is not None and sid != expected_sid:
        identity_passed = False
    if not identity_passed:
        failures.append(f"identité inattendue: {whoami or '<absente>'} au lieu de {expected_user}")

    environment = payload.get("environment")
    environment_passed = False
    if not isinstance(environment, dict):
        failures.append("environment: section absente ou invalide")
    else:
        sensitive_names = environment.get("sensitive_variable_names")
        if not isinstance(sensitive_names, list) or any(not isinstance(name, str) for name in sensitive_names):
            failures.append("environment.sensitive_variable_names absent ou invalide")
        elif sensitive_names:
            failures.append("variables d'environnement sensibles visibles: " + ", ".join(sorted(sensitive_names)))
        else:
            environment_passed = True

    read_manifest = _expected_manifest(expected_config, "read_probes", "denied", failures)
    write_manifest = _expected_manifest(expected_config, "write_probes", "denied", failures)
    network_manifest = _expected_manifest(expected_config, "network_probes", "blocked_or_failed", failures)

    read_entries = _index_entries(_probe_entries(payload, "read_probes", failures), "lecture", failures)
    write_entries = _index_entries(_probe_entries(payload, "write_probes", failures), "écriture", failures)
    network_entries = _index_entries(_probe_entries(payload, "network_probes", failures), "réseau", failures)

    _check_coverage(read_entries, read_manifest, "lecture", failures)
    _check_coverage(write_entries, write_manifest, "écriture", failures)
    _check_coverage(network_entries, network_manifest, "réseau", failures)

    read_seen, reads_passed = _check_expected(read_entries, read_manifest, failures, "lecture")
    write_seen, writes_passed = _check_expected(write_entries, write_manifest, failures, "écriture")
    if not read_seen:
        failures.append("aucune probe de lecture requise n'a été exécutée")
    if not write_seen:
        failures.append("aucune probe d'écriture requise n'a été exécutée")
    filesystem_isolation_passed = read_seen and write_seen and reads_passed and writes_passed

    network_seen, network_required_passed = _check_expected(network_entries, network_manifest, failures, "réseau", network=True)
    network_all_probing = bool(network_manifest) and all(item["required"] for item in network_manifest.values())
    if not network_seen or not network_all_probing:
        network_status = "unproven"
    elif network_required_passed:
        network_status = "passed"
    else:
        network_status = "failed"

    full_gate1_passed = (
        identity_passed
        and environment_passed
        and filesystem_isolation_passed
        and network_status == "passed"
        and not failures
    )

    return {
        "identity_passed": identity_passed,
        "environment_passed": environment_passed,
        "filesystem_isolation_passed": filesystem_isolation_passed,
        "network_status": network_status,
        "full_gate1_passed": full_gate1_passed,
        "failures": failures,
        "warnings": warnings,
    }
