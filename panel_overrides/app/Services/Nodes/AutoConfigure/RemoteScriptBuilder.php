<?php

namespace Pterodactyl\Services\Nodes\AutoConfigure;

class RemoteScriptBuilder
{
    public function build(int $wingsPort, string $fallbackRange, string $firewallMode, string $nodeYamlB64, bool $protectedMode, string $nodeFqdn = ''): string
    {
        $port = max(1, min(65535, $wingsPort));
        $range = preg_replace('/[^0-9,\-]/', '', $fallbackRange) ?: '8081-8099';
        $mode = $firewallMode === 'minimal' ? 'minimal' : 'auto';
        $safeYaml = preg_replace('/[^A-Za-z0-9+\/=]/', '', $nodeYamlB64) ?: '';
        $protected = $protectedMode ? '1' : '0';
        $fqdn = strtolower(trim($nodeFqdn));
        if (!preg_match('/^[a-z0-9]([a-z0-9.-]*[a-z0-9])?$/', $fqdn) || !str_contains($fqdn, '.')) {
            $fqdn = '';
        }

        $script = <<<'BASH'
set -euo pipefail
export DEBIAN_FRONTEND=noninteractive
WINGS_PORT="__WINGS_PORT__"
FALLBACK_RANGE="__FALLBACK_RANGE__"
FIREWALL_MODE="__FIREWALL_MODE__"
NODE_YAML_B64="__NODE_YAML_B64__"
PROTECTED_MODE="__PROTECTED_MODE__"
NODE_FQDN="__NODE_FQDN__"

CONFIG_DIR="/etc/pterodactyl"
CONFIG_FILE="${CONFIG_DIR}/config.yml"
CONFIG_STAGED="${CONFIG_DIR}/config.yml.danex-new"
CONFIG_BACKUP="${CONFIG_DIR}/config.yml.danex-bak"
WINGS_GUARD_CONF="/etc/nginx/sites-available/wings-guard.conf"
WINGS_GUARD_ENABLED="/etc/nginx/sites-enabled/wings-guard.conf"
WINGS_GUARD_BACKUP="/etc/nginx/sites-available/wings-guard.conf.danex-bak"
PROTECTED_UPSTREAM_PORT="18080"
HAD_CONFIG=0
HAD_GUARD_LINK=0
HAD_GUARD_CONF=0
WAS_ACTIVE=0
CHANGES=0
ROLLED_BACK=0

trap 'rm -f "${CONFIG_STAGED}"' EXIT

log() { printf '[%s] %s\n' "$(date -u +%FT%TZ)" "$*"; }

detect_pm() {
  if command -v apt-get >/dev/null 2>&1; then echo apt; return; fi
  if command -v dnf >/dev/null 2>&1; then echo dnf; return; fi
  if command -v yum >/dev/null 2>&1; then echo yum; return; fi
  echo unknown
}

install_deps() {
  local pm
  pm="$(detect_pm)"
  case "$pm" in
    apt)
      apt-get update -y
      apt-get install -y curl tar jq ufw ca-certificates gnupg lsb-release python3 openssl iproute2
      ;;
    dnf)
      dnf install -y curl tar jq firewalld ca-certificates python3 openssl iproute
      ;;
    yum)
      yum install -y curl tar jq firewalld ca-certificates python3 openssl iproute
      ;;
    *)
      log "unsupported package manager"
      exit 21
      ;;
  esac
}

install_certbot() {
  if command -v certbot >/dev/null 2>&1; then
    return 0
  fi
  local pm
  pm="$(detect_pm)"
  case "$pm" in
    apt)
      apt-get install -y certbot
      ;;
    dnf)
      dnf install -y certbot
      ;;
    yum)
      yum install -y certbot
      ;;
    *)
      log "tls_certbot_install_failed_unsupported_pm"
      return 1
      ;;
  esac
  if ! command -v certbot >/dev/null 2>&1; then
    log "tls_certbot_install_failed"
    return 1
  fi
}

