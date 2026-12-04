#include "db_guard.h"
#include "logger.h"
#include <mysql/mysql.h>
#include <openssl/sha.h>
#include <sstream>
#include <cstring>
#include <cctype>
#include <algorithm>
#include <iomanip>
#include <cstdlib>
#include <sys/wait.h>
#include <random>

namespace {
std::string get_panel_dir() {
    const char* env_panel_dir = std::getenv("DANN_PANEL_DIR");
    if (env_panel_dir && *env_panel_dir) {
        return env_panel_dir;
    }

    return "/var/www/pterodactyl";
}

std::string shell_quote(const std::string& value) {
    std::string escaped = "'";
    for (char c : value) {
        if (c == '\'') {
            escaped += "'\\''";
        } else {
            escaped += c;
        }
    }
    escaped += "'";
    return escaped;
}

std::string normalize_reason_for_cli(const std::string& reason) {
    std::string out;
    out.reserve(reason.size());
    for (char c : reason) {
        if (c == '\n' || c == '\r' || c == '\t') out.push_back(' ');
        else out.push_back(c);
    }
    const size_t max_len = 512;
    if (out.size() > max_len) out.resize(max_len);
    return out;
}

std::string sha256_hex(const std::string& value) {
    unsigned char digest[SHA256_DIGEST_LENGTH];
    SHA256(reinterpret_cast<const unsigned char*>(value.data()), value.size(), digest);

    std::ostringstream out;
    out << std::hex << std::setfill('0');
    for (unsigned char byte : digest) {
        out << std::setw(2) << static_cast<unsigned int>(byte);
    }
    return out.str();
}

std::string make_ledger_action_id() {
    std::random_device rd;
    std::mt19937_64 gen(rd());
    std::uniform_int_distribution<int> dist(0, 255);

    std::ostringstream out;
    out << std::hex << std::setfill('0');
    for (int i = 0; i < 16; ++i) {
        out << std::setw(2) << dist(gen);
    }
    return out.str();
}

std::string ledger_canonical(
    const std::string& action_id,
    const std::string& action_type,
    const std::string& status,
    const std::string& reverses_action_id,
    const std::string& server_id,
    const std::string& server_uuid,
    const std::string& user_id,
    const std::string& actor_type,
    const std::string& actor_id,
    const std::string& source_path,
    const std::string& quarantine_path,
    const std::string& file_name,
    const std::string& sha256,
    const std::string& size_bytes,
    const std::string& reason,
    const std::string& evidence_json,
    const std::string& prev_hash
) {
    std::ostringstream out;
    out << action_id << '|' << action_type << '|' << status << '|' << reverses_action_id
        << '|' << server_id << '|' << server_uuid << '|' << user_id
        << '|' << actor_type << '|' << actor_id << '|' << source_path
        << '|' << quarantine_path << '|' << file_name << '|' << sha256
        << '|' << size_bytes << '|' << reason << '|' << evidence_json
        << '|' << prev_hash;
    return out.str();
}

unsigned int mysql_ssl_mode_from_string(const std::string& raw) {
    std::string mode = raw;
    std::transform(mode.begin(), mode.end(), mode.begin(), [](unsigned char c) {
        return static_cast<char>(std::tolower(c));
    });
    if (mode == "disabled" || mode == "disable" || mode == "off") return SSL_MODE_DISABLED;
    if (mode == "preferred" || mode == "prefer") return SSL_MODE_PREFERRED;
    if (mode == "required" || mode == "require") return SSL_MODE_REQUIRED;
    if (mode == "verify_identity" || mode == "verify-identity") return SSL_MODE_VERIFY_IDENTITY;
    return SSL_MODE_VERIFY_CA;
}

bool try_panel_suspend(int server_id, const std::string& reason) {
    if (server_id <= 0) return false;

    const std::string reason_arg = normalize_reason_for_cli(reason);
    std::ostringstream cmd;
    cmd << "cd " << shell_quote(get_panel_dir()) << " && php artisan p:server:guard-suspension "
        << server_id
        << " --reason=" << shell_quote(reason_arg)
        << " --action=suspend --no-interaction >/dev/null 2>&1";

    int rc = std::system(cmd.str().c_str());
    if (rc == -1) return false;
    if (WIFEXITED(rc) && WEXITSTATUS(rc) == 0) return true;
    return false;
}
}

DatabaseGuard::DatabaseGuard() : conn(nullptr), ssl_mode("preferred"), has_suspended_column(true) {}

