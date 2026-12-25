#!/usr/bin/env python3
"""Interactive minimal configuration wizard for PteroProtect.

Prompts only for the fields most operators need and remembers the rest from
config.example.json. Type `field=--h` (or just `--h`) at any prompt for help.
"""
from __future__ import annotations

import argparse
import getpass
import ipaddress
import json
import os
import re
import secrets
import shutil
import stat
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Callable
from urllib.parse import urlparse

DEFAULT_CF_V4_URL = "https://www.cloudflare.com/ips-v4"
DEFAULT_CF_V6_URL = "https://www.cloudflare.com/ips-v6"
FALLBACK_CF_V4_CIDRS = [
    "173.245.48.0/20",
    "103.21.244.0/22",
    "103.22.200.0/22",
    "103.31.4.0/22",
    "141.101.64.0/18",
    "108.162.192.0/18",
    "190.93.240.0/20",
    "188.114.96.0/20",
    "197.234.240.0/22",
    "198.41.128.0/17",
    "162.158.0.0/15",
    "104.16.0.0/13",
    "104.24.0.0/14",
    "172.64.0.0/13",
    "131.0.72.0/22",
]
FALLBACK_CF_V6_CIDRS = [
    "2400:cb00::/32",
    "2606:4700::/32",
    "2803:f800::/32",
    "2405:b500::/32",
    "2405:8100::/32",
    "2a06:98c0::/29",
    "2c0f:f248::/32",
]
CF_PROXY_MODES = {"auto", "yes", "no"}
PLACEHOLDER_VALUES = {
    "",
    "replace_me",
    "changeme",
    "change_me",
    "example",
    "example.com",
    "https://example.com",
    "-1000000000000",
}
HELP_TOKENS = {"--h", "-h", "--help", "help", "?"}


def load_json(path: Path) -> dict[str, Any]:
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise SystemExit(f"[config] cannot read {path}: {exc}")
    if not isinstance(data, dict):
        raise SystemExit(f"[config] {path} does not contain a JSON object")
    return data


def deep_merge(defaults: dict[str, Any], overrides: dict[str, Any]) -> dict[str, Any]:
    merged = dict(defaults)
    for key, value in overrides.items():
        if isinstance(value, dict) and isinstance(merged.get(key), dict):
            merged[key] = deep_merge(merged[key], value)
        else:
            merged[key] = value
    return merged


def parse_env_file(path: Path) -> dict[str, str]:
    values: dict[str, str] = {}
    if not path.is_file():
        return values
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError:
        return values
    for raw in lines:
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in {"'", '"'}:
            value = value[1:-1]
        if key:
            values[key] = value
    return values


def is_placeholder(value: Any) -> bool:
    if not isinstance(value, str):
        return True
    text = value.strip()
    if text in PLACEHOLDER_VALUES:
        return True
    lowered = text.lower()
    if "example.com" in lowered or "replace_me" in lowered or "your_" in lowered:
        return True
    return False


def env_database_credentials(env: dict[str, str]) -> dict[str, Any] | None:
    host = env.get("DB_HOST", "").strip()
    name = env.get("DB_DATABASE", "").strip()
    user = env.get("DB_USERNAME", "").strip()
    if not host or not name or not user or "DB_PASSWORD" not in env:
        return None
    creds: dict[str, Any] = {
        "host": host,
        "name": name,
        "user": user,
        "password": env.get("DB_PASSWORD", ""),
    }
    port_raw = env.get("DB_PORT", "").strip()
    if port_raw:
        try:
            creds["port"] = int(port_raw)
        except ValueError:
            creds["port"] = port_raw
    return creds


def normalize_url(raw: str) -> str:
    value = raw.strip()
    if not value:
        raise ValueError("a URL is required")
    if "://" not in value:
        value = "https://" + value
    parsed = urlparse(value)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise ValueError("provide a full http(s) URL, for example https://panel.example.com")
    if any(ch.isspace() for ch in value):
        raise ValueError("the URL must not contain spaces")
    return value.rstrip("/")


def normalize_port(raw: str) -> str:
    value = raw.strip()
    if not value.isdigit():
        raise ValueError("enter a numeric port, normally 3306")
    port = int(value)
    if port < 1 or port > 65535:
        raise ValueError("port must be between 1 and 65535")
    return str(port)


def normalize_cloudflare_zone_id(raw: str) -> str:
    value = raw.strip().lower()
    if not re.fullmatch(r"[0-9a-f]{32}", value):
        raise ValueError("Cloudflare zone ID must be exactly 32 hexadecimal characters")
    return value


