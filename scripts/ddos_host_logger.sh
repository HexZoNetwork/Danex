#!/usr/bin/env bash
set -euo pipefail

validate_ip() {
    local ip="$1"
    if [[ "$ip" =~ ^[0-9]+\.[0-9]+\.[0-9]+\.[0-9]+$ ]]; then return 0; fi
    if [[ "$ip" =~ ^[0-9a-fA-F:]+$ ]]; then return 0; fi
    return 1
}

GUARD_HOME="${HEXGR_HOME:-/pteroprotect}"
CONFIG_FILE="${GUARD_HOME}/config.json"
RUNTIME_DIR="/dev/shm/pteroprotect"
PANEL_RUNTIME_DIR="${PTEROPROTECT_PANEL_RUNTIME_DIR:-/pteroprotect/runtime}"
LOG_FILE="${RUNTIME_DIR}/ddos_host.log"
LATEST_FILE="${RUNTIME_DIR}/ddos_host.latest"
PORTS_REGEX="${PTEROPROTECT_PORTS_REGEX:-:(80|443|8080|2022)$}"
IPSET4="pteroprotect_block_v4"
IPSET6="pteroprotect_block_v6"
BLOCK_ONLY_CHAIN4="PTEROPROTECT-DYNBLOCK"
BLOCK_ONLY_CHAIN6="PTEROPROTECT-DYNBLOCK-V6"
SELF_DDOS_RATE_IPSET4="pteroprotect_selfddos_rl_v4"
SELF_DDOS_RATE_IPSET6="pteroprotect_selfddos_rl_v6"
SELF_DDOS_RATE_CHAIN4="PTEROPROTECT-SELFDDOS-RL"
SELF_DDOS_RATE_CHAIN6="PTEROPROTECT-SELFDDOS-RL-V6"
SELF_DDOS_RATE_LIMIT_CHAIN_READY=0
BW_IPSET4_PROBATION="pteroprotect_bw_probation_v4"
BW_IPSET4_BAD="pteroprotect_bw_bad_v4"
BW_IPSET4_WORST="pteroprotect_bw_worst_v4"
BW_IPSET4_TRUSTED="pteroprotect_bw_trusted_v4"
BW_IPSET4_VTRUSTED="pteroprotect_bw_vtrusted_v4"
BW_IPSET6_PROBATION="pteroprotect_bw_probation_v6"
BW_IPSET6_BAD="pteroprotect_bw_bad_v6"
BW_IPSET6_WORST="pteroprotect_bw_worst_v6"
BW_IPSET6_TRUSTED="pteroprotect_bw_trusted_v6"
BW_IPSET6_VTRUSTED="pteroprotect_bw_vtrusted_v6"
HOST_IPS="$(hostname -I 2>/dev/null || true)"
WINGS_CONFIG="${PTEROPROTECT_WINGS_CONFIG:-/etc/pterodactyl/config.yml}"
PANEL_DIR="/var/www/pterodactyl"
PANEL_ENV_FILE="${PANEL_DIR}/.env"
PANEL_ACCESS_LOG="/var/log/nginx/pteroprotect.access.log"
TRUSTED_LOGIN_LOG="/dev/shm/pteroprotect/auth_success_ips.log"
BLOCK_HISTORY_FILE="${RUNTIME_DIR}/block_history.tsv"
PENDING_BLOCK_FILE="${RUNTIME_DIR}/pending_blocks.tsv"
HEAVY_HITTER_FILE="${RUNTIME_DIR}/heavy_hitters.tsv"
FINGERPRINT_BASELINE_FILE="${RUNTIME_DIR}/fingerprint_baseline.tsv"
ATTACK_RULE_FILE="${RUNTIME_DIR}/attack_rules.tsv"
TENANT_HISTORY_FILE="${RUNTIME_DIR}/tenant_quarantine.tsv"
TENANT_EVIDENCE_FILE="${RUNTIME_DIR}/tenant_quarantine_evidence.tsv"
OWNER_LOCK_FILE="${RUNTIME_DIR}/owner_lock.tsv"
ADAPTIVE_STATE_FILE="${RUNTIME_DIR}/adaptive_baseline.state"
LOCKDOWN_FLAG_FILE="${RUNTIME_DIR}/strict_lockdown.flag"
MODE_FLAG_FILE="${RUNTIME_DIR}/mode.flag"
LOCKDOWN_FLAG_FILE_PANEL="${PANEL_RUNTIME_DIR}/lockdown.json"
MODE_FLAG_FILE_PANEL="${PANEL_RUNTIME_DIR}/mode.json"
NGINX_EMERGENCY_PROFILE_FILE="/etc/nginx/conf.d/pteroprotect_emergency_profile.conf"
MODE_STATE_CACHE="normal"
NGINX_PROFILE_STATE_CACHE="normal"
LAST_NGINX_RELOAD_TS=0
LAST_SERVICE_PULSE_COUNT=0
IP_TRUST_STATE_FILE="${GUARD_HOME}/runtime/ip_trust.tsv"
IP_TRUST_RESTORE_DONE=0
ADAPTIVE_ESTABLISHED_BASE=0
ADAPTIVE_SYN_RECV_BASE=0
ADAPTIVE_HTTP_BASE=0
ADAPTIVE_SERVICE_BASE=0
ADAPTIVE_SAMPLES=0
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ACCESS_WINDOW_HELPER="${SCRIPT_DIR}/access_log_window.py"
ACCESS_WINDOW_BIN="${GUARD_HOME}/access_log_window"
ACCESS_WINDOW_DIR="${RUNTIME_DIR}/access_window"
ACCESS_WINDOW_STATE_FILE="${RUNTIME_DIR}/access_window_state.json"
HOST_LOG_WINDOW_SEC=60
HTTP_OVERLOAD_TOTAL_WINDOW=0
HTTP_GLOBAL_OVERLOAD_PER_WINDOW=6000
HTTP_OVERLOAD_PER_IP_THRESHOLD=45

mkdir -p "${RUNTIME_DIR}"
mkdir -p "${ACCESS_WINDOW_DIR}"
mkdir -p "${PANEL_RUNTIME_DIR}"
chown root:www-data "${RUNTIME_DIR}" "${PANEL_RUNTIME_DIR}" >/dev/null 2>&1 || true
chmod 3775 "${RUNTIME_DIR}" "${PANEL_RUNTIME_DIR}" >/dev/null 2>&1 || true
touch "${LOG_FILE}"
touch "${BLOCK_HISTORY_FILE}"
touch "${PENDING_BLOCK_FILE}"
touch "${HEAVY_HITTER_FILE}"
touch "${FINGERPRINT_BASELINE_FILE}"
touch "${ATTACK_RULE_FILE}"
touch "${TENANT_HISTORY_FILE}"
touch "${TENANT_EVIDENCE_FILE}"
touch "${OWNER_LOCK_FILE}"

write_runtime_payload() {
    local payload="$1"
    local primary="$2"
    local mirror="$3"
    printf '%s\n' "${payload}" > "${primary}"
    printf '%s\n' "${payload}" > "${mirror}"
    chown root:www-data "${primary}" "${mirror}" >/dev/null 2>&1 || true
    chmod 664 "${primary}" "${mirror}" >/dev/null 2>&1 || true
}

firewall_manager_cmd() {
    if [[ -x "${GUARD_HOME}/scripts/pteroprotect_firewall_manager.sh" ]]; then
        printf '%s\n' "${GUARD_HOME}/scripts/pteroprotect_firewall_manager.sh"
        return 0
    fi
    if command -v pteroprotect-firewall >/dev/null 2>&1; then
        command -v pteroprotect-firewall
        return 0
    fi
    return 1
}

dynamic_firewall_ban() {
    local ip="$1"
    local timeout="$2"
    local manager backend=""
    if manager="$(firewall_manager_cmd)"; then
        PTEROPROTECT_SITE_BLACKLIST_DEFER_SYNC=1 "${manager}" ban "${ip}" "${timeout}" >/dev/null 2>&1 && return 0
        [[ -f /var/lib/pteroprotect/firewall/backend ]] && backend="$(cat /var/lib/pteroprotect/firewall/backend 2>/dev/null || true)"
        [[ "${backend}" == "nft" ]] && return 1
    fi
    command -v ipset >/dev/null 2>&1 || return 1
    if [[ "${ip}" == *:* ]]; then
        ipset add "${IPSET6}" "${ip}" timeout "${timeout}" -exist >/dev/null 2>&1
    else
        ipset add "${IPSET4}" "${ip}" timeout "${timeout}" -exist >/dev/null 2>&1
    fi
}

dynamic_firewall_unban() {
    local ip="$1"
    local manager
    if manager="$(firewall_manager_cmd)"; then
        PTEROPROTECT_SITE_BLACKLIST_DEFER_SYNC=1 "${manager}" unban "${ip}" >/dev/null 2>&1 || true
    fi
    command -v ipset >/dev/null 2>&1 || return 0
    if [[ "${ip}" == *:* ]]; then
        ipset del "${IPSET6}" "${ip}" >/dev/null 2>&1 || true
    else
        ipset del "${IPSET4}" "${ip}" >/dev/null 2>&1 || true
    fi
}

remove_runtime_payload() {
    local primary="$1"
    local mirror="$2"
    rm -f "${primary}" "${mirror}"
}

read_network_setting() {
    local key="$1"
    local default_value="$2"

    if [[ ! -f "${CONFIG_FILE}" ]]; then
        printf '%s' "${default_value}"
        return 0
    fi

    perl -MJSON::PP -e '
        my ($file, $key, $default_value) = @ARGV;
        open my $fh, "<", $file or die "open failed";
        local $/;
        my $raw = <$fh>;
        my $data = eval { decode_json($raw) };
        if (!$data || ref($data) ne "HASH" || ref($data->{network}) ne "HASH" || !exists $data->{network}{$key}) {
            print $default_value;
            exit 0;
        }

        my $value = $data->{network}{$key};
        if (ref($value) eq "ARRAY") {
            print join(",", @{$value});
        } elsif (!defined $value) {
            print $default_value;
        } else {
            print $value;
        }
    ' "${CONFIG_FILE}" "${key}" "${default_value}" 2>/dev/null || printf '%s' "${default_value}"
}

read_runtime_setting() {
    local key="$1"
    local default_value="$2"

    if [[ ! -f "${CONFIG_FILE}" ]]; then
        printf '%s' "${default_value}"
        return 0
    fi

    perl -MJSON::PP -e '
        my ($file, $key, $default_value) = @ARGV;
        open my $fh, "<", $file or die "open failed";
        local $/;
        my $raw = <$fh>;
        my $data = eval { decode_json($raw) };
        if (!$data || ref($data) ne "HASH" || ref($data->{runtime}) ne "HASH" || !exists $data->{runtime}{$key}) {
            print $default_value;
            exit 0;
        }

        my $value = $data->{runtime}{$key};
        if (ref($value) eq "ARRAY") {
            print join(",", @{$value});
        } elsif (!defined $value) {
            print $default_value;
        } else {
            print $value;
        }
    ' "${CONFIG_FILE}" "${key}" "${default_value}" 2>/dev/null || printf '%s' "${default_value}"
}

read_runtime_json_value() {
    local file="$1"
    local key="$2"
    local default_value="$3"

    if [[ ! -f "${file}" ]]; then
        printf '%s' "${default_value}"
        return 0
    fi

    perl -MJSON::PP -e '
        my ($file, $key, $default_value) = @ARGV;
        open my $fh, "<", $file or do { print $default_value; exit 0; };
        local $/;
        my $raw = <$fh>;
        my $data = eval { decode_json($raw) };
        if (!$data || ref($data) ne "HASH" || !exists $data->{$key}) {
            print $default_value;
            exit 0;
        }

        my $value = $data->{$key};
        if (!defined($value) || ref($value) ne "") {
            print $default_value;
        } else {
            print $value;
        }
    ' "${file}" "${key}" "${default_value}" 2>/dev/null || printf '%s' "${default_value}"
}

read_unblock_portal_port() {
    local value
    value="$(read_network_setting unblock_portal_port 18443)"
    if [[ "${value}" =~ ^[0-9]+$ ]] && (( value >= 1 && value <= 65535 )); then
        printf '%s' "${value}"
    else
        printf '18443'
    fi
}

read_emergency_control_port() {
    local value
    value="$(read_network_setting emergency_control_port 18447)"
    if [[ "${value}" =~ ^[0-9]+$ ]] && (( value >= 1 && value <= 65535 )); then
        printf '%s' "${value}"
    else
        printf '18447'
    fi
}

trim_lines() {
    local file="$1"
    local max_lines="$2"
    local current
    current="$(wc -l < "${file}" 2>/dev/null || echo 0)"
    if [[ "${current}" -gt "${max_lines}" ]]; then
        tail -n "${max_lines}" "${file}" > "${file}.tmp" && mv "${file}.tmp" "${file}"
    fi
}

clamp_percentage() {
    local value="$1"
    local min="$2"
    local max="$3"
    [[ "${value}" =~ ^[0-9]+$ ]] || value="${min}"
    if (( value < min )); then value="${min}"; fi
    if (( value > max )); then value="${max}"; fi
    printf '%s' "${value}"
}

load_adaptive_state() {
    if [[ ! -f "${ADAPTIVE_STATE_FILE}" ]]; then
        return 0
    fi

    while IFS='=' read -r key value; do
        case "${key}" in
            ADAPTIVE_ESTABLISHED_BASE) ADAPTIVE_ESTABLISHED_BASE="${value}" ;;
            ADAPTIVE_SYN_RECV_BASE) ADAPTIVE_SYN_RECV_BASE="${value}" ;;
            ADAPTIVE_HTTP_BASE) ADAPTIVE_HTTP_BASE="${value}" ;;
            ADAPTIVE_SERVICE_BASE) ADAPTIVE_SERVICE_BASE="${value}" ;;
            ADAPTIVE_SAMPLES) ADAPTIVE_SAMPLES="${value}" ;;
        esac
    done < "${ADAPTIVE_STATE_FILE}"
    [[ "${ADAPTIVE_ESTABLISHED_BASE:-}" =~ ^[0-9]+$ ]] || ADAPTIVE_ESTABLISHED_BASE=0
    [[ "${ADAPTIVE_SYN_RECV_BASE:-}" =~ ^[0-9]+$ ]] || ADAPTIVE_SYN_RECV_BASE=0
    [[ "${ADAPTIVE_HTTP_BASE:-}" =~ ^[0-9]+$ ]] || ADAPTIVE_HTTP_BASE=0
    [[ "${ADAPTIVE_SERVICE_BASE:-}" =~ ^[0-9]+$ ]] || ADAPTIVE_SERVICE_BASE=0
    [[ "${ADAPTIVE_SAMPLES:-}" =~ ^[0-9]+$ ]] || ADAPTIVE_SAMPLES=0
}

save_adaptive_state() {
    cat > "${ADAPTIVE_STATE_FILE}" <<EOF
ADAPTIVE_ESTABLISHED_BASE=${ADAPTIVE_ESTABLISHED_BASE}
ADAPTIVE_SYN_RECV_BASE=${ADAPTIVE_SYN_RECV_BASE}
ADAPTIVE_HTTP_BASE=${ADAPTIVE_HTTP_BASE}
ADAPTIVE_SERVICE_BASE=${ADAPTIVE_SERVICE_BASE}
ADAPTIVE_SAMPLES=${ADAPTIVE_SAMPLES}
EOF
}

ewma_next() {
    local base="$1"
    local current="$2"
    local alpha_pct="$3"

    [[ "${base}" =~ ^[0-9]+$ ]] || base=0
    [[ "${current}" =~ ^[0-9]+$ ]] || current=0
    [[ "${alpha_pct}" =~ ^[0-9]+$ ]] || alpha_pct=12
    if (( base <= 0 )); then
        printf '%s' "${current}"
        return 0
    fi
    printf '%s' $(( (base * (100 - alpha_pct) + current * alpha_pct) / 100 ))
}

adaptive_trigger_brownout() {
    local ttl="$1"
    local min_interval="$2"
    local now last=0 marker="${RUNTIME_DIR}/adaptive_brownout.last"

    [[ "${ttl}" =~ ^[0-9]+$ ]] || ttl=60
    [[ "${min_interval}" =~ ^[0-9]+$ ]] || min_interval=120
    now="$(date +%s)"
    if [[ -f "${marker}" ]]; then
        last="$(cat "${marker}" 2>/dev/null || echo 0)"
    fi
    [[ "${last}" =~ ^[0-9]+$ ]] || last=0
    if (( now - last < min_interval )); then
        return 0
    fi

    if [[ -x "${GUARD_HOME}/scripts/survive_60s.sh" ]]; then
        nohup bash "${GUARD_HOME}/scripts/survive_60s.sh" on "${ttl}" >/dev/null 2>&1 || true
        printf '%s\n' "${now}" > "${marker}"
        printf '[adaptive] brownout_trigger ttl=%s min_interval=%s\n' "${ttl}" "${min_interval}" >> "${LOG_FILE}"
        printf '[adaptive] brownout_trigger ttl=%s min_interval=%s\n' "${ttl}" "${min_interval}" >> "${LATEST_FILE}"
    fi
}

cleanup_stale_brownout_state() {
    local flag_file state_file now until enabled
    flag_file="${RUNTIME_DIR}/brownout.flag"
    state_file="${RUNTIME_DIR}/brownout.state.json"

    [[ -f "${flag_file}" ]] || return 0
    if [[ ! -f "${state_file}" ]]; then
        rm -f "${flag_file}" >/dev/null 2>&1 || true
        return 0
    fi

    now="$(date +%s)"
    until="$(awk -F'"until":' '{print $2}' "${state_file}" 2>/dev/null | awk -F',' '{print $1}' | tr -cd '0-9' || true)"
    enabled="$(awk -F'"enabled":' '{print $2}' "${state_file}" 2>/dev/null | awk -F',' '{print $1}' | tr -d '[:space:]' || true)"
    [[ "${until}" =~ ^[0-9]+$ ]] || until=0

    if [[ "${enabled}" == "false" ]] || (( until > 0 && until <= now )); then
        rm -f "${flag_file}" "${state_file}" >/dev/null 2>&1 || true
        printf '[brownout] stale-runtime-cleared until=%s enabled=%s now=%s\n' "${until}" "${enabled:-unknown}" "${now}" >> "${LOG_FILE}"
        printf '[brownout] stale-runtime-cleared until=%s enabled=%s now=%s\n' "${until}" "${enabled:-unknown}" "${now}" >> "${LATEST_FILE}"
    fi
}

sanitize_ports_csv() {
    local raw="$1"
    local cleaned
    cleaned="$(printf '%s' "${raw}" | tr -cd '0-9,')"
    cleaned="${cleaned#,}"
    cleaned="${cleaned%,}"
    if [[ -z "${cleaned}" ]]; then
        cleaned="22,80,443,8080,2022"
    fi
    printf '%s' "${cleaned}"
}

build_ports_regex() {
    local csv
    csv="$(sanitize_ports_csv "$1")"
    printf ':(%s)$' "$(printf '%s' "${csv}" | sed 's/,/|/g')"
}

safe_cmd() {
    local timeout_sec="${SAFE_CMD_TIMEOUT_SEC:-${PTEROPROTECT_SAFE_CMD_TIMEOUT_SEC:-8}}"
    [[ "${timeout_sec}" =~ ^[0-9]+$ ]] || timeout_sec=8
    if command -v timeout >/dev/null 2>&1; then
        timeout "${timeout_sec}s" bash -lc "$1" 2>/dev/null || true
    else
        bash -lc "$1" 2>/dev/null || true
    fi
}

sanitize_shell_single_quoted() {
    local value="$1"
    value="${value//$'\r'/}"
    value="${value//$'\n'/}"
    value="${value//\'/}"
    printf '%s' "${value}"
}

mysql_escape_literal() {
    local value="$1"
    value="${value//\\/\\\\}"
    value="${value//\'/\'\'}"
    printf '%s' "${value}"
}

read_panel_env() {
    local key="$1"
    local value
    value="$(awk -F= -v search_key="${key}" '$1 == search_key {sub(/^[^=]*=/, "", $0); print $0; exit}' "${PANEL_ENV_FILE}" 2>/dev/null || true)"
    value="${value%\"}"
    value="${value#\"}"
    value="${value%\'}"
    value="${value#\'}"
    printf '%s' "${value}"
}

mysql_exec() {
    local sql="$1"
    local host user password database port
    host="$(read_panel_env DB_HOST)"
    user="$(read_panel_env DB_USERNAME)"
    password="$(read_panel_env DB_PASSWORD)"
    database="$(read_panel_env DB_DATABASE)"
    port="$(read_panel_env DB_PORT)"

    [[ -n "${database}" ]] || database="panel"
    [[ -n "${port}" ]] || port="3306"

    if [[ -n "${host}" && -n "${user}" ]]; then
        if mysql -N -B -h"${host}" -P"${port}" -u"${user}" "-p${password}" "${database}" -e "${sql}" 2>/dev/null; then
            return 0
        fi
        if mysql -N -B -h"${host}" -P"${port}" -u"${user}" "${database}" -e "${sql}" 2>/dev/null; then
            return 0
        fi
    fi

    # Fallback when panel .env DB credentials are stale/mismatched.
    mysql -N -B "${database}" -e "${sql}" 2>/dev/null || true
}

guard_suspend_server_id() {
    local server_id="$1"
    local reason="${2:-guard-auto-suspend}"
    local safe_reason
    [[ "${server_id}" =~ ^[0-9]+$ ]] || return 1

    safe_reason="$(sanitize_shell_single_quoted "${reason}")"
    if [[ -f "${PANEL_DIR}/artisan" ]] && command -v php >/dev/null 2>&1; then
        if (cd "${PANEL_DIR}" && php artisan p:server:guard-suspension "${server_id}" --action=suspend --reason="${safe_reason}" --no-interaction >/dev/null 2>&1); then
            return 0
        fi
    fi

    # SEC-003: do not bypass the panel's suspension command with a raw DB write.
    # If the guard command fails, report it and leave the server state untouched.
    printf '[tenant-quarantine] server=%s action=guard-suspend-failed reason=%s\n' "${server_id}" "${reason}" >> "${LOG_FILE}"
    printf '[tenant-quarantine] server=%s action=guard-suspend-failed reason=%s\n' "${server_id}" "${reason}" >> "${LATEST_FILE}"
    return 1
}

normalize_ip() {
    local value="$1"
    value="${value#\[}"
    value="${value%\]}"
    printf '%s' "${value}"
}

trim() {
    local value="$1"
    value="${value#"${value%%[![:space:]]*}"}"
    value="${value%"${value##*[![:space:]]}"}"
    printf '%s' "${value}"
}

extract_host_from_value() {
    local raw
    raw="$(trim "$1")"
    raw="${raw%\"}"
    raw="${raw#\"}"
    raw="${raw%\'}"
    raw="${raw#\'}"
    raw="${raw#https://}"
    raw="${raw#http://}"
    raw="${raw%%/*}"
    raw="${raw%%:*}"
    printf '%s' "${raw}"
}

add_unique_word() {
    local candidate="$1"
    local current="$2"
    if [[ -z "${candidate}" ]]; then
        printf '%s' "${current}"
        return
    fi
    case " ${current} " in
        *" ${candidate} "*) printf '%s' "${current}" ;;
        *) printf '%s %s' "${current}" "${candidate}" ;;
    esac
}

normalize_bool() {
    local value
    value="$(trim "$(printf '%s' "$1" | tr '[:upper:]' '[:lower:]')")"
    case "${value}" in
        1|true|yes|on) printf '1' ;;
        0|false|no|off|'') printf '0' ;;
        *) printf '0' ;;
    esac
}

normalize_int() {
    local value="$1"
    local fallback="$2"
    if [[ "${value}" =~ ^-?[0-9]+$ ]]; then
        printf '%s' "${value}"
    else
        printf '%s' "${fallback}"
    fi
}

clamp_min_int() {
    local value
    value="$(normalize_int "$1" "$2")"
    local min="$2"
    if (( value < min )); then
        printf '%s' "${min}"
    else
        printf '%s' "${value}"
    fi
}

append_csv_unique() {
    local csv="$1"
    local item="$2"
    item="$(normalize_ip "${item}")"
    [[ -z "${item}" ]] && {
        printf '%s' "${csv}"
        return
    }
    if [[ -z "${csv}" ]]; then
        printf '%s' "${item}"
        return
    fi
    case ",${csv}," in
        *,"${item}",*) printf '%s' "${csv}" ;;
        *) printf '%s,%s' "${csv}" "${item}" ;;
    esac
}

filter_whitelist_ip_counts() {
    local counts="$1"
    local whitelist_csv="${WHITELIST_IPS:-}"

    if [[ -z "${whitelist_csv}" ]]; then
        printf '%s\n' "${counts}"
        return 0
    fi

    awk -v wl="${whitelist_csv}" '
        BEGIN {
            split(wl, arr, ",");
            for (i in arr) {
                ip = arr[i];
                gsub(/^[ \t]+|[ \t]+$/, "", ip);
                if (ip != "") {
                    allow[ip] = 1;
                }
            }
        }
        {
            ip = $2;
            if (ip == "" || ip in allow) next;
            print $0;
        }
    ' <<< "${counts}"
}

is_valid_ip() {
    local ip
    ip="$(normalize_ip "$1")"
    local o1 o2 o3 o4
    [[ -z "${ip}" ]] && return 1
    if [[ "${ip}" == *:* ]]; then
        [[ "${ip}" =~ ^[0-9a-fA-F:]+$ ]] || return 1
        return 0
    fi
    [[ "${ip}" =~ ^([0-9]{1,3}\.){3}[0-9]{1,3}$ ]] || return 1
    IFS='.' read -r o1 o2 o3 o4 <<< "${ip}"
    for octet in "${o1}" "${o2}" "${o3}" "${o4}"; do
        [[ "${octet}" =~ ^[0-9]+$ ]] || return 1
        (( octet >= 0 && octet <= 255 )) || return 1
    done
    return 0
}

is_private_ip() {
    local ip
    ip="$(normalize_ip "$1")"
    ip="$(printf '%s' "${ip}" | tr '[:upper:]' '[:lower:]')"

    [[ -z "${ip}" ]] && return 0
    [[ "${ip}" == "127.0.0.1" || "${ip}" == "::1" ]] && return 0
    [[ "${ip}" == 10.* || "${ip}" == 192.168.* ]] && return 0
    [[ "${ip}" =~ ^172\.(1[6-9]|2[0-9]|3[0-1])\. ]] && return 0
    [[ "${ip}" =~ ^169\.254\. ]] && return 0
    [[ "${ip}" =~ ^fc ]] && return 0
    [[ "${ip}" =~ ^fd ]] && return 0
    [[ "${ip}" =~ ^fe80: ]] && return 0

    return 1
}

is_whitelisted_ip() {
    local ip
    ip="$(normalize_ip "$1")"

    is_private_ip "${ip}" && return 0

    for host_ip in ${HOST_IPS}; do
        host_ip="$(normalize_ip "${host_ip}")"
        [[ -z "${host_ip}" ]] && continue
        [[ "${host_ip}" == "${ip}" ]] && return 0
    done

    if [[ -n "${WHITELIST_IPS:-}" ]]; then
        case ",${WHITELIST_IPS}," in
            *,"${ip}",*) return 0 ;;
        esac
    fi

    return 1
}

is_host_ip() {
    local ip host_ip
    ip="$(normalize_ip "$1")"
    [[ -n "${ip}" ]] || return 1
    for host_ip in ${HOST_IPS}; do
        host_ip="$(normalize_ip "${host_ip}")"
        [[ -z "${host_ip}" ]] && continue
        [[ "${host_ip}" == "${ip}" ]] && return 0
    done
    return 1
}