DatabaseGuard::~DatabaseGuard() {
    if (conn) {
        mysql_close(conn);
        conn = nullptr;
    }
}

bool DatabaseGuard::init(const std::string& h, const std::string& u,
                         const std::string& p, const std::string& db_name,
                         const std::string& tls_mode, const std::string& tls_ca) {
    std::lock_guard<std::recursive_mutex> lock(mutex_);
    host = h;
    user = u;
    password = p;
    dbname = db_name;
    ssl_mode = tls_mode.empty() ? "preferred" : tls_mode;
    ssl_ca = tls_ca;
    return connect();
}

bool DatabaseGuard::connect() {
    std::lock_guard<std::recursive_mutex> lock(mutex_);
    if (conn) {
        mysql_close(conn);
        conn = nullptr;
    }

    conn = mysql_init(nullptr);
    if (!conn) {
        logger.error("MySQL init failed");
        return false;
    }

    unsigned int ssl_mode_opt = mysql_ssl_mode_from_string(ssl_mode);
    if (mysql_options(conn, MYSQL_OPT_SSL_MODE, &ssl_mode_opt) != 0) {
        logger.error("MySQL TLS mode configuration failed");
        mysql_close(conn);
        conn = nullptr;
        return false;
    }
    if (!ssl_ca.empty() && mysql_options(conn, MYSQL_OPT_SSL_CA, ssl_ca.c_str()) != 0) {
        logger.error("MySQL TLS CA configuration failed: " + ssl_ca);
        mysql_close(conn);
        conn = nullptr;
        return false;
    }
    if (ssl_mode_opt == SSL_MODE_DISABLED) {
        logger.warn("MySQL TLS is disabled by configuration; do not use this for remote databases");
    }

    if (!mysql_real_connect(conn, host.c_str(), user.c_str(), password.c_str(),
                            dbname.c_str(), 3306, nullptr, 0)) {
        logger.error("MySQL connect failed: " + std::string(mysql_error(conn)));
        mysql_close(conn);
        conn = nullptr;
        return false;
    }

    mysql_set_character_set(conn, "utf8mb4");
    logger.info("✅ MySQL Connected");

    has_suspended_column = column_exists("servers", "suspended");
    if (!has_suspended_column)
        logger.warn("servers table missing 'suspended' column; using status-only suspension");

    return true;
}

bool DatabaseGuard::ensure_connection() {
    std::lock_guard<std::recursive_mutex> lock(mutex_);
    if (!conn) return connect();
    if (mysql_ping(conn) != 0) {
        logger.warn("MySQL reconnecting...");
        return connect();
    }
    return true;
}

bool DatabaseGuard::escape(const std::string& s, std::string& out) {
    std::lock_guard<std::recursive_mutex> lock(mutex_);
    out.clear();
    if (!ensure_connection()) return false;
    out.resize(s.size() * 2 + 1);
    unsigned long len = mysql_real_escape_string(conn, &out[0], s.c_str(), (unsigned long)s.size());
    out.resize(len);
    return true;
}

bool DatabaseGuard::column_exists(const std::string& table, const std::string& column) {
    std::lock_guard<std::recursive_mutex> lock(mutex_);
    if (!conn) return false;

    std::string db_q, table_q, column_q;
    if (!escape(dbname, db_q) || !escape(table, table_q) || !escape(column, column_q)) {
        logger.error("column_exists escaping failed");
        return false;
    }

    std::ostringstream q;
    q << "SELECT COUNT(*) FROM information_schema.COLUMNS "
      << "WHERE TABLE_SCHEMA = '" << db_q << "' "
      << "AND TABLE_NAME = '" << table_q << "' "
      << "AND COLUMN_NAME = '" << column_q << "' LIMIT 1";

    if (mysql_query(conn, q.str().c_str()) != 0) {
        logger.warn("column_exists query failed: " + std::string(mysql_error(conn)));
        return false;
    }

    MYSQL_RES* result = mysql_store_result(conn);
    if (!result) return false;
    MYSQL_ROW row = mysql_fetch_row(result);
    bool exists = row && row[0] && atoi(row[0]) > 0;
    mysql_free_result(result);
    return exists;
}

