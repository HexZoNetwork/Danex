#!/usr/bin/env python3
from __future__ import annotations

import json
import pathlib
import shutil
import subprocess
import tempfile
from datetime import datetime, timezone


ROOT = pathlib.Path(__file__).resolve().parents[1]
RUST_DIR = ROOT / "native" / "access_log_window"
RUST_BIN = ROOT / "access_log_window"
PYTHON_HELPER = ROOT / "scripts" / "access_log_window.py"


def ts(now: float) -> str:
    return datetime.fromtimestamp(now, timezone.utc).strftime("%d/%b/%Y:%H:%M:%S +0000")


def line(ip: str, when: float, path: str, status: int) -> str:
    return f'{ip} - - [{ts(when)}] "GET {path} HTTP/1.1" {status} 64 "-" "test-agent"\n'


def check_static() -> None:
    main_rs = (RUST_DIR / "src" / "main.rs").read_text(encoding="utf-8")
    makefile = (ROOT / "Makefile").read_text(encoding="utf-8")
    setup = (ROOT / "setup.sh").read_text(encoding="utf-8")
    ddos = (ROOT / "scripts" / "ddos_host_logger.sh").read_text(encoding="utf-8")
    for needle in ["parse_ip", "parse_timestamp", "normalize_path", "load_state", "MAX_READ_BYTES"]:
        if needle not in main_rs:
            raise AssertionError(f"rust access_log_window missing {needle}")
    if "RUST_WINDOW_DIR" not in makefile or "access_log_window" not in makefile:
        raise AssertionError("Makefile must build the rust access_log_window binary")
    if 'install -m 755 "${PROJECT_DIR}/access_log_window"' not in setup:
        raise AssertionError("setup.sh must install the rust access_log_window binary")
    if "ACCESS_WINDOW_BIN" not in ddos or "PTEROPROTECT_ACCESS_WINDOW_RUST" not in ddos:
        raise AssertionError("ddos_host_logger must prefer the rust access window with a Python fallback")
    if '--accepted-ignore-regex \'${HTTP_IGNORE_PATH_REGEX}\'' not in ddos:
        raise AssertionError("Python fallback invocation must remain available")


def check_differential() -> None:
    if not RUST_BIN.exists():
        return
    now = datetime.now(timezone.utc).timestamp()
    with tempfile.TemporaryDirectory() as raw:
        tmp = pathlib.Path(raw)
        log = tmp / "access.log"
        log.write_text(
            line("198.51.100.7", now - 2, "/__pteroprotect/challenge?rd=/", 302)
            + line("198.51.100.7", now - 2, "/server/select-plan", 504)
            + line("[2001:0DB8::1]:443", now - 2, "/a//b?x=1", 200)
            + line("198.51.100.8", now - 2, "/api/remote/status", 429)
            + line("127.0.0.1", now - 2, "/skip", 200),
            encoding="utf-8",
        )
        args = [
            "--log", str(log),
            "--window", "60",
            "--accepted-ignore-regex", "^/__pteroprotect/challenge(/|$)",
            "--overload-ignore-regex", "^/locales/",
        ]
        outputs = {}
        for name, prefix in (("python", [shutil.which("python3") or "python3", str(PYTHON_HELPER)]), ("rust", [str(RUST_BIN)])):
            state = tmp / f"{name}.state.json"
            out = tmp / f"{name}.out"
            subprocess.run(prefix + args + ["--state", str(state), "--out-dir", str(out)], check=True)
            summary = json.loads((out / "summary.json").read_text(encoding="utf-8"))
            summary.pop("generated_at", None)
            outputs[name] = (
                summary,
                (out / "accepted.txt").read_text(encoding="utf-8"),
                (out / "overload.txt").read_text(encoding="utf-8"),
                (out / "limiter.txt").read_text(encoding="utf-8"),
                json.loads(state.read_text(encoding="utf-8")).get("buckets"),
            )
        if outputs["python"] != outputs["rust"]:
            raise AssertionError(f"rust/python access window mismatch: {outputs}")


def main() -> int:
    check_static()
    cargo = shutil.which("cargo")
    if cargo is None:
        local_cargo = pathlib.Path.home() / ".cargo" / "bin" / "cargo"
        if local_cargo.exists():
            cargo = str(local_cargo)
    if cargo is not None:
        subprocess.check_call([cargo, "test", "--quiet", "--manifest-path", str(RUST_DIR / "Cargo.toml")])
    check_differential()
    print("access_log_window rust tests ok")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
