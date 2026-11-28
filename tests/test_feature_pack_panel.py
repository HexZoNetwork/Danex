#!/usr/bin/env python3
"""Regression checks for the Danex panel feature commands.

Run directly: python3 tests/test_feature_pack_panel.py
"""

from __future__ import annotations

import json
import os
import sys
import tempfile
import time
import zipfile
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.feature_pack import panel  # noqa: E402
from scripts.feature_pack.common import Context, FeatureError, sha256_file, sha256_text  # noqa: E402

PASS_COUNT = 0


def check(name: str, condition: bool) -> None:
    global PASS_COUNT
    if not condition:
        raise AssertionError(name)
    PASS_COUNT += 1
    print(f"PASS {name}")


def ctx(feature: str, state: Path, **kwargs) -> Context:
    return Context(feature=feature, state_dir=Path(state), **kwargs)


def write_json_file(path: Path, data) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


def expect_error(name: str, func) -> None:
    try:
        func()
    except FeatureError:
        check(name, True)
        return
    raise AssertionError(f"{name}: expected FeatureError")


def test_tenant_portal(base: Path) -> None:
    state = base / "tenant-state"
    payload = {
        "tenant": {"id": "t-1", "name": "<script>alert(1)</script>"},
        "servers": [
            {"name": "<img src=x onerror=alert(1)>", "uuid": "uuid-1", "status": "running"},
        ],
        "usage": {"cpu": 50, "memory": 512},
        "limits": {"cpu": 100, "memory": 1024},
        "appeals": [
            {"id": 7, "subject": "<b>ban appeal</b>", "status": "open", "opened_at": "2026-11-01"},
        ],
    }
    source = write_json_file(base / "tenant.json", payload)
    output = base / "tenant.html"
    plan = panel.cmd_tenant_portal(ctx("tenant-portal", state, input=str(source), output=str(output)))
    check("tenant-portal plans by default", plan["ok"] is True and plan["dry_run"] is True and not output.exists())
    result = panel.cmd_tenant_portal(ctx("tenant-portal", state, input=str(source), output=str(output), apply=True))
    check("tenant-portal returns ok", result["ok"] is True)
    check("tenant-portal writes output", output.is_file())
    page = output.read_text(encoding="utf-8")
    check("tenant-portal is self-contained", "<style>" in page and "http://" not in page and "https://" not in page)
    check("tenant-portal escapes tenant name", "&lt;script&gt;alert(1)&lt;/script&gt;" in page)
    check("tenant-portal leaves no raw script", "<script>alert(1)</script>" not in page)
    check("tenant-portal escapes server name", "&lt;img src=x onerror=alert(1)&gt;" in page)
    check("tenant-portal escapes appeal", "&lt;b&gt;ban appeal&lt;/b&gt;" in page)
    check("tenant-portal computes percent", "50.0%" in page)
    check("tenant-portal counts servers", result["servers"] == 1 and result["appeals"] == 1)

    expect_error(
        "tenant-portal requires input",
        lambda: panel.cmd_tenant_portal(ctx("tenant-portal", state)),
    )
    not_object = write_json_file(base / "tenant-array.json", [])
    expect_error(
        "tenant-portal rejects non-object input",
        lambda: panel.cmd_tenant_portal(ctx("tenant-portal", state, input=str(not_object))),
    )
    bad_servers = write_json_file(base / "tenant-bad.json", {"tenant": "x", "servers": "nope"})
    expect_error(
        "tenant-portal rejects bad servers",
        lambda: panel.cmd_tenant_portal(ctx("tenant-portal", state, input=str(bad_servers))),
    )


