<?php

namespace Pterodactyl\Http\Controllers\Admin;

use Illuminate\Contracts\Translation\Translator;
use Illuminate\Http\RedirectResponse;
use Illuminate\Http\Request;
use Illuminate\Support\Collection;
use Illuminate\View\Factory as ViewFactory;
use Illuminate\View\View;
use Prologue\Alerts\AlertsMessageBag;
use Pterodactyl\Contracts\Repository\UserRepositoryInterface;
use Pterodactyl\Exceptions\DisplayException;
use Pterodactyl\Http\Controllers\Controller;
use Pterodactyl\Http\Requests\Admin\NewUserFormRequest;
use Pterodactyl\Http\Requests\Admin\UserFormRequest;
use Pterodactyl\Models\Model;
use Pterodactyl\Models\User;
use Pterodactyl\Roles\Role;
use Pterodactyl\Roles\Staff;
use Pterodactyl\Services\PteroProtect\AdminOwnershipService;
use Pterodactyl\Services\Users\UserCreationService;
use Pterodactyl\Services\Users\UserDeletionService;
use Pterodactyl\Services\Users\UserUpdateService;
use Pterodactyl\Traits\Helpers\AvailableLanguages;
use Spatie\QueryBuilder\QueryBuilder;
use Symfony\Component\HttpKernel\Exception\AccessDeniedHttpException;

class UserController extends Controller
{
    use AvailableLanguages;

    public function __construct(
        protected AlertsMessageBag $alert,
        protected UserCreationService $creationService,
        protected UserDeletionService $deletionService,
        protected Translator $translator,
        protected UserUpdateService $updateService,
        protected UserRepositoryInterface $repository,
        protected ViewFactory $view,
        protected AdminOwnershipService $ownership,
    ) {
    }

    public function index(Request $request): View
    {
        if (Staff::isUnrestrictedAdmin($request->user())) {
            $users = QueryBuilder::for(
                User::query()->select('users.*')
                    ->selectRaw('COUNT(DISTINCT(subusers.id)) as subuser_of_count')
                    ->selectRaw('COUNT(DISTINCT(servers.id)) as servers_count')
                    ->leftJoin('subusers', 'subusers.user_id', '=', 'users.id')
                    ->leftJoin('servers', 'servers.owner_id', '=', 'users.id')
                    ->groupBy('users.id')
            )
                ->allowedFilters(['username', 'email', 'uuid'])
                ->defaultSort('-root_admin')
                ->allowedSorts(['id', 'uuid'])
                ->paginate(50);
            $users->load('staffRole');

            return view('admin.users.index', ['users' => $users]);
        }

        $owned = $request->attributes->get('pteroprotect_owned_user_ids');
        if (!is_array($owned)) {
            $owned = $this->ownership->ownedIdsFor('users', (int) $request->user()->id);
        }
        $owned = $this->withCurrentUserId($owned, (int) $request->user()->id);

        $query = User::query()->select('users.*')
            ->selectRaw('COUNT(DISTINCT(subusers.id)) as subuser_of_count')
            ->selectRaw('COUNT(DISTINCT(servers.id)) as servers_count')
            ->leftJoin('subusers', 'subusers.user_id', '=', 'users.id')
            ->leftJoin('servers', 'servers.owner_id', '=', 'users.id')
            ->groupBy('users.id');

        if ($owned === []) {
            $query->whereRaw('1 = 0');
        } else {
            $query->whereIn('users.id', $owned);
        }

        $users = QueryBuilder::for($query)
            ->allowedFilters(['username', 'email', 'uuid'])
            ->defaultSort('-id')
            ->allowedSorts(['id', 'uuid'])
            ->paginate(50);
        $users->load('staffRole');

        return view('admin.users.index', ['users' => $users]);
    }

    public function create(): View
    {
        $actor = request()->user();

        return view('admin.users.new', [
            'languages' => $this->getAvailableLanguages(true),
            'roles' => Staff::assignableRoles($actor),
            'canAssignRole' => Staff::can($actor, 'roles.assign'),
        ]);
    }

    public function view(User $user): View
    {
        $this->denyIfNotOwned(request(), $user);

        $actor = request()->user();

        return view('admin.users.view', [
            'user' => $user,
            'languages' => $this->getAvailableLanguages(true),
            'roles' => Staff::assignableRoles($actor),
            'canAssignRole' => Staff::can($actor, 'roles.assign'),
        ]);
    }

    public function delete(Request $request, User $user): RedirectResponse
    {
        $this->denyIfNotOwned($request, $user);
        $this->denyIfNotRanked($request, $user);

        if ($request->user()->is($user)) {
            throw new DisplayException(__('admin/user.exceptions.delete_self'));
        }

        $this->deletionService->handle($user);
        $this->ownership->forget('users', (int) $user->id);

        return redirect()->route('admin.users');
    }

