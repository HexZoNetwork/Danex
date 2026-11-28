#!/usr/bin/env python3
import json
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from feature_pack import ops
from feature_pack.common import Context


def check(name, condition, detail=None):
    if not condition:
        raise SystemExit(f"FAIL {name}: {detail}")
    print(f"PASS {name}")


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200 if self.path == "/ok" else 503)
        self.end_headers()
        self.wfile.write(b"ok")

    def log_message(self, *args):
        pass


with tempfile.TemporaryDirectory(prefix="danex-ops-") as temp:
    root = Path(temp)

    (root / "alerts.jsonl").write_text(
        json.dumps({"key": "db", "severity": "warning", "ts": 0, "message": "one"}) + "\n"
        + json.dumps({"key": "db", "severity": "warning", "ts": 10, "message": "dup"}) + "\n"
        + json.dumps({"key": "db", "severity": "warning", "ts": 400, "message": "two"}) + "\n"
    )
    routed = ops.cmd_alert_router(Context("alert-router", root / "state", input=str(root / "alerts.jsonl"), value='{"window_sec": 300}'))
    check("alert-router", routed["count"] == 2 and len(routed["suppressed"]) == 1)
    silenced = ops.cmd_alert_router(Context("alert-router", root / "state", input=str(root / "alerts.jsonl"), value=json.dumps({"window_sec": 300, "silences": [{"key": "db", "until": time.time() + 60}]})))
    check("alert-router silence", silenced["count"] == 0)

    (root / "quiet.jsonl").write_text(
        json.dumps({"key": "night", "severity": "warning", "ts": "2026-01-01T23:00:00+00:00"}) + "\n"
        + json.dumps({"key": "day", "severity": "warning", "ts": "2026-01-01T12:00:00+00:00"}) + "\n"
        + json.dumps({"key": "critical", "severity": "critical", "ts": "2026-01-01T23:30:00+00:00"}) + "\n"
    )
    quiet = ops.cmd_quiet_hours(Context("quiet-hours", root / "state", input=str(root / "quiet.jsonl"), value='{"start_hour": 22, "end_hour": 7, "timezone": "UTC"}'))
    check("quiet-hours", quiet["count"] == 2 and len(quiet["suppressed"]) == 1)

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    port = server.server_address[1]
    (root / "checks.json").write_text(json.dumps({"checks": [
        {"name": "ok", "url": f"http://127.0.0.1:{port}/ok"},
        {"name": "bad", "url": f"http://127.0.0.1:{port}/bad"},
    ]}))
    health = ops.cmd_panel_health(Context("panel-health", root / "state", input=str(root / "checks.json")))
    server.shutdown()
    thread.join()
    check("panel-health", health["healthy"] is False and health["checks"][0]["ok"] is True)

    (root / "queue.json").write_text(json.dumps({"jobs": [
        {"id": "old", "status": "pending", "created_at": time.time() - 2000},
        {"id": "new", "status": "pending", "created_at": time.time()},
    ]}))
    queue = ops.cmd_queue_guard(Context("queue-guard", root / "state", input=str(root / "queue.json"), value='{"stuck_sec": 900}'))
    check("queue-guard", len(queue["stuck"]) == 1 and queue["healthy"] is False)

    (root / "heartbeat").write_text(str(time.time() - 1000))
    stale = ops.cmd_scheduler_guard(Context("scheduler-guard", root / "state", input=str(root / "heartbeat"), value='{"max_age_sec": 300}'))
    check("scheduler-guard stale", stale["ok"] is False)
    (root / "heartbeat").write_text(str(time.time()))
    fresh = ops.cmd_scheduler_guard(Context("scheduler-guard", root / "state", input=str(root / "heartbeat"), value='{"max_age_sec": 300}', apply=True))
    check("scheduler-guard fresh", fresh["ok"] is True and fresh["healthy"] is True)

    (root / "slow.log").write_text("# Query_time: 2.0  Lock_time: 0.1  Rows_sent: 1  Rows_examined: 100\n# Query_time: 0.1  Lock_time: 0.0  Rows_sent: 1  Rows_examined: 2\n")
    slow = ops.cmd_db_guard(Context("db-guard", root / "state", input=str(root / "slow.log"), value='{"query_seconds": 1.0}'))
    check("db-guard", slow["slow"] == 1 and slow["worst"]["query_time"] == 2.0)

    (root / "redis.info").write_text("used_memory:900\nmaxmemory:1000\nevicted_keys:1\n")
    redis = ops.cmd_redis_guard(Context("redis-guard", root / "state", input=str(root / "redis.info")))
    check("redis-guard", redis["status"] == "critical" and redis["evicted_keys"] == 1)

    (root / "stub").write_text("Active connections: 600\nserver accepts handled requests\n 1 1 1\nReading: 1 Writing: 1 Waiting: 250\n")
    nginx = ops.cmd_nginx_guard(Context("nginx-guard", root / "state", input=str(root / "stub"), value='{"max_active": 500, "max_waiting": 200}'))
    check("nginx-guard", nginx["status"] == "critical" and nginx["active"] == 600)

print("ALL FEATURE PACK OPS TESTS PASSED")
