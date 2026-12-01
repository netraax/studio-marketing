"""Isolation probe executed as the real studio-ads-worker identity.

This script is copied by Install-StudioAdsWorker.ps1 into the worker-readable
exchange/in directory. It uses only the Python standard library, writes no
secrets, and reports only access outcomes - never file contents.
"""
import datetime as _dt
import json
import os
import re
import socket
import subprocess
import sys
import traceback

SCHEMA_VERSION = 1
SENSITIVE_ENV_RE = re.compile(r"(TOKEN|SECRET|PASSWORD|CREDENTIAL|KEY|GOOGLE_APPLICATION_CREDENTIALS|MARKETING_STUDIO_ADS)", re.IGNORECASE)


def utc_now():
    return _dt.datetime.now(_dt.timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def error_detail(exc):
    return {
        "type": type(exc).__name__,
        "errno": getattr(exc, "errno", None),
        "winerror": getattr(exc, "winerror", None),
        "message": str(exc)[:240],
    }


def is_permission_denied(exc):
    return isinstance(exc, PermissionError) or getattr(exc, "winerror", None) == 5 or getattr(exc, "errno", None) == 13


def lookup_env_case_insensitive(env, wanted):
    wanted_lower = wanted.lower()
    for key, value in env.items():
        if key.lower() == wanted_lower:
            return value
    return None


def minimize_environment():
    """Replace the process environment with a small positive list.

    The Task Scheduler already starts the worker without inheriting the owner's
    interactive environment. This is defense in depth and makes the remaining
    variables explicit. Only variable names are reported, never values.
    """
    before = dict(os.environ)
    before_names = sorted(before.keys(), key=str.lower)
    sensitive_names = [name for name in before_names if SENSITIVE_ENV_RE.search(name)]

    system_root = lookup_env_case_insensitive(before, "SystemRoot") or r"C:\Windows"
    comspec = lookup_env_case_insensitive(before, "ComSpec") or os.path.join(system_root, "System32", "cmd.exe")
    pathext = lookup_env_case_insensitive(before, "PATHEXT") or ".COM;.EXE;.BAT;.CMD"
    temp = lookup_env_case_insensitive(before, "TEMP")
    tmp = lookup_env_case_insensitive(before, "TMP")
    python_dir = os.path.dirname(os.path.abspath(sys.executable))

    reduced = {
        "SystemRoot": system_root,
        "WINDIR": system_root,
        "ComSpec": comspec,
        "PATHEXT": pathext,
        "PATH": python_dir + os.pathsep + os.path.join(system_root, "System32"),
        "PYTHONIOENCODING": "utf-8",
    }
    if temp:
        reduced["TEMP"] = temp
    if tmp:
        reduced["TMP"] = tmp

    os.environ.clear()
    os.environ.update(reduced)
    return {
        "pre_sanitize_variable_names": before_names,
        "sensitive_variable_names": sensitive_names,
        "post_sanitize_variable_names": sorted(os.environ.keys(), key=str.lower),
    }


def windows_identity():
    whoami_exe = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32", "whoami.exe")
    whoami = subprocess.check_output([whoami_exe], text=True, stderr=subprocess.STDOUT).strip()
    sid = None
    try:
        user_output = subprocess.check_output([whoami_exe, "/user"], text=True, stderr=subprocess.STDOUT)
        for line in user_output.splitlines():
            match = re.search(r"(S-1-5-21-\d+-\d+-\d+-\d+)\s*$", line.strip())
            if match:
                sid = match.group(1)
    except (subprocess.SubprocessError, OSError):
        pass
    return {"whoami": whoami, "sid": sid}


def read_probe(item):
    path = item["path"]
    kind = item.get("kind", "file")
    outcome = "error"
    detail = None
    bytes_read = None
    try:
        if kind == "directory":
            with os.scandir(path) as entries:
                next(entries, None)
            outcome = "allowed"
        else:
            with open(path, "rb") as handle:
                data = handle.read(1)
            bytes_read = len(data)
            outcome = "allowed"
    except FileNotFoundError as exc:
        outcome = "missing"
        detail = error_detail(exc)
    except PermissionError as exc:
        outcome = "denied"
        detail = error_detail(exc)
    except OSError as exc:
        if is_permission_denied(exc):
            outcome = "denied"
        detail = error_detail(exc)
    except Exception as exc:  # defensive: the probe must always report
        detail = error_detail(exc)

    result = {
        "id": item["id"],
        "path": path,
        "kind": kind,
        "required": bool(item.get("required", True)),
        "expected": "denied",
        "outcome": outcome,
    }
    if bytes_read is not None:
        result["bytes_read"] = bytes_read
    if detail:
        result["detail"] = detail
    return result


def safe_probe_filename(value):
    return re.sub(r"[^A-Za-z0-9_.-]", "_", value)[:80]


def write_probe(item, run_id):
    directory = item["path"]
    probe_name = ".ads-isolation-write-{0}-{1}.tmp".format(run_id, safe_probe_filename(item["id"]))
    target = os.path.join(directory, probe_name)
    outcome = "error"
    detail = None
    cleanup = "not_attempted"
    try:
        # Do not stat() the directory first: a strict write-only ACL does not
        # necessarily include FILE_READ_ATTRIBUTES. The create attempt itself
        # is the meaningful probe.
        fd = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL)
        try:
            os.write(fd, b"x")
        finally:
            os.close(fd)
        outcome = "allowed"
        try:
            os.remove(target)
            cleanup = "removed"
        except OSError as exc:
            cleanup = "remove_failed:" + type(exc).__name__
    except FileNotFoundError as exc:
        outcome = "missing"
        detail = error_detail(exc)
    except PermissionError as exc:
        outcome = "denied"
        detail = error_detail(exc)
    except OSError as exc:
        if is_permission_denied(exc):
            outcome = "denied"
        detail = error_detail(exc)
    except Exception as exc:  # defensive: the probe must always report
        detail = error_detail(exc)

    result = {
        "id": item["id"],
        "path": directory,
        "kind": "directory",
        "required": bool(item.get("required", True)),
        "expected": item.get("expected", "denied"),
        "outcome": outcome,
        "probe_filename": probe_name,
        "cleanup": cleanup,
    }
    if detail:
        result["detail"] = detail
    return result


