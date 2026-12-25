#!/usr/bin/env python3
import argparse
import fcntl
import ipaddress
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path


STATE_FILE = Path(os.environ.get(
    "PTEROPROTECT_SITE_BLACKLIST_FILE",
    "/var/lib/pteroprotect/site_blacklist.json",
))
LOCK_FILE = Path(os.environ.get(
    "PTEROPROTECT_SITE_BLACKLIST_LOCK",
    str(STATE_FILE) + ".lock",
))
INCLUDE_FILE = Path(os.environ.get(
    "PTEROPROTECT_SITE_BLACKLIST_INCLUDE",
    "/etc/nginx/pteroprotect/site_blacklist.inc",
))
NGINX_BIN = os.environ.get("PTEROPROTECT_NGINX_BIN", "nginx")
SYSTEMCTL_BIN = os.environ.get("PTEROPROTECT_SYSTEMCTL_BIN", "systemctl")
CONFIG_FILE = Path(
    os.environ.get("PTEROPROTECT_CONFIG_FILE")
    or (Path(os.environ.get("HEXGR_HOME", "/pteroprotect")) / "config.json")
)


def now_epoch():
    return int(time.time())


def normalize_target(value):
    raw = str(value or "").strip()
    if not raw:
        raise ValueError("empty address")
    if "/" in raw:
        network = ipaddress.ip_network(raw, strict=False)
        if network.version == 6:
            mapped = network.network_address.ipv4_mapped
            if mapped is not None and network.prefixlen == 128:
                return ipaddress.ip_network(f"{mapped}/32", strict=False)
        return network
    address = ipaddress.ip_address(raw)
    if address.version == 6:
        mapped = address.ipv4_mapped
        if mapped is not None:
            address = mapped
    if address.version == 6:
        return ipaddress.ip_network(f"{address}/64", strict=False)
    return ipaddress.ip_network(f"{address}/32", strict=False)


def normalize_stored_key(value):
    raw = str(value or "").strip()
    if not raw:
        raise ValueError("empty address")
    if "/" not in raw:
        return normalize_target(raw)
    return ipaddress.ip_network(raw, strict=False)


def lock_state(exclusive=True):
    LOCK_FILE.parent.mkdir(parents=True, exist_ok=True)
    handle = open(LOCK_FILE, "a+")
    fcntl.flock(handle.fileno(), fcntl.LOCK_EX if exclusive else fcntl.LOCK_SH)
    return handle


def load_state():
    if not STATE_FILE.exists():
        return {"version": 1, "updated": 0, "bans": {}}
    try:
        data = json.loads(STATE_FILE.read_text(encoding="utf-8"))
    except Exception:
        return {"version": 1, "updated": 0, "bans": {}}
    if not isinstance(data, dict):
        return {"version": 1, "updated": 0, "bans": {}}
    bans = data.get("bans")
    if not isinstance(bans, dict):
        bans = {}
    data["bans"] = bans
    return data


def prune_state(data, now=None):
    current = now_epoch() if now is None else now
    bans = data.setdefault("bans", {})
    removed = []
    for key in list(bans.keys()):
        entry = bans.get(key)
        if not isinstance(entry, dict):
            removed.append(key)
            bans.pop(key, None)
            continue
        try:
            expires = int(entry.get("expires") or 0)
        except (TypeError, ValueError):
            expires = 0
        if expires > 0 and expires <= current:
            removed.append(key)
            bans.pop(key, None)
    return removed


def atomic_write(path, text, mode=0o644):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=path.name + ".", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(text)
            handle.flush()
            os.fsync(handle.fileno())
        os.chmod(tmp_name, mode)
        os.replace(tmp_name, path)
    except Exception:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise


def save_state(data):
    data["version"] = 1
    data["updated"] = now_epoch()
    atomic_write(
        STATE_FILE,
        json.dumps(data, sort_keys=True, indent=2, ensure_ascii=True) + "\n",
        mode=0o644,
    )


def load_allow_networks():
    try:
        cfg = json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
    except Exception:
        return []
    if not isinstance(cfg, dict):
        return []
    network_cfg = cfg.get("network")
    if not isinstance(network_cfg, dict):
        return []
    networks = []
    for key in ("essential_allowlist", "trusted_proxy_ipv4_cidrs", "trusted_proxy_ipv6_cidrs"):
        raw = network_cfg.get(key, [])
        if isinstance(raw, str):
            values = [x.strip() for x in raw.replace(",", " ").split() if x.strip()]
        elif isinstance(raw, list):
            values = [str(x).strip() for x in raw if str(x).strip()]
        else:
            continue
        for value in values:
            try:
                networks.append(normalize_stored_key(value))
            except ValueError:
                continue
    return networks


def is_allowlisted(network, allow_networks):
    for allowed in allow_networks:
        if network.version == allowed.version and network.overlaps(allowed):
            return True
    return False


def render_text(data, allow_networks=()):
    lines = []
    for key in sorted(data.get("bans", {}).keys()):
        try:
            network = normalize_stored_key(key)
        except ValueError:
            continue
        if is_allowlisted(network, allow_networks):
            continue
        lines.append(f"{network} 1;")
    if not lines:
        return ""
    return "\n".join(lines) + "\n"


