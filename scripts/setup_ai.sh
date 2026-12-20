#!/usr/bin/env bash
set -euo pipefail

PROJECT_DIR="${PROJECT_DIR:-$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)}"
PANEL_DIR="${PANEL_DIR:-/var/www/pterodactyl}"
PANEL_ENV_FILE="${PANEL_ENV_FILE:-${PANEL_DIR}/.env}"
AI_DIR="${PTEROPROTECT_AI_DIR:-/opt/hexai}"
INSTALL_DIR="${INSTALL_DIR:-/pteroprotect}"
SOURCE_DIR="${PTEROPROTECT_AI_SOURCE:-${PROJECT_DIR}/ai_gateway}"
DOCKER_SOCKET="${HEXAI_DOCKER_SOCKET:-/var/run/docker.sock}"
PTERO_VOLUMES="${HEXAI_PTERO_VOLUMES:-/var/lib/pterodactyl/volumes}"
SKIP_DOCKER="${HEXAI_SKIP_DOCKER:-0}"

if [[ -z "${AI_DIR}" || "${AI_DIR}" == "/" || "${AI_DIR}" == "/opt" ]]; then
    printf '[ai-setup] error: refusing unsafe AI install directory: %s\n' "${AI_DIR}" >&2
    exit 1
fi

log() { printf '[ai-setup] %s\n' "$*"; }
warn() { printf '[ai-setup] warning: %s\n' "$*" >&2; }
die() { printf '[ai-setup] error: %s\n' "$*" >&2; exit 1; }

compose_cmd() {
    if docker compose version >/dev/null 2>&1; then
        printf '%s\n' "docker compose"
    elif command -v docker-compose >/dev/null 2>&1; then
        printf '%s\n' "docker-compose"
    else
        return 1
    fi
}

start_docker_daemon() {
    if command -v systemctl >/dev/null 2>&1; then
        systemctl enable --now docker >/dev/null 2>&1 || true
    fi
    if ! docker info >/dev/null 2>&1 && command -v service >/dev/null 2>&1; then
        service docker start >/dev/null 2>&1 || true
    fi
    docker info >/dev/null 2>&1
}

install_docker() {
    if command -v docker >/dev/null 2>&1 && start_docker_daemon && compose_cmd >/dev/null 2>&1; then
        return 0
    fi
    if ! command -v apt-get >/dev/null 2>&1; then
        return 1
    fi
    export DEBIAN_FRONTEND=noninteractive
    apt-get update -y >/dev/null 2>&1 || true
    for packages in "docker.io docker-compose-v2" "docker.io docker-compose-plugin" "docker.io docker-compose"; do
        if apt-get install -y ${packages} >/dev/null 2>&1; then
            break
        fi
    done
    if ! command -v docker >/dev/null 2>&1 || ! compose_cmd >/dev/null 2>&1; then
        if command -v curl >/dev/null 2>&1 || apt-get install -y curl >/dev/null 2>&1; then
            curl -fsSL https://get.docker.com | sh >/dev/null 2>&1 || true
        fi
    fi
    command -v docker >/dev/null 2>&1 && start_docker_daemon && compose_cmd >/dev/null 2>&1
}

read_env_value() {
    local file="$1" key="$2"
    [[ -f "${file}" ]] || return 0
    awk -F= -v wanted="${key}" '
        $1 ~ "^[[:space:]]*" wanted "[[:space:]]*$" {
            value = substr($0, index($0, "=") + 1)
            gsub(/^[[:space:]]+|[[:space:]]+$/, "", value)
            gsub(/^"|"$/, "", value)
            print value
            exit
        }
    ' "${file}"
}

random_secret() {
    if command -v openssl >/dev/null 2>&1; then
        openssl rand -hex 32
    else
        head -c 32 /dev/urandom | od -An -tx1 | tr -d ' \n'
    fi
}

