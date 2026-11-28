#!/usr/bin/env python3
import json
import os
import subprocess
import sys
import tarfile
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from feature_pack import data
from feature_pack.common import Context, sha256_file


def check(name, condition, detail=None):
    if not condition:
        raise SystemExit(f"FAIL {name}: {detail}")
    print(f"PASS {name}")


with tempfile.TemporaryDirectory(prefix="danex-data-") as temp:
    root = Path(temp)

    source = root / "source"
    source.mkdir()
    (source / "one.txt").write_text("one\n")
    (source / "two.txt").write_text("two\n")
    archive_path = root / "backup.tar.gz"
    with tarfile.open(archive_path, "w:gz") as archive:
        archive.add(source, arcname="source")
    digest = sha256_file(archive_path)
    (root / "backup.tar.gz.json").write_text(json.dumps({"sha256": digest, "size": archive_path.stat().st_size}))
    verified = data.cmd_backup_verify(Context("backup-verify", root / "state", input=str(archive_path)))
    check("backup-verify", verified["files"] == 2 and verified["manifest"] is True)
    (root / "backup.tar.gz.json").write_text(json.dumps({"sha256": "0" * 64, "size": archive_path.stat().st_size}))
    try:
        data.cmd_backup_verify(Context("backup-verify", root / "state", input=str(archive_path)))
        check("backup-verify mismatch", False)
    except Exception as exc:
        check("backup-verify mismatch", "mismatch" in str(exc))

    unsafe = root / "unsafe.tar.gz"
    with tarfile.open(unsafe, "w:gz") as archive:
        info = tarfile.TarInfo("../evil.txt")
        payload = b"evil"
        info.size = len(payload)
        import io
        archive.addfile(info, io.BytesIO(payload))
    try:
        data.cmd_backup_verify(Context("backup-verify", root / "state", input=str(unsafe)))
        check("backup-verify traversal", False)
    except Exception as exc:
        check("backup-verify traversal", "unsafe" in str(exc))

    os.environ["DANEX_VAULT_PASSPHRASE"] = "test-passphrase"
    vaulted = data.cmd_backup_vault(Context("backup-vault", root / "state", input=str(source), output=str(root / "vault.enc"), apply=True))
    check("backup-vault", Path(vaulted["output"]).exists())
    decrypted = root / "vault.tar.gz"
    subprocess.run(["openssl", "enc", "-d", "-aes-256-cbc", "-pbkdf2", "-md", "sha256", "-in", str(vaulted["output"]), "-out", str(decrypted), "-pass", "env:DANEX_VAULT_PASSPHRASE"], check=True, capture_output=True, env=os.environ)
    with tarfile.open(decrypted, "r:*") as archive:
        check("backup-vault roundtrip", "source/one.txt" in archive.getnames())

    (root / "disk.csv").write_text("date,bytes\n2026-01-01,1000\n2026-01-02,2000\n2026-01-03,3000\n")
    forecast = data.cmd_disk_forecast(Context("disk-forecast", root / "state", input=str(root / "disk.csv"), value="4000"))
    check("disk-forecast", forecast["slope_bytes_per_day"] == 1000 and forecast["days_to_threshold"] == 1.0)

    retain = root / "retain"
    retain.mkdir()
    (retain / "new.txt").write_text("new")
    (retain / "old.txt").write_text("old")
    old_time = time.time() - 10 * 86400
    os.utime(retain / "old.txt", (old_time, old_time))
    plan = data.cmd_retention(Context("retention", root / "state", input=str(retain), value='{"max_age_days": 5, "max_files": 10}'))
    check("retention plan", plan["selected"][0]["reason"] == "age")
    applied = data.cmd_retention(Context("retention", root / "state", input=str(retain), value='{"max_age_days": 5, "max_files": 10}', apply=True))
    check("retention applied", applied["deleted"] and not (retain / "old.txt").exists())

    audit = root / "audit.jsonl"
    audit.write_text('{"token": "secret-value", "event": "one"}\n')
    output = root / "export.jsonl"
    exported = data.cmd_audit_export(Context("audit-export", root / "state", input=str(audit), output=str(output), apply=True))
    check("audit-export first", exported["new_lines"] == 1 and "secret-value" not in output.read_text())
    again = data.cmd_audit_export(Context("audit-export", root / "state", input=str(audit), output=str(output), apply=True))
    check("audit-export repeat", again["new_lines"] == 0)
    with audit.open("a") as handle:
        handle.write('{"event": "two"}\n')
    third = data.cmd_audit_export(Context("audit-export", root / "state", input=str(audit), output=str(output), apply=True))
    check("audit-export new line", third["new_lines"] == 1)

    (root / "schema.sql").write_text("CREATE TABLE users (id INT, email TEXT, token TEXT, note TEXT);\n")
    mapped = data.cmd_data_map(Context("data-map", root / "state", input=str(root / "schema.sql")))
    classes = {item["column"]: item["classes"] for item in mapped["tables"][0]["columns"]}
    check("data-map", classes["email"] == ["contact"] and classes["token"] == ["secret"] and classes["note"] == [])

    (root / "consent.json").write_text(json.dumps({"user": "alice", "version": "2"}))
    plan = data.cmd_consent_log(Context("consent-log", root / "state", action="record", input=str(root / "consent.json")))
    check("consent-log plan", plan["ok"] is True and plan["dry_run"] is True and not (root / "state" / "consent.jsonl").exists())
    data.cmd_consent_log(Context("consent-log", root / "state", action="record", input=str(root / "consent.json"), apply=True))
    (root / "consent.json").write_text(json.dumps({"user": "alice", "version": "3"}))
    data.cmd_consent_log(Context("consent-log", root / "state", action="record", input=str(root / "consent.json"), apply=True))
    valid = data.cmd_consent_log(Context("consent-log", root / "state", action="verify"))
    check("consent-log valid", valid["ok"] is True and valid["records"] == 2)
    consent_path = root / "state" / "consent.jsonl"
    rows = [json.loads(line) for line in consent_path.read_text().splitlines()]
    rows[0]["user"] = "mallory"
    consent_path.write_text("".join(json.dumps(row) + "\n" for row in rows))
    tampered = data.cmd_consent_log(Context("consent-log", root / "state", action="verify"))
    check("consent-log tamper", tampered["ok"] is False)

    (root / "backup.tar.gz.json").write_text(json.dumps({"sha256": digest, "size": archive_path.stat().st_size}))
    restored = data.cmd_restore_test(Context("restore-test", root / "state", input=str(archive_path)))
    check("restore-test", restored["files"] == 2)

print("ALL FEATURE PACK DATA TESTS PASSED")
