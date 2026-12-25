#!/usr/bin/env python3
from __future__ import annotations

import json
import os
import pathlib
import subprocess
import sys
import tempfile


ROOT = pathlib.Path(__file__).resolve().parents[1]
HELPER = ROOT / "scripts" / "pteroprotect_site_blacklist.py"
MANAGER = ROOT / "scripts" / "pteroprotect_firewall_manager.sh"
LOGGER = ROOT / "scripts" / "ddos_host_logger.sh"
GUARD_SRC = ROOT / "src" / "challenge_guard.cpp"
UNIT = ROOT / "systemd" / "pteroprotect-ddoslog.service"
NGINX_SNIPPET = ROOT / "host_overrides" / "nginx" / "snippets" / "pteroprotect_server.conf"
SITE_TEMPLATE = ROOT / "host_overrides" / "nginx" / "sites-available" / "pterodactyl.conf"
INSTALLER = ROOT / "scripts" / "install_host_protection.sh"
SETUP = ROOT / "setup.sh"
MODULES_LOAD = ROOT / "host_overrides" / "modules-load.d" / "pteroprotect.conf"


def check(condition, message):
    if not condition:
        raise AssertionError(message)


def run_helper(tmp, include, args):
    env = os.environ.copy()
    env["PTEROPROTECT_SITE_BLACKLIST_FILE"] = str(tmp / "state.json")
    env["PTEROPROTECT_SITE_BLACKLIST_LOCK"] = str(tmp / "state.lock")
    env["PTEROPROTECT_SITE_BLACKLIST_INCLUDE"] = str(include)
    env["PTEROPROTECT_SITE_BLACKLIST_NO_RELOAD"] = "1"
    env["PTEROPROTECT_CONFIG_FILE"] = str(tmp / "config.json")
    return subprocess.run(
        [sys.executable, str(HELPER)] + args,
        env=env,
        capture_output=True,
        text=True,
    )


def test_trusted_proxy_never_blacklisted():
    with tempfile.TemporaryDirectory() as td:
        tmp = pathlib.Path(td)
        include = tmp / "inc.conf"
        (tmp / "config.json").write_text(json.dumps({
            "network": {
                "essential_allowlist": [],
                "trusted_proxy_ipv4_cidrs": "104.16.0.0/13 172.64.0.0/13",
                "trusted_proxy_ipv6_cidrs": "2606:4700::/32",
            }
        }), encoding="utf-8")
        p = run_helper(tmp, include, ["ban", "104.22.145.135", "600"])
        check(p.returncode == 0, f"edge ban failed: {p.stderr}")
        p = run_helper(tmp, include, ["ban", "2606:4700:10::1", "600"])
        check(p.returncode == 0, f"edge v6 ban failed: {p.stderr}")
        p = run_helper(tmp, include, ["ban", "203.0.113.77", "600"])
        check(p.returncode == 0, f"client ban failed: {p.stderr}")
        text = include.read_text(encoding="utf-8")
        check("104.22.145.135" not in text, "Cloudflare edge IP rendered into L7 blacklist")
        check("2606:4700" not in text, "Cloudflare edge IPv6 rendered into L7 blacklist")
        check("203.0.113.77/32 1;" in text, "normal client ban not rendered")
        p = run_helper(tmp, include, ["list"])
        check("104.22.145.135" not in p.stdout, "edge IP listed as banned")
        check("203.0.113.77" in p.stdout, "client ban missing from list")


def test_decoupled_from_ipset_and_writable_state():
    manager = MANAGER.read_text(encoding="utf-8")
    logger = LOGGER.read_text(encoding="utf-8")
    guard = GUARD_SRC.read_text(encoding="utf-8")
    unit = UNIT.read_text(encoding="utf-8")
    check("target_is_protected()" in manager, "manager missing protected-target guard")
    check("skip protected target" in manager, "manager does not skip protected targets")
    check("ensure_rules()" in manager, "manager lacks fast path to avoid re-applying rules per ban")
    check('[[ "${backend}" == "nft" ]] && return 1' in logger,
          "logger must not fall back to ipset when nft is the active backend")
    check('auth_subrequest ? 401 : 429' in guard,
          "auth_request rate-limit denials must not return upstream 429 (nginx maps it to 500)")
    writable = [line for line in unit.splitlines() if line.startswith("ReadWritePaths=")]
    check(any("/var/lib/pteroprotect" in line for line in writable),
          "ddoslog state path /var/lib/pteroprotect must stay writable under ProtectSystem=strict")


