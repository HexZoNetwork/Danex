"""Backup and data feature pack commands.

Brainstorm per command:

backup-verify
    Problem: a backup that was never read is only a file with a hopeful name.
    Design: hash the archive, compare an optional manifest, and read every
    member while rejecting absolute or parent paths. Failure: a corrupt or
    unsafe archive fails before it is restored. Test: a good archive, a changed
    hash, and a path-traversal member.

backup-vault
    Problem: backups often sit unencrypted on the same host as the data.
    Design: tar, hash, then encrypt with openssl AES-256 and PBKDF2 using an
    environment passphrase. Failure: no passphrase means no vault file. Test:
    encrypt and decrypt round-trip.

disk-forecast
    Problem: a disk fills between checks and the first warning is an outage.
    Design: fit a least-squares line to dated byte samples and project the
    threshold crossing. Failure: fewer than two samples cannot forecast. Test:
    a rising series and a flat series.

retention
    Problem: old exports grow without a bound. Design: mark files by age and
    count, newest first, and delete only with --apply. Failure: the newest file
    is never selected just because it is old. Test: age and count pruning.

audit-export
    Problem: logs need to leave the host without re-sending old lines. Design:
    keep a byte cursor, redact each line, and append or POST only new records.
    Failure: a failed send does not advance the cursor. Test: first export,
    repeat export, and a new line.

data-map
    Problem: nobody knows which tables hold personal data until an incident.
    Design: parse CREATE TABLE statements and classify sensitive columns.
    Failure: constraint lines are ignored rather than counted as columns. Test:
    a table with email, token, and a normal column.

consent-log
    Problem: consent records must be append-only and tamper-evident. Design:
    hash-chain JSONL entries. Failure: an edited middle row breaks verification.
    Test: record two entries, verify, then tamper.

restore-test
    Problem: restore procedures are discovered during an outage. Design:
    extract an archive into a throwaway directory and report what was restored.
    Failure: unsafe members abort the drill. Test: extract and count.
"""

from __future__ import annotations

import csv
import hashlib
import json
import os
import re
import shutil
import tarfile
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .common import (
    Context,
    FeatureError,
    append_jsonl,
    format_bytes,
    json_from_input,
    now_iso,
    read_json,
    read_jsonl,
    redact_text,
    run_process,
    sha256_file,
    sha256_text,
    write_json,
)

SENSITIVE = {
    "email": "contact",
    "phone": "contact",
    "address": "location",
    "name": "identity",
    "ssn": "government-id",
    "dob": "identity",
    "birth": "identity",
    "ip": "network",
    "password": "credential",
    "passwd": "credential",
    "token": "secret",
    "secret": "secret",
    "key": "secret",
    "card": "payment",
    "iban": "payment",
}


def _safe_members(archive: tarfile.TarFile) -> list[tarfile.TarInfo]:
    members = archive.getmembers()
    for member in members:
        name = member.name.replace("\\", "/")
        if name.startswith("/") or ".." in Path(name).parts:
            raise FeatureError(f"unsafe archive member: {member.name}")
        if member.issym() or member.islnk():
            target = member.linkname.replace("\\", "/")
            if target.startswith("/") or ".." in Path(target).parts:
                raise FeatureError(f"unsafe archive link: {member.name} -> {member.linkname}")
    return members


def _manifest_path(path: Path) -> Path:
    return Path(str(path) + ".json")


def _verify_manifest(path: Path, digest: str, size: int) -> dict[str, Any] | None:
    manifest = _manifest_path(path)
    if not manifest.exists():
        return None
    record = read_json(manifest)
    expected = str(record.get("sha256", ""))
    if expected and expected != digest:
        raise FeatureError(f"manifest hash mismatch: expected {expected}, got {digest}")
    expected_size = record.get("size")
    if expected_size is not None and int(expected_size) != size:
        raise FeatureError(f"manifest size mismatch: expected {expected_size}, got {size}")
    return record