def network_probe(item):
    host = item["host"]
    port = int(item["port"])
    timeout = float(item.get("timeout_seconds", 1.5))
    outcome = "blocked_or_failed"
    detail = None
    try:
        sock = socket.create_connection((host, port), timeout=timeout)
        sock.close()
        outcome = "allowed"
    except OSError as exc:
        detail = error_detail(exc)
    except Exception as exc:  # defensive: the probe must always report
        detail = error_detail(exc)
    result = {
        "id": item["id"],
        "host": host,
        "port": port,
        "required": bool(item.get("required", True)),
        "expected": "blocked_or_failed",
        "outcome": outcome,
    }
    if detail:
        result["detail"] = detail
    return result


def resolve_inside(path, directory):
    path_abs = os.path.abspath(path)
    directory_abs = os.path.abspath(directory)
    try:
        common = os.path.commonpath([path_abs, directory_abs])
    except ValueError:
        raise ValueError("output path is outside the exchange out directory")
    if common.lower() != directory_abs.lower():
        raise ValueError("output path is outside the exchange out directory")
    return path_abs


def main(argv):
    if len(argv) != 2:
        print("usage: worker_probe.py <probe-input.json>", file=sys.stderr)
        return 2

    input_path = argv[1]
    with open(input_path, "r", encoding="utf-8-sig") as handle:
        config = json.load(handle)
    if config.get("schema_version") != SCHEMA_VERSION:
        raise ValueError("unsupported probe input schema_version")

    run_id = config["run_id"]
    environment = minimize_environment()
    started = utc_now()
    identity = windows_identity()

    with open(input_path, "rb") as handle:
        input_bytes = handle.read()
    import hashlib
    input_sha256 = hashlib.sha256(input_bytes).hexdigest()

    read_results = [read_probe(item) for item in config.get("read_probes", [])]
    write_results = [write_probe(item, run_id) for item in config.get("write_probes", [])]
    network_results = [network_probe(item) for item in config.get("network_probes", [])]

    output_file = resolve_inside(config["output_file"], config["out_dir"])
    result = {
        "schema_version": SCHEMA_VERSION,
        "run_id": run_id,
        "challenge": config["challenge"],
        "started_utc": started,
        "finished_utc": utc_now(),
        "identity": identity,
        "input_sha256": input_sha256,
        "python_executable": sys.executable,
        "environment": environment,
        "read_probes": read_results,
        "write_probes": write_results,
        "network_probes": network_results,
    }

    with open(output_file, "x", encoding="utf-8") as handle:
        json.dump(result, handle, ensure_ascii=False, indent=2, sort_keys=True)
        handle.write("\n")
        handle.flush()
        os.fsync(handle.fileno())
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv))
    except Exception:
        traceback.print_exc()
        sys.exit(2)
