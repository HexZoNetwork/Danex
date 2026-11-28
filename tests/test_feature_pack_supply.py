#!/usr/bin/env python3
import json
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from feature_pack import supply
from feature_pack.common import Context


def check(name, condition, detail=None):
    if not condition:
        raise SystemExit(f"FAIL {name}: {detail}")
    print(f"PASS {name}")


with tempfile.TemporaryDirectory(prefix="danex-supply-") as temp:
    root = Path(temp)

    tree = root / "tree"
    tree.mkdir()
    (tree / "composer.lock").write_text(json.dumps({"packages": [{"name": "vendor/pkg", "version": "1.2.3"}]}))
    (tree / "package-lock.json").write_text(json.dumps({"packages": {"node_modules/left-pad": {"version": "1.3.0"}}}))
    (tree / "requirements.txt").write_text("requests==2.31.0\n")
    plan = supply.cmd_sbom(Context("sbom", root / "state", input=str(tree), output=str(root / "sbom.json")))
    check("sbom plan", plan["ok"] is True and plan["dry_run"] is True and not (root / "sbom.json").exists())
    sbom = supply.cmd_sbom(Context("sbom", root / "state", input=str(tree), output=str(root / "sbom.json"), apply=True))
    check("sbom", sbom["components"] == 3 and (root / "sbom.json").exists())
    check("sbom format", json.loads((root / "sbom.json").read_text())["bomFormat"] == "CycloneDX")

    artifact = root / "release.tar.gz"
    artifact.write_bytes(b"release")
    private = root / "private.pem"
    public = root / "public.pem"
    subprocess.run(["openssl", "genrsa", "-out", str(private), "2048"], check=True, capture_output=True)
    subprocess.run(["openssl", "rsa", "-in", str(private), "-pubout", "-out", str(public)], check=True, capture_output=True)
    plan = supply.cmd_signed_release(Context("signed-release", root / "state", action="sign", input=str(artifact), value=str(private), target=str(root / "release.sig")))
    check("signed-release plan", plan["ok"] is True and plan["dry_run"] is True and not (root / "release.sig").exists())
    signed = supply.cmd_signed_release(Context("signed-release", root / "state", action="sign", input=str(artifact), value=str(private), target=str(root / "release.sig"), apply=True))
    check("signed-release sign", signed["ok"] is True and (root / "release.sig").exists())
    verified = supply.cmd_signed_release(Context("signed-release", root / "state", action="verify", input=str(artifact), value=str(public), target=str(root / "release.sig")))
    check("signed-release verify", verified["ok"] is True)
    artifact.write_bytes(b"tampered")
    tampered = supply.cmd_signed_release(Context("signed-release", root / "state", action="verify", input=str(artifact), value=str(public), target=str(root / "release.sig")))
    check("signed-release tamper", tampered["ok"] is False)

    (root / "composer.lock").write_text(json.dumps({"packages": [{"name": "vendor/pkg", "version": "1.2.3"}, {"name": "vendor/safe", "version": "2.1.0"}]}))
    (root / "advisories.json").write_text(json.dumps({"advisories": [{"package": "vendor/pkg", "affected": "<2.0.0", "id": "ADV-1", "severity": "high"}]}))
    watched = supply.cmd_dependency_watch(Context("dependency-watch", root / "state", input=str(root / "composer.lock"), value=str(root / "advisories.json")))
    check("dependency-watch", watched["count"] == 1 and watched["findings"][0]["package"] == "vendor/pkg")

    (root / "clean.txt").write_text("hello\n")
    clean = supply.cmd_secret_scan_ci(Context("secret-scan-ci", root / "state", input=str(root / "clean.txt")))
    check("secret-scan clean", clean["ok"] is True)
    (root / "dirty.txt").write_text("AKIA" + "IOSFODNN7EXAMPLE\n-----BEGIN " + "RSA PRIVATE KEY-----\n")
    dirty = supply.cmd_secret_scan_ci(Context("secret-scan-ci", root / "state", input=str(root / "dirty.txt")))
    check("secret-scan dirty", dirty["ok"] is False and len(dirty["findings"]) >= 2)

    (root / "left.json").write_text(json.dumps({"a": 1, "b": {"c": 2}, "list": [1, 2]}))
    (root / "right.json").write_text(json.dumps({"a": 1, "b": {"c": 3}, "list": [1, 2, 3], "new": True}))
    diff = supply.cmd_config_diff(Context("config-diff", root / "state", input=f"{root / 'left.json'},{root / 'right.json'}"))
    check("config-diff", diff["count"] == 3 and any(item["change"] == "added" for item in diff["changes"]))

    (root / "nginx.conf").write_text("ssl_protocols TLSv1 TLSv1.2;\nserver_tokens on;\n")
    lint = supply.cmd_policy_lint(Context("policy-lint", root / "state", input=str(root / "nginx.conf")))
    check("policy-lint", lint["count"] >= 2 and not lint["clean"])

    plan = supply.cmd_docker_cleanup(Context("docker-cleanup", root / "state"))
    check("docker-cleanup plan", plan["ok"] is True and plan["command"].startswith("docker system prune"))
    refused = supply.cmd_docker_cleanup(Context("docker-cleanup", root / "state", apply=True, value="no"))
    check("docker-cleanup refused", refused["ok"] is False)

    (root / "images.json").write_text(json.dumps([
        {"RepoTags": ["ghcr.io/danex/panel:1.0"], "RepoDigests": ["ghcr.io/danex/panel@sha256:abc"]},
        {"RepoTags": ["unknown:latest"], "RepoDigests": []},
    ]))
    images = supply.cmd_image_guard(Context("image-guard", root / "state", input=str(root / "images.json"), value='{"allowlist": ["ghcr.io/danex/"]}'))
    check("image-guard", images["count"] == 1 and "no repo digest" in images["findings"][0]["reasons"])

print("ALL FEATURE PACK SUPPLY TESTS PASSED")