def normalize_cloudflare_credential(raw: str) -> str:
    value = raw.strip()
    if any(ch.isspace() for ch in value):
        raise ValueError("Cloudflare API credentials must not contain whitespace")
    return value


def clean_default(value: Any) -> str:
    if isinstance(value, str) and not is_placeholder(value):
        return value.strip()
    return ""


def section(cfg: dict[str, Any], name: str) -> dict[str, Any]:
    value = cfg.get(name)
    if isinstance(value, dict):
        return value
    empty: dict[str, Any] = {}
    cfg[name] = empty
    return empty


def parse_yes_no(raw: str) -> bool | None:
    value = raw.strip().lower()
    if value in {"y", "yes", "true", "1", "on"}:
        return True
    if value in {"n", "no", "false", "0", "off"}:
        return False
    return None


def help_requested(raw: str) -> bool:
    text = raw.strip().lower()
    if text in HELP_TOKENS:
        return True
    if "=" in text:
        _, right = text.split("=", 1)
        if right.strip() in HELP_TOKENS:
            return True
    return False


def secret_is_weak(value: Any, min_len: int) -> bool:
    if is_placeholder(value):
        return True
    text = value.strip()
    if min_len and (len(text) < min_len or len(set(text)) < 6):
        return True
    if not min_len and text and len(set(text)) < 6:
        return True
    return False


def ask(
    label: str,
    default: str = "",
    help_text: str = "",
    *,
    required: bool = False,
    secret: bool = False,
    normalize: Callable[[str], str] | None = None,
    confirm: bool = False,
    generate: Callable[[], str] | None = None,
    min_len: int = 0,
    taken: set[str] | None = None,
) -> str:
    while True:
        if default:
            suffix = " [keep current]" if secret else f" [{default}]"
        elif generate is not None:
            suffix = " [auto-generate]"
        elif required:
            suffix = " [required]"
        else:
            suffix = " [optional]"
        prompt = f"{label}={suffix} "
        try:
            if secret and sys.stdin.isatty():
                raw = getpass.getpass(prompt).strip()
            else:
                raw = input(prompt).strip()
        except EOFError:
            print("\n[config] input closed; no configuration was written.", file=sys.stderr)
            raise SystemExit(2)
        if help_requested(raw):
            if help_text:
                print(help_text)
            print("  Type your value, press Enter to use the default, or type --h again for help.")
            continue
        if raw == "":
            if default:
                candidate = default
            elif generate is not None:
                candidate = generate()
            elif required:
                print("  This value is required. Type --h for help.")
                continue
            else:
                return ""
        else:
            candidate = raw
        if confirm:
            parsed = parse_yes_no(candidate)
            if parsed is None:
                print("  Answer yes or no (y/n). Type --h for help.")
                continue
            return "yes" if parsed else "no"
        if normalize is not None:
            try:
                candidate = normalize(candidate)
            except ValueError as exc:
                print(f"  {exc}")
                continue
        if secret and candidate and is_placeholder(candidate):
            print("  This looks like a placeholder. Enter a real secret, press Enter to keep/generate, or type --h.")
            continue
        if min_len and candidate and (len(candidate) < min_len or len(set(candidate)) < 6):
            print(f"  Secret is too weak; use at least {min_len} characters with varied characters, or press Enter to keep/generate.")
            continue
        if taken is not None and candidate and candidate in taken:
            print("  This secret is already used by another field; use a unique value.")
            continue
        return candidate.strip()


def ask_secret(
    label: str,
    current: Any,
    *,
    help_text: str,
    min_len: int = 0,
    prefix: str = "sec",
    optional: bool = False,
    taken: set[str] | None = None,
) -> str:
    existing = clean_default(current)
    if existing and secret_is_weak(existing, min_len):
        existing = ""
    if existing and taken is not None and existing in taken:
        existing = ""

    def generate() -> str:
        while True:
            value = f"{prefix}_{secrets.token_urlsafe(32)}"
            if taken is None or value not in taken:
                return value

    value = ask(
        label,
        default=existing,
        help_text=help_text,
        secret=True,
        generate=None if optional else generate,
        min_len=min_len,
        taken=taken,
    )
    if taken is not None and value:
        taken.add(value)
    return value


def fetch_text(url: str, timeout: int = 10) -> str:
    request = urllib.request.Request(
        url,
        headers={"User-Agent": "PteroProtect-config-wizard/1.0"},
    )
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return response.read().decode("utf-8", errors="replace")


