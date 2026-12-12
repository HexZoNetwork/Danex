<?php

use Illuminate\Http\Request;
use Illuminate\Support\Facades\Cache;
use Illuminate\Support\Facades\Cookie;
use Illuminate\Support\Facades\Route;
use Pterodactyl\Http\Controllers\Base;
use Pterodactyl\Http\Middleware\RequireTwoFactorAuthentication;
use Pterodactyl\Support\Security\PteroProtectClearanceToken;

Route::get('/', [Base\IndexController::class, 'index'])->name('index')->fallback();
Route::get('/account', [Base\IndexController::class, 'index'])
    ->withoutMiddleware(RequireTwoFactorAuthentication::class)
    ->name('account');

Route::get('/locales/locale.json', Base\LocaleController::class)
    ->withoutMiddleware(['auth', RequireTwoFactorAuthentication::class])
    ->where('namespace', '.*');

Route::get('/__pteroprotect/session/clearance-error', function (Request $request) {
    $rd = safePteroProtectRedirect($request->query('rd', '/'));
    $resetUrl = '/__pteroprotect/session/reset-clearance?rd=' . rawurlencode($rd);
    $challengeUrl = '/__pteroprotect/challenge/page?rd=' . rawurlencode($rd);

    return response()->make(<<<HTML
<!doctype html>
<html lang="en">
<head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>DANEX Clearance Core</title>
    <style>
        :root { color-scheme: dark; --bg:#0a0908; --panel:#12110f; --panel2:#181613; --line:rgba(242,238,230,.16); --line-strong:rgba(242,238,230,.28); --text:#f2eee6; --muted:#b0aaa0; --dim:#857f75; --accent:#e8e2d6; --accent-ink:#0a0908; }
        * { box-sizing: border-box; }
        body { min-height:100vh; margin:0; display:grid; place-items:center; padding:22px; background:
            radial-gradient(circle at 50% 0%, rgba(242,238,230,.05), transparent 34rem),
            var(--bg); color:var(--text); font:14px/1.55 'IBM Plex Sans', ui-sans-serif, system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif; }
        .shell { width:min(560px, 100%); border:1px solid var(--line); border-radius:16px; background:var(--panel); box-shadow:0 24px 70px rgba(0,0,0,.5); overflow:hidden; }
        .top { display:flex; align-items:center; gap:14px; padding:18px 20px; border-bottom:1px solid var(--line); background:rgba(242,238,230,.025); }
        .mark { width:40px; height:40px; border:1px solid var(--line-strong); border-radius:10px; display:grid; place-items:center; background:var(--panel2); position:relative; overflow:hidden; }
        .mark:before { content:""; width:22px; height:2px; background:var(--accent); box-shadow:0 7px 0 var(--muted), 0 14px 0 rgba(242,238,230,.35); animation:mark 5.5s ease-in-out infinite; }
        h1 { margin:0; font-size:15px; letter-spacing:.05em; font-weight:600; }
        .sub { margin:2px 0 0; color:var(--muted); font-size:11px; letter-spacing:.12em; text-transform:uppercase; }
        .body { padding:22px 20px 20px; }
        .status { display:flex; align-items:center; gap:10px; color:var(--text); border:1px solid var(--line); border-radius:10px; background:rgba(232,226,214,.04); padding:11px 13px; margin-bottom:16px; }
        .dot { width:8px; height:8px; border-radius:999px; background:var(--accent); }
        p { margin:0 0 12px; color:var(--muted); }
        .actions { display:grid; grid-template-columns:1fr 1fr; gap:10px; margin-top:18px; }
        a { min-height:44px; display:inline-flex; align-items:center; justify-content:center; padding:0 16px; border-radius:10px; text-decoration:none; color:var(--text); font-weight:600; letter-spacing:.02em; transition:transform .16s ease, border-color .16s ease, background .16s ease; }
        .primary { background:var(--accent); border:1px solid var(--accent); color:var(--accent-ink); }
        .ghost { background:var(--panel2); border:1px solid var(--line-strong); }
        a:hover { transform:translateY(-1px); border-color:var(--accent); }
        @keyframes mark { 50% { transform:translateX(5px); opacity:.75; } }
        @media (prefers-reduced-motion: reduce) { .mark:before { animation:none; } a { transition:none; } }
        @media (max-width:520px) { .actions { grid-template-columns:1fr; } .shell { border-radius:12px; } }
    </style>
</head>
<body>
    <main class="shell" role="main">
        <section class="top">
            <div class="mark" aria-hidden="true"></div>
            <div>
                <h1>DANEX X EL7 Clearance Core</h1>
                <div class="sub">Session binding recovery</div>
            </div>
        </section>
        <section class="body">
            <div class="status"><span class="dot"></span><strong>I got clearance error</strong></div>
            <p>Your browser hit repeated verified clearance mismatches. Resetting clears the stale session binding and starts a clean challenge.</p>
            <p>This does not log you out unless your browser session is already invalid.</p>
            <div class="actions">
                <a class="primary" href="{$resetUrl}">Reset Clearance</a>
                <a class="ghost" href="{$challengeUrl}">Retry Challenge</a>
            </div>
        </section>
    </main>
</body>
</html>
HTML);
})->withoutMiddleware(RequireTwoFactorAuthentication::class);

Route::match(['GET', 'POST'], '/__pteroprotect/session/reset-clearance', function (Request $request) {
    $rd = safePteroProtectRedirect($request->input('rd', $request->query('rd', '/')));
    $sessionId = $request->hasSession() ? trim((string) $request->session()->getId()) : '';
    $ip = strtolower(trim(PteroProtectClearanceToken::clientIpForBinding($request)));

    if ($sessionId !== '') {
        Cache::forget('pteroprotect:session:bind:' . hash('sha256', $sessionId));
        Cache::forget('pteroprotect:session:rebind:' . hash('sha256', $sessionId));
        if ($ip !== '') {
            Cache::forget('pteroprotect:session:clearance_errors:' . hash('sha256', $sessionId . '|' . $ip));
        }
    }

    if ($ip !== '') {
        Cache::forget('pteroprotect:force_challenge:ip:' . hash('sha256', $ip));
    }

    Cookie::queue(Cookie::forget(PteroProtectClearanceToken::cookieName()));

    return redirect()->to('/__pteroprotect/challenge/page?rd=' . rawurlencode($rd));
})->withoutMiddleware(RequireTwoFactorAuthentication::class);

Route::get('/{react}', [Base\IndexController::class, 'index'])
    ->where('react', '^(?!(\/)?(api|auth|admin|daemon|frags)).+');

if (!function_exists('safePteroProtectRedirect')) {
    function safePteroProtectRedirect(mixed $rd): string
    {
        $rd = trim((string) $rd);
        if ($rd === '' || !str_starts_with($rd, '/') || str_starts_with($rd, '//')) {
            return '/';
        }

        if (str_contains($rd, "\n") || str_contains($rd, "\r")) {
            return '/';
        }

        return $rd;
    }
}