install_docker() {
  if command -v docker >/dev/null 2>&1; then
    return
  fi
  local pm
  pm="$(detect_pm)"
  case "$pm" in
    apt)
      install -m 0755 -d /etc/apt/keyrings
      if [[ ! -f /etc/apt/keyrings/docker.asc ]]; then
        curl -fsSL https://download.docker.com/linux/ubuntu/gpg -o /etc/apt/keyrings/docker.asc
        chmod a+r /etc/apt/keyrings/docker.asc
      fi
      . /etc/os-release
      echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.asc] https://download.docker.com/linux/ubuntu ${VERSION_CODENAME} stable" >/etc/apt/sources.list.d/docker.list
      apt-get update -y
      apt-get install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
      ;;
    dnf)
      dnf -y install dnf-plugins-core
      dnf config-manager --add-repo https://download.docker.com/linux/centos/docker-ce.repo
      dnf -y install docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
      ;;
    yum)
      yum -y install yum-utils
      yum-config-manager --add-repo https://download.docker.com/linux/centos/docker-ce.repo
      yum -y install docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
      ;;
    *)
      log "cannot install docker on unsupported package manager"
      exit 22
      ;;
  esac
  systemctl enable --now docker
}

port_in_use() {
  ss -ltn "( sport = :$1 )" | grep -q ":$1"
}

port_owned_by_wings() {
  local line
  line="$(ss -ltnp "( sport = :$1 )" 2>/dev/null | awk 'NR>1{print; exit}' || true)"
  [[ -n "$line" ]] || return 1
  printf '%s' "$line" | grep -Eiq 'users:\(\("wings"|/usr/(local/)?bin/wings|wings\.service'
}

pick_port() {
  if [[ "$PROTECTED_MODE" == "1" && "$WINGS_PORT" == "$PROTECTED_UPSTREAM_PORT" ]]; then
    :
  elif ! port_in_use "$WINGS_PORT"; then
    echo "$WINGS_PORT"
    return
  elif port_owned_by_wings "$WINGS_PORT"; then
    echo "$WINGS_PORT"
    return
  fi

  IFS=',' read -r -a segments <<< "$FALLBACK_RANGE"
  for seg in "${segments[@]}"; do
    if [[ "$seg" == *-* ]]; then
      start="${seg%-*}"
      end="${seg#*-}"
      for ((p=start; p<=end; p++)); do
        if [[ "$PROTECTED_MODE" == "1" && "$p" == "$PROTECTED_UPSTREAM_PORT" ]]; then continue; fi
        if ! port_in_use "$p"; then echo "$p"; return; fi
      done
    else
      if [[ "$PROTECTED_MODE" == "1" && "$seg" == "$PROTECTED_UPSTREAM_PORT" ]]; then continue; fi
      if ! port_in_use "$seg"; then echo "$seg"; return; fi
    fi
  done
  log "no_free_wings_port"
  exit 31
}

configure_firewall() {
  local p="$1"
  if [[ "$FIREWALL_MODE" != "auto" && "$FIREWALL_MODE" != "minimal" ]]; then
    return
  fi

  if command -v ufw >/dev/null 2>&1; then
    ufw allow "$p"/tcp || true
    ufw allow 2022/tcp || true
  fi
  if command -v firewall-cmd >/dev/null 2>&1; then
    systemctl enable --now firewalld || true
    firewall-cmd --permanent --add-port="$p"/tcp || true
    firewall-cmd --permanent --add-port=2022/tcp || true
    firewall-cmd --reload || true
  fi
  if command -v semanage >/dev/null 2>&1; then
    semanage port -a -t http_port_t -p tcp "$p" >/dev/null 2>&1 || semanage port -m -t http_port_t -p tcp "$p" >/dev/null 2>&1 || true
  fi
}

install_wings() {
  if ! command -v wings >/dev/null 2>&1; then
    local arch
    case "$(uname -m)" in
      x86_64|amd64) arch="amd64" ;;
      aarch64|arm64) arch="arm64" ;;
      *)
        log "unsupported_wings_arch arch=$(uname -m)"
        exit 23
        ;;
    esac
    curl -fsSL "https://github.com/pterodactyl/wings/releases/latest/download/wings_linux_${arch}" -o /usr/local/bin/wings
    chmod +x /usr/local/bin/wings
  fi
}

