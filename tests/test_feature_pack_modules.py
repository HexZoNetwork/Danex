#!/usr/bin/env python3
"""Static contract checks for all eight feature-pack modules."""

import importlib
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from feature_pack.registry import FEATURES  # noqa: E402

MODULES = {
    "Recovery": "recovery",
    "Identity": "identity",
    "Abuse": "abuse",
    "Node": "node",
    "Data": "data",
    "Panel": "panel",
    "Ops": "ops",
    "Supply": "supply",
}


def check(name, condition, detail=None):
    if not condition:
        raise SystemExit(f"FAIL {name}: {detail}")
    print(f"PASS {name}")


for category, module_name in MODULES.items():
    module = importlib.import_module(f"feature_pack.{module_name}")
    expected = {feature[0] for feature in FEATURES if feature[2] == category}
    actual = set(module.COMMANDS)
    check(f"{category} command ids", actual == expected, f"missing={sorted(expected - actual)} extra={sorted(actual - expected)}")
    doc = module.__doc__ or ""
    for command_id in sorted(expected):
        check(f"{category}/{command_id} brainstorm", command_id in doc and "Problem:" in doc, "missing design note")
        check(f"{category}/{command_id} callable", callable(module.COMMANDS[command_id]))

print("ALL FEATURE PACK MODULE TESTS PASSED")
