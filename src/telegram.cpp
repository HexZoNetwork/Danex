#include "telegram.h"
#include "logger.h"
#include "db_guard.h"
#include <curl/curl.h>
#include <sstream>
#include <iomanip>
#include <cstring>
#include <ctime>
#include <chrono>
#include <algorithm>
#include <cstdlib>
#include <cctype>
#include <limits>
#include <thread>
#include <fstream>
#include <cstdio>
#include <sys/stat.h>

namespace {
bool offline_mode_enabled() {
    const char* v = std::getenv("HEXGR_OFFLINE");
    if (!v) return false;
    std::string s = v;
    std::transform(s.begin(), s.end(), s.begin(), [](unsigned char c) { return (char)std::tolower(c); });
    return s == "1" || s == "true" || s == "yes" || s == "on";
}

std::string json_id_str(const json& value) {
    if (value.is_string()) return value.get<std::string>();
    if (value.is_number_integer()) return std::to_string(value.get<long long>());
    if (value.is_number_unsigned()) return std::to_string(value.get<unsigned long long>());
    if (value.is_number_float()) return std::to_string(static_cast<long long>(value.get<double>()));
    return "";
}

std::string normalize_username(const std::string& raw) {
    std::string s = raw;
    if (!s.empty() && s[0] == '@') s.erase(s.begin());
    std::transform(s.begin(), s.end(), s.begin(), [](unsigned char c) { return (char)std::tolower(c); });
    return s;
}

std::string message_text(const json& message) {
    if (message.contains("text") && message["text"].is_string()) {
        return message["text"].get<std::string>();
    }
    return "";
}

std::string command_name(const std::string& text) {
    std::string first = text.substr(0, text.find_first_of(" \t\r\n"));
    std::string::size_type at = first.find('@');
    if (at != std::string::npos) first = first.substr(0, at);
    return normalize_username(first);
}
}

TelegramBot::TelegramBot() {}

void TelegramBot::init(const std::string& t, const std::string& cid, const std::string& oid,
                       const std::string& ch, const std::string& rep,
                       const std::string& cr, const std::string& owner_username,
                       const std::string& config_path) {
    token = t;
    chat_id = cid;
    owner_id = oid;
    this->owner_username = normalize_username(owner_username);
    channel = ch;
    report_channel = rep;
    creator = cr;
    config_path_ = config_path;
}

size_t TelegramBot::write_callback(void* contents, size_t size, size_t nmemb, std::string* output) {
    size_t total = size * nmemb;
    output->append((char*)contents, total);
    return total;
}

json TelegramBot::call_api(const std::string& method, const json& payload, long timeout_seconds) {
    json result;
    if (offline_mode_enabled()) {
        result["ok"] = false;
        result["error"] = "offline mode";
        return result;
    }
    if (token.empty()) {
        result["ok"] = false;
        result["error"] = "telegram token missing";
        return result;
    }

    CURL* curl = curl_easy_init();
    if (!curl) {
        result["ok"] = false;
        result["error"] = "curl init failed";
        return result;
    }

    std::string url = "https://api.telegram.org/bot" + token + "/" + method;
    std::string body = payload.dump();
    std::string response;

    struct curl_slist* headers = nullptr;
    headers = curl_slist_append(headers, "Content-Type: application/json");

    curl_easy_setopt(curl, CURLOPT_URL, url.c_str());
    curl_easy_setopt(curl, CURLOPT_POST, 1L);
    curl_easy_setopt(curl, CURLOPT_HTTPHEADER, headers);
    curl_easy_setopt(curl, CURLOPT_POSTFIELDS, body.c_str());
    curl_easy_setopt(curl, CURLOPT_POSTFIELDSIZE, static_cast<long>(body.size()));
    curl_easy_setopt(curl, CURLOPT_TIMEOUT, timeout_seconds);
    curl_easy_setopt(curl, CURLOPT_CONNECTTIMEOUT, 10L);
    curl_easy_setopt(curl, CURLOPT_SSL_VERIFYPEER, 1L);
    curl_easy_setopt(curl, CURLOPT_SSL_VERIFYHOST, 2L);
    curl_easy_setopt(curl, CURLOPT_WRITEFUNCTION, write_callback);
    curl_easy_setopt(curl, CURLOPT_WRITEDATA, &response);

    CURLcode rc = curl_easy_perform(curl);
    long status = 0;
    curl_easy_getinfo(curl, CURLINFO_RESPONSE_CODE, &status);
    curl_slist_free_all(headers);
    curl_easy_cleanup(curl);

    if (rc != CURLE_OK) {
        result["ok"] = false;
        result["error"] = std::string(curl_easy_strerror(rc));
        return result;
    }
    result["http_status"] = status;
    try {
        json parsed = json::parse(response);
        if (parsed.is_object()) {
            result = parsed;
            result["http_status"] = status;
        } else {
            result["ok"] = false;
            result["error"] = "unexpected telegram response";
        }
    } catch (...) {
        result["ok"] = false;
        result["error"] = "invalid telegram json";
        result["body"] = response.substr(0, 400);
    }
    return result;
}