write_unit() {
  cat >/etc/systemd/system/wings.service <<'UNIT'
[Unit]
Description=Pterodactyl Wings Daemon
After=network-online.target docker.service
Requires=docker.service
Wants=network-online.target

[Service]
User=root
WorkingDirectory=/etc/pterodactyl
LimitNOFILE=4096
PIDFile=/var/run/wings/daemon.pid
ExecStart=/usr/local/bin/wings
Restart=on-failure
StartLimitInterval=180
StartLimitBurst=30
TimeoutStopSec=60

[Install]
WantedBy=multi-user.target
UNIT
}

write_node_config() {
  mkdir -p "$CONFIG_DIR"
  umask 077
  printf '%s' "$NODE_YAML_B64" | base64 -d >"$CONFIG_STAGED"
  chmod 600 "$CONFIG_STAGED"
}

patch_node_config() {
  local public_port="$1"
  python3 - "$CONFIG_STAGED" "$PROTECTED_MODE" "$public_port" "$NODE_FQDN" <<'PY'
import re
import sys
from pathlib import Path

path = Path(sys.argv[1])
protected = sys.argv[2] == "1"
public_port = sys.argv[3]
node_fqdn = sys.argv[4]
lines = path.read_text().splitlines()
out = []
i = 0
while i < len(lines):
    line = lines[i]
    if re.match(r'^api:\s*$', line):
        out.append(line)
        i += 1
        section = []
        while i < len(lines) and (lines[i].strip() == "" or lines[i][:1] in (" ", "\t")):
            section.append(lines[i])
            i += 1
        new_section = []
        has_port = False
        j = 0
        while j < len(section):
            sec_line = section[j]
            if re.match(r'^  ssl:\s*$', sec_line):
                new_section.append(sec_line)
                j += 1
                existing = {}
                while j < len(section) and (section[j].strip() == "" or section[j].startswith("    ")):
                    match = re.match(r'^    (enabled|cert|key):\s*(.*)$', section[j])
                    if match:
                        existing[match.group(1)] = match.group(2).strip()
                    j += 1
                default_base = f"/etc/letsencrypt/live/{node_fqdn}" if node_fqdn else ""
                cert = existing.get("cert") or (f"{default_base}/fullchain.pem" if default_base else "")
                key = existing.get("key") or (f"{default_base}/privkey.pem" if default_base else "")
                new_section.append("    enabled: false" if protected else "    enabled: true")
                if cert:
                    new_section.append(f"    cert: {cert}")
                if key:
                    new_section.append(f"    key: {key}")
                continue
            if re.match(r'^  host:\s*', sec_line):
                new_section.append("  host: 127.0.0.1" if protected else sec_line)
            elif re.match(r'^  port:\s*', sec_line):
                new_section.append("  port: 18080" if protected else f"  port: {public_port}")
                has_port = True
            else:
                new_section.append(sec_line)
            j += 1
        if not has_port:
            raise SystemExit("api.port missing from node configuration")
        out.extend(new_section)
        continue
    if re.match(r'^system:\s*$', line):
        out.append(line)
        i += 1
        section = []
        while i < len(lines) and (lines[i].strip() == "" or lines[i][:1] in (" ", "\t")):
            section.append(lines[i])
            i += 1
        new_section = []
        has_check = False
        for sec_line in section:
            if re.match(r'^  check_permissions_on_boot:\s*', sec_line):
                new_section.append("  check_permissions_on_boot: true")
                has_check = True
                continue
            new_section.append(sec_line)
        if not has_check:
            new_section.append("  check_permissions_on_boot: true")
        out.extend(new_section)
        continue
    if re.match(r'^ignore_panel_config_updates:\s*', line):
        if protected:
            out.append("ignore_panel_config_updates: true")
        i += 1
        continue
    out.append(line)
    i += 1

if protected and not any(l.startswith("ignore_panel_config_updates:") for l in out):
    out.append("ignore_panel_config_updates: true")

path.write_text("\n".join(out) + "\n")
PY
}

config_ssl_enabled() {
  awk '
    /^api:[[:space:]]*$/ { in_api=1; next }
    in_api && /^[^[:space:]]/ { in_api=0 }
    in_api && /^  ssl:[[:space:]]*$/ { in_ssl=1; next }
    in_ssl && /^  [^[:space:]]/ { in_ssl=0 }
    in_ssl && /^    enabled:/ { print $2; exit }
  ' "$CONFIG_STAGED" | tr -d '"[:space:]' | tr 'A-Z' 'a-z'
}