    public function store(NewUserFormRequest $request): RedirectResponse
    {
        if (!$request->user()->root_admin) {
            $request->merge(['root_admin' => false]);
        }

        $role = $this->resolveRole($request);
        if ($role) {
            $this->assertCanAssignRole($request->user(), $role);
        }

        $data = $request->normalize();

        $user = $this->creationService->handle($data);
        if ($role) {
            $user->forceFill(['staff_role_id' => $role->id])->save();
        }
        $this->ownership->remember('users', (int) $user->id, (int) $request->user()->id);

        $this->alert->success($this->translator->get('admin/user.notices.account_created'))->flash();

        return redirect()->route('admin.users.view', $user->id);
    }

    public function update(UserFormRequest $request, User $user): RedirectResponse
    {
        $this->denyIfNotOwned($request, $user);
        $this->denyIfNotRanked($request, $user);

        $roleProvided = $request->has('staff_role_id');
        $role = $roleProvided ? $this->resolveRole($request) : null;
        if ($roleProvided) {
            if (!Staff::canAssignRoleToUser($request->user(), $user)) {
                throw new AccessDeniedHttpException('You cannot change that user\'s role.');
            }
            $this->assertCanAssignRole($request->user(), $role);
        }

        $data = $request->normalize();
        if ((int) $user->id === 1 || !$request->user()->root_admin) {
            $data['root_admin'] = $user->root_admin;
        }

        $this->updateService
            ->setUserLevel(User::USER_LEVEL_ADMIN)
            ->handle($user, $data);

        if ($roleProvided) {
            $user->forceFill(['staff_role_id' => $role?->id])->save();
        }

        $this->alert->success(trans('admin/user.notices.account_updated'))->flash();

        return redirect()->route('admin.users.view', $user->id);
    }

    public function json(Request $request): Model|Collection
    {
        $query = User::query();
        if (Staff::isUnrestrictedAdmin($request->user())) {
            // primary admin and co-owners keep full access.
        } else {
            $owned = $request->attributes->get('pteroprotect_owned_user_ids');
            if (!is_array($owned)) {
                $owned = $this->ownership->ownedIdsFor('users', (int) $request->user()->id);
            }
            $owned = $this->withCurrentUserId($owned, (int) $request->user()->id);

            if ($owned === []) {
                $query->whereRaw('1 = 0');
            } else {
                $query->whereIn('id', $owned);
            }
        }

        $term = trim((string) (
            $request->query('query')
            ?? data_get($request->query('filter', []), 'email')
            ?? ''
        ));

        if ($term !== '') {
            $query->where(function ($builder) use ($term) {
                $like = '%' . $term . '%';
                $builder->where('email', 'like', $like)
                    ->orWhere('username', 'like', $like)
                    ->orWhere('name_first', 'like', $like)
                    ->orWhere('name_last', 'like', $like);
            });
        }

        if ($request->query('user_id')) {
            $user = $query->findOrFail($request->input('user_id'));
            // @phpstan-ignore-next-line property.notFound
            $user->md5 = md5(strtolower($user->email));

            return $user;
        }

        $users = $query->orderBy('email')->limit(25)->get();

        return $users->map(function ($item) {
            // @phpstan-ignore-next-line property.notFound
            $item->md5 = md5(strtolower($item->email));

            return $item;
        })->values();
    }

    private function resolveRole(Request $request): ?Role
    {
        $data = $request->validate([
            'staff_role_id' => ['nullable', 'integer', 'exists:staff_roles,id'],
        ]);

        return empty($data['staff_role_id']) ? null : Role::query()->findOrFail($data['staff_role_id']);
    }

    private function assertCanAssignRole(User $actor, ?Role $role): void
    {
        if (!Staff::can($actor, 'roles.assign') || ($role && !Staff::canAssignRole($actor, $role))) {
            throw new AccessDeniedHttpException('You cannot assign that role.');
        }
    }

    private function denyIfNotOwned(Request $request, User $user): void
    {
        if (Staff::isOwner($request->user())) {
            return;
        }
        if ((int) $user->id === 1) {
            throw new AccessDeniedHttpException('Primary admin account cannot be modified.');
        }
        if (Staff::isUnrestrictedAdmin($request->user())) {
            return;
        }
        if ((int) $request->user()->id === (int) $user->id) {
            return;
        }
        if (!$this->ownership->isOwnedBy('users', (int) $user->id, (int) $request->user()->id)) {
            throw new AccessDeniedHttpException('You do not own this user resource.');
        }
    }

    private function denyIfNotRanked(Request $request, User $user): void
    {
        if (!Staff::canManage($request->user(), $user)) {
            throw new AccessDeniedHttpException('Only staff ranked above this account can change it.');
        }
    }

    /**
     * @param array<int,mixed> $owned
     * @return list<int>
     */
    private function withCurrentUserId(array $owned, int $currentUserId): array
    {
        $ids = [];
        foreach ($owned as $id) {
            if (is_numeric($id)) {
                $ids[] = (int) $id;
            }
        }

        if ($currentUserId > 0 && $currentUserId !== 1) {
            $ids[] = $currentUserId;
        }

        $ids = array_values(array_unique($ids));
        sort($ids, SORT_NUMERIC);

        return $ids;
    }
}