def test_plan_builder(base: Path) -> None:
    state = base / "plan-state"
    valid = write_json_file(
        base / "plan.json",
        {"name": "starter", "cpu": 200, "memory": 1024, "disk": 10240, "ports": 2, "backups": 3},
    )
    result = panel.cmd_plan_builder(ctx("plan-builder", state, input=str(valid)))
    check("plan-builder returns ok", result["ok"] is True)
    check(
        "plan-builder normalizes limits",
        result["plan"] == {"name": "starter", "cpu": 200, "memory": 1024, "disk": 10240, "ports": 2, "backups": 3},
    )
    check("plan-builder has no warnings for a clean plan", result["warnings"] == [])

    aliased = write_json_file(
        base / "plan-alias.json",
        {
            "plan": {
                "name": "aliased",
                "cpu_limit": "100",
                "ram": "2048",
                "storage": 5120,
                "allocations": 1,
                "backup_limit": 2,
            }
        },
    )
    result = panel.cmd_plan_builder(ctx("plan-builder", state, input=str(aliased)))
    check("plan-builder accepts aliases", result["ok"] and result["plan"]["memory"] == 2048)
    check("plan-builder normalizes numeric strings", result["plan"]["cpu"] == 100 and result["plan"]["ports"] == 1)

    warnings_plan = write_json_file(
        base / "plan-warn.json",
        {"cpu": 150, "memory": 1000, "disk": 512, "ports": 0, "backups": 0},
    )
    result = panel.cmd_plan_builder(ctx("plan-builder", state, input=str(warnings_plan)))
    check("plan-builder accepts soft warnings", result["ok"] is True)
    check("plan-builder warns fractional cpu", any("multiple of 100" in item for item in result["warnings"]))
    check("plan-builder warns memory alignment", any("multiple of 128" in item for item in result["warnings"]))
    check("plan-builder warns disk smaller than memory", any("smaller than memory" in item for item in result["warnings"]))
    check("plan-builder warns zero ports", any("ports is 0" in item for item in result["warnings"]))

    invalid = write_json_file(
        base / "plan-bad.json",
        {"cpu": 0, "memory": -5, "disk": "lots", "ports": -1, "backups": "many"},
    )
    result = panel.cmd_plan_builder(ctx("plan-builder", state, input=str(invalid)))
    check("plan-builder rejects bad values", result["ok"] is False and result["errors"])
    check("plan-builder reports all bad fields", len(result["errors"]) >= 4)

    expect_error(
        "plan-builder requires input",
        lambda: panel.cmd_plan_builder(ctx("plan-builder", state)),
    )
    not_object = write_json_file(base / "plan-array.json", [])
    expect_error(
        "plan-builder rejects non-object input",
        lambda: panel.cmd_plan_builder(ctx("plan-builder", state, input=str(not_object))),
    )


def test_trial_keys(base: Path) -> None:
    state = base / "trial-state"
    secret = "panel-test-secret-0123456789abcdef"
    previous = os.environ.get("DANEX_TRIAL_SECRET")
    os.environ["DANEX_TRIAL_SECRET"] = secret
    try:
        plan = panel.cmd_trial_keys(
            ctx("trial-keys", state, target="srv-1", value="user-1", expires="2h")
        )
        check("trial-keys plans by default", plan["ok"] is True and plan.get("applied") is False)
        check("trial-keys plan is a dry run", plan.get("dry_run") is True)
        check("trial-keys plan writes no ledger", not (state / "trial_keys.jsonl").exists())

        issued = panel.cmd_trial_keys(
            ctx("trial-keys", state, apply=True, target="srv-1", value="user-1", expires="2h")
        )
        check("trial-keys issues a token", issued["ok"] is True and issued["token"].startswith("dnt1."))
        ledger_text = (state / "trial_keys.jsonl").read_text(encoding="utf-8")
        check("trial-keys stores only the hash", issued["token"] not in ledger_text)
        check("trial-keys ledger contains the hash", issued["token_hash"] in ledger_text)
        check("trial-keys hash matches token", issued["token_hash"] == sha256_text(issued["token"]))
        check("trial-keys records metadata", issued["server"] == "srv-1" and issued["user"] == "user-1")

        verified = panel.cmd_trial_keys(
            ctx("trial-keys", state, action="verify", value=issued["token"])
        )
        check("trial-keys verifies a valid token", verified["ok"] is True)
        check("trial-keys returns metadata", verified["server"] == "srv-1" and verified["user"] == "user-1")
        check("trial-keys reports remaining time", verified["seconds_remaining"] > 0)

        tampered = issued["token"][:-1] + ("0" if issued["token"][-1] != "0" else "1")
        rejected = panel.cmd_trial_keys(ctx("trial-keys", state, action="verify", value=tampered))
        check("trial-keys rejects tampering", rejected["ok"] is False and "signature" in rejected["message"])

        garbage = panel.cmd_trial_keys(ctx("trial-keys", state, action="verify", value="not-a-token"))
        check("trial-keys rejects malformed tokens", garbage["ok"] is False)

        other_state = panel.cmd_trial_keys(
            ctx("trial-keys", base / "trial-other", action="verify", value=issued["token"])
        )
        check("trial-keys rejects unregistered tokens", other_state["ok"] is False and "not registered" in other_state["message"])

        short = panel.cmd_trial_keys(
            ctx("trial-keys", base / "trial-expiry", apply=True, target="srv-x", value="user-x", expires="1s")
        )
        with mock.patch.object(panel.time, "time", return_value=time.time() + 10):
            expired = panel.cmd_trial_keys(
                ctx("trial-keys", base / "trial-expiry", action="verify", value=short["token"])
            )
        check("trial-keys rejects expired tokens", expired["ok"] is False and "expired" in expired["message"])

        expect_error(
            "trial-keys requires a user",
            lambda: panel.cmd_trial_keys(ctx("trial-keys", state, apply=True, target="srv-2")),
        )
        expect_error(
            "trial-keys rejects unknown actions",
            lambda: panel.cmd_trial_keys(ctx("trial-keys", state, action="revoke")),
        )
        expect_error(
            "trial-keys verify requires a token",
            lambda: panel.cmd_trial_keys(ctx("trial-keys", state, action="verify")),
        )
    finally:
        if previous is None:
            os.environ.pop("DANEX_TRIAL_SECRET", None)
        else:
            os.environ["DANEX_TRIAL_SECRET"] = previous