bool TelegramBot::send_html_message(const std::string& message) {
    return send_html_message_to(chat_id, message);
}

bool TelegramBot::send_html_message_to(const std::string& target_chat_id,
                                       const std::string& message) {
    if (target_chat_id.empty()) return false;
    json payload;
    payload["chat_id"] = target_chat_id;
    payload["text"] = message.substr(0, 4096);
    payload["parse_mode"] = "HTML";
    payload["disable_web_page_preview"] = true;
    json res = call_api("sendMessage", payload, 15L);
    if (!res.value("ok", false)) {
        logger.warn("Telegram sendMessage(HTML) failed: " +
                    res.value("error", res.dump().substr(0, 200)));
        return false;
    }
    return true;
}

bool TelegramBot::send_report_message(const std::string& message) {
    const std::string& target = report_channel.empty() ? chat_id : report_channel;
    return send_html_message_to(target, message);
}

bool TelegramBot::owner_configured() const {
    if (!owner_username.empty()) return true;
    if (!normalize_username(creator).empty()) return true;
    if (owner_id.empty()) return false;
    if (!std::all_of(owner_id.begin(), owner_id.end(), [](unsigned char c) { return std::isdigit(c); })) {
        return false;
    }
    return owner_id != "0";
}

bool TelegramBot::send_owner_message(const std::string& message) {
    if (!owner_configured()) {
        logger.warn("Telegram owner_id is not configured; refusing to deliver owner-only content");
        return false;
    }
    return send_html_message_to(owner_id, message);
}

long long TelegramBot::send_plain_message_to(const std::string& target_chat_id,
                                             const std::string& message) {
    if (target_chat_id.empty()) return 0;
    json payload;
    payload["chat_id"] = target_chat_id;
    payload["text"] = message.substr(0, 4096);
    payload["disable_web_page_preview"] = true;
    json res = call_api("sendMessage", payload, 15L);
    if (!res.value("ok", false)) {
        logger.warn("Telegram sendMessage failed: " + res.value("error", res.dump().substr(0, 200)));
        return 0;
    }
    if (res.contains("result") && res["result"].is_object() &&
        res["result"].contains("message_id")) {
        return res["result"]["message_id"].get<long long>();
    }
    return 0;
}

bool TelegramBot::edit_plain_message(const std::string& target_chat_id, long long message_id,
                                     const std::string& message) {
    if (target_chat_id.empty() || message_id <= 0) return false;
    json payload;
    payload["chat_id"] = target_chat_id;
    payload["message_id"] = message_id;
    payload["text"] = message.substr(0, 4096);
    payload["disable_web_page_preview"] = true;
    json res = call_api("editMessageText", payload, 15L);
    if (res.value("ok", false)) return true;
    std::string error = res.value("error", "");
    std::string description = res.contains("description") && res["description"].is_string()
                                  ? res["description"].get<std::string>() : "";
    if (description.find("message is not modified") != std::string::npos) return true;
    if (!description.empty()) {
        logger.warn("Telegram editMessageText failed: " + description.substr(0, 200));
    } else {
        logger.warn("Telegram editMessageText failed: " + error);
    }
    return false;
}

bool TelegramBot::delete_message(const std::string& target_chat_id, long long message_id) {
    json payload;
    payload["chat_id"] = target_chat_id;
    payload["message_id"] = message_id;
    return call_api("deleteMessage", payload, 15L).value("ok", false);
}

bool TelegramBot::send_chat_action(const std::string& target_chat_id, const std::string& action) {
    json payload;
    payload["chat_id"] = target_chat_id;
    payload["action"] = action;
    return call_api("sendChatAction", payload, 10L).value("ok", false);
}