def parse_cidrs(text: str, version: int) -> list[str]:
    cidrs: list[str] = []
    seen: set[str] = set()
    for raw in text.splitlines():
        item = raw.strip()
        if not item:
            continue
        try:
            net = ipaddress.ip_network(item, strict=False)
        except ValueError:
            continue
        if net.version != version or net.prefixlen == 0:
            continue
        rendered = net.with_prefixlen
        if rendered not in seen:
            seen.add(rendered)
            cidrs.append(rendered)
    return cidrs


def fetch_cloudflare_cidrs(v4_url: str, v6_url: str) -> tuple[list[str], list[str]]:
    last_error = ""
    for attempt in range(3):
        try:
            v4 = parse_cidrs(fetch_text(v4_url), 4)
            v6 = parse_cidrs(fetch_text(v6_url), 6)
            if v4 and v6:
                return v4, v6
            last_error = "Cloudflare returned an empty IPv4 or IPv6 range list"
        except Exception as exc:
            last_error = str(exc)
        if attempt < 2:
            time.sleep(1)
    raise RuntimeError(last_error or "could not fetch Cloudflare IP ranges")


def cloudflare_proxy_mode(network_cfg: dict[str, Any]) -> str:
    raw = str(network_cfg.get("cloudflare_proxy", "auto")).strip().lower()
    return raw if raw in CF_PROXY_MODES else "auto"


