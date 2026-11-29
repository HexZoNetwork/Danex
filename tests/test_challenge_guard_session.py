#!/usr/bin/env python3
from __future__ import annotations

import http.client
import json
import os
import pathlib
import socket
import subprocess
import tempfile
import time


ROOT = pathlib.Path(__file__).resolve().parents[1]
BINARY = ROOT / "challenge_guard"
BROWSER_UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"


def free_port() -> int:
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])
    finally:
        sock.close()


def request(port: int, path: str, headers: dict[str, str] | None = None) -> int:
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=3)
    try:
        conn.request("GET", path, headers=headers or {})
        return int(conn.getresponse().status)
    finally:
        conn.close()


def request_json(port: int, path: str, headers: dict[str, str] | None = None) -> tuple[int, dict]:
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=3)
    try:
        conn.request("GET", path, headers=headers or {})
        resp = conn.getresponse()
        body = resp.read().decode("utf-8", errors="replace")
        return int(resp.status), json.loads(body or "{}")
    finally:
        conn.close()


def post_json(port: int, path: str, payload: dict) -> tuple[int, dict]:
    body = json.dumps(payload)
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=3)
    try:
        conn.request("POST", path, body=body, headers={
            "User-Agent": BROWSER_UA,
            "Content-Type": "application/json",
        })
        resp = conn.getresponse()
        text = resp.read().decode("utf-8", errors="replace")
        return int(resp.status), json.loads(text or "{}")
    finally:
        conn.close()


def wait_ready(port: int) -> None:
    deadline = time.time() + 5
    while time.time() < deadline:
        try:
            request(port, "/health")
            return
        except Exception:
            time.sleep(0.05)
    raise RuntimeError("challenge_guard did not start")


def start_guard(root: pathlib.Path, enabled: bool = True):
    port = free_port()
    config = root / f"config-{port}.json"
    attack_rules = root / "attack_rules.tsv"
    config.write_text(json.dumps({
        "database": {"host": "127.0.0.1", "user": "", "password": "", "name": ""},
        "network": {
            "waf_challenge_enabled": enabled,
            "waf_challenge_bind": "127.0.0.1",
            "waf_challenge_port": port,
            "waf_challenge_secret": "PteroProtect-Test-Only-Secret-9f3K2mQ7",
            "waf_challenge_type": 1,
            "provider_token_gate_enabled": False,
            "runtime_attack_rules_enabled": True,
            "runtime_attack_rules_file": str(attack_rules),
            "runtime_attack_rule_min_confidence": 72,
        },
    }), encoding="utf-8")
    env = os.environ.copy()
    env["PTEROPROTECT_CONFIG_PATH"] = str(config)
    proc = subprocess.Popen([str(BINARY)], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    wait_ready(port)
    return proc, port, attack_rules


def stop_guard(proc) -> str:
    proc.terminate()
    try:
        proc.wait(timeout=3)
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.wait(timeout=3)
    if proc.stderr is None:
        return ""
    return proc.stderr.read().decode("utf-8", errors="replace")


def assert_equal(actual: object, expected: object, message: str) -> None:
    if actual != expected:
        raise AssertionError(f"{message}: expected {expected}, got {actual}")


def main() -> int:
    if not BINARY.exists():
        print("challenge_guard session tests skipped: binary not built")
        return 0
    with tempfile.TemporaryDirectory() as tmp:
        root = pathlib.Path(tmp)
        proc, port, attack_rules = start_guard(root, True)
        try:
            browser = {"User-Agent": "Mozilla/5.0"}
            now = int(time.time())
            attack_rules.write_text(
                f"GET|/protected|5xx|browser\t90\t30\tunit-test\t{now + 60}\t{now}\n",
                encoding="utf-8",
            )
            assert_equal(request(port, "/check", browser), 401, "missing clearance cookie must fail")
            assert_equal(
                request(port, "/check", {"User-Agent": "Mozilla/5.0", "Cookie": "pterodactyl_session=fake"}),
                401,
                "bare pterodactyl_session cookie must not bypass challenge",
            )
            assert_equal(
                request(port, "/check", {"User-Agent": "Mozilla/5.0", "Cookie": "pp_clearance=fake; pterodactyl_session=fake"}),
                401,
                "malformed clearance cookie must fail",
            )
            assert_equal(
                request(port, "/check-web", {
                    "User-Agent": "Mozilla/5.0",
                    "X-PteroProtect-Original-URI": "/protected?cache=1",
                    "X-PteroProtect-Original-Method": "GET",
                }),
                401,
                "active runtime attack rule must require web challenge",
            )
            assert_equal(request(port, "/new", {"User-Agent": "curl/8.0"}), 401, "non-browser challenge issuance must fail")
            status, challenge = request_json(port, "/new?hc=4&dm=8&m=0&ct=1", {"User-Agent": BROWSER_UA})
            assert_equal(status, 200, "browser challenge issuance must succeed")
            nonce = str(challenge.get("nonce") or "")
            if not nonce:
                raise AssertionError("challenge nonce missing")
            answer_key = str(challenge.get("answer_key") or "answer")
            for expected_left in (2, 1):
                status, body = post_json(port, "/verify-math", {"nonce": nonce, answer_key: "-999"})
                assert_equal(status, 401, "wrong math answer must be rejected")
                assert_equal(int(body.get("attempts_left", -1)), expected_left, "wrong math answer must decrement attempts")
            status, body = post_json(port, "/verify-math", {"nonce": nonce, answer_key: "-999"})
            assert_equal(status, 401, "exhausted math attempts must be rejected")
            assert_equal(str(body.get("error") or ""), "math_attempts_exceeded", "exhausted math attempts must report the limit")
            assert_equal(int(body.get("attempts_left", -1)), 0, "exhausted math attempts must report zero left")
            status, body = post_json(port, "/verify-math", {"nonce": nonce, answer_key: "-999"})
            assert_equal(status, 401, "exhausted nonce must be rejected")
            assert_equal(str(body.get("error") or ""), "nonce_invalid", "exhausted nonce must be invalidated")
        finally:
            stderr = stop_guard(proc)
        if "runtime_attack_rule_challenge" not in stderr:
            raise AssertionError(f"runtime attack rule challenge was not logged; stderr={stderr[-2000:]}")

        proc, port, _attack_rules = start_guard(root, False)
        try:
            assert_equal(request(port, "/check"), 204, "disabled challenge check should pass")
            assert_equal(request(port, "/page?rd=/"), 204, "disabled challenge page should not redirect-loop")
        finally:
            stop_guard(proc)

    print("challenge_guard session tests ok")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
