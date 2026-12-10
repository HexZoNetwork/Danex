import hashlib
import json
import os
import re
import socket
import stat
import tarfile
import time
import zipfile
from http.client import HTTPConnection
from pathlib import Path
from typing import Any, Dict, List, Optional
from urllib.parse import quote

from . import config

SCRIPT_EXTS = {
    ".php", ".php3", ".php4", ".php5", ".php7", ".php8", ".phtml", ".phar",
    ".jsp", ".jspx", ".asp", ".aspx", ".ashx", ".asmx", ".cgi", ".pl",
    ".py", ".sh", ".bash", ".ps1", ".bat", ".cmd", ".vbs", ".js", ".jar", ".war",
}
ARCHIVE_EXTS = {".zip", ".tar", ".gz", ".tgz", ".bz2", ".xz", ".7z", ".rar"}

CONTENT_RULES = [
    ("high", re.compile(r"(?:eval|assert|shell_exec|passthru|proc_open|popen)\s*\("), "dynamic PHP execution"),
    ("high", re.compile(r"base64_decode\s*\("), "base64 payload decode"),
    ("high", re.compile(r"(?:gzinflate|gzuncompress|str_rot13)\s*\("), "obfuscated payload decode"),
    ("high", re.compile(r"preg_replace\s*\([^\n]*?/e[^\n]*?\)"), "preg_replace /e code execution"),
    ("high", re.compile(r"/dev/tcp/"), "bash reverse shell"),
    ("high", re.compile(r"\bnc\b[^\n]{0,40}-e\b"), "netcat reverse shell"),
    ("high", re.compile(r"bash\s+-i\s+>&"), "interactive bash shell"),
    ("high", re.compile(r"(?:xmrig|minerd|cryptonight|stratum\+tcp)"), "crypto miner"),
    ("high", re.compile(r"certutil[^\n]{0,80}-urlcache"), "certutil download"),
    ("high", re.compile(r"powershell[^\n]{0,80}-(?:enc|encodedcommand)"), "encoded PowerShell"),
    ("high", re.compile(r"(?:wget|curl)\s+[^\n|]{0,300}\|\s*(?:sh|bash)\b"), "remote script pipe"),
    ("medium", re.compile(r"(?:fsockopen|stream_socket_client|socket_create)\s*\("), "raw socket use"),
    ("medium", re.compile(r"(?:IEX|Invoke-Expression|FromBase64String|DownloadString)"), "PowerShell download/exec"),
    ("medium", re.compile(r"chmod\s+\+x\s+"), "chmod executable"),
    ("medium", re.compile(r"\b(?:wget|curl)\s+https?://"), "remote download"),
]

ELF_MAGIC = b"\x7fELF"
PE_MAGIC = b"MZ"


class DockerHTTPConnection(HTTPConnection):
    def __init__(self, socket_path: str, timeout: float = 15.0):
        super().__init__("localhost", timeout=timeout)
        self.socket_path = socket_path

    def connect(self) -> None:
        self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.sock.settimeout(self.timeout)
        self.sock.connect(self.socket_path)


def _docker_get(path: str, timeout: float = 15.0) -> bytes:
    conn = DockerHTTPConnection(config.DOCKER_SOCKET, timeout)
    try:
        conn.request("GET", path)
        response = conn.getresponse()
        body = response.read()
        if response.status >= 400:
            raise RuntimeError(f"docker {response.status}: {body[:300].decode('utf-8', 'replace')}")
        return body
    finally:
        conn.close()


def _containers() -> List[Dict[str, Any]]:
    raw = _docker_get("/containers/json?all=1")
    data = json.loads(raw)
    return data if isinstance(data, list) else []


def _resolve(uuid: str) -> Dict[str, Any]:
    wanted = (uuid or "").strip().lower()
    if not wanted:
        raise ValueError("server uuid is required")
    if not re.fullmatch(r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}", wanted):
        raise ValueError("invalid server uuid")
    for item in _containers():
        names = [str(name).lstrip("/").lower() for name in (item.get("Names") or [])]
        labels = item.get("Labels") or {}
        label_uuid = str(labels.get("PterodactylServerUUID", "")).lower()
        if label_uuid == wanted or any(name == wanted for name in names):
            return item
    raise ValueError(f"no Pterodactyl container found for {uuid}")


