#include "logger.h"
#include <iostream>
#include <chrono>
#include <iomanip>
#include <sstream>
#include <ctime>
#include <cstring>
#include <cctype>
#include <sys/stat.h>

namespace {
std::string redact_secret_text(const std::string& msg) {
    std::string out = msg;
    std::string lower = msg;
    for (char& c : lower) c = static_cast<char>(std::tolower(static_cast<unsigned char>(c)));
    static const char* keys[] = {
        "db_password", "password", "passwd", "api_key", "apikey", "secret",
        "token", "authorization", "bearer", "ptla_", "ptlc_", "ai_upstream_key"
    };
    for (const char* key : keys) {
        size_t pos = lower.find(key);
        while (pos != std::string::npos) {
            size_t key_len = std::strlen(key);
            size_t sep = lower.find_first_of("=:", pos + key_len);
            if (sep != std::string::npos && sep < pos + key_len + 16) {
                size_t start = sep + 1;
                while (start < out.size() && (out[start] == ' ' || out[start] == '"' || out[start] == '\'')) ++start;
                size_t end = out.find_first_of(" \t\r\n,;&\"'", start);
                if (end == std::string::npos) end = out.size();
                if (end > start + 3) {
                    out.replace(start, end - start, "[REDACTED]");
                    lower.replace(start, end - start, "[REDACTED]");
                }
            }
            pos = lower.find(key, pos + key_len);
        }
    }
    return out;
}

std::string sanitize_log_message(const std::string& msg) {
    std::string out;
    out.reserve(msg.size());
    for (unsigned char c : msg) {
        if (c == '\n' || c == '\r' || c == '\t') {
            out += ' ';
        } else if (c < 0x20 || c == 0x7f) {
            out += '?';
        } else {
            out += static_cast<char>(c);
        }
    }
    return redact_secret_text(out);
}
} // namespace

Logger::Logger() {}

Logger::~Logger() {
    if (log_file.is_open()) {
        log_file.close();
    }
}

void Logger::init(const std::string& path) {
    std::lock_guard<std::mutex> lock(mutex);
    log_file.open(path, std::ios::app);
    if (!log_file.is_open()) {
        std::cerr << "Failed to open log file: " << path << std::endl;
    } else {
        chmod(path.c_str(), 0640);
    }
}

std::string Logger::get_timestamp() {
    auto now = std::chrono::system_clock::now();
    auto in_time_t = std::chrono::system_clock::to_time_t(now);
    
    std::tm bt;
    localtime_r(&in_time_t, &bt);
    
    mktime(&bt);
    
    std::ostringstream oss;
    oss << std::put_time(&bt, "%H:%M:%S %Z");
    return oss.str();
}

void Logger::info(const std::string& msg) {
    std::string timestamp = get_timestamp();
    std::string safe = sanitize_log_message(msg);
    std::lock_guard<std::mutex> lock(mutex);
    std::cout << "[" << timestamp << "] [INFO] " << safe << std::endl;
    
    if (log_file.is_open()) {
        log_file << "[" << timestamp << "] [INFO] " << safe << std::endl;
        log_file.flush();
    }
}

void Logger::warn(const std::string& msg) {
    std::string timestamp = get_timestamp();
    std::string safe = sanitize_log_message(msg);
    std::lock_guard<std::mutex> lock(mutex);
    std::cout << "[" << timestamp << "] [WARN] " << safe << std::endl;
    
    if (log_file.is_open()) {
        log_file << "[" << timestamp << "] [WARN] " << safe << std::endl;
        log_file.flush();
    }
}

void Logger::error(const std::string& msg) {
    std::string timestamp = get_timestamp();
    std::string safe = sanitize_log_message(msg);
    std::lock_guard<std::mutex> lock(mutex);
    std::cout << "[" << timestamp << "] [ERROR] " << safe << std::endl;
    
    if (log_file.is_open()) {
        log_file << "[" << timestamp << "] [ERROR] " << safe << std::endl;
        log_file.flush();
    }
}

Logger logger;