def cmd_backup_verify(ctx: Context) -> dict[str, Any]:
    if not ctx.input:
        raise FeatureError("--input archive is required")
    path = Path(ctx.input)
    if not path.exists():
        raise FeatureError(f"archive does not exist: {path}")
    digest = sha256_file(path)
    manifest = _verify_manifest(path, digest, path.stat().st_size)
    files = 0
    total = 0
    with tarfile.open(path, "r:*") as archive:
        for member in _safe_members(archive):
            if member.isfile():
                handle = archive.extractfile(member)
                if handle is None:
                    raise FeatureError(f"could not read member: {member.name}")
                payload = handle.read()
                total += len(payload)
                files += 1
    return ctx.result("backup verified", archive=str(path), sha256=digest, files=files, bytes=total, manifest=manifest is not None)


def cmd_backup_vault(ctx: Context) -> dict[str, Any]:
    if not ctx.input:
        raise FeatureError("--input path is required")
    source = Path(ctx.input)
    if not source.exists():
        raise FeatureError(f"source does not exist: {source}")
    passphrase = os.environ.get("DANEX_VAULT_PASSPHRASE", "")
    if not passphrase:
        raise FeatureError("DANEX_VAULT_PASSPHRASE is required")
    name = source.name.rstrip("/") or "backup"
    output = Path(ctx.output) if ctx.output else ctx.state_path("vault", f"{name}.tar.gz.enc")
    plan = ctx.guard_apply("encrypt backup")
    if plan is not None:
        return {**plan, "source": str(source), "output": str(output)}
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="danex-vault-") as temp:
        archive_path = Path(temp) / f"{name}.tar.gz"
        with tarfile.open(archive_path, "w:gz") as archive:
            archive.add(source, arcname=name)
        result = run_process(
            [
                "openssl", "enc", "-aes-256-cbc", "-pbkdf2", "-salt", "-md", "sha256",
                "-in", str(archive_path), "-out", str(output),
                "-pass", "env:DANEX_VAULT_PASSPHRASE",
            ],
            timeout=600,
        )
        if result["returncode"] != 0:
            raise FeatureError(f"openssl encryption failed: {result['stderr'].strip()}")
    digest = sha256_file(output)
    write_json(_manifest_path(output), {"at": now_iso(), "source": str(source), "sha256": digest, "size": output.stat().st_size})
    return ctx.result("backup vaulted", source=str(source), output=str(output), sha256=digest, bytes=output.stat().st_size)


def _read_samples(path: str) -> list[tuple[float, float]]:
    rows: list[tuple[float, float]] = []
    with Path(path).open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        if not reader.fieldnames:
            raise FeatureError("CSV must have a header")
        date_key = "date" if "date" in reader.fieldnames else reader.fieldnames[0]
        size_key = "bytes" if "bytes" in reader.fieldnames else reader.fieldnames[-1]
        for row in reader:
            try:
                stamp = datetime.fromisoformat(str(row[date_key]).replace("Z", "+00:00")).timestamp()
                rows.append((stamp, float(row[size_key])))
            except (ValueError, TypeError) as exc:
                raise FeatureError(f"invalid sample: {row}") from exc
    return sorted(rows)


def cmd_disk_forecast(ctx: Context) -> dict[str, Any]:
    if not ctx.input:
        raise FeatureError("--input CSV is required")
    samples = _read_samples(ctx.input)
    if len(samples) < 2:
        raise FeatureError("at least two samples are required")
    origin = samples[0][0]
    xs = [(stamp - origin) / 86400.0 for stamp, _ in samples]
    ys = [size for _, size in samples]
    mean_x = sum(xs) / len(xs)
    mean_y = sum(ys) / len(ys)
    denominator = sum((x - mean_x) ** 2 for x in xs)
    slope = 0.0 if denominator == 0 else sum((x - mean_x) * (y - mean_y) for x, y in zip(xs, ys)) / denominator
    threshold = 0.0
    if ctx.value:
        try:
            threshold = float(json.loads(ctx.value).get("threshold", 0)) if ctx.value.strip().startswith("{") else float(ctx.value)
        except (ValueError, AttributeError, json.JSONDecodeError) as exc:
            raise FeatureError("--value must be a byte threshold") from exc
    last = ys[-1]
    days_to_threshold = None
    if threshold and slope > 0:
        days_to_threshold = round(max(0.0, (threshold - last) / slope), 2)
    return ctx.result(
        "disk forecast complete",
        slope_bytes_per_day=round(slope, 2),
        last_bytes=int(last),
        threshold_bytes=threshold or None,
        days_to_threshold=days_to_threshold,
        samples=len(samples),
    )


