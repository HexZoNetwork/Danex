#!/usr/bin/env python3
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def read(path):
    return (ROOT / path).read_text(encoding="utf-8")


def check(name, condition, detail=None):
    if not condition:
        raise SystemExit(f"FAIL {name}: {detail}")
    print(f"PASS {name}")


root_manifest = json.loads(read("feature-pack.json"))
panel_manifest = json.loads(read("panel_overrides/feature-pack.json"))
features = root_manifest["features"]
check("manifest count", len(features) == 64, len(features))
check("manifest copy", root_manifest == panel_manifest, "root and panel manifests differ")
check("unique ids", len({f["id"] for f in features}) == 64, "duplicate feature id")
check("categories", {f["category"] for f in features} == {"Recovery", "Identity", "Abuse", "Node", "Data", "Panel", "Ops", "Supply"})
check("category sizes", all(sum(1 for f in features if f["category"] == c) == 8 for c in {f["category"] for f in features}))

from scripts.feature_pack import registry  # noqa: E402
check("registry ids", [f["id"] for f in registry.metadata()] == [f["id"] for f in features])

freeze = read("include/freeze_guard.h")
check("freeze marker", "/dev/shm/danex/freeze" in freeze)
check("freeze env", "DANEX_FREEZE_FILE" in freeze)
check("disk loop freeze", "freeze_active()" in read("src/disk_protect.cpp"))
check("resource loop freeze", "freeze_active()" in read("src/resource_monitor.cpp"))

controller = read("panel_overrides/app/Http/Controllers/Admin/ProtectController.php")
check("controller service", "FeaturePackService" in controller and "featurePackIndex" in controller)
check("route", "admin.protect.features" in read("panel_overrides/routes/admin.php"))
check("tab", "admin.protect.features" in read("panel_overrides/resources/views/admin/protect/partials/tabs.blade.php"))
check("blade", "feature-pack.json" in read("panel_overrides/resources/views/admin/protect/features.blade.php"))
check("service manifest", "feature-pack.json" in read("panel_overrides/app/Services/PteroProtect/FeaturePackService.php"))
check("setup install", "danex_features.py" in read("setup.sh") and "feature_pack" in read("setup.sh"))
check("docs", "64" in read("docs/FEATURE-PACK.md"))

print("ALL FEATURE PACK STATIC TESTS PASSED")