ServerInfo DatabaseGuard::get_server_info(const std::string& uuid) {
    std::lock_guard<std::recursive_mutex> lock(mutex_);
    ServerInfo info;
    info.id = -1;
    info.owner_id = -1;
    info.uuid = uuid;

    if (!ensure_connection()) return info;

    std::ostringstream query;
    query << "SELECT id, name, owner_id, egg_id, status, ";
    if (has_suspended_column) {
        query << "suspended ";
    } else {
        query << "0 ";
    }
    std::string uuid_q;
    if (!escape(uuid, uuid_q)) {
        logger.error("get_server_info escaping failed");
        return info;
    }
    query << "FROM servers WHERE uuid = '" << uuid_q << "' LIMIT 1";

    if (mysql_query(conn, query.str().c_str())) {
        logger.error("get_server_info query failed: " + std::string(mysql_error(conn)));
        return info;
    }

    MYSQL_RES* result = mysql_store_result(conn);
    if (!result) return info;

    MYSQL_ROW row = mysql_fetch_row(result);
    int owner_id = -1;
    int egg_id = -1;
    if (row) {
        info.id = row[0] ? atoi(row[0]) : -1;
        info.name = row[1] ? row[1] : "";
        owner_id = row[2] ? atoi(row[2]) : -1;
        info.owner_id = owner_id;
        egg_id = row[3] ? atoi(row[3]) : -1;
        info.egg_id = egg_id;
        info.status = row[4] ? row[4] : "";
        info.suspended = (row[5] && atoi(row[5]) != 0) || info.status == "suspended";
        mysql_free_result(result);

        if (owner_id > 0) {
            std::ostringstream user_query;
            user_query << "SELECT username, email, name_first, name_last FROM users WHERE id = " << owner_id << " LIMIT 1";

            if (mysql_query(conn, user_query.str().c_str()) == 0) {
                MYSQL_RES* user_result = mysql_store_result(conn);
                if (user_result) {
                    MYSQL_ROW user_row = mysql_fetch_row(user_result);
                    if (user_row) {
                        info.username   = user_row[0] ? user_row[0] : "";
                        info.email      = user_row[1] ? user_row[1] : "";
                        info.first_name = user_row[2] ? user_row[2] : "";
                        info.last_name  = user_row[3] ? user_row[3] : "";
                    }
                    mysql_free_result(user_result);
                }
            } else {
                logger.error("get_server_info user query failed: " + std::string(mysql_error(conn)));
            }
        }

        if (egg_id > 0) {
            std::ostringstream egg_query;
            egg_query << "SELECT e.name, n.name FROM eggs e "
                      << "LEFT JOIN nests n ON e.nest_id = n.id "
                      << "WHERE e.id = " << egg_id << " LIMIT 1";

            if (mysql_query(conn, egg_query.str().c_str()) == 0) {
                MYSQL_RES* egg_result = mysql_store_result(conn);
                if (egg_result) {
                    MYSQL_ROW egg_row = mysql_fetch_row(egg_result);
                    if (egg_row) {
                        info.egg_name  = egg_row[0] ? egg_row[0] : "";
                        info.nest_name = egg_row[1] ? egg_row[1] : "";
                    }
                    mysql_free_result(egg_result);
                }
            } else {
                logger.error("get_server_info egg query failed: " + std::string(mysql_error(conn)));
            }
        }
    } else {
        mysql_free_result(result);
    }

    return info;
}

std::string DatabaseGuard::get_server_uuid_by_id(int server_id) {
    std::lock_guard<std::recursive_mutex> lock(mutex_);
    if (server_id <= 0 || !ensure_connection()) return "";

    std::ostringstream query;
    query << "SELECT uuid FROM servers WHERE id = " << server_id << " LIMIT 1";
    if (mysql_query(conn, query.str().c_str()) != 0) {
        logger.error("get_server_uuid_by_id failed: " + std::string(mysql_error(conn)));
        return "";
    }

    MYSQL_RES* result = mysql_store_result(conn);
    if (!result) return "";
    MYSQL_ROW row = mysql_fetch_row(result);
    std::string uuid = (row && row[0]) ? row[0] : "";
    mysql_free_result(result);
    return uuid;
}

