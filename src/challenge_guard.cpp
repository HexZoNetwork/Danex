#include <arpa/inet.h>
#include <fcntl.h>
#include <netdb.h>
#include <netinet/in.h>
#include <netinet/tcp.h>
#include <poll.h>
#include <mysql/mysql.h>
#include <curl/curl.h>
#include <openssl/evp.h>
#include <openssl/hmac.h>
#include <openssl/sha.h>
#include <openssl/ssl.h>
#include <sys/socket.h>
#include <sys/select.h>
#include <sys/stat.h>
#include <sys/types.h>
#include <sys/wait.h>
#include <unistd.h>

#include <algorithm>
#include <atomic>
#include <chrono>
#include <cctype>
#include <cerrno>
#include <cstdint>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <csignal>
#include <condition_variable>
#include <cstring>
#include <ctime>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <map>
#include <mutex>
#include <nlohmann/json.hpp>
#include <queue>
#include <random>
#include <sstream>
#include <string>
#include <thread>
#include <vector>
using json = nlohmann::json;

extern "C" unsigned char cg_source_bucket_allow(const char* key, int per_sec);

struct Settings {
    bool enabled = true;
    bool strict_mode = true;
    bool provider_token_gate_enabled = false;
    std::string bind = "127.0.0.1";
    int port = 18444;
    int ttl = 1800;
    int pow_bits = 14;
    int challenge_wait_min_ms = 1500;
    int challenge_wait_max_ms = 4500;
    int challenge_type = 1;
    int challenge_abuse_fail_threshold = 5;
    int challenge_abuse_window_sec = 300;
    int challenge_abuse_ban_sec = 60;
    int challenge_abuse_max_ban_sec = 3600;
    int challenge_new_limit_per_min = 30;
    std::string challenge_abuse_log = "/var/log/pteroprotect/challenge-abuse.log";
    std::string challenge_abuse_state_file = "/pteroprotect/runtime/challenge_abuse_state.tsv";
    bool challenge_theme_custom_enabled = false;
    std::string challenge_theme_gradient_start = "#08080a";
    std::string challenge_theme_gradient_end = "#111113";
    std::string challenge_theme_accent = "#f2f0ea";
    std::string turnstile_site_key;
    std::string turnstile_secret;
    std::string turnstile_verify_url = "https://challenges.cloudflare.com/turnstile/v0/siteverify";
    std::string turnstile_expected_hostname;
    std::string cookie_name = "pp_clearance";
    std::string session_cookie_name = "pterodactyl_session";
    std::string cookie_secure_mode = "auto";
    int session_ip_prefix_v4 = 24;
    int session_ip_prefix_v6 = 56;
    int session_grace_sec = 20;
    std::string node_id = "local-node";
    std::string secret;
    std::vector<std::string> trusted_hosts;
    std::vector<std::string> provider_token_cidrs;
    std::string provider_token_cache_file;
    int provider_token_cache_max_age_sec = 604800;
    std::string provider_token_ip_cache_file;
    int provider_token_ip_cache_ttl_sec = 604800;
    std::vector<std::string> provider_token_provider_keywords;
    bool runtime_attack_rules_enabled = true;
    std::string runtime_attack_rules_file = "/dev/shm/pteroprotect/attack_rules.tsv";
    int runtime_attack_rule_min_confidence = 72;
    std::string db_host = "127.0.0.1";
    std::string db_user;
    std::string db_password;
    std::string db_name;
    std::string db_ssl_mode = "preferred";
    std::string db_ssl_ca;
    std::string panel_app_key;
    bool allow_weak_secret = false;
    bool secret_weak = false;
};

struct NonceRec {
    std::string ans;
    std::string ip;
    std::string ua;
    std::string answer_key;
    std::string click_key;
    std::string behavior_key;
    std::string connection_key;
    std::string pattern_key;
    std::string pow_salt;
    std::string pattern_seq;
    int challenge_mode = 0;
    bool voice_mode = false;
    bool answer_numeric = true;
    bool click_verified = false;
    bool math_verified = false;
    bool turnstile_only = false;
    int math_fail_count = 0;
    std::time_t click_bucket_sec = 0;
    int click_bucket_count = 0;
    int pow_bits = 18;
    int min_connection_ms = 5000;
    std::time_t exp = 0;
    std::time_t issued_at = 0;
};
struct SessionRec {
    std::string sid;
    std::string ua;
    std::vector<std::string> ips;
    std::time_t exp = 0;
};

static std::atomic<bool> g_running(true);
static std::atomic<int> g_active_workers(0);
static std::atomic<long long> g_accept_heartbeat(0);
static std::atomic<long long> g_last_emfile_log(0);
static std::mutex g_db_auth_gate_mu;
static int g_db_auth_inflight = 0;
static constexpr int kMaxDbAuthInflight = 8;
static std::mutex g_nonce_mu;
static std::map<std::string, NonceRec> g_nonce_map;
static std::mutex g_session_mu;
static std::map<std::string, SessionRec> g_ip_session_map;
static std::mutex g_cfg_mu;
static Settings g_cached_cfg;
static std::time_t g_cached_cfg_at = 0;
static std::string g_cfg_path = "/pteroprotect/config.json";
static std::string g_ephemeral_secret;
static std::mutex g_api_token_cache_mu;
static std::map<std::string, std::time_t> g_valid_api_token_cache;
static std::map<std::string, std::time_t> g_invalid_api_token_cache;
static std::mutex g_completed_mu;
static std::map<std::string, std::time_t> g_completed_challenges;
struct AbuseRec {
    int failures = 0;
    int new_count = 0;
    std::time_t window_start = 0;
    std::time_t new_window_start = 0;
    std::time_t banned_until = 0;
    std::time_t last_ban = 0;
    int ban_count = 0;
    std::time_t last_seen = 0;
};
static std::mutex g_abuse_mu;
static std::map<std::string, AbuseRec> g_abuse_map;
static std::mutex g_abuse_log_mu;
static std::mutex g_web_decision_mu;
static std::map<std::string, std::time_t> g_web_decision_cache;
static std::mutex g_provider_ip_cache_mu;
static std::map<std::string, bool> g_provider_ip_cache;
static std::string g_provider_ip_cache_path;
static std::time_t g_provider_ip_cache_loaded_at = 0;
struct AttackRule {
    std::string fingerprint;
    int confidence = 0;
    int impact = 0;
    std::string reason;
    std::time_t until = 0;
};
static std::mutex g_attack_rules_mu;
static std::vector<AttackRule> g_attack_rules;
static std::string g_attack_rules_path;
static std::time_t g_attack_rules_loaded_at = 0;
struct AcceptedClient { int fd; std::string ip; };
static std::mutex g_client_queue_mu;
static std::condition_variable g_client_queue_cv;
static std::queue<AcceptedClient> g_client_queue;
static constexpr std::size_t kMaxNonceRecords = 20000;
static constexpr std::size_t kMaxSessionRecords = 50000;
static constexpr std::size_t kMaxCompletedRecords = 20000;
static constexpr std::size_t kMaxAbuseRecords = 100000;
static constexpr int kMathMaxAttempts = 3;
static constexpr std::size_t kMaxQueuedClients = 2048;
static constexpr int kWorkerThreads = 128;
static constexpr int kClientReadTimeoutSec = 2;
static constexpr int kClientWriteTimeoutSec = 2;
static constexpr std::size_t kMaxHeaderBytes = 32768;
static constexpr std::size_t kMaxRequestBytes = 131072;
static constexpr std::size_t kMaxProviderIpCacheRecords = 100000;
static constexpr std::streamoff kMaxProviderIpCacheBytes = 8 * 1024 * 1024;
static constexpr std::size_t kMaxAttackRuleRecords = 4096;
static constexpr std::streamoff kMaxAttackRuleBytes = 1024 * 1024;
static std::string random_nonce();
static std::string to_lower(std::string s);
static bool base64_decode(const std::string& in, std::string& out);
static std::string hmac_sha256_hex(const std::string& key, const std::string& data);
static bool secure_equals(const std::string& a, const std::string& b);
static std::string sha256_hex(const std::string& input);

static std::string ip_prefix_of(const std::string& ip, int v4_prefix_bits, int v6_prefix_bits);
static bool ip_in_same_prefix(const std::string& a, const std::string& b, int v4_prefix_bits, int v6_prefix_bits);
static void handle_client(int fd, std::string remote_ip);
static void log_event_json(const std::string& event, const json& fields = json::object());

static inline std::string trim(const std::string& in) {
    std::size_t b = 0;
    while (b < in.size() && std::isspace(static_cast<unsigned char>(in[b]))) b++;
    std::size_t e = in.size();
    while (e > b && std::isspace(static_cast<unsigned char>(in[e - 1]))) e--;
    return in.substr(b, e - b);
}

static std::map<std::string, std::string> parse_env_file(const std::string& path) {
    std::map<std::string, std::string> out;
    std::ifstream f(path);
    if (!f.is_open()) return out;

    std::string line;
    while (std::getline(f, line)) {
        if (!line.empty() && line.back() == '\r') line.pop_back();
        std::string t = trim(line);
        if (t.empty() || t[0] == '#') continue;
        std::size_t eq = t.find('=');
        if (eq == std::string::npos) continue;
        std::string key = trim(t.substr(0, eq));
        std::string value = trim(t.substr(eq + 1));
        if (value.size() >= 2) {
            char q = value.front();
            if ((q == '"' || q == '\'') && value.back() == q) {
                value = value.substr(1, value.size() - 2);
            }
        }
        if (!key.empty()) out[key] = value;
    }
    return out;
}

static void append_csv_parts(const std::string& text, std::vector<std::string>& out) {
    std::stringstream ss(text);
    std::string part;
    while (std::getline(ss, part, ',')) {
        part = trim(part);
        if (!part.empty()) out.push_back(part);
    }
}

static void append_provider_cidrs_from_file(const std::string& path, std::vector<std::string>& out) {
    std::ifstream f(path);
    if (!f.is_open()) return;
    std::string line;
    while (std::getline(f, line)) {
        if (!line.empty() && line.back() == '\r') line.pop_back();
        std::string cleaned = trim(line);
        std::size_t hash = cleaned.find('#');
        if (hash != std::string::npos) cleaned = trim(cleaned.substr(0, hash));
        if (cleaned.empty()) continue;
        append_csv_parts(cleaned, out);
    }
}

static std::vector<std::string> split_char(const std::string& text, char delim) {
    std::vector<std::string> out;
    std::stringstream ss(text);
    std::string part;
    while (std::getline(ss, part, delim)) out.push_back(part);
    return out;
}

static bool parse_int_strict(const std::string& text, int& out) {
    try {
        std::size_t idx = 0;
        int value = std::stoi(trim(text), &idx);
        if (idx != trim(text).size()) return false;
        out = value;
        return true;
    } catch (...) {
        return false;
    }
}

static bool parse_time_strict(const std::string& text, std::time_t& out) {
    try {
        std::size_t idx = 0;
        long long value = std::stoll(trim(text), &idx);
        if (idx != trim(text).size() || value < 0) return false;
        out = static_cast<std::time_t>(value);
        return true;
    } catch (...) {
        return false;
    }
}

static std::string to_upper_ascii(std::string s) {
    std::transform(s.begin(), s.end(), s.begin(), [](unsigned char c) { return static_cast<char>(std::toupper(c)); });
    return s;
}

static std::string collapse_slashes(const std::string& path) {
    std::string out;
    out.reserve(path.size());
    bool last_slash = false;
    for (char c : path) {
        if (c == '/') {
            if (!last_slash) out.push_back(c);
            last_slash = true;
        } else {
            out.push_back(c);
            last_slash = false;
        }
    }
    return out.empty() ? "/" : out;
}

static bool looks_like_long_token_segment(const std::string& segment) {
    if (segment.size() < 24) return false;
    for (char c : segment) {
        const bool ok = std::isxdigit(static_cast<unsigned char>(c)) || c == '-';
        if (!ok) return false;
    }
    return true;
}

static std::string normalize_attack_rule_path(std::string path) {
    std::size_t q = path.find('?');
    if (q != std::string::npos) path = path.substr(0, q);
    if (path.empty()) path = "/";
    if (path[0] != '/') path = "/" + path;
    path = collapse_slashes(path);

    std::vector<std::string> parts = split_char(path, '/');
    for (std::size_t i = 0; i < parts.size(); ++i) {
        if (looks_like_long_token_segment(parts[i])) parts[i] = ":token";
    }
    for (std::size_t i = 0; i + 4 < parts.size(); ++i) {
        if (parts[i] == "" && parts[i + 1] == "api" && parts[i + 2] == "client" && parts[i + 3] == "servers") {
            parts[i + 4] = ":id";
        }
        if (parts[i] == "" && parts[i + 1] == "api" && parts[i + 2] == "application" && parts[i + 3] == "servers") {
            bool numeric = !parts[i + 4].empty();
            for (char c : parts[i + 4]) {
                if (!std::isdigit(static_cast<unsigned char>(c))) numeric = false;
            }
            if (numeric) parts[i + 4] = ":id";
        }
    }

    std::string out;
    for (std::size_t i = 0; i < parts.size(); ++i) {
        if (i > 0) out.push_back('/');
        out += parts[i];
    }
    return collapse_slashes(out.empty() ? "/" : out);
}

static std::string attack_rule_ua_family(const std::string& ua) {
    std::string low = to_lower(ua);
    if (low.find("curl") != std::string::npos ||
        low.find("wget") != std::string::npos ||
        low.find("python") != std::string::npos ||
        low.find("aiohttp") != std::string::npos ||
        low.find("httpx") != std::string::npos ||
        low.find("go-http") != std::string::npos ||
        low.find("java") != std::string::npos ||
        low.find("okhttp") != std::string::npos ||
        low.find("node-fetch") != std::string::npos ||
        low.find("axios") != std::string::npos) return "script";
    if (low.find("bot") != std::string::npos ||
        low.find("spider") != std::string::npos ||
        low.find("crawler") != std::string::npos ||
        low.find("scanner") != std::string::npos ||
        low.find("sqlmap") != std::string::npos ||
        low.find("nikto") != std::string::npos) return "bot";
    if (low.find("mozilla") != std::string::npos ||
        low.find("chrome") != std::string::npos ||
        low.find("safari") != std::string::npos ||
        low.find("firefox") != std::string::npos ||
        low.find("edge") != std::string::npos) return "browser";
    if (trim(ua).empty() || trim(ua) == "-") return "none";
    return "other";
}

static bool provider_ip_cache_hit(const Settings& s, const std::string& ip) {
    if (s.provider_token_ip_cache_file.empty()) return false;
    const std::time_t now = std::time(nullptr);
    std::lock_guard<std::mutex> lock(g_provider_ip_cache_mu);
    if (g_provider_ip_cache_path != s.provider_token_ip_cache_file || now - g_provider_ip_cache_loaded_at > 5) {
        g_provider_ip_cache.clear();
        g_provider_ip_cache_path = s.provider_token_ip_cache_file;
        g_provider_ip_cache_loaded_at = now;
        std::ifstream f(s.provider_token_ip_cache_file);
        if (f.is_open()) {
            try {
                f.seekg(0, std::ios::end);
                const std::streamoff size = f.tellg();
                if (size < 0 || size > kMaxProviderIpCacheBytes) return false;
                f.seekg(0, std::ios::beg);
                json cache;
                f >> cache;
                if (cache.is_object()) {
                    for (auto it = cache.begin(); it != cache.end(); ++it) {
                        if (g_provider_ip_cache.size() >= kMaxProviderIpCacheRecords) break;
                        if (!it.value().is_object()) continue;
                        const std::time_t exp = static_cast<std::time_t>(it.value().value("exp", 0));
                        const bool is_provider = it.value().value("is_provider", false);
                        if (is_provider && exp >= now) g_provider_ip_cache[it.key()] = true;
                    }
                }
            } catch (...) {
                g_provider_ip_cache.clear();
            }
        }
    }
    return g_provider_ip_cache.find(ip) != g_provider_ip_cache.end();
}

static std::vector<AttackRule> load_runtime_attack_rules(const Settings& s) {
    if (!s.runtime_attack_rules_enabled || s.runtime_attack_rules_file.empty()) return {};
    const std::time_t now = std::time(nullptr);
    std::lock_guard<std::mutex> lock(g_attack_rules_mu);
    if (g_attack_rules_path == s.runtime_attack_rules_file && now - g_attack_rules_loaded_at <= 1) {
        return g_attack_rules;
    }

    g_attack_rules.clear();
    g_attack_rules_path = s.runtime_attack_rules_file;
    g_attack_rules_loaded_at = now;

    std::ifstream f(s.runtime_attack_rules_file);
    if (!f.is_open()) return g_attack_rules;
    try {
        f.seekg(0, std::ios::end);
        const std::streamoff size = f.tellg();
        if (size < 0 || size > kMaxAttackRuleBytes) return g_attack_rules;
        f.seekg(0, std::ios::beg);

        std::string line;
        while (std::getline(f, line)) {
            if (g_attack_rules.size() >= kMaxAttackRuleRecords) break;
            if (!line.empty() && line.back() == '\r') line.pop_back();
            std::vector<std::string> fields = split_char(line, '\t');
            if (fields.size() < 5) continue;
            AttackRule rule;
            rule.fingerprint = trim(fields[0]);
            if (!parse_int_strict(fields[1], rule.confidence)) continue;
            if (!parse_int_strict(fields[2], rule.impact)) continue;
            rule.reason = trim(fields[3]);
            if (!parse_time_strict(fields[4], rule.until)) continue;
            if (rule.fingerprint.empty() || rule.until <= now) continue;
            if (rule.confidence < s.runtime_attack_rule_min_confidence) continue;
            g_attack_rules.push_back(rule);
        }
    } catch (...) {
        g_attack_rules.clear();
    }
    return g_attack_rules;
}

static bool begins_with(const std::string& value, const std::string& prefix) {
    return value.size() >= prefix.size() && value.compare(0, prefix.size(), prefix) == 0;
}

static bool base64_decode(const std::string& in, std::string& out) {
    out.clear();
    if (in.empty()) return true;
    BIO* b64 = BIO_new(BIO_f_base64());
    BIO* bio = BIO_new_mem_buf(in.data(), static_cast<int>(in.size()));
    if (!b64 || !bio) {
        if (b64) BIO_free(b64);
        if (bio) BIO_free(bio);
        return false;
    }
    BIO_set_flags(b64, BIO_FLAGS_BASE64_NO_NL);
    bio = BIO_push(b64, bio);
    std::string buf(in.size(), '\0');
    int n = BIO_read(bio, &buf[0], static_cast<int>(buf.size()));
    BIO_free_all(bio);
    if (n < 0) return false;
    buf.resize(static_cast<std::size_t>(n));
    out.swap(buf);
    return true;
}

static std::string hmac_sha256_hex(const std::string& key, const std::string& data) {
    unsigned char digest[EVP_MAX_MD_SIZE];
    unsigned int len = 0;
    HMAC(EVP_sha256(),
         reinterpret_cast<const unsigned char*>(key.data()), static_cast<int>(key.size()),
         reinterpret_cast<const unsigned char*>(data.data()), data.size(),
         digest, &len);
    static const char* kHex = "0123456789abcdef";
    std::string out;
    out.resize(static_cast<std::size_t>(len) * 2);
    for (unsigned int i = 0; i < len; ++i) {
        out[2 * i] = kHex[(digest[i] >> 4) & 0x0F];
        out[2 * i + 1] = kHex[digest[i] & 0x0F];
    }
    return out;
}

static bool is_panel_api_token_format(const std::string& token) {
    if (token.size() <= 16 || token.size() > 255) return false;
    if (begins_with(token, "ptla_") || begins_with(token, "ptlc_")) {
        for (char c : token) {
            const bool ok = std::isalnum(static_cast<unsigned char>(c)) || c == '_';
            if (!ok) return false;
        }
        return true;
    }
    // Wings node daemon tokens are opaque high-entropy strings rather than
    // panel API keys. Accept the base64/hex character set so the provider gate
    // can validate them against the nodes table instead of blocking Wings.
    for (char c : token) {
        const bool ok = std::isalnum(static_cast<unsigned char>(c)) ||
                        c == '_' || c == '-' || c == '.' || c == '~' ||
                        c == '+' || c == '/' || c == '=';
        if (!ok) return false;
    }
    return true;
}

static bool parse_laravel_app_key(const std::string& app_key, std::string& out_key) {
    std::string raw = trim(app_key);
    if (raw.empty()) return false;
    if (begins_with(raw, "base64:")) {
        return base64_decode(raw.substr(7), out_key);
    }
    out_key = raw;
    return !out_key.empty();
}

static bool php_unserialize_string(const std::string& input, std::string& out) {
    if (input.size() < 6 || input[0] != 's' || input[1] != ':') return false;
    std::size_t len_start = 2;
    std::size_t len_end = input.find(':', len_start);
    if (len_end == std::string::npos) return false;
    std::size_t quote = len_end + 1;
    if (quote >= input.size() || input[quote] != '"') return false;
    std::size_t end_quote = input.rfind("\";");
    if (end_quote == std::string::npos || end_quote <= quote) return false;
    out = input.substr(quote + 1, end_quote - quote - 1);
    return true;
}

static bool laravel_decrypt_string(const std::string& app_key, const std::string& payload_b64, std::string& out) {
    std::string key;
    if (!parse_laravel_app_key(app_key, key)) return false;

    std::string payload_json;
    if (!base64_decode(payload_b64, payload_json)) return false;

    json payload = json::parse(payload_json, nullptr, false);
    if (payload.is_discarded() || !payload.is_object()) return false;

    const std::string iv_b64 = trim(payload.value("iv", ""));
    const std::string value_b64 = trim(payload.value("value", ""));
    const std::string mac = to_lower(trim(payload.value("mac", "")));
    if (iv_b64.empty() || value_b64.empty() || mac.empty()) return false;

    std::string expected_mac = to_lower(hmac_sha256_hex(key, iv_b64 + value_b64));
    if (!secure_equals(expected_mac, mac)) return false;

    std::string iv;
    if (!base64_decode(iv_b64, iv)) return false;

    EVP_CIPHER_CTX* ctx = EVP_CIPHER_CTX_new();
    if (!ctx) return false;

    const EVP_CIPHER* cipher = nullptr;
    if (key.size() == 32) cipher = EVP_aes_256_cbc();
    else if (key.size() == 16) cipher = EVP_aes_128_cbc();
    if (!cipher) {
        EVP_CIPHER_CTX_free(ctx);
        return false;
    }

    std::string ciphertext;
    if (!base64_decode(value_b64, ciphertext)) {
        EVP_CIPHER_CTX_free(ctx);
        return false;
    }

    bool ok = false;
    int out_len1 = 0;
    int out_len2 = 0;
    std::string plain(ciphertext.size() + EVP_CIPHER_block_size(cipher), '\0');
    if (EVP_DecryptInit_ex(ctx, cipher, nullptr,
            reinterpret_cast<const unsigned char*>(key.data()),
            reinterpret_cast<const unsigned char*>(iv.data())) == 1 &&
        EVP_DecryptUpdate(ctx,
            reinterpret_cast<unsigned char*>(&plain[0]), &out_len1,
            reinterpret_cast<const unsigned char*>(ciphertext.data()),
            static_cast<int>(ciphertext.size())) == 1 &&
        EVP_DecryptFinal_ex(ctx,
            reinterpret_cast<unsigned char*>(&plain[0]) + out_len1, &out_len2) == 1) {
        plain.resize(static_cast<std::size_t>(out_len1 + out_len2));
        ok = php_unserialize_string(plain, out);
    }

    EVP_CIPHER_CTX_free(ctx);
    return ok;
}

static bool token_cache_contains_valid_api_token(const std::string& token) {
    std::lock_guard<std::mutex> lock(g_api_token_cache_mu);
    auto it = g_valid_api_token_cache.find(token);
    if (it == g_valid_api_token_cache.end()) return false;
    std::time_t now = std::time(nullptr);
    if (it->second < now) {
        g_valid_api_token_cache.erase(it);
        return false;
    }
    return true;
}

static void token_cache_store_valid_api_token(const std::string& token, int ttl_sec = 30) {
    std::lock_guard<std::mutex> lock(g_api_token_cache_mu);
    g_valid_api_token_cache[token] = std::time(nullptr) + ttl_sec;
}

static bool token_cache_contains_invalid_api_token(const std::string& token) {
    std::lock_guard<std::mutex> lock(g_api_token_cache_mu);
    auto it = g_invalid_api_token_cache.find(token);
    if (it == g_invalid_api_token_cache.end()) return false;
    if (it->second < std::time(nullptr)) {
        g_invalid_api_token_cache.erase(it);
        return false;
    }
    return true;
}

static void token_cache_store_invalid_api_token(const std::string& token, int ttl_sec = 15) {
    std::lock_guard<std::mutex> lock(g_api_token_cache_mu);
    if (g_invalid_api_token_cache.size() > 5000) {
        const std::time_t now = std::time(nullptr);
        for (auto it = g_invalid_api_token_cache.begin(); it != g_invalid_api_token_cache.end();) {
            if (it->second < now) it = g_invalid_api_token_cache.erase(it);
            else ++it;
        }
        while (g_invalid_api_token_cache.size() > 5000) {
            g_invalid_api_token_cache.erase(g_invalid_api_token_cache.begin());
        }
    }
    g_invalid_api_token_cache[token] = std::time(nullptr) + ttl_sec;
}

static bool timing_safe_equal(const std::string& a, const std::string& b) {
    if (a.size() != b.size()) return false;
    unsigned char diff = 0;
    for (std::size_t i = 0; i < a.size(); ++i) {
        diff |= static_cast<unsigned char>(a[i] ^ b[i]);
    }
    return diff == 0;
}

static unsigned int challenge_mysql_ssl_mode(const std::string& raw) {
    const std::string v = to_lower(trim(raw));
    if (v == "disabled" || v == "off" || v == "none" || v == "false" || v == "0") return SSL_MODE_DISABLED;
    if (v == "preferred" || v == "prefer") return SSL_MODE_PREFERRED;
    if (v == "required" || v == "require" || v == "on" || v == "true" || v == "1") return SSL_MODE_REQUIRED;
    if (v == "verify_identity" || v == "verify-full" || v == "verify_full") return SSL_MODE_VERIFY_IDENTITY;
    return SSL_MODE_VERIFY_CA;
}

static bool is_valid_panel_api_bearer(const Settings& s, const std::string& token) {
    if (!is_panel_api_token_format(token)) return false;
    if (token_cache_contains_valid_api_token(token)) return true;
    if (token_cache_contains_invalid_api_token(token)) return false;
    {
        std::lock_guard<std::mutex> gate(g_db_auth_gate_mu);
        if (g_db_auth_inflight >= kMaxDbAuthInflight) {
            log_event_json("panel_auth_saturated", {{"inflight", g_db_auth_inflight}});
            return false;
        }
        ++g_db_auth_inflight;
    }
    struct DbAuthSlot {
        ~DbAuthSlot() {
            std::lock_guard<std::mutex> gate(g_db_auth_gate_mu);
            if (g_db_auth_inflight > 0) --g_db_auth_inflight;
        }
    } db_auth_slot;
    MYSQL* conn = mysql_init(nullptr);
    if (!conn) return false;
    bool ok = false;
    unsigned int ssl_mode = challenge_mysql_ssl_mode(s.db_ssl_mode);
    if (mysql_options(conn, MYSQL_OPT_SSL_MODE, &ssl_mode) != 0) {
        mysql_close(conn);
        return false;
    }
    unsigned int connect_timeout = 2;
    unsigned int read_timeout = 2;
    unsigned int write_timeout = 2;
    (void)mysql_options(conn, MYSQL_OPT_CONNECT_TIMEOUT, &connect_timeout);
    (void)mysql_options(conn, MYSQL_OPT_READ_TIMEOUT, &read_timeout);
    (void)mysql_options(conn, MYSQL_OPT_WRITE_TIMEOUT, &write_timeout);
    if (!s.db_ssl_ca.empty() && mysql_options(conn, MYSQL_OPT_SSL_CA, s.db_ssl_ca.c_str()) != 0) {
        mysql_close(conn);
        return false;
    }
    if (mysql_real_connect(conn,
            s.db_host.empty() ? "127.0.0.1" : s.db_host.c_str(),
            s.db_user.c_str(),
            s.db_password.c_str(),
            s.db_name.c_str(),
            0, nullptr, 0) != nullptr) {
        if (!s.panel_app_key.empty() && (begins_with(token, "ptla_") || begins_with(token, "ptlc_")) && token.size() > 16) {
            const std::string identifier = token.substr(0, 16);
            const std::string suffix = token.substr(16);
            const std::string q1 = "SELECT token FROM api_keys WHERE identifier='" + identifier +
                                   "' AND (expires_at IS NULL OR expires_at > NOW()) LIMIT 1";
            if (mysql_query(conn, q1.c_str()) == 0) {
                MYSQL_RES* res = mysql_store_result(conn);
                if (res) {
                    MYSQL_ROW row = mysql_fetch_row(res);
                    if (row && row[0]) {
                        std::string plain;
                        if (laravel_decrypt_string(s.panel_app_key, row[0], plain)) {
                            ok = timing_safe_equal(plain, suffix);
                        }
                    }
                    mysql_free_result(res);
                }
            }
        }
        if (!ok) {
            std::string token_hash = sha256_hex(token);
            std::string q2 = "SELECT 1 FROM personal_access_tokens WHERE token='" + token_hash + "' LIMIT 1";
            if (mysql_query(conn, q2.c_str()) == 0) {
                MYSQL_RES* res2 = mysql_store_result(conn);
                if (res2) {
                    ok = mysql_num_rows(res2) > 0;
                    mysql_free_result(res2);
                }
            }
        }
        if (!ok && !s.panel_app_key.empty()) {
            if (mysql_query(conn, "SELECT daemon_token FROM nodes") == 0) {
                MYSQL_RES* res3 = mysql_store_result(conn);
                if (res3) {
                    MYSQL_ROW row;
                    while (!ok && (row = mysql_fetch_row(res3)) != nullptr) {
                        if (!row[0]) continue;
                        std::string plain;
                        if (!laravel_decrypt_string(s.panel_app_key, row[0], plain)) continue;
                        ok = timing_safe_equal(plain, token);
                    }
                    mysql_free_result(res3);
                }
            }
        }
    }
    mysql_close(conn);
    if (ok) token_cache_store_valid_api_token(token);
    else token_cache_store_invalid_api_token(token);
    return ok;
}

static bool ua_mobile_like(const std::string& ua) {
    std::string l = ua;
    std::transform(l.begin(), l.end(), l.begin(), [](unsigned char c) { return static_cast<char>(std::tolower(c)); });
    return l.find("mobile") != std::string::npos ||
           l.find("android") != std::string::npos ||
           l.find("iphone") != std::string::npos ||
           l.find("ipad") != std::string::npos ||
           l.find("ipod") != std::string::npos;
}

static bool ua_inapp_like(const std::string& ua) {
    std::string l = ua;
    std::transform(l.begin(), l.end(), l.begin(), [](unsigned char c) { return static_cast<char>(std::tolower(c)); });
    static const std::vector<std::string> hints = {
        " wv)", "; wv", "telegram", "fb_iab", "fban", "fbav", "instagram",
        "line/", "micromessenger", "gsa/", "okhttp", "vivo", "miuibrowser"
    };
    for (const auto& h : hints) {
        if (l.find(h) != std::string::npos) return true;
    }
    return false;
}

static std::string ua_binding_material(const std::string& ua_raw) {
    std::string ua = trim(ua_raw);
    std::transform(ua.begin(), ua.end(), ua.begin(), [](unsigned char c) { return static_cast<char>(std::tolower(c)); });
    if (ua.empty()) return ua;
    if (ua.size() > 512) ua = ua.substr(0, 512);

    // Keep strict/full UA for desktop. Relax mobile/in-app into stable buckets
    // because many webviews mutate UA tokens between requests (wv/version/etc).
    const bool mobile = ua_mobile_like(ua);
    const bool inapp = ua_inapp_like(ua);
    if (!mobile && !inapp) {
        return ua;
    }

    std::string platform = "mobile";
    if (ua.find("android") != std::string::npos) platform = "android";
    else if (ua.find("iphone") != std::string::npos || ua.find("ipad") != std::string::npos || ua.find("ipod") != std::string::npos) platform = "ios";

    std::string browser = "other";
    std::string major = "0";
    const std::vector<std::pair<std::string, std::string>> rules = {
        {"edg/", "edge"},
        {"opr/", "opera"},
        {"firefox/", "firefox"},
        {"fxios/", "firefox"},
        {"crios/", "chrome"},
        {"chrome/", "chrome"},
        {"version/", "safari"},
        {"telegram", "telegram"},
        {"fbav", "facebook"},
        {"instagram", "instagram"},
    };
    for (const auto& r : rules) {
        const auto pos = ua.find(r.first);
        if (pos == std::string::npos) continue;
        browser = r.second;
        break;
    }

    return std::string("mobile|") + platform + "|" + browser;
}

