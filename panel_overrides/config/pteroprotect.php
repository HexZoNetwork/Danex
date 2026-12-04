<?php

return [
    'action_guard' => [
        'enabled' => env('PTEROPROTECT_ACTION_GUARD_ENABLED', true),
        'actions' => ['quarantine.delete', 'reboot', 'cleanup'],
        'attempts_per_minute' => env('PTEROPROTECT_ACTION_GUARD_ATTEMPTS', 6),
        'breakglass_code' => env('PTEROPROTECT_ACTION_GUARD_BREAKGLASS', ''),
    ],
    'files' => [
        // Node uploads must verify the Wings TLS certificate by default.
        'verify_node_tls' => env('PTEROPROTECT_FILES_VERIFY_NODE_TLS', true),
    ],
    'paths' => [
        'volumes' => env('PTEROPROTECT_VOLUMES_PATH', '/var/lib/pterodactyl/volumes'),
        'home' => env('HEXGR_HOME', '/pteroprotect'),
        'action_restore' => env('PTEROPROTECT_ACTION_RESTORE', ''),
    ],
    'waf' => [
        'enabled' => env('PTEROPROTECT_WAF_ENABLED', true),
        'lockdown_flag' => env('PTEROPROTECT_LOCKDOWN_FLAG', '/pteroprotect/runtime/lockdown.json'),
        'mode_flag' => env('PTEROPROTECT_MODE_FLAG', '/pteroprotect/runtime/mode.json'),
        // Keep default log path aligned with fail2ban/check.sh expectations.
        'log_file' => env('PTEROPROTECT_WAF_LOG', '/var/log/pteroprotect/waf.log'),
        'structured_log_file' => env('PTEROPROTECT_WAF_STRUCTURED_LOG', '/pteroprotect/runtime/waf_events.jsonl'),

        'trust_private_ranges' => env('PTEROPROTECT_WAF_TRUST_PRIVATE_RANGES', false),
        'trust_private_proxy_ranges' => env('PTEROPROTECT_WAF_TRUST_PRIVATE_PROXY_RANGES', false),
        'trusted_proxy_cidrs' => env('PTEROPROTECT_WAF_TRUSTED_PROXY_CIDRS', ''),
        'trusted_ips' => [],
        'allow_header_bypass' => env('PTEROPROTECT_WAF_ALLOW_HEADER_BYPASS', false),

        'global_decay_seconds' => env('PTEROPROTECT_WAF_DECAY_SECONDS', 10),

        // Keep API compatibility for internal integrations that omit UA.
        'block_empty_agent_on_api' => false,
        'block_client_ip_spoof_headers' => true,
        'block_malformed_host_header' => true,
        'block_query_pipe_equals_pattern' => true,
        'max_query_pairs' => env('PTEROPROTECT_WAF_MAX_QUERY_PAIRS', 30),
        'max_query_length' => env('PTEROPROTECT_WAF_MAX_QUERY_LENGTH', 2048),
        'max_content_length' => env('PTEROPROTECT_WAF_MAX_CONTENT_LENGTH', 1048576),
        'allowed_methods' => ['GET', 'HEAD', 'POST', 'PUT', 'PATCH', 'DELETE', 'OPTIONS'],
        'max_header_count' => env('PTEROPROTECT_WAF_MAX_HEADER_COUNT', 80),
        'max_header_name_length' => env('PTEROPROTECT_WAF_MAX_HEADER_NAME_LENGTH', 80),
        'max_header_value_length' => env('PTEROPROTECT_WAF_MAX_HEADER_VALUE_LENGTH', 8192),
        'max_cookie_count' => env('PTEROPROTECT_WAF_MAX_COOKIE_COUNT', 40),
        'max_cookie_bytes' => env('PTEROPROTECT_WAF_MAX_COOKIE_BYTES', 8192),
        'block_headless_stealth' => true,
        // Can trigger false positives on NAT/shared-client traffic; keep opt-in.
        'fingerprint_cluster_limit_enabled' => env('PTEROPROTECT_WAF_FP_CLUSTER_ENABLED', false),
        'subject_limit_enabled' => env('PTEROPROTECT_WAF_SUBJECT_LIMIT_ENABLED', true),

        // High-confidence abusive automation markers only.
        'suspicious_user_agents' => [
            'sqlmap',
            'headlesschrome',
            'puppeteer',
            'playwright',
            'selenium',
            'phantomjs',
        ],
        'suspicious_path_patterns' => [
            '#(?:\.\./|\.\.\\\)#',
            '#(?:wp-admin|wp-login\.php|xmlrpc\.php)#i',
            '#(?:etc/passwd|/proc/self/environ)#i',
            '#(?:select.+from|union.+select|sleep\(|benchmark\()#i',
        ],
        'strict_lockdown_block_patterns' => [
            '#^api/application/#i',
        ],
        'emergency_block_patterns' => [
            '#^api/application/#i',
            '#^(?:|index\.php)$#i',
        ],
        'block_paths_in_emergency' => env('PTEROPROTECT_WAF_BLOCK_PATHS_IN_EMERGENCY', false),

        'mode_multipliers' => [
            'normal' => 1.0,
            'aggressive' => 0.55,
            'emergency' => 0.25,
        ],

        'auth_per_ip_limit' => 20,
        'auth_global_limit' => 80,

        'api_per_ip_limit' => 80,
        'api_global_limit' => 320,
        'api_subject_limit' => 120,
        'lockdown_api_per_ip_limit' => 20,
        'lockdown_api_global_limit' => 80,
        'lockdown_api_subject_limit' => 35,
        'rum_attack_cap_enabled' => true,
        'rum_attack_decay_seconds' => 5,
        'rum_attack_per_ip_limit' => 4,
        'rum_attack_global_limit' => 48,
        'danexc_status_soft_allow_enabled' => true,
        'danexc_status_soft_limit_per_ip' => 240,
        'danexc_status_soft_limit_per_session' => 480,
        'danexc_status_decay_seconds' => 10,

        'resource_per_ip_limit' => 700,
        'resource_global_limit' => 3200,
        'resource_subject_limit' => 900,
        'lockdown_resource_per_ip_limit' => 120,
        'lockdown_resource_global_limit' => 480,
        'lockdown_resource_subject_limit' => 180,

        'websocket_per_ip_limit' => 240,
        'websocket_global_limit' => 1600,
        'websocket_subject_limit' => 300,
        'lockdown_websocket_per_ip_limit' => 48,
        'lockdown_websocket_global_limit' => 260,
        'lockdown_websocket_subject_limit' => 70,

        'web_per_ip_limit' => 120,
        'web_global_limit' => 420,
        'web_subject_limit' => 180,
        'web_flood_guard_enabled' => true,
        'web_flood_decay_seconds' => 5,
        'web_flood_per_ip_limit' => 20,
        'web_flood_global_limit' => 240,
        'web_flood_root_per_ip_limit' => 10,
        'web_flood_root_global_limit' => 120,

        'challenge_cookie_name' => env('PTEROPROTECT_CHALLENGE_COOKIE', 'pp_clearance'),
        'resource_clearance_limit' => 3000,
        'lockdown_resource_clearance_limit' => 360,
        'api_clearance_limit' => 160,
        'lockdown_api_clearance_limit' => 30,

        'resource_fingerprint_cluster_limit' => 1600,
        'lockdown_resource_fingerprint_cluster_limit' => 360,
        'api_fingerprint_cluster_limit' => 320,
        'lockdown_api_fingerprint_cluster_limit' => 120,
        'websocket_fingerprint_cluster_limit' => 640,
        'lockdown_websocket_fingerprint_cluster_limit' => 200,
        'web_fingerprint_cluster_limit' => 360,
        'lockdown_web_fingerprint_cluster_limit' => 140,
    ],
    'resilience' => [
        'enabled' => env('PTEROPROTECT_RESILIENCE_ENABLED', true),
        'state_file' => env('PTEROPROTECT_RESILIENCE_STATE_FILE', '/pteroprotect/runtime/resilience_state.json'),
        'events_file' => env('PTEROPROTECT_RESILIENCE_EVENTS_FILE', '/pteroprotect/runtime/resilience_events.jsonl'),
        'poison_file' => env('PTEROPROTECT_RESILIENCE_POISON_FILE', '/pteroprotect/runtime/poison_fingerprints.json'),
        'replay_queue_file' => env('PTEROPROTECT_RESILIENCE_REPLAY_FILE', '/pteroprotect/runtime/replay_queue.jsonl'),
    ],
    'ai' => [
        'enabled' => env('PTEROPROTECT_AI_ENABLED', true),
        'gateway_url' => env('PTEROPROTECT_AI_GATEWAY_URL', 'http://127.0.0.1:18190'),
        'shared_secret' => env('PTEROPROTECT_AI_SHARED_SECRET', ''),
        'model' => env('PTEROPROTECT_AI_MODEL', 'deepseek-v4.1-flash-free'),
        'max_steps' => env('PTEROPROTECT_AI_MAX_STEPS', 150),
        'session_max_bytes' => env('PTEROPROTECT_AI_SESSION_MAX_BYTES', 524288000),
    ],
];
