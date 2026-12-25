#!/usr/bin/env python3
"""Benchmark access_log_window.py against the Rust access_log_window binary."""
from __future__ import annotations

import argparse
import json
import os
import pathlib
import platform
import random
import shutil
import statistics
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone

ROOT = pathlib.Path(__file__).resolve().parents[1]
DEFAULT_PYTHON = ROOT / "scripts" / "access_log_window.py"
DEFAULT_RUST = ROOT / "access_log_window"
FALLBACK_RUST = ROOT / "native" / "access_log_window" / "target" / "release" / "access_log_window"
PATHS = [
    "/",
    "/server/select-plan",
    "/api/remote/status",
    "/__pteroprotect/challenge/page",
    "/locales/en/panel.json",
    "/assets/main.js",
    "/favicon.ico",
    "/search?q=status",
    "/admin/servers",
    "/api/client/servers/abc/websocket",
    "/a//b//c",
    "https://panel.example.test/x//y?z=1",
]
STATUSES = [200, 200, 200, 200, 301, 302, 304, 400, 403, 404, 429, 461, 463, 500, 502, 503, 504]


def make_ips() -> list[str]:
    ips = [f"198.51.{i // 250}.{i % 250 + 1}" for i in range(1500)]
    ips.extend(f"2001:db8::{i:x}" for i in range(1, 401))
    ips.extend([f"[2001:db8:1::{i:x}]:443" for i in range(1, 101)])
    return ips