static std::string to_lower(std::string s) {
    std::transform(s.begin(), s.end(), s.begin(), [](unsigned char c) { return static_cast<char>(std::tolower(c)); });
    return s;
}

static std::string normalize_numeric_answer(const std::string& input) {
    std::string s = trim(input);
    std::string out;
    out.reserve(s.size());
    for (std::size_t i = 0; i < s.size(); ++i) {
        unsigned char c = static_cast<unsigned char>(s[i]);
        // Support common UTF-8 minus/dash glyphs pasted from rich text:
        // U+2212 (E2 88 92), U+2013 (E2 80 93), U+2014 (E2 80 94), U+FE63 (EF B9 A3), U+FF0D (EF BC 8D)
        if ((s.size() - i) >= 3) {
            const unsigned char b1 = static_cast<unsigned char>(s[i]);
            const unsigned char b2 = static_cast<unsigned char>(s[i + 1]);
            const unsigned char b3 = static_cast<unsigned char>(s[i + 2]);
            const bool is_minus_utf8 =
                (b1 == 0xE2 && b2 == 0x88 && b3 == 0x92) ||
                (b1 == 0xE2 && b2 == 0x80 && (b3 == 0x93 || b3 == 0x94)) ||
                (b1 == 0xEF && b2 == 0xB9 && b3 == 0xA3) ||
                (b1 == 0xEF && b2 == 0xBC && b3 == 0x8D);
            const bool is_plus_utf8 = (b1 == 0xEF && b2 == 0xBC && b3 == 0x8B); // U+FF0B fullwidth plus
            if (is_minus_utf8 && out.empty()) {
                out.push_back('-');
                i += 2;
                continue;
            }
            if (is_plus_utf8 && out.empty()) {
                out.push_back('+');
                i += 2;
                continue;
            }
        }
        if ((c == '+' || c == '-') && out.empty()) {
            out.push_back(static_cast<char>(c));
            continue;
        }
        if (std::isdigit(c)) {
            out.push_back(static_cast<char>(c));
            continue;
        }
        if (c == ',' || c == '.' || c == '_' || c == '\'' || std::isspace(c)) {
            continue;
        }
        return s;
    }
    if (out == "+" || out == "-") return s;
    return out.empty() ? s : out;
}

static std::string normalize_text_answer(const std::string& input) {
    std::string s = to_lower(trim(input));
    std::string out;
    out.reserve(s.size());
    for (char c : s) {
        unsigned char u = static_cast<unsigned char>(c);
        if (std::isalnum(u)) out.push_back(static_cast<char>(u));
    }
    return out.empty() ? s : out;
}

static std::string normalize_speech_friendly_text_answer(const std::string& input) {
    std::string s = to_lower(trim(input));
    for (char& c : s) {
        const unsigned char u = static_cast<unsigned char>(c);
        if (!std::isalnum(u)) c = ' ';
    }
    std::stringstream ss(s);
    std::string tok;
    std::string out;
    auto map_number_word = [](const std::string& w) -> std::string {
        if (w == "nol" || w == "zero") return "0";
        if (w == "satu" || w == "one") return "1";
        if (w == "dua" || w == "two") return "2";
        if (w == "tiga" || w == "three") return "3";
        if (w == "empat" || w == "four") return "4";
        if (w == "lima" || w == "five") return "5";
        if (w == "enam" || w == "six") return "6";
        if (w == "tujuh" || w == "seven") return "7";
        if (w == "delapan" || w == "eight") return "8";
        if (w == "sembilan" || w == "nine") return "9";
        if (w == "sepuluh" || w == "ten") return "10";
        return w;
    };
    while (ss >> tok) {
        out += map_number_word(tok);
    }
    return out.empty() ? normalize_text_answer(input) : out;
}

static std::string normalize_expected_answer(const std::string& value, bool numeric_mode, bool voice_mode) {
    if (numeric_mode) return normalize_numeric_answer(value);
    if (voice_mode) return normalize_speech_friendly_text_answer(value);
    return normalize_text_answer(value);
}

static std::string sanitize_hex_color(const std::string& value, const std::string& fallback) {
    const std::string v = trim(value);
    auto is_hex = [](char c) -> bool {
        return (c >= '0' && c <= '9') ||
               (c >= 'a' && c <= 'f') ||
               (c >= 'A' && c <= 'F');
    };
    if (v.size() == 7 && v[0] == '#') {
        for (std::size_t i = 1; i < v.size(); ++i) {
            if (!is_hex(v[i])) return fallback;
        }
        return v;
    }
    if (v.size() == 4 && v[0] == '#') {
        for (std::size_t i = 1; i < v.size(); ++i) {
            if (!is_hex(v[i])) return fallback;
        }
        std::string out = "#";
        out.push_back(v[1]); out.push_back(v[1]);
        out.push_back(v[2]); out.push_back(v[2]);
        out.push_back(v[3]); out.push_back(v[3]);
        return out;
    }
    return fallback;
}

struct Phase1ChallengeSpec {
    std::string question;
    std::string answer;
    std::string label;
    std::string hint;
    std::string input_placeholder;
    bool answer_numeric = true;
    bool voice_enabled = false;
};

static Phase1ChallengeSpec build_phase1_challenge(std::mt19937& gen, int challenge_mode, int challenge_type) {
    (void)challenge_mode;
    Phase1ChallengeSpec spec;
    int safe_type = challenge_type;
    if (safe_type < 1) safe_type = 1;
    if (safe_type > 66) safe_type = 66;

    // Exactly one numeric challenge.
    if (safe_type == 1) {
        std::uniform_int_distribution<int> d2(12, 39);
        std::uniform_int_distribution<int> d3(5, 21);
        int a = d2(gen);
        int b = d3(gen);
        int c = d3(gen);
        long long ans = static_cast<long long>(a) * b - c;
        spec.question = "(" + std::to_string(a) + " × " + std::to_string(b) + ") - " + std::to_string(c) + " = ?";
        spec.answer = std::to_string(ans);
        spec.label = "Step 1: solve the arithmetic check.";
        spec.hint = "This is the numeric challenge.";
        spec.input_placeholder = "Numeric answer";
        spec.answer_numeric = true;
        return spec;
    }

    // Dedicated voice type.
    if (safe_type == 66) {
        static const std::vector<std::string> voice_codes = {
            "RED ONE", "BLUE SEVEN", "ALPHA FIVE", "NOVA TWO", "DELTA THREE", "TITAN NINE"
        };
        std::uniform_int_distribution<int> voice_dis(0, static_cast<int>(voice_codes.size()) - 1);
        const std::string voice_code = voice_codes[static_cast<std::size_t>(voice_dis(gen))];
        spec.question = "Voice mode (type 66): tap the mic, say this phrase, then submit:\n" + voice_code;
        spec.answer = voice_code;
        spec.label = "Step 1: voice challenge.";
        spec.hint = "You may type it manually; number words and digits are equivalent.";
        spec.input_placeholder = "Voice result / type manually";
        spec.answer_numeric = false;
        spec.voice_enabled = true;
        return spec;
    }

    // Types 2..65: phase-1 answer is tied to interactive captcha widget only.
    spec.question = "Complete the interactive check above, then press Continue.";
    spec.answer = "ok";
    spec.label = "Step 1: interactive check.";
    spec.hint = "Each session uses randomized parameters.";
    spec.input_placeholder = "Auto";
    spec.answer_numeric = false;
    return spec;
}

static std::string sha256_hex(const std::string& input) {
    unsigned char digest[SHA256_DIGEST_LENGTH];
    SHA256(reinterpret_cast<const unsigned char*>(input.data()), input.size(), digest);
    static const char* kHex = "0123456789abcdef";
    std::string out;
    out.resize(SHA256_DIGEST_LENGTH * 2);
    for (int i = 0; i < SHA256_DIGEST_LENGTH; ++i) {
        out[2 * i] = kHex[(digest[i] >> 4) & 0x0F];
        out[2 * i + 1] = kHex[digest[i] & 0x0F];
    }
    return out;
}

static bool hash_has_leading_zero_bits(const std::string& hex_hash, int bits) {
    if (bits <= 0) return true;
    int full_nibbles = bits / 4;
    int rem_bits = bits % 4;
    if (static_cast<int>(hex_hash.size()) < full_nibbles + (rem_bits ? 1 : 0)) return false;
    for (int i = 0; i < full_nibbles; ++i) {
        if (hex_hash[static_cast<std::size_t>(i)] != '0') return false;
    }
    if (rem_bits == 0) return true;
    char c = static_cast<char>(std::tolower(static_cast<unsigned char>(hex_hash[static_cast<std::size_t>(full_nibbles)])));
    int v = 0;
    if (c >= '0' && c <= '9') v = c - '0';
    else if (c >= 'a' && c <= 'f') v = 10 + (c - 'a');
    else return false;
    int threshold = 1 << (4 - rem_bits);
    return v < threshold;
}

static bool verify_pow_solution(const NonceRec& rec, const std::string& nonce, long long counter, const std::string& client_hash) {
    if (counter < 0 || counter > 200000000LL) return false;
    if (rec.pow_bits < 8 || rec.pow_bits > 24) return false;
    if (rec.pow_salt.empty()) return false;
    if (client_hash.empty()) return false;
    std::string payload = nonce + "|" + rec.pow_salt + "|" + std::to_string(counter);
    std::string calc_hash = sha256_hex(payload);
    if (!hash_has_leading_zero_bits(calc_hash, rec.pow_bits)) return false;
    if (to_lower(trim(client_hash)) != calc_hash) return false;
    return true;
}

static bool parse_bool(const json& j, bool fallback) {
    if (j.is_boolean()) return j.get<bool>();
    if (j.is_number_integer()) return j.get<int>() != 0;
    if (j.is_string()) {
        std::string v = to_lower(trim(j.get<std::string>()));
        return !(v == "0" || v == "false" || v == "off" || v == "no");
    }
    return fallback;
}

static std::string base64url_encode(const unsigned char* data, std::size_t len) {
    if (len == 0) return "";
    std::string out;
    out.resize(4 * ((len + 2) / 3));
    int written = EVP_EncodeBlock(reinterpret_cast<unsigned char*>(&out[0]), data, static_cast<int>(len));
    if (written < 0) return "";
    out.resize(static_cast<std::size_t>(written));
    for (char& c : out) {
        if (c == '+') c = '-';
        else if (c == '/') c = '_';
    }
    while (!out.empty() && out.back() == '=') out.pop_back();
    return out;
}

static std::string base64url_encode(const std::string& s) {
    return base64url_encode(reinterpret_cast<const unsigned char*>(s.data()), s.size());
}

static bool base64url_decode(const std::string& in, std::string& out) {
    std::string b64 = in;
    for (char& c : b64) {
        if (c == '-') c = '+';
        else if (c == '_') c = '/';
    }
    while ((b64.size() % 4) != 0) b64.push_back('=');
    std::vector<unsigned char> buf(b64.size() + 4, 0);
    int n = EVP_DecodeBlock(buf.data(), reinterpret_cast<const unsigned char*>(b64.data()), static_cast<int>(b64.size()));
    if (n < 0) return false;
    int pad = 0;
    if (!b64.empty() && b64[b64.size() - 1] == '=') pad++;
    if (b64.size() > 1 && b64[b64.size() - 2] == '=') pad++;
    n -= pad;
    if (n < 0) n = 0;
    out.assign(reinterpret_cast<char*>(buf.data()), static_cast<std::size_t>(n));
    return true;
}

static std::string hmac_sha256_b64url(const std::string& key, const std::string& payload) {
    unsigned char digest[EVP_MAX_MD_SIZE];
    unsigned int digest_len = 0;
    HMAC(EVP_sha256(), key.data(), static_cast<int>(key.size()),
         reinterpret_cast<const unsigned char*>(payload.data()),
         payload.size(), digest, &digest_len);
    return base64url_encode(digest, digest_len);
}

static std::string session_cookie_fingerprint(const Settings& s, const std::string& raw_session_cookie) {
    const std::string cookie = trim(raw_session_cookie);
    if (cookie.empty() || s.secret.empty()) return "";
    return hmac_sha256_b64url(s.secret, "sid:" + cookie);
}

static std::string sha256_hex_24(const std::string& text) {
    unsigned char out[SHA256_DIGEST_LENGTH];
    SHA256(reinterpret_cast<const unsigned char*>(text.data()), text.size(), out);
    std::ostringstream oss;
    for (int i = 0; i < SHA256_DIGEST_LENGTH; ++i) {
        oss << std::hex << std::setw(2) << std::setfill('0') << static_cast<int>(out[i]);
    }
    std::string hex = oss.str();
    return hex.substr(0, 24);
}

static std::string json_get_string(const json& root, const std::string& key, const std::string& fallback) {
    if (!root.is_object()) return fallback;
    auto it = root.find(key);
    if (it == root.end()) return fallback;
    if (it->is_string()) return it->get<std::string>();
    if (it->is_number_integer()) return std::to_string(it->get<int>());
    if (it->is_boolean()) return it->get<bool>() ? "true" : "false";
    return fallback;
}

static void log_event_json(const std::string& event, const json& fields) {
    json out = json::object();
    out["ts"] = static_cast<long long>(std::time(nullptr));
    out["event"] = event;
    for (auto it = fields.begin(); it != fields.end(); ++it) out[it.key()] = it.value();
    std::cerr << out.dump() << "\n";
}

static int json_get_int(const json& root, const std::string& key, int fallback) {
    if (!root.is_object()) return fallback;
    auto it = root.find(key);
    if (it == root.end()) return fallback;
    if (it->is_number_integer()) return it->get<int>();
    if (it->is_string()) {
        try {
            return std::stoi(it->get<std::string>());
        } catch (...) {
            return fallback;
        }
    }
    return fallback;
}

static bool parse_cidr_bits(const std::string& text, int& bits_out) {
    try {
        std::size_t idx = 0;
        int bits = std::stoi(trim(text), &idx);
        if (idx != trim(text).size()) return false;
        bits_out = bits;
        return true;
    } catch (...) {
        return false;
    }
}

static bool ipv4_in_cidr(const in_addr& net, int bits, const in_addr& ip) {
    if (bits <= 0) return true;
    if (bits > 32) return false;
    const uint32_t net_v = ntohl(net.s_addr);
    const uint32_t ip_v = ntohl(ip.s_addr);
    const uint32_t mask = (bits == 32) ? 0xFFFFFFFFu : (0xFFFFFFFFu << (32 - bits));
    return (net_v & mask) == (ip_v & mask);
}

static bool ipv6_in_cidr(const in6_addr& net, int bits, const in6_addr& ip) {
    if (bits <= 0) return true;
    if (bits > 128) return false;
    const int full_bytes = bits / 8;
    const int rem_bits = bits % 8;
    for (int i = 0; i < full_bytes; ++i) {
        if (net.s6_addr[i] != ip.s6_addr[i]) return false;
    }
    if (rem_bits == 0) return true;
    const unsigned char mask = static_cast<unsigned char>(0xFFu << (8 - rem_bits));
    return (net.s6_addr[full_bytes] & mask) == (ip.s6_addr[full_bytes] & mask);
}

static bool ip_or_cidr_matches_ip(const std::string& spec, const std::string& ip) {
    std::string s = trim(spec);
    std::string c = trim(ip);
    if (s.empty() || c.empty()) return false;
    if (s == c) return true;

    const std::size_t slash = s.find('/');
    if (slash == std::string::npos) return false;
    const std::string net_part = trim(s.substr(0, slash));
    const std::string bits_part = trim(s.substr(slash + 1));
    if (net_part.empty() || bits_part.empty()) return false;

    int bits = 0;
    if (!parse_cidr_bits(bits_part, bits)) return false;

    in_addr net4{}, ip4{};
    if (inet_pton(AF_INET, net_part.c_str(), &net4) == 1 &&
        inet_pton(AF_INET, c.c_str(), &ip4) == 1) {
        return ipv4_in_cidr(net4, bits, ip4);
    }

    in6_addr net6{}, ip6{};
    if (inet_pton(AF_INET6, net_part.c_str(), &net6) == 1 &&
        inet_pton(AF_INET6, c.c_str(), &ip6) == 1) {
        return ipv6_in_cidr(net6, bits, ip6);
    }

    return false;
}

static bool host_or_cidr_matches_ip(const std::string& host_or_ip, const std::string& ip) {
    std::string h = trim(host_or_ip);
    std::string c = trim(ip);
    if (h.empty() || c.empty()) return false;
    if (h == c) return true;
    if (ip_or_cidr_matches_ip(h, c)) return true;

    addrinfo hints{};
    hints.ai_family = AF_UNSPEC;
    hints.ai_socktype = SOCK_STREAM;
    addrinfo* res = nullptr;
    if (getaddrinfo(h.c_str(), nullptr, &hints, &res) != 0) return false;

    bool matched = false;
    char buf[INET6_ADDRSTRLEN] = {0};
    for (addrinfo* p = res; p != nullptr; p = p->ai_next) {
        if (p->ai_family == AF_INET) {
            auto* a4 = reinterpret_cast<sockaddr_in*>(p->ai_addr);
            if (inet_ntop(AF_INET, &a4->sin_addr, buf, sizeof(buf)) != nullptr && c == std::string(buf)) {
                matched = true;
                break;
            }
        } else if (p->ai_family == AF_INET6) {
            auto* a6 = reinterpret_cast<sockaddr_in6*>(p->ai_addr);
            if (inet_ntop(AF_INET6, &a6->sin6_addr, buf, sizeof(buf)) != nullptr && c == std::string(buf)) {
                matched = true;
                break;
            }
        }
    }
    freeaddrinfo(res);
    return matched;
}

static bool secret_is_weak(const std::string& secret) {
    const std::string v = trim(secret);
    if (v.size() < 24) return true;
    const std::string lower = to_lower(v);
    static const std::vector<std::string> placeholders = {
        "replace_me", "replace-me", "change_me", "change-me", "changeme",
        "waf_challenge_secret", "unblock_portal_token", "your_secret",
        "your-secret", "secret", "password", "default", "example", "todo"
    };
    for (const auto& p : placeholders) {
        if (lower == p) return true;
    }
    if (lower.find("replace_me") != std::string::npos ||
        lower.find("change_me") != std::string::npos ||
        lower.find("changeme") != std::string::npos) {
        return true;
    }
    bool has_upper = false, has_lower = false, has_digit = false, has_other = false;
    for (unsigned char c : v) {
        if (std::isupper(c)) has_upper = true;
        else if (std::islower(c)) has_lower = true;
        else if (std::isdigit(c)) has_digit = true;
        else has_other = true;
    }
    const int classes = (has_upper ? 1 : 0) + (has_lower ? 1 : 0) + (has_digit ? 1 : 0) + (has_other ? 1 : 0);
    return classes < 3;
}

static std::string hostname_only(std::string host) {
    host = to_lower(trim(host));
    if (host.empty()) return "";
    if (host.front() == '[') {
        const std::size_t end = host.find(']');
        return end == std::string::npos ? host : host.substr(0, end + 1);
    }
    const std::size_t colon = host.rfind(':');
    if (colon != std::string::npos && host.find(':') == colon) return host.substr(0, colon);
    return host;
}

static std::string hostname_from_url(std::string url) {
    url = to_lower(trim(url));
    const std::size_t scheme = url.find("://");
    if (scheme != std::string::npos) url = url.substr(scheme + 3);
    const std::size_t slash = url.find('/');
    if (slash != std::string::npos) url = url.substr(0, slash);
    const std::size_t at = url.rfind('@');
    if (at != std::string::npos) url = url.substr(at + 1);
    return hostname_only(url);
}

static Settings load_settings() {
    std::lock_guard<std::mutex> lock(g_cfg_mu);
    std::time_t now = std::time(nullptr);
    if (g_cached_cfg_at != 0 && now - g_cached_cfg_at <= 2) {
        return g_cached_cfg;
    }

    Settings s;
    std::ifstream f(g_cfg_path);
    if (f.is_open()) {
        try {
            json j;
            f >> j;
            json net = j.value("network", json::object());
            json db = j.value("database", json::object());
            json ptlc = j.value("ptlc", json::object());
            s.enabled = parse_bool(net.value("waf_challenge_enabled", json(true)), true);
            s.strict_mode = parse_bool(net.value("waf_challenge_strict_mode", json(true)), true);
            s.provider_token_gate_enabled = parse_bool(net.value("provider_token_gate_enabled", json(false)), false);
            s.bind = json_get_string(net, "waf_challenge_bind", "127.0.0.1");
            s.port = std::max(1, std::min(65535, json_get_int(net, "waf_challenge_port", 18444)));
            s.ttl = std::max(60, std::min(86400, json_get_int(net, "waf_challenge_ttl_sec", 1800)));
            s.pow_bits = std::max(8, std::min(24, json_get_int(net, "waf_pow_bits", 14)));
            s.challenge_wait_min_ms = std::max(300, std::min(30000, json_get_int(net, "waf_challenge_wait_min_ms", 1500)));
            s.challenge_wait_max_ms = std::max(s.challenge_wait_min_ms, std::min(60000, json_get_int(net, "waf_challenge_wait_max_ms", 4500)));
            s.challenge_type = std::max(1, std::min(66, json_get_int(net, "waf_challenge_type", 1)));
            s.challenge_abuse_fail_threshold = std::max(2, std::min(100, json_get_int(net, "waf_challenge_abuse_fail_threshold", 5)));
            s.challenge_abuse_window_sec = std::max(30, std::min(3600, json_get_int(net, "waf_challenge_abuse_window_sec", 300)));
            s.challenge_abuse_ban_sec = std::max(1, std::min(3600, json_get_int(net, "waf_challenge_abuse_ban_sec", 60)));
            s.challenge_abuse_max_ban_sec = std::max(s.challenge_abuse_ban_sec, std::min(86400, json_get_int(net, "waf_challenge_abuse_max_ban_sec", 3600)));
            s.challenge_new_limit_per_min = std::max(1, std::min(600, json_get_int(net, "waf_challenge_new_limit_per_min", 30)));
            s.challenge_abuse_log = trim(json_get_string(net, "waf_challenge_abuse_log", "/var/log/pteroprotect/challenge-abuse.log"));
            if (s.challenge_abuse_log.empty()) s.challenge_abuse_log = "/var/log/pteroprotect/challenge-abuse.log";
            s.challenge_abuse_state_file = trim(json_get_string(net, "waf_challenge_abuse_state_file", "/pteroprotect/runtime/challenge_abuse_state.tsv"));
            s.challenge_theme_custom_enabled = parse_bool(net.value("waf_challenge_theme_custom_enabled", json(false)), false);
            s.challenge_theme_gradient_start = sanitize_hex_color(
                json_get_string(net, "waf_challenge_theme_gradient_start", "#08080a"),
                "#08080a"
            );
            s.challenge_theme_gradient_end = sanitize_hex_color(
                json_get_string(net, "waf_challenge_theme_gradient_end", "#111113"),
                "#111113"
            );
            s.challenge_theme_accent = sanitize_hex_color(
                json_get_string(net, "waf_challenge_theme_accent", "#f2f0ea"),
                "#f2f0ea"
            );
            s.turnstile_site_key = trim(json_get_string(net, "waf_turnstile_site_key", ""));
            s.turnstile_secret = trim(json_get_string(net, "waf_turnstile_secret", ""));
            s.turnstile_verify_url = trim(json_get_string(net, "waf_turnstile_verify_url", "https://challenges.cloudflare.com/turnstile/v0/siteverify"));
            if (s.turnstile_verify_url.rfind("https://", 0) != 0 && s.turnstile_verify_url.rfind("http://", 0) != 0) {
                s.turnstile_verify_url = "https://challenges.cloudflare.com/turnstile/v0/siteverify";
            }
            s.turnstile_expected_hostname = hostname_only(json_get_string(net, "waf_turnstile_hostname", ""));
            if (s.turnstile_expected_hostname.empty()) {
                json monitor = j.value("monitor", json::object());
                s.turnstile_expected_hostname = hostname_from_url(json_get_string(monitor, "external_url", ""));
            }
            s.cookie_name = trim(json_get_string(net, "waf_challenge_cookie_name", "pp_clearance"));
            if (s.cookie_name.empty()) s.cookie_name = "pp_clearance";
            s.session_cookie_name = trim(json_get_string(net, "session_cookie_name", "pterodactyl_session"));
            if (s.session_cookie_name.empty()) s.session_cookie_name = "pterodactyl_session";
            s.cookie_secure_mode = to_lower(trim(json_get_string(net, "challenge_cookie_secure_mode", "auto")));
            if (!(s.cookie_secure_mode == "auto" || s.cookie_secure_mode == "always" || s.cookie_secure_mode == "never")) {
                s.cookie_secure_mode = "auto";
            }
            s.session_ip_prefix_v4 = std::max(8, std::min(32, json_get_int(net, "session_ip_prefix_v4", 24)));
            s.session_ip_prefix_v6 = std::max(32, std::min(128, json_get_int(net, "session_ip_prefix_v6", 56)));
            s.session_grace_sec = std::max(0, std::min(300, json_get_int(net, "session_grace_sec", 20)));
            s.node_id = trim(json_get_string(net, "node_id", "local-node"));
            if (s.node_id.empty()) s.node_id = "local-node";
            s.secret = trim(json_get_string(net, "waf_challenge_secret", ""));
            if (s.secret.empty() && parse_bool(net.value("waf_challenge_legacy_secret_fallback", json(false)), false)) {
                s.secret = trim(json_get_string(net, "unblock_portal_token", ""));
            }
            if (net.contains("trusted_hosts")) {
                if (net["trusted_hosts"].is_array()) {
                    for (const auto& item : net["trusted_hosts"]) {
                        if (!item.is_string()) continue;
                        std::string host = trim(item.get<std::string>());
                        if (!host.empty()) s.trusted_hosts.push_back(host);
                    }
                } else if (net["trusted_hosts"].is_string()) {
                    std::stringstream ss(net["trusted_hosts"].get<std::string>());
                    std::string part;
                    while (std::getline(ss, part, ',')) {
                        part = trim(part);
                        if (!part.empty()) s.trusted_hosts.push_back(part);
                    }
                }
            }
            auto append_provider_cidrs = [&](const json& node) {
                if (node.is_array()) {
                    for (const auto& item : node) {
                        if (!item.is_string()) continue;
                        std::string cidr = trim(item.get<std::string>());
                        if (!cidr.empty()) s.provider_token_cidrs.push_back(cidr);
                    }
                } else if (node.is_string()) {
                    append_csv_parts(node.get<std::string>(), s.provider_token_cidrs);
                }
            };
            if (net.contains("provider_token_ipv4_cidrs")) append_provider_cidrs(net["provider_token_ipv4_cidrs"]);
            if (net.contains("provider_token_ipv6_cidrs")) append_provider_cidrs(net["provider_token_ipv6_cidrs"]);
            s.provider_token_cache_file = trim(json_get_string(net, "provider_token_cache_file", "/pteroprotect/cache/provider_ranges.txt"));
            s.provider_token_cache_max_age_sec = std::max(300, std::min(2592000, json_get_int(net, "provider_token_cache_max_age_sec", 604800)));
            s.provider_token_ip_cache_file = trim(json_get_string(net, "provider_token_ip_cache_file", "/pteroprotect/cache/provider_ip_cache.json"));
            s.provider_token_ip_cache_ttl_sec = std::max(300, std::min(2592000, json_get_int(net, "provider_token_ip_cache_ttl_sec", 604800)));
            s.runtime_attack_rules_enabled = parse_bool(net.value("runtime_attack_rules_enabled", json(true)), true);
            s.runtime_attack_rules_file = trim(json_get_string(net, "runtime_attack_rules_file", "/dev/shm/pteroprotect/attack_rules.tsv"));
            s.runtime_attack_rule_min_confidence = std::max(1, std::min(100, json_get_int(net, "runtime_attack_rule_min_confidence", 72)));
            if (net.contains("provider_token_provider_keywords")) {
                if (net["provider_token_provider_keywords"].is_array()) {
                    for (const auto& item : net["provider_token_provider_keywords"]) {
                        if (!item.is_string()) continue;
                        std::string keyword = to_lower(trim(item.get<std::string>()));
                        if (!keyword.empty()) s.provider_token_provider_keywords.push_back(keyword);
                    }
                } else if (net["provider_token_provider_keywords"].is_string()) {
                    std::vector<std::string> parts;
                    append_csv_parts(net["provider_token_provider_keywords"].get<std::string>(), parts);
                    for (const auto& part : parts) s.provider_token_provider_keywords.push_back(to_lower(part));
                }
            }
            if (!s.provider_token_cache_file.empty()) {
                append_provider_cidrs_from_file(s.provider_token_cache_file, s.provider_token_cidrs);
            }
            s.db_host = trim(db.value("host", std::string("127.0.0.1")));
            if (s.db_host.empty()) s.db_host = "127.0.0.1";
            s.db_user = trim(db.value("user", std::string("")));
            s.db_password = db.value("password", std::string(""));
            s.db_name = trim(db.value("name", std::string("")));
            s.db_ssl_mode = to_lower(trim(db.value("tls_mode", std::string("preferred"))));
            if (s.db_ssl_mode.empty()) s.db_ssl_mode = "preferred";
            s.db_ssl_ca = trim(db.value("tls_ca", std::string("")));
            s.allow_weak_secret = parse_bool(net.value("waf_challenge_allow_weak_secret", json(false)), false);
            s.panel_app_key = trim(ptlc.value("app_key", std::string("")));
        } catch (...) {
            // keep defaults
        }
    }
    std::map<std::string, std::string> panel_env = parse_env_file("/var/www/pterodactyl/.env");
    if (s.db_host.empty()) s.db_host = "127.0.0.1";
    if (s.db_user.empty()) {
        auto it = panel_env.find("DB_USERNAME");
        if (it != panel_env.end()) s.db_user = trim(it->second);
    }
    if (s.db_password.empty()) {
        auto it = panel_env.find("DB_PASSWORD");
        if (it != panel_env.end()) s.db_password = it->second;
    }
    if (s.db_name.empty()) {
        auto it = panel_env.find("DB_DATABASE");
        if (it != panel_env.end()) s.db_name = trim(it->second);
    }
    if (s.panel_app_key.empty()) {
        auto it = panel_env.find("APP_KEY");
        if (it != panel_env.end()) s.panel_app_key = trim(it->second);
    }
    if (s.secret.empty()) {
        const char* env_secret = std::getenv("PTEROPROTECT_WAF_CHALLENGE_SECRET");
        if (env_secret && *env_secret) s.secret = trim(env_secret);
    }
    if (s.secret.empty()) {
        if (g_ephemeral_secret.empty()) g_ephemeral_secret = random_nonce();
        s.secret = g_ephemeral_secret;
    } else if (secret_is_weak(s.secret)) {
        s.secret_weak = true;
    }
    g_cached_cfg = s;
    g_cached_cfg_at = now;
    return s;
}

struct HttpRequest {
    std::string method;
    std::string target;
    std::string path;
    std::string query;
    std::map<std::string, std::string> headers;
    std::string body;
    std::string remote_ip;
};

static std::string original_request_path(const HttpRequest& req) {
    auto it = req.headers.find("x-pteroprotect-original-uri");
    if (it != req.headers.end() && !trim(it->second).empty()) return trim(it->second);
    it = req.headers.find("x-original-uri");
    if (it != req.headers.end() && !trim(it->second).empty()) return trim(it->second);
    return req.path;
}

static std::string original_request_method(const HttpRequest& req) {
    auto it = req.headers.find("x-pteroprotect-original-method");
    if (it != req.headers.end() && !trim(it->second).empty()) return to_upper_ascii(trim(it->second));
    it = req.headers.find("x-original-method");
    if (it != req.headers.end() && !trim(it->second).empty()) return to_upper_ascii(trim(it->second));
    return to_upper_ascii(req.method);
}

static std::string web_decision_path_class(const HttpRequest& req) {
    std::string path = original_request_path(req);
    std::size_t q = path.find('?');
    if (q != std::string::npos) path.resize(q);
    path = normalize_attack_rule_path(path);
    if (path == "/") return "/";
    if (path.rfind("/auth/", 0) == 0 || path == "/auth") return "/auth/";
    if (path.rfind("/api/client/", 0) == 0 || path == "/api/client") return "/api/client/";
    if (path.rfind("/api/", 0) == 0 || path == "/api") return "/api/";
    if (path.rfind("/admin/", 0) == 0 || path == "/admin") return "/admin/";
    if (path.rfind("/server/", 0) == 0 || path == "/server") return "/server/";
    return "public";
}