resolve_trusted_ips() {
    local trusted_hosts_raw trusted_host resolved infra_hosts value remote_host hosts panel_host resolver_ip
    trusted_hosts_raw="$(read_network_setting trusted_hosts "")"
    hosts=""

    if [[ -f "${WINGS_CONFIG}" ]]; then
        value="$(awk -F': ' '/^remote:/ {print $2; exit}' "${WINGS_CONFIG}" 2>/dev/null || true)"
        remote_host="$(extract_host_from_value "${value}")"
        hosts="$(add_unique_word "${remote_host}" "${hosts}")"
    fi

    for trusted_host in ${trusted_hosts_raw//,/ }; do
        hosts="$(add_unique_word "$(extract_host_from_value "${trusted_host}")" "${hosts}")"
    done

    # By default, do not auto-whitelist APP_URL host. It can hide real floods
    # when origin/public IP equals the attacker source.
    if [[ "${WHITELIST_PANEL_APP_URL_HOST:-0}" == "1" ]]; then
        panel_host="$(extract_host_from_value "$(read_panel_env APP_URL)")"
        hosts="$(add_unique_word "${panel_host}" "${hosts}")"
    fi

    for infra_hosts in ${hosts}; do
        [[ -z "${infra_hosts}" ]] && continue
        while read -r resolved; do
            resolved="$(normalize_ip "${resolved}")"
            [[ -z "${resolved}" ]] && continue
            printf '%s\n' "${resolved}"
        done < <(getent ahosts "${infra_hosts}" 2>/dev/null | awk '{print $1}' | sort -u)
    done

    while read -r resolver_ip; do
        resolver_ip="$(normalize_ip "${resolver_ip}")"
        [[ -z "${resolver_ip}" ]] && continue
        printf '%s\n' "${resolver_ip}"
    done < <(awk '/^nameserver[[:space:]]+/ {print $2}' /etc/resolv.conf 2>/dev/null | sed 's/%.*//' | sort -u)
}

resolve_recent_login_ips() {
    local now ttl
    now="$(date +%s)"
    ttl="$1"

    [[ -f "${TRUSTED_LOGIN_LOG}" ]] || return 0

    awk -v now="${now}" -v ttl="${ttl}" '
        NF >= 2 {
            ts = $1;
            ip = $2;
            if (ts ~ /^[0-9]+$/ && (now - ts) <= ttl) {
                seen[ip] = 1;
            }
        }
        END {
            for (ip in seen) {
                print ip;
            }
        }
    ' "${TRUSTED_LOGIN_LOG}" | sort -u || true
}

resolve_manual_essential_ips() {
    local raw entry resolved
    raw="$(read_network_setting essential_allowlist "")"
    for entry in ${raw//,/ }; do
        entry="$(normalize_ip "${entry}")"
        [[ -z "${entry}" ]] && continue

        if is_valid_ip "${entry}"; then
            printf '%s\n' "${entry}"
            continue
        fi

        while read -r resolved; do
            resolved="$(normalize_ip "${resolved}")"
            [[ -z "${resolved}" ]] && continue
            printf '%s\n' "${resolved}"
        done < <(getent ahosts "$(extract_host_from_value "${entry}")" 2>/dev/null | awk '{print $1}' | sort -u)
    done
}

resolve_host_ips() {
    local host
    host="$(extract_host_from_value "$1")"
    [[ -z "${host}" ]] && return 0
    getent ahosts "${host}" 2>/dev/null | awk '{print $1}' | sed '/^$/d' | sort -u
}

resolve_server_uuid_by_identifier() {
    local identifier="$1"
    local safe_identifier
    safe_identifier="$(mysql_escape_literal "${identifier}")"
    mysql_exec "SELECT uuid FROM servers WHERE uuidShort = '${safe_identifier}' OR uuid = '${safe_identifier}' LIMIT 1;" | head -n 1
}

resolve_container_ips_by_server_identifier() {
    local identifier="$1"
    local uuid container_id ip
    uuid="$(resolve_server_uuid_by_identifier "${identifier}")"

    if [[ -n "${uuid}" ]]; then
        while read -r container_id; do
            [[ -z "${container_id}" ]] && continue
            while read -r ip; do
                ip="$(normalize_ip "${ip}")"
                [[ -z "${ip}" ]] && continue
                is_valid_ip "${ip}" || continue
                printf '%s\n' "${ip}"
            done < <(docker inspect --format '{{range .NetworkSettings.Networks}}{{.IPAddress}} {{end}}' "${container_id}" 2>/dev/null | tr ' ' '\n' | sed '/^$/d')
        done < <(docker ps --filter "label=service_uuid=${uuid}" --format '{{.ID}}' 2>/dev/null)
    fi

    while read -r container_id; do
        [[ -z "${container_id}" ]] && continue
        while read -r ip; do
            ip="$(normalize_ip "${ip}")"
            [[ -z "${ip}" ]] && continue
            is_valid_ip "${ip}" || continue
            printf '%s\n' "${ip}"
        done < <(docker inspect --format '{{range .NetworkSettings.Networks}}{{.IPAddress}} {{end}}' "${container_id}" 2>/dev/null | tr ' ' '\n' | sed '/^$/d')
    done < <(docker ps --filter "name=${identifier}" --format '{{.ID}}' 2>/dev/null)
}

ensure_self_ddos_rate_limit_chains() {
    [[ "${SELF_DDOS_RATE_LIMIT_ENABLED:-0}" == "1" ]] || return 0
    [[ "${SELF_DDOS_RATE_LIMIT_CHAIN_READY:-0}" == "1" ]] && return 0
    command -v iptables >/dev/null 2>&1 || return 0
    command -v ipset >/dev/null 2>&1 || return 0

    ipset create "${SELF_DDOS_RATE_IPSET4}" hash:ip family inet timeout "${SELF_DDOS_RATE_LIMIT_TTL_SEC}" -exist >/dev/null 2>&1 || true

    iptables -N "${SELF_DDOS_RATE_CHAIN4}" >/dev/null 2>&1 || true
    iptables -F "${SELF_DDOS_RATE_CHAIN4}" >/dev/null 2>&1 || true
    if iptables -S DOCKER-USER >/dev/null 2>&1; then
        iptables -C DOCKER-USER -j "${SELF_DDOS_RATE_CHAIN4}" >/dev/null 2>&1 || iptables -I DOCKER-USER 1 -j "${SELF_DDOS_RATE_CHAIN4}"
    fi
    iptables -A "${SELF_DDOS_RATE_CHAIN4}" -m conntrack --ctstate ESTABLISHED,RELATED -j RETURN
    # Inbound flood protection to container IPs (self-ddos victim path): match destination container IP.
    iptables -A "${SELF_DDOS_RATE_CHAIN4}" -m set --match-set "${SELF_DDOS_RATE_IPSET4}" dst -p tcp -m conntrack --ctstate NEW -m hashlimit \
        --hashlimit-name pteroprotect_selfddos_tcp_in_v4 --hashlimit-above "${SELF_DDOS_RATE_LIMIT_RPS}/second" \
        --hashlimit-burst "${SELF_DDOS_RATE_LIMIT_BURST}" --hashlimit-mode dstip --hashlimit-dstmask 32 -j DROP
    iptables -A "${SELF_DDOS_RATE_CHAIN4}" -m set --match-set "${SELF_DDOS_RATE_IPSET4}" dst -p udp -m hashlimit \
        --hashlimit-name pteroprotect_selfddos_udp_in_v4 --hashlimit-above "${SELF_DDOS_RATE_LIMIT_RPS}/second" \
        --hashlimit-burst "${SELF_DDOS_RATE_LIMIT_BURST}" --hashlimit-mode dstip --hashlimit-dstmask 32 -j DROP
    # Outbound abuse protection from compromised container.
    iptables -A "${SELF_DDOS_RATE_CHAIN4}" -m set --match-set "${SELF_DDOS_RATE_IPSET4}" src -p tcp -m conntrack --ctstate NEW -m hashlimit \
        --hashlimit-name pteroprotect_selfddos_tcp_out_v4 --hashlimit-above "${SELF_DDOS_RATE_LIMIT_RPS}/second" \
        --hashlimit-burst "${SELF_DDOS_RATE_LIMIT_BURST}" --hashlimit-mode srcip --hashlimit-srcmask 32 -j DROP
    iptables -A "${SELF_DDOS_RATE_CHAIN4}" -m set --match-set "${SELF_DDOS_RATE_IPSET4}" src -p udp -m hashlimit \
        --hashlimit-name pteroprotect_selfddos_udp_out_v4 --hashlimit-above "${SELF_DDOS_RATE_LIMIT_RPS}/second" \
        --hashlimit-burst "${SELF_DDOS_RATE_LIMIT_BURST}" --hashlimit-mode srcip --hashlimit-srcmask 32 -j DROP
    iptables -A "${SELF_DDOS_RATE_CHAIN4}" -j RETURN

    if command -v ip6tables >/dev/null 2>&1; then
        ipset create "${SELF_DDOS_RATE_IPSET6}" hash:ip family inet6 timeout "${SELF_DDOS_RATE_LIMIT_TTL_SEC}" -exist >/dev/null 2>&1 || true

        ip6tables -N "${SELF_DDOS_RATE_CHAIN6}" >/dev/null 2>&1 || true
        ip6tables -F "${SELF_DDOS_RATE_CHAIN6}" >/dev/null 2>&1 || true
        if ip6tables -S DOCKER-USER >/dev/null 2>&1; then
            ip6tables -C DOCKER-USER -j "${SELF_DDOS_RATE_CHAIN6}" >/dev/null 2>&1 || ip6tables -I DOCKER-USER 1 -j "${SELF_DDOS_RATE_CHAIN6}"
        fi
        ip6tables -A "${SELF_DDOS_RATE_CHAIN6}" -m conntrack --ctstate ESTABLISHED,RELATED -j RETURN
        ip6tables -A "${SELF_DDOS_RATE_CHAIN6}" -m set --match-set "${SELF_DDOS_RATE_IPSET6}" dst -p tcp -m conntrack --ctstate NEW -m hashlimit \
            --hashlimit-name pteroprotect_selfddos_tcp_in_v6 --hashlimit-above "${SELF_DDOS_RATE_LIMIT_RPS}/second" \
            --hashlimit-burst "${SELF_DDOS_RATE_LIMIT_BURST}" --hashlimit-mode dstip --hashlimit-dstmask 128 -j DROP
        ip6tables -A "${SELF_DDOS_RATE_CHAIN6}" -m set --match-set "${SELF_DDOS_RATE_IPSET6}" dst -p udp -m hashlimit \
            --hashlimit-name pteroprotect_selfddos_udp_in_v6 --hashlimit-above "${SELF_DDOS_RATE_LIMIT_RPS}/second" \
            --hashlimit-burst "${SELF_DDOS_RATE_LIMIT_BURST}" --hashlimit-mode dstip --hashlimit-dstmask 128 -j DROP
        ip6tables -A "${SELF_DDOS_RATE_CHAIN6}" -m set --match-set "${SELF_DDOS_RATE_IPSET6}" src -p tcp -m conntrack --ctstate NEW -m hashlimit \
            --hashlimit-name pteroprotect_selfddos_tcp_out_v6 --hashlimit-above "${SELF_DDOS_RATE_LIMIT_RPS}/second" \
            --hashlimit-burst "${SELF_DDOS_RATE_LIMIT_BURST}" --hashlimit-mode srcip --hashlimit-srcmask 128 -j DROP
        ip6tables -A "${SELF_DDOS_RATE_CHAIN6}" -m set --match-set "${SELF_DDOS_RATE_IPSET6}" src -p udp -m hashlimit \
            --hashlimit-name pteroprotect_selfddos_udp_out_v6 --hashlimit-above "${SELF_DDOS_RATE_LIMIT_RPS}/second" \
            --hashlimit-burst "${SELF_DDOS_RATE_LIMIT_BURST}" --hashlimit-mode srcip --hashlimit-srcmask 128 -j DROP
        ip6tables -A "${SELF_DDOS_RATE_CHAIN6}" -j RETURN
    fi

    SELF_DDOS_RATE_LIMIT_CHAIN_READY=1
}

apply_self_ddos_rate_limit_for_server() {
    local identifier="$1"
    local request_count="$2"
    local ip

    [[ "${SELF_DDOS_RATE_LIMIT_ENABLED:-0}" == "1" ]] || return 0
    ensure_self_ddos_rate_limit_chains

    while read -r ip; do
        [[ -z "${ip}" ]] && continue
        is_valid_ip "${ip}" || continue

        if [[ "${ip}" == *:* ]]; then
            validate_ip "${ip}" && ipset add "${SELF_DDOS_RATE_IPSET6}" "${ip}" timeout "${SELF_DDOS_RATE_LIMIT_TTL_SEC}" -exist >/dev/null 2>&1 || true
        else
            validate_ip "${ip}" && ipset add "${SELF_DDOS_RATE_IPSET4}" "${ip}" timeout "${SELF_DDOS_RATE_LIMIT_TTL_SEC}" -exist >/dev/null 2>&1 || true
        fi
        printf '[self-ddos-limit] identifier=%s ip=%s rps=%s burst=%s ttl=%s requests=%s\n' \
            "${identifier}" "${ip}" "${SELF_DDOS_RATE_LIMIT_RPS}" "${SELF_DDOS_RATE_LIMIT_BURST}" "${SELF_DDOS_RATE_LIMIT_TTL_SEC}" "${request_count}" >> "${LOG_FILE}"
        printf '[self-ddos-limit] identifier=%s ip=%s rps=%s burst=%s ttl=%s requests=%s\n' \
            "${identifier}" "${ip}" "${SELF_DDOS_RATE_LIMIT_RPS}" "${SELF_DDOS_RATE_LIMIT_BURST}" "${SELF_DDOS_RATE_LIMIT_TTL_SEC}" "${request_count}" >> "${LATEST_FILE}"
    done < <(resolve_container_ips_by_server_identifier "${identifier}" | sort -u)
}

watch_self_ddos_flows() {
    local identifier="$1"
    local request_count="$2"
    local ip in_count out_count

    [[ "${SELF_DDOS_FLOW_WATCH_ENABLED:-1}" == "1" ]] || return 0
    command -v conntrack >/dev/null 2>&1 || return 0

    while read -r ip; do
        [[ -z "${ip}" ]] && continue
        in_count="$(conntrack -L -d "${ip}" 2>/dev/null | wc -l || echo 0)"
        out_count="$(conntrack -L -s "${ip}" 2>/dev/null | wc -l || echo 0)"
        [[ "${in_count}" =~ ^[0-9]+$ ]] || in_count=0
        [[ "${out_count}" =~ ^[0-9]+$ ]] || out_count=0
        printf '[flow-watch] identifier=%s ip=%s inbound=%s outbound=%s trigger_requests=%s\n' \
            "${identifier}" "${ip}" "${in_count}" "${out_count}" "${request_count}" >> "${LOG_FILE}"
        printf '[flow-watch] identifier=%s ip=%s inbound=%s outbound=%s trigger_requests=%s\n' \
            "${identifier}" "${ip}" "${in_count}" "${out_count}" "${request_count}" >> "${LATEST_FILE}"
    done < <(resolve_container_ips_by_server_identifier "${identifier}" | sort -u)
}

current_ssh_client_ips() {
    local ips=""
    if [[ -n "${SSH_CLIENT:-}" ]]; then
        ips="$(append_csv_unique "${ips}" "$(awk '{print $1}' <<< "${SSH_CLIENT}")")"
    fi
    if [[ -n "${SSH_CONNECTION:-}" ]]; then
        ips="$(append_csv_unique "${ips}" "$(awk '{print $1}' <<< "${SSH_CONNECTION}")")"
    fi
    while read -r rip; do
        rip="$(normalize_ip "${rip}")"
        [[ -n "${rip}" ]] || continue
        is_valid_ip "${rip}" || continue
        ips="$(append_csv_unique "${ips}" "${rip}")"
    done < <(ss -tn state established 2>/dev/null | awk '
        NR>1 {
            local=$3; remote=$4;
            if (local ~ /:(22|2022)$/) {
                if (remote ~ /^\[/) {sub(/^\[/, "", remote); sub(/\]:[0-9]+$/, "", remote)}
                else {sub(/:[0-9]+$/, "", remote)}
                print remote
            }
        }' | sed '/^$/d' | sort -u)
    printf '%s' "${ips}"
}

resolve_recent_websocket_ips() {
    local limit_lines="$1"
    local ws_path_re="${2:-^/api/client/servers/.+/websocket$}"
    [[ -f "${PANEL_ACCESS_LOG}" ]] || return 0
    tail -n "${limit_lines}" "${PANEL_ACCESS_LOG}" 2>/dev/null | awk -v ws_re="${ws_path_re}" '
        NF >= 9 {
            ip=$1; path=$7; status=$9;
            gsub(/\/+/, "/", path);
            gsub(/,.*/, "", ip);
            gsub(/^\[/, "", ip);
            gsub(/\]$/, "", ip);
            if (path ~ ws_re && status ~ /^(101|200)$/) {
                count[ip]++
            }
        }
        END {
            for (ip in count) {
                if (count[ip] >= 3) print ip
            }
        }' | sed '/^$/d' | sort -u || true
}

is_recently_authenticated_ip() {
    local ip
    ip="$(normalize_ip "$1")"
    [[ -z "${ip}" ]] && return 1

    if [[ -n "${TRUSTED_LOGIN_IPS:-}" ]]; then
        case ",${TRUSTED_LOGIN_IPS}," in
            *,"${ip}",*) return 0 ;;
        esac
    fi

    return 1
}

is_ip_trust_protected_ip() {
    local ip row tier
    ip="$(normalize_ip "$1")"
    [[ -n "${ip}" ]] || return 1
    [[ "${IP_TRUST_ENABLED:-0}" == "1" ]] || return 1
    [[ -f "${IP_TRUST_STATE_FILE}" ]] || return 1

    row="$(awk -F '\t' -v ip="${ip}" '$1 == ip {print $0; exit}' "${IP_TRUST_STATE_FILE}" 2>/dev/null || true)"
    [[ -n "${row}" ]] || return 1
    tier="$(awk -F '\t' '{print $7}' <<< "${row}")"
    case "${tier}" in
        trusted|vtrusted) return 0 ;;
    esac
    return 1
}

is_high_confidence_block_reason() {
    local reason="$1"
    case "${reason}" in
        bad-token:*|sqli-probe:*|probe-scan:*|proxy-swarm:*|error-swarm:*|nginx-limiter:*|access-limiter:*|fingerprint-flood:*) return 0 ;;
    esac
    return 1
}

is_overload_block_reason() {
    local reason="$1"
    case "${reason}" in
        *overload-fast:*|*overload-hard:*|http-access-hard:*|established-hard:*|syn-recv-hard:*|clear-threshold:*) return 0 ;;
    esac
    return 1
}

is_metric_block_reason() {
    local reason="$1"
    is_overload_block_reason "${reason}" && return 0
    case "${reason}" in
        nginx-limiter:*|access-limiter:*) return 0 ;;
    esac
    return 1
}

is_known_cdn_proxy_ip() {
    local ip="$1"
    local IFS=. a b c d n

    [[ "${ip}" == *:* ]] && return 1
    IFS=. read -r a b c d <<< "${ip}"
    for n in "${a}" "${b}" "${c}" "${d}"; do
        [[ "${n}" =~ ^[0-9]+$ ]] || return 1
        (( n >= 0 && n <= 255 )) || return 1
    done

    case "${a}.${b}" in
        104.16|104.17|104.18|104.19|104.20|104.21|104.22|104.23|104.24|104.25|104.26|104.27|108.162|141.101|162.158|162.159|172.64|172.65|172.66|172.67|172.68|172.69|172.70|172.71|188.114|190.93|197.234) return 0 ;;
    esac
    if (( a == 103 && ((b == 21 && c >= 244 && c <= 247) || (b == 22 && c >= 200 && c <= 203) || (b == 31 && c >= 4 && c <= 7)) )); then return 0; fi
    if (( a == 131 && b == 0 && c >= 72 && c <= 75 )); then return 0; fi
    if (( a == 173 && b == 245 && c >= 48 && c <= 63 )); then return 0; fi
    if (( a == 198 && b == 41 && c >= 128 && c <= 255 )); then return 0; fi
    return 1
}

clamp_score() {
    local value="$1"
    [[ "${value}" =~ ^-?[0-9]+$ ]] || value=0
    if (( value < 0 )); then value=0; fi
    if (( value > 100 )); then value=100; fi
    printf '%s' "${value}"
}

block_reason_family() {
    local reason="$1"
    reason="${reason%%:*}"
    [[ -n "${reason}" ]] || reason="unknown"
    printf '%s' "${reason}"
}

heavy_hitter_family_for_reason() {
    local reason="$1"
    case "${reason}" in
        syn-recv-*) printf 'syn' ;;
        established-*) printf 'established' ;;
        http-access-*|nginx-limiter:*|access-limiter:*|bad-token:*) printf 'http' ;;
        probe-scan:*) printf 'probe' ;;
        sqli-probe:*) printf 'sqli' ;;
        *) printf '' ;;
    esac
}

default_confidence_score() {
    local reason="$1"
    case "${reason}" in
        fingerprint-flood:*) printf '88' ;;
        bad-token:*|sqli-probe:*|probe-scan:*|proxy-swarm:*|error-swarm:*) printf '92' ;;
        clear-threshold:*) printf '78' ;;
        *-hard:*) printf '74' ;;
        nginx-limiter:*|access-limiter:*) printf '68' ;;
        *overload-fast:*) printf '76' ;;
        *) printf '60' ;;
    esac
}

estimate_impact_score() {
    local ip="$1"
    local reason="$2"
    local impact=20 row req uniq transitions max_streak

    is_high_confidence_block_reason "${reason}" && impact=10
    is_metric_block_reason "${reason}" && impact=35
    is_whitelisted_ip "${ip}" && impact=$(( impact + 50 ))
    is_recently_authenticated_ip "${ip}" && impact=$(( impact + 35 ))
    is_ip_trust_protected_ip "${ip}" && impact=$(( impact + 30 ))

    row="$(awk -F '\t' -v ip="${ip}" '$1 == ip {print $0; exit}' <<< "${BEHAVIOR_IP_STATS:-}" 2>/dev/null || true)"
    if [[ -n "${row}" ]]; then
        IFS=$'\t' read -r _ip req uniq transitions max_streak <<< "${row}"
        [[ "${req}" =~ ^[0-9]+$ ]] || req=0
        [[ "${uniq}" =~ ^[0-9]+$ ]] || uniq=0
        [[ "${transitions}" =~ ^[0-9]+$ ]] || transitions=0
        [[ "${max_streak}" =~ ^[0-9]+$ ]] || max_streak=0

        if (( req >= 10 && uniq >= 4 && transitions >= 3 && max_streak * 10 <= req * 8 )); then
            impact=$(( impact + 30 ))
        elif (( req >= 12 && (uniq <= 1 || max_streak >= 18) )); then
            impact=$(( impact - 20 ))
        fi
    fi

    clamp_score "${impact}"
}

record_mitigation_decision() {
    local ip="$1"
    local reason="$2"
    local stage="$3"
    local confidence="$4"
    local impact="$5"
    local action="$6"
    printf '[decision] ip=%s stage=%s confidence=%s impact=%s action=%s reason=%s\n' \
        "${ip}" "${stage}" "${confidence}" "${impact}" "${action}" "${reason}" >> "${LATEST_FILE}"
}

mitigation_stage_for_scores() {
    local confidence="$1"
    local impact="$2"
    local reason="$3"

    [[ "${confidence}" =~ ^[0-9]+$ ]] || confidence=0
    [[ "${impact}" =~ ^[0-9]+$ ]] || impact=100

    if is_high_confidence_block_reason "${reason}"; then
        if (( impact <= ${HIGH_CONFIDENCE_BLOCK_IMPACT_MAX:-80} )); then
            printf 'block'
        else
            printf 'challenge'
        fi
        return 0
    fi

    if (( confidence >= ${BLOCK_CONFIDENCE_MIN:-70} && impact <= ${BLOCK_IMPACT_MAX:-45} )); then
        printf 'block'
    elif (( confidence >= ${CHALLENGE_CONFIDENCE_MIN:-55} && impact <= ${CHALLENGE_IMPACT_MAX:-75} )); then
        printf 'challenge'
    else
        printf 'observe'
    fi
}

block_confirmation_required() {
    local reason="$1"
    [[ "${BLOCK_CONFIRM_ENABLED:-1}" == "1" ]] || return 1
    is_high_confidence_block_reason "${reason}" && return 1
    is_overload_block_reason "${reason}" && return 1
    return 1
}

confirm_dynamic_block_candidate() {
    local ip="$1"
    local reason="$2"
    local now family previous_count count tmp_file

    [[ "${BLOCK_CONFIRM_OBSERVATIONS:-2}" =~ ^[0-9]+$ ]] || BLOCK_CONFIRM_OBSERVATIONS=2
    [[ "${BLOCK_CONFIRM_WINDOW_SEC:-90}" =~ ^[0-9]+$ ]] || BLOCK_CONFIRM_WINDOW_SEC=90
    (( BLOCK_CONFIRM_OBSERVATIONS <= 1 )) && return 0

    now="$(date +%s)"
    family="$(block_reason_family "${reason}")"
    tmp_file="${PENDING_BLOCK_FILE}.tmp"
    previous_count="$(awk -F '\t' -v ip="${ip}" -v family="${family}" -v keep_after="$(( now - BLOCK_CONFIRM_WINDOW_SEC ))" '
        NF >= 4 && $1 == ip && $2 == family && $4 >= keep_after { print $3; exit }
    ' "${PENDING_BLOCK_FILE}" 2>/dev/null || true)"
    [[ "${previous_count}" =~ ^[0-9]+$ ]] || previous_count=0
    count=$(( previous_count + 1 ))

    awk -F '\t' -v ip="${ip}" -v family="${family}" -v keep_after="$(( now - BLOCK_CONFIRM_WINDOW_SEC ))" '
        NF >= 4 && $4 >= keep_after && !($1 == ip && $2 == family) { print $0 }
    ' "${PENDING_BLOCK_FILE}" 2>/dev/null > "${tmp_file}" || true

    if (( count >= BLOCK_CONFIRM_OBSERVATIONS )); then
        mv "${tmp_file}" "${PENDING_BLOCK_FILE}"
        return 0
    fi

    printf '%s\t%s\t%s\t%s\n' "${ip}" "${family}" "${count}" "${now}" >> "${tmp_file}"
    mv "${tmp_file}" "${PENDING_BLOCK_FILE}"
    return 1
}

ip_trust_threshold_multiplier() {
    local ip row tier
    ip="$(normalize_ip "$1")"
    [[ -n "${ip}" ]] || {
        printf '1'
        return 0
    }
    [[ "${IP_TRUST_ENABLED:-0}" == "1" ]] || {
        printf '1'
        return 0
    }
    [[ -f "${IP_TRUST_STATE_FILE}" ]] || {
        printf '1'
        return 0
    }

    row="$(awk -F '\t' -v ip="${ip}" '$1 == ip {print $0; exit}' "${IP_TRUST_STATE_FILE}" 2>/dev/null || true)"
    [[ -n "${row}" ]] || {
        printf '1'
        return 0
    }
    tier="$(awk -F '\t' '{print $7}' <<< "${row}")"
    case "${tier}" in
        vtrusted) printf '4' ;;
        trusted) printf '3' ;;
        probation) printf '1' ;;
        *) printf '1' ;;
    esac
}

ip_trust_compute_tier() {
    local obs="$1"
    local score="$2"
    local bad="$3"

    if (( obs < IP_TRUST_PROMOTION_OBS )); then
        if (( bad >= IP_TRUST_WORST_BAD || score <= IP_TRUST_SCORE_WORST )); then
            printf 'worst'
            return 0
        fi
        if (( bad >= IP_TRUST_BAD_BAD || score <= IP_TRUST_SCORE_BAD )); then
            printf 'bad'
            return 0
        fi
        printf 'probation'
        return 0
    fi

    if (( bad >= IP_TRUST_WORST_BAD || score <= IP_TRUST_SCORE_WORST )); then
        printf 'worst'
    elif (( bad >= IP_TRUST_BAD_BAD || score <= IP_TRUST_SCORE_BAD )); then
        printf 'bad'
    elif (( obs >= IP_TRUST_VTRUST_OBS && score >= IP_TRUST_SCORE_VTRUSTED )); then
        printf 'vtrusted'
    elif (( score >= IP_TRUST_SCORE_TRUSTED )); then
        printf 'trusted'
    else
        printf 'probation'
    fi
}

ip_trust_remove_all_tiers() {
    local ip="$1"
    command -v ipset >/dev/null 2>&1 || return 0
    if [[ "${ip}" == *:* ]]; then
        ipset del "${BW_IPSET6_PROBATION}" "${ip}" >/dev/null 2>&1 || true
        ipset del "${BW_IPSET6_BAD}" "${ip}" >/dev/null 2>&1 || true
        ipset del "${BW_IPSET6_WORST}" "${ip}" >/dev/null 2>&1 || true
        ipset del "${BW_IPSET6_TRUSTED}" "${ip}" >/dev/null 2>&1 || true
        ipset del "${BW_IPSET6_VTRUSTED}" "${ip}" >/dev/null 2>&1 || true
    else
        ipset del "${BW_IPSET4_PROBATION}" "${ip}" >/dev/null 2>&1 || true
        ipset del "${BW_IPSET4_BAD}" "${ip}" >/dev/null 2>&1 || true
        ipset del "${BW_IPSET4_WORST}" "${ip}" >/dev/null 2>&1 || true
        ipset del "${BW_IPSET4_TRUSTED}" "${ip}" >/dev/null 2>&1 || true
        ipset del "${BW_IPSET4_VTRUSTED}" "${ip}" >/dev/null 2>&1 || true
    fi
}

ip_trust_apply_tier() {
    local ip="$1"
    local tier="$2"
    command -v ipset >/dev/null 2>&1 || return 0
    ip_trust_remove_all_tiers "${ip}"

    if [[ "${ip}" == *:* ]]; then
        case "${tier}" in
            probation) validate_ip "${ip}" && ipset add "${BW_IPSET6_PROBATION}" "${ip}" timeout "${IP_TRUST_TIER_TTL_SEC}" -exist >/dev/null 2>&1 || true ;;
            bad) validate_ip "${ip}" && ipset add "${BW_IPSET6_BAD}" "${ip}" timeout "${IP_TRUST_TIER_TTL_SEC}" -exist >/dev/null 2>&1 || true ;;
            worst) validate_ip "${ip}" && ipset add "${BW_IPSET6_WORST}" "${ip}" timeout "${IP_TRUST_TIER_TTL_SEC}" -exist >/dev/null 2>&1 || true ;;
            trusted) validate_ip "${ip}" && ipset add "${BW_IPSET6_TRUSTED}" "${ip}" timeout "${IP_TRUST_TIER_TTL_SEC}" -exist >/dev/null 2>&1 || true ;;
            vtrusted) validate_ip "${ip}" && ipset add "${BW_IPSET6_VTRUSTED}" "${ip}" timeout "${IP_TRUST_TIER_TTL_SEC}" -exist >/dev/null 2>&1 || true ;;
        esac
    else
        case "${tier}" in
            probation) validate_ip "${ip}" && ipset add "${BW_IPSET4_PROBATION}" "${ip}" timeout "${IP_TRUST_TIER_TTL_SEC}" -exist >/dev/null 2>&1 || true ;;
            bad) validate_ip "${ip}" && ipset add "${BW_IPSET4_BAD}" "${ip}" timeout "${IP_TRUST_TIER_TTL_SEC}" -exist >/dev/null 2>&1 || true ;;
            worst) validate_ip "${ip}" && ipset add "${BW_IPSET4_WORST}" "${ip}" timeout "${IP_TRUST_TIER_TTL_SEC}" -exist >/dev/null 2>&1 || true ;;
            trusted) validate_ip "${ip}" && ipset add "${BW_IPSET4_TRUSTED}" "${ip}" timeout "${IP_TRUST_TIER_TTL_SEC}" -exist >/dev/null 2>&1 || true ;;
            vtrusted) validate_ip "${ip}" && ipset add "${BW_IPSET4_VTRUSTED}" "${ip}" timeout "${IP_TRUST_TIER_TTL_SEC}" -exist >/dev/null 2>&1 || true ;;
        esac
    fi
}

ip_trust_update() {
    local ip="$1"
    local good_inc="$2"
    local bad_inc="$3"
    local source="$4"
    local metric="$5"
    local row obs good bad score last_seen new_score new_tier old_tier tmp_file

    [[ "${IP_TRUST_ENABLED:-0}" == "1" ]] || return 0
    ip="$(normalize_ip "${ip}")"
    is_valid_ip "${ip}" || return 0
    is_whitelisted_ip "${ip}" && return 0

    mkdir -p "$(dirname "${IP_TRUST_STATE_FILE}")"
    touch "${IP_TRUST_STATE_FILE}"

    row="$(awk -F '\t' -v ip="${ip}" '$1 == ip {print $0; exit}' "${IP_TRUST_STATE_FILE}" 2>/dev/null || true)"
    obs=0
    good=0
    bad=0
    score=0
    old_tier="probation"
    if [[ -n "${row}" ]]; then
        IFS=$'\t' read -r _ip obs good bad score _last old_tier <<< "${row}"
    fi

    [[ "${obs}" =~ ^[0-9]+$ ]] || obs=0
    [[ "${good}" =~ ^[0-9]+$ ]] || good=0
    [[ "${bad}" =~ ^[0-9]+$ ]] || bad=0
    [[ "${score}" =~ ^-?[0-9]+$ ]] || score=0
    [[ -n "${old_tier}" ]] || old_tier="probation"

    obs=$(( obs + 1 ))
    good=$(( good + good_inc ))
    bad=$(( bad + bad_inc ))
    new_score=$(( score + good_inc - (bad_inc * 2) ))
    if (( new_score > IP_TRUST_SCORE_MAX )); then
        new_score="${IP_TRUST_SCORE_MAX}"
    elif (( new_score < IP_TRUST_SCORE_MIN )); then
        new_score="${IP_TRUST_SCORE_MIN}"
    fi
    last_seen="$(date +%s)"
    new_tier="$(ip_trust_compute_tier "${obs}" "${new_score}" "${bad}")"

    tmp_file="${IP_TRUST_STATE_FILE}.tmp"
    awk -F '\t' -v ip="${ip}" 'NF >= 1 && $1 != ip { print $0 }' "${IP_TRUST_STATE_FILE}" 2>/dev/null > "${tmp_file}" || true
    printf '%s\t%s\t%s\t%s\t%s\t%s\t%s\n' "${ip}" "${obs}" "${good}" "${bad}" "${new_score}" "${last_seen}" "${new_tier}" >> "${tmp_file}"
    mv "${tmp_file}" "${IP_TRUST_STATE_FILE}"

    ip_trust_apply_tier "${ip}" "${new_tier}"
    if [[ "${new_tier}" != "${old_tier}" ]]; then
        printf '[ip-trust] ip=%s tier=%s->%s score=%s obs=%s good=%s bad=%s source=%s metric=%s\n' \
            "${ip}" "${old_tier}" "${new_tier}" "${new_score}" "${obs}" "${good}" "${bad}" "${source}" "${metric}" >> "${LOG_FILE}"
        printf '[ip-trust] ip=%s tier=%s->%s score=%s obs=%s good=%s bad=%s source=%s metric=%s\n' \
            "${ip}" "${old_tier}" "${new_tier}" "${new_score}" "${obs}" "${good}" "${bad}" "${source}" "${metric}" >> "${LATEST_FILE}"
    fi
}