bool DatabaseGuard::has_recent_violation(int server_id, int within_minutes) {
    std::lock_guard<std::recursive_mutex> lock(mutex_);
    if (server_id <= 0 || !ensure_connection()) return false;
    if (within_minutes < 1) within_minutes = 1;

    std::ostringstream query;
    query << "SELECT 1 FROM user_violations WHERE server_id = " << server_id
          << " AND created_at >= DATE_SUB(NOW(), INTERVAL " << within_minutes
          << " MINUTE) LIMIT 1";
    if (mysql_query(conn, query.str().c_str()) != 0) {
        logger.error("has_recent_violation failed: " + std::string(mysql_error(conn)));
        return false;
    }

    MYSQL_RES* result = mysql_store_result(conn);
    if (!result) return false;
    MYSQL_ROW row = mysql_fetch_row(result);
    bool found = row != nullptr;
    mysql_free_result(result);
    return found;
}

bool DatabaseGuard::is_server_owned_by_admin(int server_id) {
    std::lock_guard<std::recursive_mutex> lock(mutex_);
    if (server_id <= 0 || !ensure_connection()) return false;

    std::ostringstream query;
    query << "SELECT 1 FROM servers s JOIN users u ON u.id = s.owner_id "
          << "WHERE s.id = " << server_id << " AND u.root_admin = 1 LIMIT 1";
    if (mysql_query(conn, query.str().c_str()) != 0) {
        logger.error("is_server_owned_by_admin failed: " + std::string(mysql_error(conn)));
        return false;
    }

    MYSQL_RES* result = mysql_store_result(conn);
    if (!result) return false;
    MYSQL_ROW row = mysql_fetch_row(result);
    bool owned = row != nullptr;
    mysql_free_result(result);
    return owned;
}

std::vector<std::string> DatabaseGuard::get_all_server_uuids() {
    std::lock_guard<std::recursive_mutex> lock(mutex_);
    std::vector<std::string> uuids;
    if (!ensure_connection()) return uuids;

    const char* query = "SELECT uuid FROM servers WHERE uuid IS NOT NULL AND uuid != ''";
    if (mysql_query(conn, query) != 0) {
        logger.error("get_all_server_uuids failed: " + std::string(mysql_error(conn)));
        return uuids;
    }

    MYSQL_RES* result = mysql_store_result(conn);
    if (!result) return uuids;

    MYSQL_ROW row;
    while ((row = mysql_fetch_row(result)) != nullptr) {
        if (row[0] && *row[0]) {
            std::string uuid = row[0];
            if (!uuid.empty()) uuids.push_back(uuid);
        }
    }

    mysql_free_result(result);
    return uuids;
}

std::vector<ServerActivityEntry> DatabaseGuard::get_recent_server_activity(int server_id, long long after_id, int limit) {
    std::lock_guard<std::recursive_mutex> lock(mutex_);
    std::vector<ServerActivityEntry> rows;
    if (server_id <= 0 || limit <= 0) return rows;
    if (!ensure_connection()) return rows;

    std::ostringstream query;
    query << "SELECT al.id, al.event, al.ip, al.properties "
          << "FROM activity_logs al "
          << "JOIN activity_log_subjects als ON als.activity_log_id = al.id "
          << "WHERE als.subject_type = 'server' "
          << "AND als.subject_id = " << server_id << " "
          << "AND (al.actor_id IS NULL OR al.actor_id <> 1) "
          << "AND al.id > " << after_id << " "
          << "ORDER BY al.id ASC "
          << "LIMIT " << limit;

    if (mysql_query(conn, query.str().c_str()) != 0) {
        logger.error("get_recent_server_activity failed: " + std::string(mysql_error(conn)));
        return rows;
    }

    MYSQL_RES* result = mysql_store_result(conn);
    if (!result) return rows;

    MYSQL_ROW row;
    while ((row = mysql_fetch_row(result)) != nullptr) {
        ServerActivityEntry entry;
        entry.id = row[0] ? atoll(row[0]) : 0;
        entry.event = row[1] ? row[1] : "";
        entry.ip = row[2] ? row[2] : "";
        entry.properties_json = row[3] ? row[3] : "";
        rows.push_back(entry);
    }

    mysql_free_result(result);
    return rows;
}

