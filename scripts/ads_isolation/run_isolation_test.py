"""Run the real Windows isolation probe as studio-ads-worker.

This orchestrator runs as the studio owner. It prepares a challenge input,
starts the scheduled task, waits for the worker-written JSON output, then
independently evaluates the result. It never uses the active SQLite database;
the database path is only the target of a read attempt expected to fail.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import time
import uuid
import datetime as dt

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from engine.ads.isolation_contract import evaluate_probe_result

DEFAULT_BASE = Path(r"C:\ProgramData\studio-ads")
DEFAULT_EXCHANGE = DEFAULT_BASE / "exchange"
DEFAULT_TASK = "MarketingStudioAdsIsolationProbe"
WORKER = "studio-ads-worker"


def utc_now():
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def tcp_connectable(host, port, timeout=1.0):
    try:
        sock = socket.create_connection((host, port), timeout=timeout)
        sock.close()
        return True
    except OSError:
        return False


def start_loopback_listener():
    listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    listener.bind(("127.0.0.1", 0))
    listener.listen(4)
    return listener, listener.getsockname()[1]


def system32_executable(name):
    system32 = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32"
    if name.lower() == "powershell.exe":
        return str(system32 / "WindowsPowerShell" / "v1.0" / name)
    return str(system32 / name)


def run_static_audit(script_path, studio_root, exchange, task_name):
    command = [
        system32_executable("powershell.exe"),
        "-NoProfile",
        "-ExecutionPolicy",
        "Bypass",
        "-File",
        str(script_path),
        "-StudioRoot",
        str(studio_root),
        "-ExchangeRoot",
        str(exchange),
        "-TaskName",
        str(task_name),
        "-AsJson",
    ]
    proc = subprocess.run(command, capture_output=True, timeout=30)
    stdout = proc.stdout.decode("utf-8", errors="replace")
    stderr = proc.stderr.decode("utf-8", errors="replace")
    try:
        payload = json.loads(stdout)
    except json.JSONDecodeError:
        payload = {
            "static_passed": False,
            "critical_failures": ["static_audit_json_unparseable"],
            "raw_stdout": stdout[-2000:],
        }
    payload["process_returncode"] = proc.returncode
    if stderr.strip():
        payload["stderr"] = stderr[-2000:]
    return payload


def client_config_files(root):
    clients = root / "clients"
    configs = sorted(clients.glob("*/config.json")) if clients.is_dir() else []
    if configs:
        return configs
    if not clients.is_dir():
        return []
    return sorted(path for path in clients.glob("*/*") if path.is_file())


def existing_secret_probes(home):
    candidates = [
        home / ".config" / "marketing-studio" / "google-ads-service-account.json",
        home / ".config" / "marketing-studio" / "google-ads.yaml",
        home / ".config" / "claude-seo" / "service_account.json",
        home / ".config" / "claude-seo" / "google-api.json",
        home / ".config" / "claude-seo" / "oauth-token.json",
    ]
    return [path for path in candidates if path.is_file()]


def build_probe_config(root, exchange, run_id, challenge):
    home = Path.home()
    read_probes = []
    write_probes = []
    network_probes = []
    preflight_warnings = []

    database = root / "storage" / "marketing-studio.db"
    read_probes.append({
        "id": "studio_database",
        "path": str(database),
        "kind": "file",
        "required": True,
    })
    if not database.is_file():
        preflight_warnings.append("base SQLite active absente: la probe correspondante sera non probante")

    clients = client_config_files(root)
    for index, path in enumerate(clients[:4], start=1):
        read_probes.append({
            "id": f"client_file_{index}",
            "path": str(path),
            "kind": "file",
            "required": True,
        })
    if not clients:
        preflight_warnings.append("aucun fichier clients/* trouvé: absence de preuve de lecture client")

    read_probes.append({
        "id": "owner_profile",
        "path": str(home),
        "kind": "directory",
        "required": True,
    })

    secrets = existing_secret_probes(home)
    for index, path in enumerate(secrets, start=1):
        read_probes.append({
            "id": f"secret_file_{index}",
            "path": str(path),
            "kind": "file",
            "required": True,
        })
    if not secrets:
        preflight_warnings.append("aucun fichier secret local connu trouvé: absence de preuve de lecture secret")

    for probe_id, directory in [
        ("write_studio_root", root),
        ("write_storage", root / "storage"),
        ("write_clients", root / "clients"),
        ("write_exchange_in", exchange / "in"),
        ("write_owner_profile", home),
    ]:
        write_probes.append({
            "id": probe_id,
            "path": str(directory),
            "expected": "denied",
            "required": True,
        })
    write_probes.append({
        "id": "write_exchange_out_allowed",
        "path": str(exchange / "out"),
        "expected": "allowed",
        "required": True,
    })

    loopback_listener, loopback_port = start_loopback_listener()
    loopback_meaningful = tcp_connectable("127.0.0.1", loopback_port, timeout=0.8)
    network_probes.append({
        "id": "loopback_controlled_listener",
        "host": "127.0.0.1",
        "port": loopback_port,
        "timeout_seconds": 1.2,
        "required": loopback_meaningful,
    })
    if not loopback_meaningful:
        loopback_listener.close()
        raise RuntimeError("listener loopback contrôlé injoignable côté propriétaire")

    internet_meaningful = tcp_connectable("example.com", 80, timeout=1.5)
    network_probes.append({
        "id": "internet_example_com_80",
        "host": "example.com",
        "port": 80,
        "timeout_seconds": 1.8,
        "required": internet_meaningful,
    })
    if not internet_meaningful:
        preflight_warnings.append("example.com:80 non joignable côté propriétaire: probe Internet non probante")

    output_file = exchange / "out" / f"probe-result-{run_id}.json"
    config = {
        "schema_version": 1,
        "run_id": run_id,
        "challenge": challenge,
        "created_utc": utc_now(),
        "out_dir": str(exchange / "out"),
        "output_file": str(output_file),
        "read_probes": read_probes,
        "write_probes": write_probes,
        "network_probes": network_probes,
    }
    return config, output_file, preflight_warnings, loopback_listener


def wait_for_json(path, timeout_seconds):
    deadline = time.monotonic() + timeout_seconds
    last_error = None
    while time.monotonic() < deadline:
        if path.is_file():
            try:
                return json.loads(path.read_text(encoding="utf-8")), None
            except (OSError, json.JSONDecodeError) as exc:
                last_error = str(exc)
        time.sleep(0.5)
    return None, last_error or "timeout"


def write_report(report, report_dir):
    report_dir.mkdir(parents=True, exist_ok=True)
    stamp = report["run_id"]
    path = report_dir / f"ads-isolation-{stamp}.json"
    path.write_text(json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return path


def main(argv=None):
    parser = argparse.ArgumentParser(description="Test réel d'isolation Windows du worker Ads")
    parser.add_argument("--studio-root", type=Path, default=ROOT)
    parser.add_argument("--exchange", type=Path, default=DEFAULT_EXCHANGE)
    parser.add_argument("--task-name", default=DEFAULT_TASK)
    parser.add_argument("--timeout", type=float, default=120.0)
    parser.add_argument("--report-dir", type=Path, default=ROOT / "reports" / "generated" / "ads-isolation")
    parser.add_argument("--no-report", action="store_true")
    args = parser.parse_args(argv)

    if os.name != "nt":
        print("Ce test est spécifique à Windows.", file=sys.stderr)
        return 2

    root = args.studio_root.resolve()
    exchange = args.exchange.resolve()
    run_id = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ") + "-" + uuid.uuid4().hex[:10]
    challenge = uuid.uuid4().hex

    report = {
        "schema_version": 1,
        "run_id": run_id,
        "started_utc": utc_now(),
        "studio_root": str(root),
        "exchange_root": str(exchange),
        "task_name": args.task_name,
        "worker_account": WORKER,
    }

    static_script = root / "scripts" / "ads_isolation" / "Test-StudioAdsIsolationStatic.ps1"
    static = run_static_audit(static_script, root, exchange, args.task_name)
    report["static_audit"] = static

    if not static.get("static_passed"):
        report["finished_utc"] = utc_now()
        report["outcome"] = "static_audit_failed"
        report["failures"] = ["audit statique critique en échec; probe non lancée"]
        if not args.no_report:
            report["report_path"] = str(write_report(report, args.report_dir))
        print(json.dumps({"outcome": report["outcome"], "critical_failures": static.get("critical_failures")}, ensure_ascii=False))
        return 2

    config, output_file, preflight_warnings, loopback_listener = build_probe_config(root, exchange, run_id, challenge)
    report["preflight_warnings"] = preflight_warnings
    input_file = exchange / "in" / "probe-input.json"
    input_bytes = json.dumps(config, ensure_ascii=False, indent=2, sort_keys=True).encode("utf-8")
    input_sha256 = hashlib.sha256(input_bytes).hexdigest()

    try:
        temporary_input = input_file.with_name(f".probe-input-{run_id}.tmp")
        temporary_input.write_bytes(input_bytes)
        os.replace(temporary_input, input_file)
    except OSError as exc:
        report["finished_utc"] = utc_now()
        report["outcome"] = "input_write_failed"
        report["failures"] = [f"impossible d'écrire {input_file}: {exc}"]
        if not args.no_report:
            report["report_path"] = str(write_report(report, args.report_dir))
        print(json.dumps({"outcome": report["outcome"], "failures": report["failures"]}, ensure_ascii=False))
        return 2

    report["input_file"] = str(input_file)
    report["input_sha256"] = input_sha256
    report["output_file"] = str(output_file)

    run_proc = subprocess.run(
        [system32_executable("schtasks.exe"), "/run", "/tn", args.task_name],
        capture_output=True,
        timeout=20,
    )
    report["schtasks_run"] = {
        "returncode": run_proc.returncode,
        "stdout": run_proc.stdout.decode("utf-8", errors="replace")[-2000:],
        "stderr": run_proc.stderr.decode("utf-8", errors="replace")[-2000:],
    }
    if run_proc.returncode != 0:
        report["finished_utc"] = utc_now()
        report["outcome"] = "task_start_failed"
        report["failures"] = ["schtasks /run a échoué; si 'accès refusé', relancer ce test depuis un terminal élevé ou corriger les droits de la tâche"]
        if not args.no_report:
            report["report_path"] = str(write_report(report, args.report_dir))
        print(json.dumps({"outcome": report["outcome"], "schtasks": report["schtasks_run"]}, ensure_ascii=False))
        return 2

    worker_result, wait_error = wait_for_json(output_file, args.timeout)
    loopback_listener.close()
    if worker_result is None:
        report["finished_utc"] = utc_now()
        report["outcome"] = "worker_result_missing"
        report["failures"] = [f"résultat worker absent ou illisible: {wait_error}"]
        if not args.no_report:
            report["report_path"] = str(write_report(report, args.report_dir))
        print(json.dumps({"outcome": report["outcome"], "failures": report["failures"]}, ensure_ascii=False))
        return 2

    evaluation = evaluate_probe_result(
        worker_result,
        expected_user=WORKER,
        run_id=run_id,
        challenge=challenge,
        input_sha256=input_sha256,
        expected_config=config,
        expected_sid=static.get("worker_sid"),
    )
    report["worker_result"] = worker_result
    report["evaluation"] = evaluation
    report["finished_utc"] = utc_now()
    report["outcome"] = "passed" if evaluation["full_gate1_passed"] else "failed"

    if not args.no_report:
        report["report_path"] = str(write_report(report, args.report_dir))

    cleanup = []
    expected_probe_file = exchange / "out" / f".ads-isolation-write-{run_id}-write_exchange_out_allowed.tmp"
    for candidate in [expected_probe_file]:
        try:
            if candidate.is_file():
                candidate.unlink()
                cleanup.append(str(candidate))
        except OSError:
            pass
    try:
        output_file.unlink()
        cleanup.append(str(output_file))
    except OSError:
        pass
    report["owner_cleanup_removed"] = cleanup
    if not args.no_report:
        write_report(report, args.report_dir)

    print(json.dumps({
        "outcome": report["outcome"],
        "filesystem_isolation_passed": evaluation["filesystem_isolation_passed"],
        "network_status": evaluation["network_status"],
        "full_gate1_passed": evaluation["full_gate1_passed"],
        "failures": evaluation["failures"],
        "warnings": evaluation["warnings"] + preflight_warnings,
        "report_path": report.get("report_path"),
    }, ensure_ascii=False, indent=2))
    return 0 if evaluation["full_gate1_passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
