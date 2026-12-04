#ifndef AI_OPERATOR_H
#define AI_OPERATOR_H

#include <atomic>
#include <condition_variable>
#include <deque>
#include <map>
#include <mutex>
#include <string>
#include <thread>
#include <vector>

#include "config.h"
#include "db_guard.h"
#include "nlohmann/json.hpp"

class AiOperator {
public:
    AiOperator();
    ~AiOperator();

    void init(const AiConfig& cfg);
    void start();
    void stop();

    void handle_owner_message(const std::string& chat_id, long long message_id,
                              const std::string& text);

private:
    struct ChatTask {
        std::string chat_id;
        long long message_id = 0;
        std::string text;
        unsigned long long generation = 0;
    };

    AiConfig cfg_;
    std::thread worker_;
    std::atomic<bool> running_{false};
    long long last_activity_id_ = 0;
    long long last_violation_id_ = 0;
    long long last_routine_scan_ = 0;
    std::atomic<long long> backoff_until_{0};
    bool backoff_logged_ = false;
    bool primed_ = false;
    std::deque<long long> action_times_;
    std::map<std::string, long long> cooldowns_;

    std::thread chat_worker_;
    std::atomic<bool> chat_running_{false};
    std::atomic<bool> chat_busy_{false};
    std::atomic<unsigned long long> chat_generation_{0};
    std::mutex chat_mutex_;
    std::condition_variable chat_cv_;
    std::deque<ChatTask> chat_queue_;
    nlohmann::json chat_history_ = nlohmann::json::array();

    void loop();
    void chat_loop();
    void run_once();
    void run_chat_turn(const ChatTask& task);
    void finish_chat_message(const ChatTask& task, const std::string& text);
    bool call_model(const json& messages, json& decision, std::string& error);
    bool summarize_text(const std::string& prompt, std::string& summary, std::string& error);
    bool maybe_compact(json& messages, const std::string& label);
    long long estimate_tokens(const json& messages);
    bool execute_action(const json& action, std::string& detail);
    json execute_tool(const json& decision, bool allow_actions = true);
    json run_subagent(const std::string& role, const std::string& focus, const json& snapshot);
    json build_snapshot(const std::vector<ServerActivityEntry>& activities,
                        const std::vector<ViolationEntry>& violations);
    bool action_allowed(const std::string& key);
    void record_action(const std::string& key);
    void report_action(const std::string& action, const std::string& target,
                       const std::string& reason, double confidence,
                       const std::string& detail);
};

extern AiOperator ai_operator;

#endif