config_cert() {
  awk -F': ' '/^    cert:[[:space:]]*/{print $2; exit}' "$CONFIG_STAGED" | tr -d "\"'[:space:]"
}

config_key() {
  awk -F': ' '/^    key:[[:space:]]*/{print $2; exit}' "$CONFIG_STAGED" | tr -d "\"'[:space:]"
}

install_certbot_hook() {
  mkdir -p /etc/letsencrypt/renewal-hooks/deploy
  cat >/etc/letsencrypt/renewal-hooks/deploy/pteroprotect-wings-tls <<'HOOK'
#!/usr/bin/env bash
set -euo pipefail
lineage="${RENEWED_LINEAGE:-}"
[[ -n "${lineage}" ]] || exit 0
config="/etc/pterodactyl/config.yml"
[[ -f "${config}" ]] || exit 0
if grep -Fq "cert: ${lineage}/fullchain.pem" "${config}" && systemctl is-active --quiet wings; then
    systemctl try-restart wings || true
fi
HOOK
  chmod 0755 /etc/letsencrypt/renewal-hooks/deploy/pteroprotect-wings-tls
}

ensure_tls_certificate() {
  local cert="$1"
  local key="$2"
  if [[ -n "$cert" && -n "$key" && -s "$cert" && -s "$key" ]]; then
    install_certbot_hook
    return 0
  fi

  local lineage=""
  if [[ "$cert" =~ ^/etc/letsencrypt/live/([^/]+)/fullchain\.pem$ ]]; then
    lineage="${BASH_REMATCH[1]}"
  fi
  if [[ -z "$lineage" || "$cert" != "/etc/letsencrypt/live/${lineage}/fullchain.pem" || "$key" != "/etc/letsencrypt/live/${lineage}/privkey.pem" ]]; then
    log "tls_cert_missing cert=$cert key=$key"
    return 1
  fi
  if [[ ! "$lineage" =~ ^[A-Za-z0-9]([A-Za-z0-9.-]*[A-Za-z0-9])?$ || "$lineage" != *.* || "$lineage" =~ ^[0-9.]+$ ]]; then
    log "tls_cert_domain_invalid domain=$lineage"
    return 1
  fi

  install_certbot || return 1
  if port_in_use 80; then
    log "tls_cert_port80_busy"
    return 1
  fi
  log "tls_cert_issuing domain=$lineage"
  if ! certbot certonly --standalone --non-interactive --agree-tos --register-unsafely-without-email --keep-until-expiring --preferred-challenges http --http-01-port 80 -d "$lineage"; then
    log "tls_cert_issue_failed domain=$lineage"
    return 1
  fi
  if [[ ! -s "$cert" || ! -s "$key" ]]; then
    log "tls_cert_missing_after_issue"
    return 1
  fi
  install_certbot_hook
}

certificate_matches_host() {
  local cert="$1"
  local host="$2"
  [[ -s "$cert" ]] || return 1
  if ! command -v openssl >/dev/null 2>&1; then
    log "openssl_missing"
    return 1
  fi
  if ! openssl x509 -in "$cert" -noout -checkend 86400 >/dev/null 2>&1; then
    return 1
  fi
  local san name suffix prefix
  san="$(openssl x509 -in "$cert" -noout -ext subjectAltName 2>/dev/null | tr ',' '\n' | sed -n 's/^[[:space:]]*DNS:[[:space:]]*//p' | sed 's/[[:space:]]*$//')"
  [[ -n "$san" ]] || return 1
  while IFS= read -r name; do
    [[ -z "$name" ]] && continue
    if [[ "$name" == "$host" ]]; then
      return 0
    fi
    if [[ "$name" == \*.* ]]; then
      suffix="${name#*.}"
      if [[ "$host" == *".${suffix}" ]]; then
        prefix="${host%.${suffix}}"
        if [[ -n "$prefix" && "$prefix" != *.* ]]; then
          return 0
        fi
      fi
    fi
  done <<< "$san"
  return 1
}

