<?php

namespace Pterodactyl\Services\PteroProtect;

use Illuminate\Http\Request;
use Illuminate\Support\Facades\Log;
use Illuminate\Support\Facades\RateLimiter;

class ActionGuardService
{
    /**
     * @return array{ok:bool,message:string,breakglass:bool}
     */
    public function check(Request $request, string $action, string $target, string $phrase): array
    {
        if (!(bool) config('pteroprotect.action_guard.enabled', true)) {
            return ['ok' => true, 'message' => 'Action guard disabled.', 'breakglass' => false];
        }

        $risky = (array) config('pteroprotect.action_guard.actions', ['quarantine.delete', 'reboot', 'cleanup']);
        if (!in_array($action, $risky, true)) {
            return ['ok' => true, 'message' => 'Action is not guarded.', 'breakglass' => false];
        }

        $user = $request->user();
        $actor = (int) ($user?->id ?? 0);
        $key = 'danex-action-guard:' . sha1($actor . '|' . $action . '|' . $target);
        $limit = max(1, (int) config('pteroprotect.action_guard.attempts_per_minute', 6));
        if (RateLimiter::tooManyAttempts($key, $limit)) {
            return ['ok' => false, 'message' => 'Too many guarded action attempts. Wait a minute.', 'breakglass' => false];
        }
        RateLimiter::hit($key, 60);

        $reason = trim((string) $request->input('guard_reason', ''));
        if (mb_strlen($reason) < 10) {
            return ['ok' => false, 'message' => 'Action guard needs a reason of at least 10 characters.', 'breakglass' => false];
        }

        $breakglass = trim((string) $request->input('guard_breakglass', ''));
        if ($breakglass !== '') {
            $expected = (string) config('pteroprotect.action_guard.breakglass_code', '');
            if ($expected === '' || !hash_equals($expected, $breakglass)) {
                return ['ok' => false, 'message' => 'Break-glass code is invalid.', 'breakglass' => false];
            }
            Log::warning('Danex action guard break-glass used', [
                'actor' => $actor,
                'action' => $action,
                'target' => $target,
                'reason' => $reason,
            ]);

            return ['ok' => true, 'message' => 'Break-glass accepted.', 'breakglass' => true];
        }

        $provided = trim((string) $request->input('guard_confirm', ''));
        if ($provided === '' || !hash_equals($phrase, $provided)) {
            return ['ok' => false, 'message' => 'Type ' . $phrase . ' to confirm this action.', 'breakglass' => false];
        }

        Log::info('Danex action guard approved', [
            'actor' => $actor,
            'action' => $action,
            'target' => $target,
            'reason' => $reason,
        ]);

        return ['ok' => true, 'message' => 'Action guard approved.', 'breakglass' => false];
    }
}
