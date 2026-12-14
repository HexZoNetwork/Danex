<?php

namespace Pterodactyl\Roles\Http;

use Illuminate\Http\Request;
use Illuminate\Http\RedirectResponse;
use Illuminate\Support\Facades\DB;
use Illuminate\Validation\Rule;
use Illuminate\Validation\ValidationException;
use Illuminate\View\View;
use Pterodactyl\Exceptions\DisplayException;
use Pterodactyl\Facades\Activity;
use Pterodactyl\Http\Controllers\Controller;
use Pterodactyl\Models\User;
use Pterodactyl\Roles\Permissions;
use Pterodactyl\Roles\Role;
use Pterodactyl\Roles\Staff;
use Prologue\Alerts\AlertsMessageBag;

/*
 * Roles are a hierarchy: a role can only create, edit, delete and hand out roles ranked below
 * itself, and only with permissions it already holds. Owner, Co-Owner and Administrator are built
 * in and immutable. Owner and Co-Owner carry every permission; Administrator is delegated through
 * ownership-scoped server and user management.
 */
class RolesController extends Controller
{
    public function __construct(private AlertsMessageBag $alert)
    {
    }

    public function index(Request $request): View
    {
        $actor = $request->user();
        $roles = Role::query()->visibleTo($actor)->withCount('users')->orderByDesc('rank')->get();

        $members = User::query()->with('staffRole')
            ->where(fn ($q) => $q->where('root_admin', true)->orWhereNotNull('staff_role_id'));
        if (!Staff::isOwner($actor) && !$actor->root_admin) {
            $members->where(function ($query) use ($actor) {
                $query->where('users.id', $actor->id)
                    ->orWhereHas('staffRole', fn ($q) => $q->where('rank', '<', Staff::rank($actor)));
            });
        }

        return view('admin.roles.index', [
            'roles' => $roles,
            'total' => count(Permissions::all()),
            'members' => $members->get()
                ->sortBy([fn (User $a, User $b) => [$b->root_admin, $b->staffRole?->rank] <=> [$a->root_admin, $a->staffRole?->rank], 'username'])
                ->values(),
            'canCreate' => Staff::can($actor, 'roles.create'),
            'canAssign' => Staff::can($actor, 'roles.assign'),
            'assignable' => Staff::assignableRoles($actor),
        ]);
    }

    public function create(Request $request): View
    {
        $actor = $request->user();
        abort_unless(Staff::can($actor, 'roles.create'), 403);

        return view('admin.roles.create', [
            'groups' => Permissions::GROUPS,
            'grantable' => Staff::permissions($actor),
            'parents' => Staff::isOwner($actor)
                ? Role::query()->where('alias', '!=', Role::OWNER_ALIAS)->orderByDesc('rank')->get()
                : collect(),
            'owner' => Staff::isOwner($actor),
            'rank' => Staff::isOwner($actor) ? 10 : max(1, min(253, (Staff::rank($actor) === PHP_INT_MAX ? 254 : Staff::rank($actor)) - 1)),
            'parent' => Staff::role($actor),
        ]);
    }

    public function store(Request $request): RedirectResponse
    {
        $actor = $request->user();
        abort_unless(Staff::can($actor, 'roles.create'), 403);

        $data = $request->validate([
            'name' => ['required', 'string', 'max:64', 'not_in:Owner,Co-Owner,Administrator', Rule::unique('staff_roles', 'name')],
            'alias' => ['required', 'string', 'max:64', 'regex:/^[a-z0-9][a-z0-9._-]{1,63}$/', Rule::unique('staff_roles', 'alias')],
            'rank' => ['nullable', 'integer', 'between:1,254'],
            'parent_id' => ['nullable', 'integer', Rule::exists('staff_roles', 'id')],
            'permissions' => 'array',
            'permissions.*' => ['string', Rule::in(Permissions::all())],
        ]);

        if (in_array($data['alias'], [Role::OWNER_ALIAS, Role::CO_OWNER_ALIAS, Role::ADMINISTRATOR_ALIAS], true)) {
            throw ValidationException::withMessages(['alias' => 'That alias is reserved.']);
        }

        $permissions = Permissions::withImplied(array_values(array_unique($data['permissions'] ?? [])));
        $parent = null;
        $rank = (int) ($data['rank'] ?? 10);

        if (Staff::isOwner($actor)) {
            if (!empty($data['parent_id'])) {
                $parent = Role::query()->findOrFail($data['parent_id']);
            }
        } else {
            $parent = Staff::role($actor);
            $rank = max(1, min(253, (Staff::rank($actor) === PHP_INT_MAX ? 254 : Staff::rank($actor)) - 1));
        }

        if ($parent && $rank >= $parent->rank) {
            throw ValidationException::withMessages(['rank' => 'The new role must rank below its parent role.']);
        }
        if (!Staff::canCreateRole($actor, $permissions, $rank, $parent)) {
            abort(403, 'You cannot create a role with those permissions or at that rank.');
        }

        $role = DB::transaction(function () use ($data, $permissions, $parent, $rank) {
            return Role::query()->create([
                'name' => $data['name'],
                'alias' => $data['alias'],
                'rank' => $rank,
                'parent_id' => $parent?->id,
                'is_system' => false,
                'permissions' => $permissions,
            ]);
        });

        Activity::event('admin:roles.create')->property('role', $role->id)->log();
        $this->alert->success("Created $role->name (#$role->id, $role->alias).")->flash();

        return redirect()->route('admin.roles.view', $role->id);
    }

