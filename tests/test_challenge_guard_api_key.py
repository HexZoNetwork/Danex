#!/usr/bin/env python3
from __future__ import annotations

import pathlib
import re


ROOT = pathlib.Path(__file__).resolve().parents[1]


def require(condition: bool, message: str) -> None:
    if not condition:
        raise AssertionError(message)


def branch(source: str, path: str, next_path: str) -> str:
    match = re.search(
        rf'if \(req\.path == "{re.escape(path)}"\) \{{(?P<body>.*?)\n    if \(req\.path == "{re.escape(next_path)}"\)',
        source,
        re.S,
    )
    if match is None:
        raise SystemExit(f"challenge_guard must keep an explicit {path} branch")
    return match.group("body")


def nginx_location(source: str, name: str) -> str:
    match = re.search(
        rf"location = {re.escape(name)} \{{(?P<body>.*?)\n\}}",
        source,
        re.S,
    )
    if match is None:
        raise SystemExit(f"nginx must keep an explicit {name} location")
    return match.group("body")


def main() -> int:
    source = (ROOT / "src/challenge_guard.cpp").read_text(encoding="utf-8")
    server = (ROOT / "host_overrides/nginx/snippets/pteroprotect_server.conf").read_text(encoding="utf-8")

    require(
        "has_valid_auth_token_header(s, req, ip)" in branch(source, "/check", "/check-web"),
        "/check must accept a valid panel API bearer before challenging",
    )
    require(
        "has_valid_auth_token_header(s, req, ip)" in branch(source, "/check-web", "/check-token"),
        "/check-web must accept a valid panel API bearer before challenging",
    )

    require(
        "SELECT token FROM api_keys" in source,
        "api_keys tokens are encrypted at rest and must be read for decryption",
    )
    require(
        "laravel_decrypt_string(s.panel_app_key, row[0], plain)" in source,
        "api_keys tokens must be decrypted with the panel app key before comparison",
    )
    require(
        "token.substr(0, 16)" in source and "token.substr(16)" in source,
        "api_keys tokens are stored as identifier plus an encrypted suffix",
    )
    require(
        "timing_safe_equal(plain, suffix)" in source,
        "decrypted api_keys suffix must be compared in constant time",
    )
    require(
        "SELECT 1 FROM api_keys WHERE token='" not in source,
        "api_keys tokens are encrypted and cannot be compared as plaintext in SQL",
    )
    require(
        "sha256_hex(token)" in source and "personal_access_tokens WHERE token=" in source,
        "Sanctum personal access tokens must be compared by their stored SHA-256 hash",
    )
    require(
        'db_ssl_mode = "preferred"' in source,
        "local panel databases without TLS must not fail API key validation",
    )
    require(
        'db.value("tls_mode", std::string("preferred"))' in source,
        "database.tls_mode must default to preferred instead of requiring TLS",
    )
    require(
        "api_key_probe" not in source,
        "API key validation must not emit debug probes",
    )

    check_web = nginx_location(server, "/__pteroprotect/challenge/check_web")
    require(
        "proxy_set_header Authorization $http_authorization;" in check_web,
        "check_web must forward Authorization so API keys can bypass the browser challenge",
    )
    require(
        "proxy_set_header X-API-Key $http_x_api_key;" in check_web,
        "check_web must forward X-API-Key so API keys can bypass the browser challenge",
    )

    print("challenge_guard api key tests ok")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
