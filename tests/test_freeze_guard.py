#!/usr/bin/env python3
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = """
#include "freeze_guard.h"
#include <iostream>
int main() {
    std::cout << (freeze_active() ? "1" : "0");
    return 0;
}
"""

with tempfile.TemporaryDirectory(prefix="danex-freeze-") as temp:
    binary = Path(temp) / "freeze_probe"
    compile_result = subprocess.run(
        ["g++", "-std=c++11", "-I", str(ROOT / "include"), "-x", "c++", "-", "-o", str(binary)],
        input=SOURCE,
        capture_output=True,
        text=True,
    )
    if compile_result.returncode != 0:
        raise SystemExit(f"FAIL compile: {compile_result.stderr}")
    print("PASS compile")

    marker = Path(temp) / "freeze"
    env = {**os.environ, "DANEX_FREEZE_FILE": str(marker)}

    def active():
        return subprocess.run([str(binary)], capture_output=True, text=True, env=env).stdout == "1"

    if active():
        raise SystemExit("FAIL missing marker should not freeze")
    print("PASS missing marker")

    marker.write_text(f"{int(time.time()) + 300}\nmaintenance\n", encoding="utf-8")
    if not active():
        raise SystemExit("FAIL future marker should freeze")
    print("PASS future marker")

    marker.write_text(f"{int(time.time()) - 1}\nmaintenance\n", encoding="utf-8")
    if active():
        raise SystemExit("FAIL expired marker should not freeze")
    print("PASS expired marker")

    marker.write_text("0\nindefinite\n", encoding="utf-8")
    if not active():
        raise SystemExit("FAIL zero expiry should freeze")
    print("PASS indefinite marker")

    marker.write_text("not-a-number\n", encoding="utf-8")
    if active():
        raise SystemExit("FAIL malformed marker should not freeze")
    print("PASS malformed marker")

print("ALL FREEZE GUARD TESTS PASSED")