static std::string web_decision_cache_key(const Settings& s, const HttpRequest& req, const std::string& ip, const std::string& ua_fp, const std::string& sid_fp, const std::string& token_fp) {
    return ip_prefix_of(ip, s.session_ip_prefix_v4, s.session_ip_prefix_v6) + "|" + ua_fp + "|" + original_request_method(req) + "|" + web_decision_path_class(req) + "|" + sid_fp + "|" + token_fp;
}

static bool web_decision_cache_hit(const std::string& key) {
    if (key.empty()) return false;
    const std::time_t now = std::time(nullptr);
    std::lock_guard<std::mutex> lock(g_web_decision_mu);
    auto it = g_web_decision_cache.find(key);
    if (it == g_web_decision_cache.end()) return false;
    if (it->second <= now) {
        g_web_decision_cache.erase(it);
        return false;
    }
    return true;
}

static void web_decision_cache_store(const std::string& key, int ttl_sec = 5) {
    if (key.empty()) return;
    const std::time_t now = std::time(nullptr);
    std::lock_guard<std::mutex> lock(g_web_decision_mu);
    for (auto it = g_web_decision_cache.begin(); it != g_web_decision_cache.end();) {
        if (it->second <= now) it = g_web_decision_cache.erase(it);
        else ++it;
    }
    while (g_web_decision_cache.size() > 50000) g_web_decision_cache.erase(g_web_decision_cache.begin());
    g_web_decision_cache[key] = now + std::max(1, ttl_sec);
}

static bool runtime_attack_rule_matches(const Settings& s, const HttpRequest& req, const std::string& ua, AttackRule* matched = nullptr) {
    std::vector<AttackRule> rules = load_runtime_attack_rules(s);
    if (rules.empty()) return false;
    const std::string method = original_request_method(req);
    const std::string path = normalize_attack_rule_path(original_request_path(req));
    const std::string ua_family = attack_rule_ua_family(ua);

    for (const AttackRule& rule : rules) {
        std::vector<std::string> parts = split_char(rule.fingerprint, '|');
        if (parts.size() != 4) continue;
        if (parts[0] != method) continue;
        if (parts[1] != path) continue;
        if (parts[3] != ua_family) continue;
        if (matched) *matched = rule;
        return true;
    }
    return false;
}

static std::map<std::string, std::string> parse_query(const std::string& q) {
    std::map<std::string, std::string> out;
    std::size_t i = 0;
    while (i < q.size()) {
        std::size_t amp = q.find('&', i);
        if (amp == std::string::npos) amp = q.size();
        std::string part = q.substr(i, amp - i);
        std::size_t eq = part.find('=');
        std::string k = (eq == std::string::npos) ? part : part.substr(0, eq);
        std::string v = (eq == std::string::npos) ? "" : part.substr(eq + 1);
        out[k] = v;
        i = amp + 1;
    }
    return out;
}

static bool safe_redirect_path(const std::string& raw, std::string& out) {
    out.clear();
    if (raw.empty() || raw[0] != '/') return false;
    if (raw.size() >= 2 && (raw[1] == '/' || raw[1] == '\\' || raw[1] == '\t')) return false;
    for (unsigned char c : raw) {
        if (c < 0x20 || c == 0x7f) return false;
        if (c == '\\' || c == '\'' || c == '"' || c == '<' || c == '>' || c == '`') return false;
    }
    std::size_t pos = 0;
    while (pos < raw.size()) {
        std::size_t next = raw.find('/', pos);
        if (next == std::string::npos) next = raw.size();
        std::string segment = raw.substr(pos, next - pos);
        if (segment == "..") return false;
        pos = next + 1;
    }
    out = raw;
    return true;
}

static std::string js_single_quote_literal(const std::string& raw) {
    std::string out;
    out.reserve(raw.size() + 8);
    for (unsigned char c : raw) {
        switch (c) {
            case '\\': out += "\\\\"; break;
            case '\'': out += "\\'"; break;
            case '"':  out += "\\\""; break;
            case '<':  out += "\\x3c"; break;
            case '>':  out += "\\x3e"; break;
            case '&':  out += "\\x26"; break;
            case '\n': out += "\\n"; break;
            case '\r': out += "\\r"; break;
            case '\t': out += "\\t"; break;
            default:
                if (c < 0x20 || c == 0x7f) out += "\\x3f";
                else out += static_cast<char>(c);
        }
    }
    return out;
}

static int clamp_challenge_type(int value) {
    if (value < 1) return 1;
    if (value > 66) return 66;
    return value;
}

static int resolve_challenge_type(const Settings& s, const std::map<std::string, std::string>& q) {
    int t = clamp_challenge_type(s.challenge_type);
    auto parse = [&](const std::string& raw, int fallback) -> int {
        try {
            return clamp_challenge_type(std::stoi(trim(raw)));
        } catch (...) {
            return fallback;
        }
    };
    auto it = q.find("type");
    if (it != q.end()) return parse(it->second, t);
    it = q.find("ct");
    if (it != q.end()) return parse(it->second, t);
    return t;
}

static std::string challenge_type_name(int type) {
    static const std::vector<std::string> names = {
        "Type 01 Equation Gate", "Type 02 Icon Census", "Type 03 Word Forge", "Type 04 Number Trail", "Type 05 Code Mirror", "Type 06 Voice Echo",
        "Type 07 Formula Weave", "Type 08 Glyph Tally", "Type 09 Lexi Shuffle", "Type 10 Delta Ladder", "Type 11 Cipher Trace", "Type 12 Audio Phrase",
        "Type 13 Symbol Chain", "Type 14 Pixel Count", "Type 15 Token Builder", "Type 16 Pulse Sequence", "Type 17 Key Replay", "Type 18 Mic Relay",
        "Type 19 Operand Quest", "Type 20 Emoji Sweep", "Type 21 Anagram Lock", "Type 22 Step Progression", "Type 23 Code Relay", "Type 24 Voice Relay",
        "Type 25 Bracket Logic", "Type 26 Target Counter", "Type 27 Word Rewire", "Type 28 Pattern Rise", "Type 29 String Match", "Type 30 Speech Match",
        "Type 31 Grid Solver", "Type 32 Icon Merge", "Type 33 Phrase Puzzle", "Type 34 Gap Sequence", "Type 35 Signature Copy", "Type 36 Vocal Token",
        "Type 37 Compute Path", "Type 38 Marker Count", "Type 39 Letter Craft", "Type 40 Increment Path", "Type 41 Passcode Echo", "Type 42 Voice Token",
        "Type 43 Numeric Blend", "Type 44 Icon Blend", "Type 45 Jumble Decode", "Type 46 Ladder Guess", "Type 47 Checksum Copy", "Type 48 Speech Decode",
        "Type 49 Operand Shift", "Type 50 Focus Count", "Type 51 Syntax Puzzle", "Type 52 Offset Sequence", "Type 53 Tag Replay", "Type 54 Audio Verify",
        "Type 55 Chain Compute", "Type 56 Visual Count", "Type 57 Lexicon Twist", "Type 58 Orbit Sequence", "Type 59 Keyframe Copy", "Type 60 Mic Verify",
        "Type 61 Logic Mix", "Type 62 Visual Sweep", "Type 63 Puzzle Mesh", "Type 64 Sequence Mesh", "Type 65 Code Mesh", "Type 66 Voice Mesh"
    };
    int t = clamp_challenge_type(type) - 1;
    return names[static_cast<std::size_t>(t)];
}

static int challenge_mode_for_type(int type) {
    return clamp_challenge_type(type) - 1; // unique mode id per type
}

static std::string challenge_mode_name(int challenge_type) {
    return std::string("variant_") + std::to_string(clamp_challenge_type(challenge_type));
}

static std::string challenge_theme_css_vars(const Settings& s, int type) {
    (void)type;
    if (!s.challenge_theme_custom_enabled) {
        return "--bg:#0a0908;"
               "--bg2:#0e0d0b;"
               "--card:#12110f;"
               "--line:rgba(242,238,230,.16);"
               "--line-strong:rgba(242,238,230,.3);"
               "--text:#f2eee6;"
               "--muted:#b0aaa0;"
               "--dim:#948e84;"
               "--acc:#e8e2d6;"
               "--acc-ink:#0a0908;"
               "--acc2:#b0aaa0;"
               "--err:#e08a7a;"
               "--radius:12px;"
               "color-scheme:dark;";
    }
    const std::string gs = sanitize_hex_color(s.challenge_theme_gradient_start, "#0a0908");
    const std::string ge = sanitize_hex_color(s.challenge_theme_gradient_end, "#0e0d0b");
    const std::string ac = sanitize_hex_color(s.challenge_theme_accent, "#e8e2d6");
    return "--bg:" + gs + ";"
           "--bg2:" + ge + ";"
           "--card:#12110f;"
           "--line:rgba(242,238,230,.16);"
           "--line-strong:rgba(242,238,230,.3);"
           "--text:#f2eee6;"
           "--muted:#b0aaa0;"
           "--dim:#948e84;"
           "--acc:" + ac + ";"
           "--acc-ink:#0a0908;"
           "--acc2:" + ac + ";"
           "--err:#e08a7a;"
           "--radius:12px;"
           "color-scheme:dark;";
}

static void apply_challenge_profile_tuning(
    int type,
    int& adaptive_pow_bits,
    int& wait_min_ms,
    int& wait_max_ms,
    int& adaptive_pow_mem_mb,
    int& adaptive_pow_cpu_level
) {
    int t = clamp_challenge_type(type);
    int family = (t - 1) / 6; // 0..10
    int slot = (t - 1) % 6;   // 0..5

    // Family controls global hardness trend.
    adaptive_pow_bits += (family / 2) - 1;     // -1..+4
    adaptive_pow_cpu_level += family / 3;      // 0..3
    wait_min_ms += family * 350;
    wait_max_ms += family * 700;

    // Slot controls fine-grained behavior diversity.
    adaptive_pow_bits += (slot >= 3 ? 1 : 0) - (slot == 0 ? 1 : 0);
    adaptive_pow_mem_mb += ((slot % 4) - 1) * 8; // -8,0,+8,+16
    adaptive_pow_cpu_level += (slot % 2 == 0 ? 1 : 0);

    if (slot == 4 || slot == 5) {
        wait_min_ms += 900;
        wait_max_ms += 1400;
    }
    if (slot == 2) {
        wait_min_ms = std::max(2500, wait_min_ms - 700);
        wait_max_ms = std::max(wait_min_ms + 1200, wait_max_ms - 1200);
    }

    adaptive_pow_bits = std::max(8, std::min(24, adaptive_pow_bits));
    adaptive_pow_mem_mb = std::max(8, std::min(192, adaptive_pow_mem_mb));
    adaptive_pow_cpu_level = std::max(1, std::min(8, adaptive_pow_cpu_level));
    wait_min_ms = std::max(2500, std::min(22000, wait_min_ms));
    wait_max_ms = std::max(wait_min_ms + 1000, std::min(26000, wait_max_ms));
}

static std::string random_nonce() {
    std::random_device rd;
    std::mt19937_64 gen(rd());
    std::uniform_int_distribution<int> dis(0, 255);
    unsigned char raw[18];
    for (unsigned char& c : raw) c = static_cast<unsigned char>(dis(gen));
    return base64url_encode(raw, sizeof(raw));
}

static std::string random_token(int len = 8) {
    static const char k[] = "abcdefghijklmnopqrstuvwxyz0123456789";
    std::random_device rd;
    std::mt19937 gen(rd());
    std::uniform_int_distribution<int> dis(0, static_cast<int>(sizeof(k) - 2));
    std::string out;
    out.reserve(static_cast<std::size_t>(len));
    for (int i = 0; i < len; ++i) out.push_back(k[dis(gen)]);
    return out;
}

static std::string first_xff_ip(const std::string& xff) {
    std::size_t pos = xff.find(',');
    if (pos == std::string::npos) return trim(xff);
    return trim(xff.substr(0, pos));
}

static bool is_ip_literal(const std::string& ip) {
    sockaddr_in sa4{};
    if (inet_pton(AF_INET, ip.c_str(), &sa4.sin_addr) == 1) return true;
    sockaddr_in6 sa6{};
    return inet_pton(AF_INET6, ip.c_str(), &sa6.sin6_addr) == 1;
}

static bool is_loopback_proxy_ip(const std::string& ip) {
    std::string t = trim(ip);
    return t == "127.0.0.1" || t == "::1" || t == "::ffff:127.0.0.1";
}

static std::string resolve_client_ip(const HttpRequest& req) {
    std::string peer = trim(req.remote_ip);
    if (is_loopback_proxy_ip(peer)) {
        auto it_real = req.headers.find("x-real-ip");
        if (it_real != req.headers.end()) {
            std::string v = first_xff_ip(it_real->second);
            if (!v.empty() && is_ip_literal(v)) return v;
        }
        auto it_xff = req.headers.find("x-forwarded-for");
        if (it_xff != req.headers.end()) {
            std::string v = first_xff_ip(it_xff->second);
            if (!v.empty() && is_ip_literal(v)) return v;
        }
    }
    return is_ip_literal(peer) ? peer : "127.0.0.1";
}

static bool is_ipv4_literal(const std::string& ip) {
    sockaddr_in sa{};
    return inet_pton(AF_INET, ip.c_str(), &sa.sin_addr) == 1;
}

static int connect_ipv4_with_timeout(const std::string& ip, int port, int timeout_ms) {
    int fd = socket(AF_INET, SOCK_STREAM, 0);
    if (fd < 0) return -1;

    int flags = fcntl(fd, F_GETFL, 0);
    if (flags >= 0) (void)fcntl(fd, F_SETFL, flags | O_NONBLOCK);

    sockaddr_in dst{};
    dst.sin_family = AF_INET;
    dst.sin_port = htons(static_cast<uint16_t>(port));
    if (inet_pton(AF_INET, ip.c_str(), &dst.sin_addr) != 1) {
        close(fd);
        return -1;
    }

    int rc = connect(fd, reinterpret_cast<sockaddr*>(&dst), sizeof(dst));
    if (rc != 0 && errno != EINPROGRESS) {
        close(fd);
        return -1;
    }

    fd_set wfds;
    FD_ZERO(&wfds);
    FD_SET(fd, &wfds);
    timeval tv{};
    tv.tv_sec = timeout_ms / 1000;
    tv.tv_usec = (timeout_ms % 1000) * 1000;
    rc = select(fd + 1, nullptr, &wfds, nullptr, &tv);
    if (rc <= 0) {
        close(fd);
        return -1;
    }

    int soerr = 0;
    socklen_t soerr_len = sizeof(soerr);
    if (getsockopt(fd, SOL_SOCKET, SO_ERROR, &soerr, &soerr_len) != 0 || soerr != 0) {
        close(fd);
        return -1;
    }

    if (flags >= 0) (void)fcntl(fd, F_SETFL, flags);
    timeval io_tv{};
    io_tv.tv_sec = timeout_ms / 1000;
    io_tv.tv_usec = (timeout_ms % 1000) * 1000;
    (void)setsockopt(fd, SOL_SOCKET, SO_RCVTIMEO, &io_tv, sizeof(io_tv));
    (void)setsockopt(fd, SOL_SOCKET, SO_SNDTIMEO, &io_tv, sizeof(io_tv));
    return fd;
}

static bool response_indicates_server_or_html(const std::string& response) {
    std::string low = to_lower(response);
    const bool server_banner =
        (low.find("\nserver: nginx") != std::string::npos) ||
        (low.find("\nserver: apache") != std::string::npos) ||
        (low.find("\nserver: openresty") != std::string::npos);
    const bool html_like =
        (low.find("content-type: text/html") != std::string::npos) ||
        (low.find("<!doctype html") != std::string::npos) ||
        (low.find("<html") != std::string::npos) ||
        (low.find("<head") != std::string::npos) ||
        (low.find("<body") != std::string::npos);
    return server_banner || html_like;
}

static bool probe_http_plain(const std::string& ip, int port) {
    int fd = connect_ipv4_with_timeout(ip, port, 450);
    if (fd < 0) return false;

    std::string req = "GET / HTTP/1.0\r\nHost: " + ip + "\r\nConnection: close\r\n\r\n";
    (void)send(fd, req.data(), req.size(), 0);
    char buf[4096];
    ssize_t n = recv(fd, buf, sizeof(buf), 0);
    close(fd);
    if (n <= 0) return false;
    return response_indicates_server_or_html(std::string(buf, buf + n));
}

static bool probe_http_tls(const std::string& ip, int port) {
    int fd = connect_ipv4_with_timeout(ip, port, 650);
    if (fd < 0) return false;

    SSL_CTX* ctx = SSL_CTX_new(TLS_client_method());
    if (!ctx) {
        close(fd);
        return false;
    }
    SSL_CTX_set_verify(ctx, SSL_VERIFY_NONE, nullptr);
    SSL* ssl = SSL_new(ctx);
    if (!ssl) {
        SSL_CTX_free(ctx);
        close(fd);
        return false;
    }
    (void)SSL_set_tlsext_host_name(ssl, ip.c_str());
    SSL_set_fd(ssl, fd);
    if (SSL_connect(ssl) <= 0) {
        SSL_free(ssl);
        SSL_CTX_free(ctx);
        close(fd);
        return false;
    }

    std::string req = "GET / HTTP/1.0\r\nHost: " + ip + "\r\nConnection: close\r\n\r\n";
    (void)SSL_write(ssl, req.data(), static_cast<int>(req.size()));
    char buf[4096];
    int n = SSL_read(ssl, buf, sizeof(buf));
    SSL_shutdown(ssl);
    SSL_free(ssl);
    SSL_CTX_free(ctx);
    close(fd);
    if (n <= 0) return false;
    return response_indicates_server_or_html(std::string(buf, buf + n));
}

[[maybe_unused]] static bool probe_client_http_server_banner(const std::string& ip) {
    if (!is_ipv4_literal(ip)) return false;
    if (probe_http_plain(ip, 80)) return true;
    if (probe_http_tls(ip, 443)) return true;
    return false;
}

static std::string read_cookie(const std::string& cookie_hdr, const std::string& name) {
    std::size_t i = 0;
    while (i < cookie_hdr.size()) {
        std::size_t sem = cookie_hdr.find(';', i);
        if (sem == std::string::npos) sem = cookie_hdr.size();
        std::string p = trim(cookie_hdr.substr(i, sem - i));
        std::size_t eq = p.find('=');
        if (eq != std::string::npos) {
            std::string k = trim(p.substr(0, eq));
            if (k == name) return p.substr(eq + 1);
        }
        i = sem + 1;
    }
    return "";
}

static std::atomic<std::time_t> g_last_nonce_cleanup{0};
static std::atomic<std::time_t> g_last_session_cleanup{0};

static void prune_nonce_capacity_locked(std::time_t now) {
    if (g_nonce_map.size() <= kMaxNonceRecords) return;
    const std::size_t target = kMaxNonceRecords * 9 / 10;
    if (target >= g_nonce_map.size()) return;
    std::vector<std::pair<std::time_t, std::string>> rows;
    rows.reserve(g_nonce_map.size());
    for (const auto& kv : g_nonce_map) rows.push_back({kv.second.exp <= now ? 0 : kv.second.exp, kv.first});
    const std::size_t remove_count = rows.size() - target;
    std::partial_sort(rows.begin(), rows.begin() + static_cast<std::ptrdiff_t>(remove_count), rows.end(),
        [](const std::pair<std::time_t, std::string>& a, const std::pair<std::time_t, std::string>& b) {
            if (a.first != b.first) return a.first < b.first;
            return a.second < b.second;
        });
    for (std::size_t i = 0; i < remove_count; ++i) g_nonce_map.erase(rows[i].second);
}

static void prune_session_capacity_locked(std::time_t now) {
    if (g_ip_session_map.size() <= kMaxSessionRecords) return;
    const std::size_t target = kMaxSessionRecords * 9 / 10;
    if (target >= g_ip_session_map.size()) return;
    std::vector<std::pair<std::time_t, std::string>> rows;
    rows.reserve(g_ip_session_map.size());
    for (const auto& kv : g_ip_session_map) rows.push_back({kv.second.exp <= now ? 0 : kv.second.exp, kv.first});
    const std::size_t remove_count = rows.size() - target;
    std::partial_sort(rows.begin(), rows.begin() + static_cast<std::ptrdiff_t>(remove_count), rows.end(),
        [](const std::pair<std::time_t, std::string>& a, const std::pair<std::time_t, std::string>& b) {
            if (a.first != b.first) return a.first < b.first;
            return a.second < b.second;
        });
    for (std::size_t i = 0; i < remove_count; ++i) g_ip_session_map.erase(rows[i].second);
}

static void cleanup_nonce_map() {
    const std::time_t now = std::time(nullptr);
    const std::time_t last = g_last_nonce_cleanup.load(std::memory_order_relaxed);
    if (last != 0 && now - last < 30) return;
    std::lock_guard<std::mutex> lock(g_nonce_mu);
    const std::time_t recheck = g_last_nonce_cleanup.load(std::memory_order_relaxed);
    if (recheck != 0 && now - recheck < 30) return;
    g_last_nonce_cleanup.store(now, std::memory_order_relaxed);
    for (auto it = g_nonce_map.begin(); it != g_nonce_map.end();) {
        if (it->second.exp <= now) it = g_nonce_map.erase(it);
        else ++it;
    }
    prune_nonce_capacity_locked(now);
}

static void cleanup_session_map() {
    const std::time_t now = std::time(nullptr);
    const std::time_t last = g_last_session_cleanup.load(std::memory_order_relaxed);
    if (last != 0 && now - last < 30) return;
    std::lock_guard<std::mutex> lock(g_session_mu);
    const std::time_t recheck = g_last_session_cleanup.load(std::memory_order_relaxed);
    if (recheck != 0 && now - recheck < 30) return;
    g_last_session_cleanup.store(now, std::memory_order_relaxed);
    for (auto it = g_ip_session_map.begin(); it != g_ip_session_map.end();) {
        if (it->second.exp <= now) it = g_ip_session_map.erase(it);
        else ++it;
    }
    prune_session_capacity_locked(now);
}

static int json_int_or(const json& j, const std::string& key, int fallback = 0) {
    if (!j.is_object()) return fallback;
    auto it = j.find(key);
    if (it == j.end()) return fallback;
    if (it->is_number_integer()) return it->get<int>();
    if (it->is_number_float()) return static_cast<int>(it->get<double>());
    if (it->is_string()) {
        try { return std::stoi(it->get<std::string>()); } catch (...) { return fallback; }
    }
    return fallback;
}

static bool behavior_pass(const json& behavior, const NonceRec& rec) {
    // Simple anti-bot heuristics:
    // require some interaction time + either pointer gesture or touch/scroll/key activity.
    const int duration_ms = std::max(0, json_int_or(behavior, "duration_ms", 0));
    const int pointer_moves = std::max(0, json_int_or(behavior, "pointer_moves", 0));
    const int pointer_distance = std::max(0, json_int_or(behavior, "pointer_distance", 0));
    const int pointer_dir_changes = std::max(0, json_int_or(behavior, "pointer_dir_changes", 0));
    const int touch_moves = std::max(0, json_int_or(behavior, "touch_moves", 0));
    const int scroll_count = std::max(0, json_int_or(behavior, "scroll_count", 0));
    const int key_count = std::max(0, json_int_or(behavior, "key_count", 0));

    const std::time_t now = std::time(nullptr);
    const int server_age_ms = rec.issued_at > 0 ? static_cast<int>(std::max<std::time_t>(0, now - rec.issued_at) * 1000) : 0;
    const int effective_ms = std::max(duration_ms, server_age_ms);
    int min_ms = std::max(1000, rec.min_connection_ms);
    if (rec.click_verified) {
        min_ms = 300;
    }
    if (effective_ms < min_ms) return false;
    if (rec.click_verified) return pointer_moves >= 1 || touch_moves >= 1 || scroll_count >= 1 || key_count >= 1;

    const bool pointer_ok = (pointer_moves >= 2 && pointer_distance >= 30 && (pointer_dir_changes >= 1 || pointer_moves >= 4));
    const bool touch_ok = (touch_moves >= 1);
    const bool fallback_ok = (scroll_count >= 1 || key_count >= 1 || pointer_moves >= 2);
    return pointer_ok || touch_ok || fallback_ok;
}

static bool ua_declared_browser(const std::string& ua) {
    if (ua.size() < 8 || ua.size() > 1200) return false;
    const std::string low = to_lower(ua);
    static const std::vector<std::string> blocked = {
        "curl/", "wget/", "python-requests", "go-http-client", "libwww-perl",
        "java/", "aiohttp", "httpclient", "axios/", "node-fetch", "scrapy", "postmanruntime",
        "headless", "headlesschrome", "puppeteer", "playwright", "selenium", "phantomjs"
    };
    for (const auto& bad : blocked) {
        if (low.find(bad) != std::string::npos) return false;
    }
    if (low.find("mozilla/5.0") == std::string::npos &&
        low.find("mozilla/") == std::string::npos &&
        low.find("applewebkit/") == std::string::npos &&
        low.find("gecko/") == std::string::npos) {
        return false;
    }
    static const std::vector<std::string> browsers = {
        "chrome/", "crios/", "edg/", "edga/", "edgios/", "firefox/", "fxios/",
        "safari/", "opr/", "opera/", "samsungbrowser/", "miuibrowser/", "huaweibrowser/",
        "duckduckgo/", "brave/", "vivaldi/"
    };
    for (const auto& tok : browsers) {
        if (low.find(tok) != std::string::npos) return true;
    }
    // Allow common mobile webview style signatures after bot token filtering.
    if (low.find("mobile") != std::string::npos &&
        (low.find("version/") != std::string::npos || low.find("wv") != std::string::npos)) {
        return true;
    }
    if (low.find("mozilla/") != std::string::npos &&
        (low.find("applewebkit/") != std::string::npos || low.find("gecko/") != std::string::npos)) {
        return true;
    }
    return false;
}

static bool connection_pass(const json& conn, const std::string& ua) {
    if (!conn.is_object()) return false;
    const bool webdriver = conn.value("webdriver", true);
    if (webdriver) return false;

    const int ua_len = std::max(0, json_int_or(conn, "ua_len", 0));
    const int lang_len = std::max(0, json_int_or(conn, "lang_len", 0));
    const int tz_len = std::max(0, json_int_or(conn, "tz_len", 0));
    const int max_touch_points = std::max(0, json_int_or(conn, "max_touch_points", 0));
    const int hc = std::max(0, json_int_or(conn, "hardware_concurrency", 0));
    const int sw = std::max(0, json_int_or(conn, "screen_w", 0));
    const int sh = std::max(0, json_int_or(conn, "screen_h", 0));
    const int cd = std::max(0, json_int_or(conn, "color_depth", 0));

    if (ua_len < 20 || ua_len > 700) return false;
    if (std::abs(static_cast<int>(ua.size()) - ua_len) > 20) return false;
    if (lang_len < 2 || lang_len > 64) return false;
    if (tz_len < 1 || tz_len > 64) return false;
    if (max_touch_points > 20) return false;
    if (hc > 0 && (hc < 1 || hc > 256)) return false;
    if ((sw > 0 && sw < 120) || (sh > 0 && sh < 120)) return false;
    if (cd > 0 && (cd < 8 || cd > 64)) return false;
    return true;
}

static std::string join_ints_dash(const std::vector<int>& values) {
    std::ostringstream oss;
    for (std::size_t i = 0; i < values.size(); ++i) {
        if (i > 0) oss << "-";
        oss << values[i];
    }
    return oss.str();
}

static std::vector<int> split_ints_dash(const std::string& text) {
    std::vector<int> out;
    std::string cur;
    for (char c : text) {
        if (c == '-') {
            if (!cur.empty()) {
                try { out.push_back(std::stoi(cur)); } catch (...) {}
            }
            cur.clear();
        } else {
            cur.push_back(c);
        }
    }
    if (!cur.empty()) {
        try { out.push_back(std::stoi(cur)); } catch (...) {}
    }
    return out;
}

static int transform_grid_node(int id, int rot, bool flip) {
    int r = id / 3;
    int c = id % 3;
    if (flip) c = 2 - c;
    for (int i = 0; i < rot; ++i) {
        int nr = c;
        int nc = 2 - r;
        r = nr;
        c = nc;
    }
    return r * 3 + c;
}

static std::vector<int> generate_pattern_nodes(std::mt19937& gen) {
    static const std::vector<std::vector<int>> templates = {
        {0, 1, 2, 5, 8},
        {6, 7, 8, 5, 2},
        {0, 3, 6, 7, 8},
        {2, 1, 4, 7, 6},
        {0, 4, 5, 2}
    };
    std::uniform_int_distribution<int> tdis(0, static_cast<int>(templates.size() - 1));
    std::uniform_int_distribution<int> rdis(0, 3);
    std::uniform_int_distribution<int> fdis(0, 1);
    std::uniform_int_distribution<int> len_dis(5, 6);
    std::vector<int> out;
    const auto& base = templates[static_cast<std::size_t>(tdis(gen))];
    int rot = rdis(gen);
    bool flip = fdis(gen) == 1;

    auto can_append = [&](int cand) -> bool {
        if (!out.empty() && out.back() == cand) return false;
        if (out.size() >= 2 && out[out.size() - 2] == cand) return false; // block A-B-A bounce.
        return true;
    };

    for (int n : base) {
        int v = transform_grid_node(n, rot, flip);
        if (can_append(v)) out.push_back(v);
    }

    const int target_len = std::min<int>(len_dis(gen), static_cast<int>(base.size()));
    if (static_cast<int>(out.size()) > target_len) out.resize(static_cast<std::size_t>(target_len));

    std::uniform_int_distribution<int> node_dis(0, 8);
    for (int i = 0; static_cast<int>(out.size()) < target_len && i < 32; ++i) {
        int cand = node_dis(gen);
        if (can_append(cand)) out.push_back(cand);
    }

    if (out.size() < 5) out = {0, 1, 2, 5, 8};
    return out;
}

static bool pattern_pass(const json& pattern, const NonceRec& rec) {
    if (rec.pattern_seq.empty()) return false;
    if (!pattern.is_object()) return false;
    std::vector<int> expected = split_ints_dash(rec.pattern_seq);
    if (expected.empty()) return false;

    if (pattern.contains("clicked_nodes") && pattern["clicked_nodes"].is_array()) {
        const json& arr = pattern["clicked_nodes"];
        if (arr.size() < expected.size() || arr.size() > expected.size() + 2) return false;
        std::vector<int> got;
        got.reserve(arr.size());
        for (const auto& v : arr) {
            if (!v.is_number_integer()) return false;
            int n = v.get<int>();
            if (n < 1 || n > 9) return false;
            got.push_back(n - 1);
        }
        std::vector<int> deduped;
        deduped.reserve(got.size());
        for (int v : got) {
            if (deduped.empty() || deduped.back() != v) deduped.push_back(v);
        }
        if (deduped.size() != expected.size()) return false;
        return deduped == expected;
    }

    if (!pattern.contains("trace") || !pattern["trace"].is_array()) return false;
    const json& trace = pattern["trace"];
    if (trace.size() < 10 || trace.size() > 256) return false;
    const int duration_ms = std::max(0, json_int_or(pattern, "duration_ms", 0));
    const int dir_changes = std::max(0, json_int_or(pattern, "dir_changes", 0));
    if (duration_ms < 900 || duration_ms > 60000) return false;
    if (dir_changes < 1) return false;

    static const double centers[9][2] = {
        {20, 20}, {50, 20}, {80, 20},
        {20, 50}, {50, 50}, {80, 50},
        {20, 80}, {50, 80}, {80, 80}
    };

    auto nearest_node = [&](double x, double y) -> int {
        int best = -1;
        double best_d2 = 1e9;
        for (int i = 0; i < 9; ++i) {
            double dx = x - centers[i][0];
            double dy = y - centers[i][1];
            double d2 = dx * dx + dy * dy;
            if (d2 < best_d2) {
                best_d2 = d2;
                best = i;
            }
        }
        return best_d2 <= (16.0 * 16.0) ? best : -1;
    };

    bool has_prev = false;
    double prev_x = 0.0, prev_y = 0.0;
    int prev_t = -1;
    double travel = 0.0;
    std::vector<int> visited;
    int last_node = -1;

    for (const auto& p : trace) {
        if (!p.is_array() || p.size() < 3) return false;
        if (!p[0].is_number() || !p[1].is_number() || !p[2].is_number_integer()) return false;
        double x = p[0].get<double>();
        double y = p[1].get<double>();
        int t = p[2].get<int>();
        if (x < 0.0 || x > 100.0 || y < 0.0 || y > 100.0 || t < 0) return false;
        if (prev_t >= 0 && t < prev_t) return false;
        prev_t = t;
        if (has_prev) {
            double dx = x - prev_x;
            double dy = y - prev_y;
            travel += std::sqrt(dx * dx + dy * dy);
        }
        prev_x = x;
        prev_y = y;
        has_prev = true;
        int node = nearest_node(x, y);
        if (node >= 0 && node != last_node) {
            visited.push_back(node);
            last_node = node;
        }
    }
    if (travel < 60.0) return false;
    if (visited.size() < expected.size()) return false;
    std::vector<int> deduped;
    deduped.reserve(visited.size());
    for (int v : visited) {
        if (deduped.empty() || deduped.back() != v) deduped.push_back(v);
    }
    if (deduped.size() != expected.size()) return false;
    return deduped == expected;
}