copy_sources() {
    local source="${SOURCE_DIR}"
    [[ -d "${source}" ]] || die "AI source not found at ${source}"
    if [[ "$(readlink -f "${source}")" == "$(readlink -f "${AI_DIR}")" ]]; then
        find "${AI_DIR}/app" "${AI_DIR}/sandbox_runner" -type d -name __pycache__ -prune -exec rm -rf {} + 2>/dev/null || true
        find "${AI_DIR}/app" "${AI_DIR}/sandbox_runner" -type f -exec chmod 0644 {} + 2>/dev/null || true
        find "${AI_DIR}/app" "${AI_DIR}/sandbox_runner" -type d -exec chmod 0755 {} + 2>/dev/null || true
        for item in Dockerfile requirements.txt SOUL.md oc-config.json docker-compose.yml .env.example .dockerignore; do
            [[ -f "${AI_DIR}/${item}" ]] && chmod 0644 "${AI_DIR}/${item}" 2>/dev/null || true
        done
        return 0
    fi
    install -d -m 0755 "${AI_DIR}"
    for item in app sandbox_runner; do
        rm -rf "${AI_DIR:?}/${item}"
        cp -a "${source}/${item}" "${AI_DIR}/${item}"
    done
    for item in Dockerfile requirements.txt SOUL.md oc-config.json docker-compose.yml .env.example .dockerignore; do
        [[ -f "${source}/${item}" ]] || continue
        install -m 0644 "${source}/${item}" "${AI_DIR}/${item}"
    done
    find "${AI_DIR}/app" "${AI_DIR}/sandbox_runner" -type d -name __pycache__ -prune -exec rm -rf {} + 2>/dev/null || true
    find "${AI_DIR}/app" "${AI_DIR}/sandbox_runner" -type f -exec chmod 0644 {} + 2>/dev/null || true
    find "${AI_DIR}/app" "${AI_DIR}/sandbox_runner" -type d -exec chmod 0755 {} + 2>/dev/null || true
}

install -d -m 0755 "${AI_DIR}"
legacy_config=""
if [[ -f "${AI_DIR}/oc-config.json" ]]; then
    legacy_config="$(mktemp)"
    cp "${AI_DIR}/oc-config.json" "${legacy_config}"
fi
copy_sources
install -d -m 0755 "${AI_DIR}/data"
install -d -m 0700 "${AI_DIR}/data/users"
chown -R 10001:10001 "${AI_DIR}/data" >/dev/null 2>&1 || true

admin_password="$(read_env_value "${AI_DIR}/.env" "HEXAI_ADMIN_PASSWORD")"
[[ -n "${admin_password}" ]] || admin_password="$(random_secret | cut -c1-24)"
upstream_key="$(read_env_value "${AI_DIR}/.env" "AI_UPSTREAM_KEY")"
if [[ -z "${upstream_key}" && -f "${INSTALL_DIR}/config.json" ]]; then
    upstream_key="$(python3 - "${INSTALL_DIR}/config.json" <<'PY'
import json
import sys

try:
    with open(sys.argv[1], encoding="utf-8") as fh:
        cfg = json.load(fh)
except (OSError, ValueError):
    cfg = {}
ai = cfg.get("ai") or {}
endpoint = str(ai.get("endpoint", ""))
key = ai.get("api_key", "")
local = any(host in endpoint for host in ("127.0.0.1:18180", "localhost:18180", "[::1]:18180"))
if local and isinstance(key, str) and key.strip():
    print(key.strip())
PY
)"
fi
if [[ -z "${upstream_key}" && -n "${legacy_config}" ]]; then
    upstream_key="$(python3 - "${legacy_config}" <<'PY'
import json
import sys

try:
    with open(sys.argv[1], encoding="utf-8") as fh:
        cfg = json.load(fh)
except (OSError, ValueError):
    cfg = {}
for key in cfg.get("server_keys") or []:
    if isinstance(key, str) and key.strip():
        print(key.strip())
        break
PY
)"
fi
[[ -n "${upstream_key}" ]] || upstream_key="$(random_secret)"
python3 - "${AI_DIR}/oc-config.json" "${legacy_config}" "${admin_password}" "${upstream_key}" <<'PY'
import json
import sys

path, legacy, password, upstream_key = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4]
with open(path, encoding="utf-8") as fh:
    cfg = json.load(fh)
keys = list(cfg.get("server_keys") or [])
if legacy:
    try:
        with open(legacy, encoding="utf-8") as fh:
            old = json.load(fh)
    except (OSError, ValueError):
        old = {}
    for key in old.get("server_keys") or []:
        if isinstance(key, str) and key.strip() and key not in keys:
            keys.append(key)
