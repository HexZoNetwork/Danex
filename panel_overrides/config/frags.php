<?php

$trustedKeys = [];
$rawTrustedKeys = env('DANEX_FRAGS_TRUSTED_KEYS');
if (is_string($rawTrustedKeys) && trim($rawTrustedKeys) !== '') {
    $decoded = json_decode($rawTrustedKeys, true);
    if (is_array($decoded) && !array_is_list($decoded)) {
        foreach ($decoded as $keyId => $publicKey) {
            if (is_string($keyId) && is_string($publicKey)) {
                $trustedKeys[$keyId] = $publicKey;
            }
        }
    }
}

return [
    'enabled' => env('DANEX_FRAGS_ENABLED', true),
    'path' => env('DANEX_FRAGS_PATH', 'frags'),
    'allow_uploads' => env('DANEX_FRAGS_ALLOW_UPLOADS', true),
    'require_signature' => env('DANEX_FRAGS_REQUIRE_SIGNATURE', false),
    'trusted_keys' => $trustedKeys,
    'backup_limit' => (int) env('DANEX_FRAGS_BACKUP_LIMIT', 5),
    'extract_max_mb' => (int) env('DANEX_FRAGS_EXTRACT_MAX_MB', 100),
    'max_files' => (int) env('DANEX_FRAGS_MAX_FILES', 5000),
    'php_lint' => env('DANEX_FRAGS_PHP_LINT', true),
    'registry_url' => env('DANEX_FRAGS_REGISTRY_URL'),
    'registry_path' => env('DANEX_FRAGS_REGISTRY_PATH', storage_path('app/frags/registry.json')),
];