static std::string pattern_hint_text(const std::vector<int>& nodes) {
    auto number_word = [](int n) -> std::string {
        switch (n) {
            case 1: return "one";
            case 2: return "two";
            case 3: return "three";
            case 4: return "four";
            case 5: return "five";
            case 6: return "six";
            case 7: return "seven";
            case 8: return "eight";
            case 9: return "nine";
            default: return "";
        }
    };

    auto obfuscate_word = [](const std::string& in) -> std::string {
        std::random_device rd;
        std::mt19937 gen(rd());
        std::uniform_int_distribution<int> p(0, 99);
        std::vector<std::string> out;
        out.reserve(in.size());
        bool changed = false;

        for (char ch : in) {
            char c = static_cast<char>(std::tolower(static_cast<unsigned char>(ch)));
            std::string repl(1, c);
            std::vector<std::string> candidates;
            switch (c) {
                case 'a': candidates = {"4", "@"}; break;
                case 'e': candidates = {"3"}; break;
                case 'i': candidates = {"1", "!"}; break;
                case 'o': candidates = {"0"}; break;
                case 's': candidates = {"5", "$"}; break;
                case 't': candidates = {"7"}; break;
                case 'b': candidates = {"8"}; break;
                case 'g': candidates = {"9"}; break;
                case 'l': candidates = {"1"}; break;
                case 'z': candidates = {"2"}; break;
                default: break;
            }
            if (!candidates.empty() && p(gen) < 55) {
                repl = candidates[static_cast<std::size_t>(p(gen) % static_cast<int>(candidates.size()))];
                changed = true;
            }
            out.push_back(repl);
        }

        if (!changed) {
            for (std::size_t i = 0; i < out.size(); ++i) {
                if (out[i] == "a") { out[i] = "4"; changed = true; break; }
                if (out[i] == "i") { out[i] = "1"; changed = true; break; }
                if (out[i] == "e") { out[i] = "3"; changed = true; break; }
            }
        }

        std::string joined;
        for (const auto& s : out) joined += s;
        return joined;
    };

    std::ostringstream oss;
    oss << "Follow the word sequence: ";
    for (std::size_t i = 0; i < nodes.size(); ++i) {
        int n = nodes[i];
        if (n < 0 || n > 8) continue;
        if (i > 0) oss << " -> ";
        std::string w = number_word(n + 1);
        if (w.empty()) {
            oss << (n + 1);
        } else {
            oss << obfuscate_word(w);
        }
    }
    return oss.str();
}

static bool secure_equals(const std::string& a, const std::string& b) {
    if (a.size() != b.size()) return false;
    unsigned char diff = 0;
    for (std::size_t i = 0; i < a.size(); ++i) {
        diff |= static_cast<unsigned char>(a[i] ^ b[i]);
    }
    return diff == 0;
}

static bool is_loopback_ip(const std::string& ip) {
    std::string t = trim(ip);
    return t == "127.0.0.1" || t == "::1" || t == "::ffff:127.0.0.1";
}

static bool is_private_or_cgnat_ip(const std::string& ip) {
    in_addr a4{};
    if (inet_pton(AF_INET, ip.c_str(), &a4) == 1) {
        const uint32_t host = ntohl(a4.s_addr);
        if ((host & 0xFF000000u) == 0x0A000000u) return true;        // 10.0.0.0/8
        if ((host & 0xFFF00000u) == 0xAC100000u) return true;        // 172.16.0.0/12
        if ((host & 0xFFFF0000u) == 0xC0A80000u) return true;        // 192.168.0.0/16
        if ((host & 0xFFC00000u) == 0x64400000u) return true;        // 100.64.0.0/10
        if ((host & 0xFFFF0000u) == 0xA9FE0000u) return true;        // 169.254.0.0/16
    }

    in6_addr a6{};
    if (inet_pton(AF_INET6, ip.c_str(), &a6) == 1) {
        if ((a6.s6_addr[0] & 0xFE) == 0xFC) return true;             // fc00::/7
        if (a6.s6_addr[0] == 0xFE && (a6.s6_addr[1] & 0xC0) == 0x80) return true; // fe80::/10
    }
    return false;
}

static bool ip_geo_similar(const std::string& prev_ip_raw, const std::string& now_ip_raw) {
    const std::string prev_ip = trim(prev_ip_raw);
    const std::string now_ip = trim(now_ip_raw);
    if (prev_ip.empty() || now_ip.empty()) return false;
    if (prev_ip == now_ip) return true;
    if (is_loopback_ip(prev_ip) || is_loopback_ip(now_ip)) return true;

    in_addr p4{}, n4{};
    if (inet_pton(AF_INET, prev_ip.c_str(), &p4) == 1 &&
        inet_pton(AF_INET, now_ip.c_str(), &n4) == 1) {
        const uint32_t pa = ntohl(p4.s_addr);
        const uint32_t na = ntohl(n4.s_addr);
        // "Geo mirip" heuristic for IPv4: same /16 (or private/CGNAT family).
        if ((pa & 0xFFFF0000u) == (na & 0xFFFF0000u)) return true;
        if (is_private_or_cgnat_ip(prev_ip) && is_private_or_cgnat_ip(now_ip)) return true;
        return false;
    }

    in6_addr p6{}, n6{};
    if (inet_pton(AF_INET6, prev_ip.c_str(), &p6) == 1 &&
        inet_pton(AF_INET6, now_ip.c_str(), &n6) == 1) {
        // "Geo mirip" heuristic for IPv6: same /48.
        if (p6.s6_addr[0] != n6.s6_addr[0] ||
            p6.s6_addr[1] != n6.s6_addr[1] ||
            p6.s6_addr[2] != n6.s6_addr[2] ||
            p6.s6_addr[3] != n6.s6_addr[3] ||
            p6.s6_addr[4] != n6.s6_addr[4] ||
            p6.s6_addr[5] != n6.s6_addr[5]) {
            return false;
        }
        return true;
    }

    // Different IP family (IPv4 <-> IPv6): treat as not similar.
    return false;
}

static std::string ip_prefix_of(const std::string& ip, int v4_prefix_bits, int v6_prefix_bits) {
    in_addr a4{};
    if (inet_pton(AF_INET, ip.c_str(), &a4) == 1) {
        int bits = std::max(0, std::min(32, v4_prefix_bits));
        const uint32_t host = ntohl(a4.s_addr);
        const uint32_t mask = bits == 0 ? 0u : (bits == 32 ? 0xFFFFFFFFu : (0xFFFFFFFFu << (32 - bits)));
        const uint32_t pref = host & mask;
        std::ostringstream oss;
        oss << "v4:" << bits << ":" << pref;
        return oss.str();
    }
    in6_addr a6{};
    if (inet_pton(AF_INET6, ip.c_str(), &a6) == 1) {
        int bits = std::max(0, std::min(128, v6_prefix_bits));
        const int full = bits / 8;
        const int rem = bits % 8;
        std::ostringstream oss;
        oss << "v6:" << bits << ":";
        for (int i = 0; i < full; ++i) oss << std::hex << std::setw(2) << std::setfill('0') << static_cast<int>(a6.s6_addr[i]);
        if (rem > 0 && full < 16) {
            unsigned char masked = static_cast<unsigned char>(a6.s6_addr[full] & (0xFFu << (8 - rem)));
            oss << std::hex << std::setw(2) << std::setfill('0') << static_cast<int>(masked);
        }
        return oss.str();
    }
    return "";
}

static bool ip_in_same_prefix(const std::string& a, const std::string& b, int v4_prefix_bits, int v6_prefix_bits) {
    const std::string pa = ip_prefix_of(a, v4_prefix_bits, v6_prefix_bits);
    const std::string pb = ip_prefix_of(b, v4_prefix_bits, v6_prefix_bits);
    return !pa.empty() && pa == pb;
}

static bool source_bucket_allow(const Settings& s, const std::string& ip, const std::string& ua_fp, const std::string& bucket, int per_sec) {
    const std::string key = ip_prefix_of(ip, s.session_ip_prefix_v4, s.session_ip_prefix_v6) + "|" + ua_fp + "|" + bucket;
    return cg_source_bucket_allow(key.c_str(), per_sec) != 0;
}

static std::string abuse_log_token(const std::string& value) {
    std::string out;
    out.reserve(value.size());
    for (char c : value) {
        if (std::isalnum(static_cast<unsigned char>(c)) || c == '.' || c == ':' || c == '_' || c == '-') out.push_back(c);
        else out.push_back('-');
    }
    if (out.empty()) out = "unknown";
    return out;
}

static void append_challenge_abuse_log(const Settings& s, const std::string& ip, const std::string& reason, int ban_sec) {
    if (s.challenge_abuse_log.empty()) return;
    const std::string safe_ip = abuse_log_token(ip);
    const std::string safe_reason = abuse_log_token(reason);
    std::lock_guard<std::mutex> lock(g_abuse_log_mu);
    FILE* fp = std::fopen(s.challenge_abuse_log.c_str(), "a");
    if (!fp) return;
    const std::time_t now = std::time(nullptr);
    std::tm tm_utc{};
    gmtime_r(&now, &tm_utc);
    char ts[32];
    std::strftime(ts, sizeof(ts), "%Y-%m-%d %H:%M:%S", &tm_utc);
    std::fprintf(fp, "[%s] action=ban reason=challenge-abuse ip=%s duration=%d detail=%s\n", ts, safe_ip.c_str(), ban_sec, safe_reason.c_str());
    std::fclose(fp);
}

static std::atomic<std::time_t> g_last_abuse_cleanup{0};
static constexpr std::size_t kMaxAbuseStateBytes = 4 * 1024 * 1024;

static std::string abuse_key_for(const Settings& s, const std::string& ip) {
    if (ip.find(':') != std::string::npos) {
        std::string p = ip_prefix_of(ip, 32, s.session_ip_prefix_v6);
        if (!p.empty()) return p;
    }
    return "v4:" + ip;
}

static void abuse_prune_capacity_locked(std::time_t now) {
    if (g_abuse_map.size() <= kMaxAbuseRecords) return;
    const std::size_t target = kMaxAbuseRecords * 9 / 10;
    if (target >= g_abuse_map.size()) return;
    struct Row {
        bool banned;
        std::time_t seen;
        std::string key;
    };
    std::vector<Row> rows;
    rows.reserve(g_abuse_map.size());
    for (const auto& kv : g_abuse_map) {
        rows.push_back({kv.second.banned_until > now, kv.second.last_seen, kv.first});
    }
    const std::size_t remove_count = rows.size() - target;
    std::partial_sort(rows.begin(), rows.begin() + static_cast<std::ptrdiff_t>(remove_count), rows.end(),
        [](const Row& a, const Row& b) {
            if (a.banned != b.banned) return a.banned < b.banned;
            if (a.seen != b.seen) return a.seen < b.seen;
            return a.key < b.key;
        });
    for (std::size_t i = 0; i < remove_count; ++i) g_abuse_map.erase(rows[i].key);
}

static void persist_abuse_state_locked(const Settings& s) {
    if (s.challenge_abuse_state_file.empty()) return;
    const std::time_t now = std::time(nullptr);
    const std::string tmp = s.challenge_abuse_state_file + ".tmp." + std::to_string(static_cast<long>(getpid()));
    FILE* fp = fopen(tmp.c_str(), "wb");
    if (!fp) return;
    (void)fchmod(fileno(fp), 0600);
    for (const auto& kv : g_abuse_map) {
        const AbuseRec& rec = kv.second;
        if (rec.banned_until <= now) continue;
        fprintf(fp, "%s\t%lld\t%lld\t%d\n", kv.first.c_str(),
            static_cast<long long>(rec.banned_until), static_cast<long long>(rec.last_ban), rec.ban_count);
    }
    if (fclose(fp) != 0) {
        unlink(tmp.c_str());
        return;
    }
    if (rename(tmp.c_str(), s.challenge_abuse_state_file.c_str()) != 0) unlink(tmp.c_str());
}

static void load_abuse_state(const Settings& s) {
    if (s.challenge_abuse_state_file.empty()) return;
    FILE* fp = fopen(s.challenge_abuse_state_file.c_str(), "rb");
    if (!fp) return;
    if (fseek(fp, 0, SEEK_END) != 0) { fclose(fp); return; }
    const long fsize = ftell(fp);
    if (fsize <= 0 || static_cast<unsigned long>(fsize) > kMaxAbuseStateBytes) { fclose(fp); return; }
    rewind(fp);
    std::string data(static_cast<std::size_t>(fsize), '\0');
    const std::size_t got = fread(&data[0], 1, data.size(), fp);
    fclose(fp);
    data.resize(got);
    const std::time_t now = std::time(nullptr);
    std::lock_guard<std::mutex> lock(g_abuse_mu);
    std::istringstream lines(data);
    std::string line;
    while (std::getline(lines, line)) {
        if (g_abuse_map.size() >= kMaxAbuseRecords) break;
        if (!line.empty() && line.back() == '\r') line.pop_back();
        std::istringstream row(line);
        std::string key, banned_s, last_s, count_s;
        if (!std::getline(row, key, '\t') || !std::getline(row, banned_s, '\t') ||
            !std::getline(row, last_s, '\t') || !std::getline(row, count_s, '\t')) continue;
        if (key.size() < 4 || key.size() > 200 || (key.rfind("v4:", 0) != 0 && key.rfind("v6:", 0) != 0)) continue;
        char* end = nullptr;
        const long long banned = strtoll(banned_s.c_str(), &end, 10);
        if (!end || *end != '\0' || banned <= static_cast<long long>(now)) continue;
        const long long last = strtoll(last_s.c_str(), &end, 10);
        if (!end || *end != '\0') continue;
        const long count = strtol(count_s.c_str(), &end, 10);
        if (!end || *end != '\0') continue;
        AbuseRec& rec = g_abuse_map[key];
        rec.banned_until = std::max(rec.banned_until, static_cast<std::time_t>(banned));
        rec.last_ban = std::max(rec.last_ban, static_cast<std::time_t>(std::max<long long>(0, last)));
        rec.ban_count = std::max(rec.ban_count, static_cast<int>(std::max<long>(1, std::min<long>(10, count))));
        rec.last_seen = now;
    }
    g_last_abuse_cleanup.store(now, std::memory_order_relaxed);
}

static void cleanup_abuse_map() {
    const std::time_t now = std::time(nullptr);
    const std::time_t last = g_last_abuse_cleanup.load(std::memory_order_relaxed);
    if (last != 0 && now - last < 60) return;
    std::lock_guard<std::mutex> lock(g_abuse_mu);
    const std::time_t recheck = g_last_abuse_cleanup.load(std::memory_order_relaxed);
    if (recheck != 0 && now - recheck < 60) return;
    g_last_abuse_cleanup.store(now, std::memory_order_relaxed);
    for (auto it = g_abuse_map.begin(); it != g_abuse_map.end();) {
        const std::time_t seen = it->second.last_seen > 0 ? it->second.last_seen :
            std::max(it->second.window_start, std::max(it->second.new_window_start, it->second.last_ban));
        if (it->second.banned_until <= now && now - seen > 3600) it = g_abuse_map.erase(it);
        else ++it;
    }
    abuse_prune_capacity_locked(now);
}

static int abuse_ban_remaining(const Settings& s, const std::string& ip) {
    const std::time_t now = std::time(nullptr);
    const std::string key = abuse_key_for(s, ip);
    std::lock_guard<std::mutex> lock(g_abuse_mu);
    auto it = g_abuse_map.find(key);
    if (it == g_abuse_map.end() || it->second.banned_until <= now) return 0;
    it->second.last_seen = now;
    return static_cast<int>(it->second.banned_until - now);
}

static int abuse_trigger_ban_locked(const Settings& s, AbuseRec& rec, std::time_t now) {
    rec.ban_count = std::min(rec.ban_count + 1, 10);
    long long duration = static_cast<long long>(s.challenge_abuse_ban_sec);
    for (int i = 1; i < rec.ban_count && duration < s.challenge_abuse_max_ban_sec; ++i) duration *= 2;
    if (duration > s.challenge_abuse_max_ban_sec) duration = s.challenge_abuse_max_ban_sec;
    if (duration < s.challenge_abuse_ban_sec) duration = s.challenge_abuse_ban_sec;
    rec.banned_until = now + static_cast<std::time_t>(duration);
    rec.last_ban = now;
    rec.last_seen = now;
    persist_abuse_state_locked(s);
    return static_cast<int>(duration);
}

static void abuse_decay_locked(const Settings& s, AbuseRec& rec, std::time_t now) {
    if (rec.last_ban > 0 && now - rec.last_ban > std::max<std::time_t>(3600, static_cast<std::time_t>(s.challenge_abuse_window_sec) * 4)) {
        rec.ban_count = 0;
        rec.last_ban = 0;
    }
    if (rec.window_start == 0 || now - rec.window_start > s.challenge_abuse_window_sec) {
        rec.window_start = now;
        rec.failures = 0;
    }
}

static int abuse_record_failure(const Settings& s, const std::string& ip, const std::string& reason) {
    int ban_sec = 0;
    int failures = 0;
    {
        const std::time_t now = std::time(nullptr);
        const std::string key = abuse_key_for(s, ip);
        std::lock_guard<std::mutex> lock(g_abuse_mu);
        AbuseRec& rec = g_abuse_map[key];
        rec.last_seen = now;
        abuse_decay_locked(s, rec, now);
        rec.failures++;
        failures = rec.failures;
        if (rec.failures >= s.challenge_abuse_fail_threshold && rec.banned_until <= now) {
            ban_sec = abuse_trigger_ban_locked(s, rec, now);
        }
        abuse_prune_capacity_locked(now);
    }
    if (ban_sec > 0) {
        append_challenge_abuse_log(s, ip, reason, ban_sec);
        log_event_json("challenge_abuse_ban", {
            {"ip", ip},
            {"reason", reason},
            {"ban_sec", ban_sec},
            {"failures", failures},
            {"node_id", s.node_id}
        });
    } else {
        log_event_json("challenge_abuse_failure", {
            {"ip", ip},
            {"reason", reason},
            {"failures", failures},
            {"node_id", s.node_id}
        });
    }
    return ban_sec;
}

static int abuse_note_new_issue(const Settings& s, const std::string& ip) {
    int ban_sec = 0;
    int new_count = 0;
    {
        const std::time_t now = std::time(nullptr);
        const std::string key = abuse_key_for(s, ip);
        std::lock_guard<std::mutex> lock(g_abuse_mu);
        AbuseRec& rec = g_abuse_map[key];
        rec.last_seen = now;
        abuse_decay_locked(s, rec, now);
        if (rec.new_window_start == 0 || now - rec.new_window_start >= 60) {
            rec.new_window_start = now;
            rec.new_count = 0;
        }
        rec.new_count++;
        new_count = rec.new_count;
        if (rec.new_count > s.challenge_new_limit_per_min && rec.banned_until <= now) {
            ban_sec = abuse_trigger_ban_locked(s, rec, now);
            rec.new_count = 0;
        }
        abuse_prune_capacity_locked(now);
    }
    if (ban_sec > 0) {
        append_challenge_abuse_log(s, ip, "new_churn", ban_sec);
        log_event_json("challenge_abuse_ban", {
            {"ip", ip},
            {"reason", "new_churn"},
            {"ban_sec", ban_sec},
            {"new_count", new_count},
            {"node_id", s.node_id}
        });
    }
    return ban_sec;
}

static int abuse_difficulty_bits(const Settings& s, const std::string& ip) {
    const std::time_t now = std::time(nullptr);
    const std::string key = abuse_key_for(s, ip);
    std::lock_guard<std::mutex> lock(g_abuse_mu);
    auto it = g_abuse_map.find(key);
    if (it == g_abuse_map.end()) return 0;
    const AbuseRec& rec = it->second;
    int bits = 0;
    if (rec.failures > 0 && rec.window_start > 0 && now - rec.window_start <= s.challenge_abuse_window_sec) bits++;
    if (rec.failures > 0 && rec.window_start > 0 && now - rec.window_start <= s.challenge_abuse_window_sec &&
        rec.failures * 2 >= s.challenge_abuse_fail_threshold) bits++;
    if (rec.new_window_start > 0 && now - rec.new_window_start < 60 && rec.new_count > s.challenge_new_limit_per_min / 2) bits++;
    return std::max(0, std::min(2, bits));
}

static void abuse_record_success(const Settings& s, const std::string& ip) {
    std::lock_guard<std::mutex> lock(g_abuse_mu);
    g_abuse_map.erase(abuse_key_for(s, ip));
}

static bool is_provider_range_ip(const Settings& s, const std::string& ip) {
    if (!s.provider_token_gate_enabled) return false;
    for (const auto& cidr : s.provider_token_cidrs) {
        if (host_or_cidr_matches_ip(cidr, ip)) return true;
    }
    if (provider_ip_cache_hit(s, ip)) return true;
    if (is_loopback_ip(ip)) return false;
    for (char c : ip) {
        const bool ok = std::isdigit(static_cast<unsigned char>(c)) ||
            (c >= 'a' && c <= 'f') || (c >= 'A' && c <= 'F') || c == '.' || c == ':';
        if (!ok) return false;
    }
    return false;
}

static std::string session_scope_key(const std::string& ip, const std::string& ua_fp) {
    return ip + "|" + ua_fp;
}

static bool session_has_ip(const SessionRec& sr, const std::string& ip) {
    for (const auto& known_ip : sr.ips) {
        if (known_ip == ip) return true;
    }
    return false;
}

static void session_add_ip(SessionRec& sr, const std::string& ip) {
    if (ip.empty() || session_has_ip(sr, ip)) return;
    sr.ips.push_back(ip);
    while (sr.ips.size() > 5) {
        sr.ips.erase(sr.ips.begin());
    }
}

static bool has_active_session_binding(const std::string& ip, const std::string& ua_fp) {
    std::lock_guard<std::mutex> lock(g_session_mu);
    const std::time_t now = std::time(nullptr);
    auto it = g_ip_session_map.find(session_scope_key(ip, ua_fp));
    if (it == g_ip_session_map.end()) return false;
    return !it->second.sid.empty() && it->second.exp >= now;
}

static bool has_valid_auth_token_header(const Settings& s, const HttpRequest& req, const std::string& client_ip) {
    auto internal_it = req.headers.find("x-pteroprotect-internal");
    const bool internal_marked = (internal_it != req.headers.end() && trim(internal_it->second) == "1");

    // Allow panel->wings internal daemon polling only when real client IP is localhost.
    auto ua_it = req.headers.find("user-agent");
    std::string ua = (ua_it != req.headers.end()) ? to_lower(ua_it->second) : "";
    if (internal_marked && is_loopback_ip(client_ip) && ua.find("guzzlehttp/") != std::string::npos) {
        return true;
    }

    // Accept valid panel API bearer even if x-pteroprotect-internal header is missing.
    auto it = req.headers.find("authorization");
    if (it != req.headers.end()) {
        std::string v = trim(it->second);
        std::string low = to_lower(v);
        const std::string pre = "bearer ";
        if (low.size() > pre.size() && low.compare(0, pre.size(), pre) == 0) {
            std::string tok = trim(v.substr(pre.size()));
            if (is_valid_panel_api_bearer(s, tok)) return true;
        }
    }
    auto api_key_it = req.headers.find("x-api-key");
    if (api_key_it != req.headers.end()) {
        std::string tok = trim(api_key_it->second);
        if (!tok.empty() && is_valid_panel_api_bearer(s, tok)) return true;
    }
    return false;
}

static std::string issue_token(const Settings& s, const std::string& ip, const std::string& ua_fp, const std::string& sid, const std::string& sid_fp) {
    json p;
    p["v"] = 2;
    p["ip"] = ip;
    p["ua"] = ua_fp;
    p["ua_fp"] = ua_fp;
    p["sid"] = sid;
    if (!sid_fp.empty()) p["sid_fp"] = sid_fp;
    p["iat"] = static_cast<long long>(std::time(nullptr));
    p["exp"] = static_cast<long long>(std::time(nullptr) + s.ttl);
    p["iss"] = s.node_id;
    p["kid"] = "v2";
    p["ip_prefix"] = ip_prefix_of(ip, s.session_ip_prefix_v4, s.session_ip_prefix_v6);
    p["net_prefix_v4"] = p["ip_prefix"];
    p["net_prefix_v6"] = p["ip_prefix"];
    p["risk"] = "normal";
    p["jti"] = random_token(12);
    std::string payload = p.dump();
    std::string b = base64url_encode(payload);
    std::string sig = hmac_sha256_b64url(s.secret, payload);
    return b + "." + sig;
}

static bool verify_token(const Settings& s, const std::string& token, const std::string& ip, const std::string& ua_fp, const std::string& req_sid_fp = "", std::string* reason_out = nullptr) {
    auto fail = [&](const std::string& why) -> bool {
        if (reason_out) *reason_out = why;
        return false;
    };
    std::size_t dot = token.find('.');
    if (dot == std::string::npos) return fail("token_format");
    std::string b = token.substr(0, dot);
    std::string sig = token.substr(dot + 1);
    std::string payload;
    if (!base64url_decode(b, payload)) return fail("token_decode");
    std::string expected = hmac_sha256_b64url(s.secret, payload);
    if (!secure_equals(expected, sig)) return fail("sig_invalid");
    try {
        json p = json::parse(payload);
        if (!p.is_object()) return fail("token_payload");
        long long exp = p.value("exp", 0LL);
        std::string sid = p.value("sid", std::string());
        if (exp < static_cast<long long>(std::time(nullptr))) return fail("expired");
        if (sid.empty()) return fail("sid_missing");
        const std::string token_ip = p.value("ip", std::string());
        const std::string token_ua = p.value("ua_fp", p.value("ua", std::string()));
        if (token_ip.empty() || token_ua.empty()) return fail("claims_missing");
        const bool ip_prefix_ok = ip_in_same_prefix(token_ip, ip, s.session_ip_prefix_v4, s.session_ip_prefix_v6);
        const bool ua_match = (token_ua == ua_fp);
        if (!ua_match && !ip_prefix_ok) return fail("ua_miss");
        if (!ip_prefix_ok) return fail("ip_prefix_miss");
        {
            std::lock_guard<std::mutex> lock(g_session_mu);
            const std::time_t now = std::time(nullptr);
            auto valid_entry = [&](const SessionRec& sr, const std::string& expect_ua) -> bool {
                return sr.sid == sid && sr.ua == expect_ua && sr.exp >= now;
            };
            auto valid_entry_relaxed = [&](const SessionRec& sr) -> bool {
                return sr.sid == sid && sr.exp >= now;
            };

            // Strict binding path.
            auto cur_it = g_ip_session_map.find(session_scope_key(ip, ua_fp));
            if (cur_it != g_ip_session_map.end() && valid_entry(cur_it->second, ua_fp)) {
                session_add_ip(cur_it->second, ip);
                return true;
            }
            if (!ua_match && cur_it != g_ip_session_map.end() && valid_entry_relaxed(cur_it->second)) {
                cur_it->second.ua = ua_fp;
                session_add_ip(cur_it->second, ip);
                return true;
            }

            // Mobile networks can rotate client IPs between requests. Bind the
            // clearance to sid+UA and allow up to five recent IPs for that sid.
            for (auto it = g_ip_session_map.begin(); it != g_ip_session_map.end(); ++it) {
                if (!valid_entry(it->second, ua_fp)) {
                    if (!(!ua_match && valid_entry_relaxed(it->second))) continue;
                }
                if (session_has_ip(it->second, ip) || it->second.ips.size() < 5) {
                    SessionRec migrated = it->second;
                    migrated.ua = ua_fp;
                    session_add_ip(migrated, ip);
                    g_ip_session_map[session_scope_key(ip, ua_fp)] = migrated;
                    prune_session_capacity_locked(migrated.exp);
                    return true;
                }
            }

            // The signed clearance token is the source of truth. The in-memory
            // session map is an acceleration and rotation guard, but it is lost
            // across service restarts; rejecting otherwise valid tokens creates
            // redirect loops after a successful challenge solve.
            SessionRec restored;
            restored.sid = sid;
            restored.ua = ua_fp;
            restored.ips.push_back(ip);
            restored.exp = static_cast<std::time_t>(exp);
            g_ip_session_map[session_scope_key(ip, ua_fp)] = restored;
            prune_session_capacity_locked(restored.exp);
            return true;
        }
    } catch (...) {
        return fail("token_parse");
    }
}

static void send_raw(int fd, const std::string& data) {
    const char* p = data.data();
    std::size_t left = data.size();
    while (left > 0) {
        ssize_t n = ::send(fd, p, left, 0);
        if (n <= 0) return;
        p += n;
        left -= static_cast<std::size_t>(n);
    }
}

static void send_response(int fd, int status, const std::string& status_text, const std::string& body,
                          const std::vector<std::pair<std::string, std::string>>& headers = {},
                          bool head_only = false) {
    std::ostringstream oss;
    oss << "HTTP/1.1 " << status << " " << status_text << "\r\n";
    oss << "Server: challenge_guard/1.0\r\n";
    oss << "Connection: close\r\n";
    oss << "Cache-Control: no-store\r\n";
    for (const auto& h : headers) {
        oss << h.first << ": " << h.second << "\r\n";
    }
    oss << "Content-Length: " << body.size() << "\r\n\r\n";
    if (!head_only) oss << body;
    send_raw(fd, oss.str());
}

static void send_challenge_banned(int fd, int retry_after, bool head_only) {
    retry_after = std::max(1, retry_after);
    json out;
    out["ok"] = false;
    out["error"] = "challenge_banned";
    out["retry_after"] = retry_after;
    send_response(fd, 429, "Too Many Requests", out.dump(), {
        {"Content-Type", "application/json; charset=utf-8"},
        {"Retry-After", std::to_string(retry_after)}
    }, head_only);
}

static bool read_request(int fd, HttpRequest& req) {
    std::string raw;
    raw.reserve(8192);
    char buf[2048];
    int content_len = 0;
    bool header_done = false;
    std::size_t header_end = std::string::npos;

    while (raw.size() < kMaxRequestBytes) {
        ssize_t n = recv(fd, buf, sizeof(buf), 0);
        if (n <= 0) break;
        raw.append(buf, buf + n);
        if (!header_done) {
            header_end = raw.find("\r\n\r\n");
            if (header_end != std::string::npos) {
                if (header_end > kMaxHeaderBytes) return false;
                header_done = true;
                std::string header_blob = raw.substr(0, header_end);
                std::istringstream hs(header_blob);
                std::string line;
                if (!std::getline(hs, line)) return false;
                if (!line.empty() && line.back() == '\r') line.pop_back();
                std::istringstream rl(line);
                std::string version;
                rl >> req.method >> req.target >> version;
                if (req.method.empty() || req.target.empty()) return false;
                while (std::getline(hs, line)) {
                    if (!line.empty() && line.back() == '\r') line.pop_back();
                    std::size_t c = line.find(':');
                    if (c == std::string::npos) continue;
                    std::string k = to_lower(trim(line.substr(0, c)));
                    std::string v = trim(line.substr(c + 1));
                    req.headers[k] = v;
                }
                auto it = req.headers.find("content-length");
                if (it != req.headers.end()) {
                    try { content_len = std::max(0, std::min(65536, std::stoi(it->second))); } catch (...) { content_len = 0; }
                }
                if (header_end + 4 + static_cast<std::size_t>(content_len) > kMaxRequestBytes) return false;
                if (raw.size() >= header_end + 4 + static_cast<std::size_t>(content_len)) break;
            }
            if (raw.size() > kMaxHeaderBytes && header_end == std::string::npos) return false;
        } else {
            if (raw.size() >= header_end + 4 + static_cast<std::size_t>(content_len)) break;
        }
    }

    if (!header_done || header_end == std::string::npos) return false;
    std::size_t body_off = header_end + 4;
    if (raw.size() < body_off) return false;
    if (content_len > 0 && raw.size() >= body_off) {
        req.body = raw.substr(body_off, static_cast<std::size_t>(content_len));
    }

    std::size_t q = req.target.find('?');
    if (q == std::string::npos) req.path = req.target;
    else {
        req.path = req.target.substr(0, q);
        req.query = req.target.substr(q + 1);
    }
    if (req.path.empty()) req.path = "/";
    return true;
}

