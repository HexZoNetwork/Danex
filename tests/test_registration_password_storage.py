#!/usr/bin/env python3
from __future__ import annotations

import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
CONTROLLER = ROOT / "panel_overrides/app/Http/Controllers/Auth/RegisterController.php"


def main() -> int:
    source = CONTROLLER.read_text(encoding="utf-8")

    assert "Crypt::encryptString" not in source, \
        "registration must not persist reversible passwords"
    assert "'password_encrypted' => Hash::make" in source, \
        "registration must persist a one-way password hash"
    assert "resolvePasswordHash" in source, \
        "legacy registration rows must be upgraded on use"
    assert "password_get_info" in source, \
        "legacy detection must use password_get_info"

    print("PASS test_registration_password_storage")
    return 0


if __name__ == "__main__":
    sys.exit(main())
