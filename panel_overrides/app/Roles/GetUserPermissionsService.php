<?php

namespace Pterodactyl\Roles;

use Pterodactyl\Models\User;
use Pterodactyl\Models\Server;
use Pterodactyl\Services\Servers\GetUserPermissionsService as Stock;

/*
 * What the frontend and Wings are told a user may do on a server: stock, plus the staff role.
 */
class GetUserPermissionsService extends Stock
{
    public function handle(Server $server, User $user): array
    {
        $permissions = parent::handle($server, $user);
        if (in_array('*', $permissions, true)) {
            return $permissions;
        }

        return array_values(array_unique(array_merge($permissions, Staff::serverPermissions($user) ?? [])));
    }
}
