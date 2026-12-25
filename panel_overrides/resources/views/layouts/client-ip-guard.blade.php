@php
    $ppClientIpGuardEnabled = false;
    foreach (['/pteroprotect/config.json', base_path('config.json')] as $ppClientIpConfigPath) {
        if (!is_file($ppClientIpConfigPath)) {
            continue;
        }
        $ppClientIpConfigRaw = @file_get_contents($ppClientIpConfigPath);
        if (!is_string($ppClientIpConfigRaw) || $ppClientIpConfigRaw === '') {
            continue;
        }
        $ppClientIpConfig = json_decode($ppClientIpConfigRaw, true);
        if (!is_array($ppClientIpConfig)) {
            continue;
        }
        $ppClientIpNetwork = $ppClientIpConfig['network'] ?? $ppClientIpConfig;
        if (is_array($ppClientIpNetwork) && array_key_exists('waf_challenge_enabled', $ppClientIpNetwork)) {
            $ppClientIpGuardEnabled = (bool) $ppClientIpNetwork['waf_challenge_enabled']
                && (bool) ($ppClientIpNetwork['real_ip_enabled'] ?? false);
            break;
        }
    }
@endphp
@if($ppClientIpGuardEnabled)
<script>
(function () {
    'use strict';

    var endpoint = 'https://api.ipify.org?format=json';
    var storageKey = 'pp_client_ip';
    var intervalMs = 30000;
    var resetPath = '/__pteroprotect/session/reset-clearance';
    var checking = false;

    function isSystemPath() {
        return window.location.pathname.indexOf('/__pteroprotect/') === 0;
    }

    function readStoredIp() {
        try {
            return window.localStorage.getItem(storageKey) || '';
        } catch (error) {
            return '';
        }
    }

    function storeIp(ip) {
        try {
            window.localStorage.setItem(storageKey, ip);
        } catch (error) {
            return;
        }
    }

    function forceClearanceReset() {
        if (isSystemPath()) {
            return;
        }
        var rd = window.location.pathname + window.location.search;
        window.location.replace(resetPath + '?rd=' + encodeURIComponent(rd));
    }

    function checkClientIp() {
        if (checking || isSystemPath()) {
            return;
        }
        if (document.visibilityState && document.visibilityState === 'hidden') {
            return;
        }
        if (typeof window.fetch !== 'function') {
            return;
        }

        checking = true;
        var controller = typeof AbortController === 'function' ? new AbortController() : null;
        var timer = controller ? window.setTimeout(function () { controller.abort(); }, 5000) : null;

        window.fetch(endpoint, {
            method: 'GET',
            mode: 'cors',
            cache: 'no-store',
            credentials: 'omit',
            referrerPolicy: 'no-referrer',
            signal: controller ? controller.signal : undefined
        }).then(function (response) {
            if (!response.ok) {
                throw new Error('ipify status ' + response.status);
            }
            return response.json();
        }).then(function (data) {
            var ip = String(data && data.ip ? data.ip : '').trim();
            if (!ip) {
                return;
            }
            var previous = readStoredIp();
            storeIp(ip);
            if (previous && previous !== ip) {
                forceClearanceReset();
            }
        }).catch(function () {
            return;
        }).then(function () {
            if (timer !== null) {
                window.clearTimeout(timer);
            }
            checking = false;
        });
    }

    window.addEventListener('load', checkClientIp);
    window.addEventListener('pageshow', checkClientIp);
    document.addEventListener('visibilitychange', function () {
        if (document.visibilityState === 'visible') {
            checkClientIp();
        }
    });
    window.setInterval(checkClientIp, intervalMs);
})();
</script>
@endif
