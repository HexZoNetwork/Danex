#!/usr/bin/env python3
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CLI = ROOT / "scripts" / "danex_features.py"


def run(*args):
    return subprocess.run([sys.executable, str(CLI), *args], capture_output=True, text=True, cwd=ROOT)


result = run("list", "--json")
if result.returncode != 0:
    raise SystemExit(f"FAIL list: {result.stderr}")
features = json.loads(result.stdout)
if len(features) != 64:
    raise SystemExit(f"FAIL list count: {len(features)}")
if len({item["id"] for item in features}) != 64:
    raise SystemExit("FAIL list duplicate ids")
print("PASS list 64 commands")

result = run("not-a-command")
if result.returncode == 0:
    raise SystemExit("FAIL unknown command should fail")
print("PASS unknown command")

for item in features:
    result = run(item["id"], "--help")
    if result.returncode != 0:
        raise SystemExit(f"FAIL help {item['id']}: {result.stderr}")
print("PASS help for 64 commands")

result = run("manifest")
if result.returncode != 0:
    raise SystemExit(f"FAIL manifest: {result.stderr}")
manifest = json.loads(result.stdout)
if len(manifest.get("features", [])) != 64:
    raise SystemExit("FAIL manifest count")
print("PASS manifest")

print("ALL FEATURE PACK CLI TESTS PASSED")