def _demux_logs(raw: bytes) -> str:
    frames: List[bytes] = []
    index = 0
    while index + 8 <= len(raw) and raw[index] in (0, 1, 2):
        size = int.from_bytes(raw[index + 4:index + 8], "big")
        frames.append(raw[index + 8:index + 8 + size])
        index += 8 + size
    if frames:
        return b"".join(frames).decode("utf-8", "replace")
    return raw.decode("utf-8", "replace")


def list_servers() -> Dict[str, Any]:
    rows = []
    pattern = re.compile(r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$")
    for item in _containers():
        names = [str(name).lstrip("/") for name in (item.get("Names") or [])]
        labels = item.get("Labels") or {}
        name = names[0] if names else ""
        uuid = labels.get("PterodactylServerUUID") or (name if pattern.match(name) else "")
        if not uuid:
            continue
        rows.append(
            {
                "uuid": uuid,
                "name": name,
                "image": item.get("Image"),
                "state": item.get("State"),
                "status": item.get("Status"),
                "ports": item.get("Ports"),
            }
        )
    return {"count": len(rows), "servers": rows}


def server_status(uuid: Optional[str] = None) -> Dict[str, Any]:
    if not uuid:
        rows = []
        pattern = re.compile(r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$")
        for item in _containers():
            names = [str(name).lstrip("/") for name in (item.get("Names") or [])]
            label_uuid = (item.get("Labels") or {}).get("PterodactylServerUUID")
            if not label_uuid and not (names and pattern.match(names[0])):
                continue
            try:
                rows.append(_status_for_container(item["Id"]))
            except Exception as exc:
                rows.append({"uuid": label_uuid or (names[0] if names else ""), "error": str(exc)})
        return {"count": len(rows), "servers": rows}
    item = _resolve(uuid)
    return _status_for_container(item["Id"])


def _status_for_container(container_id: str) -> Dict[str, Any]:
    info = json.loads(_docker_get(f"/containers/{container_id}/json"))
    state = info.get("State") or {}
    config_info = info.get("Config") or {}
    labels = config_info.get("Labels") or {}
    name = (info.get("Name") or "").lstrip("/")
    uuid = labels.get("PterodactylServerUUID") or ""
    if not uuid and re.fullmatch(r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}", name):
        uuid = name
    stats: Dict[str, Any] = {}
    try:
        raw_stats = json.loads(_docker_get(f"/containers/{container_id}/stats?stream=false", timeout=10))
        cpu = raw_stats.get("cpu_stats") or {}
        pre = raw_stats.get("precpu_stats") or {}
        cpu_total = ((cpu.get("cpu_usage") or {}).get("total_usage") or 0) - ((pre.get("cpu_usage") or {}).get("total_usage") or 0)
        system_total = (cpu.get("system_cpu_usage") or 0) - (pre.get("system_cpu_usage") or 0)
        online = (cpu.get("online_cpus") or len((cpu.get("cpu_usage") or {}).get("percpu_usage") or []) or 1)
        memory = raw_stats.get("memory_stats") or {}
        memory_usage = memory.get("usage") or 0
        memory_cache = (memory.get("stats") or {}).get("cache") or 0
        memory_limit = memory.get("limit") or 0
        stats = {
            "cpu_percent": round((cpu_total / system_total) * online * 100, 2) if system_total > 0 else 0,
            "memory_used_mb": round(max(0, memory_usage - memory_cache) / 1024 / 1024, 2),
            "memory_limit_mb": round(memory_limit / 1024 / 1024, 2),
            "pids": (raw_stats.get("pids_stats") or {}).get("current"),
            "networks": raw_stats.get("networks") or {},
        }
    except Exception as exc:
        stats = {"error": str(exc)}
    return {
        "uuid": uuid,
        "name": name,
        "image": (config_info.get("Image") or ""),
        "state": state.get("Status"),
        "running": bool(state.get("Running")),
        "started_at": state.get("StartedAt"),
        "restart_count": info.get("RestartCount"),
        "oom_killed": bool(state.get("OOMKilled")),
        "exit_code": state.get("ExitCode"),
        "ports": (info.get("NetworkSettings") or {}).get("Ports"),
        "stats": stats,
    }


def server_logs(uuid: str, tail: int = 200) -> Dict[str, Any]:
    item = _resolve(uuid)
    tail = max(1, min(int(tail or 200), 2000))
    raw = _docker_get(f"/containers/{item['Id']}/logs?stdout=1&stderr=1&timestamps=0&tail={tail}")
    return {"uuid": uuid, "tail": tail, "logs": _demux_logs(raw)[-60000:]}


def _volume_root(uuid: str) -> Path:
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}", uuid or ""):
        raise ValueError("invalid server uuid")
    root = (Path(config.PTERO_VOLUMES_DIR) / uuid).resolve()
    if not root.is_dir():
        raise ValueError(f"volume not found for {uuid}")
    return root


def _inside(root: Path, target: Path) -> bool:
    try:
        target.relative_to(root)
        return True
    except ValueError:
        return False


def _hash_file(path: Path, limit: int = 32 * 1024 * 1024) -> str:
    digest = hashlib.sha256()
    read = 0
    with path.open("rb") as handle:
        while read < limit:
            chunk = handle.read(min(1024 * 1024, limit - read))
            if not chunk:
                break
            digest.update(chunk)
            read += len(chunk)
    return digest.hexdigest()


def _scan_content(path: Path) -> List[str]:
    try:
        with path.open("rb") as handle:
            head = handle.read(512 * 1024)
    except OSError:
        return []
    reasons: List[str] = []
    if head.startswith(ELF_MAGIC):
        reasons.append("ELF executable")
    elif head.startswith(PE_MAGIC):
        reasons.append("Windows PE executable")
    if b"\x00" in head[:4096]:
        return reasons
    text = head.decode("utf-8", "replace")
    for _severity, pattern, reason in CONTENT_RULES:
        if pattern.search(text):
            reasons.append(reason)
    return reasons


def _scan_zip(path: Path, findings: List[Dict[str, Any]]) -> None:
    try:
        with zipfile.ZipFile(path) as archive:
            total = 0
            compressed = 0
            for info in archive.infolist():
                if len(findings) >= 500:
                    break
                name = info.filename
                parts = Path(name.replace("\\", "/")).parts
                if name.startswith("/") or ".." in parts:
                    findings.append({"severity": "high", "path": str(path), "reason": "archive path traversal", "detail": name})
                mode = (info.external_attr >> 16) & 0o170000
                if mode == stat.S_IFLNK:
                    findings.append({"severity": "high", "path": str(path), "reason": "archive symlink entry", "detail": name})
                total += info.file_size
                compressed += info.compress_size
                if info.file_size > 200 * 1024 * 1024:
                    findings.append({"severity": "medium", "path": str(path), "reason": "archive contains huge entry", "detail": f"{name} ({info.file_size} bytes)"})
                if Path(name).suffix.lower() in SCRIPT_EXTS:
                    findings.append({"severity": "medium", "path": str(path), "reason": "archive contains script/executable", "detail": name})
            if total > 500 * 1024 * 1024 and compressed > 0 and total / compressed > 100:
                findings.append({"severity": "high", "path": str(path), "reason": "zip bomb pattern", "detail": f"{total} bytes from {compressed}"})
    except (zipfile.BadZipFile, OSError, RuntimeError):
        return


def _scan_tar(path: Path, findings: List[Dict[str, Any]]) -> None:
    try:
        with tarfile.open(path, "r:*") as archive:
            total = 0
            for member in archive.getmembers():
                if len(findings) >= 500:
                    break
                name = member.name
                parts = Path(name.replace("\\", "/")).parts
                if name.startswith("/") or ".." in parts:
                    findings.append({"severity": "high", "path": str(path), "reason": "archive path traversal", "detail": name})
                if member.issym() or member.islnk():
                    findings.append({"severity": "high", "path": str(path), "reason": "archive link entry", "detail": name})
                total += member.size
                if member.size > 200 * 1024 * 1024:
                    findings.append({"severity": "medium", "path": str(path), "reason": "archive contains huge entry", "detail": f"{name} ({member.size} bytes)"})
                if Path(name).suffix.lower() in SCRIPT_EXTS:
                    findings.append({"severity": "medium", "path": str(path), "reason": "archive contains script/executable", "detail": name})
            if total > 2 * 1024 * 1024 * 1024:
                findings.append({"severity": "medium", "path": str(path), "reason": "archive expands over 2GB", "detail": str(total)})
    except (tarfile.TarError, OSError, RuntimeError):
        return


def scan_files(uuid: str, path: str = "/", max_files: int = 3000, recent_hours: int = 24) -> Dict[str, Any]:
    root = _volume_root(uuid)
    target = (root / (path or "").lstrip("/")).resolve()
    if not _inside(root, target):
        raise ValueError("path escapes the server volume")
    if not target.exists():
        raise ValueError("path not found")
    limit = max(1, min(int(max_files or 3000), 20000))
    cutoff = time.time() - max(1, min(int(recent_hours or 24), 720)) * 3600
    findings: List[Dict[str, Any]] = []
    seen = set()
    recent: List[Dict[str, Any]] = []
    archives: List[Dict[str, Any]] = []
    scanned_files = 0
    scanned_bytes = 0
    truncated = False

    def add(severity: str, item_path: str, reason: str, detail: str = "") -> None:
        key = (severity, item_path, reason, detail)
        if key in seen or len(findings) >= 500:
            return
        seen.add(key)
        findings.append({"severity": severity, "path": item_path, "reason": reason, "detail": detail})

    for dirpath, dirnames, filenames in os.walk(target, followlinks=False):
        current = Path(dirpath)
        for dirname in list(dirnames):
            child = current / dirname
            if child.is_symlink():
                add("high", str(child), "symlink inside server volume", os.readlink(child))
        for filename in filenames:
            if scanned_files >= limit:
                truncated = True
                break
            child = current / filename
            try:
                stat_info = child.lstat()
            except OSError:
                continue
            if stat.S_ISLNK(stat_info.st_mode):
                add("high", str(child), "symlink inside server volume", os.readlink(child))
                continue
            if not stat.S_ISREG(stat_info.st_mode):
                continue
            scanned_files += 1
            scanned_bytes += stat_info.st_size
            if stat_info.st_mode & (stat.S_ISUID | stat.S_ISGID):
                add("high", str(child), "setuid/setgid file")
            if stat_info.st_size > 0 and stat_info.st_mtime >= cutoff:
                if len(recent) < 80:
                    recent.append(
                        {
                            "path": str(child),
                            "size": stat_info.st_size,
                            "mtime": int(stat_info.st_mtime),
                            "sha256": _hash_file(child) if stat_info.st_size <= 32 * 1024 * 1024 else "",
                        }
                    )
            suffix = child.suffix.lower()
            if suffix in SCRIPT_EXTS:
                severity = "medium" if current == root else "low"
                add(severity, str(child), "script/executable in server volume", suffix)
            for reason in _scan_content(child):
                severity = "medium" if reason in {"ELF executable", "Windows PE executable"} else "high"
                add(severity, str(child), reason)
            if suffix in ARCHIVE_EXTS or zipfile.is_zipfile(child):
                archives.append({"path": str(child), "size": stat_info.st_size, "mtime": int(stat_info.st_mtime)})
                if suffix in {".zip", ".jar", ".war"} or zipfile.is_zipfile(child):
                    _scan_zip(child, findings)
                if suffix in {".tar", ".tgz", ".gz", ".bz2", ".xz"}:
                    _scan_tar(child, findings)
            if len(findings) >= 500:
                truncated = True
        if scanned_files >= limit:
            truncated = True
            break

    severity_order = {"high": 0, "medium": 1, "low": 2}
    findings.sort(key=lambda item: (severity_order.get(item["severity"], 3), item["path"]))
    recent.sort(key=lambda item: item["mtime"], reverse=True)
    return {
        "uuid": uuid,
        "root": str(target),
        "scanned": {"files": scanned_files, "bytes": scanned_bytes, "truncated": truncated, "limit": limit},
        "summary": {
            "high": sum(1 for item in findings if item["severity"] == "high"),
            "medium": sum(1 for item in findings if item["severity"] == "medium"),
            "low": sum(1 for item in findings if item["severity"] == "low"),
            "archives": len(archives),
        },
        "findings": findings[:250],
        "recent": recent[:50],
        "archives": archives[:50],
    }


def security_audit(uuid: str, max_files: int = 5000) -> Dict[str, Any]:
    status = server_status(uuid)
    logs = server_logs(uuid, 120)
    scan = scan_files(uuid, "/", max_files=max_files, recent_hours=72)
    return {"status": status, "logs": logs, "scan": scan}
