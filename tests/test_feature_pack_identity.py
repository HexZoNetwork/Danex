#!/usr/bin/env python3
"""Regression checks for the Identity feature pack module."""

from __future__ import annotations

import base64
import csv
import json
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.feature_pack import identity  # noqa: E402
from scripts.feature_pack.common import Context, FeatureError, now_iso  # noqa: E402

PASSES = 0


def pass_line(name: str) -> None:
    global PASSES
    PASSES += 1
    print(f"PASS {name}")


def require(name: str, condition: bool) -> None:
    if not condition:
        raise AssertionError(name)


def make_ctx(state: Path, feature: str, **kwargs) -> Context:
    return Context(feature=feature, state_dir=Path(state), **kwargs)


def write_json(path: Path, data) -> None:
    path.write_text(json.dumps(data), encoding="utf-8")


def expect_error(name: str, func) -> None:
    try:
        func()
    except FeatureError:
        return
    raise AssertionError(name)


def test_passkey(base: Path) -> None:
    state = base / "state"
    private_key = base / "private.pem"
    public_key = base / "public.pem"
    subprocess.run(
        ["openssl", "genpkey", "-algorithm", "RSA", "-pkeyopt", "rsa_keygen_bits:2048", "-out", str(private_key)],
        check=True,
        capture_output=True,
    )
    subprocess.run(
        ["openssl", "pkey", "-in", str(private_key), "-pubout", "-out", str(public_key)],
        check=True,
        capture_output=True,
    )
    plan = identity.cmd_passkey(make_ctx(state, "passkey", action="challenge", apply=False))
    require("passkey dry-run challenge returns a plan", plan.get("dry_run") is True)
    issued = identity.cmd_passkey(make_ctx(state, "passkey", action="challenge", apply=True, target="admin"))
    require("passkey challenge issued", issued["ok"] and bool(issued.get("challenge")))
    challenge_file = base / "challenge.txt"
    challenge_file.write_text(str(issued["challenge"]), encoding="utf-8")
    signature_file = base / "signature.bin"
    subprocess.run(
        ["openssl", "dgst", "-sha256", "-sign", str(private_key), "-out", str(signature_file), str(challenge_file)],
        check=True,
        capture_output=True,
    )
    signature = base64.b64encode(signature_file.read_bytes()).decode("ascii")
    verify_input = base / "verify.json"
    write_json(verify_input, {"public_key": str(public_key), "signature": signature})
    verified = identity.cmd_passkey(
        make_ctx(state, "passkey", action="verify", input=str(verify_input), apply=True)
    )
    require("passkey verifies a valid signature", verified["ok"] and verified.get("verified") is True)
    replayed = identity.cmd_passkey(
        make_ctx(state, "passkey", action="verify", input=str(verify_input), apply=True)
    )
    require("passkey challenge is one-time", not replayed["ok"])
    identity.cmd_passkey(make_ctx(state, "passkey", action="challenge", apply=True))
    bad_input = base / "bad.json"
    write_json(bad_input, {"public_key": str(public_key), "signature": base64.b64encode(b"not-a-signature").decode()})
    rejected = identity.cmd_passkey(
        make_ctx(state, "passkey", action="verify", input=str(bad_input), apply=True)
    )
    require("passkey rejects a bad signature", not rejected["ok"] and rejected.get("verified") is False)
    identity.cmd_passkey(make_ctx(state, "passkey", action="challenge", apply=True))
    value_input = base / "value.json"
    challenge_file.write_text(
        json.loads((state / "passkey_challenge.json").read_text(encoding="utf-8"))["challenge"],
        encoding="utf-8",
    )
    subprocess.run(
        ["openssl", "dgst", "-sha256", "-sign", str(private_key), "-out", str(signature_file), str(challenge_file)],
        check=True,
        capture_output=True,
    )
    write_json(value_input, {"signature": base64.b64encode(signature_file.read_bytes()).decode("ascii")})
    value_verified = identity.cmd_passkey(
        make_ctx(state, "passkey", action="verify", input=str(value_input), value=str(public_key), apply=True)
    )
    require("passkey accepts the public key through --value", value_verified["ok"])
    pass_line("passkey")