json TelegramBot::get_updates(long long offset, int timeout_seconds) {
    json payload;
    payload["offset"] = offset;
    payload["timeout"] = timeout_seconds;
    payload["allowed_updates"] = json::array({"message", "channel_post"});
    return call_api("getUpdates", payload, static_cast<long>(timeout_seconds) + 15L);
}

void TelegramBot::set_message_handler(MessageHandler handler) {
    message_handler_ = std::move(handler);
}

void TelegramBot::start_polling() {
    if (token.empty()) {
        logger.warn("Telegram polling disabled: token is not configured");
        return;
    }
    resolve_owner_id();
    if (!owner_configured()) {
        logger.warn("Telegram polling disabled: owner_id/owner_username is not configured");
        return;
    }
    if (polling_.exchange(true)) return;
    poll_thread_ = std::thread([this]() { poll_loop(); });
    logger.info("Telegram owner command polling started");
    send_owner_message("🛡️ <b>HexGR owner chat online</b>\nSend /status or any instruction.");
}

void TelegramBot::stop_polling() {
    if (!polling_.exchange(false)) return;
    if (poll_thread_.joinable()) poll_thread_.join();
    logger.info("Telegram owner command polling stopped");
}

void TelegramBot::resolve_owner_id() {
    if (owner_username.empty()) return;
    json payload;
    payload["chat_id"] = "@" + owner_username;
    json res = call_api("getChat", payload, 15L);
    if (!res.value("ok", false)) {
        logger.warn("Telegram owner username lookup failed for @" + owner_username + ": " +
                    res.value("error", res.dump().substr(0, 160)));
        return;
    }
    if (!res.contains("result") || !res["result"].is_object()) return;
    std::string resolved = json_id_str(res["result"].value("id", json()));
    if (resolved.empty()) return;
    if (resolved != owner_id) {
        owner_id = resolved;
        logger.info("Telegram owner id resolved from @" + owner_username);
    } else {
        logger.info("Telegram owner username verified against configured id");
    }
}

bool TelegramBot::sender_is_owner(const std::string& from_id, const std::string& username) const {
    if (!owner_id.empty() && from_id == owner_id) return true;
    std::string normalized = normalize_username(username);
    if (!owner_username.empty() && normalized == owner_username) return true;
    if (!creator.empty() && normalized == normalize_username(creator)) return true;
    return false;
}

bool TelegramBot::persist_owner_id(const std::string& id, const std::string& username) {
    if (config_path_.empty()) {
        logger.warn("Telegram owner id not persisted: config path unknown");
        return false;
    }
    try {
        std::ifstream in(config_path_);
        if (!in) return false;
        json cfg;
        in >> cfg;
        in.close();
        cfg["telegram"]["owner_id"] = id;
        if (!username.empty()) cfg["telegram"]["owner_username"] = username;
        std::string tmp = config_path_ + ".tmp";
        {
            std::ofstream out(tmp, std::ios::trunc);
            if (!out) return false;
            out << cfg.dump(2) << "\n";
            if (!out) return false;
        }
        chmod(tmp.c_str(), 0640);
        if (std::rename(tmp.c_str(), config_path_.c_str()) != 0) {
            std::remove(tmp.c_str());
            return false;
        }
        return true;
    } catch (const std::exception& e) {
        logger.warn(std::string("Telegram owner id persist failed: ") + e.what());
        return false;
    }
}