def test_heavy_load_page():
    snippet = NGINX_SNIPPET.read_text(encoding="utf-8")
    site = SITE_TEMPLATE.read_text(encoding="utf-8")
    check("location @pteroprotect_vps_overloaded" in snippet,
          "overload named location missing from nginx snippet")
    check("VPS under very heavy load" in snippet,
          "overload page text missing")
    check("server isn&#39;t down at all" in snippet,
          "overload taunt text missing")
    check('X-PteroProtect-Reason "vps-overload"' in snippet,
          "overload response reason header missing")
    zones = (ROOT / "host_overrides" / "nginx" / "conf.d" / "pteroprotect_http_zones.conf").read_text(encoding="utf-8")
    check("if (-f /dev/shm/pteroprotect/brownout.flag) { set $pteroprotect_brownout_active 1; }" in snippet,
          "brownout maps must be gated by the runtime flag, not active unconditionally")
    check('map "$pteroprotect_brownout_active:$request_id" $pteroprotect_brownout_mode' in zones,
          "brownout mode map must include the runtime activation flag")
    check("location @pteroprotect_vps_overloaded_api" in snippet and
          "error_page 599 = @pteroprotect_vps_overloaded_api;" in snippet,
          "API overload responses must map to the JSON 503 location")
    check("keepalive_requests 1000;" in snippet and "keepalive_timeout 75s;" in snippet,
          "server snippet must not override keepalive back down")
    check(site.count("if ($pteroprotect_dynamic_blocked) { return 598; }") >= 2,
          "panel routes must be gated by the active brownout map")
    check(site.count("error_page 598 = @pteroprotect_vps_overloaded;") >= 2,
          "panel routes must map brownout to the overload page")