static size_t turnstile_write_cb(char* ptr, size_t size, size_t nmemb, void* userdata) {
    std::string* out = static_cast<std::string*>(userdata);
    const size_t n = size * nmemb;
    if (out->size() + n > 65536) return 0;
    out->append(ptr, n);
    return n;
}

static bool verify_turnstile_token(const Settings& s, const std::string& token, const std::string& ip, const std::string& expected_hostname) {
    if (token.empty() || token.size() > 4096 || s.turnstile_secret.empty()) return false;
    static std::once_flag curl_once;
    std::call_once(curl_once, []() { curl_global_init(CURL_GLOBAL_DEFAULT); });
    CURL* curl = curl_easy_init();
    if (!curl) return false;
    std::string body;
    auto add_field = [&](const char* name, const std::string& value) {
        if (!body.empty()) body += "&";
        body += name;
        body += "=";
        char* esc = curl_easy_escape(curl, value.c_str(), static_cast<int>(value.size()));
        if (!esc) return;
        body += esc;
        curl_free(esc);
    };
    add_field("secret", s.turnstile_secret);
    add_field("response", token);
    add_field("remoteip", ip);
    std::string response;
    curl_easy_setopt(curl, CURLOPT_URL, s.turnstile_verify_url.c_str());
    curl_easy_setopt(curl, CURLOPT_POST, 1L);
    curl_easy_setopt(curl, CURLOPT_POSTFIELDS, body.c_str());
    curl_easy_setopt(curl, CURLOPT_POSTFIELDSIZE, static_cast<long>(body.size()));
    curl_easy_setopt(curl, CURLOPT_WRITEFUNCTION, turnstile_write_cb);
    curl_easy_setopt(curl, CURLOPT_WRITEDATA, &response);
    curl_easy_setopt(curl, CURLOPT_CONNECTTIMEOUT, 3L);
    curl_easy_setopt(curl, CURLOPT_TIMEOUT, 5L);
    curl_easy_setopt(curl, CURLOPT_NOSIGNAL, 1L);
    curl_easy_setopt(curl, CURLOPT_FOLLOWLOCATION, 0L);
    curl_easy_setopt(curl, CURLOPT_SSL_VERIFYPEER, 1L);
    curl_easy_setopt(curl, CURLOPT_SSL_VERIFYHOST, 2L);
    const CURLcode rc = curl_easy_perform(curl);
    long status_code = 0;
    curl_easy_getinfo(curl, CURLINFO_RESPONSE_CODE, &status_code);
    curl_easy_cleanup(curl);
    if (rc != CURLE_OK || status_code != 200) return false;
    try {
        json j = json::parse(response);
        if (!j.value("success", false)) return false;
        if (j.value("action", std::string()) != "clearance") return false;
        const std::string verified_host = hostname_only(j.value("hostname", std::string()));
        return !verified_host.empty() && !expected_hostname.empty() && verified_host == expected_hostname;
    } catch (...) {
        return false;
    }
}