def generate_log(path: pathlib.Path, size_bytes: int, window: int, seed: int) -> tuple[int, int]:
    rng = random.Random(seed)
    ips = make_ips()
    now = int(time.time())
    newest = now - 10
    span = max(1, min(window // 6, 480))
    oldest = max(0, now - span)
    timestamps = [
        datetime.fromtimestamp(ts, timezone.utc).strftime("%d/%b/%Y:%H:%M:%S +0000")
        for ts in range(oldest, newest + 1)
    ]
    lines = 0
    written = 0
    with path.open("w", encoding="utf-8") as handle:
        while written < size_bytes:
            if rng.random() < 0.02:
                line = "malformed log line without required fields\n"
            else:
                ip = rng.choice(ips)
                path_value = rng.choice(PATHS)
                status = rng.choice(STATUSES)
                method = "GET" if rng.random() < 0.8 else "POST"
                line = (
                    f'{ip} - - [{rng.choice(timestamps)}] "{method} {path_value} HTTP/1.1" '
                    f'{status} {rng.randint(64, 4096)} "-" "benchmark-agent/{rng.randint(1, 5)}"\n'
                )
            encoded = line.encode("utf-8")
            if written and written + len(encoded) > size_bytes:
                break
            handle.write(line)
            written += len(encoded)
            lines += 1
    if path.stat().st_size == 0:
        raise RuntimeError("failed to generate benchmark log")
    return written, lines


def run_measured(cmd: list[str]) -> tuple[float, int]:
    started = time.perf_counter()
    process = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    _, status, usage = os.wait4(process.pid, 0)
    elapsed = time.perf_counter() - started
    process.returncode = os.waitstatus_to_exitcode(status)
    if process.returncode != 0:
        raise RuntimeError(f"command failed ({process.returncode}): {' '.join(cmd)}")
    return elapsed, int(usage.ru_maxrss)


def summarize(values: list[float]) -> float:
    return float(statistics.median(values))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--python", default=str(DEFAULT_PYTHON))
    parser.add_argument("--rust", default="")
    parser.add_argument("--sizes", default="1,8,32", help="comma-separated log sizes in MB")
    parser.add_argument("--runs", type=int, default=3)
    parser.add_argument("--window", type=int, default=60)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--workdir", default="")
    parser.add_argument("--out", default="", help="optional JSON report path")
    parser.add_argument("--keep", action="store_true", help="keep generated logs/workdir")
    args = parser.parse_args()

    rust = pathlib.Path(args.rust) if args.rust else DEFAULT_RUST
    if not rust.exists():
        rust = FALLBACK_RUST
    python = pathlib.Path(args.python)
    if not python.exists():
        raise SystemExit(f"python helper not found: {python}")
    if not rust.exists():
        raise SystemExit(f"rust binary not found: {rust} (run make first)")
    if args.runs < 1:
        raise SystemExit("--runs must be >= 1")
    sizes = []
    for raw in args.sizes.split(","):
        raw = raw.strip()
        if not raw:
            continue
        sizes.append(int(float(raw) * 1024 * 1024))
    if not sizes:
        raise SystemExit("no sizes provided")

    workdir = pathlib.Path(args.workdir) if args.workdir else pathlib.Path(tempfile.mkdtemp(prefix="pp-access-bench-"))
    workdir.mkdir(parents=True, exist_ok=True)
    report: dict = {
        "platform": platform.platform(),
        "cpu_count": os.cpu_count(),
        "window_sec": args.window,
        "runs": args.runs,
        "seed": args.seed,
        "python": str(python),
        "rust": str(rust),
        "results": [],
    }
    try:
        for size in sizes:
            label = f"{size / (1024 * 1024):g}MB"
            log = workdir / f"access-{label}.log"
            written, lines = generate_log(log, size, args.window, args.seed + size)
            actual_mb = log.stat().st_size / (1024 * 1024)
            if actual_mb > size / (1024 * 1024) + 0.1:
                raise RuntimeError("generated log exceeds requested size")
            entry = {"size_mb": actual_mb, "lines": lines, "impl": {}}
            for name, cmd_prefix in (("python", [sys.executable, str(python)]), ("rust", [str(rust)])):
                times: list[float] = []
                rss_values: list[int] = []
                for run_index in range(args.runs):
                    state = workdir / f"{name}-{label}-{run_index}.state.json"
                    out_dir = workdir / f"{name}-{label}-{run_index}.out"
                    if out_dir.exists():
                        shutil.rmtree(out_dir)
                    # Seed the inode so the reader treats this as an incremental append,
                    # not a new log requiring the 4 MiB warmup window.
                    state.write_text(
                        json.dumps(
                            {
                                "version": 1,
                                "inode": log.stat().st_ino,
                                "offset": 0,
                                "buckets": {},
                            }
                        ),
                        encoding="utf-8",
                    )
                    cmd = cmd_prefix + [
                        "--log",
                        str(log),
                        "--state",
                        str(state),
                        "--out-dir",
                        str(out_dir),
                        "--window",
                        str(args.window),
                        "--max-ips",
                        "8000",
                        "--top",
                        "1000",
                    ]
                    elapsed, maxrss_kb = run_measured(cmd)
                    if not (out_dir / "summary.json").exists() or not state.exists():
                        raise RuntimeError(f"{name} did not produce expected outputs")
                    summary = json.loads((out_dir / "summary.json").read_text(encoding="utf-8"))
                    if summary.get("lines_processed") != lines:
                        raise RuntimeError(
                            f"{name} processed {summary.get('lines_processed')} lines, expected {lines}"
                        )
                    times.append(elapsed)
                    rss_values.append(maxrss_kb)
                    if out_dir.exists():
                        shutil.rmtree(out_dir)
                    if state.exists():
                        state.unlink()
                median_seconds = summarize(times)
                entry["impl"][name] = {
                    "seconds": times,
                    "median_seconds": median_seconds,
                    "min_seconds": min(times),
                    "max_seconds": max(times),
                    "median_maxrss_kb": int(statistics.median(rss_values)),
                    "median_lines_per_second": lines / median_seconds if median_seconds else 0.0,
                    "median_mib_per_second": actual_mb / median_seconds if median_seconds else 0.0,
                }
            py_med = entry["impl"]["python"]["median_seconds"]
            rs_med = entry["impl"]["rust"]["median_seconds"]
            entry["speedup"] = py_med / rs_med if rs_med else 0.0
            report["results"].append(entry)
            print(
                f"{actual_mb:.2f} MiB / {lines} lines  python={py_med:.4f}s  rust={rs_med:.4f}s  speedup={entry['speedup']:.2f}x  "
                f"py_rss={entry['impl']['python']['median_maxrss_kb']}KB  rust_rss={entry['impl']['rust']['median_maxrss_kb']}KB"
            )
    finally:
        if args.keep:
            print(f"workdir kept: {workdir}")
        else:
            shutil.rmtree(workdir, ignore_errors=True)

    if args.out:
        out_path = pathlib.Path(args.out)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        print(f"report: {out_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