def detect_cloudflare_proxy(panel_url: str, timeout: int = 5) -> bool:
    override = os.environ.get("PTEROPROTECT_CLOUDFLARE_DETECT", "").strip().lower()
    if override in {"1", "true", "yes", "on"}:
        return True
    if override in {"0", "false", "no", "off"}:
        return False
    parsed = urlparse(panel_url)
    host = (parsed.hostname or "").lower()
    if not host or is_placeholder(panel_url):
        return False
    if host.endswith((".test", ".example", ".invalid", ".localhost")):
        return False
    request = urllib.request.Request(
        panel_url,
        method="HEAD",
        headers={"User-Agent": "PteroProtect-config-wizard/1.0"},
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            headers = response.headers
    except urllib.error.HTTPError as exc:
        headers = exc.headers
    except Exception:
        return False
    if headers is None:
        return False
    server = str(headers.get("server", "")).lower()
    return bool(
        headers.get("cf-ray")
        or headers.get("cf-cache-status")
        or "cloudflare" in server
    )


def existing_cidrs(value: Any, version: int) -> list[str]:
    if isinstance(value, list):
        raw = ",".join(str(item) for item in value)
    else:
        raw = str(value or "")
    return parse_cidrs(raw.replace(",", "\n"), version)


def resolve_panel_url(
    monitor_cfg: dict[str, Any],
    ptlc_cfg: dict[str, Any],
    panel_env: dict[str, str],
) -> str:
    for candidate in (
        monitor_cfg.get("external_url"),
        ptlc_cfg.get("url"),
        panel_env.get("APP_URL"),
    ):
        if isinstance(candidate, str) and not is_placeholder(candidate):
            return candidate.strip().rstrip("/")
    return ""


def fetch_cloudflare_ranges_with_fallback(
    network_cfg: dict[str, Any],
) -> tuple[list[str], list[str]]:
    v4_url = os.environ.get("PTEROPROTECT_CF_IPS_V4_URL", DEFAULT_CF_V4_URL)
    v6_url = os.environ.get("PTEROPROTECT_CF_IPS_V6_URL", DEFAULT_CF_V6_URL)
    try:
        v4_cidrs, v6_cidrs = fetch_cloudflare_cidrs(v4_url, v6_url)
        print(f"[config] loaded {len(v4_cidrs)} IPv4 and {len(v6_cidrs)} IPv6 Cloudflare ranges")
        return v4_cidrs, v6_cidrs
    except Exception as exc:
        v4_cidrs = existing_cidrs(network_cfg.get("trusted_proxy_ipv4_cidrs"), 4)
        v6_cidrs = existing_cidrs(network_cfg.get("trusted_proxy_ipv6_cidrs"), 6)
        if v4_cidrs and v6_cidrs:
            print(
                f"[config] warning: Cloudflare range download failed ({exc}); keeping existing trusted CIDRs.",
                file=sys.stderr,
            )
            return v4_cidrs, v6_cidrs
        print(
            f"[config] warning: Cloudflare range download failed ({exc}); using built-in ranges. "
            "Rerun the wizard later to refresh them.",
            file=sys.stderr,
        )
        return list(FALLBACK_CF_V4_CIDRS), list(FALLBACK_CF_V6_CIDRS)


def apply_cloudflare_realip(
    network_cfg: dict[str, Any],
    v4_cidrs: list[str],
    v6_cidrs: list[str],
) -> bool:
    desired = {
        "real_ip_enabled": True,
        "real_ip_header": "CF-Connecting-IP",
        "real_ip_recursive": True,
        "trusted_proxy_ipv4_cidrs": ",".join(v4_cidrs),
        "trusted_proxy_ipv6_cidrs": ",".join(v6_cidrs),
    }
    changed = any(network_cfg.get(key) != value for key, value in desired.items())
    network_cfg.update(desired)
    return changed


def cloudflare_edge_requested(network_cfg: dict[str, Any]) -> bool:
    if str(network_cfg.get("cloudflare_proxy") or "").strip().lower() != "yes":
        return False
    if str(network_cfg.get("cloudflare_domain_control") or "").strip().lower() != "yes":
        return False
    if not str(network_cfg.get("cloudflare_zone_id") or "").strip():
        return False
    if str(network_cfg.get("cloudflare_api_token") or "").strip():
        return True
    return bool(
        str(network_cfg.get("cloudflare_api_email") or "").strip()
        and str(network_cfg.get("cloudflare_api_key") or "").strip()
    )


def run_cloudflare_edge_setup(target: Path) -> bool:
    script = Path(__file__).resolve().with_name("cloudflare_edge_setup.py")
    if not script.is_file():
        print(
            f"[config] warning: Cloudflare edge setup helper not found at {script}; "
            "run scripts/cloudflare_edge_setup.py manually after deployment.",
            file=sys.stderr,
        )
        return False
    try:
        proc = subprocess.run(
            [sys.executable, str(script), "--config-path", str(target), "apply"],
            capture_output=True,
            text=True,
            timeout=90,
            env=os.environ.copy(),
        )
    except (OSError, subprocess.SubprocessError) as exc:
        print(f"[config] warning: Cloudflare edge rule setup failed: {exc}", file=sys.stderr)
        return False
    if proc.stdout.strip():
        print(proc.stdout.strip())
    if proc.stderr.strip():
        print(proc.stderr.strip(), file=sys.stderr)
    if proc.returncode != 0:
        print(
            "[config] warning: Cloudflare edge rule setup did not complete; "
            f"config is saved. Rerun: python3 {script} --config-path {target} apply",
            file=sys.stderr,
        )
        return False
    return True


def auto_configure_cloudflare(
    target: Path,
    mirror_target: Path | None,
    cfg: dict[str, Any],
    network_cfg: dict[str, Any],
    panel_url: str,
) -> int:
    mode = cloudflare_proxy_mode(network_cfg)
    if mode == "no":
        print("[config] Cloudflare auto-config skipped (cloudflare_proxy=no).")
        return 0
    detected = detect_cloudflare_proxy(panel_url)
    if mode == "auto" and not detected:
        print("[config] Cloudflare proxy not detected; keeping existing real-IP settings.")
        return 0
    if mode == "auto":
        print("[config] Cloudflare proxy detected; configuring trusted CF-Connecting-IP real-IP handling.")
    else:
        print("[config] Cloudflare proxy enabled explicitly; refreshing trusted CIDRs.")
    v4_cidrs, v6_cidrs = fetch_cloudflare_ranges_with_fallback(network_cfg)
    changed = apply_cloudflare_realip(network_cfg, v4_cidrs, v6_cidrs)
    if not changed:
        print("[config] Cloudflare real-IP trust is already up to date.")
        if cloudflare_edge_requested(network_cfg):
            run_cloudflare_edge_setup(target)
        return 0
    write_config(target, cfg)
    if mirror_target is not None and mirror_target != target:
        mirror_cfg = load_json(mirror_target)
        mirror_network = section(mirror_cfg, "network")
        apply_cloudflare_realip(mirror_network, v4_cidrs, v6_cidrs)
        write_config(mirror_target, mirror_cfg)
    print(
        f"[config] enabled Cloudflare real-IP trust "
        f"({len(v4_cidrs)} IPv4 and {len(v6_cidrs)} IPv6 ranges)."
    )
    if cloudflare_edge_requested(network_cfg):
        run_cloudflare_edge_setup(target)
    return 0


def choose_target(project_dir: Path, install_dir: Path, explicit: str | None) -> Path:
    if explicit:
        return Path(explicit)
    project_cfg = project_dir / "config.json"
    install_cfg = install_dir / "config.json"
    if project_cfg.exists():
        return project_cfg
    if install_cfg.exists():
        return install_cfg
    return project_cfg


def write_config(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        backup = path.with_name(f"{path.name}.bak-{time.strftime('%Y%m%d-%H%M%S')}")
        try:
            shutil.copy2(path, backup)
            os.chmod(backup, 0o600)
            print(f"[config] backup saved to {backup}")
        except OSError as exc:
            print(f"[config] warning: could not back up {path}: {exc}", file=sys.stderr)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    os.chmod(tmp, 0o640)
    if path.exists():
        try:
            info = path.stat()
            os.chown(tmp, info.st_uid, info.st_gid)
        except OSError:
            pass
    else:
        try:
            import grp

            uid = os.getuid()
            gid = grp.getgrnam("www-data").gr_gid
            os.chown(tmp, uid, gid)
        except (KeyError, OSError, PermissionError):
            pass
    os.replace(tmp, path)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Interactive PteroProtect config wizard")
    parser.add_argument("--project-dir", default=str(Path(__file__).resolve().parents[1]))
    parser.add_argument("--install-dir", default=os.environ.get("INSTALL_DIR", "/pteroprotect"))
    parser.add_argument("--config-path", default="")
    parser.add_argument("--mirror-config-path", default="")
    parser.add_argument("--auto-cloudflare", action="store_true")
    parser.add_argument("--example-path", default="")
    parser.add_argument("--panel-env-file", default="")
    args = parser.parse_args(argv)

    project_dir = Path(args.project_dir).resolve()
    install_dir = Path(args.install_dir)
    example_path = Path(args.example_path) if args.example_path else project_dir / "config.example.json"
    panel_env_file = Path(args.panel_env_file) if args.panel_env_file else Path("/var/www/pterodactyl/.env")
    target = choose_target(project_dir, install_dir, args.config_path or None)

    example = load_json(example_path)
    if not example:
        print(f"[config] example template not found or empty: {example_path}", file=sys.stderr)
        return 1
    current = load_json(target)
    cfg = deep_merge(example, current)
    panel_env = parse_env_file(panel_env_file)
    env_db = env_database_credentials(panel_env)

    monitor_cfg = section(cfg, "monitor")
    ptlc_cfg = section(cfg, "ptlc")
    telegram_cfg = section(cfg, "telegram")
    network_cfg = section(cfg, "network")
    database_cfg = section(cfg, "database")
    ai_cfg = section(cfg, "ai")
    resilience_cfg = section(cfg, "resilience")
    replay_cfg = section(resilience_cfg, "replay")

    default_url = resolve_panel_url(monitor_cfg, ptlc_cfg, panel_env)
    default_client_key = clean_default(ptlc_cfg.get("api_key"))
    default_app_key = clean_default(ptlc_cfg.get("app_key"))
    default_token = clean_default(telegram_cfg.get("token"))
    default_chat_id = clean_default(telegram_cfg.get("chat_id"))

    if args.auto_cloudflare:
        mirror_target = Path(args.mirror_config_path) if args.mirror_config_path else None
        auto_cfg = current if current else cfg
        auto_network_cfg = section(auto_cfg, "network")
        return auto_configure_cloudflare(
            target,
            mirror_target,
            auto_cfg,
            auto_network_cfg,
            default_url,
        )

    print("PteroProtect configuration wizard")
    print("Every secret is asked. Type --h at any prompt (or field=--h) for help.")
    print("Press Enter to keep the value shown, auto-generate control secrets, or use safe defaults.")
    print("")

    panel_url = ask(
        "panel_url",
        default=default_url,
        required=True,
        normalize=normalize_url,
        help_text=(
            "Public URL of your Pterodactyl panel, including https://.\n"
            "Example: https://panel.yourdomain.com\n"
            "Used for monitoring health checks and the panel API client."
        ),
    )

    ptlc_client_key = ask(
        "ptlc_client_key",
        default=default_client_key,
        secret=True,
        help_text=(
            "Pterodactyl Client API key (starts with ptlc_).\n"
            "Create it in the panel: Account -> API Credentials -> Create API Key.\n"
            "Used by resource monitoring. Leave empty to disable API monitoring."
        ),
    )

    ptlc_app_key = ask(
        "ptlc_app_key",
        default=default_app_key,
        secret=True,
        help_text=(
            "Pterodactyl Application API key (starts with ptla_).\n"
            "Create it in the panel: Admin -> Application API -> Create API Key.\n"
            "Used by provider token verification. Leave empty if not needed."
        ),
    )

    telegram_token = ask(
        "telegram_token",
        default=default_token,
        secret=True,
        help_text=(
            "Telegram bot token from @BotFather (format 123456789:AA...).\n"
            "Leave empty to disable Telegram alerts and the owner agent."
        ),
    )

    telegram_chat_id = default_chat_id
    if telegram_token:
        telegram_chat_id = ask(
            "telegram_chat_id",
            default=default_chat_id,
            help_text=(
                "Chat or channel ID that receives alerts.\n"
                "Example: -1001234567890 for a supergroup/channel, or a numeric user ID.\n"
                "Add the bot to that chat first, then send a message so the bot can see it."
            ),
        )

    ai_api_key = ask_secret(
        "ai_api_key",
        ai_cfg.get("api_key"),
        optional=True,
        help_text=(
            "API key for the AI operator endpoint (ai.endpoint).\n"
            "Copy the key from your AI gateway or provider dashboard; the field is sent as a Bearer token.\n"
            "Leave empty for a local gateway that does not require authentication."
        ),
    )

    stored_cf_mode = cloudflare_proxy_mode(network_cfg)
    if stored_cf_mode == "yes":
        default_cf = True
    elif stored_cf_mode == "no":
        default_cf = False
    else:
        detected_cf = detect_cloudflare_proxy(panel_url)
        default_cf = detected_cf or bool(network_cfg.get("real_ip_enabled", False))
        if detected_cf:
            print("[config] Cloudflare proxy detected; defaulting cloudflare_proxy=yes.")

    cloudflare_proxy = ask(
        "cloudflare_proxy",
        default="yes" if default_cf else "no",
        confirm=True,
        help_text=(
            "Optional (Cloudflare is not required).\n"
            "Is the panel web traffic proxied by Cloudflare (orange cloud)?\n"
            "yes = fetch Cloudflare IPv4/IPv6 ranges and trust CF-Connecting-IP in nginx.\n"
            "no  = disable trusted proxy headers and use direct client addresses.\n"
            "Answer no for a direct-origin install.\n"
            "Without trusted real-IP handling behind Cloudflare, rate limits, "
            "logs, and the challenge see Cloudflare edge IPs instead of the real visitor."
            " Local fail2ban/iptables bans cannot block a visitor behind Cloudflare: "
            "the packet source is a Cloudflare IP; use Cloudflare WAF or an nginx deny "
            "based on the real visitor IP."
        ),
    )
    use_cloudflare = cloudflare_proxy == "yes"
    stored_cf_domain = str(network_cfg.get("cloudflare_domain_control") or "").strip().lower()
    existing_zone = clean_default(network_cfg.get("cloudflare_zone_id"))
    existing_cf_token = clean_default(network_cfg.get("cloudflare_api_token"))
    existing_cf_email = clean_default(network_cfg.get("cloudflare_api_email"))
    existing_cf_key = clean_default(network_cfg.get("cloudflare_api_key"))
    cloudflare_domain_control = "no"
    cloudflare_zone_id = ""
    cloudflare_api_token = ""
    cloudflare_api_email = ""
    cloudflare_api_key = ""
    if use_cloudflare:
        default_domain_control = "yes" if (
            stored_cf_domain == "yes" or existing_zone or existing_cf_token
        ) else "no"
        cloudflare_domain_control = ask(
            "cloudflare_domain_control",
            default=default_domain_control,
            confirm=True,
            help_text=(
                "Do you control the whole domain in Cloudflare (DNS + zone settings)?\n"
                "yes = after saving config, check the zone and create one narrow edge rule:\n"
                "      skip WAF managed rules and rate limiting for this panel host's\n"
                "      /.well-known/acme-challenge/ and /api/remote/ paths only.\n"
                "no  = keep real-IP trust only; no Cloudflare API call or edge rule is made."
            ),
        )
        if cloudflare_domain_control == "yes":
            cloudflare_zone_id = ask(
                "cloudflare_zone_id",
                default=existing_zone,
                required=True,
                normalize=normalize_cloudflare_zone_id,
                help_text=(
                    "Cloudflare Zone ID for this panel's domain.\n"
                    "Cloudflare Dashboard -> your domain -> Overview -> API -> Zone ID\n"
                    "(32 hexadecimal characters). The API credential must have Zone:Read\n"
                    "and Zone WAF:Edit on this zone."
                ),
            )
            cloudflare_api_token = ask(
                "cloudflare_api_token",
                default=existing_cf_token,
                secret=True,
                normalize=normalize_cloudflare_credential,
                help_text=(
                    "Scoped Cloudflare API token (recommended): Zone:Read + Zone WAF:Edit.\n"
                    "Never granted domain-wide DNS or account permissions.\n"
                    "Leave empty to use a Global API Key + account email instead."
                ),
            )
            if cloudflare_api_token:
                cloudflare_api_email = ""
                cloudflare_api_key = ""
            else:
                cloudflare_api_email = ask(
                    "cloudflare_api_email",
                    default=existing_cf_email,
                    required=True,
                    help_text="Cloudflare account email used with the Global API Key.",
                )
                cloudflare_api_key = ask(
                    "cloudflare_api_key",
                    default=existing_cf_key,
                    secret=True,
                    required=True,
                    normalize=normalize_cloudflare_credential,
                    help_text=(
                        "Cloudflare Global API Key shown in Dashboard -> My Profile -> API Tokens.\n"
                        "Stored in config.json; prefer a scoped API token when possible."
                    ),
                )

    db_values: dict[str, Any] | None = None
    if env_db is not None:
        db_values = env_db
        print(f"[config] database credentials loaded from {panel_env_file}")
    else:
        print("[config] panel .env database credentials not found; enter them manually.")
        db_host = ask(
            "db_host",
            default=str(database_cfg.get("host") or "127.0.0.1"),
            required=True,
            help_text="MySQL/MariaDB host. Usually 127.0.0.1 for a local Pterodactyl install.",
        )
        db_port = ask(
            "db_port",
            default=str(database_cfg.get("port") or "3306"),
            required=True,
            normalize=normalize_port,
            help_text="Database port. Usually 3306.",
        )
        db_name = ask(
            "db_name",
            default=clean_default(database_cfg.get("name")),
            required=True,
            help_text="Database name from the panel .env (DB_DATABASE). Example: panel.",
        )
        db_user = ask(
            "db_user",
            default=clean_default(database_cfg.get("user")),
            required=True,
            help_text="Database user from the panel .env (DB_USERNAME). Example: pterodactyl.",
        )
        db_password = ask(
            "db_password",
            default=clean_default(database_cfg.get("password")),
            secret=True,
            help_text="Database password from the panel .env (DB_PASSWORD). Press Enter to keep current when shown.",
        )
        db_values = {
            "host": db_host,
            "port": int(db_port),
            "name": db_name,
            "user": db_user,
            "password": db_password,
        }

    turnstile_site_key = ask(
        "turnstile_site_key",
        default=clean_default(network_cfg.get("waf_turnstile_site_key")),
        help_text=(
            "Cloudflare Turnstile site key (public).\n"
            "Cloudflare Dashboard -> Turnstile -> Add site -> copy the Site Key.\n"
            "Leave empty to use the built-in proof-of-work challenge instead."
        ),
    )
    turnstile_secret = ask_secret(
        "turnstile_secret",
        network_cfg.get("waf_turnstile_secret"),
        optional=True,
        help_text=(
            "Cloudflare Turnstile secret key (private).\n"
            "Cloudflare Dashboard -> Turnstile -> your site -> Settings -> copy the Secret Key.\n"
            "Pair it with the Turnstile site key; leave empty unless Turnstile is enabled."
        ),
    )
    redis_url = ask_secret(
        "redis_url",
        network_cfg.get("redis_url"),
        optional=True,
        help_text=(
            "Redis connection URL used by resilience/consensus.\n"
            "Example: redis://127.0.0.1:6379/0 or redis://:PASSWORD@127.0.0.1:6379/0.\n"
            "If the panel .env has REDIS_PASSWORD, put that password after redis://: in the URL.\n"
            "Press Enter to keep the current value when shown."
        ),
    )
    taken_secrets: set[str] = set()
    waf_challenge_secret = ask_secret(
        "waf_challenge_secret",
        network_cfg.get("waf_challenge_secret"),
        min_len=24,
        prefix="waf",
        taken=taken_secrets,
        help_text=(
            "Secret used to sign WAF challenge/clearance tokens.\n"
            "Must be unique per install; leave empty to auto-generate a strong value."
        ),
    )
    unblock_portal_token = ask_secret(
        "unblock_portal_token",
        network_cfg.get("unblock_portal_token"),
        prefix="unb",
        taken=taken_secrets,
        help_text=(
            "Token for the unblock portal and self-service unblock links.\n"
            "Must be unique per install; leave empty to auto-generate a strong value."
        ),
    )
    rce_control_key = ask_secret(
        "rce_control_key",
        network_cfg.get("rce_control_key"),
        min_len=24,
        prefix="rce",
        taken=taken_secrets,
        help_text=(
            "Key that protects the control-plane RCE/command API.\n"
            "Must be unique per install; leave empty to auto-generate a strong value."
        ),
    )
    emergency_control_token = ask_secret(
        "emergency_control_token",
        network_cfg.get("emergency_control_token"),
        min_len=24,
        prefix="emg",
        taken=taken_secrets,
        help_text=(
            "Break-glass token for the emergency control panel.\n"
            "Must be unique per install and is not rotated automatically after setup; leave empty to auto-generate."
        ),
    )
    node_auth_key = ask_secret(
        "node_auth_key",
        network_cfg.get("node_auth_key"),
        min_len=32,
        prefix="nod",
        taken=taken_secrets,
        help_text=(
            "Shared authentication key between the panel control plane and node agent.\n"
            "For an existing cluster, copy network.node_auth_key from the existing /pteroprotect/config.json and use the same value on every node.\n"
            "For a single new node, leave empty to auto-generate a strong value."
        ),
    )
    replay_hmac_secret = ask_secret(
        "replay_hmac_secret",
        replay_cfg.get("hmac_secret"),
        min_len=32,
        prefix="rpl",
        taken=taken_secrets,
        help_text=(
            "HMAC secret used to sign resilience replay queue entries.\n"
            "Must be unique per install; leave empty to auto-generate a strong value."
        ),
    )

    v4_cidrs: list[str] = []
    v6_cidrs: list[str] = []
    if use_cloudflare:
        v4_cidrs, v6_cidrs = fetch_cloudflare_ranges_with_fallback(network_cfg)

    monitor_cfg["external_url"] = panel_url
    ptlc_cfg["url"] = panel_url
    ptlc_cfg["api_key"] = ptlc_client_key
    ptlc_cfg["app_key"] = ptlc_app_key
    telegram_cfg["token"] = telegram_token
    if telegram_token:
        telegram_cfg["chat_id"] = telegram_chat_id
    ai_cfg["api_key"] = ai_api_key
    network_cfg["waf_turnstile_site_key"] = turnstile_site_key
    network_cfg["waf_turnstile_secret"] = turnstile_secret
    if redis_url:
        network_cfg["redis_url"] = redis_url
    network_cfg["waf_challenge_secret"] = waf_challenge_secret
    network_cfg["unblock_portal_token"] = unblock_portal_token
    network_cfg["rce_control_key"] = rce_control_key
    network_cfg["emergency_control_token"] = emergency_control_token
    network_cfg["node_auth_key"] = node_auth_key
    replay_cfg["hmac_secret"] = replay_hmac_secret
    resilience_cfg["replay"] = replay_cfg
    network_cfg["cloudflare_proxy"] = "yes" if use_cloudflare else "no"
    network_cfg["cloudflare_domain_control"] = cloudflare_domain_control
    network_cfg["cloudflare_zone_id"] = cloudflare_zone_id
    network_cfg["cloudflare_api_token"] = cloudflare_api_token
    network_cfg["cloudflare_api_email"] = cloudflare_api_email
    network_cfg["cloudflare_api_key"] = cloudflare_api_key
    if use_cloudflare:
        apply_cloudflare_realip(network_cfg, v4_cidrs, v6_cidrs)
    else:
        network_cfg["real_ip_enabled"] = False
    if db_values is not None:
        for key, value in db_values.items():
            database_cfg[key] = value

    cfg["monitor"] = monitor_cfg
    cfg["ptlc"] = ptlc_cfg
    cfg["telegram"] = telegram_cfg
    cfg["network"] = network_cfg
    cfg["database"] = database_cfg
    cfg["ai"] = ai_cfg
    cfg["resilience"] = resilience_cfg

    write_config(target, cfg)
    edge_requested = cloudflare_edge_requested(network_cfg)
    edge_applied = run_cloudflare_edge_setup(target) if edge_requested else False
    print("")
    print(f"[config] wrote {target}")
    print(f"[config] panel URL: {panel_url}")
    print(f"[config] Cloudflare proxy real-IP trust: {'yes' if use_cloudflare else 'no'}")
    print(f"[config] Cloudflare domain control confirmed: {cloudflare_domain_control}")
    if edge_requested:
        print(f"[config] Cloudflare edge skip rule: {'applied' if edge_applied else 'NOT applied (see warning above)'}")
    else:
        print("[config] Cloudflare edge skip rule: skipped")
    print(f"[config] Telegram alerts: {'configured' if telegram_token else 'disabled'}")
    print(f"[config] PTLC client key: {'configured' if ptlc_client_key else 'empty'}")
    print(f"[config] PTLC app key: {'configured' if ptlc_app_key else 'empty'}")
    print(f"[config] AI API key: {'configured' if ai_api_key else 'empty'}")
    print(f"[config] Turnstile: {'configured' if turnstile_secret else 'disabled'}")
    print("[config] internal control secrets: configured")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