def wait_for_reload():
    if os.environ.get("PTEROPROTECT_SITE_BLACKLIST_NO_RELOAD", "0") == "1":
        return True
    test = subprocess.run([NGINX_BIN, "-t"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    if test.returncode != 0:
        return False
    systemctl = shutil.which(SYSTEMCTL_BIN)
    if systemctl:
        reload = subprocess.run([systemctl, "reload", "nginx"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        if reload.returncode == 0:
            return True
    reload = subprocess.run([NGINX_BIN, "-s", "reload"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return reload.returncode == 0


def sync_store(reload=True, prune=True):
    handle = lock_state(exclusive=True)
    try:
        data = load_state()
        if prune:
            removed = prune_state(data)
            if removed:
                save_state(data)
        allow_networks = load_allow_networks()
        rendered = render_text(data, allow_networks)
        old = None
        if INCLUDE_FILE.exists():
            try:
                old = INCLUDE_FILE.read_text(encoding="utf-8")
            except Exception:
                old = None
        if old == rendered:
            return 0
        atomic_write(INCLUDE_FILE, rendered, mode=0o644)
        if reload and not wait_for_reload():
            atomic_write(INCLUDE_FILE, old if old is not None else "", mode=0o644)
            return 1
        return 0
    finally:
        fcntl.flock(handle.fileno(), fcntl.LOCK_UN)
        handle.close()


def ban_target(value, ttl=3600, reason="manual", no_reload=False):
    network = normalize_target(value)
    try:
        ttl_int = int(ttl)
    except (TypeError, ValueError):
        raise ValueError("ttl must be seconds")
    if ttl_int < 0:
        raise ValueError("ttl must be >= 0")
    if is_allowlisted(network, load_allow_networks()):
        return 0 if no_reload else sync_store(reload=True)
    current = now_epoch()
    expires = 0 if ttl_int == 0 else current + ttl_int
    key = str(network)
    handle = lock_state(exclusive=True)
    try:
        data = load_state()
        prune_state(data, current)
        bans = data.setdefault("bans", {})
        existing = bans.get(key)
        if isinstance(existing, dict):
            try:
                old_expires = int(existing.get("expires") or 0)
            except (TypeError, ValueError):
                old_expires = 0
            if old_expires == 0:
                expires = 0
            elif expires > 0 and old_expires > expires:
                expires = old_expires
        bans[key] = {
            "created": int(existing.get("created")) if isinstance(existing, dict) and existing.get("created") else current,
            "expires": expires,
            "reason": str(reason or "manual")[:120],
        }
        save_state(data)
    finally:
        fcntl.flock(handle.fileno(), fcntl.LOCK_UN)
        handle.close()
    if no_reload:
        return 0
    return sync_store(reload=True)


def unban_target(value, no_reload=False):
    networks = []
    try:
        networks.append(normalize_stored_key(value))
    except ValueError:
        pass
    try:
        networks.append(normalize_target(value))
    except ValueError:
        pass
    handle = lock_state(exclusive=True)
    try:
        data = load_state()
        bans = data.setdefault("bans", {})
        changed = False
        for network in networks:
            key = str(network)
            if key in bans:
                bans.pop(key, None)
                changed = True
        if changed:
            save_state(data)
    finally:
        fcntl.flock(handle.fileno(), fcntl.LOCK_UN)
        handle.close()
    if no_reload:
        return 0
    return sync_store(reload=True)


def list_bans():
    handle = lock_state(exclusive=True)
    try:
        data = load_state()
        removed = prune_state(data)
        if removed:
            save_state(data)
        allow_networks = load_allow_networks()
        for key in sorted(data.get("bans", {}).keys()):
            try:
                network = normalize_stored_key(key)
            except ValueError:
                continue
            if is_allowlisted(network, allow_networks):
                continue
            entry = data["bans"][key]
            expires = entry.get("expires", 0)
            reason = entry.get("reason", "")
            print(f"{key}\t{expires}\t{reason}")
        return 0
    finally:
        fcntl.flock(handle.fileno(), fcntl.LOCK_UN)
        handle.close()


def main(argv=None):
    parser = argparse.ArgumentParser(prog="pteroprotect_site_blacklist.py")
    sub = parser.add_subparsers(dest="command", required=True)
    p_ban = sub.add_parser("ban")
    p_ban.add_argument("address")
    p_ban.add_argument("ttl", nargs="?", default=3600)
    p_ban.add_argument("--reason", default="manual")
    p_ban.add_argument("--no-reload", action="store_true")
    p_unban = sub.add_parser("unban")
    p_unban.add_argument("address")
    p_unban.add_argument("--no-reload", action="store_true")
    p_sync = sub.add_parser("sync")
    p_sync.add_argument("--no-reload", action="store_true")
    p_sync.add_argument("--no-prune", action="store_true")
    sub.add_parser("list")
    args = parser.parse_args(argv)
    try:
        if args.command == "ban":
            return ban_target(args.address, args.ttl, args.reason, args.no_reload)
        if args.command == "unban":
            return unban_target(args.address, args.no_reload)
        if args.command == "sync":
            return sync_store(reload=not args.no_reload, prune=not args.no_prune)
        if args.command == "list":
            return list_bans()
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