static void handle_client(int fd, std::string remote_ip) {
    HttpRequest req;
    req.remote_ip = std::move(remote_ip);
    if (!read_request(fd, req)) {
        send_response(fd, 400, "Bad Request", "{\"ok\":false}");
        close(fd);
        return;
    }

    bool head_only = (req.method == "HEAD");
    if (!(req.method == "GET" || req.method == "POST" || req.method == "HEAD")) {
        send_response(fd, 405, "Method Not Allowed", "{\"ok\":false}", {{"Content-Type", "application/json"}}, head_only);
        close(fd);
        return;
    }

    Settings s = load_settings();
    std::string ip = resolve_client_ip(req);
    std::string ua = req.headers.count("user-agent") ? req.headers["user-agent"] : "";
    std::string ua_fp = sha256_hex_24(ua_binding_material(ua));
    auto record_abuse = [&](const std::string& reason) { abuse_record_failure(s, ip, reason); };

    cleanup_nonce_map();
    cleanup_session_map();
    cleanup_abuse_map();

    const bool expensive_path =
        req.path == "/check" ||
        req.path == "/check-web" ||
        req.path == "/page" ||
        req.path == "/new" ||
        req.path == "/click" ||
        req.path == "/verify-math" ||
        req.path == "/solve";
    const bool challenge_flow_path =
        req.path == "/page" ||
        req.path == "/new" ||
        req.path == "/click" ||
        req.path == "/verify-math" ||
        req.path == "/solve";
    if (challenge_flow_path) {
        const int retry_after = abuse_ban_remaining(s, ip);
        if (retry_after > 0) {
            send_challenge_banned(fd, retry_after, head_only);
            close(fd);
            return;
        }
    }
    if (expensive_path && !source_bucket_allow(s, ip, ua_fp, req.path, req.path == "/check" || req.path == "/check-web" ? 35 : 12)) {
        const bool auth_subrequest = (req.path == "/check" || req.path == "/check-web");
        log_event_json("rate_limited", {{"ip", ip}, {"path", req.path}, {"reason", auth_subrequest ? "source_bucket_auth" : "source_bucket"}});
        send_response(fd, auth_subrequest ? 401 : 429,
                      auth_subrequest ? "Unauthorized" : "Too Many Requests",
                      "{\"ok\":false,\"error\":\"rate_limited\"}",
                      {{"Content-Type", "application/json; charset=utf-8"}, {"Retry-After", "1"}}, head_only);
        close(fd);
        return;
    }

    if (req.path == "/health") {
        bool cache_present = false;
        long long cache_age_sec = -1;
        struct stat cache_stat {};
        if (!s.provider_token_cache_file.empty()) {
            if (stat(s.provider_token_cache_file.c_str(), &cache_stat) == 0 && S_ISREG(cache_stat.st_mode)) {
                cache_present = true;
                const auto now = std::chrono::system_clock::to_time_t(std::chrono::system_clock::now());
                cache_age_sec = std::max<long long>(0, static_cast<long long>(now - cache_stat.st_mtime));
            }
        }
        const bool provider_degraded = s.provider_token_gate_enabled && s.provider_token_cidrs.empty();
        const bool provider_stale = s.provider_token_gate_enabled && cache_present &&
            cache_age_sec > s.provider_token_cache_max_age_sec;
        std::size_t queued_clients = 0;
        {
            std::lock_guard<std::mutex> lock(g_client_queue_mu);
            queued_clients = g_client_queue.size();
        }
        std::string body = std::string("{\"ok\":true,\"enabled\":") + (s.enabled ? "true" : "false") +
            ",\"workers_busy\":" + std::to_string(g_active_workers.load()) +
            ",\"queued_clients\":" + std::to_string(queued_clients) +
            ",\"provider_gate\":{\"enabled\":" + (s.provider_token_gate_enabled ? "true" : "false") +
            ",\"cidr_count\":" + std::to_string(s.provider_token_cidrs.size()) +
            ",\"degraded\":" + (provider_degraded ? "true" : "false") +
            ",\"cache_present\":" + (cache_present ? "true" : "false") +
            ",\"cache_age_sec\":" + std::to_string(cache_age_sec) +
            ",\"cache_stale\":" + (provider_stale ? "true" : "false") + "}}";
        send_response(fd, 200, "OK", body, {{"Content-Type", "application/json; charset=utf-8"}}, head_only);
        close(fd);
        return;
    }

    if (req.path == "/check") {
        if (!s.enabled) {
            send_response(fd, 204, "No Content", "", {}, head_only);
            close(fd);
            return;
        }
        if (has_valid_auth_token_header(s, req, ip)) {
            log_event_json("token_validated", {{"ok", true}, {"ip", ip}, {"node_id", s.node_id}, {"path", "check-api-key"}});
            send_response(fd, 204, "No Content", "", {}, head_only);
            close(fd);
            return;
        }
        std::string cookie = req.headers.count("cookie") ? req.headers["cookie"] : "";
        std::string tok = read_cookie(cookie, s.cookie_name);
        std::string req_sid_fp = session_cookie_fingerprint(s, read_cookie(cookie, s.session_cookie_name));
        std::string verify_reason;
        if (!tok.empty() && verify_token(s, tok, ip, ua_fp, req_sid_fp, &verify_reason)) {
            log_event_json("token_validated", {{"ok", true}, {"ip", ip}, {"node_id", s.node_id}});
            send_response(fd, 204, "No Content", "", {}, head_only);
        } else {
            AttackRule matched_rule;
            if (runtime_attack_rule_matches(s, req, ua, &matched_rule)) {
                log_event_json("runtime_attack_rule_challenge", {
                    {"ip", ip},
                    {"path", normalize_attack_rule_path(original_request_path(req))},
                    {"confidence", matched_rule.confidence},
                    {"impact", matched_rule.impact},
                    {"reason", matched_rule.reason},
                    {"node_id", s.node_id}
                });
            }
            log_event_json("session_mismatch", {{"ip", ip}, {"reason", verify_reason.empty() ? "no_cookie_or_invalid" : verify_reason}, {"node_id", s.node_id}});
            send_response(fd, 401, "Unauthorized", "", {}, head_only);
        }
        close(fd);
        return;
    }

    if (req.path == "/check-web") {
        if (!s.enabled) {
            send_response(fd, 204, "No Content", "", {}, head_only);
            close(fd);
            return;
        }
        if (has_valid_auth_token_header(s, req, ip)) {
            log_event_json("token_validated", {{"ok", true}, {"ip", ip}, {"node_id", s.node_id}, {"path", "check-web-api-key"}});
            send_response(fd, 204, "No Content", "", {}, head_only);
            close(fd);
            return;
        }
        std::string cookie = req.headers.count("cookie") ? req.headers["cookie"] : "";
        std::string tok = read_cookie(cookie, s.cookie_name);
        std::string req_sid_fp = session_cookie_fingerprint(s, read_cookie(cookie, s.session_cookie_name));
        std::string tok_fp = tok.empty() ? "" : sha256_hex_24(tok);
        std::string decision_key = web_decision_cache_key(s, req, ip, ua_fp, req_sid_fp, tok_fp);
        std::string verify_reason;
        if (web_decision_cache_hit(decision_key)) {
            log_event_json("web_decision_cache_hit", {{"ip", ip}, {"node_id", s.node_id}, {"path_class", web_decision_path_class(req)}});
            send_response(fd, 204, "No Content", "", {}, head_only);
        } else if (!tok.empty() && verify_token(s, tok, ip, ua_fp, req_sid_fp, &verify_reason)) {
            web_decision_cache_store(decision_key, 5);
            log_event_json("token_validated", {{"ok", true}, {"ip", ip}, {"node_id", s.node_id}, {"path", "check-web"}, {"cache", "store"}});
            send_response(fd, 204, "No Content", "", {}, head_only);
        } else {
            AttackRule matched_rule;
            if (runtime_attack_rule_matches(s, req, ua, &matched_rule)) {
                log_event_json("runtime_attack_rule_challenge", {
                    {"ip", ip},
                    {"path", normalize_attack_rule_path(original_request_path(req))},
                    {"confidence", matched_rule.confidence},
                    {"impact", matched_rule.impact},
                    {"reason", matched_rule.reason},
                    {"node_id", s.node_id},
                    {"path_kind", "check-web"}
                });
                send_response(fd, 401, "Unauthorized", "", {}, head_only);
                close(fd);
                return;
            }
            if (has_active_session_binding(ip, ua_fp)) {
                web_decision_cache_store(decision_key, 3);
                log_event_json("token_validated", {{"ok", true}, {"ip", ip}, {"node_id", s.node_id}, {"path", "check-web-session"}, {"cache", "store"}});
                send_response(fd, 204, "No Content", "", {}, head_only);
            } else {
                log_event_json("session_mismatch", {{"ip", ip}, {"reason", verify_reason.empty() ? "no_cookie_or_invalid" : verify_reason}, {"node_id", s.node_id}, {"path", "check-web"}});
                send_response(fd, 401, "Unauthorized", "", {}, head_only);
            }
        }
        close(fd);
        return;
    }

    if (req.path == "/check-token") {
        if (!s.enabled) {
            send_response(fd, 204, "No Content", "", {}, head_only);
            close(fd);
            return;
        }
        const bool token_ok = has_valid_auth_token_header(s, req, ip);
        if (token_ok) {
            send_response(fd, 204, "No Content", "", {}, head_only);
        } else {
            send_response(fd, 401, "Unauthorized", "", {}, head_only);
        }
        close(fd);
        return;
    }

    if (req.path == "/check-provider-api") {
        if (!s.enabled) {
            send_response(fd, 204, "No Content", "", {}, head_only);
            close(fd);
            return;
        }
        if (!is_provider_range_ip(s, ip)) {
            send_response(fd, 204, "No Content", "", {}, head_only);
            close(fd);
            return;
        }
        const bool token_ok = has_valid_auth_token_header(s, req, ip);
        if (token_ok) {
            send_response(fd, 204, "No Content", "", {}, head_only);
        } else {
            log_event_json("provider_api_token_required", {
                {"ip", ip},
                {"node_id", s.node_id},
                {"path", "check-provider-api"}
            });
            send_response(fd, 401, "Unauthorized", "", {}, head_only);
        }
        close(fd);
        return;
    }

    if (req.path == "/new" && (req.method == "GET" || req.method == "HEAD")) {
        if (!s.enabled) {
            send_response(fd, 200, "OK", "{\"ok\":true,\"disabled\":true}", {{"Content-Type", "application/json; charset=utf-8"}}, head_only);
            close(fd);
            return;
        }
        if (!ua_declared_browser(ua)) {
            record_abuse("ua_invalid");
            send_response(fd, 401, "Unauthorized", "{\"ok\":false,\"error\":\"ua_invalid\"}", {{"Content-Type", "application/json; charset=utf-8"}}, head_only);
            close(fd);
            return;
        }
        const int new_ban = abuse_note_new_issue(s, ip);
        if (new_ban > 0) {
            send_challenge_banned(fd, new_ban, head_only);
            close(fd);
            return;
        }
        if (!s.turnstile_site_key.empty() && !s.turnstile_secret.empty()) {
            std::string nonce = random_nonce();
            NonceRec rec;
            rec.ip = ip;
            rec.ua = ua_fp;
            rec.turnstile_only = true;
            rec.issued_at = std::time(nullptr);
            rec.exp = rec.issued_at + 3600;
            {
                std::lock_guard<std::mutex> lock(g_nonce_mu);
                g_nonce_map[nonce] = rec;
                prune_nonce_capacity_locked(rec.exp);
            }
            json out;
            out["ok"] = true;
            out["nonce"] = nonce;
            out["provider"] = "turnstile";
            out["site_key"] = s.turnstile_site_key;
            log_event_json("challenge_issued", {{"ip", ip}, {"node_id", s.node_id}, {"challenge_type", 0}, {"provider", "turnstile"}, {"nonce", nonce}});
            send_response(fd, 200, "OK", out.dump(), {{"Content-Type", "application/json; charset=utf-8"}}, head_only);
            close(fd);
            return;
        }

        std::map<std::string, std::string> nq = parse_query(req.query);
        const int challenge_type = resolve_challenge_type(s, nq);
        int hinted_hc = 0;
        double hinted_dm = 0.0;
        bool hinted_mobile = false;
        {
            auto it = nq.find("hc");
            if (it != nq.end()) {
                try { hinted_hc = std::stoi(trim(it->second)); } catch (...) { hinted_hc = 0; }
            }
            it = nq.find("dm");
            if (it != nq.end()) {
                try { hinted_dm = std::stod(trim(it->second)); } catch (...) { hinted_dm = 0.0; }
            }
            it = nq.find("m");
            if (it != nq.end()) {
                const std::string mv = to_lower(trim(it->second));
                hinted_mobile = (mv == "1" || mv == "true" || mv == "yes" || mv == "y");
            }
        }
        hinted_hc = std::max(0, std::min(64, hinted_hc));
        if (hinted_dm < 0.0) hinted_dm = 0.0;
        if (hinted_dm > 64.0) hinted_dm = 64.0;
        const bool ua_mobile = ua_mobile_like(ua);
        if (hinted_mobile && !ua_mobile) hinted_mobile = false;
        if (!hinted_mobile && ua_mobile) hinted_mobile = true;
        const bool suspicious_low_power_hint = (!ua_mobile) &&
            ((hinted_hc > 0 && hinted_hc <= 2) || (hinted_dm > 0.0 && hinted_dm <= 2.0));

        // Client-supplied hints are attacker-controlled. They may only raise the
        // server-side difficulty floor; they must never lower it.
        const int min_pow_bits = s.strict_mode ? s.pow_bits : std::max(8, s.pow_bits - 2);
        int adaptive_pow_bits = s.pow_bits;
        if (hinted_hc >= 12) adaptive_pow_bits += 1;
        if (suspicious_low_power_hint) adaptive_pow_bits += 1;
        adaptive_pow_bits += abuse_difficulty_bits(s, ip);
        adaptive_pow_bits = std::max(min_pow_bits, std::min(24, adaptive_pow_bits));

        int wait_min_ms = s.challenge_wait_min_ms;
        int wait_max_ms = s.challenge_wait_max_ms;
        if (hinted_hc > 0) {
            if (hinted_hc <= 2) {
                wait_min_ms = std::max(1000, wait_min_ms - 500);
                wait_max_ms = std::max(wait_min_ms + 500, wait_max_ms - 1000);
            } else if (hinted_hc <= 4) {
                wait_min_ms = std::max(1200, wait_min_ms - 300);
                wait_max_ms = std::max(wait_min_ms + 500, wait_max_ms - 700);
            } else if (hinted_hc >= 12) {
                wait_min_ms += 500;
                wait_max_ms += 1000;
            }
        }
        if (hinted_mobile) {
            wait_min_ms = std::max(800, wait_min_ms - 500);
            wait_max_ms = std::max(wait_min_ms + 500, wait_max_ms - 1000);
        }
        int adaptive_pow_mem_mb = 16;
        if (hinted_dm > 0.0) {
            adaptive_pow_mem_mb = static_cast<int>(std::round(hinted_dm * 1024.0 * 0.04));
        }
        if (hinted_mobile) adaptive_pow_mem_mb = std::min(adaptive_pow_mem_mb, 16);
        else adaptive_pow_mem_mb = std::min(adaptive_pow_mem_mb, 48);
        if (hinted_hc > 0 && hinted_hc <= 2) adaptive_pow_mem_mb = std::min(adaptive_pow_mem_mb, 16);
        if (suspicious_low_power_hint) adaptive_pow_mem_mb = std::max(adaptive_pow_mem_mb, 16);
        if (s.strict_mode) adaptive_pow_mem_mb = std::max(adaptive_pow_mem_mb, hinted_mobile ? 8 : 16);
        adaptive_pow_mem_mb = std::max(8, adaptive_pow_mem_mb);
        int adaptive_pow_cpu_level = 4;
        if (hinted_hc > 0) {
            if (hinted_hc <= 2) adaptive_pow_cpu_level = 2;
            else if (hinted_hc <= 4) adaptive_pow_cpu_level = 3;
            else if (hinted_hc <= 6) adaptive_pow_cpu_level = 4;
            else if (hinted_hc <= 10) adaptive_pow_cpu_level = 5;
            else adaptive_pow_cpu_level = 6;
        }
        if (hinted_mobile) adaptive_pow_cpu_level = std::max(1, adaptive_pow_cpu_level - 2);
        if (suspicious_low_power_hint) adaptive_pow_cpu_level = std::max(adaptive_pow_cpu_level, 3);
        if (s.strict_mode) adaptive_pow_cpu_level = std::max(adaptive_pow_cpu_level, hinted_mobile ? 2 : 3);
        adaptive_pow_cpu_level = std::max(1, std::min(8, adaptive_pow_cpu_level));
        apply_challenge_profile_tuning(
            challenge_type,
            adaptive_pow_bits,
            wait_min_ms,
            wait_max_ms,
            adaptive_pow_mem_mb,
            adaptive_pow_cpu_level
        );

        std::random_device rd;
        std::mt19937 gen(rd());
        std::uniform_int_distribution<int> wait_human_ms(wait_min_ms, wait_max_ms);
        const int challenge_mode = challenge_mode_for_type(challenge_type);
        const Phase1ChallengeSpec spec = build_phase1_challenge(gen, challenge_mode, challenge_type);
        std::string nonce = random_nonce();
        NonceRec rec;
        std::vector<int> pattern_nodes = generate_pattern_nodes(gen);
        {
            std::lock_guard<std::mutex> lock(g_nonce_mu);
            rec.ans = spec.answer;
            rec.ip = ip;
            rec.ua = ua_fp;
            rec.answer_key = "ans_" + random_token(6);
            rec.click_key = "clk_" + random_token(6);
            rec.behavior_key = "beh_" + random_token(6);
            rec.connection_key = "conn_" + random_token(6);
            rec.pattern_key = "pat_" + random_token(6);
            rec.pow_salt = "pow_" + random_token(12);
            rec.challenge_mode = challenge_mode;
            rec.voice_mode = spec.voice_enabled;
            rec.answer_numeric = spec.answer_numeric;
            rec.pow_bits = adaptive_pow_bits;
            rec.pattern_seq = join_ints_dash(pattern_nodes);
            rec.min_connection_ms = wait_human_ms(gen);
            rec.issued_at = std::time(nullptr);
            // Keep nonce valid longer to reduce false invalidation on mobile/slow interaction.
            rec.exp = std::time(nullptr) + 3600;
            g_nonce_map[nonce] = rec;
            prune_nonce_capacity_locked(rec.exp);
        }

        json out;
        out["ok"] = true;
        out["nonce"] = nonce;
        out["question"] = spec.question;
        out["answer_key"] = rec.answer_key;
        out["click_key"] = rec.click_key;
        out["behavior_key"] = rec.behavior_key;
        out["connection_key"] = rec.connection_key;
        out["pattern_key"] = rec.pattern_key;
        out["pow_salt"] = rec.pow_salt;
        out["pow_bits"] = rec.pow_bits;
        out["pow_mem_mb"] = adaptive_pow_mem_mb;
        out["pow_cpu_level"] = adaptive_pow_cpu_level;
        out["connection_delay_ms"] = rec.min_connection_ms;
        out["challenge_type"] = challenge_type;
        out["challenge_profile"] = challenge_type_name(challenge_type);
        out["challenge_mode"] = challenge_mode_name(challenge_type);
        out["phase1_numeric"] = rec.answer_numeric;
        out["phase1_voice_enabled"] = rec.voice_mode;
        out["phase1_label"] = spec.label;
        out["phase1_hint"] = spec.hint;
        out["phase1_input_placeholder"] = spec.input_placeholder;
        out["completion_id"] = "cmp_" + random_token(10);
        log_event_json("challenge_issued", {{"ip", ip}, {"node_id", s.node_id}, {"challenge_type", challenge_type}, {"nonce", nonce}});
        send_response(fd, 200, "OK", out.dump(), {{"Content-Type", "application/json; charset=utf-8"}}, head_only);
        close(fd);
        return;
    }

    if (req.path == "/verify-math" && req.method == "POST") {
        if (!s.enabled) {
            send_response(fd, 200, "OK", "{\"ok\":true}", {{"Content-Type", "application/json; charset=utf-8"}}, head_only);
            close(fd);
            return;
        }
        json in = json::object();
        std::string nonce;
        try {
            in = json::parse(req.body);
            nonce = trim(in.value("nonce", std::string()));
        } catch (...) {
            send_response(fd, 400, "Bad Request", "{\"ok\":false,\"error\":\"invalid_json\"}", {{"Content-Type", "application/json; charset=utf-8"}}, head_only);
            close(fd);
            return;
        }
        if (nonce.empty()) {
            record_abuse("nonce_invalid");
            send_response(fd, 401, "Unauthorized", "{\"ok\":false,\"error\":\"nonce_invalid\"}", {{"Content-Type", "application/json; charset=utf-8"}}, head_only);
            close(fd);
            return;
        }

        NonceRec rec;
        bool found = false;
        {
            std::lock_guard<std::mutex> lock(g_nonce_mu);
            auto it = g_nonce_map.find(nonce);
            if (it != g_nonce_map.end()) {
                rec = it->second;
                found = true;
            }
        }
        if (!found || rec.exp < std::time(nullptr)) {
            record_abuse("nonce_invalid");
            send_response(fd, 401, "Unauthorized", "{\"ok\":false,\"error\":\"nonce_invalid\"}", {{"Content-Type", "application/json; charset=utf-8"}}, head_only);
            close(fd);
            return;
        }
        if (rec.ua != ua_fp) {
            if (!rec.click_verified) {
                record_abuse("fingerprint_mismatch");
                send_response(fd, 401, "Unauthorized", "{\"ok\":false,\"error\":\"nonce_invalid\"}", {{"Content-Type", "application/json; charset=utf-8"}}, head_only);
                close(fd);
                return;
            }
            std::lock_guard<std::mutex> lock(g_nonce_mu);
            auto it = g_nonce_map.find(nonce);
            if (it != g_nonce_map.end()) {
                it->second.ua = ua_fp;
                rec.ua = ua_fp;
            }
        }
        if (rec.ip != ip) {
            // Mobile/CDN paths can shift IP during the challenge window.
            if (!rec.click_verified) {
                record_abuse("fingerprint_mismatch");
                send_response(fd, 401, "Unauthorized", "{\"ok\":false,\"error\":\"nonce_invalid\"}", {{"Content-Type", "application/json; charset=utf-8"}}, head_only);
                close(fd);
                return;
            }
            if (!ip_geo_similar(rec.ip, ip)) {
                record_abuse("fingerprint_mismatch");
                send_response(fd, 401, "Unauthorized", "{\"ok\":false,\"error\":\"nonce_invalid\"}", {{"Content-Type", "application/json; charset=utf-8"}}, head_only);
                close(fd);
                return;
            }
            std::lock_guard<std::mutex> lock(g_nonce_mu);
            auto it = g_nonce_map.find(nonce);
            if (it != g_nonce_map.end() && it->second.ua == ua_fp) {
                it->second.ip = ip;
                rec.ip = ip;
            }
        }
        if (rec.answer_key.empty() || !in.contains(rec.answer_key)) {
            record_abuse("answer_key_invalid");
            send_response(fd, 401, "Unauthorized", "{\"ok\":false,\"error\":\"answer_key_invalid\"}", {{"Content-Type", "application/json; charset=utf-8"}}, head_only);
            close(fd);
            return;
        }

        std::string answer;
        if (in[rec.answer_key].is_string()) answer = trim(in[rec.answer_key].get<std::string>());
        else if (in[rec.answer_key].is_number_integer()) answer = std::to_string(in[rec.answer_key].get<long long>());
        else if (in[rec.answer_key].is_number_float()) answer = std::to_string(static_cast<long long>(in[rec.answer_key].get<double>()));
        answer = normalize_expected_answer(answer, rec.answer_numeric, rec.voice_mode);
        const std::string expected_answer = normalize_expected_answer(rec.ans, rec.answer_numeric, rec.voice_mode);
        if (answer != expected_answer) {
            int attempts_left = 0;
            bool exceeded = false;
            std::lock_guard<std::mutex> lock(g_nonce_mu);
            auto it = g_nonce_map.find(nonce);
            if (it != g_nonce_map.end()) {
                it->second.math_fail_count++;
                attempts_left = std::max(0, kMathMaxAttempts - it->second.math_fail_count);
                if (it->second.math_fail_count >= kMathMaxAttempts) {
                    exceeded = true;
                    g_nonce_map.erase(it);
                }
            }
            if (exceeded) record_abuse("math_attempts_exceeded");
            else record_abuse("answer_wrong");
            if (exceeded) {
                json out = json::object();
                out["ok"] = false;
                out["error"] = "math_attempts_exceeded";
                out["attempts_left"] = 0;
                send_response(fd, 401, "Unauthorized", out.dump(), {{"Content-Type", "application/json; charset=utf-8"}}, head_only);
            } else {
                json out = json::object();
                out["ok"] = false;
                out["error"] = "answer_wrong";
                out["attempts_left"] = attempts_left;
                send_response(fd, 401, "Unauthorized", out.dump(), {{"Content-Type", "application/json; charset=utf-8"}}, head_only);
            }
            close(fd);
            return;
        }

        std::vector<int> expected_nodes = split_ints_dash(rec.pattern_seq);
        {
            std::lock_guard<std::mutex> lock(g_nonce_mu);
            auto it = g_nonce_map.find(nonce);
            if (it != g_nonce_map.end()) it->second.math_verified = true;
        }
        json out;
        out["ok"] = true;
        out["pattern_points"] = expected_nodes;
        out["pattern_hint"] = pattern_hint_text(expected_nodes);
        send_response(fd, 200, "OK", out.dump(), {{"Content-Type", "application/json; charset=utf-8"}}, head_only);
        close(fd);
        return;
    }

    if (req.path == "/click" && req.method == "POST") {
        if (!s.enabled) {
            send_response(fd, 200, "OK", "{\"ok\":true}", {{"Content-Type", "application/json; charset=utf-8"}}, head_only);
            close(fd);
            return;
        }
        json in = json::object();
        std::string nonce;
        std::string click_value;
        try {
            in = json::parse(req.body);
            nonce = trim(in.value("nonce", std::string()));
            click_value = trim(in.value("click", std::string()));
        } catch (...) {
            send_response(fd, 400, "Bad Request", "{\"ok\":false,\"error\":\"invalid_json\"}", {{"Content-Type", "application/json; charset=utf-8"}}, head_only);
            close(fd);
            return;
        }
        if (nonce.empty() || click_value.empty()) {
            record_abuse("click_invalid");
            send_response(fd, 401, "Unauthorized", "{\"ok\":false,\"error\":\"click_invalid\"}", {{"Content-Type", "application/json; charset=utf-8"}}, head_only);
            close(fd);
            return;
        }
        const int click_rate_limit_per_sec = ua_mobile_like(ua) ? 30 : 10;
        bool ok = false;
        bool rate_limited = false;
        {
            std::lock_guard<std::mutex> lock(g_nonce_mu);
            auto it = g_nonce_map.find(nonce);
            if (it != g_nonce_map.end() &&
                it->second.exp >= std::time(nullptr) &&
                it->second.ua == ua_fp &&
                !it->second.click_key.empty() &&
                click_value == it->second.click_key) {
                // Once verified, ignore repeated taps so accidental spam cannot invalidate the nonce.
                if (it->second.click_verified) {
                    ok = true;
                } else {
                    const std::time_t now_sec = std::time(nullptr);
                    if (it->second.click_bucket_sec != now_sec) {
                        it->second.click_bucket_sec = now_sec;
                        it->second.click_bucket_count = 0;
                    }
                    it->second.click_bucket_count++;
                    if (it->second.click_bucket_count > click_rate_limit_per_sec) {
                        // Soft rate-limit: keep nonce alive and let user retry next second.
                        rate_limited = true;
                    } else {
                        // Mobile/CDN paths can temporarily shift edge IP between requests.
                        // Keep nonce bound to current IP once the click handshake is valid.
                        it->second.ip = ip;
                        it->second.click_verified = true;
                        ok = true;
                    }
                }
            }
        }
        if (rate_limited) {
            record_abuse("click_rate_limited");
            send_response(fd, 429, "Too Many Requests", "{\"ok\":false,\"error\":\"click_rate_limited\"}", {{"Content-Type", "application/json; charset=utf-8"}}, head_only);
            close(fd);
            return;
        }
        if (!ok) {
            record_abuse("click_invalid");
            send_response(fd, 401, "Unauthorized", "{\"ok\":false,\"error\":\"click_invalid\"}", {{"Content-Type", "application/json; charset=utf-8"}}, head_only);
            close(fd);
            return;
        }
        send_response(fd, 200, "OK", "{\"ok\":true}", {{"Content-Type", "application/json; charset=utf-8"}}, head_only);
        close(fd);
        return;
    }

    if (req.path == "/page" && (req.method == "GET" || req.method == "HEAD") &&
        !s.turnstile_site_key.empty() && !s.turnstile_secret.empty()) {
        if (!s.enabled) {
            send_response(fd, 204, "No Content", "", {{"Cache-Control", "no-store"}}, head_only);
            close(fd);
            return;
        }
        std::map<std::string, std::string> q = parse_query(req.query);
        std::string rd_raw = q.count("rd") ? q["rd"] : "/";
        std::string rd;
        if (!safe_redirect_path(rd_raw, rd)) rd = "/";
        const std::string rd_js = js_single_quote_literal(rd);
        const std::string theme_vars = challenge_theme_css_vars(s, 1);
        std::string html =
            "<!doctype html><html lang='en'><head><meta charset='utf-8'>"
            "<meta name='viewport' content='width=device-width,initial-scale=1'>"
            "<meta name='color-scheme' content='dark'>"
            "<title>Danex / Clearance</title><style>"
            ":root{" + theme_vars + "}"
            "*{box-sizing:border-box}html,body{height:100%}"
            "body{margin:0;min-height:100dvh;display:grid;place-items:center;padding:24px;background:var(--bg);color:var(--text);font-family:'IBM Plex Sans',ui-sans-serif,system-ui,-apple-system,'Segoe UI',sans-serif;-webkit-font-smoothing:antialiased}"
            ".card{width:min(460px,100%);border:1px solid var(--line);border-radius:var(--radius);background:var(--card);overflow:hidden}"
            ".head{display:flex;align-items:center;gap:12px;padding:16px 20px;border-bottom:1px solid var(--line)}"
            ".mark{display:grid;place-items:center;width:28px;height:28px;flex:0 0 28px;border:1px solid var(--line);border-radius:6px}.mark:before{content:'';width:8px;height:8px;border-radius:2px;background:var(--acc)}"
            ".brand{display:flex;flex-direction:column;gap:2px;min-width:0}"
            ".eyebrow{display:block;font-size:12px;line-height:16px;color:var(--dim)}.title{display:block;font-size:15px;line-height:20px;font-weight:500}"
            ".body{padding:24px}"
            "h1{margin:0 0 8px;font-size:20px;font-weight:500;line-height:1.3}.sub{margin:0 0 24px;font-size:14px;line-height:1.6;color:var(--muted)}"
            "#ts{display:flex;min-height:65px}"
            "#msg{min-height:20px;margin:16px 0 0;font:12px/1.6 ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;color:var(--muted)}"
            "</style></head><body><main class='card'>"
            "<header class='head'><span class='mark' aria-hidden='true'></span><span class='brand'><span class='eyebrow'>Danex / Access control</span><span class='title'>Clearance</span></span></header>"
            "<section class='body'><h1>Verify you are human</h1><p class='sub'>Complete the quick check to continue.</p>"
            "<div id='ts'></div><p id='msg' role='status'>Loading check...</p></section></main>"
            "<script>const RD='" + rd_js + "';let widget=null,nonce='',busy=false;"
            "function msg(t){document.getElementById('msg').textContent=t}"
            "async function pass(token){if(busy||!nonce)return;busy=true;msg('Verifying...');"
            "try{const r=await fetch('/__pteroprotect/challenge/solve',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({nonce:nonce,turnstile_token:token,rd:RD})});"
            "const j=await r.json();if(j.ok){location.replace(RD);return;}"
            "msg('Verification failed. Please try again.');if(widget!==null&&window.turnstile)window.turnstile.reset(widget);}"
            "catch(e){msg('Verification failed. Please try again.');if(widget!==null&&window.turnstile)window.turnstile.reset(widget);}busy=false;}"
            "async function boot(){try{const r=await fetch('/__pteroprotect/challenge/new',{cache:'no-store'});"
            "const j=await r.json();if(!j.ok||!j.nonce||!j.site_key)throw new Error('unavailable');"
            "nonce=j.nonce;msg('');widget=window.turnstile.render('#ts',{sitekey:j.site_key,action:'clearance',theme:'dark',callback:pass,'error-callback':function(){msg('Check failed. Reload and try again.')}});}"
            "catch(e){msg('Could not start the human check. Reload and try again.');}}"
            "window.onTurnstileLoad=boot;</script>"
            "<script src='https://challenges.cloudflare.com/turnstile/v0/api.js?render=explicit&onload=onTurnstileLoad' async defer onerror=\"document.getElementById('msg').textContent='Could not load the CAPTCHA. Check your connection and reload.'\"></script>"
            "</body></html>";
        send_response(fd, 200, "OK", html, {{"Content-Type", "text/html; charset=utf-8"}}, head_only);
        close(fd);
        return;
    }

    if (req.path == "/page" && (req.method == "GET" || req.method == "HEAD")) {
        std::map<std::string, std::string> q = parse_query(req.query);
        std::string rd_raw = q.count("rd") ? q["rd"] : "/";
        std::string rd;
        if (!safe_redirect_path(rd_raw, rd)) rd = "/";
        std::string rd_js = js_single_quote_literal(rd);
        if (!s.enabled) {
            send_response(fd, 204, "No Content", "", {{"Cache-Control", "no-store"}}, head_only);
            close(fd);
            return;
        }
        const int challenge_type = resolve_challenge_type(s, q);
        const std::string challenge_profile = challenge_type_name(challenge_type);
        const std::string challenge_theme_vars = challenge_theme_css_vars(s, challenge_type);
        std::string html =
            "<!doctype html><html lang='en'><head><meta charset='utf-8'>"
            "<meta name='viewport' content='width=device-width,initial-scale=1'>"
            "<meta name='color-scheme' content='dark'>"
            "<title>Danex / Clearance</title>"
            "<style>"
            ":root{" + challenge_theme_vars + "}"
            "*{box-sizing:border-box}html,body{height:100%}"
            "body{margin:0;min-height:100dvh;display:grid;place-items:center;padding:24px;background:var(--bg);color:var(--text);font-family:'IBM Plex Sans',ui-sans-serif,system-ui,-apple-system,'Segoe UI',sans-serif;-webkit-font-smoothing:antialiased}"
            ".shell{width:min(1000px,calc(100vw - 48px))}"
            ".card{display:flex;flex-direction:column;max-height:calc(100dvh - 48px);overflow:hidden;border:1px solid var(--line);border-radius:var(--radius);background:var(--card)}"
            ".head{display:flex;align-items:center;gap:12px;padding:16px 20px;border-bottom:1px solid var(--line)}"
            ".mark{display:grid;place-items:center;width:28px;height:28px;flex:0 0 28px;border:1px solid var(--line);border-radius:6px}.mark:before{content:'';width:8px;height:8px;border-radius:2px;background:var(--acc)}"
            ".brand{display:flex;flex-direction:column;gap:2px;min-width:0}"
            ".eyebrow{font-size:12px;line-height:16px;color:var(--dim)}"
            ".title{font-size:15px;line-height:20px;font-weight:500;color:var(--text)}"
            ".meta{display:flex;gap:8px;margin-left:auto;flex-wrap:wrap;justify-content:flex-end}"
            ".chip{display:inline-flex;align-items:center;height:24px;padding:0 8px;border:1px solid var(--line);border-radius:6px;font:500 11px/1 ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;font-variant-numeric:tabular-nums;color:var(--muted);white-space:nowrap}"
            ".body{min-height:0;flex:1 1 auto;overflow:auto;padding:24px;overscroll-behavior:contain;-webkit-overflow-scrolling:touch;scrollbar-width:thin;scrollbar-color:var(--line-strong) transparent}"
            ".grid{display:grid;grid-template-columns:168px minmax(0,1fr);gap:24px;min-height:0}"
            ".rail{display:flex;flex-direction:column;min-width:0}"
            ".rail-label{display:block;margin-bottom:8px;font-size:12px;line-height:16px;color:var(--dim)}"
            ".tabs{display:flex;flex-direction:column;gap:4px;position:sticky;top:0}"
            ".tab{display:flex;align-items:baseline;gap:8px;padding:8px 10px;border:1px solid transparent;border-radius:6px;color:var(--muted)}"
            ".tab b{font:500 11px/1 ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;font-variant-numeric:tabular-nums;color:var(--dim)}"
            ".tab span{font-size:12px}"
            ".tab.on{color:var(--text);border-color:var(--line);background:rgba(242,238,230,.05)}"
            ".tab.on b{color:var(--text)}"
            ".rail-note{margin:16px 0 0;padding:16px 0 0;border-top:1px solid var(--line);font-size:12px;line-height:1.6;color:var(--dim)}"
            ".body::-webkit-scrollbar{width:8px}.body::-webkit-scrollbar-track{background:transparent}.body::-webkit-scrollbar-thumb{background:rgba(242,238,230,.16);border:2px solid transparent;border-radius:99px;background-clip:padding-box}.body{scrollbar-width:thin;scrollbar-color:rgba(242,238,230,.18) transparent}"
            ".monitor{min-width:0;overflow:hidden;border:1px solid var(--line);border-radius:8px;background:var(--bg2)}"
            ".monitor-top{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));border-bottom:1px solid var(--line)}"
            ".monitor-top span{min-width:0;padding:12px 16px;font-size:12px;line-height:16px;color:var(--dim)}"
            ".monitor-top span+span{border-left:1px solid var(--line)}"
            ".monitor-top b{display:block;margin-top:4px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;font:500 12px/1.4 ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;font-variant-numeric:tabular-nums;color:var(--text)}"
            "#ctimer{color:var(--acc)}"
            ".pane{display:none;padding:24px}.pane.on{display:block}"
            ".connbox{position:relative;display:flex;flex-direction:column;justify-content:center;min-height:280px;overflow:hidden;padding:24px 24px 80px;border:1px solid var(--line);border-radius:8px}"
            ".scan{display:none}"
            ".q{position:relative;margin:0 0 8px;font-size:13px;line-height:1.6;color:var(--muted)}"
            ".timer{position:relative;margin:16px 0 8px;font:500 clamp(36px,6vw,52px)/1 ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;letter-spacing:-.02em;color:var(--text);font-variant-numeric:tabular-nums}"
            ".human-wrap{position:absolute;left:24px;bottom:20px;z-index:3}"
            "#human_btn{min-width:176px;height:40px;padding:0 16px;border:1px solid var(--acc);border-radius:8px;background:var(--acc);color:var(--acc-ink);font:500 13px/1 'IBM Plex Sans',ui-sans-serif,system-ui,sans-serif;box-shadow:none}"
            "#human_btn:hover{background:#f7f3ec;border-color:#f7f3ec}"
            "#human_btn:disabled:hover{background:transparent;border-color:var(--line)}"
            "#human_btn:disabled{opacity:1;cursor:not-allowed;background:transparent;color:var(--dim);border-color:var(--line)}"
            "button{display:inline-flex;align-items:center;justify-content:center;min-height:40px;padding:0 16px;border:1px solid var(--acc);border-radius:8px;background:var(--acc);color:var(--acc-ink);font:500 13px/1 'IBM Plex Sans',ui-sans-serif,system-ui,sans-serif;cursor:pointer;transition:background-color .16s cubic-bezier(.22,1,.36,1),border-color .16s cubic-bezier(.22,1,.36,1),color .16s cubic-bezier(.22,1,.36,1),opacity .16s cubic-bezier(.22,1,.36,1)}"
            "button:hover{background:#f7f3ec;border-color:#f7f3ec}"
            "button:disabled{opacity:.45;cursor:not-allowed}"
            "button:disabled:hover{background:var(--acc);border-color:var(--acc)}"
            "button.secondary{border-color:var(--line);background:transparent;color:var(--text)}"
            "button.secondary:hover{background:rgba(242,238,230,.06);border-color:var(--line-strong)}"
            "button.secondary:disabled:hover{background:transparent;border-color:var(--line)}"
            "button:focus-visible,input:focus-visible,canvas:focus-visible{outline:2px solid var(--acc);outline-offset:2px}"
            "input{min-width:0;height:40px;padding:0 12px;border:1px solid var(--line);border-radius:8px;background:rgba(242,238,230,.03);color:var(--text);font:13px/1 ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;outline:none;transition:border-color .16s cubic-bezier(.22,1,.36,1)}"
            "input::placeholder{color:var(--dim)}input:focus{border-color:var(--acc)}"
            ".phase-ind{display:inline-flex;align-items:center;gap:6px;margin:0 0 8px;font-size:12px;line-height:16px;color:var(--dim)}"
            ".phase-ind:before{content:'';width:5px;height:5px;border-radius:50%;background:var(--acc)}"
            ".phase-ind.p1,.phase-ind.p2{color:var(--text)}"
            ".qa{position:relative;margin:0 0 16px;padding:12px 16px;border:1px solid var(--line);border-radius:8px;background:rgba(242,238,230,.03);font:13px/1.65 ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;color:var(--text);white-space:pre-wrap;word-break:break-word}"
            ".pat{display:none;margin:0 0 16px;padding:12px;border:1px solid var(--line);border-radius:8px}"
            ".pat canvas{display:block;width:100%;max-width:320px;aspect-ratio:1/1;margin:0 auto;border:1px solid var(--line);border-radius:8px;background:var(--bg);touch-action:none;cursor:pointer}"
            ".row{display:flex;align-items:stretch;gap:8px;margin-top:12px}.row input{flex:1}"
            ".command-bar{display:grid;grid-template-columns:minmax(0,1fr) auto;gap:8px}"
            ".hint{margin:16px 0 0;padding-top:16px;border-top:1px solid var(--line);font-size:12px;line-height:1.6;color:var(--dim)}"
            ".status,.err{min-height:36px;margin:16px 0 0;padding:12px 16px;border:1px solid var(--line);border-radius:8px;background:rgba(242,238,230,.03);font:12px/1.6 ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;word-break:break-word}"
            ".status{color:var(--muted)}.status:empty{display:none}"
            ".err{display:none;color:var(--err);border-color:rgba(224,138,122,.32)}"
            "@media(max-width:760px){body{padding:16px}.shell{width:calc(100vw - 32px)}.card{max-height:calc(100dvh - 32px)}.body{padding:16px}.grid{grid-template-columns:1fr;gap:16px}.rail{display:block}.rail-label,.rail-note{display:none}.tabs{flex-direction:row;gap:4px;position:static}.tab{flex:1;justify-content:center;padding:10px 8px}.monitor-top{grid-template-columns:1fr 1fr}.monitor-top span:nth-child(3){grid-column:1/-1;border-left:0;border-top:1px solid var(--line)}.pane{padding:16px}.connbox{min-height:260px;padding:16px 16px 76px}.human-wrap{left:16px;bottom:16px}.timer{font-size:38px}}"
            "@media(max-width:520px){body{padding:8px}.shell{width:calc(100vw - 16px)}.card{max-height:calc(100dvh - 16px)}.head{padding:12px 16px}.meta .chip:last-child{display:none}.body{padding:12px}.monitor-top{grid-template-columns:1fr}.monitor-top span+span{border-left:0;border-top:1px solid var(--line)}.row{flex-direction:column}button,input{min-height:44px}button{width:100%}.command-bar{grid-template-columns:1fr}#human_btn{width:auto;min-width:176px}.timer{font-size:34px}}"
            "</style></head><body><div class='shell'><div class='card'>"
            "<header class='head'><span class='mark' aria-hidden='true'></span><span class='brand'><span class='eyebrow'>Danex / Access control</span><span class='title'>Clearance</span></span><span class='meta'><span class='chip'>Type #" + std::to_string(challenge_type) + "</span></span></header>"
            "<div class='body'><div class='grid'><aside class='rail'><span class='rail-label'>Sequence</span><div class='tabs'><div class='tab on' id='tab_conn'><b>01</b><span>Handshake</span></div><div class='tab' id='tab_chal'><b>02</b><span>Verify</span></div></div><p class='rail-note'>Session bound to IP and user agent. Clearance expires automatically.</p></aside>"
            "<section class='monitor'><div class='monitor-top'><span>Session<b id='ctimer'>WAIT</b></span><span>Mode<b>Adaptive</b></span><span>Clearance<b>30 min</b></span></div>"
            "<div class='pane on' id='pane_conn'><div class='connbox' id='connbox'><span class='scan' aria-hidden='true'></span><p class='q'>Connection integrity check.</p><div class='timer' aria-hidden='true'>SYNC</div><p class='q'>Open the manual challenge when the handshake completes.</p><div class='human-wrap' id='human_wrap'><button id='human_btn' type='button' disabled>Preparing challenge...</button></div></div></div>"
            "<div class='pane' id='pane_chal'><div class='phase-ind p1' id='phase_ind'>Phase 01</div><p class='q' id='phaseq'>Step 1 - complete the challenge.</p><p class='q' id='phint'></p><p class='qa' id='q'>Loading challenge...</p><div class='pat' id='phase1_widget' style='display:block'></div><div class='pat' id='patbox'><canvas id='pc' width='280' height='280'></canvas></div><div class='row command-bar' id='ainput_wrap'><input id='a' placeholder='Enter answer'/><button id='mic_btn' type='button' class='secondary' style='display:none;min-width:120px;'>Use Mic</button></div><div class='row'><button id='b'>Continue</button><button id='rb' type='button' class='secondary'>Restart (3)</button></div><p class='hint'>Use a normal pointer and keyboard. Automated input fails validation.</p></div>"
            "<div class='status' id='s' role='status' aria-live='polite'></div><div class='err' id='e' role='alert'></div>"
            "</section></div></div></div></div>"
            "<script>const CHALLENGE_TYPE=" + std::to_string(challenge_type) + ";let nonce=\"\",ak=\"\",hk=\"\",bk=\"\",ck=\"\",pk=\"\",powSalt=\"\",powHash=\"\";let powBits=14,powMemMb=48,powCpuLevel=4,powCounter=-1,powReady=false;let phase=1;let pseq=[];let clicked=[];let pTrace=[];let pStart=0;let pDir=0;let pActive=false;let ppx=null,ppy=null,pvdx=0,pvdy=0;let started=Date.now();let unlockAt=0;let waitTimer=null;let humanMoveTimer=null;let humanReady=false;let enteredChallenge=false;let clickVerified=false;let hardOpened=false;let uiLocked=false;let pm=0,pd=0,pdc=0,tm=0,sc=0,kc=0,px=null,py=null,pvx=0,pvy=0;let lastBX=-1,lastBY=-1;let humanPauseUntil=0;let phase2Hint='';let phase1Label='Step 1: complete the challenge.';let phase1Hint='';let phase1Placeholder='Enter answer';let phase1Mode='variant_1';let phase1Numeric=true;let phase1VoiceEnabled=false;let phase1ConceptPassed=false;let phase1ConceptType=0;let voiceListening=false;let restartsLeft=3;let clickSamples=[];let clickResetBusy=false;let clickLastMark=0;let hardPenaltyUntil=0;let pendingHumanClick=false;let powTaskActive=false,pendingFinalSubmit=false,powLoopStop=false,challengeSolved=false;let patternPulse=0;const HARD_PENALTY_MS=9*60*60*1000;const CLICK_LIMIT_PER_SEC=(((navigator&&navigator.maxTouchPoints)||0)>=1||/android|iphone|ipad|ipod|mobile/i.test(String((navigator&&navigator.userAgent)||'')))?30:10;"
            "const elQ=document.getElementById('q'),elA=document.getElementById('a'),elB=document.getElementById('b'),elRB=document.getElementById('rb'),elS=document.getElementById('s'),elE=document.getElementById('e'),elCT=document.getElementById('ctimer'),elHB=document.getElementById('human_btn'),elCW=document.getElementById('connbox'),elHW=document.getElementById('human_wrap'),elPC=document.getElementById('pane_conn'),elPH=document.getElementById('pane_chal'),elTC=document.getElementById('tab_conn'),elTH=document.getElementById('tab_chal'),elPI=document.getElementById('phase_ind'),elPQ=document.getElementById('phaseq'),elPHint=document.getElementById('phint'),elPat=document.getElementById('patbox'),elW=document.getElementById('phase1_widget'),elInputWrap=document.getElementById('ainput_wrap'),elMic=document.getElementById('mic_btn'),pc=document.getElementById('pc'),ctx=pc.getContext('2d');"
            "function normAns(v){let s=String(v||'').trim();if(!s)return s;s=s.replace(/[−–—﹣－]/g,'-').replace(/[＋]/g,'+');const sign=(s[0]==='+'||s[0]==='-')?s[0]:'';if(sign)s=s.slice(1);s=s.replace(/[\\s,._'\\u00A0\\u202F]/g,'');return sign+s;}"
            "function phase1Value(v){const raw=String(v||'').trim();return phase1Numeric?normAns(raw):raw;}"
            "const SpeechRec=window.SpeechRecognition||window.webkitSpeechRecognition||null;"
            "function configureVoiceUI(){if(!elMic)return;const isVoice=!!phase1VoiceEnabled;if(!isVoice){elMic.style.display='none';elMic.disabled=true;return;}elMic.style.display='';if(!SpeechRec){elMic.disabled=true;elMic.textContent='Mic N/A';if(elPHint){elPHint.textContent=(phase1Hint?phase1Hint+' ':'')+'Mic not supported in this browser, type manually.';}return;}elMic.disabled=false;elMic.textContent=voiceListening?'Listening...':'Use Mic';}"
            "async function captureVoiceInput(){if(!SpeechRec||voiceListening||!elMic)return;voiceListening=true;configureVoiceUI();try{const rec=new SpeechRec();rec.lang='en-US';rec.interimResults=false;rec.maxAlternatives=1;await new Promise((resolve,reject)=>{let done=false;rec.onresult=(ev)=>{try{const tx=String((((ev||{}).results||[])[0]||[])[0]?.transcript||'').trim();if(elA&&tx)elA.value=tx;done=true;resolve();}catch(_e){reject(new Error('voice_parse_failed'));}};rec.onerror=()=>{if(!done)reject(new Error('voice_failed'));};rec.onend=()=>{if(!done)resolve();};rec.start();setTimeout(()=>{try{rec.stop();}catch(_e){}},6500);});if(elS){elS.textContent='Voice input captured.';}}catch(_e){if(elE){elE.textContent='Voice input failed, type manually.';}}voiceListening=false;configureVoiceUI();}"
            "function setupPhase1Concept(){if(!elW){phase1ConceptPassed=true;return;}if(CHALLENGE_TYPE===1||phase1VoiceEnabled){elW.innerHTML='';elW.style.display='none';phase1ConceptPassed=true;return;}elW.style.display='block';phase1ConceptType=((CHALLENGE_TYPE-2)%64+64)%64;const fam=Math.floor(phase1ConceptType/8),v=phase1ConceptType%8;phase1ConceptPassed=false;const done=()=>{if(phase1ConceptPassed)return;phase1ConceptPassed=true;if(elS)elS.textContent='Concept check passed.';if(elW){elW.setAttribute('data-locked','1');elW.querySelectorAll('button,input,select,textarea').forEach(n=>{try{n.disabled=true;}catch(_e){}});elW.querySelectorAll('[draggable=\"true\"],[data-e],[data-n],[data-b],[data-m],[data-s]').forEach(n=>{n.style.pointerEvents='none';});}};if(elW)elW.removeAttribute('data-locked');if(fam===0){const target=((17*phase1ConceptType+11)%97)+2;const tol=1+(v%3);elW.innerHTML='<div style=\"margin-bottom:6px\">Precision slider: set to '+String(target)+' (±'+String(tol)+').</div><input id=\"w_slider\" type=\"range\" min=\"0\" max=\"100\" value=\"0\" style=\"width:100%\"><div id=\"w_sv\">0</div>';const sl=document.getElementById('w_slider');const sv=document.getElementById('w_sv');if(sl&&sv){sl.oninput=()=>{const x=Number(sl.value||0);sv.textContent=String(x);if(Math.abs(x-target)<=tol)done();};}return;}if(fam===1){const count=3+(v>=4?1:0);elW.innerHTML='<div style=\"margin-bottom:6px\">Drag to order tiles 1..'+String(count)+'.</div><div id=\"w_slots\" style=\"display:flex;gap:6px;flex-wrap:wrap;margin-bottom:6px\">'+Array.from({length:count},(_,i)=>'<div data-s=\"'+String(i+1)+'\" style=\"flex:1;border:1px dashed rgba(240,238,232,.34);min-height:34px;padding:6px;min-width:64px\"></div>').join('')+'</div><div id=\"w_tiles\" style=\"display:flex;gap:6px;flex-wrap:wrap\">'+Array.from({length:count},(_,i)=>'<div draggable=\"true\" data-v=\"'+String(i+1)+'\" style=\"padding:6px 10px;border:1px solid rgba(240,238,232,.34);cursor:grab\">'+String(i+1)+'</div>').join('')+'</div>';const tiles=Array.from(elW.querySelectorAll('[draggable=\"true\"]'));for(let i=tiles.length-1;i>0;i--){const j=(phase1ConceptType+i*5)%tiles.length;const p=tiles[i].parentNode;if(p&&tiles[j])p.insertBefore(tiles[j],tiles[i]);}let drag=null;elW.querySelectorAll('[draggable=\"true\"]').forEach(t=>t.addEventListener('dragstart',()=>{drag=t;}));elW.querySelectorAll('[data-s]').forEach(s=>{s.addEventListener('dragover',e=>e.preventDefault());s.addEventListener('drop',e=>{e.preventDefault();if(!drag)return;s.innerHTML='';s.appendChild(drag);const ok=Array.from(elW.querySelectorAll('[data-s]')).every(x=>{const c=x.querySelector('[data-v]');return c&&String(c.getAttribute('data-v'))===String(x.getAttribute('data-s'));});if(ok)done();});});return;}if(fam===2){const len=3+(v%3);let seq=[];for(let i=0;i<len;i++)seq.push(((phase1ConceptType*3+i*2)%7)+1);let pos=0;elW.innerHTML='<div style=\"margin-bottom:6px\">Tap sequence: '+seq.join('-')+'</div><div style=\"display:flex;gap:6px;flex-wrap:wrap\">'+[1,2,3,4,5,6,7].map(n=>'<button type=\"button\" class=\"secondary\" data-n=\"'+n+'\" style=\"min-width:44px\">'+n+'</button>').join('')+'</div>';elW.querySelectorAll('[data-n]').forEach(b=>{b.addEventListener('click',()=>{const n=Number(b.getAttribute('data-n'));if(n===seq[pos]){pos++;if(pos>=seq.length)done();}else{pos=0;}});});return;}if(fam===3){const packs=[['🍎','🍏','🍋','🍇'],['⚽','🏀','🏐','🎾'],['🚗','🚕','🚌','🚓'],['⭐','🌙','☀️','☁️']];const arr=packs[v%packs.length];const target=arr[(phase1ConceptType+v)%arr.length];const need=2+(v%3);let hit=0;elW.innerHTML='<div style=\"margin-bottom:6px\">Click '+String(need)+'x symbol '+target+'</div><div style=\"display:flex;gap:6px;font-size:24px;flex-wrap:wrap\">'+Array.from({length:9},(_,i)=>{const e=(i%4===0)?target:arr[(i+phase1ConceptType)%arr.length];return '<span data-e=\"'+e+'\" style=\"cursor:pointer;padding:2px 6px;border:1px solid rgba(240,238,232,.32)\">'+e+'</span>';}).join('')+'</div>';elW.querySelectorAll('[data-e]').forEach(x=>{x.addEventListener('click',()=>{if(x.getAttribute('data-e')===target){x.style.opacity='0.35';x.style.pointerEvents='none';hit++;if(hit>=need)done();}});});return;}if(fam===4){const hold=900+v*300;let t0=0,ok=false;elW.innerHTML='<div style=\"margin-bottom:6px\">Hold for exactly '+String((hold/1000).toFixed(1))+' seconds.</div><button id=\"w_hold\" type=\"button\" class=\"secondary\" style=\"min-width:160px\">Hold</button><div id=\"w_hs\" style=\"margin-top:6px\">0%</div>';const hb=document.getElementById('w_hold');const hs=document.getElementById('w_hs');const start=()=>{t0=Date.now();ok=false;};const stop=()=>{if(!t0)return;const dt=Date.now()-t0;t0=0;if(dt>=hold&&dt<hold+700){ok=true;done();}if(hs)hs.textContent=ok?'OK':'Retry';};const tick=()=>{if(!t0||!hs||ok)return;const p=Math.max(0,Math.min(100,Math.floor(((Date.now()-t0)/hold)*100)));hs.textContent=String(p)+'%';if(p>=100)hs.textContent='Release now';};if(hb){hb.addEventListener('mousedown',start);hb.addEventListener('touchstart',start,{passive:true});hb.addEventListener('mouseup',stop);hb.addEventListener('mouseleave',stop);hb.addEventListener('touchend',stop);setInterval(tick,80);}return;}if(fam===5){const bits=4+(v>=4?1:0);const max=(1<<bits)-1;const target=((phase1ConceptType*37)+v*11)%Math.max(2,max);let val=0;const bstr=(n)=>n.toString(2).padStart(bits,'0');const bvals=Array.from({length:bits},(_,i)=>(1<<(bits-1-i)));elW.innerHTML='<div style=\"margin-bottom:6px\">Set bits to '+bstr(target)+'</div><div id=\"w_bits\" style=\"display:flex;gap:6px;flex-wrap:wrap\">'+bvals.map(b=>'<button type=\"button\" class=\"secondary\" data-b=\"'+b+'\" style=\"min-width:42px\">0</button>').join('')+'</div><div id=\"w_bv\" style=\"margin-top:6px\">'+bstr(0)+'</div>';const bv=document.getElementById('w_bv');elW.querySelectorAll('[data-b]').forEach(b=>{b.addEventListener('click',()=>{const bit=Number(b.getAttribute('data-b')||0);val=(val^bit);b.textContent=((val&bit)!==0)?'1':'0';if(bv)bv.textContent=bstr(val);if(val===target)done();});});return;}if(fam===6){const gx=((phase1ConceptType+v)%4)+1,gy=((phase1ConceptType*2+v)%4)+1;let x=0,y=0,steps=0;const blocks=[[1,1],[3,1],[1,3],[3,3],[2,1],[2,3],[1,2],[3,2]].slice(0,2+(v%3));const isBlock=(ix,iy)=>blocks.some(b=>b[0]===ix&&b[1]===iy);elW.innerHTML='<div style=\"margin-bottom:6px\">Grid route: reach G('+gx+','+gy+') and avoid red blocks.</div><div id=\"w_grid\" style=\"display:grid;grid-template-columns:repeat(5,28px);gap:4px;margin-bottom:8px\"></div><div style=\"display:flex;gap:6px;flex-wrap:wrap\"><button type=\"button\" class=\"secondary\" data-m=\"U\">Up</button><button type=\"button\" class=\"secondary\" data-m=\"L\">Left</button><button type=\"button\" class=\"secondary\" data-m=\"D\">Down</button><button type=\"button\" class=\"secondary\" data-m=\"R\">Right</button></div>';const g=document.getElementById('w_grid');const paint=()=>{if(!g)return;g.innerHTML='';for(let iy=0;iy<5;iy++){for(let ix=0;ix<5;ix++){const c=document.createElement('div');c.style.width='28px';c.style.height='28px';c.style.border='1px solid rgba(240,238,232,.32)';c.style.display='flex';c.style.alignItems='center';c.style.justifyContent='center';if(isBlock(ix,iy)){c.style.background='#241a1a';c.textContent='■';}if(ix===gx&&iy===gy)c.style.outline='1px solid #f2f0ea';if(ix===x&&iy===y){c.style.background='#f2f0ea';c.style.color='#0a0a0b';c.textContent='●';}g.appendChild(c);}}};const mv=(m)=>{let nx=x,ny=y;if(m==='U'&&y>0)ny--;if(m==='D'&&y<4)ny++;if(m==='L'&&x>0)nx--;if(m==='R'&&x<4)nx++;if(isBlock(nx,ny))return;x=nx;y=ny;steps++;paint();if(x===gx&&y===gy&&steps>=4)done();};paint();elW.querySelectorAll('[data-m]').forEach(b=>b.addEventListener('click',()=>mv(String(b.getAttribute('data-m')||''))));return;}const set=v%2===0?['A','B','C','D']:['K','L','M','N'];const pair=3+(v%2);let vals=[];for(let i=0;i<pair;i++){vals.push(set[i]);vals.push(set[i]);}for(let i=vals.length-1;i>0;i--){const j=(phase1ConceptType+i*7)%vals.length;const t=vals[i];vals[i]=vals[j];vals[j]=t;}let open=[],locked=0;elW.innerHTML='<div style=\"margin-bottom:6px\">Memory pairs: reveal '+String(pair)+' pairs.</div><div id=\"w_mem\" style=\"display:grid;grid-template-columns:repeat(4,52px);gap:6px\">'+vals.map((_,i)=>'<button type=\"button\" class=\"secondary\" data-i=\"'+i+'\" style=\"height:42px\">?</button>').join('')+'</div>';const btns=Array.from(elW.querySelectorAll('[data-i]'));const show=(idx,on)=>{const b=btns[idx];if(!b)return;b.textContent=on?vals[idx]:'?';};btns.forEach(b=>b.addEventListener('click',()=>{const i=Number(b.getAttribute('data-i'));if(open.includes(i)||b.disabled)return;show(i,true);open.push(i);if(open.length<2)return;const a=open[0],c=open[1];if(vals[a]===vals[c]){btns[a].disabled=true;btns[c].disabled=true;locked++;open=[];if(locked>=pair)done();}else{setTimeout(()=>{show(a,false);show(c,false);open=[];},420);}}));}"
            "setupPhase1Concept=(()=>{const h32=s=>{let h=2166136261>>>0;for(let i=0;i<s.length;i++){h^=s.charCodeAt(i);h=Math.imul(h,16777619);}return h>>>0;};const rng=s=>{let a=(s>>>0)||1;return()=>{a=(a+0x6D2B79F5)>>>0;let t=a;t=Math.imul(t^(t>>>15),t|1);t^=t+Math.imul(t^(t>>>7),t|61);return((t^(t>>>14))>>>0)/4294967296;};};const ri=(r,min,max)=>min+Math.floor(r()*(max-min+1));const sh=(arr,r)=>{for(let i=arr.length-1;i>0;i--){const j=Math.floor(r()*(i+1));const t=arr[i];arr[i]=arr[j];arr[j]=t;}return arr;};return function(){if(!elW){phase1ConceptPassed=true;return;}if(CHALLENGE_TYPE===1||phase1VoiceEnabled){elW.innerHTML='';elW.style.display='none';phase1ConceptPassed=true;return;}elW.style.display='block';if(elW)elW.removeAttribute('data-locked');phase1ConceptPassed=false;phase1ConceptType=((CHALLENGE_TYPE-2)%64+64)%64;const fam=phase1ConceptType%8;const lvl=Math.floor(phase1ConceptType/8);const seed=h32(String(nonce||'')+'|'+String(CHALLENGE_TYPE)+'|'+String((Date.now()/977)|0));const r=rng(seed^Math.imul(lvl+1,2654435761));const done=()=>{if(phase1ConceptPassed)return;phase1ConceptPassed=true;if(elS)elS.textContent='Concept check passed.';elW.setAttribute('data-locked','1');elW.querySelectorAll('button,input,select,textarea').forEach(n=>{try{n.disabled=true;}catch(_e){}});elW.querySelectorAll('[data-lock]').forEach(n=>{n.style.pointerEvents='none';});};if(fam===0){const target=ri(r,14,96),tol=ri(r,1,3);elW.innerHTML='<div style=\"margin-bottom:7px\">Set slider to <b>'+String(target)+'</b> (tolerance ±'+String(tol)+').</div><input id=\"w_slider\" type=\"range\" min=\"0\" max=\"100\" value=\"0\" style=\"width:100%\"><div id=\"w_sv\" style=\"margin-top:6px\">0</div>';const sl=document.getElementById('w_slider'),sv=document.getElementById('w_sv');if(sl&&sv){sl.oninput=()=>{const x=Number(sl.value||0);sv.textContent=String(x);if(Math.abs(x-target)<=tol)done();};}return;}if(fam===1){const count=lvl>=4?5:4;const seq=Array.from({length:count},(_,i)=>i+1);const btns=sh(seq.slice(),r);let pos=0;elW.innerHTML='<div style=\"margin-bottom:7px\">Click numbers in order from 1 to '+String(count)+'.</div><div id=\"w_tap\" style=\"display:flex;gap:8px;flex-wrap:wrap\">'+btns.map(n=>'<button type=\"button\" class=\"secondary\" data-lock=\"1\" data-n=\"'+String(n)+'\" style=\"min-width:56px\">'+String(n)+'</button>').join('')+'</div><div id=\"w_prog\" style=\"margin-top:6px\">Progress: 0/'+String(count)+'</div>';const pg=document.getElementById('w_prog');elW.querySelectorAll('[data-n]').forEach(b=>b.addEventListener('click',()=>{const n=Number(b.getAttribute('data-n')||0);if(n===seq[pos]){pos++;b.disabled=true;if(pg)pg.textContent='Progress: '+String(pos)+'/'+String(count);if(pos>=count)done();}else{pos=0;elW.querySelectorAll('[data-n]').forEach(x=>{x.disabled=false;});if(pg)pg.textContent='Wrong order, start again at 1.';}}));return;}if(fam===2){const pal=['Red','Blue','Green','Yellow','Purple','Orange'];const len=ri(r,3,5);const seq=[];for(let i=0;i<len;i++)seq.push(pal[ri(r,0,pal.length-1)]);let i=0;elW.innerHTML='<div style=\"margin-bottom:7px\">Repeat this color sequence:</div><div style=\"display:flex;gap:6px;flex-wrap:wrap;margin-bottom:8px\">'+seq.map(c=>'<span style=\"padding:4px 8px;border:1px solid rgba(240,238,232,.32);border-radius:8px\">'+c+'</span>').join('')+'</div><div style=\"display:flex;gap:8px;flex-wrap:wrap\">'+pal.map(c=>'<button type=\"button\" class=\"secondary\" data-lock=\"1\" data-c=\"'+c+'\">'+c+'</button>').join('')+'</div><div id=\"w_seq_state\" style=\"margin-top:6px\">Step 1/'+String(len)+'</div>';const st=document.getElementById('w_seq_state');elW.querySelectorAll('[data-c]').forEach(b=>b.addEventListener('click',()=>{const c=String(b.getAttribute('data-c')||'');if(c===seq[i]){i++;if(st)st.textContent='Step '+String(Math.min(i+1,len))+'/'+String(len);if(i>=len)done();}else{i=0;if(st)st.textContent='Wrong, start again.';}}));return;}if(fam===3){const packs=[['🍎','🍋','🍇','🍉'],['⚽','🏀','🎾','🏐'],['🚗','🚕','🚌','🚓'],['⭐','🌙','☀️','☁️']];const bag=packs[ri(r,0,packs.length-1)],target=bag[ri(r,0,bag.length-1)],need=ri(r,3,5);let hit=0;const cells=[];for(let k=0;k<12;k++)cells.push((r()<0.34)?target:bag[ri(r,0,bag.length-1)]);elW.innerHTML='<div style=\"margin-bottom:7px\">Click symbol '+target+' exactly '+String(need)+' times.</div><div style=\"display:grid;grid-template-columns:repeat(6,minmax(38px,1fr));gap:6px\">'+cells.map(e=>'<button type=\"button\" class=\"secondary\" data-lock=\"1\" data-e=\"'+e+'\" style=\"font-size:20px;padding:6px\">'+e+'</button>').join('')+'</div><div id=\"w_hit\" style=\"margin-top:6px\">0/'+String(need)+'</div>';const hs=document.getElementById('w_hit');elW.querySelectorAll('[data-e]').forEach(x=>x.addEventListener('click',()=>{if(x.disabled)return;if(String(x.getAttribute('data-e'))===target){hit++;x.disabled=true;x.style.opacity='0.55';if(hs)hs.textContent=String(hit)+'/'+String(need);if(hit>=need)done();}else{x.style.opacity='0.35';setTimeout(()=>{x.style.opacity='1';},120);}}));return;}if(fam===4){const holdMs=ri(r,900,2200);let t0=0,raf=0;elW.innerHTML='<div style=\"margin-bottom:7px\">Hold the button for '+String((holdMs/1000).toFixed(1))+' seconds, then release.</div><button id=\"w_hold\" type=\"button\" class=\"secondary\" data-lock=\"1\" style=\"min-width:180px\">Hold</button><div id=\"w_hold_state\" style=\"margin-top:6px\">0%</div>';const hb=document.getElementById('w_hold'),hs=document.getElementById('w_hold_state');const tick=()=>{if(!t0||!hs)return;const p=Math.max(0,Math.min(100,Math.floor(((Date.now()-t0)/holdMs)*100)));hs.textContent=String(p)+'%';raf=requestAnimationFrame(tick);};const begin=()=>{if(t0)return;t0=Date.now();tick();};const end=()=>{if(!t0)return;const dt=Date.now()-t0;t0=0;if(raf){cancelAnimationFrame(raf);raf=0;}if(dt>=holdMs&&dt<holdMs+850){if(hs)hs.textContent='OK';done();}else if(hs){hs.textContent='Not quite, try again.';}};if(hb){hb.addEventListener('mousedown',begin);hb.addEventListener('touchstart',begin,{passive:true});hb.addEventListener('mouseup',end);hb.addEventListener('mouseleave',end);hb.addEventListener('touchend',end);}return;}if(fam===5){const bits=lvl>=4?5:4;const max=(1<<bits)-1;const target=ri(r,1,max);let val=0;const bstr=n=>n.toString(2).padStart(bits,'0');const bvals=Array.from({length:bits},(_,i)=>(1<<(bits-1-i)));elW.innerHTML='<div style=\"margin-bottom:7px\">Set bits to '+bstr(target)+'.</div><div style=\"display:flex;gap:7px;flex-wrap:wrap\">'+bvals.map(b=>'<button type=\"button\" class=\"secondary\" data-lock=\"1\" data-b=\"'+String(b)+'\" style=\"min-width:46px\">0</button>').join('')+'</div><div id=\"w_bv\" style=\"margin-top:6px\">'+bstr(0)+'</div>';const bv=document.getElementById('w_bv');elW.querySelectorAll('[data-b]').forEach(b=>b.addEventListener('click',()=>{const bit=Number(b.getAttribute('data-b')||0);val=(val^bit);b.textContent=((val&bit)!==0)?'1':'0';if(bv)bv.textContent=bstr(val);if(val===target)done();}));return;}if(fam===6){const size=5;const gx=ri(r,2,4),gy=ri(r,2,4);let x=0,y=0,steps=0;const blocks=[];for(let iy=0;iy<size;iy++){for(let ix=0;ix<size;ix++){if((ix===0&&iy===0)||(ix===gx&&iy===gy))continue;if(r()<0.2)blocks.push([ix,iy]);}}const blockSet=new Set(blocks.map(b=>String(b[0])+','+String(b[1])));const isBlock=(ix,iy)=>blockSet.has(String(ix)+','+String(iy));const canReach=()=>{const q=[[0,0]],seen=new Set(['0,0']);while(q.length){const p=q.shift();if(!p)break;const cx=p[0],cy=p[1];if(cx===gx&&cy===gy)return true;[[1,0],[-1,0],[0,1],[0,-1]].forEach(d=>{const nx=cx+d[0],ny=cy+d[1],k=String(nx)+','+String(ny);if(nx<0||ny<0||nx>=size||ny>=size||isBlock(nx,ny)||seen.has(k))return;seen.add(k);q.push([nx,ny]);});}return false;};if(!canReach()){blockSet.clear();}elW.innerHTML='<div style=\"margin-bottom:7px\">Move the marker to G('+String(gx)+','+String(gy)+').</div><div id=\"w_grid\" style=\"display:grid;grid-template-columns:repeat(5,30px);gap:4px;margin-bottom:8px\"></div><div style=\"display:flex;gap:6px;flex-wrap:wrap\"><button type=\"button\" class=\"secondary\" data-lock=\"1\" data-m=\"U\">Up</button><button type=\"button\" class=\"secondary\" data-lock=\"1\" data-m=\"L\">Left</button><button type=\"button\" class=\"secondary\" data-lock=\"1\" data-m=\"D\">Down</button><button type=\"button\" class=\"secondary\" data-lock=\"1\" data-m=\"R\">Right</button></div>';const g=document.getElementById('w_grid');const paint=()=>{if(!g)return;g.innerHTML='';for(let iy=0;iy<size;iy++){for(let ix=0;ix<size;ix++){const c=document.createElement('div');c.style.width='30px';c.style.height='30px';c.style.border='1px solid rgba(240,238,232,.32)';c.style.display='flex';c.style.alignItems='center';c.style.justifyContent='center';if(isBlock(ix,iy)){c.style.background='#241a1a';c.textContent='■';}if(ix===gx&&iy===gy){c.style.outline='1px solid #f2f0ea';if(!isBlock(ix,iy))c.textContent='G';}if(ix===x&&iy===y){c.style.background='#f2f0ea';c.style.color='#0a0a0b';c.textContent='●';}g.appendChild(c);}}};const mv=m=>{let nx=x,ny=y;if(m==='U'&&y>0)ny--;if(m==='D'&&y<size-1)ny++;if(m==='L'&&x>0)nx--;if(m==='R'&&x<size-1)nx++;if(isBlock(nx,ny))return;x=nx;y=ny;steps++;paint();if(x===gx&&y===gy&&steps>=3)done();};paint();elW.querySelectorAll('[data-m]').forEach(b=>b.addEventListener('click',()=>mv(String(b.getAttribute('data-m')||''))));return;}const symbols=['A','B','C','D','E','F','G','H'];const pair=lvl>=4?4:3;const chosen=sh(symbols.slice(),r).slice(0,pair);let vals=[];chosen.forEach(s=>{vals.push(s);vals.push(s);});sh(vals,r);let open=[];let lock=0;elW.innerHTML='<div style=\"margin-bottom:7px\">Memory pairs: find '+String(pair)+' pairs.</div><div id=\"w_mem\" style=\"display:grid;grid-template-columns:repeat(auto-fit,minmax(58px,1fr));gap:7px\">'+vals.map((_,i)=>'<button type=\"button\" class=\"secondary\" data-lock=\"1\" data-i=\"'+String(i)+'\" style=\"height:44px\">?</button>').join('')+'</div>';const btns=Array.from(elW.querySelectorAll('[data-i]'));const show=(idx,on)=>{const b=btns[idx];if(!b)return;b.textContent=on?vals[idx]:'?';};btns.forEach(b=>b.addEventListener('click',()=>{const i=Number(b.getAttribute('data-i')||-1);if(i<0||open.includes(i)||b.disabled)return;show(i,true);open.push(i);if(open.length<2)return;const a=open[0],c=open[1];if(vals[a]===vals[c]){btns[a].disabled=true;btns[c].disabled=true;lock++;open=[];if(lock>=pair)done();}else{setTimeout(()=>{show(a,false);show(c,false);open=[];},420);}}));};})();"
            "async function sha256Hex(text){const enc=new TextEncoder();const data=enc.encode(text);if(window.crypto&&crypto.subtle&&crypto.subtle.digest){const buf=await crypto.subtle.digest('SHA-256',data);const arr=new Uint8Array(buf);let out='';for(const b of arr){out+=b.toString(16).padStart(2,'0');}return out;}return sha256HexFallback(data);}"
            "function sha256HexFallback(data){const K=[1116352408,1899447441,3049323471,3921009573,961987163,1508970993,2453635748,2870763221,3624381080,310598401,607225278,1426881987,1925078388,2162078206,2614888103,3248222580,3835390401,4022224774,264347078,604807628,770255983,1249150122,1555081692,1996064986,2554220882,2821834349,2952996808,3210313671,3336571891,3584528711,113926993,338241895,666307205,773529912,1294757372,1396182291,1695183700,1986661051,2177026350,2456956037,2730485921,2820302411,3259730800,3345764771,3516065817,3600352804,4094571909,275423344,430227734,506948616,659060556,883997877,958139571,1322822218,1537002063,1747873779,1955562222,2024104815,2227730452,2361852424,2428436474,2756734187,3204031479,3329325298];let H=[1779033703,3144134277,1013904242,2773480762,1359893119,2600822924,528734635,1541459225];const l=data.length,b=[];for(let i=0;i<l;i++)b.push(data[i]);b.push(128);while((b.length%64)!==56)b.push(0);const bitLen=l*8;for(let i=7;i>=0;i--)b.push((bitLen/(2**(i*8)))&255);const rotr=(x,n)=>(x>>>n)|(x<<(32-n));for(let i=0;i<b.length;i+=64){const w=new Array(64);for(let t=0;t<16;t++){w[t]=((b[i+4*t]<<24)|(b[i+4*t+1]<<16)|(b[i+4*t+2]<<8)|b[i+4*t+3])>>>0;}for(let t=16;t<64;t++){const s0=(rotr(w[t-15],7)^rotr(w[t-15],18)^(w[t-15]>>>3))>>>0;const s1=(rotr(w[t-2],17)^rotr(w[t-2],19)^(w[t-2]>>>10))>>>0;w[t]=(w[t-16]+s0+w[t-7]+s1)>>>0;}let a=H[0],c=H[2],d=H[3],e=H[4],f=H[5],g=H[6],h=H[7],bb=H[1];for(let t=0;t<64;t++){const S1=(rotr(e,6)^rotr(e,11)^rotr(e,25))>>>0;const ch=((e&f)^((~e)&g))>>>0;const temp1=(h+S1+ch+K[t]+w[t])>>>0;const S0=(rotr(a,2)^rotr(a,13)^rotr(a,22))>>>0;const maj=((a&bb)^(a&c)^(bb&c))>>>0;const temp2=(S0+maj)>>>0;h=g;g=f;f=e;e=(d+temp1)>>>0;d=c;c=bb;bb=a;a=(temp1+temp2)>>>0;}H[0]=(H[0]+a)>>>0;H[1]=(H[1]+bb)>>>0;H[2]=(H[2]+c)>>>0;H[3]=(H[3]+d)>>>0;H[4]=(H[4]+e)>>>0;H[5]=(H[5]+f)>>>0;H[6]=(H[6]+g)>>>0;H[7]=(H[7]+h)>>>0;}return H.map(x=>x.toString(16).padStart(8,'0')).join('');}"
            "function hasLeadingZeroBits(hex,bits){if(bits<=0)return true;const n=Math.floor(bits/4),r=bits%4;for(let i=0;i<n;i++){if(hex[i]!=='0')return false;}if(r===0)return true;const v=parseInt(hex[n]||'f',16);if(Number.isNaN(v))return false;return v<(1<<(4-r));}"
            "async function solvePow(nonce,salt,bits,memMb,cpuLvl){if(!nonce||!salt)throw new Error('pow_invalid');const start=Date.now();const n=navigator||{};const hc=Math.max(1,Math.min(64,Number(n.hardwareConcurrency||2)));const mobile=((Number(n.maxTouchPoints||0)>0)||/android|iphone|ipad|ipod|mobile/i.test(String(n.userAgent||'')));const cpuLevel=Math.max(1,Math.min(8,Number(cpuLvl||4)));const baseBatch=(hc<=2?48:(hc<=4?84:(hc<=6?132:220)));const batch=mobile?Math.max(28,Math.floor(baseBatch*0.72)):baseBatch;const sleepBase=(hc<=2?8:(hc<=4?5:(hc<=6?2:1)));const sleepMs=Math.max(0,sleepBase-Math.floor(cpuLevel/2))+(mobile?1:0);let targetMb=Math.max(8,Math.min(mobile?64:192,Number(memMb||48)));let memBytes=Math.max(8*1024*1024,Math.floor(targetMb*1024*1024));let mem=null;while(memBytes>=8*1024*1024){try{mem=new Uint8Array(memBytes);break;}catch(_e){memBytes=Math.floor(memBytes/2);}}if(!mem)throw new Error('pow_mem_alloc_failed');const stride=4096;for(let i=0;i<mem.length;i+=stride){mem[i]=(i^bits)&255;}const touchPerIter=(hc<=2?2:(hc<=4?3:4))+cpuLevel;const cpuMixRounds=(cpuLevel*6)+(hc>=8?4:0);let mix=bits&255;let c=0;while(c<200000000){let idx=((c*1103515245)^(mix*2654435761))>>>0;if(mem.length>0){for(let t=0;t<touchPerIter;t++){idx=(idx+4099+((mix+13*t)&255))%mem.length;const v=mem[idx];mix=(mix+v+c+t)&255;mem[idx]=mix^((idx>>>5)&255);}for(let r=0;r<cpuMixRounds;r++){mix=(mix*33+r+c)&255;idx=(idx+mix+17+r)%mem.length;mem[idx]=(mem[idx]^mix^r)&255;}}const h=await sha256Hex(nonce+'|'+salt+'|'+String(c));if(hasLeadingZeroBits(h,bits)){return{counter:c,hash:h,ms:Date.now()-start,mem_mb:Math.floor(mem.length/1048576),cpu_level:cpuLevel};}c++;if((c%batch)===0){await new Promise(r=>setTimeout(r,sleepMs));}}throw new Error('pow_timeout');}"
            "function trackPointer(x,y){if(px!==null&&py!==null){const dx=x-px,dy=y-py;pd+=Math.hypot(dx,dy);pm++;if((pvx!==0||pvy!==0)&&((dx*pvx+dy*pvy)<-4))pdc++;pvx=dx;pvy=dy;}px=x;py=y;}"
            "window.addEventListener('pointermove',e=>trackPointer(e.clientX,e.clientY),{passive:true});"
            "window.addEventListener('pointerdown',e=>trackPointer(e.clientX,e.clientY),{passive:true});"
            "window.addEventListener('mousemove',e=>{if(!window.PointerEvent)trackPointer(e.clientX,e.clientY);},{passive:true});"
            "window.addEventListener(\'touchstart\',e=>{tm++;},{passive:true});"
            "window.addEventListener(\'touchmove\',e=>{const t=e.touches&&e.touches[0];if(!t)return;tm++;trackPointer(t.clientX,t.clientY);},{passive:true});"
            "window.addEventListener('scroll',()=>{sc++;},{passive:true});"
            "window.addEventListener('keydown',()=>{kc++;});"
            "function behavior(){return{duration_ms:Date.now()-started,pointer_moves:pm,pointer_distance:Math.round(pd),pointer_dir_changes:pdc,touch_moves:tm,scroll_count:sc,key_count:kc};}"
            "function resetToConnectionRateLimited(){if(clickResetBusy)return true;clickResetBusy=true;const now=Date.now();hardPenaltyUntil=Math.max(hardPenaltyUntil,now+HARD_PENALTY_MS);unlockAt=hardPenaltyUntil;clickSamples=[];clickVerified=false;uiLocked=false;hardOpened=false;enteredChallenge=false;humanReady=false;elHB.disabled=true;elHB.textContent='Penalty active';if(elHW)elHW.style.display='none';showConn();elS.textContent='Too many clicks (>'+String(CLICK_LIMIT_PER_SEC)+'/s). 9-hour penalty active.';updateWait();if(waitTimer)clearInterval(waitTimer);waitTimer=setInterval(updateWait,1000);clickResetBusy=false;return true;}"
            "function registerChallengeClick(){const now=Date.now();if(now-clickLastMark<35)return false;clickLastMark=now;clickSamples.push(now);while(clickSamples.length&&now-clickSamples[0]>1000)clickSamples.shift();if(clickSamples.length>CLICK_LIMIT_PER_SEC){return resetToConnectionRateLimited();}return false;}"
            "const registerGlobalClickWatch=()=>{const hit=()=>{registerChallengeClick();};window.addEventListener('pointerdown',hit,{capture:true,passive:true});window.addEventListener('mousedown',hit,{capture:true,passive:true});window.addEventListener('touchstart',hit,{capture:true,passive:true});window.addEventListener('click',hit,{capture:true,passive:true});document.addEventListener('click',hit,{capture:true,passive:true});};registerGlobalClickWatch();"
            "const nodes=[[20,20],[50,20],[80,20],[20,50],[50,50],[80,50],[20,80],[50,80],[80,80]];"

            "function segCross(a,b,c,d){const ccw=(p1,p2,p3)=>((p3[1]-p1[1])*(p2[0]-p1[0])>(p2[1]-p1[1])*(p3[0]-p1[0]));return(ccw(a,c,d)!==ccw(b,c,d))&&(ccw(a,b,c)!==ccw(a,b,d));}"
            "function sanitizeHint(v){const s=String(v||'');return(/overlap\\s+terdeteksi/i.test(s))?'':s;}"
            "function drawPattern(){const w=pc.width,h=pc.height;ctx.clearRect(0,0,w,h);ctx.fillStyle='#0a0908';ctx.fillRect(0,0,w,h);ctx.strokeStyle='rgba(242,238,230,.07)';ctx.lineWidth=1;for(let gx=0;gx<w;gx+=24){ctx.beginPath();ctx.moveTo(gx,0);ctx.lineTo(gx,h);ctx.stroke();}for(let gy=0;gy<h;gy+=24){ctx.beginPath();ctx.moveTo(0,gy);ctx.lineTo(w,gy);ctx.stroke();}if(Array.isArray(clicked)&&clicked.length>1){const segs=[];ctx.lineWidth=2;for(let i=1;i<clicked.length;i++){const a=nodes[clicked[i-1]-1],b=nodes[clicked[i]-1];if(!a||!b)continue;const ax=a[0]/100*w,ay=a[1]/100*h,bx=b[0]/100*w,by=b[1]/100*h;let hit=false;for(let j=0;j<segs.length;j++){const s=segs[j];if(segCross([ax,ay],[bx,by],s[0],s[1])){hit=true;break;}}ctx.strokeStyle=hit?'#e08a7a':'#e8e2d6';ctx.beginPath();ctx.moveTo(ax,ay);ctx.lineTo(bx,by);ctx.stroke();segs.push([[ax,ay],[bx,by]]);}}for(let i=0;i<nodes.length;i++){const n=nodes[i],x=n[0]/100*w,y=n[1]/100*h;ctx.beginPath();ctx.arc(x,y,11,0,Math.PI*2);ctx.fillStyle='#12110f';ctx.fill();ctx.strokeStyle='#e8e2d6';ctx.lineWidth=1.5;ctx.stroke();ctx.fillStyle='#f2eee6';ctx.font='500 11px ui-monospace,monospace';ctx.textAlign='center';ctx.textBaseline='middle';ctx.fillText(String(i+1),x,y+0.5);}if(elPHint&&/overlap\\s+terdeteksi/i.test(String(elPHint.textContent||''))){elPHint.textContent=sanitizeHint(phase2Hint);}}"
            "function nearestNode(ev){const r=pc.getBoundingClientRect();const x=((ev.clientX-r.left)/r.width)*100;const y=((ev.clientY-r.top)/r.height)*100;let best=-1,bd=1e9;for(let i=0;i<nodes.length;i++){const dx=x-nodes[i][0],dy=y-nodes[i][1],d=dx*dx+dy*dy;if(d<bd){bd=d;best=i;}}if(best<0||bd>18*18)return -1;return best+1;}"
            "function addClickNode(n){if(n<1||n>9)return;if(!pStart)pStart=Date.now();if(clicked.length&&clicked[clicked.length-1]===n)return;clicked.push(n);const pt=nodes[n-1];const t=Date.now()-pStart;if(ppx!==null&&ppy!==null){const dx=pt[0]-ppx,dy=pt[1]-ppy;if((pvdx!==0||pvdy!==0)&&((dx*pvdx+dy*pvdy)<-1))pDir++;pvdx=dx;pvdy=dy;}ppx=pt[0];ppy=pt[1];pTrace.push([pt[0],pt[1],t]);if(pTrace.length>220)pTrace.shift();drawPattern();}"
            "pc.addEventListener('pointerdown',e=>{if(phase!==2)return;const n=nearestNode(e);if(n>0)addClickNode(n);});"
            "function patternPayload(){const dur=pStart?Date.now()-pStart:0;return{duration_ms:dur,dir_changes:pDir,trace:pTrace,clicked_nodes:clicked};}"
            "function connectionInfo(){const n=navigator||{};const s=screen||{};const tz=(Intl&&Intl.DateTimeFormat)?(Intl.DateTimeFormat().resolvedOptions().timeZone||''):'unknown';"
            "return{webdriver:!!n.webdriver,ua_len:String(n.userAgent||'').length,lang_len:String(n.language||'').length,tz_len:String(tz||'').length,max_touch_points:Number(n.maxTouchPoints||0),hardware_concurrency:Number(n.hardwareConcurrency||0),screen_w:Number(s.width||0),screen_h:Number(s.height||0),color_depth:Number(s.colorDepth||0)};}"
            "function clientHintQuery(){const n=navigator||{};const hc=Math.max(0,Math.min(64,Number(n.hardwareConcurrency||0)));const dm=Math.max(0,Math.min(64,Number(n.deviceMemory||0)));const mobile=((Number(n.maxTouchPoints||0)>0)||/android|iphone|ipad|ipod|mobile/i.test(String(n.userAgent||'')))?1:0;return'?hc='+encodeURIComponent(String(hc))+'&dm='+encodeURIComponent(String(dm))+'&m='+String(mobile)+'&ct='+String(CHALLENGE_TYPE);}"
            "function showConn(){if(uiLocked||hardOpened||enteredChallenge){showChal();return;}elPC.classList.add('on');elPH.classList.remove('on');elTC.classList.add('on');elTH.classList.remove('on');}"
            "function showChal(){elPC.classList.remove('on');elPH.classList.add('on');elTC.classList.remove('on');elTH.classList.add('on');}"
            "function lockChallengeUI(){uiLocked=true;hardOpened=true;enteredChallenge=true;humanReady=true;showChal();}"
            "function setPhaseMath(){phase=1;const needText=(CHALLENGE_TYPE===1||phase1VoiceEnabled);elQ.style.display=needText?'':'none';elInputWrap.style.display=needText?'':'none';elPat.style.display='none';if(elA){elA.value=needText?'':'ok';elA.placeholder=String(phase1Placeholder||'Enter answer');}if(elPQ){elPQ.textContent=String(phase1Label||'Step 1: complete the challenge.');}if(elPHint){elPHint.textContent=String(phase1Hint||'');}if(elPI){elPI.textContent='Phase 01';elPI.className='phase-ind p1';}configureVoiceUI();setupPhase1Concept();}"
            "function setPhasePattern(){phase=2;lockChallengeUI();elQ.style.display='';elQ.textContent='Follow the dot sequence, then press Continue.';if(elW)elW.style.display='none';elInputWrap.style.display='none';elPat.style.display='block';if(elPI){elPI.textContent='Phase 02';elPI.className='phase-ind p2';}}"
            "function randBtn(){if(!elHB||!elCW||!elHW)return;if(Date.now()<humanPauseUntil)return;const pad=14;const topMin=Math.max(pad,elCW.clientHeight-elHB.offsetHeight-18);const maxX=Math.max(pad,elCW.clientWidth-elHB.offsetWidth-pad);const maxY=topMin;let x=pad,y=topMin;for(let i=0;i<6;i++){const nx=pad+Math.floor(Math.random()*(Math.max(1,maxX-pad+1)));const ny=topMin+Math.floor(Math.random()*(Math.max(1,maxY-topMin+1)));if(Math.abs(nx-lastBX)+Math.abs(ny-lastBY)>=12){x=nx;y=ny;break;}x=nx;y=ny;}lastBX=x;lastBY=y;elHW.style.left=String(x)+'px';elHW.style.top=String(y)+'px';}"
            "function fmtMs(ms){const t=Math.max(0,Math.ceil(ms/1000));const m=Math.floor(t/60);const s=t%60;return String(m)+'m '+String(s).padStart(2,'0')+'s';}"
            "function updateWait(){const now=Date.now();if(now<hardPenaltyUntil){if(elHW)elHW.style.display='none';}else{if(elHW)elHW.style.display='';}const ms=unlockAt-now;if(ms<=0){elCT.textContent='OK';}else{elCT.textContent=fmtMs(ms);}if(uiLocked||hardOpened||enteredChallenge){showChal();elB.disabled=false;if(powTaskActive&&powReady){elS.textContent='Browser proof ready. Tap Continue.';}else if(powReady){elS.textContent='Challenge ready. Tap Continue.';}else if(powTaskActive){elS.textContent='Browser proof still running. RAM '+String(powMemMb)+'MB, CPU L'+String(powCpuLevel)+'. Please wait...';}else{elS.textContent='Preparing browser proof...';}if(ms<=0&&waitTimer&&powReady){clearInterval(waitTimer);waitTimer=null;}return;}if(ms<=0){if(waitTimer){clearInterval(waitTimer);waitTimer=null;}elS.textContent='Connection check passed.';elB.disabled=false;if(elHW){elHW.style.display='';elHB.disabled=false;elHB.textContent='I am human, pass me';}return;}const label=fmtMs(ms);showConn();elB.disabled=true;elS.textContent='Checking connection... '+label+' | tap button to open challenge';}"
            "const showErr=(m)=>{elE.textContent=String(m||\"Unknown error\");elE.style.display=\"block\";elS.textContent=\"\";};"
            "const hideErr=()=>{elE.textContent=\"\";elE.style.display=\"none\";};"
            "async function loadC(){hideErr();elS.textContent=\"\";elB.disabled=true;clickSamples=[];if(!hardOpened){uiLocked=false;showConn();humanReady=false;enteredChallenge=false;elHB.disabled=true;elHB.textContent='Preparing challenge...';}else{uiLocked=true;humanReady=true;enteredChallenge=true;elHB.disabled=true;elHB.textContent='Challenge opened';if(humanMoveTimer){clearInterval(humanMoveTimer);humanMoveTimer=null;}showChal();}const r=await fetch('/__pteroprotect/challenge/new'+clientHintQuery(),{cache:'no-store'});const j=await r.json();if(!j.ok)throw new Error(String(j.error||'challenge unavailable'));"
            "nonce=j.nonce;ak=j.answer_key||'answer';hk=j.click_key||'click';bk=j.behavior_key||'behavior';ck=j.connection_key||'connection';pk=j.pattern_key||'pattern';powSalt=String(j.pow_salt||'');powBits=Math.max(8,Math.min(24,Number(j.pow_bits||14)));powMemMb=Math.max(8,Math.min(192,Number(j.pow_mem_mb||48)));powCpuLevel=Math.max(1,Math.min(8,Number(j.pow_cpu_level||4)));powCounter=-1;powHash='';powReady=false;powTaskActive=false;pendingFinalSubmit=false;powLoopStop=false;challengeSolved=false;phase1Mode=String(j.challenge_mode||'variant_1');phase1Label=String(j.phase1_label||'Step 1: complete the challenge.');phase1Hint=String(j.phase1_hint||'');phase1Placeholder=String(j.phase1_input_placeholder||'Enter answer');phase1Numeric=!!j.phase1_numeric;phase1VoiceEnabled=!!j.phase1_voice_enabled;clickVerified=!!(clickVerified||hardOpened||enteredChallenge||humanReady||uiLocked);setPhaseMath();pseq=[];clicked=[];pTrace=[];pStart=0;pDir=0;pActive=false;ppx=null;ppy=null;pvdx=0;pvdy=0;phase2Hint='';drawPattern();elQ.textContent=j.question;if(elA){elA.placeholder=phase1Placeholder;}elHB.disabled=false;elHB.textContent='I am human, pass me';if(pendingHumanClick){pendingHumanClick=false;setTimeout(()=>{elHB.click();},0);}restartsLeft=3;elRB.disabled=true;elRB.textContent='Restart ('+String(restartsLeft)+')';"
            "elS.textContent='Browser proof started. RAM '+String(powMemMb)+'MB, CPU L'+String(powCpuLevel)+'.';powTaskActive=true;(async()=>{try{let firstPass=true;while(!powLoopStop){const pow=await solvePow(nonce,powSalt,powBits,powMemMb,powCpuLevel);if(firstPass){powCounter=pow.counter;powHash=pow.hash;powReady=true;elRB.disabled=false;const usedMb=Number(pow.mem_mb||powMemMb);const usedCpu=Number(pow.cpu_level||powCpuLevel);elS.textContent='Browser proof ready in '+String(pow.ms)+'ms. Tap Continue.';elB.disabled=false;if(pendingFinalSubmit&&phase===2&&clickVerified){pendingFinalSubmit=false;setTimeout(()=>{elB.click();},0);}}firstPass=false;powTaskActive=false;break;}powTaskActive=false;}catch(err){powReady=false;powTaskActive=false;const msg=String(err.message||err);elE.textContent=msg;elS.textContent='PoW failed. Restart challenge.';elB.disabled=false;}})();"
            "const raw=Number(j.connection_delay_ms||0);const baseDelay=Math.min(21600000,Math.max(0,raw));const penaltyLeft=Math.max(0,hardPenaltyUntil-Date.now());const d=Math.max(baseDelay,penaltyLeft);const keepOpened=(uiLocked||hardOpened||clickVerified||enteredChallenge||humanReady||phase===2)&&penaltyLeft<=0;started=Date.now();unlockAt=Date.now()+d;if(keepOpened){lockChallengeUI();elHB.disabled=true;elHB.textContent='Challenge opened';if(humanMoveTimer){clearInterval(humanMoveTimer);humanMoveTimer=null;}showChal();elA.focus();}else{humanReady=false;enteredChallenge=false;elHB.disabled=false;elHB.textContent='I am human, pass me';if(penaltyLeft>0&&elHW)elHW.style.display='none';}updateWait();if(waitTimer)clearInterval(waitTimer);waitTimer=setInterval(updateWait,1000);}"
            "elHB.onclick=async()=>{try{if(!nonce||!hk){pendingHumanClick=true;elHB.disabled=true;elHB.textContent='Preparing challenge...';elS.textContent='Preparing challenge...';return;}const c={nonce:nonce,click:hk};const cr=await fetch('/__pteroprotect/challenge/click',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(c)});const cj=await cr.json();if(!cj.ok){throw new Error(cj.error||'click_invalid');}lockChallengeUI();clickVerified=true;elHB.disabled=true;elHB.textContent='Challenge opened';if(humanMoveTimer){clearInterval(humanMoveTimer);humanMoveTimer=null;}showChal();if(powReady){elA.focus();}updateWait();}catch(err){const msg=String(err.message||err);if(msg==='click_rate_limited'){resetToConnectionRateLimited();return;}elE.textContent=msg;}};"
            "const pauseHumanBtn=(ms)=>{humanPauseUntil=Math.max(humanPauseUntil,Date.now()+ms);};elHB.addEventListener('pointerenter',()=>pauseHumanBtn(120));elHB.addEventListener('pointerdown',()=>pauseHumanBtn(120));elHB.addEventListener('touchstart',()=>pauseHumanBtn(120),{passive:true});elHB.addEventListener('focus',()=>pauseHumanBtn(120));window.addEventListener('resize',()=>{if(!humanReady)randBtn();});if(elMic){elMic.addEventListener('click',()=>{captureVoiceInput();});}"
            "elA.addEventListener('keydown',e=>{if(e.key==='Enter'){e.preventDefault();elB.click();}});"
            "function setRestarts(n){restartsLeft=Math.max(0,Number(n)||0);if(elRB){elRB.textContent='Restart ('+String(restartsLeft)+')';elRB.disabled=restartsLeft<=0;}}elRB.onclick=async()=>{if(restartsLeft<=0){elRB.disabled=true;return;}hideErr();if(phase===1){phase1ConceptPassed=false;elS.textContent='Step 1 reset.';setPhaseMath();if(elA&&elInputWrap&&elInputWrap.style.display!=='none'){elA.value='';elA.focus();}elB.disabled=false;return;}if(phase===2){elS.textContent='Pattern reset.';clicked=[];pTrace=[];pStart=0;pDir=0;pActive=false;ppx=null;ppy=null;pvdx=0;pvdy=0;drawPattern();elB.disabled=false;return;}elS.textContent='Challenge reset.';elB.disabled=false;};"
            "elB.onclick=async()=>{try{if(Date.now()<unlockAt&&!enteredChallenge){updateWait();return;}if(!clickVerified){throw new Error('click_required');}hideErr();elB.disabled=true;"
            "if(phase===1){if(!phase1ConceptPassed){throw new Error('phase1_widget_required');}const m={nonce:nonce};m[ak]=phase1Value(elA.value||'');const mr=await fetch('/__pteroprotect/challenge/verify-math',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(m)});const mj=await mr.json();if(!mj.ok){if(mj.error==='answer_wrong'){const left=Number.isFinite(Number(mj.attempts_left))?Math.max(0,Number(mj.attempts_left)):Math.max(0,restartsLeft-1);setRestarts(left);elS.textContent='Incorrect. Step 1 attempts left: '+String(left)+'.';if(elA){elA.value='';elA.focus();}elB.disabled=false;return;}if(mj.error==='math_attempts_exceeded'){setRestarts(0);elS.textContent='Too many wrong answers. Reload the challenge.';if(elA)elA.disabled=true;elB.disabled=true;return;}throw new Error(mj.error||'phase1_failed');}setPhasePattern();pseq=Array.isArray(mj.pattern_points)?mj.pattern_points:[];clicked=[];pTrace=[];pStart=0;pDir=0;pActive=false;ppx=null;ppy=null;pvdx=0;pvdy=0;elPQ.textContent='Step 2: click the numbers in order.';phase2Hint=sanitizeHint(String(mj.pattern_hint||''));elPHint.textContent=phase2Hint;drawPattern();elB.disabled=false;return;}"
            "if(!powReady){pendingFinalSubmit=true;elS.textContent='Browser proof is not ready. It will continue automatically when ready.';elB.disabled=true;return;}const p={nonce:nonce,rd:'" + rd_js + "',pow_counter:powCounter,pow_hash:powHash};p[ak]=phase1Value(elA.value||'');p[bk]=behavior();p[ck]=connectionInfo();p[pk]=patternPayload();"
            "const r=await fetch('/__pteroprotect/challenge/solve',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(p)});const j=await r.json();if(!j.ok)throw new Error(j.error||'failed');challengeSolved=true;powLoopStop=true;location.href=j.redirect||'" + rd_js + "';}"
            "catch(err){const msg=String(err.message||err);showErr(msg);if(msg==='phase1_widget_required'){elS.textContent='Complete the step 1 interactive check first.';}else if((msg==='pattern_invalid'||msg==='math_not_verified'||msg==='nonce_invalid'||msg==='nonce_expired'||msg==='pow_invalid')&&restartsLeft>0){elS.textContent='Incorrect. You can press Restart ('+String(restartsLeft)+')';}elB.disabled=(msg==='math_attempts_exceeded');}};"
            "async function cleanupOldChallengeCaches(){try{if(window.caches&&caches.keys){const keys=await caches.keys();await Promise.all(keys.filter(k=>k.startsWith('pp-challenge-')).map(k=>caches.delete(k)));}if('serviceWorker' in navigator&&navigator.serviceWorker.getRegistrations){const regs=await navigator.serviceWorker.getRegistrations();await Promise.all(regs.filter(r=>{const s=String(r.scope||'');return s===location.origin+'/'||s.includes('/__pteroprotect/challenge/');}).map(r=>r.unregister()));}}catch(_e){}}"
            "async function registerChallengeSW(){if(!('serviceWorker' in navigator))return;try{await navigator.serviceWorker.register('/__pteroprotect/challenge/sw.js',{scope:'/__pteroprotect/challenge/'});}catch(_e){}}"
            "drawPattern();"
            "document.addEventListener('visibilitychange',()=>{if(document.hidden&&powTaskActive){elS.textContent='Browser proof continues while this tab is hidden...';}});window.addEventListener('beforeunload',()=>{powLoopStop=true;});cleanupOldChallengeCaches().finally(()=>registerChallengeSW().finally(()=>{loadC().catch(e=>elE.textContent=String(e.message||e));}));</script></body></html>";
        send_response(fd, 200, "OK", html, {{"Content-Type", "text/html; charset=utf-8"}}, head_only);
        close(fd);
        return;
    }

    if (req.path == "/sw.js" && (req.method == "GET" || req.method == "HEAD")) {
        std::string js =
            "const CACHE='pp-challenge-v22';"
            "const PAGE='/__pteroprotect/challenge/page';"
            "self.addEventListener('install',e=>{e.waitUntil(caches.open(CACHE).then(c=>c.addAll([PAGE,'/__pteroprotect/challenge/sw.js'])).catch(()=>{}).then(()=>self.skipWaiting()));});"
            "self.addEventListener('activate',e=>{e.waitUntil((async()=>{"
            "const isRootScope=!!(self.registration&&self.registration.scope===self.location.origin+'/');"
            "if(isRootScope){"
            "try{const keys=await caches.keys();await Promise.all(keys.filter(k=>k.startsWith('pp-challenge-')).map(k=>caches.delete(k)));}catch(_e){}"
            "try{await self.registration.unregister();}catch(_e){}"
            "try{const cls=await self.clients.matchAll({type:'window',includeUncontrolled:true});for(const c of cls){try{c.navigate(c.url);}catch(_e){}}}catch(_e){}"
            "return;"
            "}"
            "try{const keys=await caches.keys();await Promise.all(keys.filter(k=>k.startsWith('pp-challenge-')&&k!==CACHE).map(k=>caches.delete(k)));}catch(_e){}"
            "await self.clients.claim();"
            "})());});"
            "self.addEventListener('fetch',e=>{"
            "if(e.request.method!=='GET')return;"
            "const isRootScope=!!(self.registration&&self.registration.scope===self.location.origin+'/');"
            "if(isRootScope)return;"
            "const u=new URL(e.request.url);"
            "if(u.pathname.startsWith('/__pteroprotect/challenge/new')||u.pathname.startsWith('/__pteroprotect/challenge/click')||u.pathname.startsWith('/__pteroprotect/challenge/verify-math')||u.pathname.startsWith('/__pteroprotect/challenge/solve')||u.pathname.startsWith('/__pteroprotect/challenge/check')){"
            "e.respondWith(fetch(e.request,{cache:'no-store'}));return;}"
            "if(e.request.mode==='navigate'){"
            "e.respondWith(fetch(e.request).then(r=>{const rc=r.clone();caches.open(CACHE).then(c=>c.put(PAGE,rc)).catch(()=>{});return r;}).catch(()=>caches.match(PAGE).then(r=>r||new Response('Offline. Retry when internet is back.',{status:503,headers:{'Content-Type':'text/plain; charset=utf-8'}}))));return;}"
            "if(u.pathname.startsWith('/__pteroprotect/challenge/')){"
            "e.respondWith(caches.match(e.request).then(hit=>hit||fetch(e.request).then(r=>{const rc=r.clone();caches.open(CACHE).then(c=>c.put(e.request,rc)).catch(()=>{});return r;})).catch(()=>new Response('',{status:503,statusText:'Service Unavailable'})));"
            "}"
            "});";
        std::vector<std::pair<std::string, std::string>> headers = {
            {"Content-Type", "application/javascript; charset=utf-8"},
            {"Service-Worker-Allowed", "/"}
        };
        send_response(fd, 200, "OK", js, headers, head_only);
        close(fd);
        return;
    }

    if (req.path == "/solve" && req.method == "POST") {
        if (!s.enabled) {
            send_response(fd, 200, "OK", "{\"ok\":true,\"redirect\":\"/\"}", {{"Content-Type", "application/json; charset=utf-8"}}, head_only);
            close(fd);
            return;
        }
        std::string nonce, answer, rd_raw = "/", rd = "/";
        std::string completion_id;
        long long pow_counter = -1;
        std::string pow_hash;
        json behavior = json::object();
        json conn = json::object();
        json pattern = json::object();
        json in = json::object();
        try {
            in = json::parse(req.body);
            nonce = trim(in.value("nonce", std::string()));
            rd_raw = trim(in.value("rd", std::string("/")));
            completion_id = trim(in.value("completion_id", std::string()));
        } catch (...) {
            send_response(fd, 400, "Bad Request", "{\"ok\":false,\"error\":\"invalid_json\"}", {{"Content-Type", "application/json; charset=utf-8"}}, head_only);
            close(fd);
            return;
        }
        if (!safe_redirect_path(rd_raw, rd)) rd = "/";

        NonceRec rec;
        bool found = false;
        {
            std::lock_guard<std::mutex> lock(g_nonce_mu);
            auto it = g_nonce_map.find(nonce);
            if (it != g_nonce_map.end()) {
                rec = it->second;
                found = true;
            }
        }
        if (!found) {
            record_abuse("nonce_invalid");
            send_response(fd, 401, "Unauthorized", "{\"ok\":false,\"error\":\"nonce_invalid\"}", {{"Content-Type", "application/json; charset=utf-8"}}, head_only);
            close(fd);
            return;
        }
        if (rec.exp < std::time(nullptr)) {
            record_abuse("nonce_expired");
            send_response(fd, 401, "Unauthorized", "{\"ok\":false,\"error\":\"nonce_expired\"}", {{"Content-Type", "application/json; charset=utf-8"}}, head_only);
            close(fd);
            return;
        }
        if (rec.ua != ua_fp) {
            if (!rec.click_verified) {
                record_abuse("fingerprint_mismatch");
                send_response(fd, 401, "Unauthorized", "{\"ok\":false,\"error\":\"fingerprint_mismatch\"}", {{"Content-Type", "application/json; charset=utf-8"}}, head_only);
                close(fd);
                return;
            }
            std::lock_guard<std::mutex> lock(g_nonce_mu);
            auto it = g_nonce_map.find(nonce);
            if (it != g_nonce_map.end()) {
                it->second.ua = ua_fp;
                rec.ua = ua_fp;
            }
        }
        if (rec.ip != ip) {
            if (!rec.click_verified) {
                record_abuse("fingerprint_mismatch");
                send_response(fd, 401, "Unauthorized", "{\"ok\":false,\"error\":\"fingerprint_mismatch\"}", {{"Content-Type", "application/json; charset=utf-8"}}, head_only);
                close(fd);
                return;
            }
            if (!ip_geo_similar(rec.ip, ip)) {
                record_abuse("fingerprint_mismatch");
                send_response(fd, 401, "Unauthorized", "{\"ok\":false,\"error\":\"fingerprint_mismatch\"}", {{"Content-Type", "application/json; charset=utf-8"}}, head_only);
                close(fd);
                return;
            }
            std::lock_guard<std::mutex> lock(g_nonce_mu);
            auto it = g_nonce_map.find(nonce);
            if (it != g_nonce_map.end() && it->second.ua == ua_fp) {
                it->second.ip = ip;
                rec.ip = ip;
            }
        }
        if (rec.turnstile_only) {
            if (!ua_declared_browser(ua)) {
                record_abuse("connection_invalid");
                send_response(fd, 401, "Unauthorized", "{\"ok\":false,\"error\":\"connection_invalid\"}", {{"Content-Type", "application/json; charset=utf-8"}}, head_only);
                close(fd);
                return;
            }
            if (!source_bucket_allow(s, ip, ua_fp, "turnstile", 5)) {
                record_abuse("captcha_rate_limited");
                send_response(fd, 429, "Too Many Requests", "{\"ok\":false,\"error\":\"captcha_rate_limited\"}", {{"Content-Type", "application/json; charset=utf-8"}}, head_only);
                close(fd);
                return;
            }
            const std::string token = trim(in.value("turnstile_token", std::string()));
            const std::string expected_host = !s.turnstile_expected_hostname.empty()
                ? s.turnstile_expected_hostname
                : hostname_only(req.headers.count("host") ? req.headers.at("host") : "");
            if (token.empty() || !verify_turnstile_token(s, token, ip, expected_host)) {
                record_abuse("turnstile_invalid");
                log_event_json("turnstile_failed", {{"ip", ip}, {"node_id", s.node_id}});
                send_response(fd, 401, "Unauthorized", "{\"ok\":false,\"error\":\"captcha_invalid\"}", {{"Content-Type", "application/json; charset=utf-8"}}, head_only);
                close(fd);
                return;
            }
        } else {
        if (!rec.click_verified) {
            record_abuse("click_required");
            send_response(fd, 401, "Unauthorized", "{\"ok\":false,\"error\":\"click_required\"}", {{"Content-Type", "application/json; charset=utf-8"}}, head_only);
            close(fd);
            return;
        }
        if (!rec.math_verified) {
            record_abuse("math_not_verified");
            send_response(fd, 401, "Unauthorized", "{\"ok\":false,\"error\":\"math_not_verified\"}", {{"Content-Type", "application/json; charset=utf-8"}}, head_only);
            close(fd);
            return;
        }
        if (rec.answer_key.empty() || !in.contains(rec.answer_key)) {
            record_abuse("answer_key_invalid");
            send_response(fd, 401, "Unauthorized", "{\"ok\":false,\"error\":\"answer_key_invalid\"}", {{"Content-Type", "application/json; charset=utf-8"}}, head_only);
            close(fd);
            return;
        }
        if (in[rec.answer_key].is_string()) answer = trim(in[rec.answer_key].get<std::string>());
        else if (in[rec.answer_key].is_number_integer()) answer = std::to_string(in[rec.answer_key].get<long long>());
        else if (in[rec.answer_key].is_number_float()) answer = std::to_string(static_cast<long long>(in[rec.answer_key].get<double>()));
        if (in.contains("pow_counter")) {
            if (in["pow_counter"].is_number_integer()) pow_counter = in["pow_counter"].get<long long>();
            else if (in["pow_counter"].is_string()) {
                try { pow_counter = std::stoll(trim(in["pow_counter"].get<std::string>())); } catch (...) { pow_counter = -1; }
            }
        }
        if (in.contains("pow_hash") && in["pow_hash"].is_string()) {
            pow_hash = trim(in["pow_hash"].get<std::string>());
        }
        if (!rec.behavior_key.empty() && in.contains(rec.behavior_key) && in[rec.behavior_key].is_object()) {
            behavior = in[rec.behavior_key];
        }
        if (!rec.connection_key.empty() && in.contains(rec.connection_key) && in[rec.connection_key].is_object()) {
            conn = in[rec.connection_key];
        }
        if (!rec.pattern_key.empty() && in.contains(rec.pattern_key) && in[rec.pattern_key].is_object()) {
            pattern = in[rec.pattern_key];
        }
        if (!ua_declared_browser(ua) || !connection_pass(conn, ua)) {
            record_abuse("connection_invalid");
            send_response(fd, 401, "Unauthorized", "{\"ok\":false,\"error\":\"connection_invalid\"}", {{"Content-Type", "application/json; charset=utf-8"}}, head_only);
            close(fd);
            return;
        }
        if (!pattern_pass(pattern, rec)) {
            record_abuse("pattern_invalid");
            send_response(fd, 401, "Unauthorized", "{\"ok\":false,\"error\":\"pattern_invalid\"}", {{"Content-Type", "application/json; charset=utf-8"}}, head_only);
            close(fd);
            return;
        }
        if (!behavior_pass(behavior, rec)) {
            record_abuse("behavior_insufficient");
            send_response(fd, 401, "Unauthorized", "{\"ok\":false,\"error\":\"behavior_insufficient\"}", {{"Content-Type", "application/json; charset=utf-8"}}, head_only);
            close(fd);
            return;
        }
        bool pow_ok = verify_pow_solution(rec, nonce, pow_counter, pow_hash);
        if (!pow_ok) {
            record_abuse("pow_invalid");
            send_response(fd, 401, "Unauthorized", "{\"ok\":false,\"error\":\"pow_invalid\"}", {{"Content-Type", "application/json; charset=utf-8"}}, head_only);
            close(fd);
            return;
        }
        answer = normalize_expected_answer(answer, rec.answer_numeric, rec.voice_mode);
        const std::string expected_answer = normalize_expected_answer(rec.ans, rec.answer_numeric, rec.voice_mode);
        if (expected_answer != answer) {
            record_abuse("answer_wrong");
            send_response(fd, 401, "Unauthorized", "{\"ok\":false,\"error\":\"answer_wrong\"}", {{"Content-Type", "application/json; charset=utf-8"}}, head_only);
            close(fd);
            return;
        }
        }
        abuse_record_success(s, ip);
        if (completion_id.empty()) completion_id = "cmp_" + nonce;
        {
            std::lock_guard<std::mutex> lock(g_completed_mu);
            const std::time_t now = std::time(nullptr);
            for (auto it = g_completed_challenges.begin(); it != g_completed_challenges.end();) {
                if (it->second <= now) it = g_completed_challenges.erase(it);
                else ++it;
            }
            while (g_completed_challenges.size() > kMaxCompletedRecords) {
                auto oldest = g_completed_challenges.begin();
                for (auto jt = g_completed_challenges.begin(); jt != g_completed_challenges.end(); ++jt) {
                    if (jt->second < oldest->second) oldest = jt;
                }
                g_completed_challenges.erase(oldest);
            }
            auto it = g_completed_challenges.find(completion_id);
            if (it != g_completed_challenges.end()) {
                send_response(fd, 200, "OK", "{\"ok\":true,\"duplicate\":true}", {{"Content-Type", "application/json; charset=utf-8"}}, head_only);
                close(fd);
                return;
            }
            g_completed_challenges[completion_id] = now + std::max(5, s.session_grace_sec);
        }
        {
            std::lock_guard<std::mutex> lock(g_nonce_mu);
            auto it = g_nonce_map.find(nonce);
            if (it != g_nonce_map.end()) g_nonce_map.erase(it);
        }

        std::string sid = random_nonce();
        {
            std::lock_guard<std::mutex> lock(g_session_mu);
            SessionRec sr;
            sr.sid = sid;
            sr.ua = ua_fp;
            sr.ips.push_back(ip);
            sr.exp = std::time(nullptr) + s.ttl;
            g_ip_session_map[session_scope_key(ip, ua_fp)] = sr;
        }
        std::string cookie = req.headers.count("cookie") ? req.headers["cookie"] : "";
        std::string sid_fp = session_cookie_fingerprint(s, read_cookie(cookie, s.session_cookie_name));
        std::string tok = issue_token(s, ip, ua_fp, sid, sid_fp);
        std::string secure_attr = "Secure";
        if (s.cookie_secure_mode == "never") secure_attr.clear();
        if (s.cookie_secure_mode == "auto") {
            secure_attr = (req.headers.count("x-forwarded-proto") && to_lower(trim(req.headers.at("x-forwarded-proto"))) == "http") ? "" : "Secure";
        }
        std::string cookie_line = s.cookie_name + "=" + tok + "; Path=/; Max-Age=" + std::to_string(s.ttl) + "; HttpOnly; SameSite=Lax";
        if (!secure_attr.empty()) cookie_line += "; " + secure_attr;
        std::vector<std::pair<std::string, std::string>> headers = {
            {"Content-Type", "application/json; charset=utf-8"},
            {"Set-Cookie", cookie_line},
        };
        json out;
        out["ok"] = true;
        out["redirect"] = rd;
        log_event_json("challenge_passed", {{"ip", ip}, {"node_id", s.node_id}, {"sid", sid}});
        log_event_json("token_issued", {{"ip", ip}, {"node_id", s.node_id}, {"sid", sid}});
        send_response(fd, 200, "OK", out.dump(), headers, head_only);
        close(fd);
        return;
    }

    send_response(fd, 404, "Not Found", "{\"ok\":false,\"error\":\"not_found\"}", {{"Content-Type", "application/json; charset=utf-8"}}, head_only);
    close(fd);
}

