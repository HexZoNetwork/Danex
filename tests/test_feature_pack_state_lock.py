#!/usr/bin/env python3
from __future__ import annotations

import multiprocessing as mp
import sys
import tempfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from feature_pack.common import Context, read_json


def increment(state_dir: str, count: int) -> None:
    ctx = Context("lock-test", Path(state_dir))
    for _ in range(count):
        ctx.update_state("counter.json", {"n": 0}, lambda data: {"n": int(data.get("n", 0)) + 1})


def main() -> int:
    with tempfile.TemporaryDirectory() as tmp:
        ctx = Context("lock-test", Path(tmp))
        plan = ctx.guard_apply("write a marker")
        assert plan and plan["dry_run"] is True and plan["applied"] is False
        ctx.apply = True
        assert ctx.guard_apply("write a marker") is None
        ctx.apply = False

        ctx.save_state("seed.json", {"ok": True})
        assert read_json(Path(tmp) / "seed.json") == {"ok": True}

        workers = 8
        per_worker = 40
        processes = [
            mp.Process(target=increment, args=(tmp, per_worker)) for _ in range(workers)
        ]
        for process in processes:
            process.start()
        for process in processes:
            process.join(60)
            assert process.exitcode == 0, process.exitcode

        final = read_json(Path(tmp) / "counter.json")
        assert final["n"] == workers * per_worker, final
    print("feature pack state lock ok")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
