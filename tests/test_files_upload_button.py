#!/usr/bin/env python3
from __future__ import annotations

import json
import pathlib


ROOT = pathlib.Path(__file__).resolve().parents[1]
UPLOAD = ROOT / "panel_overrides/resources/scripts/components/server/files/UploadButton.tsx"


def main() -> int:
    source = UPLOAD.read_text(encoding="utf-8")
    package = json.loads((ROOT / "panel_overrides/package.json").read_text(encoding="utf-8"))

    if "@preact/signals-react" in source or "useSignal" in source:
        raise AssertionError("UploadButton must not use the React-16-incompatible signals package")
    if "visible.value" in source or "timeouts.value" in source:
        raise AssertionError("UploadButton still uses signal .value access")
    if "useState" not in source or "timeouts.current" not in source:
        raise AssertionError("UploadButton must use React state and a ref-backed timeout list")
    if "@preact/signals-react" in package.get("dependencies", {}):
        raise AssertionError("package.json must not depend on @preact/signals-react")

    print("files upload button regressions ok")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