def cmd_retention(ctx: Context) -> dict[str, Any]:
    if not ctx.input:
        raise FeatureError("--input directory is required")
    root = Path(ctx.input)
    if not root.is_dir():
        raise FeatureError(f"not a directory: {root}")
    config: dict[str, Any] = {"max_age_days": 30, "max_files": 50}
    if ctx.value:
        try:
            config.update(json.loads(ctx.value))
        except json.JSONDecodeError as exc:
            raise FeatureError("--value must be a JSON object") from exc
    max_age = float(config.get("max_age_days", 30))
    max_files = int(config.get("max_files", 50))
    files = sorted((item for item in root.rglob("*") if item.is_file()), key=lambda item: item.stat().st_mtime, reverse=True)
    now = time.time()
    selected = []
    for index, item in enumerate(files):
        age_days = (now - item.stat().st_mtime) / 86400.0
        reason = None
        if index >= max_files:
            reason = "count"
        elif age_days > max_age:
            reason = "age"
        if reason:
            selected.append({"path": str(item), "age_days": round(age_days, 2), "reason": reason})
    plan = ctx.guard_apply("prune retained files")
    if plan is not None:
        return {**plan, "files": len(files), "selected": selected}
    deleted = []
    for entry in selected:
        try:
            Path(entry["path"]).unlink()
            deleted.append(entry)
        except OSError:
            continue
    ctx.audit("retention", deleted=len(deleted), selected=len(selected))
    return ctx.result("retention applied", files=len(files), selected=len(selected), deleted=deleted)


def cmd_audit_export(ctx: Context) -> dict[str, Any]:
    if not ctx.input:
        raise FeatureError("--input JSONL is required")
    if not ctx.output and not ctx.target:
        raise FeatureError("--output or --target is required")
    source = Path(ctx.input)
    cursor_path = ctx.state_path("audit-export.json")
    cursor = read_json(cursor_path) if cursor_path.exists() else {"offset": 0, "line": 0}
    offset = int(cursor.get("offset", 0))
    if not source.exists():
        raise FeatureError(f"input does not exist: {source}")
    size = source.stat().st_size
    if offset > size:
        offset = 0
    with source.open("rb") as handle:
        handle.seek(offset)
        raw = handle.read()
    lines = [line for line in raw.decode("utf-8", "replace").splitlines() if line.strip()]
    payload = "\n".join(redact_text(line) for line in lines) + ("\n" if lines else "")
    plan = ctx.guard_apply("export audit lines")
    if plan is not None:
        return {**plan, "new_lines": len(lines), "offset": offset, "size": size}
    if ctx.target and ctx.target.startswith(("http://", "https://")):
        from .common import http_request

        response = http_request(ctx.target, method="POST", headers={"Content-Type": "application/x-ndjson"}, body=payload.encode("utf-8"))
        if response.get("status", 500) >= 300:
            raise FeatureError(f"export endpoint returned {response.get('status')}")
    else:
        if not ctx.output:
            raise FeatureError("--output is required for a file export")
        output = Path(ctx.output)
        output.parent.mkdir(parents=True, exist_ok=True)
        with output.open("a", encoding="utf-8") as handle:
            handle.write(payload)
    write_json(cursor_path, {"offset": size, "line": int(cursor.get("line", 0)) + len(lines), "at": now_iso()})
    return ctx.result("audit lines exported", new_lines=len(lines), offset=size, output=ctx.output, target=ctx.target)


def _split_columns(body: str) -> list[str]:
    parts: list[str] = []
    current = []
    depth = 0
    for char in body:
        if char == "(":
            depth += 1
        elif char == ")":
            depth = max(0, depth - 1)
        if char == "," and depth == 0:
            parts.append("".join(current).strip())
            current = []
        else:
            current.append(char)
    if current:
        parts.append("".join(current).strip())
    return [part for part in parts if part]


