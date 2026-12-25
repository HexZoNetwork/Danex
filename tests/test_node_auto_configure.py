#!/usr/bin/env python3
from __future__ import annotations

import base64
import hashlib
import pathlib
import shutil
import subprocess
import tempfile

ROOT = pathlib.Path(__file__).resolve().parents[1]
BUILDER = ROOT / "panel_overrides/app/Services/Nodes/AutoConfigure/RemoteScriptBuilder.php"
PROVISIONER = ROOT / "panel_overrides/app/Services/Nodes/AutoConfigure/RemoteProvisioner.php"
JOB = ROOT / "panel_overrides/app/Jobs/Nodes/ExecuteNodeAutoConfigureJob.php"
REQUEST = ROOT / "panel_overrides/app/Http/Requests/Admin/Nodes/StartAutoConfigureRequest.php"
VIEW = ROOT / "panel_overrides/resources/views/admin/nodes/auto-configure.blade.php"

SAMPLE_YAML = """debug: false
uuid: 11111111-1111-1111-1111-111111111111
token_id: abc
token: secret-token
api:
  host: 0.0.0.0
  port: 8080
  ssl:
    enabled: false
    cert: /etc/letsencrypt/live/node.example.com/fullchain.pem
    key: /etc/letsencrypt/live/node.example.com/privkey.pem
  upload_limit: 100
system:
  data: /var/lib/pterodactyl/volumes
  sftp:
    bind_port: 2022
allowed_mounts: []
remote: https://panel.example.com
"""


def run(cmd: list[str], **kwargs) -> subprocess.CompletedProcess[str]:
    return subprocess.run(cmd, check=True, capture_output=True, text=True, **kwargs)


def assert_contains(text: str, needle: str, message: str) -> None:
    if needle not in text:
        raise AssertionError(message)


def render_script(php: str, protected: bool, target: pathlib.Path) -> str:
    flag = "true" if protected else "false"
    code = (
        f'require {str(BUILDER)!r}; '
        "$b = new Pterodactyl\\Services\\Nodes\\AutoConfigure\\RemoteScriptBuilder(); "
        f"$yaml = base64_encode({SAMPLE_YAML!r}); "
        f"file_put_contents({str(target)!r}, $b->render(8080, '8081-8099', 'auto', $yaml, {flag}, 'Node.Example.com'));"
    )
    run([php, "-r", code])
    return target.read_text(encoding="utf-8")


def patch_yaml(script: str, protected: bool, tmpdir: pathlib.Path) -> str:
    fn = subprocess.run(
        ["sed", "-n", "/^patch_node_config() {/,/^config_ssl_enabled() {/p", str(tmpdir / "input.sh")],
        check=True,
        capture_output=True,
        text=True,
    ).stdout
    fn = fn.rsplit("config_ssl_enabled() {", 1)[0]
    helper = tmpdir / "patch_fn.sh"
    helper.write_text(fn, encoding="utf-8")

    staged = tmpdir / ("protected.yml" if protected else "direct.yml")
    staged.write_text(SAMPLE_YAML, encoding="utf-8")
    mode = "1" if protected else "0"
    run(
        [
            "bash",
            "-c",
            'set -euo pipefail; source "$1"; CONFIG_STAGED="$2"; PROTECTED_MODE="$3"; NODE_FQDN="node.example.com"; patch_node_config 8091',
            "_",
            str(helper),
            str(staged),
            mode,
        ]
    )
    return staged.read_text(encoding="utf-8")