def test_server_transfer(base: Path) -> None:
    state = base / "transfer-state"
    source = write_json_file(
        base / "transfer.json",
        {
            "server": "uuid-1",
            "from": "alice",
            "to": "bob",
            "approvals": ["admin-a", {"by": "admin-b"}],
            "reason": "sale",
        },
    )
    plan = panel.cmd_server_transfer(ctx("server-transfer", state, input=str(source)))
    check("server-transfer plans by default", plan["ok"] is True and plan.get("applied") is False)
    check("server-transfer plan names the owner", plan.get("would_update_owner") == "bob")
    check("server-transfer plan writes no state", not (state / "transfers.json").exists())

    applied = panel.cmd_server_transfer(ctx("server-transfer", state, apply=True, input=str(source)))
    check("server-transfer applies", applied["ok"] is True and applied["status"] == "completed")
    check("server-transfer keeps both approvals", applied["approvals"] == ["admin-a", "admin-b"])
    store = json.loads((state / "transfers.json").read_text(encoding="utf-8"))
    check("server-transfer records owner", store["owners"]["uuid-1"] == "bob")
    check("server-transfer records history", len(store["transfers"]) == 1)
    check("server-transfer records id", store["transfers"][0]["id"] == applied["transfer_id"])
    check("server-transfer audits", "server-transfer.apply" in (state / "audit.jsonl").read_text(encoding="utf-8"))

    one_approval = write_json_file(
        base / "transfer-one.json",
        {"server": "uuid-2", "from": "alice", "to": "bob", "approvals": ["admin-a"]},
    )
    result = panel.cmd_server_transfer(ctx("server-transfer", state, input=str(one_approval)))
    check("server-transfer requires two approvals", result["ok"] is False)

    duplicate = write_json_file(
        base / "transfer-dup.json",
        {"server": "uuid-2", "from": "alice", "to": "bob", "approvals": ["admin-a", "admin-a"]},
    )
    result = panel.cmd_server_transfer(ctx("server-transfer", state, input=str(duplicate)))
    check("server-transfer rejects duplicate approvals", result["ok"] is False)

    same_owner = write_json_file(
        base / "transfer-same.json",
        {"server": "uuid-2", "from": "alice", "to": "alice", "approvals": ["admin-a", "admin-b"]},
    )
    result = panel.cmd_server_transfer(ctx("server-transfer", state, input=str(same_owner)))
    check("server-transfer rejects self transfer", result["ok"] is False)

    recipient = write_json_file(
        base / "transfer-recipient.json",
        {"server": "uuid-2", "from": "alice", "to": "bob", "approvals": ["admin-a", "bob"]},
    )
    result = panel.cmd_server_transfer(ctx("server-transfer", state, input=str(recipient)))
    check("server-transfer rejects recipient approval", result["ok"] is False)

    stale = write_json_file(
        base / "transfer-stale.json",
        {"server": "uuid-1", "from": "carol", "to": "dave", "approvals": ["admin-a", "admin-b"]},
    )
    result = panel.cmd_server_transfer(ctx("server-transfer", state, apply=True, input=str(stale)))
    check("server-transfer rejects stale owner", result["ok"] is False and "current owner mismatch" in result["message"])

    expect_error(
        "server-transfer requires input",
        lambda: panel.cmd_server_transfer(ctx("server-transfer", state)),
    )


