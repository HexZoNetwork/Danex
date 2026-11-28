#!/usr/bin/env python3
import json
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from feature_pack import node
from feature_pack.common import Context


def check(name, condition, detail=None):
    if not condition:
        raise SystemExit(f"FAIL {name}: {detail}")
    print(f"PASS {name}")


with tempfile.TemporaryDirectory(prefix="danex-node-") as temp:
    root = Path(temp)

    inventory = {"node": "node-1", "servers": [
        {"uuid": "a", "name": "one", "node": "node-1", "status": "running", "players": 3},
        {"uuid": "b", "name": "two", "node": "node-1", "status": "offline", "players": 0},
    ]}
    (root / "servers.json").write_text(json.dumps(inventory))
    plan = node.cmd_node_drain(Context("node-drain", root / "state", input=str(root / "servers.json")))
    check("node-drain plan", plan["ok"] is True and plan["blockers"][0]["uuid"] == "a")
    blocked = node.cmd_node_drain(Context("node-drain", root / "state", input=str(root / "servers.json"), apply=True))
    check("node-drain blocked", blocked["ok"] is False)
    forced = node.cmd_node_drain(Context("node-drain", root / "state", input=str(root / "servers.json"), apply=True, value="force"))
    check("node-drain forced", forced["ok"] is True)

    (root / "health.json").write_text(json.dumps({"heartbeat_age_sec": 130, "disk_used_pct": 96, "cpu_pct": 20}))
    health = node.cmd_node_health(Context("node-health", root / "state", input=str(root / "health.json")))
    check("node-health critical", health["status"] == "critical" and len(health["reasons"]) == 2)

    (root / "drift.json").write_text(json.dumps({"expected": {"version": "1.0", "os": "linux"}, "actual": {"version": "1.1", "os": "linux"}}))
    drift = node.cmd_node_drift(Context("node-drift", root / "state", input=str(root / "drift.json")))
    check("node-drift", drift["clean"] is False and drift["drift"][0]["field"] == "version")
    baseline = node.cmd_node_drift(Context("node-drift", root / "state", action="baseline", input=str(root / "drift.json"), apply=True))
    check("node-drift baseline", baseline["ok"] is True and (root / "state" / "node-baseline.json").exists())

    (root / "ss.txt").write_text(
        "State Recv-Q Send-Q Local Address:Port Peer Address:Port Process\n"
        "LISTEN 0 4096 0.0.0.0:22 0.0.0.0:* users:((\"sshd\",pid=1,fd=3))\n"
        "LISTEN 0 4096 [::]:443 [::]:* users:((\"nginx\",pid=2,fd=3))\n"
    )
    first = node.cmd_port_guard(Context("port-guard", root / "state", input=str(root / "ss.txt"), apply=True))
    check("port-guard baseline", first["baseline"] is True and first["ports"] == [22, 443])
    (root / "ss.txt").write_text(
        "LISTEN 0 4096 0.0.0.0:22 0.0.0.0:* users:((\"sshd\",pid=1,fd=3))\n"
        "LISTEN 0 4096 0.0.0.0:8080 0.0.0.0:* users:((\"stray\",pid=3,fd=3))\n"
    )
    second = node.cmd_port_guard(Context("port-guard", root / "state", input=str(root / "ss.txt")))
    check("port-guard added", second["added"] == [8080] and second["removed"] == [443])

    tree = root / "tree"
    tree.mkdir()
    (tree / "a.conf").write_text("one\n")
    baseline_files = node.cmd_file_integrity(Context("file-integrity", root / "state", input=str(tree), apply=True))
    check("file-integrity baseline", baseline_files["baseline"] is True)
    (tree / "a.conf").write_text("two\n")
    (tree / "b.conf").write_text("new\n")
    changed = node.cmd_file_integrity(Context("file-integrity", root / "state", input=str(tree)))
    check("file-integrity changed", changed["changed"] == ["a.conf"] and changed["added"] == ["b.conf"])

    cert = root / "cert.pem"
    key = root / "key.pem"
    subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-keyout", str(key), "-out", str(cert), "-days", "1", "-nodes", "-subj", "/CN=danex.test"], check=True, capture_output=True)
    cert_result = node.cmd_cert_guard(Context("cert-guard", root / "state", input=str(cert)))
    check("cert-guard", cert_result["status"] == "expiring" and cert_result["days_left"] <= 2)

    (root / "egress.jsonl").write_text(
        json.dumps({"src": "10.0.0.2", "dst": "203.0.113.1", "bytes": 900}) + "\n"
        + json.dumps({"src": "10.0.0.3", "dst": "203.0.113.2", "bytes": 100}) + "\n"
    )
    egress = node.cmd_egress_guard(Context("egress-guard", root / "state", input=str(root / "egress.jsonl"), value='{"threshold_bytes": 500}'))
    check("egress-guard", egress["sources"][0]["src"] == "10.0.0.2" and len(egress["violations"]) == 1)

    (root / "docker.json").write_text(json.dumps([
        {"Name": "/safe", "HostConfig": {"Privileged": False}, "Mounts": []},
        {"Name": "/risky", "HostConfig": {"Privileged": True, "NetworkMode": "host"}, "Mounts": [{"Source": "/var/run/docker.sock"}]},
    ]))
    escape = node.cmd_container_escape_watch(Context("container-escape-watch", root / "state", input=str(root / "docker.json")))
    check("container-escape-watch", escape["count"] == 1 and "privileged" in escape["findings"][0]["reasons"])

print("ALL FEATURE PACK NODE TESTS PASSED")
