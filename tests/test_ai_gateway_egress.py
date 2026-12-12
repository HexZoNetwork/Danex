#!/usr/bin/env python3
from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    with tempfile.TemporaryDirectory() as tmp:
        os.environ["AI_DATA_DIR"] = tmp
        os.environ["AI_SHARED_SECRET"] = "test-secret"
        sys.path.insert(0, str(ROOT / "ai_gateway"))
        from app import egress

        def loopback(host, port):
            return [(2, 1, 6, "", ("127.0.0.1", 80))]

        def metadata(host, port):
            return [(2, 1, 6, "", ("169.254.169.254", 80))]

        def private(host, port):
            return [(2, 1, 6, "", ("10.0.0.7", 80))]

        def public(host, port):
            return [(2, 1, 6, "", ("93.184.216.34", 80))]

        def ipv6_loopback(host, port):
            return [(10, 1, 6, "", ("::1", 80, 0, 0))]

        egress._resolve = loopback
        for url in ("http://127.0.0.1/", "http://localhost/"):
            try:
                egress.check_url(url, allowed_hosts=set())
            except egress.EgressError:
                pass
            else:
                raise AssertionError(f"loopback was allowed: {url}")

        egress._resolve = metadata
        try:
            egress.check_url("http://169.254.169.254/latest/meta-data/", allowed_hosts=set())
        except egress.EgressError:
            pass
        else:
            raise AssertionError("metadata address was allowed")

        egress._resolve = private
        try:
            egress.check_url("http://internal.example/", allowed_hosts=set())
        except egress.EgressError:
            pass
        else:
            raise AssertionError("RFC1918 address was allowed")

        egress._resolve = ipv6_loopback
        try:
            egress.check_url("http://ip6.example/", allowed_hosts=set())
        except egress.EgressError:
            pass
        else:
            raise AssertionError("IPv6 loopback was allowed")

        egress._resolve = public
        egress.check_url("https://example.com/", allowed_hosts=set())
        egress.check_url("http://127.0.0.1/", allowed_hosts={"127.0.0.1"})
        egress.check_url("http://127.0.0.1/", allowed_hosts=set(), allow_private=True)

        for url in ("file:///etc/passwd", "javascript:alert(1)", "ftp://example.com/"):
            try:
                egress.check_url(url, allowed_hosts=set())
            except egress.EgressError:
                pass
            else:
                raise AssertionError(f"scheme was allowed: {url}")
    print("ai gateway egress ok")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