std::vector<ServerActivityEntry> DatabaseGuard::get_recent_activity(long long after_id, int limit) {
    std::lock_guard<std::recursive_mutex> lock(mutex_);
    std::vector<ServerActivityEntry> rows;
    if (limit <= 0) return rows;
    if (!ensure_connection()) return rows;

    std::ostringstream query;
    query << "SELECT al.id, COALESCE(al.event,''), COALESCE(al.ip,''), COALESCE(al.properties,'{}'), "
          << "COALESCE(al.timestamp,''), COALESCE(al.actor_id,0), COALESCE(MAX(u.username),''), "
          << "COALESCE(MAX(s.id),0), COALESCE(MAX(s.uuid),''), COALESCE(MAX(s.name),'') "
          << "FROM activity_logs al "
          << "LEFT JOIN users u ON u.id = al.actor_id "
          << "LEFT JOIN activity_log_subjects als ON als.activity_log_id = al.id AND als.subject_type = 'server' "
          << "LEFT JOIN servers s ON s.id = als.subject_id "
          << "WHERE al.id > " << after_id << " "
          << "GROUP BY al.id, al.event, al.ip, al.properties, al.timestamp, al.actor_id "
          << "ORDER BY al.id ASC LIMIT " << limit;

    if (mysql_query(conn, query.str().c_str()) != 0) {
        logger.error("get_recent_activity failed: " + std::string(mysql_error(conn)));
        return rows;
    }

    MYSQL_RES* result = mysql_store_result(conn);
    if (!result) return rows;

    MYSQL_ROW row;
    while ((row = mysql_fetch_row(result)) != nullptr) {
        ServerActivityEntry entry;
        entry.id = row[0] ? atoll(row[0]) : 0;
        entry.event = row[1] ? row[1] : "";
        entry.ip = row[2] ? row[2] : "";
        entry.properties_json = row[3] ? row[3] : "{}";
        entry.timestamp = row[4] ? row[4] : "";
        entry.actor_id = row[5] ? atoll(row[5]) : 0;
        entry.username = row[6] ? row[6] : "";
        entry.server_id = row[7] ? atoi(row[7]) : 0;
        entry.server_uuid = row[8] ? row[8] : "";
        entry.server_name = row[9] ? row[9] : "";
        rows.push_back(entry);
    }

    mysql_free_result(result);
    return rows;
}

long long DatabaseGuard::get_latest_activity_id() {
    std::lock_guard<std::recursive_mutex> lock(mutex_);
    if (!ensure_connection()) return 0;

    if (mysql_query(conn, "SELECT COALESCE(MAX(id),0) FROM activity_logs") != 0) {
        logger.error("get_latest_activity_id failed: " + std::string(mysql_error(conn)));
        return 0;
    }

    MYSQL_RES* result = mysql_store_result(conn);
    if (!result) return 0;
    MYSQL_ROW row = mysql_fetch_row(result);
    long long value = (row && row[0]) ? atoll(row[0]) : 0;
    mysql_free_result(result);
    return value;
}

std::vector<ViolationEntry> DatabaseGuard::get_recent_violations(long long after_id, int limit) {
    std::lock_guard<std::recursive_mutex> lock(mutex_);
    std::vector<ViolationEntry> rows;
    if (limit <= 0) return rows;
    if (!ensure_connection()) return rows;

    std::ostringstream query;
    query << "SELECT id, COALESCE(user_id,0), COALESCE(username,''), COALESCE(server_id,0), "
          << "COALESCE(server_uuid,''), COALESCE(server_name,''), COALESCE(violation_type,''), "
          << "COALESCE(details,''), COALESCE(file_name,''), COALESCE(file_size,0), "
          << "COALESCE(disk_usage_gb,0), COALESCE(file_count,0), COALESCE(action_taken,''), "
          << "COALESCE(severity,0), COALESCE(created_at,'') "
          << "FROM user_violations WHERE id > " << after_id
          << " ORDER BY id ASC LIMIT " << limit;

    if (mysql_query(conn, query.str().c_str()) != 0) {
        logger.error("get_recent_violations failed: " + std::string(mysql_error(conn)));
        return rows;
    }

    MYSQL_RES* result = mysql_store_result(conn);
    if (!result) return rows;

    MYSQL_ROW row;
    while ((row = mysql_fetch_row(result)) != nullptr) {
        ViolationEntry entry;
        entry.id = row[0] ? atoll(row[0]) : 0;
        entry.user_id = row[1] ? atoi(row[1]) : 0;
        entry.username = row[2] ? row[2] : "";
        entry.server_id = row[3] ? atoi(row[3]) : 0;
        entry.server_uuid = row[4] ? row[4] : "";
        entry.server_name = row[5] ? row[5] : "";
        entry.violation_type = row[6] ? row[6] : "";
        entry.details = row[7] ? row[7] : "";
        entry.file_name = row[8] ? row[8] : "";
        entry.file_size = row[9] ? atoll(row[9]) : 0;
        entry.disk_usage_gb = row[10] ? atof(row[10]) : 0.0;
        entry.file_count = row[11] ? atoi(row[11]) : 0;
        entry.action_taken = row[12] ? row[12] : "";
        entry.severity = row[13] ? atoi(row[13]) : 0;
        entry.created_at = row[14] ? row[14] : "";
        rows.push_back(entry);
    }

    mysql_free_result(result);
    return rows;
}