node_fqdn_valid() {
  [[ -n "$NODE_FQDN" ]] || return 1
  [[ "$NODE_FQDN" =~ ^[a-z0-9]([a-z0-9.-]*[a-z0-9])?$ ]] || return 1
  [[ "$NODE_FQDN" == *.* ]] || return 1
  [[ ! "$NODE_FQDN" =~ ^[0-9.]+$ ]] || return 1
}

prepare_direct_mode() {
  local cert key
  if ! node_fqdn_valid; then
    log "direct_mode_requires_dns_fqdn node=${NODE_FQDN:-none}"
    return 1
  fi
  if [[ "$(config_ssl_enabled)" != "true" ]]; then
    log "direct_mode_tls_patch_failed"
    return 1
  fi
  cert="$(config_cert)"
  key="$(config_key)"
  ensure_tls_certificate "$cert" "$key" || return 1
  if ! certificate_matches_host "$cert" "$NODE_FQDN"; then
    log "direct_mode_cert_host_mismatch host=${NODE_FQDN} cert=${cert}"
    return 1
  fi
}

preflight_protected_mode() {
  local cert key code
  if ! node_fqdn_valid; then
    log "protected_mode_requires_dns_fqdn node=${NODE_FQDN:-none}"
    return 1
  fi
  cert="$(config_cert)"
  key="$(config_key)"
  if [[ -z "$cert" || -z "$key" || ! -s "$cert" || ! -s "$key" ]]; then
    log "protected_mode_missing_tls_cert"
    return 1
  fi
  if ! certificate_matches_host "$cert" "$NODE_FQDN"; then
    log "protected_mode_cert_host_mismatch host=${NODE_FQDN} cert=${cert}"
    return 1
  fi
  if ! command -v nginx >/dev/null 2>&1; then
    log "protected_mode_missing_nginx"
    return 1
  fi
  if ! systemctl is-active --quiet nginx; then
    log "protected_mode_nginx_inactive"
    return 1
  fi
  if ! systemctl is-active --quiet pteroprotect-challenge; then
    log "protected_mode_missing_challenge_guard"
    return 1
  fi
  code="$(curl -sS -m 3 -o /dev/null -w '%{http_code}' http://127.0.0.1:18444/check-token 2>/dev/null || true)"
  if [[ ! "$code" =~ ^[234][0-9][0-9]$ ]]; then
    log "protected_mode_challenge_unreachable code=${code:-none}"
    return 1
  fi
  if port_in_use "$PROTECTED_UPSTREAM_PORT" && ! port_owned_by_wings "$PROTECTED_UPSTREAM_PORT"; then
    log "protected_mode_upstream_busy port=${PROTECTED_UPSTREAM_PORT}"
    return 1
  fi
  install_certbot_hook
}

configure_wings_guard() {
  local public_port="$1"
  local cert key ssl_options
  cert="$(awk -F': ' '/^    cert:[[:space:]]*/{print $2; exit}' "$CONFIG_FILE" | tr -d "\"'[:space:]")"
  key="$(awk -F': ' '/^    key:[[:space:]]*/{print $2; exit}' "$CONFIG_FILE" | tr -d "\"'[:space:]")"
  if [[ ! -f "$cert" || ! -f "$key" ]]; then
    log "wings_guard_missing_cert"
    return 1
  fi
  if ! command -v nginx >/dev/null 2>&1; then
    log "wings_guard_missing_nginx"
    return 1
  fi
  if [[ -f /etc/letsencrypt/options-ssl-nginx.conf ]]; then
    ssl_options="    include /etc/letsencrypt/options-ssl-nginx.conf;"
  else
    ssl_options="    ssl_protocols TLSv1.2 TLSv1.3;
    ssl_prefer_server_ciphers off;"
  fi

  cat >"$WINGS_GUARD_CONF" <<EOF
upstream pteroprotect_wings_pool {
    server 127.0.0.1:18080 max_fails=3 fail_timeout=3s;
    keepalive 128;
}

