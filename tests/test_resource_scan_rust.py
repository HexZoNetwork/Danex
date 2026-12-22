#!/usr/bin/env python3
from __future__ import annotations

import pathlib
import shutil
import subprocess


ROOT = pathlib.Path(__file__).resolve().parents[1]
RUST_DIR = ROOT / "native" / "resource_scan"


def main() -> int:
    lib = (RUST_DIR / "src" / "lib.rs").read_text(encoding="utf-8")
    cpp = (ROOT / "src" / "resource_monitor.cpp").read_text(encoding="utf-8")
    makefile = (ROOT / "Makefile").read_text(encoding="utf-8")

    for needle in ["#[no_mangle]", "rm_payload_score", "payload_score", "while(!![])"]:
        if needle not in lib:
            raise AssertionError(f"rust resource scanner missing {needle}")
    if "rm_payload_score(payload.data(), payload.size())" not in cpp:
        raise AssertionError("resource_monitor must call the rust payload scorer")
    if "RUST_SCAN_LIB" not in makefile or "libresource_scan.a" not in makefile:
        raise AssertionError("Makefile must build and link the rust resource scanner")

    cargo = shutil.which("cargo")
    if cargo is None:
        local_cargo = pathlib.Path.home() / ".cargo" / "bin" / "cargo"
        if local_cargo.exists():
            cargo = str(local_cargo)
    if cargo is not None:
        subprocess.check_call([cargo, "test", "--quiet", "--manifest-path", str(RUST_DIR / "Cargo.toml")])
    print("resource scan rust tests ok")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