long long DatabaseGuard::get_latest_violation_id() {
    std::lock_guard<std::recursive_mutex> lock(mutex_);
    if (!ensure_connection()) return 0;

    if (mysql_query(conn, "SELECT COALESCE(MAX(id),0) FROM user_violations") != 0) {
        logger.error("get_latest_violation_id failed: " + std::string(mysql_error(conn)));
        return 0;
    }

    MYSQL_RES* result = mysql_store_result(conn);
    if (!result) return 0;
    MYSQL_ROW row = mysql_fetch_row(result);
    long long value = (row && row[0]) ? atoll(row[0]) : 0;
    mysql_free_result(result);
    return value;
}

bool DatabaseGuard::suspend_server(int server_id, const std::string& reason) {
    std::lock_guard<std::recursive_mutex> lock(mutex_);
    if (server_id <= 0) return false;

    if (try_panel_suspend(server_id, reason)) {
        logger.warn("Server " + std::to_string(server_id) + " suspended via Pterodactyl service");
        log_action_ledger(
            make_ledger_action_id(), "suspend", "applied",
            server_id, "", 0, "system", 0,
            "", "", "", "", 0, reason,
            "{\"detector\":\"hexgr\",\"source\":\"guard-suspension\"}", 30
        );
        return true;
    }

    logger.error("Pterodactyl suspension command failed for server " + std::to_string(server_id) + ", direct DB fallback disabled to preserve suspension policy");

    const char* fallback_env = std::getenv("DANN_ALLOW_DIRECT_DB_SUSPEND_FALLBACK");
    const bool allow_direct_fallback = fallback_env && std::string(fallback_env) == "1";
    if (!allow_direct_fallback) {
        return false;
    }

    logger.warn("Direct DB suspension fallback is enabled by DANN_ALLOW_DIRECT_DB_SUSPEND_FALLBACK=1");
    if (!ensure_connection()) return false;

    std::ostringstream query;
    query << "UPDATE servers SET ";
    if (has_suspended_column) query << "suspended = 1, ";
    query << "status = 'suspended', updated_at = NOW() "
          << "WHERE id = " << server_id << " AND (status IS NULL OR status != 'suspended'";
    if (has_suspended_column) query << " OR suspended = 0";
    query << ")";

    if (mysql_query(conn, query.str().c_str()) != 0) {
        logger.error("suspend_server failed: " + std::string(mysql_error(conn)));
        return false;
    }

    return mysql_affected_rows(conn) > 0;
}

int DatabaseGuard::count_suspended_servers() {
    std::lock_guard<std::recursive_mutex> lock(mutex_);
    if (!ensure_connection()) return 0;

    const char* query = "SELECT COUNT(*) FROM servers WHERE status = 'suspended'";
    if (mysql_query(conn, query) != 0) {
        logger.error("count_suspended_servers failed: " + std::string(mysql_error(conn)));
        return 0;
    }

    MYSQL_RES* result = mysql_store_result(conn);
    if (!result) return 0;

    MYSQL_ROW row = mysql_fetch_row(result);
    int count = (row && row[0]) ? atoi(row[0]) : 0;
    mysql_free_result(result);
    return count;
}

