#!/usr/bin/env python3
"""Regression checks for panel-to-Wings JWT scopes.

The panel signs every node JWT with a scope; Wings rejects tokens whose scope
does not match the endpoint. These controllers previously called
NodeJWTService::handle() without setScopes(), which made the websocket console
spin forever and broke file upload/download.
"""

from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
OVERRIDES = ROOT / "panel_overrides"
SERVERS = OVERRIDES / "app/Http/Controllers/Api/Client/Servers"


def require(name: str, condition: bool) -> None:
    if not condition:
        raise AssertionError(name)


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def main() -> int:
    cases = {
        "WebsocketController.php": "JwtScope::Websocket",
        "FileController.php": "JwtScope::FileDownload",
        "FileUploadController.php": "JwtScope::FileUpload",
    }
    for filename, scope in cases.items():
        source = read(SERVERS / filename)
        require(f"{filename} imports JwtScope", "use Pterodactyl\\Enum\\JwtScope;" in source)
        require(f"{filename} sets {scope}", f"->setScopes({scope})" in source)
        require(f"{filename} signs a node JWT", "->handle(" in source)

    upload = read(SERVERS / "FileUploadController.php")
    require("upload controller keeps UploadedFile import", "use Illuminate\\Http\\UploadedFile;" in upload)

    print("panel JWT scope checks passed")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except AssertionError as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        sys.exit(1)
