#!/usr/bin/env python3
import json
import os
import sys
import tarfile
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts.feature_pack.common import Context  # noqa: E402
from scripts.feature_pack import recovery  # noqa: E402


def check(name, condition, detail=None):
    if not condition:
        raise SystemExit(f"FAIL {name}: {detail}")
    print(f"PASS {name}")


def context(state, **kwargs):
    return Context(feature=kwargs.pop("feature", "test"), state_dir=Path(state), **kwargs)


with tempfile.TemporaryDirectory(prefix="danex-recovery-") as temp:
    state = Path(temp) / "state"
    source = Path(temp) / "source"
    source.mkdir()
    (source / "server.properties").write_text("motd=hello\n", encoding="utf-8")
    (source / "token.txt").write_text("password=hunter2\n", encoding="utf-8")

    marker = Path(temp) / "freeze"
    result = recovery.cmd_freeze(context(state, feature="freeze", action="status", target=str(marker)))
    check("freeze status", result["ok"] and result["frozen"] is False, result)
    result = recovery.cmd_freeze(context(state, feature="freeze", action="on", target=str(marker), expires="5m", value="drill", apply=True))
    check("freeze on", result["ok"] and result["frozen"] is True and marker.exists(), result)
    result = recovery.cmd_freeze(context(state, feature="freeze", action="status", target=str(marker)))
    check("freeze reads marker", result["frozen"] is True and result["reason"] == "drill", result)
    result = recovery.cmd_freeze(context(state, feature="freeze", action="off", target=str(marker), apply=True))
    check("freeze off", result["ok"] and not marker.exists(), result)

    archive = Path(temp) / "snapshot.tar.gz"
    plan = recovery.cmd_snapshot(context(state, feature="snapshot", input=str(source), output=str(archive)))
    check("snapshot plan", plan["ok"] is True and plan["dry_run"] is True and not archive.exists(), plan)
    result = recovery.cmd_snapshot(context(state, feature="snapshot", input=str(source), output=str(archive), apply=True))
    check("snapshot archive", result["ok"] and archive.exists() and result["files"] >= 2, result)
    manifest = json.loads((Path(str(archive) + ".json")).read_text())
    check("snapshot manifest", manifest["sha256"] == result["sha256"] and manifest["files"] >= 2, manifest)

    checks = Path(temp) / "checks.json"
    checks.write_text(json.dumps({"checks": [{"name": "always", "command": "true"}]}), encoding="utf-8")
    result = recovery.cmd_canary(context(state, feature="canary", input=str(checks), target="node-a"))
    check("canary plan", result["ok"] and result["dry_run"] is True, result)
    result = recovery.cmd_canary(context(state, feature="canary", input=str(checks), target="node-a", apply=True))
    check("canary apply", result["ok"] and result["target"] == "node-a", result)

    target = Path(temp) / "restored"
    result = recovery.cmd_rollback(context(state, feature="rollback", input=str(source), target=str(target), apply=True))
    check("rollback apply", result["ok"] and (target / "server.properties").exists(), result)

    events = Path(temp) / "events.jsonl"
    events.write_text(
        json.dumps({"ts": "2026-01-01T00:00:00+00:00", "source": "waf", "event": "block"}) + "\n"
        + json.dumps({"ts": "2026-01-01T00:01:00+00:00", "source": "guard", "event": "suspend"}) + "\n",
        encoding="utf-8",
    )
    empty = recovery.cmd_timeline(context(state, feature="timeline"))
    check("timeline empty read creates no database", empty["events"] == [] and not (state / "timeline.db").exists(), empty)
    plan = recovery.cmd_timeline(context(state, feature="timeline", input=str(events)))
    check("timeline plan", plan["ok"] is True and plan["dry_run"] is True and not (state / "timeline.db").exists(), plan)
    result = recovery.cmd_timeline(context(state, feature="timeline", input=str(events), apply=True))
    check("timeline rows", result["ok"] and result["inserted"] == 2 and len(result["events"]) == 2, result)

    bundle = Path(temp) / "evidence.zip"
    plan = recovery.cmd_evidence_pack(context(state, feature="evidence-pack", input=str(source), output=str(bundle)))
    check("evidence plan", plan["ok"] is True and plan["dry_run"] is True and not bundle.exists(), plan)
    result = recovery.cmd_evidence_pack(context(state, feature="evidence-pack", input=str(source), output=str(bundle), apply=True))
    check("evidence pack", result["ok"] and bundle.exists(), result)
    with zipfile.ZipFile(bundle) as zipped:
        names = zipped.namelist()
        token = zipped.read("token.txt").decode()
    check("evidence redacts", "manifest.json" in names and "hunter2" not in token, names)

    runbook = Path(temp) / "runbook.json"
    runbook.write_text(json.dumps({"name": "smoke", "steps": [{"name": "true", "command": "true"}]}), encoding="utf-8")
    result = recovery.cmd_runbook(context(state, feature="runbook", input=str(runbook)))
    check("runbook plan", result["ok"] and result["dry_run"] is True, result)
    result = recovery.cmd_runbook(context(state, feature="runbook", input=str(runbook), apply=True))
    check("runbook apply", result["ok"] and result["steps"][0]["ok"] is True, result)

    drill = Path(temp) / "drill.json"
    drill.write_text(json.dumps({"name": "restore", "checks": [{"name": "true", "command": "true"}]}), encoding="utf-8")
    plan = recovery.cmd_drill(context(state, feature="drill", input=str(drill)))
    check("drill plan", plan["ok"] is True and plan["dry_run"] is True, plan)
    result = recovery.cmd_drill(context(state, feature="drill", input=str(drill), apply=True))
    check("drill pass", result["ok"] and result["passed"] is True, result)

print("ALL RECOVERY TESTS PASSED")
