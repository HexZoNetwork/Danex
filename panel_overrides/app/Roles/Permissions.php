<?php

namespace Pterodactyl\Roles;

use Illuminate\Http\Request;
use Pterodactyl\Frags\FragController;
use Pterodactyl\Http\Controllers\Admin;
use Pterodactyl\Roles\Http\RolesController;
use Pterodactyl\Models\User;
use Pterodactyl\Services\Acl\Api\AdminAcl;

/*
 * The permission catalogue and the map from admin routes to permissions. A route missing from
 * ROUTES is reachable by the Owner and Co-Owner only, so a new admin page stays closed to custom
 * roles and the delegated Administrator role until someone decides which permission guards it.
 */
final class Permissions
{
    public const ADMIN_OVERVIEW = 'overview.view';
    public const DANEXCOIN_ACCESS = 'danexcoin.access';
    public const FREE_PANEL_RECEIVE = 'free_panel.receive';

    public const GROUPS = [
        'Overview' => [
            self::ADMIN_OVERVIEW => 'Open the admin dashboard',
        ],
        'DanexCoin' => [
            self::DANEXCOIN_ACCESS => 'Open DanexCoin management; view stats and adjust balances/settings',
        ],
        'Users' => [
            'users.view' => 'View users and search them',
            'users.create' => 'Create users',
            'users.update' => 'Edit users (email, name, password); can take over any customer account',
            'users.delete' => 'Delete users',
        ],
        'Free panels' => [
            self::FREE_PANEL_RECEIVE => 'Receive one free server panel (one-time)',
        ],
        'Application API' => [
            'api.view' => 'View application API keys',
            'api.create' => 'Create application API keys for your account',
            'api.delete' => 'Revoke application API keys',
        ],
        'Frags' => [
            'frags.view' => 'View installed Frags and open their tools',
            'frags.manage' => 'Install, enable, configure, and remove Frags',
        ],
        'Roles' => [
            'roles.view' => 'View roles and their permissions',
            'roles.create' => 'Create subroles below your own role',
            'roles.update' => 'Edit subroles below your own role',
            'roles.delete' => 'Delete subroles below your own role',
            'roles.assign' => 'Give roles to users ranked below you',
        ],
        'Servers' => [
            'servers.view' => 'View servers in the admin area',
            'servers.create' => 'Create servers',
            'servers.details' => 'Change name, owner and description; changing the owner hands the server over',
            'servers.build' => 'Change resources and allocations',
            'servers.startup' => 'Change startup, egg and image',
            'servers.databases' => 'Create, delete and reset server databases',
            'servers.mounts' => 'Attach and detach mounts',
            'servers.suspend' => 'Freeze servers (suspend them)',
            'servers.unsuspend' => 'Release servers (unsuspend them)',
            'servers.reinstall' => 'Reinstall servers and toggle install status',
            'servers.transfer' => 'Transfer servers to another node',
            'servers.delete' => 'Delete servers',
        ],
        'Customer servers' => [
            'client.servers.view' => 'Open any customer server read-only (console output, files, backups, settings)',
            'client.servers.control' => 'Open and fully control any customer server (console, power, files)',
        ],
        'Nodes' => [
            'nodes.view' => 'View nodes, their servers and system info',
            'nodes.create' => 'Create nodes',
            'nodes.update' => 'Edit node settings',
            'nodes.allocations' => 'Add, remove and alias allocations',
            'nodes.configuration' => 'View node configuration and auto-deploy tokens (secret)',
            'nodes.delete' => 'Delete nodes',
        ],
        'Locations' => [
            'locations.view' => 'View locations',
            'locations.create' => 'Create locations',
            'locations.update' => 'Edit locations',
            'locations.delete' => 'Delete locations',
        ],
        'Database hosts' => [
            'databases.view' => 'View database hosts',
            'databases.create' => 'Create database hosts',
            'databases.update' => 'Edit database hosts',
            'databases.delete' => 'Delete database hosts',
        ],
        'Mounts' => [
            'mounts.view' => 'View mounts',
            'mounts.create' => 'Create mounts',
            'mounts.update' => 'Edit mounts and their eggs and nodes',
            'mounts.delete' => 'Delete mounts',
        ],
        'Nests and eggs' => [
            'nests.view' => 'View nests, eggs, variables and install scripts',
            'nests.create' => 'Create nests',
            'nests.update' => 'Edit nests',
            'nests.delete' => 'Delete nests',
            'eggs.create' => 'Create and import eggs',
            'eggs.update' => 'Edit eggs, variables and install scripts',
            'eggs.export' => 'Export eggs',
            'eggs.delete' => 'Delete eggs',
        ],
        'Settings' => [
            'settings.view' => 'View panel, mail and advanced settings',
            'settings.update' => 'Change panel and advanced settings',
            'settings.mail' => 'Change mail settings and send test mails',
        ],
    ];

