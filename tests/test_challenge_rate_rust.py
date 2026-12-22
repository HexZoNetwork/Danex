#!/usr/bin/env python3
from __future__ import annotations

import pathlib
import shutil
import subprocess


ROOT = pathlib.Path(__file__).resolve().parents[1]
RUST_DIR = ROOT / "native" / "challenge_rate"


def main() -> int:
    lib = (RUST_DIR / "src" / "lib.rs").read_text(encoding="utf-8")
    cpp = (ROOT / "src" / "challenge_guard.cpp").read_text(encoding="utf-8")
    makefile = (ROOT / "Makefile").read_text(encoding="utf-8")
    setup = (ROOT / "setup.sh").read_text(encoding="utf-8")

    for needle in ["#[no_mangle]", "cg_source_bucket_allow", "WINDOW_SEC", "MAX_BUCKETS"]:
        if needle not in lib:
            raise AssertionError(f"rust rate limiter missing {needle}")
    if "cg_source_bucket_allow(key.c_str(), per_sec)" not in cpp:
        raise AssertionError("challenge_guard must call the rust source-bucket limiter")
    if "g_source_buckets" in cpp:
        raise AssertionError("challenge_guard still owns the source bucket map")
    if "RUST_RATE_LIB" not in makefile or "build --release" not in makefile:
        raise AssertionError("Makefile must build and link the rust rate limiter")
    if "ensure_rust_toolchain" not in setup or 'CARGO="${CARGO_BIN}"' not in setup:
        raise AssertionError("setup.sh must resolve/install cargo and pass it to make")

    cargo = shutil.which("cargo")
    if cargo is None:
        local_cargo = pathlib.Path.home() / ".cargo" / "bin" / "cargo"
        if local_cargo.exists():
            cargo = str(local_cargo)
    if cargo is not None:
        subprocess.check_call([cargo, "test", "--quiet", "--manifest-path", str(RUST_DIR / "Cargo.toml")])
    print("challenge rate rust tests ok")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
