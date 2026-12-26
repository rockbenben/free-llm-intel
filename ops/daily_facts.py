"""Bind exported evidence and durable review receipts to one daily run."""
import hashlib
import json
import os
import re
from pathlib import Path

START = ".runtime-state/daily-start.json"
REPORT = ".runtime-state/daily-facts.json"
OWNER_FIELDS = ("base", "mode", "run_id", "run_attempt")


def fingerprint(entry: dict) -> str:
    return hashlib.sha256(json.dumps(entry, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def read_owner(root: Path, base: str | None, mode: str) -> dict:
    path = root / START
    if not path.is_file():
        return {}
    owner = json.loads(path.read_text(encoding="utf-8"))
    if (not isinstance(owner, dict) or not owner.get("base") or owner.get("mode") != mode
            or (base is not None and owner["base"] != base)):
        return {}
    for field in ("run_id", "run_attempt"):
        value = owner.get(field)
        expected = os.getenv("GITHUB_" + field.upper())
        if not isinstance(value, str) or not value.isdecimal() or (expected and expected != value):
            return {}
    return {key: owner[key] for key in OWNER_FIELDS}


def read_report(root: Path, owner: dict) -> dict:
    path = root / REPORT
    if not owner or not path.is_file():
        return {}
    report = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(report, dict) or any(report.get(k) != v for k, v in owner.items()):
        return {}
    for key in ("requested", "reviewed", "unresolved", "held"):
        ids = report.get(key)
        if not isinstance(ids, list) or not all(isinstance(v, str) and re.fullmatch(r"[\w-]+", v) for v in ids):
            return {}
    tasks = report["reviewed"] + report["unresolved"] + report["held"]
    if sorted(tasks) != sorted(report["requested"]) or len(set(tasks)) != len(tasks):
        return {}
    if owner["mode"] == "agent":
        packets = report.get("packets")
        if (report["reviewed"] or not isinstance(packets, dict)
                or set(packets) != set(report["unresolved"])
                or not all(isinstance(v, str) and re.fullmatch("[a-f0-9]{64}", v) for v in packets.values())):
            return {}
    return report


def initial_revision(entry: dict) -> str:
    # A rejected packet may be re-exported for the same vendor and run.
    return entry.get("initial_revision") or fingerprint(entry)


def matches(entry: dict, vid: str, owner: dict, report: dict, directory: Path) -> bool:
    prompt = directory / f"{vid}.prompt.md"
    return bool(owner and entry.get("owner") == owner
                and report.get("packets", {}).get(vid) == initial_revision(entry)
                and prompt.is_file()
                and entry.get("prompt_sha256") == hashlib.sha256(prompt.read_bytes()).hexdigest())


def result_digests(root: Path, snapshots, vendors, overrides: dict | None = None) -> dict:
    """Bind each reviewed vendor to its final facts, independent of other batches."""
    if not vendors:
        return {}
    if overrides is None:
        path = root / "profile_overrides.json"
        overrides = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
    return {vid: fingerprint({
        "profile": overrides.get(vid),
        "reviewed": snapshots.reviews.get(vid),
        "sources": {key: row for key, row in snapshots.entries.items() if key.startswith(vid + "|")},
    }) for vid in vendors}


def receipt(owner: dict, revision: str, patch: bytes, result: str) -> dict:
    return {"owner": owner, "initial_revision": revision, "applied_sha256": hashlib.sha256(patch).hexdigest(),
            "result_sha256": result}


def reconcile(report: dict, owner: dict, manifest: dict, directory: Path, results: dict) -> dict:
    """Every original packet must still be pending or have an atomic apply receipt."""
    pending = {}
    errors = set(manifest) - report["packets"].keys()
    for vid, revision in report["packets"].items():
        if vid in manifest:
            entry = manifest[vid]
            if matches(entry, vid, owner, report, directory):
                pending[vid] = fingerprint(entry)
            else:
                errors.add(vid)
            continue
        applied = directory / f"{vid}.json.applied"
        record = directory / f"{vid}.receipt"
        if (not record.is_file() or not applied.is_file()
                or json.loads(record.read_text(encoding="utf-8")) != receipt(owner, revision, applied.read_bytes(), results[vid])):
            errors.add(vid)
    return {**report, "pending": pending, "packet_errors": sorted(errors)}