bool DatabaseGuard::log_user_violation(
    int user_id,
    const std::string& username,
    int server_id,
    const std::string& server_uuid,
    const std::string& server_name,
    const std::string& violation_type,
    const std::string& details,
    const std::string& file_name,
    long long file_size,
    double disk_usage_gb,
    int file_count,
    const std::string& action_taken,
    int severity
) {
    std::lock_guard<std::recursive_mutex> lock(mutex_);
    if (!ensure_connection()) return false;

    if (severity < 1) severity = 1;
    if (severity > 10) severity = 10;

    std::string username_q, server_uuid_q, server_name_q, violation_type_q;
    std::string details_q, file_name_q, action_taken_q;
    if (!escape(username, username_q) || !escape(server_uuid, server_uuid_q) ||
        !escape(server_name, server_name_q) || !escape(violation_type, violation_type_q) ||
        !escape(details, details_q) || !escape(file_name, file_name_q) ||
        !escape(action_taken, action_taken_q)) {
        logger.error("log_user_violation escaping failed");
        return false;
    }

    std::ostringstream q;
    q << "INSERT INTO user_violations "
      << "(user_id, username, server_id, server_uuid, server_name, violation_type, details, file_name, file_size, disk_usage_gb, file_count, action_taken, severity) VALUES ("
      << user_id << ","
      << "'" << username_q << "',"
      << server_id << ","
      << "'" << server_uuid_q << "',"
      << "'" << server_name_q << "',"
      << "'" << violation_type_q << "',"
      << "'" << details_q << "',"
      << "'" << file_name_q << "',"
      << file_size << ","
      << std::fixed << std::setprecision(2) << disk_usage_gb << ","
      << file_count << ","
      << "'" << action_taken_q << "',"
      << severity
      << ")";

    if (mysql_query(conn, q.str().c_str()) != 0) {
        logger.error("log_user_violation failed: " + std::string(mysql_error(conn)));
        return false;
    }
    return true;
}

bool DatabaseGuard::log_illegal_file(
    const std::string& file_hash,
    const std::string& file_name,
    const std::string& file_path,
    const std::string& server_uuid,
    int user_id,
    const std::string& detection_reason,
    long long file_size
) {
    std::lock_guard<std::recursive_mutex> lock(mutex_);
    if (!ensure_connection()) return false;

    std::string hash_q, name_q, path_q, uuid_q, reason_q;
    if (!escape(file_hash, hash_q) || !escape(file_name, name_q) ||
        !escape(file_path, path_q) || !escape(server_uuid, uuid_q) ||
        !escape(detection_reason, reason_q)) {
        logger.error("log_illegal_file escaping failed");
        return false;
    }

    std::ostringstream q;
    q << "INSERT INTO illegal_files "
      << "(file_hash, file_name, file_path, server_uuid, user_id, detection_reason, file_size, first_seen, last_seen, seen_count) VALUES ("
      << "'" << hash_q << "',"
      << "'" << name_q << "',"
      << "'" << path_q << "',"
      << "'" << uuid_q << "',"
      << user_id << ","
      << "'" << reason_q << "',"
      << file_size << ",NOW(),NOW(),1)"
      << " ON DUPLICATE KEY UPDATE "
      << "last_seen = NOW(), "
      << "seen_count = seen_count + 1, "
      << "detection_reason = VALUES(detection_reason), "
      << "file_size = VALUES(file_size)";

    if (mysql_query(conn, q.str().c_str()) != 0) {
        logger.error("log_illegal_file failed: " + std::string(mysql_error(conn)));
        return false;
    }
    return true;
}