void TelegramBot::poll_loop() {
    long long offset = 0;
    int failures = 0;
    while (polling_.load()) {
        json res = get_updates(offset, 20);
        if (!res.value("ok", false)) {
            failures++;
            if (failures == 1 || failures % 10 == 0) {
                logger.warn("Telegram getUpdates failed (" + std::to_string(failures) + "): " +
                            res.value("error", res.dump().substr(0, 160)));
            }
            for (int i = 0; i < 3 && polling_.load(); ++i) {
                std::this_thread::sleep_for(std::chrono::seconds(1));
            }
            continue;
        }
        failures = 0;
        if (!res.contains("result") || !res["result"].is_array()) continue;
        for (const auto& update : res["result"]) {
            if (!update.is_object()) continue;
            if (update.contains("update_id") && update["update_id"].is_number()) {
                long long id = update["update_id"].get<long long>();
                if (id >= offset) offset = id + 1;
            }
            const json* message = nullptr;
            bool channel_post = false;
            if (update.contains("message") && update["message"].is_object()) {
                message = &update["message"];
            } else if (update.contains("channel_post") && update["channel_post"].is_object()) {
                message = &update["channel_post"];
                channel_post = true;
            } else {
                continue;
            }
            if (!message->contains("chat") || !(*message)["chat"].is_object()) continue;
            std::string chat = json_id_str((*message)["chat"].value("id", json()));
            if (chat.empty()) continue;
            std::string chat_type;
            if ((*message)["chat"].contains("type") && (*message)["chat"]["type"].is_string()) {
                chat_type = (*message)["chat"]["type"].get<std::string>();
            }
            std::string text = message_text(*message);
            std::string from_id;
            std::string username;
            if (message->contains("from") && (*message)["from"].is_object()) {
                const json& from = (*message)["from"];
                from_id = json_id_str(from.value("id", json()));
                if (from.contains("username") && from["username"].is_string()) {
                    username = from["username"].get<std::string>();
                }
            }
            std::string cmd = command_name(text);
            if (cmd == "/id" || cmd == "/whoami") {
                std::string reply = "🆔 id: " + from_id +
                                    "\n👤 username: " + (username.empty() ? "(none)" : "@" + username) +
                                    "\n💬 chat: " + chat + (channel_post ? " (channel)" : "") +
                                    "\n🔑 owner match: " +
                                    (sender_is_owner(from_id, username) ? "yes" : "no");
                send_plain_message_to(chat, reply);
                continue;
            }
            if (cmd == "/configure") {
                if (chat_type != "private") {
                    send_plain_message_to(chat, "⚠️ Run /configure in a private chat with the bot.");
                    continue;
                }
                std::string creator_name = normalize_username(creator);
                if (creator_name.empty() || username.empty() ||
                    normalize_username(username) != creator_name) {
                    send_plain_message_to(chat, "⛔ Only @" + creator_name +
                                                " can configure the owner.\nYour id: " + from_id +
                                                "\nYour username: " +
                                                (username.empty() ? "(none)" : "@" + username));
                    continue;
                }
                owner_id = from_id;
                owner_username = normalize_username(username);
                bool saved = persist_owner_id(owner_id, owner_username);
                send_plain_message_to(chat, "✅ Owner configured: id " + owner_id +
                                            "\nUsername: @" + owner_username +
                                            (saved ? "\nSaved to config." : "\nWarning: config save failed."));
                logger.info("Telegram owner configured via /configure (id " + owner_id + ")");
                continue;
            }
            if (channel_post) {
                logger.info("Telegram channel post ignored (chat " + chat + ")");
                continue;
            }
            if (from_id.empty()) continue;
            if (!sender_is_owner(from_id, username)) {
                logger.info("Telegram non-owner message ignored (id " + from_id +
                            ", username " + (username.empty() ? "(none)" : "@" + username) + ")");
                continue;
            }
            long long msg_date = 0;
            if (message->contains("date") && (*message)["date"].is_number()) {
                msg_date = (*message)["date"].get<long long>();
            }
            if (msg_date > 0 && std::time(nullptr) - msg_date > 900) {
                logger.info("Telegram stale owner command skipped");
                continue;
            }
            long long message_id = 0;
            if (message->contains("message_id") && (*message)["message_id"].is_number()) {
                message_id = (*message)["message_id"].get<long long>();
            }
            if (text.empty()) {
                send_plain_message_to(chat, "⚠️ Only text commands are supported right now.");
                continue;
            }
            logger.info("Telegram owner command received (" + std::to_string(text.size()) + " chars)");
            if (message_handler_) message_handler_(chat, message_id, text);
        }
    }
}

void TelegramBot::notify_startup() {
    std::ostringstream msg;
    msg << "🛡️ HEXGR\n"
        << "🚨 SYSTEM STARTED\n"
        << "⏱️ " << std::time(nullptr) << "\n"
        << "━━━━━━━━━━━━━━━━━━━\n\n"
        << "👤 Creator: " << creator << "\n"
        << "📢 Channel: " << channel << "\n"
        << "📢 Report: " << report_channel;

    send_html_message(msg.str());
}

TelegramBot bot;