def test_origin_guard_and_synproxy():
    installer = INSTALLER.read_text(encoding="utf-8")
    setup = SETUP.read_text(encoding="utf-8")
    modules = MODULES_LOAD.read_text(encoding="utf-8")
    for needle in (
        "load_host_kernel_modules",
        'sysctl -p /etc/sysctl.d/99-pteroprotect.conf',
        'read_network_string_from_config "trusted_proxy_ipv4_cidrs" ""',
        'read_network_string_from_config "trusted_proxy_ipv6_cidrs" ""',
        'pteroprotect_origin_direct_src_v4',
        'pteroprotect_origin_direct_src_v6',
        'pteroprotect_origin_direct_global_v4',
        'pteroprotect_origin_direct_global_v6',
        'pteroprotect_syn_fallback_global_v4',
        'pteroprotect_syn_fallback_src_v6',
        'pteroprotect_pre_synproxy_web_global_v4',
        'pteroprotect_pre_synproxy_web_src_v6',
        'pteroprotect_pre_synproxy_ssh_global_v4',
        'pteroprotect_pre_synproxy_ssh_src_v6',
        'pteroprotect_pre_synproxy_portal_src_v4',
        'pteroprotect_pre_synproxy_portal_src_v6',
        '-p tcp --syn -j CT --notrack',
        'apply_pre_synproxy_guard_v4',
        'apply_pre_synproxy_guard_v6',
        'origin_direct_new_per_sec',
        'origin_direct_global_new_per_sec',
        '-m conntrack --ctstate INVALID,UNTRACKED -j "${SYNPROXY_CHAIN}"',
        '-m conntrack --ctstate INVALID,UNTRACKED -j "${SYNPROXY_CHAIN6}"',
    ):
        check(needle in installer, f"host protection installer missing {needle}")
    check(installer.count('-p udp --dport 443 -j DROP') >= 2,
          "origin guard must drop UDP/443 QUIC on IPv4 and IPv6")
    check('-p tcp -m conntrack --ctstate INVALID,UNTRACKED -j SYNPROXY' in installer,
          "SYNPROXY target rule must specify tcp protocol")
    check('-p tcp -m conntrack --ctstate INVALID,UNTRACKED -m tcp --syn -j SYNPROXY' not in installer,
          "SYNPROXY target must handle cookie ACK packets, not SYN-only")
    check('-A "${RAW_CHAIN}" -i lo -j RETURN' in installer,
          "SYNPROXY raw notrack must skip loopback traffic")
    check('-A "${RAW_CHAIN6}" -i lo -j RETURN' in installer,
          "IPv6 SYNPROXY raw notrack must skip loopback traffic")
    check('net.netfilter.nf_conntrack_tcp_loose=0' in installer and
          '-w net.netfilter.nf_conntrack_tcp_loose=0' in installer,
          "SYNPROXY requires loose conntrack tracking disabled")
    sysctl_text = (ROOT / "host_overrides" / "sysctl" / "pteroprotect.conf").read_text(encoding="utf-8")
    check("net.netfilter.nf_conntrack_tcp_loose = 0" in sysctl_text,
          "sysctl policy must disable loose conntrack tracking for SYNPROXY")
    check('modprobe "${module}" >/dev/null 2>&1 || true' in installer,
          "host protection installer must load SYNPROXY/conntrack modules")
    for module in ("nf_conntrack", "xt_CT", "ipt_SYNPROXY", "ip6t_SYNPROXY", "nf_synproxy_core"):
        check(module in modules.splitlines(), f"modules-load.d missing {module}")
    check('host_overrides/modules-load.d/pteroprotect.conf' in setup,
          "setup must install modules-load.d entries for SYNPROXY/conntrack")
    check('modprobe "${module_name}"' in setup,
          "setup must preload modules before applying sysctl")
    check('apply_origin_guard_v4\niptables -A "${ABUSE_CHAIN}" -m recent' in installer,
          "origin direct guard must run before the generic burst detector")
    check('apply_origin_guard_v6\n    ip6tables -A "${ABUSE_CHAIN6}" -m recent' in installer,
          "IPv6 origin direct guard must run before the generic burst detector")
    check('iptables -D INPUT ${rule#-A INPUT }' in installer and
          'ip6tables -D INPUT ${rule#-A INPUT }' in installer,
          "SYNPROXY jump pruning must delete stale rules regardless of changed port lists")
    check('iptables -t raw -D PREROUTING ${rule#-A PREROUTING }' in installer and
          'ip6tables -t raw -D PREROUTING ${rule#-A PREROUTING }' in installer,
          "SYNPROXY raw jump pruning must delete stale rules regardless of changed port lists")
    for name in (
        "pteroprotect_origin_direct_src_v6",
        "pteroprotect_udp_new_v6",
        "pteroprotect_ssh_new_src_v6",
        "pteroprotect_new_v6",
        "pteroprotect_wings_new_v6",
        "pteroprotect_infra_new_v6",
        "pteroprotect_ssh_syn_fallback_src_v6",
        "pteroprotect_syn_fallback_src_v6",
    ):
        blocks = []
        start = 0
        while True:
            pos = installer.find(f"--hashlimit-name {name} ", start)
            if pos < 0:
                break
            blocks.append(installer[pos:pos + 260])
            start = pos + 1
        check(blocks, f"IPv6 per-source rule {name} missing")
        check(any("--hashlimit-srcmask 64" in block for block in blocks),
              f"IPv6 rule {name} must aggregate by /64")
        check(not any("--hashlimit-srcmask 128" in block for block in blocks),
              f"IPv6 rule {name} must not limit per single address")
    check(installer.count("--connlimit-mask 64") >= 6,
          "IPv6 connection limits must aggregate by /64")
    check("pteroprotect_udp_target_v4" in installer and "pteroprotect_udp_target_v6" in installer,
          "host UDP guard missing global per-target rate limit")
    check("--hashlimit-mode dstip,dstport" in installer,
          "global per-target limits must key on destination IP and port")
    check("pteroprotect_docker_udp_src_v4" in installer and "pteroprotect_docker_udp_src_v6" in installer,
          "Docker published-port UDP guard must limit per source")
    check("pteroprotect_docker_udp_target_v4" in installer and "pteroprotect_docker_udp_target_v6" in installer,
          "Docker published-port UDP guard must limit per target")
    check("pteroprotect_docker_tcp_src_v4" in installer and "pteroprotect_docker_tcp_src_v6" in installer,
          "Docker published-port TCP guard must limit new connections per source")
    check("pteroprotect_docker_tcp_target_v4" in installer and "pteroprotect_docker_tcp_target_v6" in installer,
          "Docker published-port TCP guard must limit new connections per target")
    check(installer.rindex("apply_docker_dnat_guard_v4") < installer.index('iptables -A "${DOCKER_CHAIN}" -m conntrack --ctstate DNAT -j RETURN'),
          "IPv4 Docker DNAT guard must run before DNAT return")
    check(installer.rindex("apply_docker_dnat_guard_v6") < installer.index('ip6tables -A "${DOCKER_CHAIN}" -m conntrack --ctstate DNAT -j RETURN'),
          "IPv6 Docker DNAT guard must run before DNAT return")


def main():
    test_trusted_proxy_never_blacklisted()
    test_decoupled_from_ipset_and_writable_state()
    test_heavy_load_page()
    test_origin_guard_and_synproxy()
    print("ddos upgrade tests ok")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