bool DatabaseGuard::log_action_ledger(
    const std::string& action_id,
    const std::string& action_type,
    const std::string& status,
    int server_id,
    const std::string& server_uuid,
    int user_id,
    const std::string& actor_type,
    int actor_id,
    const std::string& source_path,
    const std::string& quarantine_path,
    const std::string& file_name,
    const std::string& sha256,
    long long size_bytes,
    const std::string& reason,
    const std::string& evidence_json,
    int expires_days
) {
    std::lock_guard<std::recursive_mutex> lock(mutex_);
    if (!ensure_connection()) return false;

    if (action_id.size() != 32 || action_type.empty() || status.empty()) {
        logger.error("Action ledger rejected: invalid action id/type/status");
        return false;
    }

    auto esc = [&](const std::string& value) {
        std::string out(value.size() * 2 + 1, '\0');
        unsigned long len = mysql_real_escape_string(conn, &out[0], value.c_str(), value.size());
        out.resize(len);
        return out;
    };

    struct LedgerLock {
        MYSQL* conn;
        bool held = false;
        explicit LedgerLock(MYSQL* c) : conn(c) {}
        ~LedgerLock() {
            if (held) mysql_query(conn, "SELECT RELEASE_LOCK('danex_action_ledger')");
        }
    } ledger_lock{conn};

    if (mysql_query(conn, "SELECT GET_LOCK('danex_action_ledger', 5)") == 0) {
        MYSQL_RES* lock_res = mysql_store_result(conn);
        if (lock_res) {
            MYSQL_ROW lock_row = mysql_fetch_row(lock_res);
            ledger_lock.held = lock_row && lock_row[0] && std::string(lock_row[0]) == "1";
            mysql_free_result(lock_res);
        }
    }
    if (!ledger_lock.held) {
        logger.error("Action ledger lock timeout");
        return false;
    }

    std::string prev_hash(64, '0');
    const char* last_query = "SELECT entry_hash FROM action_ledger ORDER BY id DESC LIMIT 1";
    if (mysql_query(conn, last_query) != 0) {
        logger.error("Action ledger read failed: " + std::string(mysql_error(conn)));
        return false;
    }
    MYSQL_RES* last_result = mysql_store_result(conn);
    if (!last_result) {
        logger.error("Action ledger read returned no result: " + std::string(mysql_error(conn)));
        return false;
    }
    MYSQL_ROW last_row = mysql_fetch_row(last_result);
    if (last_row && last_row[0] && strlen(last_row[0]) == 64) {
        prev_hash = last_row[0];
    }
    mysql_free_result(last_result);

    auto id_field = [](int value) { return value > 0 ? std::to_string(value) : std::string(); };
    std::string canonical = ledger_canonical(
        action_id, action_type, status, "", id_field(server_id), server_uuid,
        id_field(user_id), actor_type, id_field(actor_id), source_path,
        quarantine_path, file_name, sha256, std::to_string(size_bytes), reason,
        evidence_json, prev_hash
    );
    std::string entry_hash = sha256_hex(canonical);

    std::ostringstream sql;
    sql << "INSERT INTO action_ledger ("
        << "action_id, action_type, status, reverses_action_id, server_id, server_uuid, user_id, "
        << "actor_type, actor_id, source_path, quarantine_path, file_name, sha256, size_bytes, "
        << "reason, policy_version, evidence_json, prev_hash, entry_hash, expires_at, created_at, updated_at"
        << ") VALUES ("
        << "'" << esc(action_id) << "',"
        << "'" << esc(action_type) << "',"
        << "'" << esc(status) << "',"
        << "NULL,"
        << (server_id > 0 ? std::to_string(server_id) : std::string("NULL")) << ","
        << (server_uuid.empty() ? std::string("NULL") : "'" + esc(server_uuid) + "'") << ","
        << (user_id > 0 ? std::to_string(user_id) : std::string("NULL")) << ","
        << "'" << esc(actor_type) << "',"
        << (actor_id > 0 ? std::to_string(actor_id) : std::string("NULL")) << ","
        << "'" << esc(source_path) << "',"
        << "'" << esc(quarantine_path) << "',"
        << "'" << esc(file_name) << "',"
        << "'" << esc(sha256) << "',"
        << size_bytes << ","
        << "'" << esc(reason) << "',"
        << "'2026.11',"
        << "'" << esc(evidence_json) << "',"
        << "'" << prev_hash << "',"
        << "'" << entry_hash << "',"
        << (expires_days > 0 ? "DATE_ADD(NOW(), INTERVAL " + std::to_string(expires_days) + " DAY)" : std::string("NULL")) << ","
        << "NOW(), NOW())";

    if (mysql_query(conn, sql.str().c_str()) != 0) {
        logger.error("Action ledger insert failed: " + std::string(mysql_error(conn)));
        return false;
    }

    return true;
}

bool DatabaseGuard::bump_daily_stats(int suspend_inc, int files_deleted_inc, int process_killed_inc) {
    std::lock_guard<std::recursive_mutex> lock(mutex_);
    if (!ensure_connection()) return false;

    if (suspend_inc < 0) suspend_inc = 0;
    if (files_deleted_inc < 0) files_deleted_inc = 0;
    if (process_killed_inc < 0) process_killed_inc = 0;

    std::ostringstream q;
    q << "INSERT INTO daily_stats (`date`, total_suspend, total_files_deleted, total_process_killed, unique_users) VALUES ("
      << "CURDATE(), " << suspend_inc << ", " << files_deleted_inc << ", " << process_killed_inc << ", 0)"
      << " ON DUPLICATE KEY UPDATE "
      << "total_suspend = total_suspend + " << suspend_inc << ", "
      << "total_files_deleted = total_files_deleted + " << files_deleted_inc << ", "
      << "total_process_killed = total_process_killed + " << process_killed_inc;

    if (mysql_query(conn, q.str().c_str()) != 0) {
        logger.error("bump_daily_stats failed: " + std::string(mysql_error(conn)));
        return false;
    }
    return true;
}

DatabaseGuard db;
