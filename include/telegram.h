#ifndef TELEGRAM_H
#define TELEGRAM_H

#include <atomic>
#include <functional>
#include <string>
#include <thread>
#include <curl/curl.h>
#include "db_guard.h"
#include "nlohmann/json.hpp"

using json = nlohmann::json;

class TelegramBot {
public:
    using MessageHandler = std::function<void(const std::string& chat_id,
                                              long long message_id,
                                              const std::string& text)>;

private:
    std::string token;
    std::string chat_id;
    std::string owner_id;
    std::string owner_username;
    std::string channel;
    std::string report_channel;
    std::string creator;
    std::string config_path_;

    std::atomic<bool> polling_{false};
    std::thread poll_thread_;
    MessageHandler message_handler_;

    static size_t write_callback(void* contents, size_t size, size_t nmemb, std::string* output);

public:
    TelegramBot();

    void init(const std::string& t, const std::string& cid, const std::string& oid,
              const std::string& ch, const std::string& rep,
              const std::string& cr, const std::string& owner_username = "",
              const std::string& config_path = "");

    bool send_html_message(const std::string& message);
    bool send_report_message(const std::string& message);
    bool send_owner_message(const std::string& message);
    bool owner_configured() const;

    long long send_plain_message_to(const std::string& target_chat_id, const std::string& message);
    bool edit_plain_message(const std::string& target_chat_id, long long message_id,
                            const std::string& message);
    bool delete_message(const std::string& target_chat_id, long long message_id);
    bool send_chat_action(const std::string& target_chat_id, const std::string& action);
    json get_updates(long long offset, int timeout_seconds);

    void set_message_handler(MessageHandler handler);
    void start_polling();
    void stop_polling();

    void notify_startup();

private:
    bool send_html_message_to(const std::string& target_chat_id, const std::string& message);
    json call_api(const std::string& method, const json& payload, long timeout_seconds);
    void poll_loop();
    void resolve_owner_id();
    bool sender_is_owner(const std::string& from_id, const std::string& username) const;
    bool persist_owner_id(const std::string& id, const std::string& username);
};

extern TelegramBot bot;

#endif
