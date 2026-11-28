#!/usr/bin/env python3
import hashlib
import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from feature_pack import abuse
from feature_pack.common import Context


def check(name, condition, detail=None):
    if not condition:
        raise SystemExit(f"FAIL {name}: {detail}")
    print(f"PASS {name}")


with tempfile.TemporaryDirectory(prefix="danex-abuse-") as temp:
    root = Path(temp)

    proof_ctx = Context("proof", root / "proof", value="1", expires="5m")
    plan = abuse.cmd_proof(proof_ctx)
    check("proof plan", plan["ok"] is True and plan["dry_run"] is True and not (root / "proof").exists())
    issued = abuse.cmd_proof(Context("proof", root / "proof", value="1", expires="5m", apply=True))
    nonce = issued["nonce"]
    solution = next(str(i) for i in range(10000) if hashlib.sha256(f"{nonce}:{i}".encode()).hexdigest().startswith("0"))
    check("proof challenge", issued["difficulty"] == 1 and len(nonce) == 32)
    (root / "proof.json").write_text(json.dumps({"nonce": nonce, "solution": solution}))
    verified = abuse.cmd_proof(Context("proof", root / "proof", action="verify", input=str(root / "proof.json")))
    check("proof verify", verified["ok"] is True)
    replay = abuse.cmd_proof(Context("proof", root / "proof", action="verify", input=str(root / "proof.json")))
    check("proof replay rejected", replay["ok"] is False)

    empty = abuse.cmd_reputation(Context("reputation", root / "rep", action="score", target="203.0.113.9"))
    check("reputation empty read creates no database", empty["score"] == 0 and not (root / "rep" / "reputation.db").exists())
    (root / "rep.json").write_text(json.dumps({"ip": "203.0.113.9", "asn": "AS64500", "delta": 2}))
    plan = abuse.cmd_reputation(Context("reputation", root / "rep", action="add", input=str(root / "rep.json")))
    check("reputation plan", plan["ok"] is True and plan["dry_run"] is True and not (root / "rep" / "reputation.db").exists())
    abuse.cmd_reputation(Context("reputation", root / "rep", action="add", input=str(root / "rep.json"), apply=True))
    scored = abuse.cmd_reputation(Context("reputation", root / "rep", action="score", target="203.0.113.9"))
    check("reputation score", scored["score"] > 0)
    top = abuse.cmd_reputation(Context("reputation", root / "rep", action="top"))
    check("reputation top", top["scores"][0]["ip"] == "203.0.113.9")

    honeypot = abuse.cmd_honeypot(Context("honeypot", root / "abuse"))
    check("honeypot render", "/.env" in honeypot["snippet"])
    log = root / "access.log"
    log.write_text('203.0.113.9 - - [01/Jan/2026:00:00:00 +0000] "GET /.env HTTP/1.1" 444 0 "-" "x"\n', encoding="utf-8")
    scanned = abuse.cmd_honeypot(Context("honeypot", root / "abuse", action="scan", input=str(log)))
    check("honeypot scan", scanned["count"] == 1)

    tarpit = abuse.cmd_tarpit(Context("tarpit", root / "abuse"))
    check("tarpit render", "maxretry = 6" in tarpit["snippet"])
    log.write_text("".join(f'203.0.113.9 - - [01/Jan/2026:00:00:0{i} +0000] "GET /wp-login.php HTTP/1.1" 404 0 "-" "x"\n' for i in range(6)), encoding="utf-8")
    offenders = abuse.cmd_tarpit(Context("tarpit", root / "abuse", action="scan", input=str(log), value='{"maxretry": 6}'))
    check("tarpit scan", offenders["count"] == 1)

    plan = abuse.cmd_allowlist(Context("allowlist", root / "abuse", action="issue", target="198.51.100.0/24", expires="1h"))
    check("allowlist plan", plan["ok"] is True and plan["dry_run"] is True and not (root / "abuse" / "allowlist.key").exists())
    issued_allow = abuse.cmd_allowlist(Context("allowlist", root / "abuse", action="issue", target="198.51.100.0/24", expires="1h", apply=True))
    valid = abuse.cmd_allowlist(Context("allowlist", root / "abuse", action="verify", value=issued_allow["token"]))
    check("allowlist verify", valid["ok"] is True)
    tampered_token = issued_allow["token"][:-1] + ("1" if issued_allow["token"].endswith("0") else "0")
    tampered = abuse.cmd_allowlist(Context("allowlist", root / "abuse", action="verify", value=tampered_token))
    check("allowlist tamper rejected", tampered["ok"] is False)
    rendered_allow = abuse.cmd_allowlist(Context("allowlist", root / "abuse", action="render"))
    check("allowlist render", "198.51.100.0/24 1;" in rendered_allow["snippet"])

    (root / "bot.json").write_text(json.dumps({"ip": "66.249.66.1", "mapping": {"66.249.66.1": "crawl-66-249-66-1.googlebot.com"}}))
    bot = abuse.cmd_bot_pass(Context("bot-pass", root / "abuse", input=str(root / "bot.json"), target="66.249.66.1"))
    check("bot-pass verified", bot["ok"] is True)
    (root / "bot.json").write_text(json.dumps({"ip": "66.249.66.1", "mapping": {"66.249.66.1": "evil.example"}}))
    bot = abuse.cmd_bot_pass(Context("bot-pass", root / "abuse", input=str(root / "bot.json"), target="66.249.66.1"))
    check("bot-pass rejected", bot["ok"] is False)

    (root / "samples.jsonl").write_text(
        "".join(json.dumps({"ts": i / 10.0, "key": "1.2.3.4"}) + "\n" for i in range(4)),
        encoding="utf-8",
    )
    simulated = abuse.cmd_rate_simulator(Context("rate-simulator", root / "abuse", input=str(root / "samples.jsonl"), value='{"rate": 0.1, "burst": 1}'))
    check("rate-simulator", simulated["allowed"] == 1 and simulated["blocked"] == 3)

    (root / "waf.json").write_text(json.dumps({
        "routes": [{"path": "/login", "methods": ["GET"]}, {"path": "/api/upload", "methods": ["POST"]}],
        "rules": [{"id": "login", "path": "^/login$", "methods": ["GET"]}],
    }))
    score = abuse.cmd_waf_score(Context("waf-score", root / "abuse", input=str(root / "waf.json")))
    check("waf-score", score["covered"] == 1 and score["total"] == 2 and score["score"] == 50.0)

print("ALL FEATURE PACK ABUSE TESTS PASSED")
