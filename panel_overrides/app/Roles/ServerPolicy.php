<?php

namespace Pterodactyl\Roles;

use Pterodactyl\Models\User;
use Pterodactyl\Models\Server;
use Pterodactyl\Policies\ServerPolicy as Stock;

/*
 * Stock policy (root admin, owner, subuser), then the staff role's customer server permissions.
 */
class ServerPolicy extends Stock
{
    public function before(User $user, string $ability, Server $server): bool
    {
        if (parent::before($user, $ability, $server)) {
            return true;
        }
        $staff = Staff::serverPermissions($user) ?? [];

        return in_array('*', $staff, true) || in_array($ability, $staff, true);
    }
}
