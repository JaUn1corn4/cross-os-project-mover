"""Standard-library-only helpers shared by the migration tools."""
from __future__ import annotations
import hashlib
import json
import math
import os
import tempfile
from pathlib import Path

EXCLUDED_DIRS = {".git", ".hg", ".svn", ".venv", "venv", "env", "__pycache__",
                 "node_modules", "build", "dist", "output", "outputs", ".migration",
                 ".pytest_cache", ".mypy_cache", ".ssh"}
COMPILED = {".pyc", ".pyo", ".exe", ".dll", ".pyd", ".so", ".o", ".obj"}


def sha256(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temp = tempfile.mkstemp(prefix=".migration-", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as stream:
            json.dump(value, stream, ensure_ascii=False, indent=2, allow_nan=False)
            stream.write("\n")
        os.replace(temp, path)
    finally:
        if os.path.exists(temp):
            os.unlink(temp)


def contained(root, relative):
    if not isinstance(relative, str) or not relative or "\\" in relative:
        raise ValueError("Verification paths must be nonempty relative POSIX paths")
    candidate = Path(relative)
    if candidate.is_absolute() or ".." in candidate.parts or ":" in relative:
        raise ValueError(f"Not a project-relative path: {relative}")
    result = (root / candidate).resolve()
    if result == root or not result.is_relative_to(root):
        raise ValueError(f"Path escapes project: {relative}")
    return result


def load_json(path):
    def reject(value):
        raise ValueError(f"Non-finite JSON number: {value}")

    def finite_float(value):
        parsed = float(value)
        return parsed if math.isfinite(parsed) else reject(value)

    return json.loads(path.read_text(encoding="utf-8-sig"), parse_constant=reject, parse_float=finite_float)


def validate_report_path(root, output):
    output = output.resolve()
    if output.is_relative_to(root):
        relative = output.relative_to(root)
        if not relative.parts or relative.parts[0] not in {".migration", "output", "outputs"}:
            raise ValueError("Reports inside the project must be under .migration/, output/ or outputs/")
    return output


def inventory(root, max_files=5000):
    files, skipped = [], []

    def walk(directory):
        for child in sorted(directory.iterdir(), key=lambda p: p.name):
            rel, lower = child.relative_to(root).as_posix(), child.name.lower()
            if child.is_symlink():
                skipped.append({"path": rel, "reason": "symlink"})
            elif child.is_dir():
                if lower in EXCLUDED_DIRS:
                    skipped.append({"path": rel + "/", "reason": "excluded_directory"})
                else:
                    walk(child)
            elif child.is_file():
                if lower == ".env" or lower.startswith(".env.") or lower in {"id_rsa", "id_ed25519"} or child.suffix.lower() in {".pem", ".key"}:
                    skipped.append({"path": rel, "reason": "credential_pattern"})
                elif child.suffix.lower() in COMPILED:
                    skipped.append({"path": rel, "reason": "compiled_artifact"})
                else:
                    files.append(child)
                    if len(files) > max_files:
                        raise ValueError(f"More than {max_files} files; narrow the project directory")
            else:
                skipped.append({"path": rel, "reason": "non_regular_file"})

    walk(root)
    return files, skipped


def source_digest(root, files):
    digest = hashlib.sha256()
    for file in files:
        digest.update(file.relative_to(root).as_posix().encode("utf-8"))
        digest.update(b"\0" + sha256(file).encode("ascii") + b"\n")
    return digest.hexdigest()
