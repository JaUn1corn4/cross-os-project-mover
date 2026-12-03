"""Create a new source-only migration copy; reject existing or overlapping paths."""
from __future__ import annotations
import argparse
import json
import shutil
import tempfile
from pathlib import Path
from _common import inventory, sha256, write_json


def stage(source, destination):
    source, destination = source.resolve(), destination.resolve()
    if not source.is_dir():
        raise ValueError("Source must be an existing directory")
    if source == destination or source.is_relative_to(destination) or destination.is_relative_to(source):
        raise ValueError("Source and destination must not overlap")
    if destination.exists():
        raise ValueError("Destination already exists; choose a new path")
    files, skipped = inventory(source)
    destination.parent.mkdir(parents=True, exist_ok=True)
    manifest = {"schema_version": 1, "source": str(source), "destination": str(destination), "files": [], "skipped": skipped}
    with tempfile.TemporaryDirectory(prefix=".migration-stage-", dir=destination.parent) as temp:
        copy = Path(temp) / "project"
        copy.mkdir()
        for file in files:
            rel = file.relative_to(source)
            target = copy / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(file, target)
            manifest["files"].append({"path": rel.as_posix(), "sha256": sha256(target)})
        write_json(copy / ".migration" / "staging.json", manifest)
        copy.rename(destination)
    return manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", required=True, type=Path)
    parser.add_argument("--destination", required=True, type=Path)
    args = parser.parse_args()
    try:
        result = stage(args.source, args.destination)
        print(json.dumps({"destination": result["destination"], "copied_files": len(result["files"]),
                          "skipped": result["skipped"]}, ensure_ascii=False, indent=2))
    except (ValueError, OSError) as error:
        parser.exit(2, f"staging failed: {error}\n")


if __name__ == "__main__":
    main()