server {
    listen ${public_port} ssl;
    listen [::]:${public_port} ssl;
    server_name _;
    ssl_certificate ${cert};
    ssl_certificate_key ${key};
${ssl_options}
    access_log /var/log/nginx/pteroprotect.access.log combined;

    location = /__pteroprotect/challenge/check_token {
        internal;
        proxy_pass http://127.0.0.1:18444/check-token;
        proxy_http_version 1.1;
        proxy_set_header Host \$host;
        proxy_set_header X-Real-IP \$remote_addr;
        proxy_set_header X-Forwarded-For \$remote_addr;
        proxy_set_header X-PteroProtect-Internal 1;
        proxy_set_header User-Agent \$http_user_agent;
        proxy_set_header Authorization \$http_authorization;
        proxy_set_header Content-Length "";
        proxy_pass_request_body off;
        proxy_connect_timeout 300ms;
        proxy_send_timeout 1s;
        proxy_read_timeout 1s;
    }

    location @drop_cto {
        return 444;
    }

    location @wings_upstream {
        proxy_pass http://pteroprotect_wings_pool;
        proxy_http_version 1.1;
        proxy_set_header Host \$host;
        proxy_set_header X-Real-IP \$remote_addr;
        proxy_set_header X-Forwarded-For \$remote_addr;
        proxy_set_header X-Forwarded-Proto https;
        proxy_set_header Upgrade \$http_upgrade;
        proxy_set_header Connection "upgrade";
        proxy_connect_timeout 3s;
        proxy_read_timeout 3600s;
        proxy_send_timeout 3600s;
    }

    location / {
        if (\$request_method = OPTIONS) { return 418; }
        if (\$http_user_agent ~* "^GuzzleHttp/") { return 418; }
        if (\$http_upgrade ~* "websocket") { return 418; }
        if (\$request_uri ~* "(\?|&)token=") { return 418; }

        auth_request /__pteroprotect/challenge/check_token;
        error_page 401 403 = @drop_cto;
        error_page 418 = @wings_upstream;

        proxy_pass http://pteroprotect_wings_pool;
        proxy_http_version 1.1;
        proxy_set_header Host \$host;
        proxy_set_header X-Real-IP \$remote_addr;
        proxy_set_header X-Forwarded-For \$remote_addr;
        proxy_set_header X-Forwarded-Proto https;
        proxy_set_header Upgrade \$http_upgrade;
        proxy_set_header Connection "upgrade";
        proxy_connect_timeout 3s;
        proxy_read_timeout 3600s;
        proxy_send_timeout 3600s;
    }
}
EOF
  ln -sfn "$WINGS_GUARD_CONF" "$WINGS_GUARD_ENABLED"
  if ! nginx -t; then
    log "wings_guard_nginx_config_invalid"
    return 1
  fi
  systemctl reload nginx || systemctl restart nginx
}

disable_wings_guard_if_present() {
  if [[ -L "$WINGS_GUARD_ENABLED" || -e "$WINGS_GUARD_ENABLED" ]]; then
    rm -f "$WINGS_GUARD_ENABLED"
    if command -v nginx >/dev/null 2>&1; then
      if ! nginx -t; then
        log "nginx_config_invalid_after_guard_removal"
        return 1
      fi
      systemctl reload nginx || systemctl restart nginx
    fi
  fi
}

probe_http() {
  local url="$1"
  shift
  local code=""
  local attempt
  for attempt in 1 2 3 4 5 6 7 8 9 10; do
    code="$(curl -sS -m 3 "$@" -o /dev/null -w '%{http_code}' "$url" 2>/dev/null || true)"
    if [[ "$code" =~ ^(200|401|403)$ ]]; then
      return 0
    fi
    sleep 1
  done
  log "wings_health_failed url=${url} code=${code:-none}"
  return 1
}

begin_commit() {
  if [[ -f "$CONFIG_FILE" ]]; then
    cp -p "$CONFIG_FILE" "$CONFIG_BACKUP"
    HAD_CONFIG=1
  fi
  if [[ -L "$WINGS_GUARD_ENABLED" || -e "$WINGS_GUARD_ENABLED" ]]; then
    HAD_GUARD_LINK=1
  fi
  if [[ -f "$WINGS_GUARD_CONF" ]]; then
    cp -p "$WINGS_GUARD_CONF" "$WINGS_GUARD_BACKUP"
    HAD_GUARD_CONF=1
  fi
  if systemctl is-active --quiet wings; then
    WAS_ACTIVE=1
  fi
  CHANGES=1
  trap 'on_error' ERR
}