ip_trust_restore_once() {
    local ip tier restore_limit restore_source
    [[ "${IP_TRUST_ENABLED:-0}" == "1" ]] || return 0
    [[ "${IP_TRUST_RESTORE_DONE}" == "1" ]] && return 0
    [[ -f "${IP_TRUST_STATE_FILE}" ]] || {
        IP_TRUST_RESTORE_DONE=1
        return 0
    }

    restore_limit="$(clamp_min_int "${IP_TRUST_RESTORE_MAX_RECORDS:-5000}" 500)"
    restore_source="$(mktemp)"
    tail -n "${restore_limit}" "${IP_TRUST_STATE_FILE}" > "${restore_source}" 2>/dev/null || true
    while IFS=$'\t' read -r ip _obs _good _bad _score _last tier; do
        [[ -n "${ip}" && -n "${tier}" ]] || continue
        is_valid_ip "${ip}" || continue
        ip_trust_apply_tier "${ip}" "${tier}"
    done < "${restore_source}"
    rm -f "${restore_source}" >/dev/null 2>&1 || true

    IP_TRUST_RESTORE_DONE=1
}

update_block_history() {
    local ip="$1"
    local family="$2"
    local ts="$3"
    local count="$4"
    local tmp_file="${BLOCK_HISTORY_FILE}.tmp"

    awk -F '\t' -v keep_after="$(( ts - ESCALATION_WINDOW_SEC ))" -v ip="${ip}" -v family="${family}" '
        NF >= 4 && !($1 == ip && $2 == family) && $3 >= keep_after { print $0 }
        NF == 3 && !($1 == ip && "legacy" == family) && $2 >= keep_after { print $0 }
    ' "${BLOCK_HISTORY_FILE}" 2>/dev/null > "${tmp_file}" || true

    printf '%s\t%s\t%s\t%s\n' "${ip}" "${family}" "${ts}" "${count}" >> "${tmp_file}"
    mv "${tmp_file}" "${BLOCK_HISTORY_FILE}"
}

next_block_timeout() {
    local ip="$1"
    local base_ttl="$2"
    local reason="${3:-unknown}"
    local family now previous_ts previous_count new_count applied_ttl
    family="$(block_reason_family "${reason}")"
    now="$(date +%s)"
    previous_ts=0
    previous_count=0

    if [[ -f "${BLOCK_HISTORY_FILE}" ]]; then
        while IFS=$'\t' read -r hist_ip hist_family hist_ts hist_count _rest; do
            if [[ -z "${hist_count:-}" ]]; then
                hist_count="${hist_ts:-0}"
                hist_ts="${hist_family:-0}"
                hist_family="legacy"
            fi
            [[ "${hist_ip:-}" == "${ip}" && "${hist_family:-}" == "${family}" ]] || continue
            previous_ts="${hist_ts:-0}"
            previous_count="${hist_count:-0}"
            break
        done < "${BLOCK_HISTORY_FILE}"
    fi

    if [[ "${previous_ts}" =~ ^[0-9]+$ ]] && (( now - previous_ts <= ESCALATION_WINDOW_SEC )); then
        new_count=$(( previous_count + 1 ))
    else
        new_count=1
    fi

    if (( new_count > MAX_ESCALATION_STEPS )); then
        new_count="${MAX_ESCALATION_STEPS}"
    fi

    applied_ttl="${base_ttl}"
    if (( new_count > 1 )); then
        applied_ttl=$(( base_ttl * (ESCALATION_MULTIPLIER ** (new_count - 1)) ))
    fi

    if (( applied_ttl > MAX_BLACKHOLE_TTL_SEC )); then
        applied_ttl="${MAX_BLACKHOLE_TTL_SEC}"
    fi

    update_block_history "${ip}" "${family}" "${now}" "${new_count}"
    printf '%s' "${applied_ttl}"
}

add_ipset_block() {
    local ip="$1"
    local reason="$2"
    local timeout="$3"
    local confidence="${4:-}"
    local impact="${5:-}"
    local requested_stage="${6:-auto}"
    local stage applied_timeout

    ip="$(normalize_ip "${ip}")"
    [[ -z "${ip}" ]] && return 0
    is_valid_ip "${ip}" || return 0
    if [[ -z "${confidence}" ]]; then
        confidence="$(default_confidence_score "${reason}")"
    fi
    confidence="$(clamp_score "${confidence}")"
    local hh_family hh_previous
    hh_family="$(heavy_hitter_family_for_reason "${reason}")"
    if [[ -n "${hh_family}" ]]; then
        hh_previous="$(heavy_hitter_previous_count "${hh_family}" "${ip}")"
        [[ "${hh_previous}" =~ ^[0-9]+$ ]] || hh_previous=0
        if (( hh_previous > 0 && confidence < 95 )); then
            confidence=$(( confidence + 5 ))
            confidence="$(clamp_score "${confidence}")"
        fi
    fi
    if [[ -z "${impact}" ]]; then
        impact="$(estimate_impact_score "${ip}" "${reason}")"
    fi
    impact="$(clamp_score "${impact}")"
    stage="${requested_stage}"
    if [[ "${stage}" == "auto" || -z "${stage}" ]]; then
        stage="$(mitigation_stage_for_scores "${confidence}" "${impact}" "${reason}")"
    fi

    if is_private_ip "${ip}" || is_host_ip "${ip}"; then
        printf '[mitigate] skip-block ip=%s reason=local-protected candidate_reason=%s\n' "${ip}" "${reason}" >> "${LATEST_FILE}"
        return 0
    fi
    if is_known_cdn_proxy_ip "${ip}"; then
        printf '[mitigate] skip-block ip=%s reason=cdn-proxy candidate_reason=%s\n' "${ip}" "${reason}" >> "${LATEST_FILE}"
        record_mitigation_decision "${ip}" "${reason}" "observe" "${confidence}" "${impact}" "cdn-proxy-no-blackhole"
        return 0
    fi
    if is_recently_authenticated_ip "${ip}" && ! is_high_confidence_block_reason "${reason}"; then
        printf '[mitigate] skip-block ip=%s reason=recent-auth candidate_reason=%s\n' "${ip}" "${reason}" >> "${LATEST_FILE}"
        ip_trust_update "${ip}" 1 0 "skip-block-recent-auth" "${reason}"
        return 0
    fi
    if is_ip_trust_protected_ip "${ip}" && ! is_high_confidence_block_reason "${reason}"; then
        printf '[mitigate] skip-block ip=%s reason=ip-trust-protected candidate_reason=%s\n' "${ip}" "${reason}" >> "${LATEST_FILE}"
        return 0
    fi
    if is_whitelisted_ip "${ip}"; then
        if [[ "${WHITELIST_OVERLOAD_BYPASS_ENABLED:-1}" == "1" ]] &&
           is_overload_block_reason "${reason}"; then
            printf '[mitigate] whitelist-override ip=%s reason=%s\n' "${ip}" "${reason}" >> "${LATEST_FILE}"
        elif is_high_confidence_block_reason "${reason}"; then
            printf '[mitigate] whitelist-override ip=%s reason=high-confidence candidate_reason=%s\n' "${ip}" "${reason}" >> "${LATEST_FILE}"
        else
            printf '[mitigate] skip-block ip=%s reason=whitelisted candidate_reason=%s\n' "${ip}" "${reason}" >> "${LATEST_FILE}"
            return 0
        fi
    fi

    if [[ "${stage}" != "block" ]]; then
        record_mitigation_decision "${ip}" "${reason}" "${stage}" "${confidence}" "${impact}" "no-blackhole"
        if [[ "${stage}" == "challenge" ]]; then
            ip_trust_update "${ip}" 0 1 "dynamic-block-challenge" "${reason}"
        else
            ip_trust_update "${ip}" 0 1 "dynamic-block-observe-score" "${reason}"
        fi
        return 0
    fi

    if block_confirmation_required "${reason}" &&
       ! confirm_dynamic_block_candidate "${ip}" "${reason}"; then
        record_mitigation_decision "${ip}" "${reason}" "confirm" "${confidence}" "${impact}" "pending"
        printf '[mitigate] observe-block-candidate ip=%s needed=%s window=%s reason=%s\n' \
            "${ip}" "${BLOCK_CONFIRM_OBSERVATIONS}" "${BLOCK_CONFIRM_WINDOW_SEC}" "${reason}" >> "${LATEST_FILE}"
        ip_trust_update "${ip}" 0 1 "dynamic-block-observe" "${reason}"
        return 0
    fi

    if [[ "${DYNAMIC_BLOCK_DRY_RUN:-0}" == "1" ]]; then
        record_mitigation_decision "${ip}" "${reason}" "${stage}" "${confidence}" "${impact}" "dry-run"
        printf '[mitigate] dry-run ip=%s ttl=%s reason=%s\n' "${ip}" "${timeout}" "${reason}" >> "${LOG_FILE}"
        printf '[mitigate] dry-run ip=%s ttl=%s reason=%s\n' "${ip}" "${timeout}" "${reason}" >> "${LATEST_FILE}"
        ip_trust_update "${ip}" 0 2 "dynamic-block-dryrun" "${reason}"
        return 0
    fi

    applied_timeout="$(next_block_timeout "${ip}" "${timeout}" "${reason}")"

    if ! dynamic_firewall_ban "${ip}" "${applied_timeout}"; then
        printf '[mitigate] block-failed ip=%s ttl=%s reason=%s\n' "${ip}" "${applied_timeout}" "${reason}" >> "${LOG_FILE}"
        printf '[mitigate] block-failed ip=%s ttl=%s reason=%s\n' "${ip}" "${applied_timeout}" "${reason}" >> "${LATEST_FILE}"
        record_mitigation_decision "${ip}" "${reason}" "${stage}" "${confidence}" "${impact}" "block-failed"
        ip_trust_update "${ip}" 0 1 "dynamic-block-failed" "${reason}"
        return 0
    fi

    printf '[mitigate] blocked ip=%s ttl=%s reason=%s\n' "${ip}" "${applied_timeout}" "${reason}" >> "${LOG_FILE}"
    printf '[mitigate] blocked ip=%s ttl=%s reason=%s\n' "${ip}" "${applied_timeout}" "${reason}" >> "${LATEST_FILE}"
    record_mitigation_decision "${ip}" "${reason}" "${stage}" "${confidence}" "${impact}" "block"
    ip_trust_update "${ip}" 0 3 "dynamic-block" "${reason}"
}

remove_ipset_block() {
    local ip="$1"
    ip="$(normalize_ip "${ip}")"
    is_valid_ip "${ip}" || return 0

    dynamic_firewall_unban "${ip}"
}