static void signal_handler(int) { g_running = false; }

static void challenge_worker_loop() {
    while (true) {
        AcceptedClient client{-1, ""};
        {
            std::unique_lock<std::mutex> lock(g_client_queue_mu);
            g_client_queue_cv.wait_for(lock, std::chrono::milliseconds(100), [] {
                return !g_running || !g_client_queue.empty();
            });
            if (!g_running && g_client_queue.empty()) return;
            if (g_client_queue.empty()) continue;
            client = g_client_queue.front();
            g_client_queue.pop();
        }
        if (client.fd >= 0) {
            ++g_active_workers;
            handle_client(client.fd, client.ip);
            --g_active_workers;
        }
    }
}

static void challenge_watchdog_loop() {
    while (g_running) {
        std::this_thread::sleep_for(std::chrono::seconds(5));
        if (!g_running) return;
        const long long beat = g_accept_heartbeat.load(std::memory_order_relaxed);
        if (beat == 0) continue;
        const long long now = static_cast<long long>(std::time(nullptr));
        if (now - beat > 20) {
            const char msg[] = "challenge_guard: accept loop stalled >20s, exiting for systemd restart\n";
            const ssize_t ignored = ::write(STDERR_FILENO, msg, sizeof(msg) - 1);
            (void)ignored;
            _exit(75);
        }
    }
}

