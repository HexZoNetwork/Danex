#!/usr/bin/env python3
from __future__ import annotations

import http.client
import json
import os
import pathlib
import re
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


def request_raw(port: int, method: str, path: str, payload: dict | None = None,
                ua: str = BROWSER_UA, extra_headers: dict | None = None) -> tuple[int, dict, str, dict]:
    headers = {"User-Agent": ua}
    if extra_headers:
        headers.update(extra_headers)
    body = None
    if payload is not None:
        body = json.dumps(payload)
        headers["Content-Type"] = "application/json"
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=3)
    try:
        conn.request(method, path, body=body, headers=headers)
        resp = conn.getresponse()
        text = resp.read().decode("utf-8", errors="replace")
        headers_out = {k.lower(): v for k, v in resp.getheaders()}
        try:
            parsed = json.loads(text or "{}")
        except json.JSONDecodeError:
            parsed = {}
        return int(resp.status), parsed, text, headers_out
    finally:
        conn.close()


def get_json(port: int, path: str, extra_headers: dict | None = None) -> tuple[int, dict, dict]:
    status, parsed, _text, headers = request_raw(port, "GET", path, extra_headers=extra_headers)
    return status, parsed, headers


def post_json(port: int, path: str, payload: dict, extra_headers: dict | None = None) -> tuple[int, dict]:
    status, parsed, _text, _headers = request_raw(port, "POST", path, payload, extra_headers=extra_headers)
    return status, parsed


def wait_until_unbanned(port: int, path: str, timeout: float = 10.0) -> tuple[int, dict, dict]:
    deadline = time.monotonic() + timeout
    status, body, headers = 429, {}, {}
    while time.monotonic() < deadline:
        status, body, headers = get_json(port, path)
        if status != 429 or body.get("error") != "challenge_banned":
            return status, body, headers
        time.sleep(0.1)
    return status, body, headers


def wait_ready(port: int) -> None:
    deadline = time.time() + 5
    while time.time() < deadline:
        try:
            status, _body, _headers = get_json(port, "/health")
            if status in (200, 204):
                return
        except Exception:
            pass
        time.sleep(0.05)
    raise RuntimeError("challenge_guard did not start")


