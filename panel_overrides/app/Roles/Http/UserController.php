<?php

namespace Pterodactyl\Roles\Http;

use Illuminate\Http\Request;
use Pterodactyl\Models\User;
use Pterodactyl\Roles\Staff;
use Illuminate\Http\RedirectResponse;
use Pterodactyl\Exceptions\DisplayException;
use Pterodactyl\Http\Requests\Admin\UserFormRequest;
use Pterodactyl\Http\Requests\Admin\NewUserFormRequest;
use Pterodactyl\Http\Controllers\Admin\UserController as Stock;

/*
 * The admin user pages for staff: they only change accounts ranked below them, and only root
 * admins make someone a root admin.
 */
class UserController extends Stock
{
    public function store(NewUserFormRequest $request): RedirectResponse
    {
        if (!$request->user()->root_admin) {
            $request->merge(['root_admin' => false]);
        }

        return parent::store($request);
    }

    public function update(UserFormRequest $request, User $user): RedirectResponse
    {
        $this->guard($request, $user);

        return parent::update($request, $user);
    }

    public function delete(Request $request, User $user): RedirectResponse
    {
        $this->guard($request, $user);

        return parent::delete($request, $user);
    }

    private function guard(Request $request, User $user): void
    {
        if (!Staff::canManage($request->user(), $user)) {
            throw new DisplayException('Only staff ranked above this account can change it.');
        }
        if (!$request->user()->root_admin) {
            $request->merge(['root_admin' => $user->root_admin]);
        }
    }
}
