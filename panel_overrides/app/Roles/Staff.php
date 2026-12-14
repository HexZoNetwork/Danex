<?php

namespace Pterodactyl\Roles;

use Pterodactyl\Models\User;
use Illuminate\Support\Collection;

/*
 * What a user may do as staff. The Owner account (id 1), the Owner role and the Co-Owner role
 * have every permission. The Administrator role is delegated: it only acts through the explicit
 * permissions stored on the role and the ownership scoping in the admin middleware. The Freesir
 * role is a customer entitlement role, not staff access.
 */
final class Staff
{
    public static function role(User $user): ?Role
    {
        return $user->staff_role_id ? $user->getRelationValue('staffRole') : null;
    }

    public static function isOwner(User $user): bool
    {
        return (int) $user->id === 1;
    }

    public static function isUnrestrictedAdmin(User $user): bool
    {
        if (self::isOwner($user)) {
            return true;
        }

        $role = self::role($user);

        return $role !== null && ($role->isOwner() || $role->isCoOwner());
    }

    public static function isAdministrator(User $user): bool
    {
        return $user->root_admin || self::isUnrestrictedAdmin($user);
    }

    public static function isStaff(User $user): bool
    {
        if ($user->root_admin) {
            return true;
        }

        $role = self::role($user);

        return $role !== null && !$role->isFreesir();
    }

    /** Root admins, the Owner role and the Co-Owner role rank above every role; users without a role rank 0. */
    public static function rank(User $user): int
    {
        if ($user->root_admin || self::isUnrestrictedAdmin($user)) {
            return PHP_INT_MAX;
        }

        return self::role($user)?->rank ?? 0;
    }

    /** @return string[] */
    public static function permissions(User $user): array
    {
        if (self::isAdministrator($user)) {
            return Permissions::all();
        }

        return self::role($user)->permissions ?? [];
    }

    /** True when the user has at least one of the given permissions. */
    public static function can(User $user, string ...$permissions): bool
    {
        if (self::isAdministrator($user)) {
            return true;
        }

        return array_intersect($permissions, self::permissions($user)) !== [];
    }

    /** @param string[] $wanted @param string[] $held */
    public static function permissionsSubset(array $wanted, array $held): bool
    {
        return array_diff($wanted, $held) === [];
    }

    /** Whether the actor may view the role page: own role and every role below it. */
    public static function canViewRole(User $actor, Role $target): bool
    {
        if (self::isAdministrator($actor)) {
            return true;
        }

        $own = self::role($actor);

        return $own !== null
            && self::can($actor, 'roles.view')
            && ((int) $target->id === (int) $own->id || $target->rank < $own->rank);
    }

    /**
     * Whether the actor may update or delete a role. System roles are never editable and a role
     * can only manage roles ranked strictly below it whose permissions it already holds.
     */
    public static function canManageRole(User $actor, Role $target, string $permission = 'roles.update'): bool
    {
        if ($target->isProtected()) {
            return false;
        }
        if (!self::can($actor, $permission)) {
            return false;
        }
        if (self::isOwner($actor)) {
            return true;
        }

        $own = self::role($actor);
        if (!$own || (int) $target->id === (int) $own->id || $target->rank >= $own->rank) {
            return false;
        }

        return self::permissionsSubset($target->permissions ?? [], self::permissions($actor));
    }

    /** Whether the actor may create a role at this rank with these permissions. */
    public static function canCreateRole(User $actor, array $permissions, int $rank, ?Role $parent = null): bool
    {
        if (!self::can($actor, 'roles.create')) {
            return false;
        }
        if (self::isOwner($actor)) {
            return $rank < 255;
        }
        if ($actor->root_admin) {
            return $rank < 254;
        }

        $own = self::role($actor);
        if (!$own || $rank >= $own->rank || $rank >= 254) {
            return false;
        }
        if ($parent && (int) $parent->id !== (int) $own->id) {
            return false;
        }

        return self::permissionsSubset($permissions, self::permissions($actor));
    }

    /**
     * Roles the actor may hand to another user. Owner is never assignable; Administrator is
     * assignable by the owner only.
     *
     * @return Collection<int, Role>
     */
    public static function assignableRoles(User $actor): Collection
    {
        if (!self::can($actor, 'roles.assign')) {
            return collect();
        }

        $query = Role::query()->orderByDesc('rank');
        if (self::isOwner($actor)) {
            $query->where('alias', '!=', Role::OWNER_ALIAS);
        } else {
            $query->where('is_system', false);
            $own = self::role($actor);
            if ($own) {
                $query->where('rank', '<', $own->rank);
            } else {
                $query->whereRaw('1 = 0');
            }
        }

        return $query->get()
            ->filter(fn (Role $role) => self::canAssignRole($actor, $role))
            ->values();
    }

    public static function canAssignRole(User $actor, ?Role $role): bool
    {
        if (!self::can($actor, 'roles.assign')) {
            return false;
        }
        if ($role === null) {
            return true;
        }
        if ($role->isOwner()) {
            return false;
        }
        if ($role->isProtected()) {
            return self::isOwner($actor);
        }
        if (self::isOwner($actor) || $actor->root_admin) {
            return true;
        }

        $own = self::role($actor);
        if (!$own || $role->rank >= $own->rank) {
            return false;
        }

        return self::permissionsSubset($role->permissions ?? [], self::permissions($actor));
    }

    /** A role change must target somebody below the actor, never the actor or a root admin. */
    public static function canAssignRoleToUser(User $actor, User $target): bool
    {
        if ($actor->is($target) || $target->root_admin || self::isOwner($target)) {
            return false;
        }

        return self::canManage($actor, $target);
    }

    /**
     * Subuser permissions staff get on customer servers they neither own nor are a subuser of,
     * or null when their role gives no access.
     *
     * @return string[]|null
     */
    public static function serverPermissions(User $user): ?array
    {
        if ($user->root_admin || self::can($user, 'client.servers.control')) {
            return ['*'];
        }

        return self::can($user, 'client.servers.view') ? Permissions::CLIENT_READ : null;
    }

    /**
     * Whether $actor may edit or delete $target: root admins manage everyone, everyone manages
     * their own account, and staff manage users ranked below them.
     */
    public static function canManage(User $actor, User $target): bool
    {
        return $actor->root_admin || $actor->is($target) || self::rank($target) < self::rank($actor);
    }
}