def test_session_guard(base: Path) -> None:
    state = base / "state"
    payload = base / "session.json"
    write_json(payload, {"ip": "203.0.113.9", "user_agent": "Mozilla/5.0"})
    plan = identity.cmd_session_guard(
        make_ctx(state, "session-guard", action="fingerprint", input=str(payload))
    )
    require(
        "session guard plans key init",
        plan.get("dry_run") is True and not (state / "session_guard.secret").exists(),
    )
    first = identity.cmd_session_guard(
        make_ctx(state, "session-guard", action="fingerprint", input=str(payload), apply=True)
    )
    second = identity.cmd_session_guard(
        make_ctx(state, "session-guard", action="fingerprint", input=str(payload))
    )
    require("session fingerprint is stable", first["ok"] and first["fingerprint"] == second["fingerprint"])
    verify_payload = base / "verify.json"
    write_json(
        verify_payload,
        {"ip": "203.0.113.9", "user_agent": "Mozilla/5.0", "fingerprint": first["fingerprint"]},
    )
    matched = identity.cmd_session_guard(
        make_ctx(state, "session-guard", action="verify", input=str(verify_payload))
    )
    require("session fingerprint matches", matched["ok"] and matched.get("matched") is True)
    write_json(
        verify_payload,
        {"ip": "198.51.100.7", "user_agent": "Mozilla/5.0", "fingerprint": first["fingerprint"]},
    )
    mismatch = identity.cmd_session_guard(
        make_ctx(state, "session-guard", action="verify", input=str(verify_payload))
    )
    require("session fingerprint mismatch fails", not mismatch["ok"] and mismatch.get("matched") is False)
    pass_line("session-guard")