def main() -> int:
    php = shutil.which("php")
    bash = shutil.which("bash")
    if not php or not bash:
        raise AssertionError("php and bash are required for auto-configure tests")

    builder_text = BUILDER.read_text(encoding="utf-8")
    provisioner_text = PROVISIONER.read_text(encoding="utf-8")
    job_text = JOB.read_text(encoding="utf-8")
    request_text = REQUEST.read_text(encoding="utf-8")
    view_text = VIEW.read_text(encoding="utf-8")

    for needle, msg in [
        ("direct_mode_requires_dns_fqdn", "direct mode must require a DNS FQDN instead of silently running plaintext on an IP"),
        ("certificate_matches_host", "node TLS certificate must match the node FQDN"),
        ("rollback_install", "remote installer must roll back config on failure"),
        ("disable_wings_guard_if_present", "direct mode must remove a stale wings-guard nginx site"),
        ("PROTECTED_MODE=\"__PROTECTED_MODE__\"", "remote script must parameterize protected mode"),
    ]:
        assert_contains(builder_text, needle, msg)

    assert_contains(job_text, "verifyPanelCanReachNode", "auto-configure must verify panel-to-node connectivity")
    assert_contains(job_text, "$node->scheme = 'https';", "auto-configure must set node scheme to https")
    assert_contains(job_text, "$node->behind_proxy = $protectedMode;", "auto-configure must sync behind_proxy with exposure mode")
    assert_contains(job_text, "pteroprotect:csp-node-connect-sources", "auto-configure must clear cached CSP node sources")
    assert_contains(provisioner_text, "SHA256:", "SSH host pinning must use OpenSSH SHA256 fingerprints")
    assert_contains(request_text, "SHA256:", "auto-configure request must validate OpenSSH SHA256 fingerprints")
    assert_contains(view_text, "ssh-keyscan", "auto-configure UI must explain how to obtain the SHA256 host fingerprint")
    assert_contains(view_text, 'name="protected_mode"', "auto-configure UI must expose protected mode selection")

    blob_b64 = base64.b64encode(b"fake-host-key-blob-for-fingerprint-test").decode()
    expected = "SHA256:" + base64.b64encode(hashlib.sha256(base64.b64decode(blob_b64)).digest()).decode().rstrip("=")
    code = (
        f'require {str(PROVISIONER)!r}; '
        "$p = new Pterodactyl\\Services\\Nodes\\AutoConfigure\\RemoteProvisioner(); "
        f"echo $p->fingerprintFromHostKey('ssh-ed25519 {blob_b64} test@host');"
    )
    actual = run([php, "-r", code]).stdout.strip()
    if actual != expected:
        raise AssertionError(f"host fingerprint mismatch: expected {expected!r}, got {actual!r}")

    with tempfile.TemporaryDirectory() as raw_tmp:
        tmpdir = pathlib.Path(raw_tmp)
        for protected in (False, True):
            target = tmpdir / ("prot.sh" if protected else "direct.sh")
            script = render_script(php, protected, target)
            run([bash, "-n", str(target)])
            assert_contains(script, f'PROTECTED_MODE="{1 if protected else 0}"', "protected mode placeholder not substituted")
            assert_contains(script, 'NODE_FQDN="node.example.com"', "node FQDN placeholder not normalized")

            (tmpdir / "input.sh").write_text(script, encoding="utf-8")
            patched = patch_yaml(script, protected, tmpdir)
            if protected:
                assert_contains(patched, "  host: 127.0.0.1", "protected mode must bind Wings to loopback")
                assert_contains(patched, "  port: 18080", "protected mode must use the loopback upstream port")
                assert_contains(patched, "    enabled: false", "protected mode must disable Wings TLS behind nginx")
                assert_contains(patched, "ignore_panel_config_updates: true", "protected mode must ignore panel config rewrites")
            else:
                assert_contains(patched, "  host: 0.0.0.0", "direct mode must keep Wings reachable on public interfaces")
                assert_contains(patched, "  port: 8091", "direct mode must bind the selected public port")
                assert_contains(patched, "    enabled: true", "direct mode must force TLS for Wings")
                if "ignore_panel_config_updates:" in patched:
                    raise AssertionError("direct mode must not enable ignore_panel_config_updates")
            assert_contains(patched, "  check_permissions_on_boot: true", "system section must enable Wings boot-time permission repair")
            if patched.index("check_permissions_on_boot: true") < patched.index("system:"):
                raise AssertionError("check_permissions_on_boot must live under system, not api")

    print("node auto-configure tests ok")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