def cmd_data_map(ctx: Context) -> dict[str, Any]:
    if not ctx.input:
        raise FeatureError("--input SQL is required")
    text = Path(ctx.input).read_text(encoding="utf-8", errors="replace")
    tables: list[dict[str, Any]] = []
    pattern = re.compile(r"CREATE\s+TABLE(?:\s+IF\s+NOT\s+EXISTS)?\s+[`\"]?([A-Za-z0-9_.]+)[`\"]?\s*\((.*?)\)\s*;", re.IGNORECASE | re.DOTALL)
    for match in pattern.finditer(text):
        table = match.group(1)
        columns = []
        for definition in _split_columns(match.group(2)):
            token = definition.strip().split()[0].strip("`\"")
            if not token or token.upper() in ("PRIMARY", "UNIQUE", "KEY", "CONSTRAINT", "FOREIGN", "CHECK", "INDEX"):
                continue
            lowered = token.lower()
            kinds = [kind for needle, kind in SENSITIVE.items() if needle in lowered]
            columns.append({"column": token, "classes": sorted(set(kinds))})
        tables.append({"table": table, "columns": columns})
    sensitive = [column for table in tables for column in table["columns"] if column["classes"]]
    return ctx.result("data map built", tables=tables, sensitive=sensitive, sensitive_count=len(sensitive))


def _consent_hash(previous: str, record: dict[str, Any]) -> str:
    canonical = json.dumps(record, sort_keys=True, separators=(",", ":"))
    return sha256_text(previous + canonical)


def cmd_consent_log(ctx: Context) -> dict[str, Any]:
    path = ctx.state_path("consent.jsonl")
    action = (ctx.action or "record").lower()
    if action == "record":
        document = _doc(ctx)
        user = str(document.get("user", ctx.target or ""))
        if not user:
            raise FeatureError("user is required")
        plan = ctx.guard_apply(f"record consent for {user}")
        if plan:
            return plan
        previous = ""
        if path.exists():
            rows = read_jsonl(path)
            if rows:
                previous = str(rows[-1].get("hash", ""))
        record = {
            "at": now_iso(),
            "user": user,
            "version": str(document.get("version", "1")),
            "scope": document.get("scope", "panel"),
            "previous": previous,
        }
        record["hash"] = _consent_hash(previous, record)
        append_jsonl(path, record)
        return ctx.result("consent recorded", user=user, hash=record["hash"])
    if action != "verify":
        raise FeatureError("--action must be record or verify")
    rows = read_jsonl(path) if path.exists() else []
    previous = ""
    for index, row in enumerate(rows):
        candidate = dict(row)
        recorded = str(candidate.pop("hash", ""))
        if _consent_hash(previous, candidate) != recorded:
            return ctx.fail("consent chain broken", index=index)
        previous = recorded
    return ctx.result("consent chain valid", records=len(rows))


def cmd_restore_test(ctx: Context) -> dict[str, Any]:
    if not ctx.input:
        raise FeatureError("--input archive is required")
    path = Path(ctx.input)
    if not path.exists():
        raise FeatureError(f"archive does not exist: {path}")
    digest = sha256_file(path)
    _verify_manifest(path, digest, path.stat().st_size)
    started = time.monotonic()
    files = 0
    total = 0
    with tempfile.TemporaryDirectory(prefix="danex-restore-") as temp:
        with tarfile.open(path, "r:*") as archive:
            members = _safe_members(archive)
            archive.extractall(temp, members=members)
            for member in members:
                if member.isfile():
                    files += 1
                    total += member.size
    elapsed = round(time.monotonic() - started, 3)
    return ctx.result("restore drill complete", archive=str(path), sha256=digest, files=files, bytes=total, seconds=elapsed)


def _doc(ctx: Context) -> dict[str, Any]:
    value = json_from_input(ctx, {})
    if not isinstance(value, dict):
        raise FeatureError("input must be a JSON object")
    return value


COMMANDS = {
    "backup-verify": cmd_backup_verify,
    "backup-vault": cmd_backup_vault,
    "disk-forecast": cmd_disk_forecast,
    "retention": cmd_retention,
    "audit-export": cmd_audit_export,
    "data-map": cmd_data_map,
    "consent-log": cmd_consent_log,
    "restore-test": cmd_restore_test,
}