def test_ownership_dispute(base: Path) -> None:
    state = base / "dispute-state"
    evidence = base / "receipt.txt"
    evidence.write_text("ownership receipt", encoding="utf-8")
    missing = base / "missing-receipt.txt"
    open_source = write_json_file(
        base / "dispute-open.json",
        {
            "server": "uuid-9",
            "claimant": "alice",
            "opened_by": "admin",
            "reason": "purchase receipt",
            "evidence": [str(evidence), {"path": str(missing), "note": "lost"}],
        },
    )
    plan = panel.cmd_ownership_dispute(
        ctx("ownership-dispute", state, action="open", input=str(open_source))
    )
    check("ownership-dispute plans by default", plan["ok"] is True and plan.get("applied") is False)
    after_plan = panel.cmd_ownership_dispute(ctx("ownership-dispute", state, action="list"))
    check("ownership-dispute plan stores nothing", after_plan["count"] == 0)
    check("ownership-dispute plan writes no database", not (state / "disputes.db").exists())

    opened = panel.cmd_ownership_dispute(
        ctx("ownership-dispute", state, action="open", apply=True, input=str(open_source))
    )
    check("ownership-dispute opens", opened["ok"] is True and opened["dispute_id"] == 1)
    check("ownership-dispute hashes evidence", opened["evidence"][0]["sha256"] == sha256_file(evidence))
    check("ownership-dispute flags missing evidence", opened["missing_evidence"] == [str(missing)])

    duplicate = panel.cmd_ownership_dispute(
        ctx("ownership-dispute", state, action="open", apply=True, input=str(open_source))
    )
    check("ownership-dispute rejects duplicates", duplicate["ok"] is False)

    listed = panel.cmd_ownership_dispute(ctx("ownership-dispute", state, action="list"))
    check("ownership-dispute lists rows", listed["count"] == 1)
    check("ownership-dispute keeps evidence", listed["disputes"][0]["evidence"][0]["path"] == str(evidence))
    check("ownership-dispute starts open", listed["disputes"][0]["status"] == "open")

    decide_source = write_json_file(
        base / "dispute-decide.json",
        {"id": opened["dispute_id"], "decision": "claimant", "reason": "receipt matches account"},
    )
    decide_plan = panel.cmd_ownership_dispute(
        ctx("ownership-dispute", state, action="decide", input=str(decide_source))
    )
    check("ownership-dispute decides in plan mode", decide_plan["ok"] is True and decide_plan.get("applied") is False)
    still_open = panel.cmd_ownership_dispute(ctx("ownership-dispute", state, action="list"))
    check("ownership-dispute plan leaves status open", still_open["disputes"][0]["status"] == "open")

    decided = panel.cmd_ownership_dispute(
        ctx("ownership-dispute", state, action="decide", apply=True, input=str(decide_source))
    )
    check("ownership-dispute applies decision", decided["ok"] is True and decided["decision"] == "claimant")
    final = panel.cmd_ownership_dispute(ctx("ownership-dispute", state, action="list"))
    check("ownership-dispute stores decision", final["disputes"][0]["status"] == "decided")
    check("ownership-dispute stores reason", final["disputes"][0]["reason"] == "receipt matches account")

    again = panel.cmd_ownership_dispute(
        ctx("ownership-dispute", state, action="decide", apply=True, input=str(decide_source))
    )
    check("ownership-dispute rejects double decision", again["ok"] is False)

    no_reason = write_json_file(base / "dispute-noreason.json", {"id": 1, "decision": "owner"})
    result = panel.cmd_ownership_dispute(
        ctx("ownership-dispute", state, action="decide", input=str(no_reason))
    )
    check("ownership-dispute requires reason", result["ok"] is False)

    no_evidence = write_json_file(
        base / "dispute-noevidence.json",
        {"server": "uuid-10", "claimant": "bob", "evidence": []},
    )
    result = panel.cmd_ownership_dispute(
        ctx("ownership-dispute", state, action="open", input=str(no_evidence))
    )
    check("ownership-dispute requires evidence", result["ok"] is False)

    missing_server = write_json_file(
        base / "dispute-noserver.json",
        {"claimant": "bob", "evidence": [str(evidence)]},
    )
    result = panel.cmd_ownership_dispute(
        ctx("ownership-dispute", state, action="open", input=str(missing_server))
    )
    check("ownership-dispute requires server", result["ok"] is False)

    unknown = write_json_file(
        base / "dispute-unknown.json",
        {"id": 999, "decision": "claimant", "reason": "no such row"},
    )
    result = panel.cmd_ownership_dispute(
        ctx("ownership-dispute", state, action="decide", input=str(unknown))
    )
    check("ownership-dispute rejects unknown id", result["ok"] is False)

    filtered = panel.cmd_ownership_dispute(
        ctx("ownership-dispute", state, action="list", target="other-server")
    )
    check("ownership-dispute filters by server", filtered["count"] == 0)

    expect_error(
        "ownership-dispute rejects unknown actions",
        lambda: panel.cmd_ownership_dispute(ctx("ownership-dispute", state, action="erase")),
    )