int main() {
    const char* cfg_env = std::getenv("PTEROPROTECT_CONFIG_PATH");
    if (cfg_env && *cfg_env) g_cfg_path = cfg_env;
    Settings s = load_settings();
    if (s.secret_weak && !s.allow_weak_secret) {
        std::cerr << "challenge_guard: refusing to start with a weak waf_challenge_secret; "
                     "configure a 32+ character high-entropy secret or set "
                     "network.waf_challenge_allow_weak_secret=true to override\n";
        return 1;
    }
    if (s.secret_weak) {
        std::cerr << "challenge_guard: WARNING weak waf_challenge_secret accepted due to "
                     "waf_challenge_allow_weak_secret=true\n";
    }
    load_abuse_state(s);

    signal(SIGINT, signal_handler);
    signal(SIGTERM, signal_handler);

    int server_fd = socket(AF_INET, SOCK_STREAM, 0);
    if (server_fd < 0) {
        std::cerr << "challenge_guard: socket failed\n";
        return 1;
    }

    int yes = 1;
    setsockopt(server_fd, SOL_SOCKET, SO_REUSEADDR, &yes, sizeof(yes));

    sockaddr_in addr{};
    addr.sin_family = AF_INET;
    addr.sin_port = htons(static_cast<uint16_t>(s.port));
    if (inet_pton(AF_INET, s.bind.c_str(), &addr.sin_addr) != 1) {
        std::cerr << "challenge_guard: invalid bind " << s.bind << "\n";
        close(server_fd);
        return 1;
    }

    if (bind(server_fd, reinterpret_cast<sockaddr*>(&addr), sizeof(addr)) != 0) {
        std::cerr << "challenge_guard: bind failed: " << std::strerror(errno) << "\n";
        close(server_fd);
        return 1;
    }

    if (listen(server_fd, SOMAXCONN) != 0) {
        std::cerr << "challenge_guard: listen failed\n";
        close(server_fd);
        return 1;
    }
    int fl = fcntl(server_fd, F_GETFL, 0);
    if (fl >= 0) {
        fcntl(server_fd, F_SETFL, fl | O_NONBLOCK);
    }

    std::vector<std::thread> workers;
    workers.reserve(kWorkerThreads);
    for (int i = 0; i < kWorkerThreads; ++i) {
        workers.emplace_back(challenge_worker_loop);
    }

    g_accept_heartbeat.store(static_cast<long long>(std::time(nullptr)), std::memory_order_relaxed);
    std::thread watchdog(challenge_watchdog_loop);
    watchdog.detach();

    struct pollfd listen_poll {};
    listen_poll.fd = server_fd;
    listen_poll.events = POLLIN;

    while (g_running) {
        int poll_rc = poll(&listen_poll, 1, 500);
        if (poll_rc < 0) {
            if (errno == EINTR) continue;
            std::this_thread::sleep_for(std::chrono::milliseconds(50));
            continue;
        }
        if (poll_rc == 0 || !(listen_poll.revents & POLLIN)) {
            g_accept_heartbeat.store(static_cast<long long>(std::time(nullptr)), std::memory_order_relaxed);
            continue;
        }
        sockaddr_in cli{};
        socklen_t cl = sizeof(cli);
        int fd = accept(server_fd, reinterpret_cast<sockaddr*>(&cli), &cl);
        if (fd < 0) {
            if (errno == EINTR) continue;
            if (errno == EAGAIN || errno == EWOULDBLOCK) {
                g_accept_heartbeat.store(static_cast<long long>(std::time(nullptr)), std::memory_order_relaxed);
                continue;
            }
            if (errno == EMFILE || errno == ENFILE) {
                const long long now = static_cast<long long>(std::time(nullptr));
                long long last = g_last_emfile_log.load(std::memory_order_relaxed);
                if (now - last >= 5 &&
                    g_last_emfile_log.compare_exchange_strong(last, now, std::memory_order_relaxed)) {
                    const char msg[] = "challenge_guard: accept failed, file descriptor limit reached\n";
                    const ssize_t ignored = ::write(STDERR_FILENO, msg, sizeof(msg) - 1);
                    (void)ignored;
                }
                std::this_thread::sleep_for(std::chrono::milliseconds(50));
                continue;
            }
            std::this_thread::sleep_for(std::chrono::milliseconds(20));
            continue;
        }
        g_accept_heartbeat.store(static_cast<long long>(std::time(nullptr)), std::memory_order_relaxed);
        timeval rcv_tv{};
        rcv_tv.tv_sec = kClientReadTimeoutSec;
        timeval snd_tv{};
        snd_tv.tv_sec = kClientWriteTimeoutSec;
        (void)setsockopt(fd, SOL_SOCKET, SO_RCVTIMEO, &rcv_tv, sizeof(rcv_tv));
        (void)setsockopt(fd, SOL_SOCKET, SO_SNDTIMEO, &snd_tv, sizeof(snd_tv));
        int nodelay = 1;
        (void)setsockopt(fd, IPPROTO_TCP, TCP_NODELAY, &nodelay, sizeof(nodelay));
        char ipbuf[INET_ADDRSTRLEN] = {0};
        inet_ntop(AF_INET, &cli.sin_addr, ipbuf, sizeof(ipbuf));
        std::string rip = ipbuf[0] ? ipbuf : "127.0.0.1";

        bool queued = false;
        {
            std::lock_guard<std::mutex> lock(g_client_queue_mu);
            if (g_client_queue.size() < kMaxQueuedClients) {
                g_client_queue.push(AcceptedClient{fd, rip});
                queued = true;
            }
        }
        if (queued) {
            g_client_queue_cv.notify_one();
        } else {
            close(fd);
        }
    }

    close(server_fd);
    g_client_queue_cv.notify_all();
    for (auto& worker : workers) {
        if (worker.joinable()) worker.join();
    }
    return 0;
}
