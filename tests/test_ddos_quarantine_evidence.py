#!/usr/bin/env python3
"""SEC-003 regression: tenant quarantine requires repeated multi-source evidence."""
import json
import pathlib
import re
import subprocess
import tempfile

ROOT = pathlib.Path(__file__).resolve().parent.parent
SCRIPT = (ROOT / "scripts" / "ddos_host_logger.sh").read_text()
CONFIG = json.loads((ROOT / "config.example.json").read_text())


def extract_function(name):
    match = re.search(rf"^{re.escape(name)}\(\) \{{.*?^\}}", SCRIPT, re.S | re.M)
    assert match, f"missing {name}"
    return match.group(0)


def exercise_evidence_gate():
    with tempfile.TemporaryDirectory() as tmp:
        root = pathlib.Path(tmp)
        funcs = root / "funcs.sh"
        funcs.write_text(extract_function("tenant_quarantine_evidence_ok"))
        evidence = root / "evidence.tsv"
        evidence.touch()
        harness = f"""
set -euo pipefail
TENANT_EVIDENCE_FILE={str(evidence)!r}
SELF_DDOS_QUARANTINE_MIN_UNIQUE_IPS=3
SELF_DDOS_QUARANTINE_MIN_WINDOWS=2
SELF_DDOS_QUARANTINE_MIN_SPAN_SEC=300
SELF_DDOS_QUARANTINE_WINDOW_SEC=900
source {str(funcs)!r}
if tenant_quarantine_evidence_ok victim 100 2; then echo bad-unique; exit 10; fi
if tenant_quarantine_evidence_ok victim 100 3; then echo bad-first; exit 11; fi
old=$(( $(date +%s) - 400 ))
printf 'victim\\t%s\\t100\\t3\\n' "$old" > "$TENANT_EVIDENCE_FILE"
if ! tenant_quarantine_evidence_ok victim 100 3; then echo bad-span; exit 12; fi
echo evidence-ok
"""
        result = subprocess.run(["bash", "-c", harness], text=True, capture_output=True)
        assert result.returncode == 0, result.stderr
        assert "evidence-ok" in result.stdout


def main():
    assert "tenant_quarantine_evidence_ok()" in SCRIPT
    assert "SELF_DDOS_QUARANTINE_MIN_UNIQUE_IPS" in SCRIPT
    assert "SELF_DDOS_QUARANTINE_MIN_SPAN_SEC" in SCRIPT
    assert "now - first_ts" in SCRIPT
    assert "SELF_DDOS_QUARANTINE_WINDOW_SEC" in SCRIPT
    assert "SELF_DDOS_QUARANTINE_DRY_RUN" in SCRIPT
    assert 'local unique_ips="${3:-0}"' in SCRIPT
    assert 'quarantine_server_identifier "${identifier}" "${count}" "${uniq}"' in SCRIPT
    assert "if ! tenant_quarantine_evidence_ok" in SCRIPT
    assert "UPDATE servers SET status='suspended'" not in SCRIPT
    assert "madeinweb" not in SCRIPT.lower()
    assert "server_owner_last_name" not in SCRIPT

    network = CONFIG["network"]
    assert network["self_ddos_quarantine_dry_run"] == 0
    assert network["self_ddos_quarantine_min_unique_ips"] >= 3
    assert network["self_ddos_quarantine_min_windows"] >= 2
    assert network["self_ddos_quarantine_min_span_sec"] >= 60
    assert network["self_ddos_quarantine_window_sec"] >= 60

    exercise_evidence_gate()
    print("ddos quarantine evidence tests ok")


if __name__ == "__main__":
    main()