    public function view(Request $request, int $role): View
    {
        $actor = $request->user();
        $role = Role::query()->withCount(['users', 'children'])->findOrFail($role);
        abort_unless(Staff::canViewRole($actor, $role), 403);

        return view('admin.roles.view', [
            'role' => $role,
            'groups' => Permissions::GROUPS,
            'grantable' => Staff::permissions($actor),
            'canEdit' => Staff::canManageRole($actor, $role, 'roles.update'),
            'canDelete' => Staff::canManageRole($actor, $role, 'roles.delete'),
        ]);
    }

    public function update(Request $request, int $role): RedirectResponse
    {
        $actor = $request->user();
        $role = Role::query()->findOrFail($role);
        abort_unless(Staff::canManageRole($actor, $role, 'roles.update'), 403);

        $data = $request->validate([
            'name' => ['required', 'string', 'max:64', Rule::unique('staff_roles', 'name')->ignore($role->id)],
            'permissions' => 'array',
            'permissions.*' => ['string', Rule::in(Permissions::all())],
        ]);

        $new = Permissions::withImplied(array_values(array_unique($data['permissions'] ?? [])));
        if (!Staff::permissionsSubset($new, Staff::permissions($actor))) {
            abort(403, 'A role cannot hold permissions you do not have.');
        }

        $added = array_values(array_diff($new, $role->permissions ?? []));
        $removed = array_values(array_diff($role->permissions ?? [], $new));
        $renamed = $data['name'] !== $role->name ? [$role->name, $data['name']] : null;

        if ($added || $removed || $renamed) {
            $role->update(['name' => $data['name'], 'permissions' => $new]);
            Activity::event('admin:roles.update')
                ->property(array_filter(['role' => $role->id, 'renamed' => $renamed, 'added' => $added, 'removed' => $removed]))
                ->log();
        }
        $this->alert->success("Saved $role->name.")->flash();

        return redirect()->route('admin.roles.view', $role->id);
    }

    public function destroy(Request $request, int $role): RedirectResponse
    {
        $actor = $request->user();
        $role = Role::query()->withCount(['users', 'children'])->findOrFail($role);
        abort_unless(Staff::canManageRole($actor, $role, 'roles.delete'), 403);

        if ($role->users_count > 0) {
            throw new DisplayException('Reassign this role\'s members before deleting it.');
        }
        if ($role->children_count > 0) {
            throw new DisplayException('Reassign or delete this role\'s subroles before deleting it.');
        }

        $id = $role->id;
        $name = $role->name;
        $role->delete();

        Activity::event('admin:roles.delete')->property('role', $id)->log();
        $this->alert->success("Deleted $name.")->flash();

        return redirect()->route('admin.roles');
    }

    public function assign(Request $request): RedirectResponse
    {
        $actor = $request->user();
        abort_unless(Staff::can($actor, 'roles.assign'), 403);

        $data = $request->validate([
            'user' => 'required|string|max:191',
            'role' => ['nullable', 'integer', Rule::exists('staff_roles', 'id')],
        ]);

        $user = User::query()->where('email', $data['user'])->orWhere('username', $data['user'])->first();
        if (!$user) {
            throw new DisplayException('There is no user with that email or username.');
        }
        if (!Staff::canAssignRoleToUser($actor, $user)) {
            abort(403, 'You cannot change that user\'s role.');
        }

        $role = empty($data['role']) ? null : Role::query()->findOrFail($data['role']);
        if (!Staff::canAssignRole($actor, $role)) {
            abort(403, 'You cannot assign that role.');
        }

        $user->forceFill(['staff_role_id' => $role?->id])->save();

        Activity::event('admin:roles.assign')->subject($user)->property('role', $role?->name)->log();
        $this->alert->success($role ? "$user->username is now $role->name." : "$user->username no longer has a role.")->flash();

        return redirect()->route('admin.roles');
    }
}
