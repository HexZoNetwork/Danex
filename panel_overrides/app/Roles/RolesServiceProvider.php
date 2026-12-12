<?php

namespace Pterodactyl\Roles;

use Pterodactyl\Models\User;
use Pterodactyl\Models\Server;
use Illuminate\Support\Facades\Gate;
use Illuminate\Support\Facades\Route;
use Illuminate\Support\ServiceProvider;
use Pterodactyl\Http\Middleware\AdminAuthenticate;
use Pterodactyl\Services\Servers\GetUserPermissionsService;
use Pterodactyl\Http\Middleware\RequireTwoFactorAuthentication;
use Pterodactyl\Roles\GetUserPermissionsService as StaffServerPermissions;
use Pterodactyl\Http\Middleware\Api\Client\Server\AuthenticateServerAccess;

/*
 * Wires the add-on into a stock panel without editing its files: Laravel builds middleware,
 * controllers and services through the container, so binding the stock class names to ours swaps
 * them everywhere. Registered last in config/app.php, so its policy and views win.
 */
class RolesServiceProvider extends ServiceProvider
{
    public function register(): void
    {
        $this->app->bind(AdminAuthenticate::class, Http\AdminAuthenticate::class);
        $this->app->bind(RequireTwoFactorAuthentication::class, Http\RequireTwoFactorAuthentication::class);
        $this->app->bind(AuthenticateServerAccess::class, Http\AuthenticateServerAccess::class);
        $this->app->bind(GetUserPermissionsService::class, StaffServerPermissions::class);
    }

    public function boot(): void
    {
        User::resolveRelationUsing('staffRole', fn (User $user) => $user->belongsTo(Role::class, 'staff_role_id'));
        Gate::policy(Server::class, ServerPolicy::class);

        if (!$this->app->routesAreCached()) {
            Route::middleware(['web', 'auth.session', RequireTwoFactorAuthentication::class, AdminAuthenticate::class])
                ->prefix('/admin/roles')
                ->group(base_path('routes/roles.php'));
        }
    }
}
