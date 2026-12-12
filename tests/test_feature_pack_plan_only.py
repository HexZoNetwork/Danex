#!/usr/bin/env python3
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
CLI = ROOT / "scripts" / "danex_features.py"


def run(*args):
    return subprocess.run(
        [sys.executable, str(CLI), *args],
        capture_output=True,
        text=True,
        cwd=ROOT,
    )


def main() -> int:
    listed = run("list", "--json")
    if listed.returncode != 0:
        raise SystemExit(f"FAIL list: {listed.stderr}")
    features = json.loads(listed.stdout)
    assert len(features) == 64, len(features)

    for item in features:
        feature_id = item["id"]
        with tempfile.TemporaryDirectory() as tmp:
            result = run(feature_id, "--state-dir", tmp, "--json")
            if result.returncode not in (0, 1):
                raise SystemExit(f"FAIL {feature_id}: rc={result.returncode}\n{result.stderr}")
            written = [
                path.name
                for path in Path(tmp).rglob("*")
                if path.is_file()
                and path.name not in {".state.lock", "audit.jsonl"}
            ]
            if written:
                raise SystemExit(
                    f"FAIL {feature_id} wrote state without --apply: {sorted(written)}"
                )
    print("feature pack plan-only parity ok (64 commands)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