def start_guard(root: pathlib.Path, overrides: dict) -> tuple[subprocess.Popen, int, pathlib.Path]:
    port = free_port()
    log_path = root / f"challenge-abuse-{port}.log"
    config = root / f"config-{port}.json"
    network = {
        "waf_challenge_enabled": True,
        "waf_challenge_bind": "127.0.0.1",
        "waf_challenge_port": port,
        "waf_challenge_secret": "PteroProtect-Test-Only-Secret-9f3K2mQ7",
        "waf_challenge_type": 1,
        "provider_token_gate_enabled": False,
        "runtime_attack_rules_enabled": False,
        "waf_challenge_abuse_log": str(log_path),
        "waf_challenge_abuse_state_file": str(root / f"challenge-abuse-state-{port}.tsv"),
    }
    network.update(overrides)
    config.write_text(json.dumps({
        "database": {"host": "127.0.0.1", "user": "", "password": "", "name": ""},
        "network": network,
    }), encoding="utf-8")
    env = os.environ.copy()
    env["PTEROPROTECT_CONFIG_PATH"] = str(config)
    proc = subprocess.Popen([str(BINARY)], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    wait_ready(port)
    return proc, port, log_path


def stop_guard(proc: subprocess.Popen) -> None:
    proc.terminate()
    try:
        proc.wait(timeout=3)
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.wait(timeout=3)


def assert_equal(actual: object, expected: object, message: str) -> None:
    if actual != expected:
        raise AssertionError(f"{message}: expected {expected}, got {actual}")


def assert_static_hardening() -> None:
    source = (ROOT / "src/challenge_guard.cpp").read_text(encoding="utf-8")
    if "if (rec.click_verified) return true;" in source:
        raise AssertionError("behavior_pass must not bypass behavior checks after click verification")
    if "if (rec.click_verified) return pointer_moves >= 1 || touch_moves >= 1 || scroll_count >= 1 || key_count >= 1;" not in source:
        raise AssertionError("click verification must still require basic pointer/touch evidence")
    if "touchstart',e=>{tm++;},{passive:true});" not in source.replace("\\'", "'"):
        raise AssertionError("touch-only clients must record touchstart as behavior evidence")
    if "static std::string abuse_key_for(const Settings& s, const std::string& ip)" not in source:
        raise AssertionError("abuse tracking must normalize IPv6 addresses to a shared prefix")
    if "ip_prefix_of(ip, 32, s.session_ip_prefix_v6)" not in source:
        raise AssertionError("abuse tracking must group IPv6 clients by session prefix")
    if "load_abuse_state(s);" not in source or "persist_abuse_state_locked(s);" not in source:
        raise AssertionError("challenge abuse bans must persist across restarts")
    if "std::atomic<std::time_t> g_last_abuse_cleanup{0};" not in source:
        raise AssertionError("abuse-map cleanup must be amortized instead of scanning on every request")
    if "std::atomic<std::time_t> g_last_nonce_cleanup{0};" not in source or "prune_session_capacity_locked" not in source:
        raise AssertionError("nonce and session cleanup must also be amortized and capacity-bounded")
    if 'if (client_hash.empty()) return false;' not in source:
        raise AssertionError("PoW verification must reject a missing client hash")
    if 'if (to_lower(trim(client_hash)) != calc_hash) return false;' not in source:
        raise AssertionError("PoW verification must reject a mismatched client hash")
    if "if (deduped.size() != expected.size()) return false;" not in source:
        raise AssertionError("pattern verification must require an exact sequence length")
    if not re.search(r"if \(deduped\.size\(\) != expected\.size\(\)\) return false;\s*return deduped == expected;", source):
        raise AssertionError("pattern verification must require an exact ordered sequence")
    if "window.addEventListener('pointermove',e=>trackPointer(e.clientX,e.clientY)" not in source:
        raise AssertionError("challenge page must track pointermove for behavior evidence")


def main() -> int:
    assert_static_hardening()
    if not BINARY.exists():
        print("challenge_guard abuse tests skipped: binary not built")
        return 0

    with tempfile.TemporaryDirectory() as tmp:
        root = pathlib.Path(tmp)

        # New-challenge churn triggers a temporary ban and writes abuse log.
        proc, port, log_path = start_guard(root, {
            "waf_challenge_new_limit_per_min": 2,
            "waf_challenge_abuse_fail_threshold": 20,
            "waf_challenge_abuse_window_sec": 60,
            "waf_challenge_abuse_ban_sec": 2,
            "waf_challenge_abuse_max_ban_sec": 4,
        })
        try:
            for i in range(2):
                status, body, _headers = get_json(port, "/new?hc=8&dm=8&m=0&ct=1")
                assert_equal(status, 200, f"new challenge #{i + 1} should succeed before churn limit")
                assert body.get("ok") is True
            status, body, headers = get_json(port, "/new?hc=8&dm=8&m=0&ct=1")
            assert_equal(status, 429, "new challenge over churn limit must be banned")
            assert_equal(body.get("error"), "challenge_banned", "churn ban error code")
            assert_equal(headers.get("retry-after"), "2", "churn ban Retry-After header")
            status, body, _headers = get_json(port, "/new?hc=8&dm=8&m=0&ct=1")
            assert_equal(status, 429, "banned client must remain blocked during ban")
            assert_equal(body.get("error"), "challenge_banned", "active ban error code")
            status, body, _headers = get_json(port, "/page?rd=/")
            assert_equal(status, 429, "banned client must also be blocked from challenge page")
            assert_equal(body.get("error"), "challenge_banned", "page ban error code")
            data = log_path.read_text(encoding="utf-8") if log_path.exists() else ""
            if "action=ban reason=challenge-abuse ip=127.0.0.1 duration=2 detail=new_churn" not in data:
                raise AssertionError(f"missing churn abuse log line: {data!r}")
            status, body, _headers = wait_until_unbanned(port, "/new?hc=8&dm=8&m=0&ct=1")
            assert_equal(status, 200, "ban should expire and allow a new challenge")
        finally:
            stop_guard(proc)

        # Repeated wrong answers trigger, then escalate, the ban.
        proc, port, log_path = start_guard(root, {
            "waf_challenge_new_limit_per_min": 100,
            "waf_challenge_abuse_fail_threshold": 3,
            "waf_challenge_abuse_window_sec": 60,
            "waf_challenge_abuse_ban_sec": 2,
            "waf_challenge_abuse_max_ban_sec": 4,
        })
        try:
            status, challenge, _headers = get_json(port, "/new?hc=8&dm=8&m=0&ct=1")
            assert_equal(status, 200, "issue challenge for failure ban test")
            nonce = str(challenge.get("nonce") or "")
            answer_key = str(challenge.get("answer_key") or "answer")
            if not nonce:
                raise AssertionError("challenge nonce missing")
            for i in range(3):
                status, body = post_json(port, "/verify-math", {"nonce": nonce, answer_key: "-999"})
                assert_equal(status, 401, f"wrong math answer #{i + 1} must be rejected")
            status, body, headers = get_json(port, "/new?hc=8&dm=8&m=0&ct=1")
            assert_equal(status, 429, "failure threshold must trigger challenge ban")
            assert_equal(body.get("error"), "challenge_banned", "failure ban error code")
            retry = int(headers.get("retry-after", "0"))
            if retry < 1 or retry > 2:
                raise AssertionError(f"unexpected first ban Retry-After: {retry}")
            data = log_path.read_text(encoding="utf-8") if log_path.exists() else ""
            if "ip=127.0.0.1" not in data or "detail=math_attempts_exceeded" not in data:
                raise AssertionError(f"missing failure-ban abuse log line: {data!r}")
            status, challenge, _headers = wait_until_unbanned(port, "/new?hc=8&dm=8&m=0&ct=1")
            assert_equal(status, 200, "failure ban should expire")
            nonce = str(challenge.get("nonce") or "")
            answer_key = str(challenge.get("answer_key") or "answer")
            status, _body = post_json(port, "/verify-math", {"nonce": nonce, answer_key: "-999"})
            assert_equal(status, 401, "post-expiry wrong answer rejected")
            status, body, headers = get_json(port, "/new?hc=8&dm=8&m=0&ct=1")
            assert_equal(status, 429, "repeat failure must escalate ban")
            assert_equal(body.get("error"), "challenge_banned", "escalated ban error code")
            retry = int(headers.get("retry-after", "0"))
            if retry < 3 or retry > 4:
                raise AssertionError(f"unexpected escalated ban Retry-After: {retry}")
        finally:
            stop_guard(proc)

        # IPv6 clients are banned at the /56 session-prefix level, not per single address.
        proc, port, log_path = start_guard(root, {
            "waf_challenge_new_limit_per_min": 100,
            "waf_challenge_abuse_fail_threshold": 3,
            "waf_challenge_abuse_window_sec": 60,
            "waf_challenge_abuse_ban_sec": 3,
            "waf_challenge_abuse_max_ban_sec": 3,
            "session_ip_prefix_v6": 56,
        })
        try:
            h1 = {"X-Real-IP": "2001:db8::1"}
            h2 = {"X-Real-IP": "2001:db8::2"}
            status, challenge, _headers = get_json(port, "/new?hc=8&dm=8&m=0&ct=1", h1)
            assert_equal(status, 200, "issue IPv6 challenge")
            nonce = str(challenge.get("nonce") or "")
            answer_key = str(challenge.get("answer_key") or "answer")
            for i in range(3):
                status, _body = post_json(port, "/verify-math", {"nonce": nonce, answer_key: "-999"}, h1)
                assert_equal(status, 401, f"IPv6 wrong answer #{i + 1} rejected")
            status, body, headers = get_json(port, "/new?hc=8&dm=8&m=0&ct=1", h2)
            assert_equal(status, 429, "IPv6 ban must cover other addresses in the same /56")
            assert_equal(body.get("error"), "challenge_banned", "IPv6 grouped ban error code")
            data = log_path.read_text(encoding="utf-8") if log_path.exists() else ""
            if "ip=2001:db8::1" not in data:
                raise AssertionError(f"missing IPv6 trigger IP in abuse log: {data!r}")
        finally:
            stop_guard(proc)

        # Bans survive a challenge_guard restart via the state file.
        state_path = root / "persistent-abuse-state.tsv"
        persist_overrides = {
            "waf_challenge_new_limit_per_min": 1,
            "waf_challenge_abuse_fail_threshold": 20,
            "waf_challenge_abuse_window_sec": 60,
            "waf_challenge_abuse_ban_sec": 10,
            "waf_challenge_abuse_max_ban_sec": 10,
            "waf_challenge_abuse_state_file": str(state_path),
        }
        proc, port, _log_path = start_guard(root, persist_overrides)
        try:
            status, _body, _headers = get_json(port, "/new?hc=8&dm=8&m=0&ct=1")
            assert_equal(status, 200, "first new challenge before persistence ban")
            status, body, _headers = get_json(port, "/new?hc=8&dm=8&m=0&ct=1")
            assert_equal(status, 429, "second new challenge triggers persistence ban")
            assert_equal(body.get("error"), "challenge_banned", "persistence ban error code")
        finally:
            stop_guard(proc)
        if not state_path.exists():
            raise AssertionError("challenge abuse state file was not persisted")
        proc, port, _log_path = start_guard(root, persist_overrides)
        try:
            status, body, _headers = get_json(port, "/new?hc=8&dm=8&m=0&ct=1")
            assert_equal(status, 429, "persisted ban must survive challenge_guard restart")
            assert_equal(body.get("error"), "challenge_banned", "restart ban error code")
        finally:
            stop_guard(proc)

    print("challenge_guard abuse tests ok")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