def test_access_review(base: Path) -> None:
    state = base / "state"
    payload = base / "access.json"
    write_json(
        payload,
        {
            "users": [
                {
                    "name": "alice",
                    "role": "admin",
                    "mfa": False,
                    "last_used": "2020-01-01T00:00:00Z",
                },
                {"name": "bob", "role": "user", "mfa": True, "last_used": now_iso()},
            ],
            "keys": [
                {
                    "id": "k1",
                    "owner": "alice",
                    "scopes": ["admin", "read"],
                    "last_used": "2021-01-01T00:00:00Z",
                }
            ],
        },
    )
    output = base / "review.csv"
    result = identity.cmd_access_review(
        make_ctx(state, "access-review", input=str(payload), output=str(output), apply=True)
    )
    require("access review succeeds", result["ok"] and result["admins"] == 1 and result["keys"] == 1)
    require("access review writes CSV", output.exists())
    with output.open("r", encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    require("access review lists every subject", len(rows) == 3)
    admin_rows = [row for row in rows if row["type"] == "admin"]
    key_rows = [row for row in rows if row["type"] == "key"]
    require("access review marks admins", len(admin_rows) == 1 and admin_rows[0]["subject"] == "alice")
    require("access review notes MFA risk", "MFA" in admin_rows[0]["risk"])
    require("access review notes stale use", "stale" in admin_rows[0]["risk"])
    require("access review marks keys", len(key_rows) == 1 and key_rows[0]["scopes"] == "admin,read")
    require("access review notes key risk", "broad scope" in key_rows[0]["risk"])
    bad = base / "bad.json"
    write_json(bad, {"users": "nope", "keys": []})
    expect_error(
        "access review rejects malformed users",
        lambda: identity.cmd_access_review(make_ctx(state, "access-review", input=str(bad))),
    )
    pass_line("access-review")


def test_two_person_rule(base: Path) -> None:
    state = base / "state"
    empty = identity.cmd_two_person_rule(make_ctx(state, "two-person-rule", action="status"))
    require(
        "two-person empty status creates no database",
        empty.get("count") == 0 and not (state / "approvals.db").exists(),
    )
    request_input = base / "request.json"
    write_json(
        request_input,
        {"action": "reboot", "subject": "server-1", "requester": "alice", "reason": "maintenance"},
    )
    plan = identity.cmd_two_person_rule(
        make_ctx(state, "two-person-rule", action="request", input=str(request_input), apply=False)
    )
    require("two-person request dry-run", plan.get("dry_run") is True)
    requested = identity.cmd_two_person_rule(
        make_ctx(state, "two-person-rule", action="request", input=str(request_input), apply=True)
    )
    require("two-person request created", requested["ok"] and requested.get("id"))
    request_id = requested["id"]
    status = identity.cmd_two_person_rule(
        make_ctx(state, "two-person-rule", action="status", target=request_id)
    )
    require("two-person starts pending", status["status"] == "pending" and status["remaining"] == 2)
    approve_input = base / "approve.json"
    write_json(approve_input, {"approver": "bob"})
    first_vote = identity.cmd_two_person_rule(
        make_ctx(state, "two-person-rule", action="approve", target=request_id, input=str(approve_input), apply=True)
    )
    require("two-person first vote pending", first_vote["ok"] and first_vote["status"] == "pending")
    duplicate = identity.cmd_two_person_rule(
        make_ctx(state, "two-person-rule", action="approve", target=request_id, input=str(approve_input), apply=True)
    )
    require("two-person rejects duplicate approver", not duplicate["ok"])
    write_json(approve_input, {"approver": "alice"})
    self_vote = identity.cmd_two_person_rule(
        make_ctx(state, "two-person-rule", action="approve", target=request_id, input=str(approve_input), apply=True)
    )
    require("two-person rejects self approval", not self_vote["ok"])
    write_json(approve_input, {"approver": "carol"})
    second_vote = identity.cmd_two_person_rule(
        make_ctx(state, "two-person-rule", action="approve", target=request_id, input=str(approve_input), apply=True)
    )
    require("two-person approves with two distinct approvers", second_vote["ok"] and second_vote["status"] == "approved")
    final = identity.cmd_two_person_rule(
        make_ctx(state, "two-person-rule", action="status", target=request_id)
    )
    require("two-person status shows both votes", final["status"] == "approved" and final["approvals"] == ["bob", "carol"])
    expired = identity.cmd_two_person_rule(
        make_ctx(
            state,
            "two-person-rule",
            action="request",
            input=str(request_input),
            expires="0s",
            apply=True,
        )
    )
    require("two-person expired request created", expired["ok"])
    expired_vote = identity.cmd_two_person_rule(
        make_ctx(state, "two-person-rule", action="approve", target=expired["id"], input=str(approve_input), apply=True)
    )
    require("two-person rejects expired request", not expired_vote["ok"])
    missing = identity.cmd_two_person_rule(
        make_ctx(state, "two-person-rule", action="approve", target="does-not-exist", input=str(approve_input), apply=True)
    )
    require("two-person rejects unknown request", not missing["ok"])
    pass_line("two-person-rule")


def test_impersonation_guard(base: Path) -> None:
    state = base / "state"
    payload = base / "issue.json"
    write_json(payload, {"subject": "user-7", "actor": "admin-1", "reason": "ticket-42", "expires": "1h"})
    plan = identity.cmd_impersonation_guard(
        make_ctx(state, "impersonation-guard", action="issue", input=str(payload), apply=False)
    )
    require("impersonation issue dry-run", plan.get("dry_run") is True)
    issued = identity.cmd_impersonation_guard(
        make_ctx(state, "impersonation-guard", action="issue", input=str(payload), apply=True)
    )
    require("impersonation token issued", issued["ok"] and issued.get("token"))
    token = issued["token"]
    verified = identity.cmd_impersonation_guard(
        make_ctx(state, "impersonation-guard", action="verify", value=token)
    )
    require(
        "impersonation token verifies",
        verified["ok"] and verified["subject"] == "user-7" and verified["reason"] == "ticket-42",
    )
    tampered = token[:-1] + ("0" if token[-1] != "0" else "1")
    rejected = identity.cmd_impersonation_guard(
        make_ctx(state, "impersonation-guard", action="verify", value=tampered)
    )
    require("impersonation rejects tampering", not rejected["ok"])
    malformed = identity.cmd_impersonation_guard(
        make_ctx(state, "impersonation-guard", action="verify", value="not-a-token")
    )
    require("impersonation rejects malformed tokens", not malformed["ok"])
    write_json(payload, {"subject": "user-7", "actor": "admin-1", "reason": "expired", "expires": "0s"})
    expired = identity.cmd_impersonation_guard(
        make_ctx(state, "impersonation-guard", action="issue", input=str(payload), apply=True)
    )
    expired_verify = identity.cmd_impersonation_guard(
        make_ctx(state, "impersonation-guard", action="verify", value=expired["token"])
    )
    require("impersonation rejects expired tokens", not expired_verify["ok"] and expired_verify.get("expired") is True)
    pass_line("impersonation-guard")


def test_support_pin(base: Path) -> None:
    state = base / "state"
    plan = identity.cmd_support_pin(
        make_ctx(state, "support-pin", action="issue", target="alice", apply=False)
    )
    require("support pin issue dry-run", plan.get("dry_run") is True)
    issued = identity.cmd_support_pin(
        make_ctx(state, "support-pin", action="issue", target="alice", apply=True)
    )
    require("support pin issued", issued["ok"] and len(issued["pin"]) == 6 and issued["pin"].isdigit())
    pin = issued["pin"]
    state_text = (state / "support_pins.json").read_text(encoding="utf-8")
    require("support pin stores only a hash", pin not in state_text)
    wrong = "000000" if pin != "000000" else "111111"
    rejected = identity.cmd_support_pin(
        make_ctx(state, "support-pin", action="verify", target="alice", value=wrong)
    )
    require("support pin rejects a wrong pin", not rejected["ok"] and rejected["attempts_remaining"] >= 0)
    verified = identity.cmd_support_pin(
        make_ctx(state, "support-pin", action="verify", target="alice", value=pin)
    )
    require("support pin verifies", verified["ok"] and verified.get("verified") is True)
    replay = identity.cmd_support_pin(
        make_ctx(state, "support-pin", action="verify", target="alice", value=pin)
    )
    require("support pin is one-time", not replay["ok"])
    expired = identity.cmd_support_pin(
        make_ctx(state, "support-pin", action="issue", target="bob", expires="0s", apply=True)
    )
    expired_verify = identity.cmd_support_pin(
        make_ctx(state, "support-pin", action="verify", target="bob", value=expired["pin"])
    )
    require("support pin rejects expired pins", not expired_verify["ok"] and expired_verify.get("expired") is True)
    locked_issue = identity.cmd_support_pin(
        make_ctx(state, "support-pin", action="issue", target="carol", apply=True, input=None)
    )
    locked_pin = locked_issue["pin"]
    locked_wrong = "000000" if locked_pin != "000000" else "111111"
    last = None
    for _ in range(5):
        last = identity.cmd_support_pin(
            make_ctx(state, "support-pin", action="verify", target="carol", value=locked_wrong)
        )
    require("support pin locks after repeated failures", not last["ok"] and last.get("locked") is True)
    locked_correct = identity.cmd_support_pin(
        make_ctx(state, "support-pin", action="verify", target="carol", value=locked_pin)
    )
    require("support pin refuses a locked pin", not locked_correct["ok"] and locked_correct.get("locked") is True)
    pass_line("support-pin")


def test_api_keys(base: Path) -> None:
    state = base / "state"
    payload = base / "issue.json"
    write_json(payload, {"name": "ci", "subject": "alice", "scopes": ["read", "write"], "expires": "1h"})
    plan = identity.cmd_api_keys(
        make_ctx(state, "api-keys", action="issue", input=str(payload), apply=False)
    )
    require("api key issue dry-run", plan.get("dry_run") is True)
    issued = identity.cmd_api_keys(
        make_ctx(state, "api-keys", action="issue", input=str(payload), apply=True)
    )
    require("api key issued", issued["ok"] and issued["key"].startswith("dnx_"))
    key = issued["key"]
    secret = key.split("_", 2)[2]
    state_text = (state / "api_keys.json").read_text(encoding="utf-8")
    require("api key stores only a hash", secret not in state_text and key not in state_text)
    scope_input = base / "scope.json"
    write_json(scope_input, {"scope": "read"})
    verified = identity.cmd_api_keys(
        make_ctx(state, "api-keys", action="verify", input=str(scope_input), value=key)
    )
    require("api key verifies", verified["ok"] and verified["valid"] is True)
    write_json(scope_input, {"scope": "admin"})
    denied = identity.cmd_api_keys(
        make_ctx(state, "api-keys", action="verify", input=str(scope_input), value=key)
    )
    require("api key denies a missing scope", not denied["ok"] and denied.get("missing_scope") == "admin")
    tampered = key[:-1] + ("A" if key[-1] != "A" else "B")
    rejected = identity.cmd_api_keys(
        make_ctx(state, "api-keys", action="verify", value=tampered)
    )
    require("api key rejects tampering", not rejected["ok"])
    listed = identity.cmd_api_keys(
        make_ctx(state, "api-keys", action="list", target="alice")
    )
    require("api key list returns the key", listed["ok"] and listed["count"] == 1)
    require("api key list omits hashes", "hash" not in listed["keys"][0])
    write_json(payload, {"name": "expired", "subject": "bob", "scopes": ["read"], "expires": "0s"})
    expired = identity.cmd_api_keys(
        make_ctx(state, "api-keys", action="issue", input=str(payload), apply=True)
    )
    expired_verify = identity.cmd_api_keys(
        make_ctx(state, "api-keys", action="verify", value=expired["key"])
    )
    require("api key rejects expired keys", not expired_verify["ok"] and expired_verify.get("expired") is True)
    malformed = identity.cmd_api_keys(
        make_ctx(state, "api-keys", action="verify", value="dnx_bad")
    )
    require("api key rejects malformed keys", not malformed["ok"])
    pass_line("api-keys")


def test_break_glass_audit(base: Path) -> None:
    state = base / "state"
    first = base / "session-1.txt"
    second = base / "session-2.txt"
    first.write_text("first break-glass session\n", encoding="utf-8")
    second.write_text("second break-glass session\n", encoding="utf-8")
    plan = identity.cmd_break_glass_audit(
        make_ctx(state, "break-glass-audit", action="record", input=str(first), apply=False)
    )
    require("break-glass record dry-run", plan.get("dry_run") is True)
    empty = identity.cmd_break_glass_audit(
        make_ctx(state, "break-glass-audit", action="verify")
    )
    require("break-glass empty chain verifies", empty["ok"] and empty["records"] == 0)
    recorded = identity.cmd_break_glass_audit(
        make_ctx(state, "break-glass-audit", action="record", input=str(first), target="admin-1", value="incident-9", apply=True)
    )
    require("break-glass first record", recorded["ok"] and recorded["seq"] == 0)
    second_record = identity.cmd_break_glass_audit(
        make_ctx(state, "break-glass-audit", action="record", input=str(second), target="admin-1", apply=True)
    )
    require("break-glass chains records", second_record["seq"] == 1 and second_record["prev"] == recorded["hash"])
    verified = identity.cmd_break_glass_audit(
        make_ctx(state, "break-glass-audit", action="verify")
    )
    require("break-glass chain verifies", verified["ok"] and verified["records"] == 2)
    chain_path = state / "break_glass_chain.jsonl"
    lines = chain_path.read_text(encoding="utf-8").splitlines()
    tampered = json.loads(lines[0])
    tampered["transcript_sha256"] = "0" * 64
    lines[0] = json.dumps(tampered, sort_keys=True)
    chain_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    broken = identity.cmd_break_glass_audit(
        make_ctx(state, "break-glass-audit", action="verify")
    )
    require("break-glass detects tampering", not broken["ok"] and broken.get("broken_at") == 0)
    missing = base / "missing.txt"
    expect_error(
        "break-glass rejects missing transcripts",
        lambda: identity.cmd_break_glass_audit(
            make_ctx(state, "break-glass-audit", action="record", input=str(missing), apply=True)
        ),
    )
    pass_line("break-glass-audit")


def main() -> int:
    tests = [
        ("passkey", test_passkey),
        ("session-guard", test_session_guard),
        ("access-review", test_access_review),
        ("two-person-rule", test_two_person_rule),
        ("impersonation-guard", test_impersonation_guard),
        ("support-pin", test_support_pin),
        ("api-keys", test_api_keys),
        ("break-glass-audit", test_break_glass_audit),
    ]
    for name, func in tests:
        with tempfile.TemporaryDirectory(prefix=f"danex-identity-{name}-") as tmp:
            func(Path(tmp))
    require("all identity commands are registered", set(identity.COMMANDS) == {name for name, _ in tests})
    print(f"{PASSES} identity feature pack checks passed")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except AssertionError as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        sys.exit(1)
