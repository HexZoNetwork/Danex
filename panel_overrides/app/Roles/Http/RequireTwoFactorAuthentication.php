<?php

namespace Pterodactyl\Roles\Http;

use Illuminate\Support\Str;
use Illuminate\Http\Request;
use Prologue\Alerts\AlertsMessageBag;
use Pterodactyl\Exceptions\Http\TwoFactorAuthRequiredException;
use Pterodactyl\Http\Middleware\RequireTwoFactorAuthentication as Stock;
use Pterodactyl\Roles\Staff;

/*
 * When the panel requires 2FA for admins, staff count as admins too. Everything else is stock.
 */
class RequireTwoFactorAuthentication extends Stock
{
    public function __construct(private AlertsMessageBag $alerts)
    {
        parent::__construct($alerts);
    }

    public function handle(Request $request, \Closure $next): mixed
    {
        $user = $request->user();
        $uri = rtrim($request->getRequestUri(), '/') . '/';
        $staffWithout2fa = $user && Staff::isStaff($user) && !$user->root_admin && !$user->use_totp
            && (int) config('pterodactyl.auth.2fa_required') === self::LEVEL_ADMIN
            && !Str::startsWith($uri, ['/auth/'])
            && !Str::startsWith((string) $request->route()?->getName(), ['auth.', 'account.']);

        if (!$staffWithout2fa) {
            return parent::handle($request, $next);
        }
        if ($request->isJson() || Str::startsWith($uri, '/api/')) {
            throw new TwoFactorAuthRequiredException();
        }
        $this->alerts->danger(trans('auth.2fa_must_be_enabled'))->flash();

        return redirect()->to($this->redirectRoute);
    }
}
