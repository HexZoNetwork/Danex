<?php

namespace Pterodactyl\Roles\Http;

use Illuminate\Http\Request;
use Pterodactyl\Roles\Staff;
use Pterodactyl\Roles\Permissions;
use Symfony\Component\HttpKernel\Exception\AccessDeniedHttpException;

/*
 * Replaces the stock admin middleware: root admins, the Owner role and the Co-Owner role pass
 * everywhere; other staff, including the delegated Administrator role, only where their role has
 * the route's permission. Routes without a permission stay closed to custom roles.
 */
class AdminAuthenticate
{
    // Where the "Admin" link sends staff who cannot open the overview.
    private const LANDING = [
        'servers.view' => 'admin.servers',
        'users.view' => 'admin.users',
        'nodes.view' => 'admin.nodes',
        'nests.view' => 'admin.nests',
        'settings.view' => 'admin.settings',
        Permissions::DANEXCOIN_ACCESS => 'admin.management.danexcoin.index',
        'api.view' => 'admin.api.index',
        'api.create' => 'admin.api.index',
        'api.delete' => 'admin.api.index',
    ];

    public function handle(Request $request, \Closure $next): mixed
    {
        $user = $request->user();
        if (!$user || !Staff::isStaff($user)) {
            throw new AccessDeniedHttpException();
        }

        if (Staff::isAdministrator($user)) {
            return $next($request);
        }

        if (!$user->root_admin) {
            $needed = Permissions::forRequest($request);
            if ($needed === null || !Staff::can($user, ...$needed)) {
                if ($request->routeIs('admin.index')) {
                    foreach (self::LANDING as $permission => $route) {
                        if (Staff::can($user, $permission)) {
                            return redirect()->route($route);
                        }
                    }
                }
                throw new AccessDeniedHttpException();
            }
        }

        return $next($request);
    }
}