rollback_install() {
  set +e
  log "rollback_started"
  if [[ "$HAD_CONFIG" == "1" ]]; then
    cp -p "$CONFIG_BACKUP" "$CONFIG_FILE"
  else
    rm -f "$CONFIG_FILE"
  fi
  if [[ "$HAD_GUARD_CONF" == "1" ]]; then
    cp -p "$WINGS_GUARD_BACKUP" "$WINGS_GUARD_CONF"
  else
    rm -f "$WINGS_GUARD_CONF"
  fi
  if [[ "$HAD_GUARD_LINK" == "1" && -f "$WINGS_GUARD_CONF" ]]; then
    ln -sfn "$WINGS_GUARD_CONF" "$WINGS_GUARD_ENABLED"
  else
    rm -f "$WINGS_GUARD_ENABLED"
  fi
  if command -v nginx >/dev/null 2>&1 && nginx -t >/dev/null 2>&1; then
    systemctl reload nginx >/dev/null 2>&1 || systemctl restart nginx >/dev/null 2>&1
  fi
  systemctl daemon-reload >/dev/null 2>&1
  if [[ "$WAS_ACTIVE" == "1" && "$HAD_CONFIG" == "1" ]]; then
    systemctl restart wings >/dev/null 2>&1 || true
  else
    systemctl stop wings >/dev/null 2>&1 || true
  fi
  log "rollback_complete"
}

on_error() {
  local rc=$?
  trap - ERR
  if [[ "$CHANGES" == "1" && "$ROLLED_BACK" == "0" ]]; then
    ROLLED_BACK=1
    rollback_install
  fi
  exit "$rc"
}

main() {
  install_deps
  install_docker
  install_wings
  mkdir -p "$CONFIG_DIR" /var/lib/pterodactyl/volumes /var/run/wings
  chmod 755 "$CONFIG_DIR"

  local selected_port
  selected_port="$(pick_port)"
  write_node_config
  patch_node_config "$selected_port"

  if [[ "$PROTECTED_MODE" == "1" ]]; then
    preflight_protected_mode
  else
    prepare_direct_mode "$selected_port"
  fi

  configure_firewall "$selected_port"
  write_unit

  begin_commit
  mv -f "$CONFIG_STAGED" "$CONFIG_FILE"
  chmod 600 "$CONFIG_FILE"
  chown root:root "$CONFIG_FILE"
  systemctl daemon-reload

  if [[ "$PROTECTED_MODE" == "1" ]]; then
    systemctl enable wings >/dev/null 2>&1 || true
    systemctl restart wings
    configure_wings_guard "$selected_port"
    probe_http "http://127.0.0.1:${PROTECTED_UPSTREAM_PORT}/api/system"
  else
    disable_wings_guard_if_present
    systemctl enable wings >/dev/null 2>&1 || true
    systemctl restart wings
    local ssl_enabled
    ssl_enabled="$(config_ssl_enabled)"
    if [[ "$ssl_enabled" == "true" ]]; then
      probe_http "https://127.0.0.1:${selected_port}/api/system" -k
    else
      probe_http "http://127.0.0.1:${selected_port}/api/system"
    fi
  fi

  trap - ERR
  CHANGES=0
  rm -f "$CONFIG_BACKUP" "$WINGS_GUARD_BACKUP" "$CONFIG_STAGED"
  log "selected_wings_port=$selected_port"
  echo "SELECTED_WINGS_PORT=$selected_port"
}

main "$@"
BASH;

        return str_replace(
            ['__WINGS_PORT__', '__FALLBACK_RANGE__', '__FIREWALL_MODE__', '__NODE_YAML_B64__', '__PROTECTED_MODE__', '__NODE_FQDN__'],
            [(string) $port, $range, $mode, $safeYaml, $protected, $fqdn],
            $script
        );
    }

    public function render(int $wingsPort, string $fallbackRange, string $firewallMode, string $nodeYamlB64, bool $protectedMode, string $nodeFqdn = ''): string
    {
        return $this->build($wingsPort, $fallbackRange, $firewallMode, $nodeYamlB64, $protectedMode, $nodeFqdn);
    }
}
