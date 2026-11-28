#!/usr/bin/env python3
"""Regression checks for Rule Test (offline WAF replay)."""

from pathlib import Path
import json
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/rule_test.py"


def require(name: str, condition: bool) -> None:
    if not condition:
        raise AssertionError(name)


def run(args: list[str], stdin: str | None = None) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, str(SCRIPT), *args], input=stdin, text=True, capture_output=True)


def write(path: Path, data) -> None:
    path.write_text(json.dumps(data), encoding="utf-8")


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="danex-rule-test-") as tmp:
        base = Path(tmp)
        samples = base / "samples.jsonl"
        samples.write_text(
            "\n".join([
                json.dumps({"method": "GET", "path": "/", "headers": {"user-agent": "Mozilla/5.0"}, "ip": "10.0.0.1"}),
                json.dumps({"method": "GET", "path": "/login", "query": "next=/", "headers": {"user-agent": "sqlmap/1.8"}, "ip": "10.0.0.2"}),
                json.dumps({"method": "POST", "path": "/api/client/servers", "body": "name=test", "headers": {"user-agent": "Mozilla/5.0"}, "ip": "10.0.0.3"}),
            ]) + "\n",
            encoding="utf-8",
        )
        baseline = base / "baseline.json"
        candidate = base / "candidate.json"
        write(baseline, {"rules": [{"id": "bot", "field": "user_agent", "pattern": "(?i)sqlmap", "action": "block"}]})
        write(candidate, {"rules": [
            {"id": "bot", "field": "user_agent", "pattern": "(?i)sqlmap", "action": "block"},
            {"id": "api-write", "field": "path", "pattern": "^/api/client/servers$", "action": "challenge"},
        ]})

        result = run(["--samples", str(samples), "--baseline", str(baseline), "--candidate", str(candidate)])
        require("rule test exits 0", result.returncode == 0)
        require("new challenge reported", "new challenges: 1" in result.stdout)
        require("baseline block retained", "new blocks: 0" in result.stdout)

        result = run(["--samples", str(samples), "--baseline", str(baseline), "--candidate", str(candidate), "--json"])
        report = json.loads(result.stdout)
        require("json report has counts", report["samples"] == 3 and report["baseline"]["block"] == 1)
        require("json report names new challenge", report["new_challenges"][0]["candidate_rules"] == ["api-write"])

        strict = run(["--samples", str(samples), "--baseline", str(baseline), "--candidate", str(candidate), "--fail-on-new-challenges", "0"])
        require("threshold fails on regression", strict.returncode == 1)

        bad = base / "bad.json"
        write(bad, {"rules": [{"id": "bad", "field": "path", "pattern": "(", "action": "block"}]})
        result = run(["--samples", str(samples), "--baseline", str(baseline), "--candidate", str(bad)])
        require("invalid regex is rejected", result.returncode == 2 and "invalid regex" in result.stderr)

        stdin_result = run(["--samples", "-", "--baseline", str(baseline), "--candidate", str(candidate)], stdin=samples.read_text())
        require("stdin samples work", stdin_result.returncode == 0)

    print("Rule Test checks passed")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except AssertionError as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        sys.exit(1)