if upstream_key not in keys:
    keys.append(upstream_key)
cfg["server_keys"] = keys
webui = cfg.setdefault("webui", {})
webui["enabled"] = True
webui["listen"] = "127.0.0.1:18181"
webui["username"] = "admin"
webui.pop("password_hash", None)
webui["password"] = password
webui["session_ttl_minutes"] = 720
with open(path, "w", encoding="utf-8") as fh:
    json.dump(cfg, fh, indent=2)
    fh.write("\n")
PY
warp_stack="ipv4"
if ip -6 route show default 2>/dev/null | grep -q .; then
    warp_stack="dual"
fi
python3 - "${AI_DIR}/oc-config.json" "${warp_stack}" <<'PY'
import json
import sys

path, stack = sys.argv[1], sys.argv[2]
with open(path, encoding="utf-8") as fh:
    cfg = json.load(fh)
warp = cfg.setdefault("warp", {})
warp["enabled"] = True
warp["stack"] = stack
if stack != "ipv6":
    warp["source_ipv6"] = ""
with open(path, "w", encoding="utf-8") as fh:
    json.dump(cfg, fh, indent=2)
    fh.write("\n")
PY
[[ -n "${legacy_config}" ]] && rm -f "${legacy_config}"

panel_secret="$(read_env_value "${PANEL_ENV_FILE}" "PTEROPROTECT_AI_SHARED_SECRET")"
gateway_secret="$(read_env_value "${AI_DIR}/.env" "AI_SHARED_SECRET")"
secret="${panel_secret:-${gateway_secret}}"
[[ -n "${secret}" ]] || secret="$(random_secret)"
model="$(read_env_value "${PANEL_ENV_FILE}" "PTEROPROTECT_AI_MODEL")"
[[ -n "${model}" ]] || model="deepseek-v4.1-flash-free"

docker_gid="988"
docker_socket_path="${DOCKER_SOCKET}"
if [[ -S "${docker_socket_path}" ]]; then
    docker_gid="$(stat -c '%g' "${docker_socket_path}" 2>/dev/null || echo 988)"
fi

tmp_env="$(mktemp "${AI_DIR}/.env.XXXXXX")"
chmod 0600 "${tmp_env}"
{
    printf 'AI_SHARED_SECRET=%s\n' "${secret}"
    printf 'AI_UPSTREAM_KEY=%s\n' "${upstream_key}"
    printf 'AI_UPSTREAM_MODEL=%s\n' "${model}"
    printf 'AI_MAX_STEPS=150\n'
    printf 'AI_SESSION_MAX_BYTES=524288000\n'
    printf 'AI_USER_MAX_BYTES=2147483648\n'
    printf 'AI_ENABLE_SHELL=true\n'
    printf 'AI_ENABLE_BROWSER=true\n'
    printf 'AI_ENABLE_SERVER_SECURITY=true\n'
    printf 'AI_REASONING_EFFORT=high\n'
    printf 'AI_SHELL_TIMEOUT=90\n'
    printf 'AI_CLIENT_TOOL_TIMEOUT=300\n'
    printf 'AI_QUESTION_REVIEW_SECONDS=43200\n'
    printf 'AI_QUESTION_AUTO_ANSWER_SECONDS=64800\n'
    printf 'HEXAI_ADMIN_PASSWORD=%s\n' "${admin_password}"
    printf 'HEXAI_INSTALL_DIR=%s\n' "${AI_DIR}"
    printf 'HEXAI_PTERO_VOLUMES=%s\n' "${PTERO_VOLUMES}"
    printf 'HEXAI_DOCKER_SOCKET=%s\n' "${docker_socket_path}"
    printf 'HEXAI_DOCKER_GID=%s\n' "${docker_gid}"
    printf 'HEXAI_CHROME_URL=http://127.0.0.1:19222\n'
} > "${tmp_env}"
mv -f "${tmp_env}" "${AI_DIR}/.env"
chmod 0600 "${AI_DIR}/.env"