    /*
     * The roles a fresh install starts with, lowest rank first. Root admins rename them, change what
     * they may do, and give them out. Staff only manage users ranked below them.
     */
    public const DEFAULT_ROLES = [
        ['Helper', [
            'overview.view', 'users.view', 'servers.view', 'client.servers.view', 'nodes.view', 'locations.view',
            'nests.view',
        ]],
        ['Support', [
            'overview.view', 'users.view', 'users.update', 'servers.view', 'servers.details', 'servers.build',
            'servers.startup', 'servers.databases', 'servers.suspend', 'servers.unsuspend', 'servers.reinstall', 'client.servers.view',
            'client.servers.control', 'nodes.view', 'locations.view', 'databases.view', 'mounts.view', 'nests.view',
        ]],
        ['Moderator', [
            'overview.view', 'users.view', 'users.create', 'users.update', 'servers.view', 'servers.create',
            'servers.details', 'servers.build', 'servers.startup', 'servers.databases', 'servers.mounts',
            'servers.suspend', 'servers.unsuspend', 'servers.reinstall', 'servers.transfer', 'client.servers.view',
            'client.servers.control', 'nodes.view', 'nodes.allocations', 'locations.view', 'databases.view',
            'mounts.view', 'nests.view',
        ]],
        ['Developer', [
            'overview.view', 'users.view', 'servers.view', 'servers.create', 'servers.details', 'servers.build',
            'servers.startup', 'servers.databases', 'servers.mounts', 'servers.reinstall', 'servers.transfer',
            'client.servers.view', 'client.servers.control', 'nodes.view', 'nodes.update', 'nodes.allocations',
            'locations.view', 'databases.view', 'mounts.view', 'mounts.create', 'mounts.update', 'nests.view',
            'nests.create', 'nests.update', 'eggs.create', 'eggs.update', 'eggs.export', 'settings.view',
        ]],
        ['Manager', [
            'overview.view', 'users.view', 'users.create', 'users.update', 'users.delete', 'servers.view',
            'servers.create', 'servers.details', 'servers.build', 'servers.startup', 'servers.databases',
            'servers.mounts', 'servers.suspend', 'servers.unsuspend', 'servers.reinstall', 'servers.transfer', 'servers.delete',
            'client.servers.view', 'client.servers.control', 'nodes.view', 'nodes.update', 'nodes.allocations',
            'locations.view', 'locations.create', 'locations.update', 'locations.delete', 'databases.view',
            'mounts.view', 'mounts.create', 'mounts.update', 'mounts.delete', 'nests.view', 'nests.create',
            'nests.update', 'eggs.create', 'eggs.update', 'eggs.export', 'settings.view', 'settings.update',
            'api.view', 'api.create', 'api.delete', 'frags.view', 'frags.manage', 'roles.view',
        ]],
    ];

