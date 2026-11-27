#!/usr/bin/env python3
"""SEC-004 regression: real_ip trust chain must not trust catch-all CIDRs."""
import importlib.util
import json
import pathlib
import tempfile

ROOT = pathlib.Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("render_realip", ROOT / "scripts" / "render_realip.py")
assert spec is not None and spec.loader is not None
renderer = importlib.util.module_from_spec(spec)
spec.loader.exec_module(renderer)


def directives(text):
    return [line for line in text.splitlines() if line.startswith("set_real_ip_from")]


def main():
    with tempfile.TemporaryDirectory() as tmp:
        root = pathlib.Path(tmp)

        catchall = root / "catchall.conf"
        status = renderer.render(catchall, "1", "CF-Connecting-IP", "1", "0.0.0.0/0,::/0", "")
        text = catchall.read_text()
        assert status["degraded"] is True
        assert status["cidr_count"] == 0
        assert not directives(text)
        assert "DEGRADED" in text
        on_disk = json.loads((root / "pteroprotect_realip.status.json").read_text())
        assert on_disk["degraded"] is True

        valid = root / "valid.conf"
        status = renderer.render(
            valid,
            "1",
            "X-Forwarded-For",
            "1",
            "173.245.48.0/20, 2400:cb00::/32",
            "2400:cb00::/32",
        )
        text = valid.read_text()
        assert status["degraded"] is False
        assert status["cidr_count"] == 2
        assert "real_ip_header X-Forwarded-For;" in text
        assert "real_ip_recursive on;" in text
        assert directives(text) == [
            "set_real_ip_from 173.245.48.0/20;",
            "set_real_ip_from 2400:cb00::/32;",
        ]

        disabled = root / "disabled.conf"
        status = renderer.render(disabled, "0", "CF-Connecting-IP", "0", "173.245.48.0/20", "")
        text = disabled.read_text()
        assert status["enabled"] is False
        assert not directives(text)

        fallback = root / "fallback.conf"
        status = renderer.render(fallback, "1", "X-Forwarded-Host", "0", "173.245.48.0/20", "")
        assert status["header"] == "CF-Connecting-IP"
        assert any("unsupported real_ip_header" in item for item in status["warnings"])

        private_proxy = root / "private.conf"
        status = renderer.render(private_proxy, "1", "X-Real-IP", "0", "10.0.0.0/8", "")
        assert status["degraded"] is False
        assert directives(private_proxy.read_text()) == ["set_real_ip_from 10.0.0.0/8;"]

    print("real_ip trust matrix tests ok")


if __name__ == "__main__":
    main()
