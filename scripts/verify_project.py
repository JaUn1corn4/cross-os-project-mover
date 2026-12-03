"""Run a Python acceptance spec and check fresh output using this interpreter."""
from __future__ import annotations
import argparse
import csv
import json
import math
import os
import platform
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from _common import contained, load_json, sha256, validate_report_path, write_json


def fingerprint(path):
    if not path.is_file():
        return None
    stat = path.stat()
    return stat.st_mtime_ns, stat.st_size, sha256(path)


def case_sensitive(root):
    with tempfile.TemporaryDirectory(prefix=".case-probe-", dir=root) as temp:
        probe = Path(temp) / "CaseProbe"
        probe.write_text("probe", encoding="ascii")
        return not probe.with_name("caseprobe").exists()


def verify(root, spec_path, cwd_mode="external", require_linux=False, require_case_sensitive=False):
    spec = load_json(spec_path)
    if not isinstance(spec, dict) or spec.get("schema_version") != 1:
        raise ValueError("Unsupported verification schema")
    entry = contained(root, spec["entrypoint"])
    if not entry.is_file() or entry.suffix != ".py":
        raise ValueError("entrypoint must be an existing project-local Python file")
    arguments = spec.get("arguments", [])
    if not isinstance(arguments, list) or not all(isinstance(a, str) for a in arguments):
        raise ValueError("arguments must be a list of strings")
    timeout = spec.get("timeout_seconds", 20)
    if isinstance(timeout, bool) or not isinstance(timeout, (int, float)) or not 0 < timeout <= 120:
        raise ValueError("timeout_seconds must be between 0 and 120")
    json_checks, csv_checks = spec.get("json_checks", []), spec.get("csv_checks", [])
    if not isinstance(json_checks, list) or not isinstance(csv_checks, list) or not all(isinstance(item, dict) for item in json_checks + csv_checks):
        raise ValueError("Artifact checks must be lists of objects")
    if not json_checks and not csv_checks:
        raise ValueError("At least one artifact check is required")
    for check in json_checks:
        tolerance = check.get("abs_tolerance", 1e-6)
        if isinstance(tolerance, bool) or not isinstance(tolerance, (int, float)) or not math.isfinite(tolerance) or tolerance < 0:
            raise ValueError("abs_tolerance must be finite and nonnegative")
        if not isinstance(check.get("expected"), dict) or not check["expected"]:
            raise ValueError("Each JSON check requires a nonempty expected object")
    for check in csv_checks:
        if not isinstance(check.get("columns"), list) or not check["columns"] or not all(isinstance(c, str) for c in check["columns"]) or type(check.get("rows")) is not int or check["rows"] < 0:
            raise ValueError("CSV checks require columns and a nonnegative row count")
    artifacts = {check["path"]: contained(root, check["path"]) for check in json_checks + csv_checks}
    if entry in artifacts.values() or spec_path.resolve() in artifacts.values():
        raise ValueError("An artifact must not overwrite the entrypoint or acceptance spec")
    before = {key: fingerprint(path) for key, path in artifacts.items()}
    release = {}
    if sys.platform.startswith("linux") and Path("/etc/os-release").is_file():
        for line in Path("/etc/os-release").read_text().splitlines():
            if "=" in line:
                key, value = line.split("=", 1)
                if key in {"ID", "VERSION_ID", "PRETTY_NAME"}:
                    release[key] = value.strip('"')
    linux = platform.system() == "Linux" and os.name == "posix"
    sensitive = case_sensitive(root)
    report = {"schema_version": 1, "timestamp_utc": datetime.now(timezone.utc).isoformat(),
              "project": str(root), "spec": str(spec_path), "spec_sha256": sha256(spec_path),
              "runtime": {"system": platform.system(), "release": platform.release(),
                          "python": sys.executable, "python_version": platform.python_version(),
                          "ubuntu": release, "wsl": linux and "microsoft" in platform.release().lower(),
                          "case_sensitive_directory": sensitive},
              "command": [sys.executable, str(entry), *arguments], "cwd_mode": cwd_mode,
              "run_executed": False, "checks": [], "status": "failed"}

    def record(name, passed, detail):
        report["checks"].append({"check": name, "passed": bool(passed), "detail": detail})

    record("linux_runtime", linux or not require_linux, {"required": require_linux, "observed_linux": linux})
    record("case_sensitive_directory", sensitive or not require_case_sensitive, {"required": require_case_sensitive, "observed": sensitive})
    if not all(check["passed"] for check in report["checks"]):
        return report
    with tempfile.TemporaryDirectory(prefix="migration-cwd-") as temp:
        cwd = root if cwd_mode == "project" else Path(temp)
        report["cwd"] = str(cwd)
        report["run_executed"] = True
        env = dict(os.environ, PYTHONUTF8="1", PYTHONDONTWRITEBYTECODE="1")
        try:
            result = subprocess.run(report["command"], cwd=cwd, env=env, capture_output=True,
                                    text=True, encoding="utf-8", errors="replace", timeout=timeout)
            report.update(returncode=result.returncode, stdout=result.stdout[-20000:], stderr=result.stderr[-20000:])
            record("process_exit", result.returncode == 0, {"returncode": result.returncode})
        except subprocess.TimeoutExpired as error:
            report.update(returncode=None, stdout=str(error.stdout or "")[-20000:], stderr=str(error.stderr or "")[-20000:])
            record("process_exit", False, {"timeout_seconds": timeout})
        except OSError as error:
            report.update(returncode=None, stdout="", stderr=str(error))
            record("process_exit", False, str(error))
    for relative in artifacts:
        try:
            current = fingerprint(contained(root, relative))
            fresh = current is not None and current != before[relative]
            record("fresh_artifact:" + relative, fresh, {"exists": current is not None, "changed_this_run": fresh})
        except (ValueError, OSError) as error:
            record("fresh_artifact:" + relative, False, str(error))
    for check in json_checks:
        try:
            value = load_json(contained(root, check["path"]))
            for key, expected in check["expected"].items():
                actual = value.get(key)
                if isinstance(expected, (int, float)) and not isinstance(expected, bool):
                    passed = (isinstance(actual, (int, float)) and not isinstance(actual, bool)
                              and math.isfinite(actual) and math.isfinite(expected)
                              and math.isclose(actual, expected, rel_tol=0, abs_tol=check.get("abs_tolerance", 1e-6)))
                else:
                    passed = type(actual) is type(expected) and actual == expected
                record(f"json:{check['path']}:{key}", passed, {"expected": expected, "actual": actual})
        except (OSError, ValueError, AttributeError, TypeError) as error:
            record("json:" + check["path"], False, str(error))
    for check in csv_checks:
        try:
            with contained(root, check["path"]).open(encoding="utf-8-sig", newline="") as stream:
                reader = csv.DictReader(stream)
                rows = list(reader)
                record("csv:" + check["path"], reader.fieldnames == check["columns"] and len(rows) == check["rows"],
                       {"expected_columns": check["columns"], "actual_columns": reader.fieldnames,
                        "expected_rows": check["rows"], "actual_rows": len(rows)})
        except (OSError, ValueError, csv.Error) as error:
            record("csv:" + check["path"], False, str(error))
    report["status"] = "passed" if all(check["passed"] for check in report["checks"]) else "failed"
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", required=True, type=Path)
    parser.add_argument("--spec", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--cwd", choices=["project", "external"], default="external")
    parser.add_argument("--require-linux", action="store_true")
    parser.add_argument("--require-case-sensitive", action="store_true")
    args = parser.parse_args()
    try:
        root = args.project.resolve()
        if not root.is_dir():
            raise ValueError("Missing project directory")
        output = validate_report_path(root, args.output)
        if output == args.spec.resolve():
            raise ValueError("Report path must not overwrite the acceptance spec")
        spec = load_json(args.spec.resolve())
        if isinstance(spec, dict) and output in {contained(root, c["path"]) for c in spec.get("json_checks", []) + spec.get("csv_checks", [])}:
            raise ValueError("Report path must differ from the program artifacts")
        report = verify(root, args.spec.resolve(), args.cwd, args.require_linux, args.require_case_sensitive)
        write_json(output, report)
        print(json.dumps({"status": report["status"], "run_executed": report["run_executed"],
                          "report": str(args.output.resolve())}, ensure_ascii=False))
        return 0 if report["status"] == "passed" else 1
    except (OSError, ValueError, KeyError, TypeError) as error:
        parser.exit(2, f"verification setup failed: {error}\n")


if __name__ == "__main__":
    sys.exit(main())