def test_subuser_guard(base: Path) -> None:
    state = base / "subuser-state"
    dangerous = write_json_file(
        base / "subuser-danger.json",
        {
            "user": "sub-1",
            "permissions": {
                "control.console": True,
                "control.start": True,
                "control.stop": True,
                "control.restart": True,
                "control.kill": True,
                "file.write": True,
                "database.view_password": True,
            },
        },
    )
    result = panel.cmd_subuser_guard(ctx("subuser-guard", state, input=str(dangerous)))
    check("subuser-guard flags dangerous combo", result["ok"] is True and result["risky"] is True)
    check(
        "subuser-guard names full+file+database",
        any(item["id"] == "full-file-database" for item in result["findings"]),
    )

    wildcard = write_json_file(base / "subuser-wildcard.json", {"permissions": ["*"]})
    result = panel.cmd_subuser_guard(ctx("subuser-guard", state, input=str(wildcard)))
    check("subuser-guard flags wildcard", result["risky"] is True)
    check("subuser-guard reports wildcard finding", any(item["id"] == "wildcard" for item in result["findings"]))

    database_file = write_json_file(
        base / "subuser-db-file.json",
        {"permissions": {"database.view_password": True, "file.update": True}},
    )
    result = panel.cmd_subuser_guard(ctx("subuser-guard", state, input=str(database_file)))
    check("subuser-guard flags database plus file write", result["risky"] is True)
    check(
        "subuser-guard names database+file",
        any(item["id"] == "database-file" for item in result["findings"]),
    )

    safe = write_json_file(
        base / "subuser-safe.json",
        {"permissions": {"control.start": True, "file.read": True}},
    )
    result = panel.cmd_subuser_guard(ctx("subuser-guard", state, input=str(safe)))
    check("subuser-guard allows read-only", result["ok"] is True and result["risky"] is False)
    check("subuser-guard has no findings for safe", result["findings"] == [])

    bad = write_json_file(base / "subuser-bad.json", {"permissions": "control.full"})
    expect_error(
        "subuser-guard rejects non-map permissions",
        lambda: panel.cmd_subuser_guard(ctx("subuser-guard", state, input=str(bad))),
    )
    expect_error(
        "subuser-guard requires input",
        lambda: panel.cmd_subuser_guard(ctx("subuser-guard", state)),
    )