ensure_whitelist_not_blocked() {
    local ip
    [[ "${SELF_UNBLOCK_ESSENTIALS:-1}" == "1" ]] || return 0
    [[ -n "${WHITELIST_IPS:-}" ]] || return 0

    for ip in ${WHITELIST_IPS//,/ }; do
        [[ -z "${ip}" ]] && continue
        remove_ipset_block "${ip}"
    done
}

prune_unblock_portal_accept_rule_v4() {
    local port="$1"
    local name="${2:-pteroprotect_unblock_v4}"
    while iptables -C INPUT -p tcp --dport "${port}" -j ACCEPT >/dev/null 2>&1; do
        iptables -D INPUT -p tcp --dport "${port}" -j ACCEPT >/dev/null 2>&1 || break
    done
    while iptables -C INPUT -p tcp --dport "${port}" -m conntrack --ctstate NEW -m hashlimit --hashlimit-name "${name}" --hashlimit-above "${UNBLOCK_PORTAL_NEW_PER_IP_PER_MIN:-12}"/minute --hashlimit-burst "${UNBLOCK_PORTAL_NEW_PER_IP_BURST:-24}" --hashlimit-mode srcip --hashlimit-srcmask 32 -j DROP >/dev/null 2>&1; do
        iptables -D INPUT -p tcp --dport "${port}" -m conntrack --ctstate NEW -m hashlimit --hashlimit-name "${name}" --hashlimit-above "${UNBLOCK_PORTAL_NEW_PER_IP_PER_MIN:-12}"/minute --hashlimit-burst "${UNBLOCK_PORTAL_NEW_PER_IP_BURST:-24}" --hashlimit-mode srcip --hashlimit-srcmask 32 -j DROP >/dev/null 2>&1 || break
    done
}

ensure_unblock_portal_accept_rule_v4() {
    local port="$1"
    local name="${2:-pteroprotect_unblock_v4}"
    prune_unblock_portal_accept_rule_v4 "${port}" "${name}"
    iptables -I INPUT 1 -p tcp --dport "${port}" -j ACCEPT
    iptables -I INPUT 1 -p tcp --dport "${port}" -m conntrack --ctstate NEW -m hashlimit \
        --hashlimit-name "${name}" --hashlimit-above "${UNBLOCK_PORTAL_NEW_PER_IP_PER_MIN:-12}"/minute \
        --hashlimit-burst "${UNBLOCK_PORTAL_NEW_PER_IP_BURST:-24}" --hashlimit-mode srcip --hashlimit-srcmask 32 -j DROP
}

prune_unblock_portal_accept_rule_v6() {
    local port="$1"
    local name="${2:-pteroprotect_unblock_v6}"
    while ip6tables -C INPUT -p tcp --dport "${port}" -j ACCEPT >/dev/null 2>&1; do
        ip6tables -D INPUT -p tcp --dport "${port}" -j ACCEPT >/dev/null 2>&1 || break
    done
    while ip6tables -C INPUT -p tcp --dport "${port}" -m conntrack --ctstate NEW -m hashlimit --hashlimit-name "${name}" --hashlimit-above "${UNBLOCK_PORTAL_NEW_PER_IP_PER_MIN:-12}"/minute --hashlimit-burst "${UNBLOCK_PORTAL_NEW_PER_IP_BURST:-24}" --hashlimit-mode srcip --hashlimit-srcmask 128 -j DROP >/dev/null 2>&1; do
        ip6tables -D INPUT -p tcp --dport "${port}" -m conntrack --ctstate NEW -m hashlimit --hashlimit-name "${name}" --hashlimit-above "${UNBLOCK_PORTAL_NEW_PER_IP_PER_MIN:-12}"/minute --hashlimit-burst "${UNBLOCK_PORTAL_NEW_PER_IP_BURST:-24}" --hashlimit-mode srcip --hashlimit-srcmask 128 -j DROP >/dev/null 2>&1 || break
    done
}

ensure_unblock_portal_accept_rule_v6() {
    local port="$1"
    local name="${2:-pteroprotect_unblock_v6}"
    command -v ip6tables >/dev/null 2>&1 || return 0
    prune_unblock_portal_accept_rule_v6 "${port}" "${name}"
    ip6tables -I INPUT 1 -p tcp --dport "${port}" -j ACCEPT
    ip6tables -I INPUT 1 -p tcp --dport "${port}" -m conntrack --ctstate NEW -m hashlimit \
        --hashlimit-name "${name}" --hashlimit-above "${UNBLOCK_PORTAL_NEW_PER_IP_PER_MIN:-12}"/minute \
        --hashlimit-burst "${UNBLOCK_PORTAL_NEW_PER_IP_BURST:-24}" --hashlimit-mode srcip --hashlimit-srcmask 128 -j DROP
}

ensure_fail2ban_unblock_bypass_v4() {
    local port="$1"
    local chain
    for chain in $(iptables -S 2>/dev/null | awk '/^-N f2b-/{print $2}'); do
        iptables -C "${chain}" -p tcp --dport "${port}" -j RETURN >/dev/null 2>&1 || \
            iptables -I "${chain}" 1 -p tcp --dport "${port}" -j RETURN
    done
}

ensure_lightweight_block_hooks() {
    local ip
    local unblock_port
    local emergency_port
    unblock_port="$(read_unblock_portal_port)"
    emergency_port="$(read_emergency_control_port)"
    command -v iptables >/dev/null 2>&1 || return 0
    command -v ipset >/dev/null 2>&1 || return 0

    ensure_unblock_portal_accept_rule_v4 "${unblock_port}"
    ensure_unblock_portal_accept_rule_v4 "${emergency_port}" "pteroprotect_emergency_v4"
    ensure_fail2ban_unblock_bypass_v4 "${unblock_port}"
    ensure_fail2ban_unblock_bypass_v4 "${emergency_port}"

    ipset create "${IPSET4}" hash:ip family inet timeout "${BLOCK_TTL}" -exist >/dev/null 2>&1 || true
    iptables -N "${BLOCK_ONLY_CHAIN4}" >/dev/null 2>&1 || true
    iptables -F "${BLOCK_ONLY_CHAIN4}" >/dev/null 2>&1 || true

    iptables -A "${BLOCK_ONLY_CHAIN4}" -s 127.0.0.1/32 -j RETURN
    iptables -A "${BLOCK_ONLY_CHAIN4}" -s 10.0.0.0/8 -j RETURN
    iptables -A "${BLOCK_ONLY_CHAIN4}" -s 172.16.0.0/12 -j RETURN
    iptables -A "${BLOCK_ONLY_CHAIN4}" -s 192.168.0.0/16 -j RETURN
    iptables -A "${BLOCK_ONLY_CHAIN4}" -p tcp --dport "${unblock_port}" -j RETURN
    iptables -A "${BLOCK_ONLY_CHAIN4}" -p tcp --dport "${emergency_port}" -j RETURN

    for ip in ${HOST_IPS}; do
        ip="$(normalize_ip "${ip}")"
        [[ -n "${ip}" ]] || continue
        is_valid_ip "${ip}" || continue
        [[ "${ip}" == *:* ]] && continue
        iptables -A "${BLOCK_ONLY_CHAIN4}" -s "${ip}/32" -j RETURN
    done

    for ip in ${WHITELIST_IPS//,/ }; do
        ip="$(normalize_ip "${ip}")"
        [[ -n "${ip}" ]] || continue
        is_valid_ip "${ip}" || continue
        [[ "${ip}" == *:* ]] && continue
        iptables -A "${BLOCK_ONLY_CHAIN4}" -s "${ip}/32" -j RETURN
    done

    iptables -A "${BLOCK_ONLY_CHAIN4}" -m set --match-set "${IPSET4}" src -j DROP
    if [[ "${INPUT_GUARD_ALL_TCP_ENABLED:-1}" == "1" ]]; then
        iptables -A "${BLOCK_ONLY_CHAIN4}" -p tcp -m connlimit \
            --connlimit-above "${INPUT_GUARD_ALL_TCP_CONN_LIMIT_PER_IP}" --connlimit-mask 32 -j DROP
        iptables -A "${BLOCK_ONLY_CHAIN4}" -p tcp -m conntrack --ctstate NEW -m hashlimit \
            --hashlimit-name pteroprotect_alltcp_new_v4 --hashlimit-above "${INPUT_GUARD_ALL_TCP_NEW_PER_IP_PER_SEC}/second" \
            --hashlimit-burst "${INPUT_GUARD_ALL_TCP_NEW_PER_IP_BURST}" --hashlimit-mode srcip --hashlimit-srcmask 32 -j DROP
    fi
    if [[ "${INPUT_GUARD_ALL_UDP_ENABLED:-1}" == "1" ]]; then
        iptables -A "${BLOCK_ONLY_CHAIN4}" -p udp -m hashlimit \
            --hashlimit-name pteroprotect_alludp_v4 --hashlimit-above "${INPUT_GUARD_ALL_UDP_PER_IP_PER_SEC}/second" \
            --hashlimit-burst "${INPUT_GUARD_ALL_UDP_BURST}" --hashlimit-mode srcip --hashlimit-srcmask 32 -j DROP
    fi
    if [[ "${EMERGENCY_INPUT_GUARD_ENABLED:-1}" == "1" ]]; then
        iptables -A "${BLOCK_ONLY_CHAIN4}" -p tcp -m multiport --dports 80,443 -m connlimit \
            --connlimit-above "${EMERGENCY_INPUT_CONN_LIMIT_PER_IP}" --connlimit-mask 32 -j DROP
        iptables -A "${BLOCK_ONLY_CHAIN4}" -p tcp -m multiport --dports 80,443 -m conntrack --ctstate NEW -m hashlimit \
            --hashlimit-name pteroprotect_emerg_new_v4 --hashlimit-above "${EMERGENCY_INPUT_NEW_PER_IP_PER_SEC}/second" \
            --hashlimit-burst "${EMERGENCY_INPUT_NEW_PER_IP_BURST}" --hashlimit-mode srcip --hashlimit-srcmask 32 -j DROP
    fi
    if [[ "${GLOBAL_NEW_GUARD_ENABLED:-1}" == "1" ]]; then
        iptables -A "${BLOCK_ONLY_CHAIN4}" -p tcp -m multiport --dports 80,443 -m conntrack --ctstate NEW -m hashlimit \
            --hashlimit-name pteroprotect_global_new_v4 --hashlimit-above "${GLOBAL_NEW_PER_SEC}/second" \
            --hashlimit-burst "${GLOBAL_NEW_BURST}" --hashlimit-mode dstport -j DROP
    fi
    if [[ "${SSH_GUARD_ENABLED:-1}" == "1" ]]; then
        iptables -A "${BLOCK_ONLY_CHAIN4}" -p tcp -m multiport --dports 22,2022 -m connlimit \
            --connlimit-above "${SSH_CONN_LIMIT_PER_IP}" --connlimit-mask 32 -j DROP
        iptables -A "${BLOCK_ONLY_CHAIN4}" -p tcp -m multiport --dports 22,2022 -m conntrack --ctstate NEW -m hashlimit \
            --hashlimit-name pteroprotect_ssh_new_v4 --hashlimit-above "${SSH_NEW_PER_IP_PER_MIN}/minute" \
            --hashlimit-burst "${SSH_NEW_PER_IP_BURST}" --hashlimit-mode srcip --hashlimit-srcmask 32 -j DROP
    fi
    iptables -A "${BLOCK_ONLY_CHAIN4}" -j RETURN
    while iptables -C INPUT -p tcp -m multiport --dports "${PROTECTED_TCP_PORTS}" -j "${BLOCK_ONLY_CHAIN4}" >/dev/null 2>&1; do
        iptables -D INPUT -p tcp -m multiport --dports "${PROTECTED_TCP_PORTS}" -j "${BLOCK_ONLY_CHAIN4}" || break
    done
    while iptables -C INPUT -p tcp -m multiport --dports "${PROTECTED_TCP_PORTS}" -j "${BLOCK_ONLY_CHAIN4}" >/dev/null 2>&1; do
        iptables -D INPUT -p tcp -m multiport --dports "${PROTECTED_TCP_PORTS}" -j "${BLOCK_ONLY_CHAIN4}" || break
    done
    while iptables -C INPUT -p tcp ! --dport "${unblock_port}" -j "${BLOCK_ONLY_CHAIN4}" >/dev/null 2>&1; do
        iptables -D INPUT -p tcp ! --dport "${unblock_port}" -j "${BLOCK_ONLY_CHAIN4}" || break
    done
    iptables -I INPUT 2 -p tcp ! --dport "${unblock_port}" -j "${BLOCK_ONLY_CHAIN4}"
    while iptables -C INPUT -p udp -j "${BLOCK_ONLY_CHAIN4}" >/dev/null 2>&1; do
        iptables -D INPUT -p udp -j "${BLOCK_ONLY_CHAIN4}" || break
    done
    iptables -I INPUT 3 -p udp -j "${BLOCK_ONLY_CHAIN4}"

    if command -v ip6tables >/dev/null 2>&1; then
        ensure_unblock_portal_accept_rule_v6 "${unblock_port}"
        ensure_unblock_portal_accept_rule_v6 "${emergency_port}" "pteroprotect_emergency_v6"
        ipset create "${IPSET6}" hash:ip family inet6 timeout "${BLOCK_TTL}" -exist >/dev/null 2>&1 || true
        ip6tables -N "${BLOCK_ONLY_CHAIN6}" >/dev/null 2>&1 || true
        ip6tables -F "${BLOCK_ONLY_CHAIN6}" >/dev/null 2>&1 || true

        ip6tables -A "${BLOCK_ONLY_CHAIN6}" -s ::1/128 -j RETURN
        ip6tables -A "${BLOCK_ONLY_CHAIN6}" -s fe80::/10 -j RETURN
        ip6tables -A "${BLOCK_ONLY_CHAIN6}" -s fc00::/7 -j RETURN
        ip6tables -A "${BLOCK_ONLY_CHAIN6}" -p tcp --dport "${unblock_port}" -j RETURN
        ip6tables -A "${BLOCK_ONLY_CHAIN6}" -p tcp --dport "${emergency_port}" -j RETURN

        for ip in ${HOST_IPS}; do
            ip="$(normalize_ip "${ip}")"
            [[ -n "${ip}" ]] || continue
            is_valid_ip "${ip}" || continue
            [[ "${ip}" != *:* ]] && continue
            ip6tables -A "${BLOCK_ONLY_CHAIN6}" -s "${ip}/128" -j RETURN
        done

        for ip in ${WHITELIST_IPS//,/ }; do
            ip="$(normalize_ip "${ip}")"
            [[ -n "${ip}" ]] || continue
            is_valid_ip "${ip}" || continue
            [[ "${ip}" != *:* ]] && continue
            ip6tables -A "${BLOCK_ONLY_CHAIN6}" -s "${ip}/128" -j RETURN
        done

        ip6tables -A "${BLOCK_ONLY_CHAIN6}" -m set --match-set "${IPSET6}" src -j DROP
        if [[ "${INPUT_GUARD_ALL_TCP_ENABLED:-1}" == "1" ]]; then
            ip6tables -A "${BLOCK_ONLY_CHAIN6}" -p tcp -m connlimit \
                --connlimit-above "${INPUT_GUARD_ALL_TCP_CONN_LIMIT_PER_IP}" --connlimit-mask 128 -j DROP
            ip6tables -A "${BLOCK_ONLY_CHAIN6}" -p tcp -m conntrack --ctstate NEW -m hashlimit \
                --hashlimit-name pteroprotect_alltcp_new_v6 --hashlimit-above "${INPUT_GUARD_ALL_TCP_NEW_PER_IP_PER_SEC}/second" \
                --hashlimit-burst "${INPUT_GUARD_ALL_TCP_NEW_PER_IP_BURST}" --hashlimit-mode srcip --hashlimit-srcmask 128 -j DROP
        fi
        if [[ "${INPUT_GUARD_ALL_UDP_ENABLED:-1}" == "1" ]]; then
            ip6tables -A "${BLOCK_ONLY_CHAIN6}" -p udp -m hashlimit \
                --hashlimit-name pteroprotect_alludp_v6 --hashlimit-above "${INPUT_GUARD_ALL_UDP_PER_IP_PER_SEC}/second" \
                --hashlimit-burst "${INPUT_GUARD_ALL_UDP_BURST}" --hashlimit-mode srcip --hashlimit-srcmask 128 -j DROP
        fi
        if [[ "${EMERGENCY_INPUT_GUARD_ENABLED:-1}" == "1" ]]; then
            ip6tables -A "${BLOCK_ONLY_CHAIN6}" -p tcp -m multiport --dports 80,443 -m connlimit \
                --connlimit-above "${EMERGENCY_INPUT_CONN_LIMIT_PER_IP}" --connlimit-mask 128 -j DROP
            ip6tables -A "${BLOCK_ONLY_CHAIN6}" -p tcp -m multiport --dports 80,443 -m conntrack --ctstate NEW -m hashlimit \
                --hashlimit-name pteroprotect_emerg_new_v6 --hashlimit-above "${EMERGENCY_INPUT_NEW_PER_IP_PER_SEC}/second" \
                --hashlimit-burst "${EMERGENCY_INPUT_NEW_PER_IP_BURST}" --hashlimit-mode srcip --hashlimit-srcmask 128 -j DROP
        fi
        if [[ "${GLOBAL_NEW_GUARD_ENABLED:-1}" == "1" ]]; then
            ip6tables -A "${BLOCK_ONLY_CHAIN6}" -p tcp -m multiport --dports 80,443 -m conntrack --ctstate NEW -m hashlimit \
                --hashlimit-name pteroprotect_global_new_v6 --hashlimit-above "${GLOBAL_NEW_PER_SEC}/second" \
                --hashlimit-burst "${GLOBAL_NEW_BURST}" --hashlimit-mode dstport -j DROP
        fi
        if [[ "${SSH_GUARD_ENABLED:-1}" == "1" ]]; then
            ip6tables -A "${BLOCK_ONLY_CHAIN6}" -p tcp -m multiport --dports 22,2022 -m connlimit \
                --connlimit-above "${SSH_CONN_LIMIT_PER_IP}" --connlimit-mask 128 -j DROP
            ip6tables -A "${BLOCK_ONLY_CHAIN6}" -p tcp -m multiport --dports 22,2022 -m conntrack --ctstate NEW -m hashlimit \
                --hashlimit-name pteroprotect_ssh_new_v6 --hashlimit-above "${SSH_NEW_PER_IP_PER_MIN}/minute" \
                --hashlimit-burst "${SSH_NEW_PER_IP_BURST}" --hashlimit-mode srcip --hashlimit-srcmask 128 -j DROP
        fi
        ip6tables -A "${BLOCK_ONLY_CHAIN6}" -j RETURN
        while ip6tables -C INPUT -p tcp -m multiport --dports "${PROTECTED_TCP_PORTS}" -j "${BLOCK_ONLY_CHAIN6}" >/dev/null 2>&1; do
            ip6tables -D INPUT -p tcp -m multiport --dports "${PROTECTED_TCP_PORTS}" -j "${BLOCK_ONLY_CHAIN6}" || break
        done
        while ip6tables -C INPUT -p tcp -m multiport --dports "${PROTECTED_TCP_PORTS}" -j "${BLOCK_ONLY_CHAIN6}" >/dev/null 2>&1; do
            ip6tables -D INPUT -p tcp -m multiport --dports "${PROTECTED_TCP_PORTS}" -j "${BLOCK_ONLY_CHAIN6}" || break
        done
        while ip6tables -C INPUT -p tcp ! --dport "${unblock_port}" -j "${BLOCK_ONLY_CHAIN6}" >/dev/null 2>&1; do
            ip6tables -D INPUT -p tcp ! --dport "${unblock_port}" -j "${BLOCK_ONLY_CHAIN6}" || break
        done
        ip6tables -I INPUT 2 -p tcp ! --dport "${unblock_port}" -j "${BLOCK_ONLY_CHAIN6}"
        while ip6tables -C INPUT -p udp -j "${BLOCK_ONLY_CHAIN6}" >/dev/null 2>&1; do
            ip6tables -D INPUT -p udp -j "${BLOCK_ONLY_CHAIN6}" || break
        done
        ip6tables -I INPUT 3 -p udp -j "${BLOCK_ONLY_CHAIN6}"
    fi
}

extract_remote_ip_counts() {
    local state="$1"
    safe_cmd "ss -tn state ${state} | awk -v ports_re='${PORTS_REGEX}' 'NR>1 && \$3 ~ ports_re {remote=\$4; if (remote ~ /^\\[/) {sub(/^\\[/, \"\", remote); sub(/\\]:[0-9]+\$/, \"\", remote);} else {sub(/:[0-9]+\$/, \"\", remote);} print remote}' | sed '/^$/d' | sort | uniq -c | sort -nr"
}

extract_server_identifier_counts() {
    local log_tail_lines="$1"
    local ignore_re="$2"
    safe_cmd "tail -n ${log_tail_lines} ${PANEL_ACCESS_LOG} 2>/dev/null | awk -v ignore_re='${ignore_re}' 'NF >= 7 { path=\$7; gsub(/\\/+/, \"/\", path); if (path !~ ignore_re && match(path, /^\\/api\\/client\\/servers\\/([^\\/\\?]+)/, parts)) print parts[1]; }' | sed '/^$/d' | sort | uniq -c | sort -nr"
}

extract_server_identifier_ip_stats() {
    local log_tail_lines="$1"
    local ignore_re="$2"
    safe_cmd "tail -n ${log_tail_lines} ${PANEL_ACCESS_LOG} 2>/dev/null | awk -v ignore_re='${ignore_re}' '
        NF >= 7 {
            ip=\$1; path=\$7;
            gsub(/\/+/, "/", path);
            if (path ~ ignore_re) next;
            gsub(/,.*/, \"\", ip);
            gsub(/^\\[/, \"\", ip);
            gsub(/\\]$/, \"\", ip);
            if (match(path, /^\\/api\\/client\\/servers\\/([^\\/\\?]+)/, parts)) {
                id=parts[1];
                cnt[id]++;
                key=id SUBSEP ip;
                if (!(key in seen)) {
                    seen[key]=1;
                    uniq[id]++;
                }
            }
        }
        END {
            for (id in cnt) {
                printf \"%s\\t%s\\t%s\\n\", id, cnt[id]+0, uniq[id]+0;
            }
        }' | sed '/^$/d' | sort"
}

extract_probe_ip_counts() {
    local log_tail_lines="$1"
    local probe_re="$2"
    safe_cmd "tail -n ${log_tail_lines} ${PANEL_ACCESS_LOG} 2>/dev/null | awk -v probe_re='${probe_re}' 'NF >= 7 { path=\$7; gsub(/\\/+/, \"/\", path); if (path ~ probe_re) print \$1 }' | sed 's/,.*//; s/\\[//g; s/\\]//g' | sed '/^$/d' | sort | uniq -c | sort -nr"
}

extract_sqli_probe_ip_counts() {
    local log_tail_lines="$1"
    safe_cmd "tail -n ${log_tail_lines} /var/log/nginx/pteroprotect.sqli.log 2>/dev/null | awk 'NF >= 1 {print \$1}' | sed 's/,.*//; s/\\[//g; s/\\]//g' | sed '/^$/d' | sort | uniq -c | sort -nr"
}

extract_limiter_ip_counts() {
    local log_tail_lines="$1"
    safe_cmd "tail -n ${log_tail_lines} /var/log/nginx/pterodactyl.app-error.log 2>/dev/null | awk '/limiting requests|limiting connections/ { if (match(\$0, /client: ([0-9A-Fa-f:.]+)/, m)) print m[1] }' | sed '/^$/d' | sort | uniq -c | sort -nr"
}

extract_access_limiter_ip_counts() {
    local log_tail_lines="$1"
    local ignore_re="$2"
    safe_cmd "tail -n ${log_tail_lines} ${PANEL_ACCESS_LOG} 2>/dev/null | awk -v ignore_re='${ignore_re}' 'NF >= 9 { ip=\$1; path=\$7; status=\$9; gsub(/\/+/, \"/\", path); if (path ~ ignore_re) next; if (status ~ /^(429|461|463)$/) print ip }' | sed 's/,.*//; s/\[//g; s/\]//g' | sed '/^$/d' | sort | uniq -c | sort -nr"
}

merge_ip_count_sets() {
    awk '
        NF >= 2 {
            count=$1 + 0;
            ip=$2;
            if (ip != "") totals[ip] += count;
        }
        END {
            for (ip in totals) print totals[ip], ip;
        }
    ' | sort -nr
}

extract_bad_token_ip_counts() {
    local log_tail_lines="$1"
    local path_re="$2"
    local status_re="$3"
    safe_cmd "tail -n ${log_tail_lines} ${PANEL_ACCESS_LOG} 2>/dev/null | awk -v path_re='${path_re}' -v status_re='${status_re}' 'NF >= 9 { path=\$7; gsub(/\\/+/, \"/\", path); if (path ~ path_re && \$9 ~ status_re) print \$1 }' | sed 's/,.*//; s/\\[//g; s/\\]//g' | sed '/^$/d' | sort | uniq -c | sort -nr"
}

extract_behavior_ip_stats() {
    local log_tail_lines="$1"
    local ignore_re="$2"
    safe_cmd "tail -n ${log_tail_lines} ${PANEL_ACCESS_LOG} 2>/dev/null | awk -v ignore_re='${ignore_re}' '
        NF >= 7 {
            ip=\$1; path=\$7;
            gsub(/\/+/, "/", path);
            if (path ~ ignore_re) next;
            gsub(/,.*/, \"\", ip);
            gsub(/^\\[/, \"\", ip);
            gsub(/\\]$/, \"\", ip);
            count[ip]++;
            key=ip SUBSEP path;
            if (!(key in seen_path)) {
                seen_path[key]=1;
                uniq_path[ip]++;
            }
            if (prev_path[ip] != \"\" && path != prev_path[ip]) {
                transitions[ip]++;
            }
            if (path == prev_path[ip]) {
                streak[ip]++;
            } else {
                streak[ip]=1;
                prev_path[ip]=path;
            }
            if (streak[ip] > max_streak[ip]) max_streak[ip]=streak[ip];
        }
        END {
            for (ip in count) {
                printf \"%s\\t%s\\t%s\\t%s\\t%s\\n\", ip, count[ip]+0, uniq_path[ip]+0, transitions[ip]+0, max_streak[ip]+0;
            }
        }' | sed '/^$/d'"
}

extract_path_swarm_stats() {
    local log_tail_lines="$1"
    local ignore_re="$2"
    safe_cmd "tail -n ${log_tail_lines} ${PANEL_ACCESS_LOG} 2>/dev/null | awk -v ignore_re='${ignore_re}' '
        NF >= 7 {
            ip=\$1; path=\$7;
            gsub(/\/+/, "/", path);
            if (path ~ ignore_re) next;
            gsub(/,.*/, \"\", ip);
            gsub(/^\\[/, \"\", ip);
            gsub(/\\]$/, \"\", ip);
            gsub(/[?].*$/, \"\", path);
            gsub(/\\/api\\/client\\/servers\\/[^\\/]+\\//, \"/api/client/servers/:id/\", path);
            gsub(/\\/api\\/application\\/servers\\/[0-9]+/, \"/api/application/servers/:id\", path);
            count[path]++;
            key=path SUBSEP ip;
            if (!(key in seen)) {
                seen[key]=1;
                uniq[path]++;
            }
            ip_count[key]++;
        }
        END {
            for (path in count) {
                printf \"PATH\\t%s\\t%s\\t%s\\n\", path, count[path]+0, uniq[path]+0;
            }
            for (key in ip_count) {
                split(key, a, SUBSEP);
                printf \"IP\\t%s\\t%s\\t%s\\n\", a[1], a[2], ip_count[key]+0;
            }
        }' | sed '/^$/d'"
}

extract_path_error_swarm_stats() {
    local log_tail_lines="$1"
    local ignore_re="$2"
    local status_re="$3"
    local path_re="${4:-.*}"
    safe_cmd "tail -n ${log_tail_lines} ${PANEL_ACCESS_LOG} 2>/dev/null | awk -v ignore_re='${ignore_re}' -v status_re='${status_re}' -v path_re='${path_re}' '
        NF >= 9 {
            ip=\$1; path=\$7; status=\$9;
            gsub(/\/+/, \"/\", path);
            if (path ~ ignore_re) next;
            if (status !~ status_re) next;
            if (path_re != \"\" && path !~ path_re) next;
            gsub(/,.*/, \"\", ip);
            gsub(/^\[/, \"\", ip);
            gsub(/\]$/, \"\", ip);
            gsub(/[?].*$/, \"\", path);
            gsub(/\/api\/client\/servers\/[^\/]+\//, \"/api/client/servers/:id/\", path);
            gsub(/\/api\/application\/servers\/[0-9]+/, \"/api/application/servers/:id\", path);
            count[path]++;
            key=path SUBSEP ip;
            if (!(key in seen)) {
                seen[key]=1;
                uniq[path]++;
            }
            ip_count[key]++;
        }
        END {
            for (path in count) {
                printf \"PATH\t%s\t%s\t%s\n\", path, count[path]+0, uniq[path]+0;
            }
            for (key in ip_count) {
                split(key, a, SUBSEP);
                printf \"IP\t%s\t%s\t%s\n\", a[1], a[2], ip_count[key]+0;
            }
        }' | sed '/^$/d'"
}

extract_l7_fingerprint_stats() {
    local log_tail_lines="$1"
    local ignore_re="$2"
    safe_cmd "tail -n ${log_tail_lines} ${PANEL_ACCESS_LOG} 2>/dev/null | awk -v ignore_re='${ignore_re}' '
        function norm_path(path) {
            gsub(/\\/+/, \"/\", path);
            sub(/[?].*$/, \"\", path);
            gsub(/\\/api\\/client\\/servers\\/[^\\/]+/, \"/api/client/servers/:id\", path);
            gsub(/\\/api\\/application\\/servers\\/[0-9]+/, \"/api/application/servers/:id\", path);
            gsub(/[0-9a-fA-F-]{24,}/, \":token\", path);
            return path;
        }
        function ua_family(ua, low) {
            low = tolower(ua);
            if (low ~ /curl|wget|python|aiohttp|httpx|go-http|java|okhttp|node-fetch|axios/) return \"script\";
            if (low ~ /bot|spider|crawler|scanner|sqlmap|nikto/) return \"bot\";
            if (low ~ /mozilla|chrome|safari|firefox|edge/) return \"browser\";
            if (ua == \"\" || ua == \"-\") return \"none\";
            return \"other\";
        }
        function status_family(status) {
            if (status ~ /^[0-9][0-9][0-9]$/) return substr(status, 1, 1) \"xx\";
            return \"unk\";
        }
        {
            split($0, q, \"\\\"\");
            if (length(q[2]) == 0) next;
            split(q[2], req, \" \");
            method=req[1]; path=req[2];
            if (method == \"\" || path == \"\") next;
            path=norm_path(path);
            if (path ~ ignore_re) next;
            status=\"0\";
            split(q[3], tail, \" \");
            for (i in tail) {
                if (tail[i] ~ /^[0-9][0-9][0-9]$/) { status=tail[i]; break; }
            }
            ip=$1;
            gsub(/,.*/, \"\", ip);
            gsub(/^\\[/, \"\", ip);
            gsub(/\\]$/, \"\", ip);
            ua=q[6];
            key=method \"|\" path \"|\" status_family(status) \"|\" ua_family(ua);
            count[key]++;
            if (status ~ /^(429|499|5[0-9][0-9])$/) errors[key]++;
            ipkey=key SUBSEP ip;
            if (!(ipkey in seen_ip)) {
                seen_ip[ipkey]=1;
                uniq[key]++;
            }
            ip_count[ipkey]++;
        }
        END {
            for (key in count) {
                printf \"FP\\t%s\\t%s\\t%s\\t%s\\n\", key, count[key]+0, uniq[key]+0, errors[key]+0;
            }
            for (ipkey in ip_count) {
                split(ipkey, parts, SUBSEP);
                printf \"IP\\t%s\\t%s\\t%s\\n\", parts[1], parts[2], ip_count[ipkey]+0;
            }
        }' | sed '/^$/d'"
}

extract_service_pulse_count() {
    local log_tail_lines="$1"
    local service_re="$2"
    safe_cmd "tail -n ${log_tail_lines} ${PANEL_ACCESS_LOG} 2>/dev/null | awk -v service_re='${service_re}' 'NF >= 7 { path=\$7; gsub(/\\/+/, \"/\", path); if (path ~ service_re) count++ } END {print count+0}'"
}

update_heavy_hitter_state() {
    local family="$1"
    local rows="$2"
    local now tmp_file max_keys
    now="$(date +%s)"
    max_keys="${HEAVY_HITTER_MAX_KEYS:-2048}"
    [[ "${max_keys}" =~ ^[0-9]+$ ]] || max_keys=2048
    (( max_keys >= 128 )) || max_keys=128
    tmp_file="${HEAVY_HITTER_FILE}.tmp"

    awk -F '\t' -v now="${now}" -v family="${family}" '
        NF >= 4 && now - $4 <= 3600 && $1 != family { print $0 }
    ' "${HEAVY_HITTER_FILE}" 2>/dev/null > "${tmp_file}" || true

    while read -r line; do
        [[ -z "${line}" ]] && continue
        local count key
        count="$(awk '{print $1}' <<< "${line}")"
        key="$(awk '{print $2}' <<< "${line}")"
        [[ "${count}" =~ ^[0-9]+$ ]] || continue
        [[ -n "${key}" ]] || continue
        printf '%s\t%s\t%s\t%s\n' "${family}" "${key}" "${count}" "${now}" >> "${tmp_file}"
    done <<< "${rows}"

    tail -n "${max_keys}" "${tmp_file}" > "${tmp_file}.tail" 2>/dev/null || true
    mv "${tmp_file}.tail" "${HEAVY_HITTER_FILE}"
    rm -f "${tmp_file}" >/dev/null 2>&1 || true
}

update_path_heavy_hitter_state() {
    local rows="$1"
    local now tmp_file max_keys
    now="$(date +%s)"
    max_keys="${HEAVY_HITTER_MAX_KEYS:-2048}"
    [[ "${max_keys}" =~ ^[0-9]+$ ]] || max_keys=2048
    (( max_keys >= 128 )) || max_keys=128
    tmp_file="${HEAVY_HITTER_FILE}.tmp"

    awk -F '\t' -v now="${now}" '
        NF >= 4 && now - $4 <= 3600 && $1 != "path" { print $0 }
    ' "${HEAVY_HITTER_FILE}" 2>/dev/null > "${tmp_file}" || true

    while IFS=$'\t' read -r kind path req uniq; do
        [[ "${kind}" == "PATH" ]] || continue
        [[ -n "${path}" ]] || continue
        [[ "${req}" =~ ^[0-9]+$ ]] || continue
        [[ "${uniq}" =~ ^[0-9]+$ ]] || uniq=0
        printf 'path\t%s\t%s/%s\t%s\n' "${path}" "${req}" "${uniq}" "${now}" >> "${tmp_file}"
    done <<< "${rows}"

    tail -n "${max_keys}" "${tmp_file}" > "${tmp_file}.tail" 2>/dev/null || true
    mv "${tmp_file}.tail" "${HEAVY_HITTER_FILE}"
    rm -f "${tmp_file}" >/dev/null 2>&1 || true
}

heavy_hitter_previous_count() {
    local family="$1"
    local key="$2"
    awk -F '\t' -v family="${family}" -v key="${key}" '
        $1 == family && $2 == key {
            split($3, parts, "/");
            value = parts[1] + 0;
            if (value > best) best = value;
        }
        END { print best + 0 }
    ' "${HEAVY_HITTER_FILE}" 2>/dev/null || printf '0'
}

fingerprint_baseline_value() {
    local fp="$1"
    awk -F '\t' -v fp="${fp}" '$1 == fp {print $2; exit}' "${FINGERPRINT_BASELINE_FILE}" 2>/dev/null || printf '0'
}

update_fingerprint_baseline() {
    local stats="$1"
    local now tmp_file
    now="$(date +%s)"
    tmp_file="${FINGERPRINT_BASELINE_FILE}.tmp"

    awk -F '\t' -v now="${now}" '
        NF >= 5 && now - $5 <= 604800 { print $0 }
    ' "${FINGERPRINT_BASELINE_FILE}" 2>/dev/null > "${tmp_file}" || true

    while IFS=$'\t' read -r kind fp count uniq errors; do
        [[ "${kind}" == "FP" ]] || continue
        [[ -n "${fp}" ]] || continue
        [[ "${count}" =~ ^[0-9]+$ ]] || continue
        local prev samples next cap old_row old_errors
        old_row="$(awk -F '\t' -v fp="${fp}" '$1 == fp {print $0; exit}' "${FINGERPRINT_BASELINE_FILE}" 2>/dev/null || true)"
        prev=0; samples=0; old_errors=0
        if [[ -n "${old_row}" ]]; then
            IFS=$'\t' read -r _fp prev samples _old_ts old_errors <<< "${old_row}"
        fi
        [[ "${prev}" =~ ^[0-9]+$ ]] || prev=0
        [[ "${samples}" =~ ^[0-9]+$ ]] || samples=0
        [[ "${old_errors}" =~ ^[0-9]+$ ]] || old_errors=0
        cap=$(( prev > 0 ? prev * FINGERPRINT_BASELINE_OUTLIER_FACTOR : count ))
        if (( cap > 0 && count > cap )); then
            count="${cap}"
        fi
        if (( prev <= 0 )); then
            next="${count}"
        else
            next=$(( (prev * (100 - FINGERPRINT_BASELINE_ALPHA_PCT) + count * FINGERPRINT_BASELINE_ALPHA_PCT) / 100 ))
            if (( next < 1 )); then next=1; fi
        fi
        samples=$(( samples + 1 ))
        awk -F '\t' -v fp="${fp}" '$1 != fp {print $0}' "${tmp_file}" > "${tmp_file}.new" 2>/dev/null || true
        mv "${tmp_file}.new" "${tmp_file}"
        printf '%s\t%s\t%s\t%s\t%s\n' "${fp}" "${next}" "${samples}" "${now}" "${errors}" >> "${tmp_file}"
    done <<< "${stats}"

    mv "${tmp_file}" "${FINGERPRINT_BASELINE_FILE}"
}

trim_attack_rules() {
    local now tmp_file
    now="$(date +%s)"
    tmp_file="${ATTACK_RULE_FILE}.tmp"
    awk -F '\t' -v now="${now}" 'NF >= 6 && $5 > now {print $0}' "${ATTACK_RULE_FILE}" 2>/dev/null > "${tmp_file}" || true
    mv "${tmp_file}" "${ATTACK_RULE_FILE}"
}

set_attack_rule() {
    local fp="$1"
    local confidence="$2"
    local impact="$3"
    local reason="$4"
    local ttl="$5"
    local now until tmp_file
    now="$(date +%s)"
    [[ "${ttl}" =~ ^[0-9]+$ ]] || ttl="${FINGERPRINT_RULE_TTL_SEC:-180}"
    until=$(( now + ttl ))
    trim_attack_rules
    tmp_file="${ATTACK_RULE_FILE}.tmp"
    awk -F '\t' -v fp="${fp}" '$1 != fp {print $0}' "${ATTACK_RULE_FILE}" 2>/dev/null > "${tmp_file}" || true
    printf '%s\t%s\t%s\t%s\t%s\t%s\n' "${fp}" "${confidence}" "${impact}" "${reason}" "${until}" "${now}" >> "${tmp_file}"
    mv "${tmp_file}" "${ATTACK_RULE_FILE}"
    printf '[attack-rule] fp=%s confidence=%s impact=%s ttl=%s reason=%s\n' "${fp}" "${confidence}" "${impact}" "${ttl}" "${reason}" >> "${LOG_FILE}"
    printf '[attack-rule] fp=%s confidence=%s impact=%s ttl=%s reason=%s\n' "${fp}" "${confidence}" "${impact}" "${ttl}" "${reason}" >> "${LATEST_FILE}"
}

update_tenant_history() {
    local owner_id="$1"
    local ts="$2"
    local count="$3"
    local tmp_file="${TENANT_HISTORY_FILE}.tmp"

    awk -F '\t' -v keep_after="$(( ts - OWNER_QUARANTINE_WINDOW_SEC ))" -v owner_id="${owner_id}" '
        NF >= 3 && $1 != owner_id && $2 >= keep_after { print $0 }
    ' "${TENANT_HISTORY_FILE}" 2>/dev/null > "${tmp_file}" || true

    printf '%s\t%s\t%s\n' "${owner_id}" "${ts}" "${count}" >> "${tmp_file}"
    mv "${tmp_file}" "${TENANT_HISTORY_FILE}"
}

next_owner_quarantine_count() {
    local owner_id="$1"
    local now previous_ts previous_count new_count
    now="$(date +%s)"
    previous_ts=0
    previous_count=0

    if [[ -f "${TENANT_HISTORY_FILE}" ]]; then
        while IFS=$'\t' read -r hist_owner hist_ts hist_count; do
            [[ "${hist_owner:-}" == "${owner_id}" ]] || continue
            previous_ts="${hist_ts:-0}"
            previous_count="${hist_count:-0}"
            break
        done < "${TENANT_HISTORY_FILE}"
    fi

    if [[ "${previous_ts}" =~ ^[0-9]+$ ]] && (( now - previous_ts <= OWNER_QUARANTINE_WINDOW_SEC )); then
        new_count=$(( previous_count + 1 ))
    else
        new_count=1
    fi

    update_tenant_history "${owner_id}" "${now}" "${new_count}"
    printf '%s' "${new_count}"
}

suspend_server_id() {
    local server_id="$1"
    local reason="${2:-tenant-quarantine}"
    [[ -n "${server_id}" ]] || return 1
    guard_suspend_server_id "${server_id}" "${reason}"
}

quarantine_owner_servers() {
    local owner_id="$1"
    local reason="$2"
    local server_id

    if [[ "${SELF_DDOS_QUARANTINE_DRY_RUN:-0}" == "1" ]]; then
        printf '[owner-quarantine-dry-run] owner=%s reason=%s\n' "${owner_id}" "${reason}" >> "${LOG_FILE}"
        printf '[owner-quarantine-dry-run] owner=%s reason=%s\n' "${owner_id}" "${reason}" >> "${LATEST_FILE}"
        return 0
    fi

    while read -r server_id; do
        [[ -z "${server_id}" ]] && continue
        suspend_server_id "${server_id}" "${reason}" || true
        printf '[tenant-quarantine] owner=%s suspended_server=%s reason=%s\n' "${owner_id}" "${server_id}" "${reason}" >> "${LOG_FILE}"
    done < <(mysql_exec "SELECT id FROM servers WHERE owner_id = ${owner_id} AND (status IS NULL OR status != 'suspended');")
}

trim_owner_locks() {
    local now tmp_file
    now="$(date +%s)"
    tmp_file="${OWNER_LOCK_FILE}.tmp"
    awk -F '\t' -v now="${now}" '
        NF >= 3 {
            owner=$1; until_ts=$2; reason=$3;
            if (owner ~ /^[0-9]+$/ && until_ts ~ /^[0-9]+$/ && until_ts > now) {
                print owner "\t" until_ts "\t" reason;
            }
        }
    ' "${OWNER_LOCK_FILE}" 2>/dev/null > "${tmp_file}" || true
    mv "${tmp_file}" "${OWNER_LOCK_FILE}"
}

set_owner_lock() {
    local owner_id="$1"
    local reason="$2"
    local ttl="$3"
    local now until_ts tmp_file

    [[ "${owner_id}" =~ ^[0-9]+$ ]] || return 0
    [[ "${ttl}" =~ ^[0-9]+$ ]] || ttl=86400
    if (( ttl < 60 )); then ttl=60; fi
    now="$(date +%s)"
    until_ts=$(( now + ttl ))
    tmp_file="${OWNER_LOCK_FILE}.tmp"

    trim_owner_locks
    awk -F '\t' -v owner="${owner_id}" '
        NF >= 3 && $1 != owner { print $0 }
    ' "${OWNER_LOCK_FILE}" 2>/dev/null > "${tmp_file}" || true
    printf '%s\t%s\t%s\n' "${owner_id}" "${until_ts}" "${reason}" >> "${tmp_file}"
    mv "${tmp_file}" "${OWNER_LOCK_FILE}"
    printf '[owner-lock] owner=%s until=%s ttl=%s reason=%s\n' "${owner_id}" "${until_ts}" "${ttl}" "${reason}" >> "${LOG_FILE}"
    printf '[owner-lock] owner=%s until=%s ttl=%s reason=%s\n' "${owner_id}" "${until_ts}" "${ttl}" "${reason}" >> "${LATEST_FILE}"
}

is_owner_locked() {
    local owner_id="$1"
    local now until_ts
    [[ "${owner_id}" =~ ^[0-9]+$ ]] || return 1
    now="$(date +%s)"
    until_ts="$(awk -F '\t' -v owner="${owner_id}" '$1 == owner {print $2; exit}' "${OWNER_LOCK_FILE}" 2>/dev/null || true)"
    [[ "${until_ts}" =~ ^[0-9]+$ ]] || return 1
    (( until_ts > now ))
}

stop_server_containers_by_uuid() {
    local server_uuid="$1"
    local cid
    [[ -n "${server_uuid}" ]] || return 0

    while read -r cid; do
        [[ -n "${cid}" ]] || continue
        docker rm -f "${cid}" >/dev/null 2>&1 || true
        printf '[container-kill] uuid=%s cid=%s\n' "${server_uuid}" "${cid}" >> "${LOG_FILE}"
        printf '[container-kill] uuid=%s cid=%s\n' "${server_uuid}" "${cid}" >> "${LATEST_FILE}"
    done < <(docker ps -aq --filter "label=service_uuid=${server_uuid}" 2>/dev/null)

    while read -r cid; do
        [[ -n "${cid}" ]] || continue
        docker rm -f "${cid}" >/dev/null 2>&1 || true
        printf '[container-kill] uuid=%s cid=%s source=name\n' "${server_uuid}" "${cid}" >> "${LOG_FILE}"
        printf '[container-kill] uuid=%s cid=%s source=name\n' "${server_uuid}" "${cid}" >> "${LATEST_FILE}"
    done < <(docker ps -aq --filter "name=${server_uuid}" 2>/dev/null)
}

has_running_container_for_uuid() {
    local server_uuid="$1"
    [[ -n "${server_uuid}" ]] || return 1

    if docker ps -q --filter "label=service_uuid=${server_uuid}" 2>/dev/null | grep -q .; then
        return 0
    fi
    if docker ps -q --filter "name=${server_uuid}" 2>/dev/null | grep -q .; then
        return 0
    fi
    return 1
}

quarantine_server_volume() {
    local server_uuid="$1"
    local volume_root quarantine_base quarantine_dir_name quarantine_root moved_count
    local file rel dest
    [[ -n "${server_uuid}" ]] || return 0
    volume_root="$(read_runtime_setting volumes /var/lib/pterodactyl/volumes)"
    volume_root="${volume_root%/}/${server_uuid}"
    [[ -d "${volume_root}" ]] || return 0
    quarantine_base="$(read_runtime_setting quarantine_root /pteroprotect/quarantine)"
    quarantine_dir_name="$(read_runtime_setting quarantine_dir_name .dann_quarantine)"
    quarantine_base="${quarantine_base%/}"
    quarantine_dir_name="${quarantine_dir_name#/}"
    [[ -n "${quarantine_base}" && -n "${quarantine_dir_name}" ]] || return 0
    quarantine_root="${quarantine_base}/${server_uuid}/${quarantine_dir_name}"
    mkdir -p "${quarantine_root}" >/dev/null 2>&1 || true
    moved_count=0

    while IFS= read -r -d '' file; do
        [[ -f "${file}" ]] || continue
        rel="${file#${volume_root}/}"
        dest="${quarantine_root}/${rel}.quarantined"
        mkdir -p "$(dirname "${dest}")" >/dev/null 2>&1 || true
        mv -f "${file}" "${dest}" 2>/dev/null || continue
        moved_count=$(( moved_count + 1 ))
    done < <(find "${volume_root}" -maxdepth 3 \( -path "${volume_root}/.dann_quarantine" -o -path "${volume_root}/${quarantine_dir_name}" \) -prune -o -type f \
        \( -iname "spiker.js" -o -iname "*flood*" -o -iname "*ddos*" -o -iname "*stress*" -o -iname "*attack*" -o -iname "*udp*" -o -iname "*tcp*" \) \
        -print0 2>/dev/null)

    while IFS= read -r -d '' file; do
        [[ -f "${file}" ]] || continue
        rel="${file#${volume_root}/}"
        dest="${quarantine_root}/${rel}.quarantined"
        mkdir -p "$(dirname "${dest}")" >/dev/null 2>&1 || true
        mv -f "${file}" "${dest}" 2>/dev/null || continue
        moved_count=$(( moved_count + 1 ))
    done < <(find "${volume_root}" -maxdepth 2 \( -path "${volume_root}/.dann_quarantine" -o -path "${volume_root}/${quarantine_dir_name}" \) -prune -o -type f \
        \( -name "*.js" -o -name "*.sh" -o -name "*.py" -o -name "*.php" \) -size +128k -print0 2>/dev/null)

    if (( moved_count > 0 )); then
        printf '[volume-quarantine] uuid=%s moved=%s dir=%s\n' "${server_uuid}" "${moved_count}" "${quarantine_root}" >> "${LOG_FILE}"
        printf '[volume-quarantine] uuid=%s moved=%s dir=%s\n' "${server_uuid}" "${moved_count}" "${quarantine_root}" >> "${LATEST_FILE}"
    fi
}

enforce_locked_owners() {
    local now owner_id until_ts reason server_id server_uuid
    now="$(date +%s)"
    trim_owner_locks
    if [[ "${SELF_DDOS_QUARANTINE_DRY_RUN:-0}" == "1" ]]; then
        return 0
    fi

    while IFS=$'\t' read -r owner_id until_ts reason; do
        [[ "${owner_id:-}" =~ ^[0-9]+$ ]] || continue
        [[ "${until_ts:-}" =~ ^[0-9]+$ ]] || continue
        (( until_ts > now )) || continue

        while IFS=$'\t' read -r server_id server_uuid; do
            [[ -n "${server_id}" ]] || continue
            if ! has_running_container_for_uuid "${server_uuid}"; then
                printf '[owner-lock-skip-offline] owner=%s server=%s uuid=%s reason=%s\n' "${owner_id}" "${server_id}" "${server_uuid}" "${reason}" >> "${LOG_FILE}"
                printf '[owner-lock-skip-offline] owner=%s server=%s uuid=%s reason=%s\n' "${owner_id}" "${server_id}" "${server_uuid}" "${reason}" >> "${LATEST_FILE}"
                continue
            fi
            guard_suspend_server_id "${server_id}" "owner-lock:${reason}" || true
            stop_server_containers_by_uuid "${server_uuid}"
            quarantine_server_volume "${server_uuid}"
            printf '[owner-lock-enforce] owner=%s server=%s uuid=%s reason=%s\n' "${owner_id}" "${server_id}" "${server_uuid}" "${reason}" >> "${LOG_FILE}"
            printf '[owner-lock-enforce] owner=%s server=%s uuid=%s reason=%s\n' "${owner_id}" "${server_id}" "${server_uuid}" "${reason}" >> "${LATEST_FILE}"
        done < <(mysql_exec "SELECT id, uuid FROM servers WHERE owner_id = ${owner_id};")
    done < "${OWNER_LOCK_FILE}"
}

tenant_quarantine_evidence_ok() {
    local identifier="$1"
    local count="$2"
    local uniq="$3"
    local now safe_id tmp hits first_ts

    [[ "${uniq:-}" =~ ^[0-9]+$ ]] || uniq=0
    if (( uniq < SELF_DDOS_QUARANTINE_MIN_UNIQUE_IPS )); then
        return 1
    fi

    safe_id="$(printf '%s' "${identifier}" | tr -cd 'A-Za-z0-9_-')"
    [[ -n "${safe_id}" ]] || return 1
    now="$(date +%s)"
    tmp="${TENANT_EVIDENCE_FILE}.tmp"

    # SEC-003: destructive tenant quarantine needs repeated evidence across
    # windows, not a single noisy request-count sample.
    awk -F $'\t' -v now="${now}" -v window="${SELF_DDOS_QUARANTINE_WINDOW_SEC}" \
        'NF >= 2 && $2 ~ /^[0-9]+$/ && (now - $2) <= window' \
        "${TENANT_EVIDENCE_FILE}" > "${tmp}" 2>/dev/null || : > "${tmp}"
    printf '%s\t%s\t%s\t%s\n' "${safe_id}" "${now}" "${count}" "${uniq}" >> "${tmp}"
    mv "${tmp}" "${TENANT_EVIDENCE_FILE}"

    hits="$(awk -F $'\t' -v id="${safe_id}" '$1 == id { n++ } END { print n + 0 }' "${TENANT_EVIDENCE_FILE}" 2>/dev/null || echo 0)"
    [[ "${hits}" =~ ^[0-9]+$ ]] || hits=0
    (( hits >= SELF_DDOS_QUARANTINE_MIN_WINDOWS )) || return 1

    first_ts="$(awk -F $'\t' -v id="${safe_id}" '$1 == id { print $2; exit }' "${TENANT_EVIDENCE_FILE}" 2>/dev/null || echo "${now}")"
    [[ "${first_ts}" =~ ^[0-9]+$ ]] || first_ts="${now}"
    (( (now - first_ts) >= SELF_DDOS_QUARANTINE_MIN_SPAN_SEC ))
}

quarantine_server_identifier() {
    local identifier="$1"
    local request_count="$2"
    local unique_ips="${3:-0}"
    local row server_id owner_id server_uuid server_name server_status owner_hits
    local safe_identifier

    [[ "${SELF_DDOS_QUARANTINE_ENABLED}" == "1" ]] || return 0
    if [[ "${SELF_DDOS_QUARANTINE_DRY_RUN}" == "1" ]]; then
        printf '[tenant-quarantine-dry-run] identifier=%s requests=%s unique_ips=%s\n' "${identifier}" "${request_count}" "${unique_ips}" >> "${LOG_FILE}"
        printf '[tenant-quarantine-dry-run] identifier=%s requests=%s unique_ips=%s\n' "${identifier}" "${request_count}" "${unique_ips}" >> "${LATEST_FILE}"
        return 0
    fi
    if ! tenant_quarantine_evidence_ok "${identifier}" "${request_count}" "${unique_ips}"; then
        return 0
    fi
    safe_identifier="$(mysql_escape_literal "${identifier}")"
    row="$(mysql_exec "SELECT id, owner_id, uuid, name, COALESCE(status,'') FROM servers WHERE uuidShort = '${safe_identifier}' OR uuid = '${safe_identifier}' LIMIT 1;" | head -n 1)"
    [[ -n "${row}" ]] || return 0

    IFS=$'\t' read -r server_id owner_id server_uuid server_name server_status <<< "${row}"
    [[ -n "${server_id}" && -n "${owner_id}" ]] || return 0

    if ! has_running_container_for_uuid "${server_uuid}"; then
        printf '[self-ddos-skip-offline] server=%s owner=%s uuid=%s identifier=%s requests=%s\n' "${server_id}" "${owner_id}" "${server_uuid}" "${identifier}" "${request_count}" >> "${LOG_FILE}"
        printf '[self-ddos-skip-offline] server=%s owner=%s uuid=%s identifier=%s requests=%s\n' "${server_id}" "${owner_id}" "${server_uuid}" "${identifier}" "${request_count}" >> "${LATEST_FILE}"
        return 0
    fi

    if [[ "${server_status}" != "suspended" ]]; then
        guard_suspend_server_id "${server_id}" "self-ddos:${identifier}:${request_count}" || true
        printf '[tenant-quarantine] server=%s owner=%s identifier=%s requests=%s action=guard-suspend\n' "${server_id}" "${owner_id}" "${identifier}" "${request_count}" >> "${LOG_FILE}"
        printf '[tenant-quarantine] server=%s owner=%s identifier=%s requests=%s action=guard-suspend\n' "${server_id}" "${owner_id}" "${identifier}" "${request_count}" >> "${LATEST_FILE}"
    fi

    stop_server_containers_by_uuid "${server_uuid}"
    quarantine_server_volume "${server_uuid}"

    owner_hits="$(next_owner_quarantine_count "${owner_id}")"
    if [[ "${OWNER_LOCK_ENABLED:-1}" == "1" ]] && (( owner_hits >= OWNER_LOCK_HITS_THRESHOLD )); then
        set_owner_lock "${owner_id}" "self-ddos:${identifier}:${request_count}" "${OWNER_LOCK_TTL_SEC}"
    fi
    if (( owner_hits >= OWNER_QUARANTINE_THRESHOLD )); then
        quarantine_owner_servers "${owner_id}" "repeat-self-ddos:${identifier}:${request_count}"
    fi
}

detect_and_block_offenders() {
    local syn_global="$1"
    local syn_counts="$2"
    local est_counts="$3"
    local access_counts="$4"
    local block_ttl="$5"
    local global_threshold="$6"
    local syn_per_ip_threshold="$7"
    local established_per_ip_threshold="$8"
    local access_per_window_threshold="$9"
    local line count ip syn_threshold est_threshold access_threshold
    local candidate_file signals hard_syn hard_est hard_http trust_mul hard_syn_local hard_est_local hard_http_local
    local behavior_row b_req b_uniq b_tr b_streak human_nav bot_nav
    local syn_hits_file est_hits_file http_hits_file
    local top_est top_http overload_fast_enabled overload_fast_factor overload_fast_bot_factor overload_state
    local fast_syn_threshold fast_est_threshold fast_http_threshold
    local global_http_overload normal_http_threshold

    if [[ "${DYNAMIC_BLOCK_ENABLED}" != "1" ]]; then
        return 0
    fi

    overload_fast_enabled="${OVERLOAD_FAST_BAN_ENABLED:-1}"
    overload_fast_factor="${OVERLOAD_FAST_BAN_FACTOR_PCT:-70}"
    overload_fast_bot_factor="${OVERLOAD_FAST_BAN_BOT_FACTOR_PCT:-50}"
    [[ "${overload_fast_factor}" =~ ^[0-9]+$ ]] || overload_fast_factor=130
    [[ "${overload_fast_bot_factor}" =~ ^[0-9]+$ ]] || overload_fast_bot_factor=50
    if (( overload_fast_factor < 20 )); then overload_fast_factor=20; fi
    if (( overload_fast_factor > 300 )); then overload_fast_factor=300; fi
    if (( overload_fast_bot_factor < 10 )); then overload_fast_bot_factor=10; fi
    if (( overload_fast_bot_factor > 100 )); then overload_fast_bot_factor=100; fi
    overload_state=0
    global_http_overload=0
    normal_http_threshold="${access_per_window_threshold}"
    top_est="$(awk 'NF >= 1 {print $1; exit}' <<< "${est_counts}" 2>/dev/null || true)"
    top_http="$(awk 'NF >= 1 {print $1; exit}' <<< "${access_counts}" 2>/dev/null || true)"
    [[ "${top_est}" =~ ^[0-9]+$ ]] || top_est=0
    [[ "${top_http}" =~ ^[0-9]+$ ]] || top_http=0
    if [[ "${overload_fast_enabled}" == "1" ]]; then
        if [[ "${HTTP_OVERLOAD_TOTAL_WINDOW:-0}" =~ ^[0-9]+$ ]] && (( HTTP_OVERLOAD_TOTAL_WINDOW >= ${HTTP_GLOBAL_OVERLOAD_PER_WINDOW:-6000} )); then
            global_http_overload=1
        fi
        if (( syn_global >= global_threshold )) ||
           (( top_est >= established_per_ip_threshold * 2 )) ||
           (( top_http >= access_per_window_threshold * 2 )) ||
           (( global_http_overload == 1 )); then
            overload_state=1
        fi
    fi

    hard_syn=$(( syn_per_ip_threshold * CLEAR_THRESHOLD_HARD_MULTIPLIER ))
    hard_est=$(( established_per_ip_threshold * CLEAR_THRESHOLD_HARD_MULTIPLIER ))
    hard_http=$(( access_per_window_threshold * CLEAR_THRESHOLD_HARD_MULTIPLIER ))
    if (( hard_syn < syn_per_ip_threshold + 1 )); then hard_syn=$(( syn_per_ip_threshold + 1 )); fi
    if (( hard_est < established_per_ip_threshold + 1 )); then hard_est=$(( established_per_ip_threshold + 1 )); fi
    if (( hard_http < access_per_window_threshold + 1 )); then hard_http=$(( access_per_window_threshold + 1 )); fi

    candidate_file="$(mktemp)"
    syn_hits_file="$(mktemp)"
    est_hits_file="$(mktemp)"
    http_hits_file="$(mktemp)"

    while read -r line; do
        [[ -z "${line}" ]] && continue
        count="$(awk '{print $1}' <<< "${line}")"
        ip="$(awk '{print $2}' <<< "${line}")"
        [[ -z "${count}" || -z "${ip}" ]] && continue
        behavior_row="$(awk -F '\t' -v ip="${ip}" '$1 == ip {print $0; exit}' <<< "${BEHAVIOR_IP_STATS:-}" 2>/dev/null || true)"
        b_req=0; b_uniq=0; b_tr=0; b_streak=0; human_nav=0; bot_nav=0
        if [[ -n "${behavior_row}" ]]; then
            IFS=$'\t' read -r _ip b_req b_uniq b_tr b_streak <<< "${behavior_row}"
            [[ "${b_req}" =~ ^[0-9]+$ ]] || b_req=0
            [[ "${b_uniq}" =~ ^[0-9]+$ ]] || b_uniq=0
            [[ "${b_tr}" =~ ^[0-9]+$ ]] || b_tr=0
            [[ "${b_streak}" =~ ^[0-9]+$ ]] || b_streak=0
            if (( b_req >= 10 && b_uniq >= 4 && b_tr >= 3 && b_streak * 10 <= b_req * 8 )); then human_nav=1; fi
            if (( b_req >= 12 )) && (( b_uniq <= 1 || b_streak >= 18 )); then bot_nav=1; fi
        fi
        trust_mul="$(ip_trust_threshold_multiplier "${ip}")"
        [[ "${trust_mul}" =~ ^[0-9]+$ ]] || trust_mul=1
        syn_threshold="${syn_per_ip_threshold}"
        syn_threshold=$(( syn_threshold * trust_mul ))
        hard_syn_local=$(( hard_syn * trust_mul ))
        if (( human_nav == 1 )); then
            syn_threshold=$(( syn_threshold * 2 ))
            hard_syn_local=$(( hard_syn_local * 2 ))
        elif (( bot_nav == 1 )); then
            syn_threshold=$(( (syn_threshold + 1) / 2 ))
            hard_syn_local=$(( (hard_syn_local + 1) / 2 ))
        fi
        if is_recently_authenticated_ip "${ip}"; then
            syn_threshold=$(( syn_threshold * TRUSTED_LOGIN_THRESHOLD_MULTIPLIER ))
            hard_syn_local=$(( hard_syn_local * TRUSTED_LOGIN_THRESHOLD_MULTIPLIER ))
        fi
        fast_syn_threshold=$(( (syn_threshold * overload_fast_factor + 99) / 100 ))
        if (( fast_syn_threshold < 2 )); then fast_syn_threshold=2; fi
        if (( bot_nav == 1 )); then
            fast_syn_threshold=$(( (syn_threshold * overload_fast_bot_factor + 99) / 100 ))
            if (( fast_syn_threshold < 2 )); then fast_syn_threshold=2; fi
        fi
        if (( fast_syn_threshold < syn_threshold )); then fast_syn_threshold="${syn_threshold}"; fi
        if (( overload_state == 1 && count >= fast_syn_threshold )) && (( human_nav == 0 )) && (( trust_mul <= 1 || bot_nav == 1 )); then
            add_ipset_block "${ip}" "syn-recv-overload-fast:${count}/${syn_global}" "${block_ttl}"
        elif (( syn_global >= global_threshold && count >= hard_syn_local )); then
            add_ipset_block "${ip}" "syn-recv-hard:${count}/${syn_global}" "${block_ttl}"
        elif (( syn_global >= global_threshold && count >= syn_threshold )); then
            printf '%s\n' "${ip}" >> "${syn_hits_file}"
            printf '%s\tsyn-recv:%s/%s\n' "${ip}" "${count}" "${syn_global}" >> "${candidate_file}"
        fi
    done <<< "${syn_counts}"

    while read -r line; do
        [[ -z "${line}" ]] && continue
        count="$(awk '{print $1}' <<< "${line}")"
        ip="$(awk '{print $2}' <<< "${line}")"
        [[ -z "${count}" || -z "${ip}" ]] && continue
        behavior_row="$(awk -F '\t' -v ip="${ip}" '$1 == ip {print $0; exit}' <<< "${BEHAVIOR_IP_STATS:-}" 2>/dev/null || true)"
        b_req=0; b_uniq=0; b_tr=0; b_streak=0; human_nav=0; bot_nav=0
        if [[ -n "${behavior_row}" ]]; then
            IFS=$'\t' read -r _ip b_req b_uniq b_tr b_streak <<< "${behavior_row}"
            [[ "${b_req}" =~ ^[0-9]+$ ]] || b_req=0
            [[ "${b_uniq}" =~ ^[0-9]+$ ]] || b_uniq=0
            [[ "${b_tr}" =~ ^[0-9]+$ ]] || b_tr=0
            [[ "${b_streak}" =~ ^[0-9]+$ ]] || b_streak=0
            if (( b_req >= 10 && b_uniq >= 4 && b_tr >= 3 && b_streak * 10 <= b_req * 8 )); then human_nav=1; fi
            if (( b_req >= 12 )) && (( b_uniq <= 1 || b_streak >= 18 )); then bot_nav=1; fi
        fi
        trust_mul="$(ip_trust_threshold_multiplier "${ip}")"
        [[ "${trust_mul}" =~ ^[0-9]+$ ]] || trust_mul=1
        est_threshold="${established_per_ip_threshold}"
        est_threshold=$(( est_threshold * trust_mul ))
        hard_est_local=$(( hard_est * trust_mul ))
        if (( human_nav == 1 )); then
            est_threshold=$(( est_threshold * 2 ))
            hard_est_local=$(( hard_est_local * 2 ))
        elif (( bot_nav == 1 )); then
            est_threshold=$(( (est_threshold + 1) / 2 ))
            hard_est_local=$(( (hard_est_local + 1) / 2 ))
        fi
        if is_recently_authenticated_ip "${ip}"; then
            est_threshold=$(( est_threshold * TRUSTED_LOGIN_THRESHOLD_MULTIPLIER ))
            hard_est_local=$(( hard_est_local * TRUSTED_LOGIN_THRESHOLD_MULTIPLIER ))
        fi
        fast_est_threshold=$(( (est_threshold * overload_fast_factor + 99) / 100 ))
        if (( fast_est_threshold < 2 )); then fast_est_threshold=2; fi
        if (( bot_nav == 1 )); then
            fast_est_threshold=$(( (est_threshold * overload_fast_bot_factor + 99) / 100 ))
            if (( fast_est_threshold < 2 )); then fast_est_threshold=2; fi
        fi
        if (( fast_est_threshold < est_threshold )); then fast_est_threshold="${est_threshold}"; fi
        if (( overload_state == 1 && count >= fast_est_threshold )) && (( human_nav == 0 )) && (( trust_mul <= 1 || bot_nav == 1 )); then
            add_ipset_block "${ip}" "established-overload-fast:${count}" "${block_ttl}"
        elif (( count >= hard_est_local )); then
            add_ipset_block "${ip}" "established-hard:${count}" "${block_ttl}"
        elif (( count >= est_threshold )); then
            printf '%s\n' "${ip}" >> "${est_hits_file}"
            printf '%s\testablished:%s\n' "${ip}" "${count}" >> "${candidate_file}"
        fi
    done <<< "${est_counts}"

    while read -r line; do
        [[ -z "${line}" ]] && continue
        count="$(awk '{print $1}' <<< "${line}")"
        ip="$(awk '{print $2}' <<< "${line}")"
        [[ -z "${count}" || -z "${ip}" ]] && continue
        behavior_row="$(awk -F '\t' -v ip="${ip}" '$1 == ip {print $0; exit}' <<< "${BEHAVIOR_IP_STATS:-}" 2>/dev/null || true)"
        b_req=0; b_uniq=0; b_tr=0; b_streak=0; human_nav=0; bot_nav=0
        if [[ -n "${behavior_row}" ]]; then
            IFS=$'\t' read -r _ip b_req b_uniq b_tr b_streak <<< "${behavior_row}"
            [[ "${b_req}" =~ ^[0-9]+$ ]] || b_req=0
            [[ "${b_uniq}" =~ ^[0-9]+$ ]] || b_uniq=0
            [[ "${b_tr}" =~ ^[0-9]+$ ]] || b_tr=0
            [[ "${b_streak}" =~ ^[0-9]+$ ]] || b_streak=0
            if (( b_req >= 10 && b_uniq >= 4 && b_tr >= 3 && b_streak * 10 <= b_req * 8 )); then human_nav=1; fi
            if (( b_req >= 12 )) && (( b_uniq <= 1 || b_streak >= 18 )); then bot_nav=1; fi
        fi
        trust_mul="$(ip_trust_threshold_multiplier "${ip}")"
        [[ "${trust_mul}" =~ ^[0-9]+$ ]] || trust_mul=1
        access_threshold="${normal_http_threshold}"
        if (( global_http_overload == 1 )) && [[ "${HTTP_OVERLOAD_PER_IP_THRESHOLD:-45}" =~ ^[0-9]+$ ]]; then
            access_threshold="${HTTP_OVERLOAD_PER_IP_THRESHOLD:-45}"
        fi
        access_threshold=$(( access_threshold * trust_mul ))
        hard_http_local=$(( hard_http * trust_mul ))
        if (( human_nav == 1 )); then
            access_threshold=$(( access_threshold * 2 ))
            hard_http_local=$(( hard_http_local * 2 ))
        elif (( bot_nav == 1 )); then
            access_threshold=$(( (access_threshold + 1) / 2 ))
            hard_http_local=$(( (hard_http_local + 1) / 2 ))
        fi
        if is_recently_authenticated_ip "${ip}"; then
            access_threshold=$(( access_threshold * TRUSTED_LOGIN_THRESHOLD_MULTIPLIER ))
            hard_http_local=$(( hard_http_local * TRUSTED_LOGIN_THRESHOLD_MULTIPLIER ))
        fi
        fast_http_threshold=$(( (access_threshold * overload_fast_factor + 99) / 100 ))
        if (( fast_http_threshold < 2 )); then fast_http_threshold=2; fi
        if (( bot_nav == 1 )); then
            fast_http_threshold=$(( (access_threshold * overload_fast_bot_factor + 99) / 100 ))
            if (( fast_http_threshold < 2 )); then fast_http_threshold=2; fi
        fi
        if (( fast_http_threshold < access_threshold )); then fast_http_threshold="${access_threshold}"; fi
        if (( overload_state == 1 && count >= fast_http_threshold )) && (( human_nav == 0 )) && (( trust_mul <= 1 || bot_nav == 1 )); then
            add_ipset_block "${ip}" "http-access-overload-fast:${count}" "${block_ttl}"
        elif (( count >= hard_http_local )); then
            add_ipset_block "${ip}" "http-access-hard:${count}" "${block_ttl}"
        elif (( count >= access_threshold )); then
            printf '%s\n' "${ip}" >> "${http_hits_file}"
            printf '%s\thttp-access:%s\n' "${ip}" "${count}" >> "${candidate_file}"
        fi
    done <<< "${access_counts}"

    while read -r ip; do
        [[ -n "${ip}" ]] || continue
        signals=0
        grep -Fxq "${ip}" "${syn_hits_file}" && signals=$(( signals + 1 ))
        grep -Fxq "${ip}" "${est_hits_file}" && signals=$(( signals + 1 ))
        grep -Fxq "${ip}" "${http_hits_file}" && signals=$(( signals + 1 ))
        if (( signals >= CLEAR_THRESHOLD_SIGNALS )); then
            add_ipset_block "${ip}" "clear-threshold:${signals}-signals" "${block_ttl}"
        fi
    done < <(cut -f1 "${candidate_file}" | sort -u)

    rm -f "${candidate_file}" "${syn_hits_file}" "${est_hits_file}" "${http_hits_file}"
}

detect_self_ddos_tenants() {
    local server_counts="$1"
    local server_ip_stats="$2"
    local line count identifier uniq threshold

    while read -r line; do
        [[ -z "${line}" ]] && continue
        count="$(awk '{print $1}' <<< "${line}")"
        identifier="$(awk '{print $2}' <<< "${line}")"
        [[ -z "${count}" || -z "${identifier}" ]] && continue
        uniq="$(awk -F '\t' -v id="${identifier}" '$1==id {print $3; exit}' <<< "${server_ip_stats}" 2>/dev/null || echo 0)"
        [[ "${uniq}" =~ ^[0-9]+$ ]] || uniq=0
        threshold="${SELF_DDOS_SERVER_REQ_THRESHOLD}"

        if (( uniq <= 2 )); then
            threshold=$(( threshold / 2 ))
            if (( threshold < 40 )); then threshold=40; fi
        elif (( uniq >= 10 )); then
            threshold=$(( threshold * 2 ))
        fi

        if (( count >= threshold )); then
            watch_self_ddos_flows "${identifier}" "${count}"
            apply_self_ddos_rate_limit_for_server "${identifier}" "${count}"
            if [[ "${SELF_DDOS_QUARANTINE_ENABLED}" == "1" ]]; then
                quarantine_server_identifier "${identifier}" "${count}" "${uniq}"
            fi
        fi
    done <<< "${server_counts}"
}

detect_probe_scanners() {
    local probe_counts="$1"
    local line count ip threshold

    [[ "${SCANNER_BLOCK_ENABLED}" == "1" ]] || return 0

    threshold=$(( PROBE_REQ_THRESHOLD * 2 ))
    if (( threshold < PROBE_REQ_THRESHOLD + 1 )); then threshold=$(( PROBE_REQ_THRESHOLD + 1 )); fi

    while read -r line; do
        [[ -z "${line}" ]] && continue
        count="$(awk '{print $1}' <<< "${line}")"
        ip="$(awk '{print $2}' <<< "${line}")"
        [[ -z "${count}" || -z "${ip}" ]] && continue
        if is_recently_authenticated_ip "${ip}"; then
            continue
        fi
        if (( count >= threshold )); then
            add_ipset_block "${ip}" "probe-scan:${count}" "${BLOCK_TTL}"
        fi
    done <<< "${probe_counts}"
}

detect_sqli_probes() {
    local sqli_counts="$1"
    local line count ip threshold

    [[ "${SQLI_PROBE_BLOCK_ENABLED}" == "1" ]] || return 0
    threshold=$(( SQLI_PROBE_REQ_THRESHOLD * 2 ))
    if (( threshold < SQLI_PROBE_REQ_THRESHOLD + 1 )); then threshold=$(( SQLI_PROBE_REQ_THRESHOLD + 1 )); fi

    while read -r line; do
        [[ -z "${line}" ]] && continue
        count="$(awk '{print $1}' <<< "${line}")"
        ip="$(awk '{print $2}' <<< "${line}")"
        [[ -z "${count}" || -z "${ip}" ]] && continue
        if is_recently_authenticated_ip "${ip}"; then
            continue
        fi
        if (( count >= threshold )); then
            add_ipset_block "${ip}" "sqli-probe:${count}" "${BLOCK_TTL}"
        fi
    done <<< "${sqli_counts}"
}

detect_limiter_abusers() {
    local limiter_counts="$1"
    local threshold="${2:-}"
    local reason_prefix="${3:-nginx-limiter}"
    local line count ip

    [[ "${LIMITER_BLOCK_ENABLED}" == "1" ]] || return 0
    if [[ -z "${threshold}" ]]; then
        threshold=$(( LIMITER_REQ_THRESHOLD * 4 ))
        if (( threshold < LIMITER_REQ_THRESHOLD + 1 )); then threshold=$(( LIMITER_REQ_THRESHOLD + 1 )); fi
    fi
    [[ "${threshold}" =~ ^[0-9]+$ ]] || threshold=6
    if (( threshold < 2 )); then threshold=2; fi

    while read -r line; do
        [[ -z "${line}" ]] && continue
        count="$(awk '{print $1}' <<< "${line}")"
        ip="$(awk '{print $2}' <<< "${line}")"
        [[ -z "${count}" || -z "${ip}" ]] && continue
        if is_recently_authenticated_ip "${ip}"; then
            continue
        fi
        if (( count >= threshold )); then
            add_ipset_block "${ip}" "${reason_prefix}:${count}" "${BLOCK_TTL}"
        fi
    done <<< "${limiter_counts}"
}

detect_bad_token_abusers() {
    local bad_token_counts="$1"
    local line count ip threshold

    [[ "${BAD_TOKEN_BLOCK_ENABLED}" == "1" ]] || return 0
    threshold="${BAD_TOKEN_FAIL_THRESHOLD}"
    if (( threshold < 1 )); then threshold=1; fi

    while read -r line; do
        [[ -z "${line}" ]] && continue
        count="$(awk '{print $1}' <<< "${line}")"
        ip="$(awk '{print $2}' <<< "${line}")"
        [[ -z "${count}" || -z "${ip}" ]] && continue
        if (( count >= threshold )); then
            add_ipset_block "${ip}" "bad-token:${count}" "${BLOCK_TTL}"
        fi
    done <<< "${bad_token_counts}"
}

detect_proxy_swarm_patterns() {
    local swarm_stats="$1"
    local path line kind p req uniq ip ip_req triggered
    local -A hot_path
    triggered=0

    [[ "${DYNAMIC_BLOCK_ENABLED}" == "1" ]] || {
        printf '0'
        return 0
    }

    while IFS=$'\t' read -r kind p req uniq; do
        [[ "${kind}" == "PATH" ]] || continue
        [[ -n "${p}" ]] || continue
        [[ "${req}" =~ ^[0-9]+$ ]] || continue
        [[ "${uniq}" =~ ^[0-9]+$ ]] || continue

        if (( req >= SWARM_REQ_THRESHOLD && uniq >= SWARM_UNIQUE_IP_THRESHOLD )); then
            hot_path["${p}"]=1
            triggered=$(( triggered + 1 ))
            printf '[swarm] path=%s req=%s uniq=%s action=trigger\n' "${p}" "${req}" "${uniq}" >> "${LOG_FILE}"
            printf '[swarm] path=%s req=%s uniq=%s action=trigger\n' "${p}" "${req}" "${uniq}" >> "${LATEST_FILE}"
        fi
    done <<< "${swarm_stats}"

    while IFS=$'\t' read -r kind p ip ip_req; do
        [[ "${kind}" == "IP" ]] || continue
        [[ -n "${p}" && -n "${ip}" ]] || continue
        [[ "${ip_req}" =~ ^[0-9]+$ ]] || continue
        [[ -n "${hot_path[${p}]:-}" ]] || continue

        if (( ip_req >= SWARM_PER_IP_REQ_THRESHOLD )); then
            add_ipset_block "${ip}" "proxy-swarm:${ip_req}:${p}" "${BLOCK_TTL}"
        fi
    done <<< "${swarm_stats}"

    printf '%s' "${triggered}"
}

detect_error_swarm_patterns() {
    local swarm_stats="$1"
    local path line kind p req uniq ip ip_req triggered
    local -A hot_path
    triggered=0

    [[ "${DYNAMIC_BLOCK_ENABLED}" == "1" ]] || {
        printf '0'
        return 0
    }

    while IFS=$'\t' read -r kind p req uniq; do
        [[ "${kind}" == "PATH" ]] || continue
        [[ -n "${p}" ]] || continue
        [[ "${req}" =~ ^[0-9]+$ ]] || continue
        [[ "${uniq}" =~ ^[0-9]+$ ]] || continue

        if (( req >= SWARM_ERROR_REQ_THRESHOLD && uniq >= SWARM_ERROR_UNIQUE_IP_THRESHOLD )); then
            hot_path["${p}"]=1
            triggered=$(( triggered + 1 ))
            printf '[error-swarm] path=%s errors=%s uniq=%s action=trigger\n' "${p}" "${req}" "${uniq}" >> "${LOG_FILE}"
            printf '[error-swarm] path=%s errors=%s uniq=%s action=trigger\n' "${p}" "${req}" "${uniq}" >> "${LATEST_FILE}"
        fi
    done <<< "${swarm_stats}"

    while IFS=$'\t' read -r kind p ip ip_req; do
        [[ "${kind}" == "IP" ]] || continue
        [[ -n "${p}" && -n "${ip}" ]] || continue
        [[ "${ip_req}" =~ ^[0-9]+$ ]] || continue
        [[ -n "${hot_path[${p}]:-}" ]] || continue

        if (( ip_req >= SWARM_ERROR_PER_IP_REQ_THRESHOLD )); then
            add_ipset_block "${ip}" "error-swarm:${ip_req}:${p}" "${SWARM_ERROR_BLOCK_TTL_SEC}"
        fi
    done <<< "${swarm_stats}"

    printf '%s' "${triggered}"
}

detect_l7_fingerprint_floods() {
    local fp_stats="$1"
    local kind fp count uniq errors baseline threshold confidence impact err_pct collision_pct line_ip ip ip_req
    local -A hot_fp fp_conf fp_impact fp_reason

    [[ "${FINGERPRINT_MITIGATION_ENABLED:-1}" == "1" ]] || return 0

    while IFS=$'\t' read -r kind fp count uniq errors; do
        [[ "${kind}" == "FP" ]] || continue
        [[ -n "${fp}" ]] || continue
        [[ "${count}" =~ ^[0-9]+$ ]] || continue
        [[ "${uniq}" =~ ^[0-9]+$ ]] || uniq=0
        [[ "${errors}" =~ ^[0-9]+$ ]] || errors=0

        baseline="$(fingerprint_baseline_value "${fp}")"
        [[ "${baseline}" =~ ^[0-9]+$ ]] || baseline=0
        threshold="${FINGERPRINT_MIN_REQ_THRESHOLD}"
        if (( baseline > 0 )); then
            local adaptive_threshold
            adaptive_threshold=$(( baseline * FINGERPRINT_DEVIATION_MULTIPLIER ))
            (( adaptive_threshold > threshold )) && threshold="${adaptive_threshold}"
        fi
        (( threshold < FINGERPRINT_MIN_REQ_THRESHOLD )) && threshold="${FINGERPRINT_MIN_REQ_THRESHOLD}"
        (( count >= threshold )) || continue

        err_pct=0
        if (( count > 0 )); then
            err_pct=$(( errors * 100 / count ))
        fi
        collision_pct=0
        if (( count > 0 && baseline > 0 )); then
            collision_pct=$(( baseline * 100 / count ))
            (( collision_pct > 100 )) && collision_pct=100
        fi

        confidence=62
        (( count >= threshold * 2 )) && confidence=$(( confidence + 10 ))
        (( uniq >= FINGERPRINT_UNIQUE_IP_MIN )) && confidence=$(( confidence + 8 ))
        (( err_pct >= ORIGIN_ERROR_CONFIDENCE_MIN_PCT )) && confidence=$(( confidence + 14 ))
        [[ "${fp}" == *"|script" || "${fp}" == *"|bot" || "${fp}" == *"|none" ]] && confidence=$(( confidence + 8 ))
        (( collision_pct >= 50 )) && confidence=$(( confidence - 18 ))
        confidence="$(clamp_score "${confidence}")"

        impact=$(( 40 + collision_pct / 2 ))
        [[ "${fp}" == *"|browser" ]] && impact=$(( impact + 15 ))
        (( err_pct >= ORIGIN_ERROR_CONFIDENCE_MIN_PCT )) && impact=$(( impact - 15 ))
        impact="$(clamp_score "${impact}")"

        if (( confidence >= FINGERPRINT_RULE_CONFIDENCE_MIN )); then
            hot_fp["${fp}"]=1
            fp_conf["${fp}"]="${confidence}"
            fp_impact["${fp}"]="${impact}"
            fp_reason["${fp}"]="fingerprint-flood:${count}/${baseline}:uniq=${uniq}:err=${err_pct}:fp=${fp}"
            set_attack_rule "${fp}" "${confidence}" "${impact}" "${fp_reason[${fp}]}" "${FINGERPRINT_RULE_TTL_SEC}"
        else
            printf '[fingerprint] observe fp=%s count=%s baseline=%s uniq=%s err_pct=%s confidence=%s impact=%s\n' \
                "${fp}" "${count}" "${baseline}" "${uniq}" "${err_pct}" "${confidence}" "${impact}" >> "${LATEST_FILE}"
        fi
    done <<< "${fp_stats}"

    while IFS=$'\t' read -r kind fp ip ip_req; do
        [[ "${kind}" == "IP" ]] || continue
        [[ -n "${fp}" && -n "${ip}" ]] || continue
        [[ "${ip_req}" =~ ^[0-9]+$ ]] || continue
        [[ -n "${hot_fp[${fp}]:-}" ]] || continue
        (( ip_req >= FINGERPRINT_PER_IP_REQ_MIN )) || continue
        add_ipset_block "${ip}" "${fp_reason[${fp}]}" "${BLOCK_TTL}" "${fp_conf[${fp}]}" "${fp_impact[${fp}]}" "auto"
    done <<< "${fp_stats}"
}

update_ip_trust_from_rate_samples() {
    local syn_counts="$1"
    local est_counts="$2"
    local access_counts="$3"
    local probe_counts="$4"
    local sqli_counts="$5"
    local line count ip syn_warn est_warn access_warn

    [[ "${IP_TRUST_ENABLED:-0}" == "1" ]] || return 0

    syn_warn=$(( SYN_RECV_PER_IP_THRESHOLD * 2 ))
    est_warn=$(( ESTABLISHED_PER_IP_THRESHOLD * 2 ))
    access_warn=$(( HTTP_ACCESS_PER_WINDOW_THRESHOLD * 2 ))

    while read -r line; do
        [[ -z "${line}" ]] && continue
        count="$(awk '{print $1}' <<< "${line}")"
        ip="$(awk '{print $2}' <<< "${line}")"
        [[ "${count}" =~ ^[0-9]+$ ]] || continue
        [[ -n "${ip}" ]] || continue
        if (( count >= syn_warn )); then
            ip_trust_update "${ip}" 0 1 "syn-rate" "${count}"
        else
            ip_trust_update "${ip}" 1 0 "syn-rate" "${count}"
        fi
    done <<< "${syn_counts}"

    while read -r line; do
        [[ -z "${line}" ]] && continue
        count="$(awk '{print $1}' <<< "${line}")"
        ip="$(awk '{print $2}' <<< "${line}")"
        [[ "${count}" =~ ^[0-9]+$ ]] || continue
        [[ -n "${ip}" ]] || continue
        if (( count >= est_warn )); then
            ip_trust_update "${ip}" 0 1 "est-rate" "${count}"
        else
            ip_trust_update "${ip}" 1 0 "est-rate" "${count}"
        fi
    done <<< "${est_counts}"

    while read -r line; do
        [[ -z "${line}" ]] && continue
        count="$(awk '{print $1}' <<< "${line}")"
        ip="$(awk '{print $2}' <<< "${line}")"
        [[ "${count}" =~ ^[0-9]+$ ]] || continue
        [[ -n "${ip}" ]] || continue
        if (( count >= access_warn )); then
            ip_trust_update "${ip}" 0 1 "http-rate" "${count}"
        else
            ip_trust_update "${ip}" 1 0 "http-rate" "${count}"
        fi
    done <<< "${access_counts}"

    while read -r line; do
        [[ -z "${line}" ]] && continue
        count="$(awk '{print $1}' <<< "${line}")"
        ip="$(awk '{print $2}' <<< "${line}")"
        [[ "${count}" =~ ^[0-9]+$ ]] || continue
        [[ -n "${ip}" ]] || continue
        ip_trust_update "${ip}" 0 2 "probe-scan" "${count}"
    done <<< "${probe_counts}"

    while read -r line; do
        [[ -z "${line}" ]] && continue
        count="$(awk '{print $1}' <<< "${line}")"
        ip="$(awk '{print $2}' <<< "${line}")"
        [[ "${count}" =~ ^[0-9]+$ ]] || continue
        [[ -n "${ip}" ]] || continue
        ip_trust_update "${ip}" 0 2 "sqli-probe" "${count}"
    done <<< "${sqli_counts}"
}

update_ip_trust_from_behavior_samples() {
    local behavior_rows="$1"
    local row ip req uniq transitions max_streak

    [[ "${IP_TRUST_ENABLED:-0}" == "1" ]] || return 0

    while IFS=$'\t' read -r ip req uniq transitions max_streak; do
        [[ -n "${ip}" ]] || continue
        [[ "${req}" =~ ^[0-9]+$ ]] || continue
        [[ "${uniq}" =~ ^[0-9]+$ ]] || continue
        [[ "${transitions}" =~ ^[0-9]+$ ]] || continue
        [[ "${max_streak}" =~ ^[0-9]+$ ]] || continue
        (( req >= 10 )) || continue

        if (( req >= 20 && uniq >= 4 && transitions >= 3 && max_streak * 10 <= req * 8 )); then
            ip_trust_update "${ip}" 2 0 "behavior" "req=${req},uniq=${uniq},tr=${transitions},streak=${max_streak}"
        elif (( req >= 15 && uniq >= 3 && transitions >= 2 && max_streak * 10 <= req * 9 )); then
            ip_trust_update "${ip}" 1 0 "behavior" "req=${req},uniq=${uniq},tr=${transitions},streak=${max_streak}"
        fi

        if (( max_streak >= 30 )) || (( uniq <= 1 && req >= 20 )); then
            ip_trust_update "${ip}" 0 2 "behavior-anomaly" "req=${req},uniq=${uniq},tr=${transitions},streak=${max_streak}"
        elif (( transitions == 0 && req >= 12 )); then
            ip_trust_update "${ip}" 0 1 "behavior-anomaly" "req=${req},uniq=${uniq},tr=${transitions},streak=${max_streak}"
        fi
    done <<< "${behavior_rows}"
}

set_lockdown_state() {
    local enabled="$1"
    local reason="$2"
    local ttl="$3"
    local now until
    now="$(date +%s)"

    if [[ "${enabled}" == "1" ]]; then
        until=$(( now + ttl ))
        write_runtime_payload \
            "$(printf '{"enabled":true,"reason":"%s","until":%s,"updated_at":%s,"source":"ddos_host_logger"}' "${reason}" "${until}" "${now}")" \
            "${LOCKDOWN_FLAG_FILE}" \
            "${LOCKDOWN_FLAG_FILE_PANEL}"
        printf '[lockdown] enabled ttl=%s reason=%s\n' "${ttl}" "${reason}" >> "${LOG_FILE}"
        printf '[lockdown] enabled ttl=%s reason=%s\n' "${ttl}" "${reason}" >> "${LATEST_FILE}"
    else
        if [[ -f "${LOCKDOWN_FLAG_FILE}" || -f "${LOCKDOWN_FLAG_FILE_PANEL}" ]]; then
            remove_runtime_payload "${LOCKDOWN_FLAG_FILE}" "${LOCKDOWN_FLAG_FILE_PANEL}"
            printf '[lockdown] cleared\n' >> "${LOG_FILE}"
            printf '[lockdown] cleared\n' >> "${LATEST_FILE}"
        fi
    fi
}

set_mode_state() {
    local mode="$1"
    local reason="$2"
    local ttl="$3"
    local now until
    now="$(date +%s)"

    if [[ "${mode}" == "normal" ]]; then
        if [[ -f "${MODE_FLAG_FILE}" || -f "${MODE_FLAG_FILE_PANEL}" ]]; then
            remove_runtime_payload "${MODE_FLAG_FILE}" "${MODE_FLAG_FILE_PANEL}"
        fi
        if [[ "${MODE_STATE_CACHE}" != "normal" ]]; then
            printf '[mode] switched mode=normal reason=%s\n' "${reason}" >> "${LOG_FILE}"
            printf '[mode] switched mode=normal reason=%s\n' "${reason}" >> "${LATEST_FILE}"
        fi
        MODE_STATE_CACHE="normal"
        return 0
    fi

    until=$(( now + ttl ))
    write_runtime_payload \
        "$(printf '{"mode":"%s","reason":"%s","until":%s,"updated_at":%s,"source":"ddos_host_logger"}' "${mode}" "${reason}" "${until}" "${now}")" \
        "${MODE_FLAG_FILE}" \
        "${MODE_FLAG_FILE_PANEL}"
    if [[ "${MODE_STATE_CACHE}" != "${mode}" ]]; then
        printf '[mode] switched mode=%s ttl=%s reason=%s\n' "${mode}" "${ttl}" "${reason}" >> "${LOG_FILE}"
        printf '[mode] switched mode=%s ttl=%s reason=%s\n' "${mode}" "${ttl}" "${reason}" >> "${LATEST_FILE}"
    fi
    MODE_STATE_CACHE="${mode}"
}

apply_emergency_nginx_profile() {
    local mode="$1"
    local now changed
    now="$(date +%s)"
    changed=0

    [[ "${EMERGENCY_NGINX_PROFILE_ENABLED:-0}" == "1" ]] || return 0
    command -v nginx >/dev/null 2>&1 || return 0

    if [[ "${mode}" == "emergency" ]]; then
        cat > "${NGINX_EMERGENCY_PROFILE_FILE}" <<EOF
# managed by pteroprotect ddos_host_logger.sh
keepalive_timeout 4s;
keepalive_requests 40;
client_header_timeout 3s;
send_timeout 8s;
EOF
        if [[ "${NGINX_PROFILE_STATE_CACHE}" != "emergency" ]]; then
            changed=1
            NGINX_PROFILE_STATE_CACHE="emergency"
        fi
    else
        if [[ -f "${NGINX_EMERGENCY_PROFILE_FILE}" ]]; then
            rm -f "${NGINX_EMERGENCY_PROFILE_FILE}"
            changed=1
        fi
        NGINX_PROFILE_STATE_CACHE="normal"
    fi

    (( changed == 1 )) || return 0
    if (( now - LAST_NGINX_RELOAD_TS < EMERGENCY_NGINX_RELOAD_MIN_INTERVAL_SEC )); then
        return 0
    fi

    if nginx -t >/dev/null 2>&1; then
        if systemctl reload nginx >/dev/null 2>&1; then
            LAST_NGINX_RELOAD_TS="${now}"
            printf '[mode] nginx_profile=%s reload=ok\n' "${mode}" >> "${LOG_FILE}"
            printf '[mode] nginx_profile=%s reload=ok\n' "${mode}" >> "${LATEST_FILE}"
        fi
    else
        printf '[mode] nginx_profile=%s reload=skip-invalid-config\n' "${mode}" >> "${LOG_FILE}"
        printf '[mode] nginx_profile=%s reload=skip-invalid-config\n' "${mode}" >> "${LATEST_FILE}"
    fi
}

load_adaptive_state

while true; do
    TRAFFIC_PROFILE="$(trim "$(printf '%s' "$(read_network_setting traffic_profile mixed)" | tr '[:upper:]' '[:lower:]')")"
    MONITOR_TCP_PORTS="$(sanitize_ports_csv "${PTEROPROTECT_MONITOR_TCP_PORTS:-${PTEROPROTECT_INFRA_GUARD_PORTS:-22,2022,8080,3306,5432,6379}}")"
    PORTS_REGEX="$(build_ports_regex "${MONITOR_TCP_PORTS}")"
    PROTECTED_TCP_PORTS="$(sanitize_ports_csv "$(read_network_setting public_tcp_ports "22,80,443,2022,8080,18443,18447")")"

    HOST_FIREWALL_ENABLED="$(normalize_bool "$(read_network_setting host_firewall_enabled 0)")"
    DYNAMIC_BLOCK_ENABLED="$(normalize_bool "$(read_network_setting dynamic_block_enabled 0)")"
    BLOCK_TTL="$(clamp_min_int "$(read_network_setting blackhole_ttl_sec 600)" 60)"
    SYN_RECV_GLOBAL_THRESHOLD="$(clamp_min_int "$(read_network_setting host_syn_recv_global_threshold 120)" 10)"
    SYN_RECV_PER_IP_THRESHOLD="$(clamp_min_int "$(read_network_setting host_syn_recv_per_ip 20)" 3)"
    ESTABLISHED_PER_IP_THRESHOLD="$(clamp_min_int "$(read_network_setting host_established_per_ip 80)" 5)"
    HTTP_ACCESS_PER_WINDOW_THRESHOLD="$(clamp_min_int "$(read_network_setting host_http_access_per_window 240)" 10)"
    LOG_TAIL_LINES="$(clamp_min_int "$(read_network_setting host_log_tail_lines 800)" 50)"
    HOST_LOG_WINDOW_SEC="$(clamp_min_int "$(read_network_setting host_log_window_sec 60)" 10)"
    if (( HOST_LOG_WINDOW_SEC > 600 )); then HOST_LOG_WINDOW_SEC=600; fi
    HTTP_GLOBAL_OVERLOAD_PER_WINDOW="$(clamp_min_int "$(read_network_setting host_http_global_overload_per_window 6000)" 100)"
    HTTP_OVERLOAD_PER_IP_THRESHOLD="$(clamp_min_int "$(read_network_setting host_http_overload_per_ip_per_window 45)" 10)"
    SAMPLE_INTERVAL_SEC="$(clamp_min_int "$(read_network_setting host_sample_interval_sec 2)" 1)"
    TRUSTED_LOGIN_TTL_SEC="$(clamp_min_int "$(read_network_setting trusted_login_ttl_sec 2592000)" 60)"
    TRUSTED_LOGIN_THRESHOLD_MULTIPLIER="$(clamp_min_int "$(read_network_setting trusted_login_threshold_multiplier 4)" 1)"
    CLEAR_THRESHOLD_SIGNALS="$(clamp_min_int "$(read_network_setting host_clear_threshold_signals 2)" 1)"
    CLEAR_THRESHOLD_HARD_MULTIPLIER="$(clamp_min_int "$(read_network_setting host_clear_threshold_hard_multiplier 3)" 2)"
    DYNAMIC_BLOCK_DRY_RUN="$(normalize_bool "$(read_network_setting dynamic_block_dry_run 0)")"
    SELF_UNBLOCK_ESSENTIALS="$(normalize_bool "$(read_network_setting self_unblock_essentials 1)")"
    HTTP_IGNORE_PATH_REGEX="$(read_network_setting host_http_ignore_path_regex '^/__pteroprotect/challenge(/|$)|^/locales/|^/assets/|^/favicon\\.ico$|^/robots\\.txt$|^/api/client/servers/.+/(websocket|resources|activity)$|^/api/client/chat(/|$)|^/api/client/rum(/|$)|^/api/remote/')"
    HTTP_IGNORE_PATH_REGEX="$(sanitize_shell_single_quoted "${HTTP_IGNORE_PATH_REGEX}")"
    HTTP_OVERLOAD_IGNORE_PATH_REGEX="$(read_network_setting host_http_overload_ignore_path_regex '^/locales/|^/assets/|^/favicon\.ico$|^/robots\.txt$|^/favicons/|^/storage/')"
    HTTP_OVERLOAD_IGNORE_PATH_REGEX="$(sanitize_shell_single_quoted "${HTTP_OVERLOAD_IGNORE_PATH_REGEX}")"
    SELF_DDOS_IGNORE_PATH_REGEX="$(read_network_setting self_ddos_ignore_path_regex '^$')"
    if [[ -z "${SELF_DDOS_IGNORE_PATH_REGEX}" || "${SELF_DDOS_IGNORE_PATH_REGEX}" == "^$" ]]; then
        SELF_DDOS_IGNORE_PATH_REGEX='^/api/client/servers/.+/websocket$|^/api/client/servers/.+/resources$|^/api/client/servers/.+/power$|^/api/client/servers/.+/activity$|^/api/client/servers/.+/console$|^/api/client/servers/.+/settings/reinstall$|^/api/client/servers/.+/files/list$|^/api/remote/'
    fi
    SELF_DDOS_IGNORE_PATH_REGEX="$(sanitize_shell_single_quoted "${SELF_DDOS_IGNORE_PATH_REGEX}")"
    WHITELIST_PANEL_APP_URL_HOST="$(normalize_bool "$(read_network_setting whitelist_panel_app_url_host 0)")"
    WHITELIST_OVERLOAD_BYPASS_ENABLED="$(normalize_bool "$(read_network_setting whitelist_overload_bypass_enabled 1)")"
    BLOCK_CONFIRM_ENABLED="$(normalize_bool "$(read_network_setting block_confirm_enabled 1)")"
    BLOCK_CONFIRM_OBSERVATIONS="$(clamp_min_int "$(read_network_setting block_confirm_observations 2)" 1)"
    BLOCK_CONFIRM_WINDOW_SEC="$(clamp_min_int "$(read_network_setting block_confirm_window_sec 90)" 10)"
    SELF_DDOS_QUARANTINE_ENABLED="$(normalize_bool "$(read_network_setting self_ddos_quarantine_enabled 1)")"
    SELF_DDOS_QUARANTINE_DRY_RUN="$(normalize_bool "$(read_network_setting self_ddos_quarantine_dry_run 0)")"
    SELF_DDOS_QUARANTINE_MIN_UNIQUE_IPS="$(clamp_min_int "$(read_network_setting self_ddos_quarantine_min_unique_ips 3)" 1)"
    SELF_DDOS_QUARANTINE_MIN_WINDOWS="$(clamp_min_int "$(read_network_setting self_ddos_quarantine_min_windows 2)" 1)"
    SELF_DDOS_QUARANTINE_MIN_SPAN_SEC="$(clamp_min_int "$(read_network_setting self_ddos_quarantine_min_span_sec 300)" 0)"
    SELF_DDOS_QUARANTINE_WINDOW_SEC="$(clamp_min_int "$(read_network_setting self_ddos_quarantine_window_sec 900)" 60)"
    SELF_DDOS_SERVER_REQ_THRESHOLD="$(clamp_min_int "$(read_network_setting self_ddos_server_req_threshold 120)" 20)"
    SELF_DDOS_RATE_LIMIT_ENABLED="$(normalize_bool "$(read_network_setting self_ddos_rate_limit_enabled 1)")"
    SELF_DDOS_RATE_LIMIT_RPS="$(clamp_min_int "$(read_network_setting self_ddos_rate_limit_rps 10)" 1)"
    SELF_DDOS_RATE_LIMIT_BURST="$(clamp_min_int "$(read_network_setting self_ddos_rate_limit_burst 20)" 1)"
    SELF_DDOS_RATE_LIMIT_TTL_SEC="$(clamp_min_int "$(read_network_setting self_ddos_rate_limit_ttl_sec 900)" 30)"
    ACCESS_LIMITER_REQ_THRESHOLD="$(clamp_min_int "$(read_network_setting access_limiter_req_threshold 6)" 2)"
    ACCESS_LIMITER_IGNORE_PATH_REGEX="$(read_network_setting access_limiter_ignore_path_regex '^/locales/|^/assets/|^/favicon\.ico$|^/robots\.txt$')"
    ACCESS_LIMITER_IGNORE_PATH_REGEX="$(sanitize_shell_single_quoted "${ACCESS_LIMITER_IGNORE_PATH_REGEX}")"
    SELF_DDOS_FLOW_WATCH_ENABLED="$(normalize_bool "$(read_network_setting self_ddos_flow_watch_enabled 1)")"
    UNBLOCK_PORTAL_NEW_PER_IP_PER_MIN="$(clamp_min_int "$(read_network_setting unblock_portal_new_per_ip_per_min 12)" 2)"
    UNBLOCK_PORTAL_NEW_PER_IP_BURST="$(clamp_min_int "$(read_network_setting unblock_portal_new_per_ip_burst 24)" 2)"
    SELF_DDOS_RATE_LIMIT_CHAIN_READY=0
    OWNER_QUARANTINE_THRESHOLD="$(clamp_min_int "$(read_network_setting owner_quarantine_threshold 5)" 1)"
    OWNER_QUARANTINE_WINDOW_SEC="$(clamp_min_int "$(read_network_setting owner_quarantine_window_sec 86400)" 300)"
    OWNER_LOCK_ENABLED="$(normalize_bool "$(read_network_setting owner_lock_enabled 1)")"
    OWNER_LOCK_HITS_THRESHOLD="$(clamp_min_int "$(read_network_setting owner_lock_hits_threshold 1)" 1)"
    OWNER_LOCK_TTL_SEC="$(clamp_min_int "$(read_network_setting owner_lock_ttl_sec 86400)" 300)"
    SCANNER_BLOCK_ENABLED="$(normalize_bool "$(read_network_setting scanner_block_enabled 1)")"
    PROBE_REQ_THRESHOLD="$(clamp_min_int "$(read_network_setting probe_req_threshold 16)" 2)"
    PROBE_PATH_REGEX="$(read_network_setting probe_path_regex '^/(wp-admin|wp-login\\.php|xmlrpc\\.php|boaform|cgi-bin|vendor/phpunit|\\.env|actuator|jmx-console|manager/html|login\\.do|console|solr/|owncloud/status\\.php|status\\.php|WebInterface|aspera/faspex|Telerik\\.Web\\.UI\\.WebResource\\.axd|sitecore|jasperserver|OA_HTML|identity|admin/|xampp|\\.git|server-status)')"
    PROBE_PATH_REGEX="$(sanitize_shell_single_quoted "${PROBE_PATH_REGEX}")"
    SQLI_PROBE_BLOCK_ENABLED="$(normalize_bool "$(read_network_setting sqli_probe_block_enabled 1)")"
    SQLI_PROBE_REQ_THRESHOLD="$(clamp_min_int "$(read_network_setting sqli_probe_req_threshold 4)" 2)"
    LIMITER_BLOCK_ENABLED="$(normalize_bool "$(read_network_setting limiter_block_enabled 1)")"
    LIMITER_REQ_THRESHOLD="$(clamp_min_int "$(read_network_setting limiter_req_threshold 20)" 3)"
    LIMITER_LOG_TAIL_LINES="$(clamp_min_int "$(read_network_setting limiter_log_tail_lines 1200)" 100)"
    BAD_TOKEN_BLOCK_ENABLED="$(normalize_bool "$(read_network_setting bad_token_block_enabled 1)")"
    BAD_TOKEN_FAIL_THRESHOLD="$(clamp_min_int "$(read_network_setting bad_token_fail_threshold 5)" 1)"
    BAD_TOKEN_LOG_TAIL_LINES="$(clamp_min_int "$(read_network_setting bad_token_log_tail_lines 2000)" 100)"
    BAD_TOKEN_PATH_REGEX="$(read_network_setting bad_token_path_regex '^/api/application/')"
    BAD_TOKEN_STATUS_REGEX="$(read_network_setting bad_token_status_regex '^(401|403|419)$')"
    BAD_TOKEN_PATH_REGEX="$(sanitize_shell_single_quoted "${BAD_TOKEN_PATH_REGEX}")"
    BAD_TOKEN_STATUS_REGEX="$(sanitize_shell_single_quoted "${BAD_TOKEN_STATUS_REGEX}")"
    EMERGENCY_INPUT_GUARD_ENABLED="$(normalize_bool "$(read_network_setting emergency_input_guard_enabled 1)")"
    EMERGENCY_INPUT_CONN_LIMIT_PER_IP="$(clamp_min_int "$(read_network_setting emergency_input_conn_limit_per_ip 120)" 20)"
    EMERGENCY_INPUT_NEW_PER_IP_PER_SEC="$(clamp_min_int "$(read_network_setting emergency_input_new_per_ip_per_sec 80)" 5)"
    EMERGENCY_INPUT_NEW_PER_IP_BURST="$(clamp_min_int "$(read_network_setting emergency_input_new_per_ip_burst 120)" 10)"
    SSH_GUARD_ENABLED="$(normalize_bool "$(read_network_setting ssh_guard_enabled 1)")"
    SSH_CONN_LIMIT_PER_IP="$(clamp_min_int "$(read_network_setting ssh_conn_limit_per_ip 10)" 2)"
    SSH_NEW_PER_IP_PER_MIN="$(clamp_min_int "$(read_network_setting ssh_new_per_ip_per_min 20)" 2)"
    SSH_NEW_PER_IP_BURST="$(clamp_min_int "$(read_network_setting ssh_new_per_ip_burst 30)" 2)"
    INPUT_GUARD_ALL_TCP_ENABLED="$(normalize_bool "$(read_network_setting input_guard_all_tcp_enabled 1)")"
    INPUT_GUARD_ALL_TCP_CONN_LIMIT_PER_IP="$(clamp_min_int "$(read_network_setting input_guard_all_tcp_conn_limit_per_ip 40)" 5)"
    INPUT_GUARD_ALL_TCP_NEW_PER_IP_PER_SEC="$(clamp_min_int "$(read_network_setting input_guard_all_tcp_new_per_ip_per_sec 20)" 2)"
    INPUT_GUARD_ALL_TCP_NEW_PER_IP_BURST="$(clamp_min_int "$(read_network_setting input_guard_all_tcp_new_per_ip_burst 40)" 2)"
    INPUT_GUARD_ALL_UDP_ENABLED="$(normalize_bool "$(read_network_setting input_guard_all_udp_enabled 1)")"
    INPUT_GUARD_ALL_UDP_PER_IP_PER_SEC="$(clamp_min_int "$(read_network_setting input_guard_all_udp_per_ip_per_sec 150)" 10)"
    INPUT_GUARD_ALL_UDP_BURST="$(clamp_min_int "$(read_network_setting input_guard_all_udp_burst 300)" 20)"
    GLOBAL_NEW_GUARD_ENABLED="$(normalize_bool "$(read_network_setting global_new_guard_enabled 1)")"
    GLOBAL_NEW_PER_SEC="$(clamp_min_int "$(read_network_setting global_new_per_sec 700)" 50)"
    GLOBAL_NEW_BURST="$(clamp_min_int "$(read_network_setting global_new_burst 1400)" 100)"
    STRICT_LOCKDOWN_ENABLED="$(normalize_bool "$(read_network_setting strict_lockdown_enabled 0)")"
    STRICT_LOCKDOWN_TTL_SEC="$(clamp_min_int "$(read_network_setting strict_lockdown_ttl_sec 180)" 30)"
    STRICT_LOCKDOWN_ESTABLISHED_THRESHOLD="$(clamp_min_int "$(read_network_setting strict_lockdown_established_threshold 400)" 50)"
    STRICT_LOCKDOWN_SYN_RECV_THRESHOLD="$(clamp_min_int "$(read_network_setting strict_lockdown_syn_recv_threshold 160)" 20)"
    STRICT_LOCKDOWN_HTTP_ACCESS_THRESHOLD="$(clamp_min_int "$(read_network_setting strict_lockdown_http_access_threshold 320)" 20)"
    AUTO_MODE_ENABLED="$(normalize_bool "$(read_network_setting auto_mode_enabled 1)")"
    MODE_AGGRESSIVE_ESTABLISHED_THRESHOLD="$(clamp_min_int "$(read_network_setting mode_aggressive_established_threshold 220)" 20)"
    MODE_AGGRESSIVE_SYN_RECV_THRESHOLD="$(clamp_min_int "$(read_network_setting mode_aggressive_syn_recv_threshold 120)" 10)"
    MODE_AGGRESSIVE_HTTP_ACCESS_THRESHOLD="$(clamp_min_int "$(read_network_setting mode_aggressive_http_access_threshold 240)" 20)"
    MODE_AGGRESSIVE_HTTP_ONLY_FACTOR_PCT="$(clamp_percentage "$(read_network_setting mode_aggressive_http_only_factor_pct 200)" 120 1000)"
    MODE_AGGRESSIVE_TTL_SEC="$(clamp_min_int "$(read_network_setting mode_aggressive_ttl_sec 180)" 30)"
    MODE_EMERGENCY_ESTABLISHED_THRESHOLD="$(clamp_min_int "$(read_network_setting mode_emergency_established_threshold 400)" 20)"
    MODE_EMERGENCY_SYN_RECV_THRESHOLD="$(clamp_min_int "$(read_network_setting mode_emergency_syn_recv_threshold 180)" 10)"
    MODE_EMERGENCY_HTTP_ACCESS_THRESHOLD="$(clamp_min_int "$(read_network_setting mode_emergency_http_access_threshold 360)" 20)"
    MODE_EMERGENCY_TTL_SEC="$(clamp_min_int "$(read_network_setting mode_emergency_ttl_sec 180)" 30)"
    OVERLOAD_FAST_BAN_ENABLED="$(normalize_bool "$(read_network_setting overload_fast_ban_enabled 1)")"
    OVERLOAD_FAST_BAN_FACTOR_PCT="$(clamp_min_int "$(read_network_setting overload_fast_ban_factor_pct 130)" 20)"
    OVERLOAD_FAST_BAN_BOT_FACTOR_PCT="$(clamp_min_int "$(read_network_setting overload_fast_ban_bot_factor_pct 50)" 10)"
    NORMAL_PROFILE_FORCE_PROTECTION="$(normalize_bool "$(read_network_setting normal_profile_force_protection 1)")"
    NORMAL_PROFILE_MAX_BLOCK_TTL_SEC="$(clamp_min_int "$(read_network_setting normal_profile_max_block_ttl_sec 1800)" 60)"
    NORMAL_PROFILE_MAX_SYN_RECV_GLOBAL="$(clamp_min_int "$(read_network_setting normal_profile_max_syn_recv_global 260)" 10)"
    NORMAL_PROFILE_MAX_SYN_RECV_PER_IP="$(clamp_min_int "$(read_network_setting normal_profile_max_syn_recv_per_ip 40)" 3)"
    NORMAL_PROFILE_MAX_ESTABLISHED_PER_IP="$(clamp_min_int "$(read_network_setting normal_profile_max_established_per_ip 120)" 5)"
    NORMAL_PROFILE_MAX_HTTP_ACCESS_PER_WINDOW="$(clamp_min_int "$(read_network_setting normal_profile_max_http_access_per_window 240)" 10)"
    EMERGENCY_NGINX_PROFILE_ENABLED="$(normalize_bool "$(read_network_setting emergency_nginx_profile_enabled 1)")"
    EMERGENCY_NGINX_RELOAD_MIN_INTERVAL_SEC="$(clamp_min_int "$(read_network_setting emergency_nginx_reload_min_interval_sec 60)" 10)"
    SERVICE_ACTIVITY_PATH_REGEX="$(read_network_setting service_activity_path_regex '^/api/remote/|^/api/client/servers/.+/websocket$')"
    SERVICE_ACTIVITY_PATH_REGEX="$(sanitize_shell_single_quoted "${SERVICE_ACTIVITY_PATH_REGEX}")"
    SERVICE_ACTIVITY_AGGRESSIVE_THRESHOLD="$(clamp_min_int "$(read_network_setting service_activity_aggressive_threshold 120)" 10)"
    SERVICE_ACTIVITY_EMERGENCY_THRESHOLD="$(clamp_min_int "$(read_network_setting service_activity_emergency_threshold 240)" 20)"
    SERVICE_ACTIVITY_DELTA_AGGRESSIVE="$(clamp_min_int "$(read_network_setting service_activity_delta_aggressive 60)" 5)"
    SERVICE_ACTIVITY_DELTA_EMERGENCY="$(clamp_min_int "$(read_network_setting service_activity_delta_emergency 120)" 10)"
    REQUIRE_HEALTH_DEGRADATION_FOR_EMERGENCY="$(normalize_bool "$(read_network_setting require_health_degradation_for_emergency 1)")"
    HEALTH_SNAPSHOT_FILE="$(read_network_setting health_snapshot_file "${PANEL_RUNTIME_DIR}/self_heal_dependency.json")"
    HEALTH_SNAPSHOT_MAX_AGE_SEC="$(clamp_min_int "$(read_network_setting health_snapshot_max_age_sec 45)" 10)"
    EMERGENCY_HEALTH_SIGNALS_THRESHOLD="$(clamp_min_int "$(read_network_setting emergency_health_signals_threshold 1)" 1)"
    EMERGENCY_HEALTH_LATENCY_P95_MS="$(clamp_min_int "$(read_network_setting latency_p95_ms_threshold 2500)" 100)"
    SWARM_REQ_THRESHOLD="$(clamp_min_int "$(read_network_setting swarm_req_threshold 240)" 40)"
    SWARM_UNIQUE_IP_THRESHOLD="$(clamp_min_int "$(read_network_setting swarm_unique_ip_threshold 24)" 4)"
    SWARM_PER_IP_REQ_THRESHOLD="$(clamp_min_int "$(read_network_setting swarm_per_ip_req_threshold 12)" 4)"
    SWARM_MODE_MIN_TOP_HTTP="$(clamp_min_int "$(read_network_setting swarm_mode_min_top_http 80)" 10)"
    SWARM_EMERGENCY_REQ_THRESHOLD="$(clamp_min_int "$(read_network_setting swarm_emergency_req_threshold 360)" "${SWARM_REQ_THRESHOLD}")"
    SWARM_EMERGENCY_UNIQUE_IP_THRESHOLD="$(clamp_min_int "$(read_network_setting swarm_emergency_unique_ip_threshold 36)" "${SWARM_UNIQUE_IP_THRESHOLD}")"
    SWARM_ERROR_REQ_THRESHOLD="$(clamp_min_int "$(read_network_setting swarm_error_req_threshold 80)" 20)"
    SWARM_ERROR_UNIQUE_IP_THRESHOLD="$(clamp_min_int "$(read_network_setting swarm_error_unique_ip_threshold 10)" 3)"
    SWARM_ERROR_PER_IP_REQ_THRESHOLD="$(clamp_min_int "$(read_network_setting swarm_error_per_ip_req_threshold 6)" 2)"
    SWARM_ERROR_BLOCK_TTL_SEC="$(clamp_min_int "$(read_network_setting swarm_error_block_ttl_sec 900)" 120)"
    SWARM_ERROR_STATUS_REGEX="$(read_network_setting swarm_error_status_regex '^(401|403|429)$')"
    SWARM_ERROR_STATUS_REGEX="$(sanitize_shell_single_quoted "${SWARM_ERROR_STATUS_REGEX}")"
    SWARM_ERROR_PATH_REGEX="$(read_network_setting swarm_error_path_regex '^(/auth/login|/admin|/api/application)')"
    SWARM_ERROR_PATH_REGEX="$(sanitize_shell_single_quoted "${SWARM_ERROR_PATH_REGEX}")"
    ADAPTIVE_GUARD_ENABLED="$(normalize_bool "$(read_network_setting adaptive_guard_enabled 1)")"
    ADAPTIVE_ALPHA_PCT="$(clamp_percentage "$(read_network_setting adaptive_alpha_pct 12)" 2 60)"
    ADAPTIVE_MIN_SAMPLES="$(clamp_min_int "$(read_network_setting adaptive_min_samples 20)" 5)"
    ADAPTIVE_AGGRESSIVE_MULTIPLIER_PCT="$(clamp_percentage "$(read_network_setting adaptive_aggressive_multiplier_pct 170)" 120 1000)"
    ADAPTIVE_EMERGENCY_MULTIPLIER_PCT="$(clamp_percentage "$(read_network_setting adaptive_emergency_multiplier_pct 260)" 150 1500)"
    ADAPTIVE_BROWNOUT_ENABLED="$(normalize_bool "$(read_network_setting adaptive_brownout_enabled 1)")"
    ADAPTIVE_BROWNOUT_TTL_SEC="$(clamp_min_int "$(read_network_setting adaptive_brownout_ttl_sec 60)" 30)"
    ADAPTIVE_BROWNOUT_MIN_INTERVAL_SEC="$(clamp_min_int "$(read_network_setting adaptive_brownout_min_interval_sec 120)" 30)"
    ADAPTIVE_BROWNOUT_MULTIPLIER_PCT="$(clamp_percentage "$(read_network_setting adaptive_brownout_multiplier_pct 420)" 220 2000)"
    BLOCK_CONFIDENCE_MIN="$(clamp_min_int "$(read_network_setting block_confidence_min 70)" 1)"
    BLOCK_IMPACT_MAX="$(clamp_min_int "$(read_network_setting block_impact_max 45)" 0)"
    CHALLENGE_CONFIDENCE_MIN="$(clamp_min_int "$(read_network_setting challenge_confidence_min 55)" 1)"
    CHALLENGE_IMPACT_MAX="$(clamp_min_int "$(read_network_setting challenge_impact_max 75)" 0)"
    HIGH_CONFIDENCE_BLOCK_IMPACT_MAX="$(clamp_min_int "$(read_network_setting high_confidence_block_impact_max 80)" 0)"
    HEAVY_HITTER_MAX_KEYS="$(clamp_min_int "$(read_network_setting heavy_hitter_max_keys 2048)" 128)"
    if (( BLOCK_CONFIDENCE_MIN > 100 )); then BLOCK_CONFIDENCE_MIN=100; fi
    if (( BLOCK_IMPACT_MAX > 100 )); then BLOCK_IMPACT_MAX=100; fi
    if (( CHALLENGE_CONFIDENCE_MIN > 100 )); then CHALLENGE_CONFIDENCE_MIN=100; fi
    if (( CHALLENGE_IMPACT_MAX > 100 )); then CHALLENGE_IMPACT_MAX=100; fi
    if (( HIGH_CONFIDENCE_BLOCK_IMPACT_MAX > 100 )); then HIGH_CONFIDENCE_BLOCK_IMPACT_MAX=100; fi
    FINGERPRINT_MITIGATION_ENABLED="$(normalize_bool "$(read_network_setting fingerprint_mitigation_enabled 1)")"
    FINGERPRINT_MIN_REQ_THRESHOLD="$(clamp_min_int "$(read_network_setting fingerprint_min_req_threshold 80)" 10)"
    FINGERPRINT_UNIQUE_IP_MIN="$(clamp_min_int "$(read_network_setting fingerprint_unique_ip_min 3)" 1)"
    FINGERPRINT_PER_IP_REQ_MIN="$(clamp_min_int "$(read_network_setting fingerprint_per_ip_req_min 8)" 1)"
    FINGERPRINT_DEVIATION_MULTIPLIER="$(clamp_min_int "$(read_network_setting fingerprint_deviation_multiplier 4)" 2)"
    FINGERPRINT_RULE_TTL_SEC="$(clamp_min_int "$(read_network_setting fingerprint_rule_ttl_sec 180)" 30)"
    FINGERPRINT_RULE_CONFIDENCE_MIN="$(clamp_min_int "$(read_network_setting fingerprint_rule_confidence_min 72)" 1)"
    FINGERPRINT_BASELINE_ALPHA_PCT="$(clamp_percentage "$(read_network_setting fingerprint_baseline_alpha_pct 12)" 2 60)"
    FINGERPRINT_BASELINE_OUTLIER_FACTOR="$(clamp_min_int "$(read_network_setting fingerprint_baseline_outlier_factor 3)" 2)"
    ORIGIN_ERROR_CONFIDENCE_MIN_PCT="$(clamp_percentage "$(read_network_setting origin_error_confidence_min_pct 20)" 1 100)"
    IP_TRUST_ENABLED="$(normalize_bool "$(read_network_setting ip_trust_enabled 1)")"
    IP_TRUST_PROMOTION_OBS="$(clamp_min_int "$(read_network_setting ip_trust_promotion_observations 80)" 10)"
    IP_TRUST_VTRUST_OBS="$(clamp_min_int "$(read_network_setting ip_trust_vtrusted_observations 240)" 20)"
    IP_TRUST_SCORE_TRUSTED="$(clamp_min_int "$(read_network_setting ip_trust_score_trusted 40)" 1)"
    IP_TRUST_SCORE_VTRUSTED="$(clamp_min_int "$(read_network_setting ip_trust_score_vtrusted 180)" 1)"
    IP_TRUST_SCORE_MIN="$(normalize_int "$(read_network_setting ip_trust_score_min -200)" -200)"
    IP_TRUST_SCORE_MAX="$(clamp_min_int "$(read_network_setting ip_trust_score_max 400)" 10)"
    IP_TRUST_SCORE_BAD="$(normalize_int "$(read_network_setting ip_trust_score_bad -20)" -20)"
    IP_TRUST_SCORE_WORST="$(normalize_int "$(read_network_setting ip_trust_score_worst -50)" -50)"
    IP_TRUST_BAD_BAD="$(clamp_min_int "$(read_network_setting ip_trust_bad_threshold 8)" 1)"
    IP_TRUST_WORST_BAD="$(clamp_min_int "$(read_network_setting ip_trust_worst_threshold 16)" 1)"
    IP_TRUST_TIER_TTL_SEC="$(clamp_min_int "$(read_network_setting ip_trust_tier_ttl_sec 86400)" 60)"
    IP_TRUST_RESTORE_MAX_RECORDS="$(clamp_min_int "$(read_network_setting ip_trust_restore_max_records 5000)" 500)"
    if (( IP_TRUST_SCORE_MIN > IP_TRUST_SCORE_MAX )); then
        IP_TRUST_SCORE_MIN=-200
        IP_TRUST_SCORE_MAX=400
    fi
    ESCALATION_WINDOW_SEC="$(clamp_min_int "$(read_network_setting block_escalation_window_sec 86400)" 300)"
    ESCALATION_MULTIPLIER="$(clamp_min_int "$(read_network_setting block_escalation_multiplier 4)" 1)"
    MAX_ESCALATION_STEPS="$(clamp_min_int "$(read_network_setting block_escalation_max_steps 3)" 1)"
    MAX_BLACKHOLE_TTL_SEC="$(clamp_min_int "$(read_network_setting max_blackhole_ttl_sec 86400)" 60)"

    case "${TRAFFIC_PROFILE}" in
        bot|bot-shield|botshield|anti-bot|antibot|under-attack|underattack|ddos|ddos-bot)
            # Bot-shield profile: tighten detection and block reaction for ongoing HTTP/API flood.
            if (( BLOCK_TTL < 1200 )); then
                BLOCK_TTL=1200
            fi
            SYN_RECV_GLOBAL_THRESHOLD=$(( SYN_RECV_GLOBAL_THRESHOLD * 65 / 100 ))
            SYN_RECV_PER_IP_THRESHOLD=$(( SYN_RECV_PER_IP_THRESHOLD * 60 / 100 ))
            ESTABLISHED_PER_IP_THRESHOLD=$(( ESTABLISHED_PER_IP_THRESHOLD * 70 / 100 ))
            HTTP_ACCESS_PER_WINDOW_THRESHOLD=$(( HTTP_ACCESS_PER_WINDOW_THRESHOLD * 55 / 100 ))

            MODE_AGGRESSIVE_SYN_RECV_THRESHOLD=$(( MODE_AGGRESSIVE_SYN_RECV_THRESHOLD * 60 / 100 ))
            MODE_AGGRESSIVE_ESTABLISHED_THRESHOLD=$(( MODE_AGGRESSIVE_ESTABLISHED_THRESHOLD * 65 / 100 ))
            MODE_AGGRESSIVE_HTTP_ACCESS_THRESHOLD=$(( MODE_AGGRESSIVE_HTTP_ACCESS_THRESHOLD * 55 / 100 ))
            MODE_EMERGENCY_SYN_RECV_THRESHOLD=$(( MODE_EMERGENCY_SYN_RECV_THRESHOLD * 65 / 100 ))
            MODE_EMERGENCY_ESTABLISHED_THRESHOLD=$(( MODE_EMERGENCY_ESTABLISHED_THRESHOLD * 70 / 100 ))
            MODE_EMERGENCY_HTTP_ACCESS_THRESHOLD=$(( MODE_EMERGENCY_HTTP_ACCESS_THRESHOLD * 60 / 100 ))

            SERVICE_ACTIVITY_AGGRESSIVE_THRESHOLD=$(( SERVICE_ACTIVITY_AGGRESSIVE_THRESHOLD * 65 / 100 ))
            SERVICE_ACTIVITY_EMERGENCY_THRESHOLD=$(( SERVICE_ACTIVITY_EMERGENCY_THRESHOLD * 70 / 100 ))
            SERVICE_ACTIVITY_DELTA_AGGRESSIVE=$(( SERVICE_ACTIVITY_DELTA_AGGRESSIVE * 65 / 100 ))
            SERVICE_ACTIVITY_DELTA_EMERGENCY=$(( SERVICE_ACTIVITY_DELTA_EMERGENCY * 70 / 100 ))

            GLOBAL_NEW_PER_SEC=$(( GLOBAL_NEW_PER_SEC * 70 / 100 ))
            GLOBAL_NEW_BURST=$(( GLOBAL_NEW_BURST * 70 / 100 ))
            SELF_DDOS_RATE_LIMIT_RPS=$(( SELF_DDOS_RATE_LIMIT_RPS * 70 / 100 ))
            SELF_DDOS_RATE_LIMIT_BURST=$(( SELF_DDOS_RATE_LIMIT_BURST * 70 / 100 ))

            if (( OVERLOAD_FAST_BAN_FACTOR_PCT < 110 )); then
                OVERLOAD_FAST_BAN_FACTOR_PCT=110
            fi
            if (( OVERLOAD_FAST_BAN_BOT_FACTOR_PCT > 35 )); then
                OVERLOAD_FAST_BAN_BOT_FACTOR_PCT=35
            fi

            if (( SYN_RECV_GLOBAL_THRESHOLD < 20 )); then SYN_RECV_GLOBAL_THRESHOLD=20; fi
            if (( SYN_RECV_PER_IP_THRESHOLD < 6 )); then SYN_RECV_PER_IP_THRESHOLD=6; fi
            if (( ESTABLISHED_PER_IP_THRESHOLD < 20 )); then ESTABLISHED_PER_IP_THRESHOLD=20; fi
            if (( HTTP_ACCESS_PER_WINDOW_THRESHOLD < 24 )); then HTTP_ACCESS_PER_WINDOW_THRESHOLD=24; fi
            if (( GLOBAL_NEW_PER_SEC < 120 )); then GLOBAL_NEW_PER_SEC=120; fi
            if (( GLOBAL_NEW_BURST < 240 )); then GLOBAL_NEW_BURST=240; fi
            if (( SELF_DDOS_RATE_LIMIT_RPS < 3 )); then SELF_DDOS_RATE_LIMIT_RPS=3; fi
            if (( SELF_DDOS_RATE_LIMIT_BURST < 6 )); then SELF_DDOS_RATE_LIMIT_BURST=6; fi
            ;;
        api|api-heavy|api_hosting)
            # API-heavy host: keep protection on, but avoid false aggressive mode from legitimate API/ws pulses.
            HTTP_ACCESS_PER_WINDOW_THRESHOLD=$(( HTTP_ACCESS_PER_WINDOW_THRESHOLD * 3 ))
            MODE_AGGRESSIVE_HTTP_ACCESS_THRESHOLD=$(( MODE_AGGRESSIVE_HTTP_ACCESS_THRESHOLD * 4 ))
            MODE_EMERGENCY_HTTP_ACCESS_THRESHOLD=$(( MODE_EMERGENCY_HTTP_ACCESS_THRESHOLD * 4 ))
            SERVICE_ACTIVITY_AGGRESSIVE_THRESHOLD=$(( SERVICE_ACTIVITY_AGGRESSIVE_THRESHOLD * 6 ))
            SERVICE_ACTIVITY_EMERGENCY_THRESHOLD=$(( SERVICE_ACTIVITY_EMERGENCY_THRESHOLD * 6 ))
            SERVICE_ACTIVITY_DELTA_AGGRESSIVE=$(( SERVICE_ACTIVITY_DELTA_AGGRESSIVE * 6 ))
            SERVICE_ACTIVITY_DELTA_EMERGENCY=$(( SERVICE_ACTIVITY_DELTA_EMERGENCY * 6 ))
            ;;
        small|small-web|smallweb|website-small)
            # Small website: react quickly to spikes but keep normal users from easy false-positive.
            HTTP_ACCESS_PER_WINDOW_THRESHOLD=$(( HTTP_ACCESS_PER_WINDOW_THRESHOLD * 2 ))
            MODE_AGGRESSIVE_SYN_RECV_THRESHOLD=$(( MODE_AGGRESSIVE_SYN_RECV_THRESHOLD * 8 / 10 ))
            MODE_EMERGENCY_SYN_RECV_THRESHOLD=$(( MODE_EMERGENCY_SYN_RECV_THRESHOLD * 8 / 10 ))
            MODE_AGGRESSIVE_ESTABLISHED_THRESHOLD=$(( MODE_AGGRESSIVE_ESTABLISHED_THRESHOLD * 8 / 10 ))
            MODE_EMERGENCY_ESTABLISHED_THRESHOLD=$(( MODE_EMERGENCY_ESTABLISHED_THRESHOLD * 8 / 10 ))
            ;;
        *)
            ;;
    esac

    # Baseline guard: even in lowest profile ("normal"), core protection stays on.
    if [[ "${NORMAL_PROFILE_FORCE_PROTECTION}" == "1" ]]; then
        HOST_FIREWALL_ENABLED=1
        DYNAMIC_BLOCK_ENABLED=1
        SCANNER_BLOCK_ENABLED=1
        SQLI_PROBE_BLOCK_ENABLED=1
        LIMITER_BLOCK_ENABLED=1
        BAD_TOKEN_BLOCK_ENABLED=1
        SELF_DDOS_RATE_LIMIT_ENABLED=1
        SELF_DDOS_FLOW_WATCH_ENABLED=1
        SSH_GUARD_ENABLED=1
        INPUT_GUARD_ALL_TCP_ENABLED=1
        INPUT_GUARD_ALL_UDP_ENABLED=1
        GLOBAL_NEW_GUARD_ENABLED=1

        if (( BLOCK_TTL > NORMAL_PROFILE_MAX_BLOCK_TTL_SEC )); then
            BLOCK_TTL="${NORMAL_PROFILE_MAX_BLOCK_TTL_SEC}"
        fi
        if (( SYN_RECV_GLOBAL_THRESHOLD > NORMAL_PROFILE_MAX_SYN_RECV_GLOBAL )); then
            SYN_RECV_GLOBAL_THRESHOLD="${NORMAL_PROFILE_MAX_SYN_RECV_GLOBAL}"
        fi
        if (( SYN_RECV_PER_IP_THRESHOLD > NORMAL_PROFILE_MAX_SYN_RECV_PER_IP )); then
            SYN_RECV_PER_IP_THRESHOLD="${NORMAL_PROFILE_MAX_SYN_RECV_PER_IP}"
        fi
        if (( ESTABLISHED_PER_IP_THRESHOLD > NORMAL_PROFILE_MAX_ESTABLISHED_PER_IP )); then
            ESTABLISHED_PER_IP_THRESHOLD="${NORMAL_PROFILE_MAX_ESTABLISHED_PER_IP}"
        fi
        if (( HTTP_ACCESS_PER_WINDOW_THRESHOLD > NORMAL_PROFILE_MAX_HTTP_ACCESS_PER_WINDOW )); then
            HTTP_ACCESS_PER_WINDOW_THRESHOLD="${NORMAL_PROFILE_MAX_HTTP_ACCESS_PER_WINDOW}"
        fi
    fi

    WHITELIST_IPS="$(resolve_trusted_ips | sed '/^$/d' | sort -u | paste -sd, -)"

    DB_HOST_IPS="$(resolve_host_ips "$(read_panel_env DB_HOST)" | paste -sd, -)"
    if [[ -n "${DB_HOST_IPS}" ]]; then
        for dbip in ${DB_HOST_IPS//,/ }; do
            WHITELIST_IPS="$(append_csv_unique "${WHITELIST_IPS}" "${dbip}")"
        done
    fi

    SSH_TRUSTED_IPS="$(current_ssh_client_ips)"
    if [[ -n "${SSH_TRUSTED_IPS}" ]]; then
        for sship in ${SSH_TRUSTED_IPS//,/ }; do
            WHITELIST_IPS="$(append_csv_unique "${WHITELIST_IPS}" "${sship}")"
        done
    fi

    MANUAL_ESSENTIAL_IPS="$(resolve_manual_essential_ips | paste -sd, -)"
    if [[ -n "${MANUAL_ESSENTIAL_IPS}" ]]; then
        for eip in ${MANUAL_ESSENTIAL_IPS//,/ }; do
            WHITELIST_IPS="$(append_csv_unique "${WHITELIST_IPS}" "${eip}")"
        done
    fi

    TRUSTED_LOGIN_IPS="$(resolve_recent_login_ips "${TRUSTED_LOGIN_TTL_SEC}" | paste -sd, -)"
    WEBSOCKET_TRUSTED_IPS="$(resolve_recent_websocket_ips "${LOG_TAIL_LINES}" '^/api/client/servers/.+/websocket$' | paste -sd, -)"
    if [[ -n "${WEBSOCKET_TRUSTED_IPS}" ]]; then
        for wsip in ${WEBSOCKET_TRUSTED_IPS//,/ }; do
            WHITELIST_IPS="$(append_csv_unique "${WHITELIST_IPS}" "${wsip}")"
        done
    fi
    ensure_whitelist_not_blocked
    ensure_lightweight_block_hooks
    ip_trust_restore_once
    cleanup_stale_brownout_state
    trim_attack_rules

    timestamp="$(date -u '+%Y-%m-%d %H:%M:%S UTC')"

    established="$(safe_cmd "ss -tn state established | awk 'NR>1 {print \$3}' | grep -E '${PORTS_REGEX}' | wc -l")"
    syn_recv="$(safe_cmd "ss -tn state syn-recv | awk 'NR>1 {print \$3}' | grep -E '${PORTS_REGEX}' | wc -l")"
    time_wait="$(safe_cmd "ss -tn state time-wait | awk 'NR>1 {print \$3}' | grep -E '${PORTS_REGEX}' | wc -l")"

    syn_ip_counts="$(extract_remote_ip_counts syn-recv)"
    established_ip_counts="$(extract_remote_ip_counts established)"
    top_established="$(sed -n '1,10p' <<< "${established_ip_counts}")"
    top_syn="$(sed -n '1,10p' <<< "${syn_ip_counts}")"
    if [[ -x "${ACCESS_WINDOW_BIN}" || -f "${ACCESS_WINDOW_HELPER}" ]]; then
        access_window_ran=0
        if [[ "${PTEROPROTECT_ACCESS_WINDOW_RUST:-1}" != "0" && -x "${ACCESS_WINDOW_BIN}" ]]; then
            access_window_timeout="${SAFE_CMD_TIMEOUT_SEC:-${PTEROPROTECT_SAFE_CMD_TIMEOUT_SEC:-8}}"
            [[ "${access_window_timeout}" =~ ^[0-9]+$ ]] || access_window_timeout=8
            if command -v timeout >/dev/null 2>&1; then
                timeout "${access_window_timeout}s" "${ACCESS_WINDOW_BIN}" --log "${PANEL_ACCESS_LOG}" --state "${ACCESS_WINDOW_STATE_FILE}" --out-dir "${ACCESS_WINDOW_DIR}" --window "${HOST_LOG_WINDOW_SEC}" --accepted-ignore-regex "${HTTP_IGNORE_PATH_REGEX}" --overload-ignore-regex "${HTTP_OVERLOAD_IGNORE_PATH_REGEX}" --limiter-ignore-regex "${ACCESS_LIMITER_IGNORE_PATH_REGEX}" --max-ips 8000 --top 500 >/dev/null 2>&1 && access_window_ran=1 || true
            else
                "${ACCESS_WINDOW_BIN}" --log "${PANEL_ACCESS_LOG}" --state "${ACCESS_WINDOW_STATE_FILE}" --out-dir "${ACCESS_WINDOW_DIR}" --window "${HOST_LOG_WINDOW_SEC}" --accepted-ignore-regex "${HTTP_IGNORE_PATH_REGEX}" --overload-ignore-regex "${HTTP_OVERLOAD_IGNORE_PATH_REGEX}" --limiter-ignore-regex "${ACCESS_LIMITER_IGNORE_PATH_REGEX}" --max-ips 8000 --top 500 >/dev/null 2>&1 && access_window_ran=1 || true
            fi
        fi
        if [[ "${access_window_ran}" != "1" && -f "${ACCESS_WINDOW_HELPER}" ]]; then
            safe_cmd "python3 '${ACCESS_WINDOW_HELPER}' --log '${PANEL_ACCESS_LOG}' --state '${ACCESS_WINDOW_STATE_FILE}' --out-dir '${ACCESS_WINDOW_DIR}' --window '${HOST_LOG_WINDOW_SEC}' --accepted-ignore-regex '${HTTP_IGNORE_PATH_REGEX}' --overload-ignore-regex '${HTTP_OVERLOAD_IGNORE_PATH_REGEX}' --limiter-ignore-regex '${ACCESS_LIMITER_IGNORE_PATH_REGEX}' --max-ips 8000 --top 500" >/dev/null
        fi
        access_ip_counts_raw="$(safe_cmd "cat '${ACCESS_WINDOW_DIR}/accepted.txt' 2>/dev/null")"
        http_overload_counts_raw="$(safe_cmd "cat '${ACCESS_WINDOW_DIR}/overload.txt' 2>/dev/null")"
        limiter_access_ip_counts="$(safe_cmd "cat '${ACCESS_WINDOW_DIR}/limiter.txt' 2>/dev/null")"
        HTTP_OVERLOAD_TOTAL_WINDOW="$(read_runtime_json_value "${ACCESS_WINDOW_DIR}/summary.json" overload_total 0)"
    else
    access_ip_counts_raw="$(safe_cmd "tail -n ${LOG_TAIL_LINES} ${PANEL_ACCESS_LOG} 2>/dev/null | awk -v ignore_re='${HTTP_IGNORE_PATH_REGEX}' 'NF >= 9 { path=\$7; status=\$9; gsub(/\\/+/, \"/\", path); if (path ~ ignore_re) next; if (status !~ /^[23][0-9][0-9]$/) next; print \$1 }' | sed 's/,.*//; s/\\[//g; s/\\]//g' | sed '/^$/d' | sort | uniq -c | sort -nr")"
        http_overload_counts_raw=""
        limiter_access_ip_counts="$(extract_access_limiter_ip_counts "${LIMITER_LOG_TAIL_LINES}" "${ACCESS_LIMITER_IGNORE_PATH_REGEX}")"
        HTTP_OVERLOAD_TOTAL_WINDOW=0
    fi
    [[ "${HTTP_OVERLOAD_TOTAL_WINDOW}" =~ ^[0-9]+$ ]] || HTTP_OVERLOAD_TOTAL_WINDOW=0
    access_ip_counts="$(filter_whitelist_ip_counts "${access_ip_counts_raw}")"
    http_overload_counts="$(filter_whitelist_ip_counts "${http_overload_counts_raw}")"
    combined_http_counts_raw="$(printf '%s\n%s\n' "${access_ip_counts_raw}" "${http_overload_counts_raw}" | merge_ip_count_sets)"
    server_identifier_counts="$(extract_server_identifier_counts "${LOG_TAIL_LINES}" "${SELF_DDOS_IGNORE_PATH_REGEX}")"
    server_identifier_ip_stats="$(extract_server_identifier_ip_stats "${LOG_TAIL_LINES}" "${SELF_DDOS_IGNORE_PATH_REGEX}")"
    probe_ip_counts="$(extract_probe_ip_counts "${LOG_TAIL_LINES}" "${PROBE_PATH_REGEX}")"
    sqli_probe_ip_counts="$(extract_sqli_probe_ip_counts "${LOG_TAIL_LINES}")"
    limiter_error_ip_counts="$(extract_limiter_ip_counts "${LIMITER_LOG_TAIL_LINES}")"
    limiter_ip_counts="$(printf '%s\n%s\n' "${limiter_error_ip_counts}" "${limiter_access_ip_counts}" | merge_ip_count_sets)"
    bad_token_ip_counts="$(extract_bad_token_ip_counts "${BAD_TOKEN_LOG_TAIL_LINES}" "${BAD_TOKEN_PATH_REGEX}" "${BAD_TOKEN_STATUS_REGEX}")"
    behavior_ip_stats="$(extract_behavior_ip_stats "${LOG_TAIL_LINES}" "${HTTP_IGNORE_PATH_REGEX}")"
    BEHAVIOR_IP_STATS="${behavior_ip_stats}"
    path_swarm_stats="$(extract_path_swarm_stats "${LOG_TAIL_LINES}" "${HTTP_IGNORE_PATH_REGEX}")"
    error_swarm_stats="$(extract_path_error_swarm_stats "${LOG_TAIL_LINES}" "${HTTP_IGNORE_PATH_REGEX}" "${SWARM_ERROR_STATUS_REGEX}" "${SWARM_ERROR_PATH_REGEX}")"
    fingerprint_stats="$(extract_l7_fingerprint_stats "${LOG_TAIL_LINES}" "${HTTP_IGNORE_PATH_REGEX}")"
    update_heavy_hitter_state "syn" "${syn_ip_counts}"
    update_heavy_hitter_state "established" "${established_ip_counts}"
    update_heavy_hitter_state "http" "${combined_http_counts_raw}"
    update_heavy_hitter_state "probe" "${probe_ip_counts}"
    update_heavy_hitter_state "sqli" "${sqli_probe_ip_counts}"
    update_path_heavy_hitter_state "${path_swarm_stats}"
    detect_l7_fingerprint_floods "${fingerprint_stats}"
    update_fingerprint_baseline "${fingerprint_stats}"
    top_http_access="$(sed -n '1,10p' <<< "${http_overload_counts}")"
    top_http_access_raw="$(sed -n '1,10p' <<< "${http_overload_counts_raw}")"
    top_server_identifiers="$(sed -n '1,10p' <<< "${server_identifier_counts}")"
    top_probe_ips="$(sed -n '1,10p' <<< "${probe_ip_counts}")"
    top_sqli_probe_ips="$(sed -n '1,10p' <<< "${sqli_probe_ip_counts}")"
    top_limiter_ips="$(sed -n '1,10p' <<< "${limiter_ip_counts}")"
    top_bad_token_ips="$(sed -n '1,10p' <<< "${bad_token_ip_counts}")"
    service_pulse_count="$(extract_service_pulse_count "${LOG_TAIL_LINES}" "${SERVICE_ACTIVITY_PATH_REGEX}")"
    [[ "${service_pulse_count}" =~ ^[0-9]+$ ]] || service_pulse_count=0
    service_pulse_delta=$(( service_pulse_count - LAST_SERVICE_PULSE_COUNT ))
    if (( service_pulse_delta < 0 )); then
        service_pulse_delta=0
    fi
    LAST_SERVICE_PULSE_COUNT="${service_pulse_count}"
    limiter_hits="$(safe_cmd "tail -n 400 /var/log/nginx/pterodactyl.app-error.log | grep -E 'pteroprotect_req|pteroprotect_conn' | tail -n 40")"
    chain_dump="$(safe_cmd "iptables -L PTEROPROTECT-HOST -n -v --line-numbers")"
    abuse_chain_dump="$(safe_cmd "iptables -L PTEROPROTECT-HOST-ABUSE -n -v --line-numbers")"
    chain6_dump="$(safe_cmd "ip6tables -L PTEROPROTECT-HOST-V6 -n -v --line-numbers")"
    abuse_chain6_dump="$(safe_cmd "ip6tables -L PTEROPROTECT-HOST-V6-ABUSE -n -v --line-numbers")"
    ipset_v4_dump="$(safe_cmd "ipset list pteroprotect_block_v4")"
    ipset_v6_dump="$(safe_cmd "ipset list pteroprotect_block_v6")"
    conntrack_summary="$(safe_cmd "conntrack -S | tail -n 20")"

    detect_and_block_offenders "${syn_recv}" "${syn_ip_counts}" "${established_ip_counts}" "${http_overload_counts}" \
        "${BLOCK_TTL}" "${SYN_RECV_GLOBAL_THRESHOLD}" "${SYN_RECV_PER_IP_THRESHOLD}" \
        "${ESTABLISHED_PER_IP_THRESHOLD}" "${HTTP_ACCESS_PER_WINDOW_THRESHOLD}"
    detect_self_ddos_tenants "${server_identifier_counts}" "${server_identifier_ip_stats}"
    enforce_locked_owners
    detect_probe_scanners "${probe_ip_counts}"
    detect_sqli_probes "${sqli_probe_ip_counts}"
    detect_limiter_abusers "${limiter_error_ip_counts}"
    detect_limiter_abusers "${limiter_access_ip_counts}" "${ACCESS_LIMITER_REQ_THRESHOLD}" "access-limiter"
    detect_bad_token_abusers "${bad_token_ip_counts}"
    swarm_hits="$(detect_proxy_swarm_patterns "${path_swarm_stats}")"
    [[ "${swarm_hits}" =~ ^[0-9]+$ ]] || swarm_hits=0
    error_swarm_hits="$(detect_error_swarm_patterns "${error_swarm_stats}")"
    [[ "${error_swarm_hits}" =~ ^[0-9]+$ ]] || error_swarm_hits=0
    swarm_hits=$(( swarm_hits + error_swarm_hits ))
    swarm_peak_req=0
    swarm_peak_uniq=0
    while IFS=$'\t' read -r swarm_kind _swarm_path swarm_req swarm_uniq; do
        [[ "${swarm_kind}" == "PATH" ]] || continue
        [[ "${swarm_req}" =~ ^[0-9]+$ ]] || continue
        [[ "${swarm_uniq}" =~ ^[0-9]+$ ]] || continue
        (( swarm_req > swarm_peak_req )) && swarm_peak_req="${swarm_req}"
        (( swarm_uniq > swarm_peak_uniq )) && swarm_peak_uniq="${swarm_uniq}"
    done <<< "${path_swarm_stats}"
    update_ip_trust_from_rate_samples "${syn_ip_counts}" "${established_ip_counts}" "${access_ip_counts}" "${probe_ip_counts}" "${sqli_probe_ip_counts}"
    update_ip_trust_from_behavior_samples "${behavior_ip_stats}"

    top_http_count_raw="$(awk 'NF >= 1 {print $1; exit}' <<< "${access_ip_counts_raw}" 2>/dev/null || true)"
    [[ "${top_http_count_raw}" =~ ^[0-9]+$ ]] || top_http_count_raw=0
    top_http_count="$(awk 'NF >= 1 {print $1; exit}' <<< "${http_overload_counts}" 2>/dev/null || true)"
    [[ "${top_http_count}" =~ ^[0-9]+$ ]] || top_http_count=0

    health_gate_degraded=1
    health_gate_reason="disabled"
    health_gate_age=0
    health_gate_signals=0
    health_gate_p95=0
    if [[ "${REQUIRE_HEALTH_DEGRADATION_FOR_EMERGENCY}" == "1" ]]; then
        health_gate_degraded=0
        now_ts="$(date +%s)"
        health_ts="$(read_runtime_json_value "${HEALTH_SNAPSHOT_FILE}" ts 0)"
        [[ "${health_ts}" =~ ^[0-9]+$ ]] || health_ts=0
        if (( health_ts > 0 )); then
            health_gate_age=$(( now_ts - health_ts ))
        else
            health_gate_age=999999
        fi
        health_gate_signals="$(read_runtime_json_value "${HEALTH_SNAPSHOT_FILE}" signals 0)"
        [[ "${health_gate_signals}" =~ ^[0-9]+$ ]] || health_gate_signals=0
        health_gate_p95="$(read_runtime_json_value "${HEALTH_SNAPSHOT_FILE}" p95_ms 0)"
        health_gate_p95="${health_gate_p95%.*}"
        [[ "${health_gate_p95}" =~ ^[0-9]+$ ]] || health_gate_p95=0
        health_gate_external_ok="$(read_runtime_json_value "${HEALTH_SNAPSHOT_FILE}" external_ok true)"
        health_gate_challenge_ok="$(read_runtime_json_value "${HEALTH_SNAPSHOT_FILE}" challenge_ok true)"

        if (( health_gate_age <= HEALTH_SNAPSHOT_MAX_AGE_SEC )); then
            if (( health_gate_signals >= EMERGENCY_HEALTH_SIGNALS_THRESHOLD )); then
                health_gate_degraded=1
                health_gate_reason="signals=${health_gate_signals}"
            elif (( health_gate_p95 >= EMERGENCY_HEALTH_LATENCY_P95_MS )); then
                health_gate_degraded=1
                health_gate_reason="p95=${health_gate_p95}"
            elif [[ "${health_gate_external_ok}" != "true" || "${health_gate_challenge_ok}" != "true" ]]; then
                health_gate_degraded=1
                health_gate_reason="external_ok=${health_gate_external_ok},challenge_ok=${health_gate_challenge_ok}"
            else
                health_gate_reason="healthy age=${health_gate_age},signals=${health_gate_signals},p95=${health_gate_p95}"
            fi
        else
            health_gate_reason="stale age=${health_gate_age}"
        fi
    fi

    strict_lockdown_signal=0
    if [[ "${STRICT_LOCKDOWN_ENABLED}" == "1" ]] && {
        (( established >= STRICT_LOCKDOWN_ESTABLISHED_THRESHOLD )) ||
        (( syn_recv >= STRICT_LOCKDOWN_SYN_RECV_THRESHOLD )) ||
        (( top_http_count >= STRICT_LOCKDOWN_HTTP_ACCESS_THRESHOLD ));
    }; then
        strict_lockdown_signal=1
    fi

    if [[ "${ADAPTIVE_GUARD_ENABLED}" == "1" ]]; then
        ADAPTIVE_ESTABLISHED_BASE="$(ewma_next "${ADAPTIVE_ESTABLISHED_BASE}" "${established}" "${ADAPTIVE_ALPHA_PCT}")"
        ADAPTIVE_SYN_RECV_BASE="$(ewma_next "${ADAPTIVE_SYN_RECV_BASE}" "${syn_recv}" "${ADAPTIVE_ALPHA_PCT}")"
        ADAPTIVE_HTTP_BASE="$(ewma_next "${ADAPTIVE_HTTP_BASE}" "${top_http_count}" "${ADAPTIVE_ALPHA_PCT}")"
        ADAPTIVE_SERVICE_BASE="$(ewma_next "${ADAPTIVE_SERVICE_BASE}" "${service_pulse_count}" "${ADAPTIVE_ALPHA_PCT}")"
        ADAPTIVE_SAMPLES=$(( ADAPTIVE_SAMPLES + 1 ))
        save_adaptive_state
    fi

    adaptive_ready=0
    adaptive_aggressive_signal=0
    adaptive_emergency_signal=0
    adaptive_brownout_signal=0
    if [[ "${ADAPTIVE_GUARD_ENABLED}" == "1" ]] && (( ADAPTIVE_SAMPLES >= ADAPTIVE_MIN_SAMPLES )); then
        adaptive_ready=1
        est_agg=$(( ADAPTIVE_ESTABLISHED_BASE * ADAPTIVE_AGGRESSIVE_MULTIPLIER_PCT / 100 ))
        syn_agg=$(( ADAPTIVE_SYN_RECV_BASE * ADAPTIVE_AGGRESSIVE_MULTIPLIER_PCT / 100 ))
        http_agg=$(( ADAPTIVE_HTTP_BASE * ADAPTIVE_AGGRESSIVE_MULTIPLIER_PCT / 100 ))
        svc_agg=$(( ADAPTIVE_SERVICE_BASE * ADAPTIVE_AGGRESSIVE_MULTIPLIER_PCT / 100 ))
        (( est_agg < MODE_AGGRESSIVE_ESTABLISHED_THRESHOLD )) && est_agg="${MODE_AGGRESSIVE_ESTABLISHED_THRESHOLD}"
        (( syn_agg < MODE_AGGRESSIVE_SYN_RECV_THRESHOLD )) && syn_agg="${MODE_AGGRESSIVE_SYN_RECV_THRESHOLD}"
        (( http_agg < MODE_AGGRESSIVE_HTTP_ACCESS_THRESHOLD )) && http_agg="${MODE_AGGRESSIVE_HTTP_ACCESS_THRESHOLD}"
        (( svc_agg < SERVICE_ACTIVITY_AGGRESSIVE_THRESHOLD )) && svc_agg="${SERVICE_ACTIVITY_AGGRESSIVE_THRESHOLD}"

        est_emg=$(( ADAPTIVE_ESTABLISHED_BASE * ADAPTIVE_EMERGENCY_MULTIPLIER_PCT / 100 ))
        syn_emg=$(( ADAPTIVE_SYN_RECV_BASE * ADAPTIVE_EMERGENCY_MULTIPLIER_PCT / 100 ))
        http_emg=$(( ADAPTIVE_HTTP_BASE * ADAPTIVE_EMERGENCY_MULTIPLIER_PCT / 100 ))
        svc_emg=$(( ADAPTIVE_SERVICE_BASE * ADAPTIVE_EMERGENCY_MULTIPLIER_PCT / 100 ))
        (( est_emg < MODE_EMERGENCY_ESTABLISHED_THRESHOLD )) && est_emg="${MODE_EMERGENCY_ESTABLISHED_THRESHOLD}"
        (( syn_emg < MODE_EMERGENCY_SYN_RECV_THRESHOLD )) && syn_emg="${MODE_EMERGENCY_SYN_RECV_THRESHOLD}"
        (( http_emg < MODE_EMERGENCY_HTTP_ACCESS_THRESHOLD )) && http_emg="${MODE_EMERGENCY_HTTP_ACCESS_THRESHOLD}"
        (( svc_emg < SERVICE_ACTIVITY_EMERGENCY_THRESHOLD )) && svc_emg="${SERVICE_ACTIVITY_EMERGENCY_THRESHOLD}"

        if (( established >= est_agg )) || (( syn_recv >= syn_agg )) || (( top_http_count >= http_agg )) || (( service_pulse_count >= svc_agg )); then
            adaptive_aggressive_signal=1
        fi
        if (( established >= est_emg )) || (( syn_recv >= syn_emg )) || (( top_http_count >= http_emg )) || (( service_pulse_count >= svc_emg )); then
            adaptive_emergency_signal=1
        fi

        brownout_est=$(( ADAPTIVE_ESTABLISHED_BASE * ADAPTIVE_BROWNOUT_MULTIPLIER_PCT / 100 ))
        brownout_syn=$(( ADAPTIVE_SYN_RECV_BASE * ADAPTIVE_BROWNOUT_MULTIPLIER_PCT / 100 ))
        brownout_http=$(( ADAPTIVE_HTTP_BASE * ADAPTIVE_BROWNOUT_MULTIPLIER_PCT / 100 ))
        (( brownout_est < MODE_EMERGENCY_ESTABLISHED_THRESHOLD * 2 )) && brownout_est=$(( MODE_EMERGENCY_ESTABLISHED_THRESHOLD * 2 ))
        (( brownout_syn < MODE_EMERGENCY_SYN_RECV_THRESHOLD * 2 )) && brownout_syn=$(( MODE_EMERGENCY_SYN_RECV_THRESHOLD * 2 ))
        (( brownout_http < MODE_EMERGENCY_HTTP_ACCESS_THRESHOLD * 2 )) && brownout_http=$(( MODE_EMERGENCY_HTTP_ACCESS_THRESHOLD * 2 ))
        if (( established >= brownout_est )) || (( syn_recv >= brownout_syn )) || (( top_http_count >= brownout_http )); then
            adaptive_brownout_signal=1
        fi
    fi

    desired_mode="normal"
    desired_reason="steady-state"
    desired_ttl=0
    if [[ "${AUTO_MODE_ENABLED}" == "1" ]]; then
        aggressive_signal=0
        swarm_mode_signal=0
        http_only_est_floor=$(( MODE_AGGRESSIVE_ESTABLISHED_THRESHOLD / 4 ))
        http_only_syn_floor=$(( MODE_AGGRESSIVE_SYN_RECV_THRESHOLD / 4 ))
        http_only_service_floor=$(( SERVICE_ACTIVITY_AGGRESSIVE_THRESHOLD / 2 ))
        (( http_only_est_floor < 10 )) && http_only_est_floor=10
        (( http_only_syn_floor < 5 )) && http_only_syn_floor=5
        (( http_only_service_floor < 10 )) && http_only_service_floor=10

        emergency_load_signal=0
        emergency_delay_signal=0
        if (( established >= MODE_EMERGENCY_ESTABLISHED_THRESHOLD )) || (( syn_recv >= MODE_EMERGENCY_SYN_RECV_THRESHOLD )) || (( top_http_count >= MODE_EMERGENCY_HTTP_ACCESS_THRESHOLD )); then
            emergency_load_signal=1
        fi
        if (( service_pulse_count >= SERVICE_ACTIVITY_EMERGENCY_THRESHOLD )) || (( service_pulse_delta >= SERVICE_ACTIVITY_DELTA_EMERGENCY )); then
            emergency_delay_signal=1
        fi

        if (( strict_lockdown_signal == 1 && health_gate_degraded == 1 )); then
            desired_mode="emergency"
            desired_reason="strict-lockdown established=${established},syn_recv=${syn_recv},top_http=${top_http_count},service_pulse=${service_pulse_count},service_delta=${service_pulse_delta},health=${health_gate_reason}"
            desired_ttl="${MODE_EMERGENCY_TTL_SEC}"
        elif (( swarm_hits >= 1 )) && {
            (( swarm_peak_req >= SWARM_EMERGENCY_REQ_THRESHOLD )) ||
            (( swarm_peak_uniq >= SWARM_EMERGENCY_UNIQUE_IP_THRESHOLD ));
        } && (( health_gate_degraded == 1 )); then
            desired_mode="emergency"
            desired_reason="proxy-swarm req=${swarm_peak_req},uniq=${swarm_peak_uniq},hits=${swarm_hits},top_http=${top_http_count},health=${health_gate_reason}"
            desired_ttl="${MODE_EMERGENCY_TTL_SEC}"
        elif (( emergency_load_signal == 1 )) && (( emergency_delay_signal == 1 )) && (( health_gate_degraded == 1 )); then
            desired_mode="emergency"
            desired_reason="established=${established},syn_recv=${syn_recv},top_http=${top_http_count},service_pulse=${service_pulse_count},service_delta=${service_pulse_delta},health=${health_gate_reason}"
            desired_ttl="${MODE_EMERGENCY_TTL_SEC}"
        elif (( adaptive_emergency_signal == 1 && health_gate_degraded == 1 )); then
            desired_mode="emergency"
            desired_reason="adaptive-shock established=${established},syn_recv=${syn_recv},top_http=${top_http_count},service_pulse=${service_pulse_count},samples=${ADAPTIVE_SAMPLES},health=${health_gate_reason}"
            desired_ttl="${MODE_EMERGENCY_TTL_SEC}"
        else
            if (( swarm_hits >= 1 )) && {
                (( health_gate_degraded == 1 )) ||
                (( top_http_count >= SWARM_MODE_MIN_TOP_HTTP )) ||
                (( top_http_count >= MODE_AGGRESSIVE_HTTP_ACCESS_THRESHOLD )) ||
                (( established >= http_only_est_floor )) ||
                (( syn_recv >= http_only_syn_floor )) ||
                (( service_pulse_count >= http_only_service_floor ));
            }; then
                swarm_mode_signal=1
            fi

            if (( established >= MODE_AGGRESSIVE_ESTABLISHED_THRESHOLD )) || (( syn_recv >= MODE_AGGRESSIVE_SYN_RECV_THRESHOLD )) || (( service_pulse_count >= SERVICE_ACTIVITY_AGGRESSIVE_THRESHOLD )) || (( service_pulse_delta >= SERVICE_ACTIVITY_DELTA_AGGRESSIVE )) || (( swarm_mode_signal == 1 )) || (( strict_lockdown_signal == 1 )) || (( adaptive_emergency_signal == 1 )) || (( emergency_load_signal == 1 )); then
                aggressive_signal=1
            elif (( top_http_count >= MODE_AGGRESSIVE_HTTP_ACCESS_THRESHOLD )); then
                # Avoid false-positive aggressive mode when only a single high-HTTP
                # sample appears without connection pressure.
                if (( established >= http_only_est_floor )) || (( syn_recv >= http_only_syn_floor )) || (( service_pulse_count >= http_only_service_floor )) || (( top_http_count >= (MODE_AGGRESSIVE_HTTP_ACCESS_THRESHOLD * MODE_AGGRESSIVE_HTTP_ONLY_FACTOR_PCT / 100) )); then
                    aggressive_signal=1
                fi
            fi
        fi

        if (( aggressive_signal == 1 )); then
            desired_mode="aggressive"
            desired_reason="established=${established},syn_recv=${syn_recv},top_http=${top_http_count},top_http_raw=${top_http_count_raw},service_pulse=${service_pulse_count},service_delta=${service_pulse_delta},swarm=${swarm_hits},swarm_mode=${swarm_mode_signal},health_gate=${health_gate_reason}"
            desired_ttl="${MODE_AGGRESSIVE_TTL_SEC}"
        elif (( adaptive_aggressive_signal == 1 )); then
            desired_mode="aggressive"
            desired_reason="adaptive-rise established=${established},syn_recv=${syn_recv},top_http=${top_http_count},service_pulse=${service_pulse_count},samples=${ADAPTIVE_SAMPLES}"
            desired_ttl="${MODE_AGGRESSIVE_TTL_SEC}"
        fi

        if [[ "${ADAPTIVE_BROWNOUT_ENABLED}" == "1" ]] && (( adaptive_brownout_signal == 1 )); then
            adaptive_trigger_brownout "${ADAPTIVE_BROWNOUT_TTL_SEC}" "${ADAPTIVE_BROWNOUT_MIN_INTERVAL_SEC}"
        fi
    fi
    set_mode_state "${desired_mode}" "${desired_reason}" "${desired_ttl}"
    apply_emergency_nginx_profile "${desired_mode}"

    if (( strict_lockdown_signal == 1 && health_gate_degraded == 1 )); then
        set_lockdown_state "1" "established=${established},syn_recv=${syn_recv},top_http=${top_http_count}" "${STRICT_LOCKDOWN_TTL_SEC}"
    elif [[ "${desired_mode}" == "emergency" ]]; then
        set_lockdown_state "1" "${desired_reason}" "${MODE_EMERGENCY_TTL_SEC}"
    else
        set_lockdown_state "0" "" "0"
    fi

    {
        echo "=== ${timestamp} ==="
        echo "summary established=${established} syn_recv=${syn_recv} time_wait=${time_wait}"
        echo "mitigation dynamic_enabled=${DYNAMIC_BLOCK_ENABLED} block_ttl=${BLOCK_TTL} syn_global_threshold=${SYN_RECV_GLOBAL_THRESHOLD} syn_per_ip_threshold=${SYN_RECV_PER_IP_THRESHOLD} est_per_ip_threshold=${ESTABLISHED_PER_IP_THRESHOLD} http_access_threshold=${HTTP_ACCESS_PER_WINDOW_THRESHOLD} trusted_login_ttl=${TRUSTED_LOGIN_TTL_SEC} trusted_login_multiplier=${TRUSTED_LOGIN_THRESHOLD_MULTIPLIER} clear_threshold_signals=${CLEAR_THRESHOLD_SIGNALS} clear_threshold_hard_multiplier=${CLEAR_THRESHOLD_HARD_MULTIPLIER} escalation_window=${ESCALATION_WINDOW_SEC} escalation_multiplier=${ESCALATION_MULTIPLIER} escalation_max_steps=${MAX_ESCALATION_STEPS} max_block_ttl=${MAX_BLACKHOLE_TTL_SEC} block_confidence_min=${BLOCK_CONFIDENCE_MIN} block_impact_max=${BLOCK_IMPACT_MAX} challenge_confidence_min=${CHALLENGE_CONFIDENCE_MIN} challenge_impact_max=${CHALLENGE_IMPACT_MAX} heavy_hitter_max_keys=${HEAVY_HITTER_MAX_KEYS}"
        echo "--- top_established ---"
        echo "${top_established:-none}"
        echo "--- top_syn_recv ---"
        echo "${top_syn:-none}"
        echo "--- top_http_access_effective(non-whitelist) ---"
        echo "${top_http_access:-none}"
        echo "--- top_http_access_raw(all) ---"
        echo "${top_http_access_raw:-none}"
        echo "--- top_server_identifiers ---"
        echo "${top_server_identifiers:-none}"
        echo "--- top_probe_ips ---"
        echo "${top_probe_ips:-none}"
        echo "--- top_sqli_probe_ips ---"
        echo "${top_sqli_probe_ips:-none}"
        echo "--- top_nginx_limiter_ips ---"
        echo "${top_limiter_ips:-none}"
        echo "--- top_bad_token_ips ---"
        echo "${top_bad_token_ips:-none}"
        echo "--- service_pulse ---"
        echo "count=${service_pulse_count} delta=${service_pulse_delta} regex=${SERVICE_ACTIVITY_PATH_REGEX} swarm_hits=${swarm_hits:-0}"
        echo "--- health_gate ---"
        echo "require=${REQUIRE_HEALTH_DEGRADATION_FOR_EMERGENCY} degraded=${health_gate_degraded} reason=${health_gate_reason} file=${HEALTH_SNAPSHOT_FILE}"
        echo "--- adaptive_guard ---"
        echo "enabled=${ADAPTIVE_GUARD_ENABLED} samples=${ADAPTIVE_SAMPLES} alpha_pct=${ADAPTIVE_ALPHA_PCT} ready=${adaptive_ready}"
        echo "baseline established=${ADAPTIVE_ESTABLISHED_BASE} syn_recv=${ADAPTIVE_SYN_RECV_BASE} top_http=${ADAPTIVE_HTTP_BASE} service_pulse=${ADAPTIVE_SERVICE_BASE}"
        echo "signals aggressive=${adaptive_aggressive_signal} emergency=${adaptive_emergency_signal} brownout=${adaptive_brownout_signal}"
        echo "--- nginx_limiter_hits ---"
        echo "${limiter_hits:-none}"
        echo "--- iptables_pteroprotect_host ---"
        echo "${chain_dump:-none}"
        echo "--- iptables_pteroprotect_host_abuse ---"
        echo "${abuse_chain_dump:-none}"
        echo "--- ip6tables_pteroprotect_host ---"
        echo "${chain6_dump:-none}"
        echo "--- ip6tables_pteroprotect_host_abuse ---"
        echo "${abuse_chain6_dump:-none}"
        echo "--- ipset_block_v4 ---"
        echo "${ipset_v4_dump:-none}"
        echo "--- ipset_block_v6 ---"
        echo "${ipset_v6_dump:-none}"
        echo "--- conntrack_summary ---"
        echo "${conntrack_summary:-none}"
        echo
    } >> "${LOG_FILE}"

    {
        echo "=== ${timestamp} ==="
        echo "summary established=${established} syn_recv=${syn_recv} time_wait=${time_wait}"
        echo "mitigation dynamic_enabled=${DYNAMIC_BLOCK_ENABLED} block_ttl=${BLOCK_TTL} syn_global_threshold=${SYN_RECV_GLOBAL_THRESHOLD} syn_per_ip_threshold=${SYN_RECV_PER_IP_THRESHOLD} est_per_ip_threshold=${ESTABLISHED_PER_IP_THRESHOLD} http_access_threshold=${HTTP_ACCESS_PER_WINDOW_THRESHOLD} trusted_login_ttl=${TRUSTED_LOGIN_TTL_SEC} trusted_login_multiplier=${TRUSTED_LOGIN_THRESHOLD_MULTIPLIER} clear_threshold_signals=${CLEAR_THRESHOLD_SIGNALS} clear_threshold_hard_multiplier=${CLEAR_THRESHOLD_HARD_MULTIPLIER} escalation_window=${ESCALATION_WINDOW_SEC} escalation_multiplier=${ESCALATION_MULTIPLIER} escalation_max_steps=${MAX_ESCALATION_STEPS} max_block_ttl=${MAX_BLACKHOLE_TTL_SEC} block_confidence_min=${BLOCK_CONFIDENCE_MIN} block_impact_max=${BLOCK_IMPACT_MAX} challenge_confidence_min=${CHALLENGE_CONFIDENCE_MIN} challenge_impact_max=${CHALLENGE_IMPACT_MAX} heavy_hitter_max_keys=${HEAVY_HITTER_MAX_KEYS}"
        echo "--- top_established ---"
        echo "${top_established:-none}"
        echo "--- top_syn_recv ---"
        echo "${top_syn:-none}"
        echo "--- top_http_access_effective(non-whitelist) ---"
        echo "${top_http_access:-none}"
        echo "--- top_http_access_raw(all) ---"
        echo "${top_http_access_raw:-none}"
        echo "--- top_server_identifiers ---"
        echo "${top_server_identifiers:-none}"
        echo "--- top_probe_ips ---"
        echo "${top_probe_ips:-none}"
        echo "--- top_sqli_probe_ips ---"
        echo "${top_sqli_probe_ips:-none}"
        echo "--- top_nginx_limiter_ips ---"
        echo "${top_limiter_ips:-none}"
        echo "--- top_bad_token_ips ---"
        echo "${top_bad_token_ips:-none}"
        echo "--- service_pulse ---"
        echo "count=${service_pulse_count} delta=${service_pulse_delta} regex=${SERVICE_ACTIVITY_PATH_REGEX}"
    } > "${LATEST_FILE}"

    trim_lines "${LOG_FILE}" 4000
    if [[ -f "${GUARD_HOME}/scripts/pteroprotect_site_blacklist.py" ]]; then
        python3 "${GUARD_HOME}/scripts/pteroprotect_site_blacklist.py" sync >/dev/null 2>&1 || true
    fi
    sleep "${SAMPLE_INTERVAL_SEC}"
done