    /*
     * Controller action => permission. A list means any one of them is enough (the user search
     * is used both by the user pages and by the owner field when creating a server).
     */
    private const ROUTES = [
        Admin\BaseController::class . '@index' => 'overview.view',

        Admin\UserController::class . '@index' => 'users.view',
        Admin\UserController::class . '@view' => 'users.view',
        Admin\UserController::class . '@json' => ['users.view', 'servers.create', 'servers.details'],
        Admin\UserController::class . '@create' => 'users.create',
        Admin\UserController::class . '@store' => 'users.create',
        Admin\UserController::class . '@update' => 'users.update',
        Admin\UserController::class . '@delete' => 'users.delete',

        Admin\ApiController::class . '@index' => 'api.view',
        Admin\ApiController::class . '@create' => 'api.create',
        Admin\ApiController::class . '@store' => 'api.create',
        Admin\ApiController::class . '@reveal' => 'api.view',
        Admin\ApiController::class . '@delete' => 'api.delete',

        Admin\DanexCoinController::class . '@index' => self::DANEXCOIN_ACCESS,
        Admin\DanexCoinController::class . '@adjust' => self::DANEXCOIN_ACCESS,
        Admin\DanexCoinController::class . '@settings' => self::DANEXCOIN_ACCESS,

        FragController::class . '@index' => 'frags.view',
        FragController::class . '@tool' => 'frags.view',
        FragController::class . '@asset' => 'frags.view',
        FragController::class . '@toggle' => 'frags.manage',
        FragController::class . '@upload' => 'frags.manage',
        FragController::class . '@update' => 'frags.manage',
        FragController::class . '@rollback' => 'frags.manage',
        FragController::class . '@export' => 'frags.view',
        FragController::class . '@refreshRegistry' => 'frags.manage',
        FragController::class . '@installRegistry' => 'frags.manage',
        FragController::class . '@verify' => 'frags.view',
        FragController::class . '@safeMode' => 'frags.manage',
        FragController::class . '@destroy' => 'frags.manage',
        FragController::class . '@settings' => 'frags.manage',

        RolesController::class . '@index' => 'roles.view',
        RolesController::class . '@view' => 'roles.view',
        RolesController::class . '@create' => 'roles.create',
        RolesController::class . '@store' => 'roles.create',
        RolesController::class . '@update' => 'roles.update',
        RolesController::class . '@destroy' => 'roles.delete',
        RolesController::class . '@assign' => 'roles.assign',

        Admin\Servers\ServerController::class . '@index' => 'servers.view',
        Admin\Servers\ServerViewController::class . '@index' => 'servers.view',
        Admin\Servers\ServerViewController::class . '@details' => 'servers.view',
        Admin\Servers\ServerViewController::class . '@build' => 'servers.view',
        Admin\Servers\ServerViewController::class . '@startup' => 'servers.view',
        Admin\Servers\ServerViewController::class . '@database' => 'servers.view',
        Admin\Servers\ServerViewController::class . '@mounts' => 'servers.view',
        Admin\Servers\ServerViewController::class . '@manage' => 'servers.view',
        Admin\Servers\ServerViewController::class . '@delete' => 'servers.view',
        Admin\Servers\CreateServerController::class . '@index' => 'servers.create',
        Admin\Servers\CreateServerController::class . '@store' => 'servers.create',
        Admin\ServersController::class . '@setDetails' => 'servers.details',
        Admin\ServersController::class . '@updateBuild' => 'servers.build',
        Admin\ServersController::class . '@saveStartup' => 'servers.startup',
        Admin\ServersController::class . '@newDatabase' => 'servers.databases',
        Admin\ServersController::class . '@deleteDatabase' => 'servers.databases',
        Admin\ServersController::class . '@resetDatabasePassword' => 'servers.databases',
        Admin\ServersController::class . '@addMount' => 'servers.mounts',
        Admin\ServersController::class . '@deleteMount' => 'servers.mounts',
        Admin\ServersController::class . '@manageSuspension' => 'servers.suspend',
        Admin\ServersController::class . '@reinstallServer' => 'servers.reinstall',
        Admin\ServersController::class . '@toggleInstall' => 'servers.reinstall',
        Admin\Servers\ServerTransferController::class . '@transfer' => 'servers.transfer',
        Admin\ServersController::class . '@delete' => 'servers.delete',

        Admin\Nodes\NodeController::class . '@index' => 'nodes.view',
        Admin\Nodes\NodeViewController::class . '@index' => 'nodes.view',
        Admin\Nodes\NodeViewController::class . '@settings' => 'nodes.view',
        Admin\Nodes\NodeViewController::class . '@allocations' => 'nodes.view',
        Admin\Nodes\NodeViewController::class . '@servers' => 'nodes.view',
        Admin\Nodes\SystemInformationController::class . '@__invoke' => 'nodes.view',
        Admin\Nodes\NodeViewController::class . '@configuration' => 'nodes.configuration',
        Admin\NodeAutoDeployController::class . '@__invoke' => 'nodes.configuration',
        Admin\NodesController::class . '@create' => 'nodes.create',
        Admin\NodesController::class . '@store' => 'nodes.create',
        Admin\NodesController::class . '@updateSettings' => 'nodes.update',
        Admin\NodesController::class . '@createAllocation' => 'nodes.allocations',
        Admin\NodesController::class . '@allocationRemoveSingle' => 'nodes.allocations',
        Admin\NodesController::class . '@allocationRemoveMultiple' => 'nodes.allocations',
        Admin\NodesController::class . '@allocationRemoveBlock' => 'nodes.allocations',
        Admin\NodesController::class . '@allocationSetAlias' => 'nodes.allocations',
        Admin\NodesController::class . '@delete' => 'nodes.delete',

        Admin\LocationController::class . '@index' => 'locations.view',
        Admin\LocationController::class . '@view' => 'locations.view',
        Admin\LocationController::class . '@create' => 'locations.create',
        Admin\LocationController::class . '@update' => 'locations.update',

        Admin\DatabaseController::class . '@index' => 'databases.view',
        Admin\DatabaseController::class . '@view' => 'databases.view',
        Admin\DatabaseController::class . '@create' => 'databases.create',
        Admin\DatabaseController::class . '@update' => 'databases.update',
        Admin\DatabaseController::class . '@delete' => 'databases.delete',

        Admin\MountController::class . '@index' => 'mounts.view',
        Admin\MountController::class . '@view' => 'mounts.view',
        Admin\MountController::class . '@create' => 'mounts.create',
        Admin\MountController::class . '@update' => 'mounts.update',
        Admin\MountController::class . '@addEggs' => 'mounts.update',
        Admin\MountController::class . '@addNodes' => 'mounts.update',
        Admin\MountController::class . '@deleteEgg' => 'mounts.update',
        Admin\MountController::class . '@deleteNode' => 'mounts.update',

        Admin\Nests\NestController::class . '@index' => 'nests.view',
        Admin\Nests\NestController::class . '@view' => 'nests.view',
        Admin\Nests\EggController::class . '@view' => 'nests.view',
        Admin\Nests\EggScriptController::class . '@index' => 'nests.view',
        Admin\Nests\EggVariableController::class . '@view' => 'nests.view',
        Admin\Nests\NestController::class . '@create' => 'nests.create',
        Admin\Nests\NestController::class . '@store' => 'nests.create',
        Admin\Nests\NestController::class . '@update' => 'nests.update',
        Admin\Nests\NestController::class . '@destroy' => 'nests.delete',
        Admin\Nests\EggController::class . '@create' => 'eggs.create',
        Admin\Nests\EggController::class . '@store' => 'eggs.create',
        Admin\Nests\EggShareController::class . '@import' => 'eggs.create',
        Admin\Nests\EggController::class . '@update' => 'eggs.update',
        Admin\Nests\EggScriptController::class . '@update' => 'eggs.update',
        Admin\Nests\EggVariableController::class . '@store' => 'eggs.update',
        Admin\Nests\EggVariableController::class . '@update' => 'eggs.update',
        Admin\Nests\EggVariableController::class . '@destroy' => 'eggs.update',
        Admin\Nests\EggShareController::class . '@update' => 'eggs.update',
        Admin\Nests\EggShareController::class . '@export' => 'eggs.export',
        Admin\Nests\EggController::class . '@destroy' => 'eggs.delete',


        Admin\Settings\IndexController::class . '@index' => 'settings.view',
        Admin\Settings\AdvancedController::class . '@index' => 'settings.view',
        Admin\Settings\MailController::class . '@index' => 'settings.view',
        Admin\Settings\IndexController::class . '@update' => 'settings.update',
        Admin\Settings\AdvancedController::class . '@update' => 'settings.update',
        Admin\Settings\MailController::class . '@update' => 'settings.mail',
        Admin\Settings\MailController::class . '@test' => 'settings.mail',
    ];