def test_status_page(base: Path) -> None:
    state = base / "status-state"
    source = write_json_file(
        base / "status.json",
        {
            "title": "<script>alert(2)</script>",
            "checks": [
                {
                    "name": "panel",
                    "status": "up",
                    "latency_ms": 12,
                    "timestamp": "2026-01-01T00:00:00+00:00",
                    "detail": "<b>ok</b>",
                },
                {"name": "node", "status": "down", "latency_ms": 50},
                {"name": "database", "status": "warn", "latency_ms": 8},
            ],
        },
    )
    output = base / "status.html"
    plan = panel.cmd_status_page(ctx("status-page", state, input=str(source), output=str(output)))
    check("status-page plans by default", plan["ok"] is True and plan["dry_run"] is True and not output.exists())
    result = panel.cmd_status_page(ctx("status-page", state, input=str(source), output=str(output), apply=True))
    check("status-page returns ok", result["ok"] is True)
    check("status-page picks worst status", result["overall"] == "down")
    check("status-page writes output", output.is_file())
    page = output.read_text(encoding="utf-8")
    check("status-page is self-contained", "<style>" in page and "http://" not in page and "https://" not in page)
    check("status-page escapes title", "&lt;script&gt;alert(2)&lt;/script&gt;" in page)
    check("status-page leaves no raw script", "<script>alert(2)</script>" not in page)
    check("status-page renders latency", ">12<" in page)
    check("status-page renders timestamp", "2026-01-01T00:00:00+00:00" in page)
    check("status-page escapes detail", "&lt;b&gt;ok&lt;/b&gt;" in page)
    check("status-page counts statuses", result["counts"] == {"operational": 1, "degraded": 1, "unknown": 0, "down": 1})

    healthy = write_json_file(
        base / "status-ok.json",
        {"title": "All good", "checks": [{"name": "panel", "status": "operational"}]},
    )
    result = panel.cmd_status_page(ctx("status-page", state, input=str(healthy), apply=True))
    check("status-page handles healthy checks", result["ok"] is True and result["overall"] == "operational")

    empty = write_json_file(base / "status-empty.json", {"checks": []})
    result = panel.cmd_status_page(ctx("status-page", state, input=str(empty)))
    check("status-page rejects empty checks", result["ok"] is False)

    invalid = write_json_file(
        base / "status-invalid.json",
        {"checks": [{"name": "panel", "status": "exploded"}]},
    )
    result = panel.cmd_status_page(ctx("status-page", state, input=str(invalid)))
    check("status-page rejects unknown status", result["ok"] is False)

    bad_check = write_json_file(base / "status-bad.json", {"checks": ["panel"]})
    expect_error(
        "status-page rejects non-object checks",
        lambda: panel.cmd_status_page(ctx("status-page", state, input=str(bad_check))),
    )
    expect_error(
        "status-page requires input",
        lambda: panel.cmd_status_page(ctx("status-page", state)),
    )