if [[ -f "${PANEL_ENV_FILE}" ]]; then
    python3 - "${PANEL_ENV_FILE}" "${secret}" "${model}" <<'PY'
import os
import re
import sys
from pathlib import Path

path = Path(sys.argv[1])
secret = sys.argv[2]
model = sys.argv[3]
updates = {
    "PTEROPROTECT_AI_ENABLED": "true",
    "PTEROPROTECT_AI_GATEWAY_URL": "http://127.0.0.1:18190",
    "PTEROPROTECT_AI_SHARED_SECRET": secret,
    "PTEROPROTECT_AI_MODEL": model,
    "PTEROPROTECT_AI_MAX_STEPS": "150",
    "PTEROPROTECT_AI_SESSION_MAX_BYTES": "524288000",
    "PTEROPROTECT_AI_USER_MAX_BYTES": "2147483648",
}
lines = path.read_text(encoding="utf-8").splitlines()
key_re = re.compile(r"^\s*([A-Za-z_][A-Za-z0-9_]*)\s*=")
seen = set()
out = []
for line in lines:
    match = key_re.match(line)
    if match and match.group(1) in updates:
        key = match.group(1)
        out.append(f"{key}={updates[key]}")
        seen.add(key)
    else:
        out.append(line)
for key, value in updates.items():
    if key not in seen:
        out.append(f"{key}={value}")
stat = path.stat()
path.write_text("\n".join(out).rstrip("\n") + "\n", encoding="utf-8")
os.chmod(path, stat.st_mode & 0o777)
try:
    os.chown(path, stat.st_uid, stat.st_gid)
except OSError:
    pass
PY
else
    warn "panel env ${PANEL_ENV_FILE} not found; panel will not call the AI until PTEROPROTECT_AI_SHARED_SECRET is set"
fi

if [[ "${SKIP_DOCKER}" == "1" ]]; then
    log "docker start skipped (HEXAI_SKIP_DOCKER=1)"
    exit 0
fi

if ! install_docker; then
    warn "docker or docker compose is unavailable; AI gateway was not started"
    exit 0
fi

compose="$(compose_cmd)" || die "docker compose is unavailable"
cd "${AI_DIR}"
log "pulling browser and engine images..."
${compose} pull chrome oc-engine oc-config-init data-init >/dev/null 2>&1 || warn "could not pull one or more images; continuing with cached images"
log "building gateway and sandbox runner..."
if ! ${compose} build gateway sandbox-runner; then
    die "AI image build failed"
fi
log "starting AI services..."
${compose} up -d --remove-orphans
${compose} up -d data-init >/dev/null 2>&1 || true
${compose} up -d --force-recreate oc-config-init >/dev/null 2>&1 || true
${compose} restart oc-engine >/dev/null 2>&1 || true

wait_url() {
    local url="$1" seconds="$2"
    local deadline=$((SECONDS + seconds))
    while (( SECONDS < deadline )); do
        if curl -fsS --max-time 3 "${url}" >/dev/null 2>&1; then
            return 0
        fi
        sleep 2
    done
    return 1
}

if wait_url "http://127.0.0.1:18180/healthz" 90; then
    log "engine healthy on 127.0.0.1:18180"
else
    warn "engine did not become healthy within 90s; check: docker logs hexai-oc-engine"
fi
if wait_url "http://127.0.0.1:18190/healthz" 90; then
    log "gateway healthy on 127.0.0.1:18190"
else
    warn "gateway did not become healthy within 90s; check: docker logs hexai-gateway"
fi
if wait_url "http://127.0.0.1:19222/json/version" 60; then
    log "browser tools ready on 127.0.0.1:19222"
else
    warn "headless Chrome did not become ready; browser tools will fail until hexai-chrome is healthy"
fi
if wait_url "http://127.0.0.1:18195/healthz" 60; then
    log "sandbox runner ready on 127.0.0.1:18195"
else
    warn "sandbox runner did not become healthy; shell/python tools will fail"
fi

if [[ -f "${PANEL_DIR}/artisan" ]] && command -v php >/dev/null 2>&1; then
    (cd "${PANEL_DIR}" && php artisan optimize:clear >/dev/null 2>&1) || true
fi

log "AI stack installed at ${AI_DIR}"