    public const CLIENT_READ = [
        'websocket.connect', 'activity.read', 'file.read', 'file.read-content', 'backup.read',
        'allocation.read', 'startup.read', 'schedule.read', 'user.read', 'database.read',
    ];

    /** @return string[] every grantable permission key */
    public static function all(): array
    {
        return array_merge(...array_map('array_keys', array_values(self::GROUPS)));
    }

    /** @return string[] permissions that open some part of the admin area */
    public static function admin(): array
    {
        return array_values(array_diff(self::all(), [self::FREE_PANEL_RECEIVE]));
    }

    /**
     * The built-in Administrator role is a delegated admin: it may create and manage only its own
     * servers and the users it created (plus itself), never nodes, settings, roles or other admins.
     *
     * @return string[]
     */
    public static function delegatedAdministrator(): array
    {
        return self::withImplied([
            'users.view',
            'users.create',
            'users.update',
            'users.delete',
            'servers.view',
            'servers.create',
            'servers.details',
            'servers.build',
            'servers.startup',
            'servers.databases',
            'servers.mounts',
            'servers.suspend',
            'servers.unsuspend',
            'servers.reinstall',
            'servers.transfer',
            'servers.delete',
        ]);
    }

    /**
     * The permissions a request needs (any one is enough), or null when only root admins may use
     * the route. Location and mount deletes go through their update action with action=delete.
     *
     * @return string[]|null
     */
    public static function forRequest(Request $request): ?array
    {
        $action = (string) $request->route()?->getActionName();
        if (self::isApplicationApiAction($action)) {
            return self::admin();
        }
        if (str_ends_with($action, 'ServersController@manageSuspension') && $request->input('action') === 'unsuspend') {
            return ['servers.unsuspend'];
        }

        $permission = self::forAction($action);
        if ($permission === null) {
            return null;
        }
        if ($request->input('action') === 'delete' && in_array($permission, ['locations.update', 'mounts.update'], true)) {
            $permission = str_replace('.update', '.delete', $permission);
        }

        return (array) $permission;
    }