def test_extension_pack(base: Path) -> None:
    state = base / "extension-state"
    extension = base / "extension"
    (extension / "src").mkdir(parents=True)
    manifest = {
        "id": "danex.demo",
        "name": "Demo Extension",
        "version": "1.2.3",
        "author": {"name": "Danex"},
        "pterodactyl": {"min": "2.0.0"},
        "files": ["src/index.php"],
    }
    write_json_file(extension / "pterodactyl-extension.json", manifest)
    (extension / "src" / "index.php").write_text("<?php echo 'hi';", encoding="utf-8")

    package = base / "demo.pteroext"
    plan = panel.cmd_extension_pack(
        ctx("extension-pack", state, input=str(extension), output=str(package))
    )
    check("extension-pack plans by default", plan["ok"] is True and plan["dry_run"] is True and not package.exists())
    result = panel.cmd_extension_pack(
        ctx("extension-pack", state, apply=True, input=str(extension), output=str(package))
    )
    check("extension-pack returns ok", result["ok"] is True)
    check("extension-pack writes package", package.is_file())
    check("extension-pack reports file count", result["files"] == 1)
    check("extension-pack hashes package", result["sha256"] == sha256_file(package))
    with zipfile.ZipFile(package) as bundle:
        names = set(bundle.namelist())
        check("extension-pack includes manifest", "pterodactyl-extension.json" in names)
        check("extension-pack includes files", "src/index.php" in names)
        check("extension-pack includes package manifest", "package-manifest.json" in names)
        check("extension-pack preserves content", bundle.read("src/index.php") == b"<?php echo 'hi';")
        packaged = json.loads(bundle.read("pterodactyl-extension.json"))
        check("extension-pack preserves manifest", packaged["version"] == "1.2.3")

    auto = base / "extension-auto"
    (auto / "assets").mkdir(parents=True)
    write_json_file(
        auto / "pterodactyl-extension.json",
        {"id": "danex.auto", "name": "Auto", "version": "2.0.0", "panel": ">=2.0.0-beta.3"},
    )
    (auto / "index.php").write_text("<?php", encoding="utf-8")
    (auto / "assets" / "style.css").write_text("body{}", encoding="utf-8")
    result = panel.cmd_extension_pack(
        ctx("extension-pack", state, apply=True, input=str(auto), output=str(base / "auto-package"))
    )
    check("extension-pack auto-collects files", result["ok"] is True and result["files"] == 2)
    check("extension-pack adds extension suffix", result["output"].endswith(".pteroext"))
    with zipfile.ZipFile(result["output"]) as bundle:
        names = set(bundle.namelist())
        check("extension-pack auto includes nested file", "assets/style.css" in names)

    missing_version = base / "extension-missing-version"
    missing_version.mkdir()
    write_json_file(
        missing_version / "pterodactyl-extension.json",
        {"id": "danex.bad", "name": "Bad", "author": "Danex"},
    )
    (missing_version / "index.php").write_text("<?php", encoding="utf-8")
    result = panel.cmd_extension_pack(
        ctx("extension-pack", state, apply=True, input=str(missing_version), output=str(base / "bad.pteroext"))
    )
    check("extension-pack rejects missing keys", result["ok"] is False)

    missing_name = base / "extension-missing-name"
    missing_name.mkdir()
    write_json_file(
        missing_name / "pterodactyl-extension.json",
        {"id": "danex.noname", "version": "1.0.0", "author": "Danex"},
    )
    (missing_name / "index.php").write_text("<?php", encoding="utf-8")
    result = panel.cmd_extension_pack(
        ctx("extension-pack", state, apply=True, input=str(missing_name), output=str(base / "noname.pteroext"))
    )
    check("extension-pack rejects missing name", result["ok"] is False)

    no_manifest = base / "extension-no-manifest"
    no_manifest.mkdir()
    result = panel.cmd_extension_pack(
        ctx("extension-pack", state, apply=True, input=str(no_manifest), output=str(base / "none.pteroext"))
    )
    check("extension-pack rejects missing manifest", result["ok"] is False)

    bad_id = base / "extension-bad-id"
    bad_id.mkdir()
    write_json_file(
        bad_id / "pterodactyl-extension.json",
        {"id": "Bad ID!", "name": "Bad", "version": "1.0.0", "author": "Danex"},
    )
    (bad_id / "index.php").write_text("<?php", encoding="utf-8")
    result = panel.cmd_extension_pack(
        ctx("extension-pack", state, apply=True, input=str(bad_id), output=str(base / "bad-id.pteroext"))
    )
    check("extension-pack rejects bad id", result["ok"] is False)

    traversal = base / "extension-traversal"
    traversal.mkdir()
    write_json_file(
        traversal / "pterodactyl-extension.json",
        {
            "id": "danex.traversal",
            "name": "Traversal",
            "version": "1.0.0",
            "author": "Danex",
            "files": ["../escape.php"],
        },
    )
    result = panel.cmd_extension_pack(
        ctx("extension-pack", state, apply=True, input=str(traversal), output=str(base / "traversal.pteroext"))
    )
    check("extension-pack rejects path traversal", result["ok"] is False)

    missing_file = base / "extension-missing-file"
    missing_file.mkdir()
    write_json_file(
        missing_file / "pterodactyl-extension.json",
        {
            "id": "danex.missing",
            "name": "Missing",
            "version": "1.0.0",
            "author": "Danex",
            "files": ["src/nope.php"],
        },
    )
    result = panel.cmd_extension_pack(
        ctx("extension-pack", state, apply=True, input=str(missing_file), output=str(base / "missing.pteroext"))
    )
    check("extension-pack rejects missing files", result["ok"] is False)

    not_dir = base / "not-a-directory.json"
    write_json_file(not_dir, {})
    expect_error(
        "extension-pack requires a directory",
        lambda: panel.cmd_extension_pack(ctx("extension-pack", state, apply=True, input=str(not_dir))),
    )


def main() -> int:
    check(
        "panel command ids are complete",
        set(panel.COMMANDS)
        == {
            "tenant-portal",
            "plan-builder",
            "trial-keys",
            "server-transfer",
            "ownership-dispute",
            "subuser-guard",
            "status-page",
            "extension-pack",
        },
    )
    with tempfile.TemporaryDirectory(prefix="danex-panel-") as tmp:
        base = Path(tmp)
        test_tenant_portal(base)
        test_plan_builder(base)
        test_trial_keys(base)
        test_server_transfer(base)
        test_ownership_dispute(base)
        test_subuser_guard(base)
        test_status_page(base)
        test_extension_pack(base)
    print(f"Panel feature checks passed ({PASS_COUNT} assertions)")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except AssertionError as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        raise SystemExit(1)
