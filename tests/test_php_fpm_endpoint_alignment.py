#!/usr/bin/env python3
"""Ensures nginx PHP-FPM routes follow the active pool listen endpoint."""

import pathlib
import sys


ROOT = pathlib.Path(__file__).resolve().parents[1]
SETUP = (ROOT / "setup.sh").read_text(encoding="utf-8")
SNIPPET = (ROOT / "host_overrides/nginx/snippets/pteroprotect_server.conf").read_text(encoding="utf-8")
HEXAI_POOL = (ROOT / "host_overrides/php-fpm/hexai.conf").read_text(encoding="utf-8")


def require(name: str, condition: bool) -> None:
    if not condition:
        raise AssertionError(name)


def main() -> int:
    require("fpm endpoint detector exists", "php_fpm_fastcgi_endpoint()" in SETUP)
    require("fpm detector supports CloudPanel default pool", "/etc/php/8.3/fpm/pool.d/default.conf" in SETUP)
    require("fpm detector supports standard www pool", "/etc/php/8.3/fpm/pool.d/www.conf" in SETUP)
    require("fpm reload helper exists", "reload_php_fpm()" in SETUP)
    require("hexai pool is reloaded after install", "install -m 0644 \"${INSTALL_DIR}/host_overrides/php-fpm/hexai.conf\"" in SETUP and "reload_php_fpm" in SETUP)
    require("snippet and vhost are aligned to pool endpoint", "aligned PHP-FPM fastcgi endpoint" in SETUP)
    require("default endpoint pattern covers unix and tcp pools", "php[0-9.]+-fpm\\.sock" in SETUP and "18000|9000" in SETUP)
    require("filemanager route uses fastcgi", "location ~* ^/api/client/servers/[^/]+/files(?:/|$)" in SNIPPET)
    require("hexai pool listens on unix socket", "listen = /run/php/php8.3-fpm-hexai.sock" in HEXAI_POOL)
    print("php-fpm endpoint alignment checks passed")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except AssertionError as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        sys.exit(1)