    /**
     * Permissions that are required to make another permission useful. A role that may update
     * nodes but cannot view them would have no page to open, so a view grant is implied.
     *
     * @param string[] $permissions
     * @return string[]
     */
    public static function withImplied(array $permissions): array
    {
        $permissions = array_values(array_unique($permissions));
        $all = self::all();

        foreach ($permissions as $permission) {
            $view = str_contains($permission, '.')
                ? explode('.', $permission, 2)[0] . '.view'
                : null;

            if ($view && $view !== $permission && in_array($view, $all, true)) {
                $permissions[] = $view;
            }
        }
        if (in_array('client.servers.control', $permissions, true)) {
            $permissions[] = 'client.servers.view';
        }

        return array_values(array_unique($permissions));
    }

    public static function isApplicationApiAction(string $action): bool
    {
        return str_starts_with(ltrim($action, '\\'), Admin\ApiController::class . '@');
    }

    /**
     * The permission(s) for a controller action as Laravel names it; invokable controllers have no
     * "@method". Null means root admins only.
     *
     * @return string|string[]|null
     */
    public static function forAction(string $action): string|array|null
    {
        $action = ltrim($action, '\\');

        return self::ROUTES[str_contains($action, '@') ? $action : "$action@__invoke"] ?? null;
    }

    /**
     * The application API resources a staff role may mint into a key, and the strongest
     * read/write flag allowed for each one.
     *
     * @return array<string, int>
     */
    public static function apiResources(User $user): array
    {
        $map = [
            'servers' => [['servers.view'], ['servers.create', 'servers.update', 'servers.delete', 'servers.suspend', 'servers.unsuspend', 'servers.reinstall', 'servers.transfer', 'servers.build', 'servers.startup', 'servers.details']],
            'nodes' => [['nodes.view'], ['nodes.update']],
            'allocations' => [['nodes.allocations'], ['nodes.allocations']],
            'users' => [['users.view'], ['users.create', 'users.update', 'users.delete']],
            'locations' => [['locations.view'], ['locations.create', 'locations.update', 'locations.delete']],
            'nests' => [['nests.view'], ['nests.create', 'nests.update']],
            'eggs' => [['nests.view'], ['eggs.create', 'eggs.update', 'eggs.export']],
            'database_hosts' => [['databases.view'], ['databases.create', 'databases.update', 'databases.delete']],
            'server_databases' => [['servers.databases'], ['servers.databases']],
        ];

        $resources = [];
        foreach ($map as $resource => [$read, $write]) {
            $flags = AdminAcl::NONE;
            if (Staff::can($user, ...$read)) {
                $flags |= AdminAcl::READ;
            }
            if (Staff::can($user, ...$write)) {
                $flags |= AdminAcl::READ | AdminAcl::WRITE;
            }
            if ($flags !== AdminAcl::NONE) {
                $resources[$resource] = $flags;
            }
        }

        return $resources;
    }

    /**
     * Every application API resource at full access.
     *
     * @return array<string, int>
     */
    public static function apiAllResources(): array
    {
        $resources = [];
        foreach (AdminAcl::getResourceList() as $resource) {
            $resources[$resource] = AdminAcl::READ | AdminAcl::WRITE;
        }

        return $resources;
    }
}
