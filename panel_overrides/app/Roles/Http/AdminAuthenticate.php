<?php

namespace Pterodactyl\Roles\Http;

use Illuminate\Http\Request;
use Pterodactyl\Roles\Staff;
use Pterodactyl\Roles\Permissions;
use Symfony\Component\HttpKernel\Exception\AccessDeniedHttpException;

/*
 * Replaces the stock admin middleware: root admins pass everywhere, staff only where their role
 * has the route's permission. Routes without a permission stay root-only.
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
    ];

    public function handle(Request $request, \Closure $next): mixed
    {
        $user = $request->user();
        if (!$user || !Staff::isStaff($user)) {
            throw new AccessDeniedHttpException();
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
