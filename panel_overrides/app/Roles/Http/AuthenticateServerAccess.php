<?php

namespace Pterodactyl\Roles\Http;

use Illuminate\Http\Request;
use Pterodactyl\Roles\Staff;
use Pterodactyl\Models\Server;
use Symfony\Component\HttpKernel\Exception\NotFoundHttpException;
use Pterodactyl\Exceptions\Http\Server\ServerStateConflictException;
use Pterodactyl\Http\Middleware\Api\Client\Server\AuthenticateServerAccess as Stock;

/*
 * Stock server access, plus staff whose role opens customer servers. What they may do there is
 * decided by the server policy and the permission service, like for a subuser.
 */
class AuthenticateServerAccess extends Stock
{
    public function handle(Request $request, \Closure $next): mixed
    {
        /** @var \Pterodactyl\Models\User $user */
        $user = $request->user();
        $server = $request->route()->parameter('server');

        if (!$server instanceof Server) {
            throw new NotFoundHttpException(trans('exceptions.api.resource_not_found'));
        }

        if ($user->id !== $server->owner_id && !$user->root_admin
            && !$server->subusers->contains('user_id', $user->id) && Staff::serverPermissions($user) === null) {
            throw new NotFoundHttpException(trans('exceptions.api.resource_not_found'));
        }

        try {
            $server->validateCurrentState();
        } catch (ServerStateConflictException $exception) {
            if (!$request->routeIs('api:client:server.view')) {
                if (($server->isSuspended() || $server->node->isUnderMaintenance()) && !$request->routeIs('api:client:server.resources')) {
                    throw $exception;
                }
                if (!$user->root_admin || !$request->routeIs($this->except)) {
                    throw $exception;
                }
            }
        }

        $request->attributes->set('server', $server);

        return $next($request);
    }
}
