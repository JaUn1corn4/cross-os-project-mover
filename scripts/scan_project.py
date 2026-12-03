"""Collect portability evidence; findings need contextual review."""
from __future__ import annotations
import argparse
import ast
import json
import re
from pathlib import Path
from _common import inventory, source_digest, validate_report_path, write_json

TEXT_SUFFIXES = {".py", ".json", ".toml", ".ini", ".cfg", ".yaml", ".yml", ".txt", ".sh", ".bat", ".cmd", ".ps1"}


def string_values(value):
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for item in value.values():
            yield from string_values(item)
    elif isinstance(value, list):
        for item in value:
            yield from string_values(item)


def scan(root):
    files, skipped = inventory(root)
    names = {p.relative_to(root).as_posix() for p in files}
    folded = {}
    for name in sorted(names):
        folded.setdefault(name.casefold(), []).append(name)
    findings, unreadable, inspected, seen = [], [], 0, set()

    def add(rule, path, line, evidence, explanation, certainty="candidate"):
        key = rule, path, line, evidence
        if key not in seen:
            seen.add(key)
            findings.append({"rule": rule, "path": path, "line": line,
                             "evidence": evidence[:240], "certainty": certainty,
                             "explanation": explanation})

    def path_literal(value, rel, line):
        if "\n" in value or len(value) > 500:
            return
        if re.match(r"^[A-Za-z]:[\\/]", value) or value.startswith("\\\\"):
            add("WINDOWS_ABSOLUTE_PATH", rel, line, value, "Review project-relative or configurable replacement.")
            return
        if "\\" in value and re.search(r"[A-Za-z0-9]\\[A-Za-z0-9]", value):
            add("WINDOWS_PATH_SEPARATOR", rel, line, value, "Backslashes in Linux paths are filename characters; confirm intent.")
        normalized = value.replace("\\", "/")
        if normalized.startswith("./"):
            normalized = normalized[2:]
        if normalized.startswith("/") or ".." in Path(normalized).parts:
            return
        if not ("/" in normalized or Path(normalized).suffix):
            return
        candidates = folded.get(normalized.casefold(), [])
        if len(candidates) == 1 and candidates[0] != normalized:
            add("CASE_MISMATCH", rel, line, value,
                f"Project-root-relative candidate: {candidates[0]}. Confirm actual path resolution.")

    for group in folded.values():
        if len(group) > 1:
            add("CASE_COLLISION", group[0], None, " | ".join(group), "File paths collide on a case-insensitive filesystem.", "observed")
    for item in skipped:
        if item["path"].rstrip("/").split("/")[-1].lower() in {".venv", "venv", "env"}:
            add("RECREATE_ENVIRONMENT", item["path"], None, item["path"], "Environment directory omitted; rebuild with target interpreter.", "observed")
        elif item["reason"] == "compiled_artifact":
            add("REBUILD_ARTIFACT", item["path"], None, item["path"], "Compiled artifact omitted; check target-platform source or package.", "observed")
    for file in files:
        rel, suffix = file.relative_to(root).as_posix(), file.suffix.lower()
        if suffix not in TEXT_SUFFIXES:
            continue
        if file.stat().st_size > 1024 * 1024:
            unreadable.append({"path": rel, "reason": "text_exceeds_1MiB"})
            continue
        raw = file.read_bytes()
        try:
            text = raw.decode("utf-8-sig")
        except UnicodeDecodeError:
            unreadable.append({"path": rel, "reason": "not_utf8"})
            continue
        inspected += 1
        lines = text.splitlines()
        if suffix == ".sh" and b"\r\n" in raw:
            add("CRLF_SHELL", rel, None, "CRLF", "Normalize this shell script to LF.", "observed")
        companion = str(Path(rel).with_suffix(".sh")).replace("\\", "/")
        if suffix in {".bat", ".cmd"} and companion not in names:
            add("WINDOWS_LAUNCHER", rel, None, rel, "No same-name .sh companion; provide a Linux launch method.", "observed")
        if suffix == ".py":
            try:
                tree = ast.parse(text, filename=rel)
            except SyntaxError as error:
                unreadable.append({"path": rel, "reason": f"python_parse_error:{error.lineno}"})
                continue
            for node in ast.walk(tree):
                if isinstance(node, ast.Constant) and isinstance(node.value, str):
                    path_literal(node.value, rel, node.lineno)
                if isinstance(node, (ast.Import, ast.ImportFrom)):
                    modules = [a.name for a in node.names] if isinstance(node, ast.Import) else [node.module or ""]
                    for module in modules:
                        if module.split(".")[0] in {"winreg", "winsound", "msvcrt", "win32api", "win32com"}:
                            add("WINDOWS_API", rel, node.lineno, module, "Windows-specific API needs explicit adaptation.", "observed")
                if isinstance(node, ast.Attribute) and node.attr in {"windll", "WinDLL"}:
                    add("WINDOWS_API", rel, node.lineno, ast.unparse(node), "Review Windows DLL usage.")
        elif suffix == ".json":
            try:
                for value in string_values(json.loads(text)):
                    escaped = json.dumps(value, ensure_ascii=False)
                    line = next((i for i, content in enumerate(lines, 1) if escaped in content), None)
                    path_literal(value, rel, line)
            except json.JSONDecodeError:
                unreadable.append({"path": rel, "reason": "json_parse_error"})
        else:
            for line, content in enumerate(lines, 1):
                for match in re.finditer(r"[A-Za-z]:[\\/][^\s\"']+", content):
                    path_literal(match.group(), rel, line)
    findings.sort(key=lambda f: (f["path"], f["line"] or 0, f["rule"]))
    for i, item in enumerate(findings, 1):
        item["id"] = f"F{i:03d}"
    return {"schema_version": 1, "project": str(root), "source_digest": source_digest(root, files),
            "coverage": {"inventoried_files": len(files), "inspected_text_files": inspected,
                         "note": "Heuristic scan; dynamic paths, full dependency compatibility and behavior are not proven."},
            "findings": findings, "skipped": skipped, "unreadable": unreadable}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", type=Path, required=True)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    try:
        root = args.project.resolve()
        if not root.is_dir():
            raise ValueError(f"Missing project directory: {root}")
        report = scan(root)
        if args.output:
            write_json(validate_report_path(root, args.output), report)
            print(json.dumps({"findings": len(report["findings"]), "report": str(args.output.resolve())}, ensure_ascii=False))
        else:
            print(json.dumps(report, ensure_ascii=False, indent=2))
    except (ValueError, OSError) as error:
        parser.exit(2, f"scan failed: {error}\n")


if __name__ == "__main__":
    main()
