<?php

use Illuminate\Support\Facades\Route;
use Pterodactyl\Http\Controllers\Admin;
use Pterodactyl\Frags\FragController;
use Pterodactyl\Http\Middleware\Admin\Servers\ServerInstalled;
use Pterodactyl\Http\Middleware\Security\PteroProtectRestrictedAdmin;

Route::middleware([PteroProtectRestrictedAdmin::class])->group(function () {
    Route::get('/', [Admin\BaseController::class, 'index'])->name('admin.index');

    Route::group(['prefix' => 'protect'], function () {
        Route::get('/', [Admin\ProtectController::class, 'index'])->name('admin.protect');
        Route::get('/rce', [Admin\ProtectController::class, 'rceIndex'])->name('admin.protect.rce');
        Route::get('/quarantine', [Admin\ProtectController::class, 'quarantineIndex'])->name('admin.protect.quarantine');
        Route::get('/actions', [Admin\ProtectController::class, 'actionsIndex'])->name('admin.protect.actions');
        Route::post('/actions/restore', [Admin\ProtectController::class, 'actionRestore'])->name('admin.protect.actions.restore');
        Route::get('/bridge', [Admin\ProtectController::class, 'bridgeIndex'])->name('admin.protect.bridge');
        Route::get('/features', [Admin\ProtectController::class, 'featurePackIndex'])->name('admin.protect.features');
        Route::get('/broadcast', [Admin\ProtectController::class, 'broadcastIndex'])->name('admin.protect.broadcast');
        Route::get('/notifications', [Admin\ProtectController::class, 'notificationsIndex'])->name('admin.protect.notifications');
        Route::get('/rum', [Admin\ProtectController::class, 'rumIndex'])->name('admin.protect.rum');
        Route::post('/rum/ping', [Admin\ProtectController::class, 'rumPing'])->name('admin.protect.rum.ping');
        Route::get('/timeline', [Admin\ProtectController::class, 'timelineIndex'])->name('admin.protect.timeline');
        Route::get('/challenge', [Admin\ProtectController::class, 'challengeIndex'])->name('admin.protect.challenge');
        Route::get('/ads', [Admin\ProtectController::class, 'adsIndex'])->name('admin.protect.ads');
        Route::get('/quarantine/edit', [Admin\ProtectController::class, 'quarantineEdit'])->name('admin.protect.quarantine.edit');
        Route::get('/quarantine/download', [Admin\ProtectController::class, 'quarantineDownload'])->name('admin.protect.quarantine.download');
        Route::post('/quarantine/update', [Admin\ProtectController::class, 'quarantineUpdate'])->name('admin.protect.quarantine.update');
        Route::post('/quarantine/rename', [Admin\ProtectController::class, 'quarantineRename'])->name('admin.protect.quarantine.rename');
        Route::post('/quarantine/delete', [Admin\ProtectController::class, 'quarantineDelete'])->name('admin.protect.quarantine.delete');
        Route::post('/verify', [Admin\ProtectController::class, 'verify'])->name('admin.protect.verify');
        Route::post('/rce/unlock', [Admin\ProtectController::class, 'rceUnlock'])->name('admin.protect.rce.unlock');
        Route::post('/rce/lock', [Admin\ProtectController::class, 'rceLock'])->name('admin.protect.rce.lock');
        Route::post('/terminal/unlock', [Admin\ProtectController::class, 'terminalUnlock'])->name('admin.protect.terminal.unlock');
        Route::post('/terminal/sessions', [Admin\ProtectController::class, 'terminalSessionCreate'])->name('admin.protect.terminal.sessions');
        Route::get('/terminal/sessions/{id}/ws', [Admin\ProtectController::class, 'terminalSessionWebsocket'])->where('id', '[A-Za-z0-9_-]+')->name('admin.protect.terminal.sessions.ws');
        Route::delete('/terminal/sessions/{id}', [Admin\ProtectController::class, 'terminalSessionDelete'])->where('id', '[A-Za-z0-9_-]+')->name('admin.protect.terminal.sessions.delete');
        Route::post('/mode', [Admin\ProtectController::class, 'mode'])->name('admin.protect.mode');
        Route::post('/service', [Admin\ProtectController::class, 'service'])->name('admin.protect.service');
        Route::post('/command', [Admin\ProtectController::class, 'command'])->name('admin.protect.command');
        Route::post('/rce-key', [Admin\ProtectController::class, 'updateRceKey'])->name('admin.protect.rce_key');
        Route::post('/config', [Admin\ProtectController::class, 'configToggle'])->name('admin.protect.config');
        Route::post('/create-panel-web', [Admin\ProtectController::class, 'toggleCreatePanelWeb'])->name('admin.protect.create_panel_web');
        Route::post('/create-panel-auto-suspend', [Admin\ProtectController::class, 'toggleCreatePanelAutoSuspend'])->name('admin.protect.create_panel_auto_suspend');
        Route::post('/create-panel-cleanup', [Admin\ProtectController::class, 'cleanupCreatePanel'])->name('admin.protect.create_panel_cleanup');
        Route::get('/create-panel-cleanup/{run}/status', [Admin\ProtectController::class, 'cleanupCreatePanelStatus'])->whereNumber('run')->name('admin.protect.create_panel_cleanup.status');
        Route::post('/allowed-wings', [Admin\ProtectController::class, 'updateAllowedWings'])->name('admin.protect.allowed_wings');
        Route::post('/reboot', [Admin\ProtectController::class, 'reboot'])->name('admin.protect.reboot');
        Route::post('/broadcast', [Admin\ProtectController::class, 'broadcast'])->name('admin.protect.broadcast.send');
        Route::post('/challenge/update', [Admin\ProtectController::class, 'challengeUpdate'])->name('admin.protect.challenge.update');
        Route::post('/ads/store', [Admin\ProtectController::class, 'adsStore'])->name('admin.protect.ads.store');
        Route::post('/ads/service', [Admin\ProtectController::class, 'adsService'])->name('admin.protect.ads.service');
        Route::post('/ads/{ad}/update', [Admin\ProtectController::class, 'adsUpdate'])->whereNumber('ad')->name('admin.protect.ads.update');
        Route::post('/ads/{ad}/delete', [Admin\ProtectController::class, 'adsDelete'])->whereNumber('ad')->name('admin.protect.ads.delete');
    });

    Route::group(['prefix' => 'api'], function () {
        Route::get('/', [Admin\ApiController::class, 'index'])->name('admin.api.index');
        Route::get('/new', [Admin\ApiController::class, 'create'])->name('admin.api.new');

        Route::post('/new', [Admin\ApiController::class, 'store']);

        Route::post('/reveal/{identifier}', [Admin\ApiController::class, 'reveal'])
            ->middleware('throttle:10,1')
            ->name('admin.api.reveal');

        Route::delete('/revoke/{identifier}', [Admin\ApiController::class, 'delete'])->name('admin.api.delete');
    });

    Route::group(['prefix' => 'frags'], function () {
        Route::get('/', [FragController::class, 'index'])->name('admin.frags.index');
        Route::post('/upload', [FragController::class, 'upload'])->name('admin.frags.upload');
        Route::post('/toggle/{id}', [FragController::class, 'toggle'])->name('admin.frags.toggle');
        Route::post('/safe-mode', [FragController::class, 'safeMode'])->name('admin.frags.safe_mode');
        Route::get('/verify', [FragController::class, 'verify'])->name('admin.frags.verify');
        Route::post('/registry/refresh', [FragController::class, 'refreshRegistry'])->name('admin.frags.registry.refresh');
        Route::post('/registry/install/{id}', [FragController::class, 'installRegistry'])->name('admin.frags.registry.install');
        Route::post('/{id}/update', [FragController::class, 'update'])->name('admin.frags.update');
        Route::post('/{id}/rollback', [FragController::class, 'rollback'])->name('admin.frags.rollback');
        Route::get('/{id}/export', [FragController::class, 'export'])->name('admin.frags.export');
        Route::delete('/{id}', [FragController::class, 'destroy'])->name('admin.frags.destroy');
        Route::get('/{id}/settings', [FragController::class, 'settings'])->name('admin.frags.settings');
        Route::post('/{id}/settings', [FragController::class, 'settings']);
        Route::get('/{id}', [FragController::class, 'tool'])->name('admin.frags.tool');
    });

    Route::group(['prefix' => 'management/danexcoin'], function () {
        Route::get('/', [Admin\DanexCoinController::class, 'index'])->name('admin.management.danexcoin.index');
        Route::post('/adjust', [Admin\DanexCoinController::class, 'adjust'])->name('admin.management.danexcoin.adjust');
        Route::post('/settings', [Admin\DanexCoinController::class, 'settings'])->name('admin.management.danexcoin.settings');
    });

    Route::group(['prefix' => 'locations'], function () {
        Route::get('/', [Admin\LocationController::class, 'index'])->name('admin.locations');
        Route::get('/view/{location:id}', [Admin\LocationController::class, 'view'])->name('admin.locations.view');

        Route::post('/', [Admin\LocationController::class, 'create']);
        Route::patch('/view/{location:id}', [Admin\LocationController::class, 'update']);
    });

    Route::group(['prefix' => 'databases'], function () {
        Route::get('/', [Admin\DatabaseController::class, 'index'])->name('admin.databases');
        Route::get('/view/{host:id}', [Admin\DatabaseController::class, 'view'])->name('admin.databases.view');

        Route::post('/', [Admin\DatabaseController::class, 'create']);
        Route::patch('/view/{host:id}', [Admin\DatabaseController::class, 'update']);
        Route::delete('/view/{host:id}', [Admin\DatabaseController::class, 'delete']);
    });

    Route::group(['prefix' => 'settings'], function () {
        Route::get('/', [Admin\Settings\IndexController::class, 'index'])->name('admin.settings');
        Route::get('/mail', [Admin\Settings\MailController::class, 'index'])->name('admin.settings.mail');
        Route::get('/advanced', [Admin\Settings\AdvancedController::class, 'index'])->name('admin.settings.advanced');

        Route::post('/mail/test', [Admin\Settings\MailController::class, 'test'])->name('admin.settings.mail.test');

        Route::patch('/', [Admin\Settings\IndexController::class, 'update']);
        Route::patch('/mail', [Admin\Settings\MailController::class, 'update']);
        Route::patch('/advanced', [Admin\Settings\AdvancedController::class, 'update']);
    });

    Route::group(['prefix' => 'users'], function () {
        Route::get('/', [Admin\UserController::class, 'index'])->name('admin.users');
        Route::get('/accounts.json', [Admin\UserController::class, 'json'])->name('admin.users.json');
        Route::get('/new', [Admin\UserController::class, 'create'])->name('admin.users.new');
        Route::get('/view/{user:id}', [Admin\UserController::class, 'view'])->name('admin.users.view');

        Route::post('/new', [Admin\UserController::class, 'store']);

        Route::patch('/view/{user:id}', [Admin\UserController::class, 'update']);
        Route::delete('/view/{user:id}', [Admin\UserController::class, 'delete'])->name('admin.users.delete');
    });

    Route::group(['prefix' => 'servers'], function () {
        Route::get('/', [Admin\Servers\ServerController::class, 'index'])->name('admin.servers');
        Route::get('/new', [Admin\Servers\CreateServerController::class, 'index'])->name('admin.servers.new');
        Route::get('/view/{server:id}', [Admin\Servers\ServerViewController::class, 'index'])->name('admin.servers.view');

        Route::group(['middleware' => [ServerInstalled::class]], function () {
            Route::get('/view/{server:id}/details', [Admin\Servers\ServerViewController::class, 'details'])->name('admin.servers.view.details');
            Route::get('/view/{server:id}/build', [Admin\Servers\ServerViewController::class, 'build'])->name('admin.servers.view.build');
            Route::get('/view/{server:id}/startup', [Admin\Servers\ServerViewController::class, 'startup'])->name('admin.servers.view.startup');
            Route::get('/view/{server:id}/database', [Admin\Servers\ServerViewController::class, 'database'])->name('admin.servers.view.database');
            Route::get('/view/{server:id}/mounts', [Admin\Servers\ServerViewController::class, 'mounts'])->name('admin.servers.view.mounts');
        });

        Route::get('/view/{server:id}/manage', [Admin\Servers\ServerViewController::class, 'manage'])->name('admin.servers.view.manage');
        Route::get('/view/{server:id}/delete', [Admin\Servers\ServerViewController::class, 'delete'])->name('admin.servers.view.delete');

        Route::post('/new', [Admin\Servers\CreateServerController::class, 'store']);
        Route::post('/view/{server:id}/build', [Admin\ServersController::class, 'updateBuild']);
        Route::post('/view/{server:id}/startup', [Admin\ServersController::class, 'saveStartup']);
        Route::post('/view/{server:id}/database', [Admin\ServersController::class, 'newDatabase']);
        Route::post('/view/{server:id}/mounts', [Admin\ServersController::class, 'addMount'])->name('admin.servers.view.mounts.store');
        Route::post('/view/{server:id}/manage/toggle', [Admin\ServersController::class, 'toggleInstall'])->name('admin.servers.view.manage.toggle');
        Route::post('/view/{server:id}/manage/suspension', [Admin\ServersController::class, 'manageSuspension'])->name('admin.servers.view.manage.suspension');
        Route::post('/view/{server:id}/manage/reinstall', [Admin\ServersController::class, 'reinstallServer'])->name('admin.servers.view.manage.reinstall');
        Route::post('/view/{server:id}/manage/transfer', [Admin\Servers\ServerTransferController::class, 'transfer'])->name('admin.servers.view.manage.transfer');
        Route::post('/view/{server:id}/delete', [Admin\ServersController::class, 'delete']);

        Route::patch('/view/{server:id}/details', [Admin\ServersController::class, 'setDetails']);
        Route::patch('/view/{server:id}/database', [Admin\ServersController::class, 'resetDatabasePassword']);

        Route::delete('/view/{server:id}/database/{database:id}/delete', [Admin\ServersController::class, 'deleteDatabase'])->name('admin.servers.view.database.delete');
        Route::delete('/view/{server:id}/mounts/{mount:id}', [Admin\ServersController::class, 'deleteMount'])
            ->name('admin.servers.view.mounts.delete');
    });

    Route::group(['prefix' => 'nodes'], function () {
        Route::get('/', [Admin\Nodes\NodeController::class, 'index'])->name('admin.nodes');
        Route::get('/new', [Admin\NodesController::class, 'create'])->name('admin.nodes.new');
        Route::get('/view/{node:id}', [Admin\Nodes\NodeViewController::class, 'index'])->name('admin.nodes.view');
        Route::get('/view/{node:id}/settings', [Admin\Nodes\NodeViewController::class, 'settings'])->name('admin.nodes.view.settings');
        Route::get('/view/{node:id}/configuration', [Admin\Nodes\NodeViewController::class, 'configuration'])->name('admin.nodes.view.configuration');
        Route::get('/view/{node:id}/allocation', [Admin\Nodes\NodeViewController::class, 'allocations'])->name('admin.nodes.view.allocation');
        Route::get('/view/{node:id}/servers', [Admin\Nodes\NodeViewController::class, 'servers'])->name('admin.nodes.view.servers');
        Route::get('/view/{node:id}/system-information', Admin\Nodes\SystemInformationController::class);

        Route::get('/view/{node:id}/auto-configure', [Admin\Nodes\NodeAutoConfigureController::class, 'index'])->name('admin.nodes.view.auto-configure');
        Route::post('/view/{node:id}/auto-configure/start', [Admin\Nodes\NodeAutoConfigureController::class, 'start'])->middleware('throttle:6,1')->name('admin.nodes.view.auto-configure.start');
        Route::get('/view/{node:id}/auto-configure/status/{run:id}', [Admin\Nodes\NodeAutoConfigureController::class, 'status'])->middleware('throttle:120,1')->name('admin.nodes.view.auto-configure.status');
        Route::get('/view/{node:id}/auto-configure/logs/{run:id}', [Admin\Nodes\NodeAutoConfigureController::class, 'logs'])->middleware('throttle:120,1')->name('admin.nodes.view.auto-configure.logs');
        Route::post('/view/{node:id}/auto-configure/cancel/{run:id}', [Admin\Nodes\NodeAutoConfigureController::class, 'cancel'])->middleware('throttle:10,1')->name('admin.nodes.view.auto-configure.cancel');

        Route::post('/new', [Admin\NodesController::class, 'store']);
        Route::post('/view/{node:id}/allocation', [Admin\NodesController::class, 'createAllocation']);
        Route::post('/view/{node:id}/allocation/remove', [Admin\NodesController::class, 'allocationRemoveBlock'])->name('admin.nodes.view.allocation.removeBlock');
        Route::post('/view/{node:id}/allocation/alias', [Admin\NodesController::class, 'allocationSetAlias'])->name('admin.nodes.view.allocation.setAlias');
        Route::post('/view/{node:id}/settings/token', Admin\NodeAutoDeployController::class)->name('admin.nodes.view.configuration.token');

        Route::patch('/view/{node:id}/settings', [Admin\NodesController::class, 'updateSettings']);

        Route::delete('/view/{node:id}/delete', [Admin\NodesController::class, 'delete'])->name('admin.nodes.view.delete');
        Route::delete('/view/{node:id}/allocation/remove/{allocation:id}', [Admin\NodesController::class, 'allocationRemoveSingle'])->name('admin.nodes.view.allocation.removeSingle');
        Route::delete('/view/{node:id}/allocations', [Admin\NodesController::class, 'allocationRemoveMultiple'])->name('admin.nodes.view.allocation.removeMultiple');
    });

    Route::group(['prefix' => 'mounts'], function () {
        Route::get('/', [Admin\MountController::class, 'index'])->name('admin.mounts');
        Route::get('/view/{mount:id}', [Admin\MountController::class, 'view'])->name('admin.mounts.view');

        Route::post('/', [Admin\MountController::class, 'create']);
        Route::post('/{mount:id}/eggs', [Admin\MountController::class, 'addEggs'])->name('admin.mounts.eggs');
        Route::post('/{mount:id}/nodes', [Admin\MountController::class, 'addNodes'])->name('admin.mounts.nodes');

        Route::patch('/view/{mount:id}', [Admin\MountController::class, 'update']);

        Route::delete('/{mount:id}/eggs/{egg_id}', [Admin\MountController::class, 'deleteEgg']);
        Route::delete('/{mount:id}/nodes/{node_id}', [Admin\MountController::class, 'deleteNode']);
    });

    Route::group(['prefix' => 'nests'], function () {
        Route::get('/', [Admin\Nests\NestController::class, 'index'])->name('admin.nests');
        Route::get('/new', [Admin\Nests\NestController::class, 'create'])->name('admin.nests.new');
        Route::get('/view/{nest:id}', [Admin\Nests\NestController::class, 'view'])->name('admin.nests.view');
        Route::get('/egg/new', [Admin\Nests\EggController::class, 'create'])->name('admin.nests.egg.new');
        Route::get('/egg/{egg:id}', [Admin\Nests\EggController::class, 'view'])->name('admin.nests.egg.view');
        Route::get('/egg/{egg:id}/export', [Admin\Nests\EggShareController::class, 'export'])->name('admin.nests.egg.export');
        Route::get('/egg/{egg:id}/variables', [Admin\Nests\EggVariableController::class, 'view'])->name('admin.nests.egg.variables');
        Route::get('/egg/{egg:id}/scripts', [Admin\Nests\EggScriptController::class, 'index'])->name('admin.nests.egg.scripts');

        Route::post('/new', [Admin\Nests\NestController::class, 'store']);
        Route::post('/import', [Admin\Nests\EggShareController::class, 'import'])->name('admin.nests.egg.import');
        Route::post('/egg/new', [Admin\Nests\EggController::class, 'store']);
        Route::post('/egg/{egg:id}/variables', [Admin\Nests\EggVariableController::class, 'store']);

        Route::put('/egg/{egg:id}', [Admin\Nests\EggShareController::class, 'update']);

        Route::patch('/view/{nest:id}', [Admin\Nests\NestController::class, 'update']);
        Route::patch('/egg/{egg:id}', [Admin\Nests\EggController::class, 'update']);
        Route::patch('/egg/{egg:id}/scripts', [Admin\Nests\EggScriptController::class, 'update']);
        Route::patch('/egg/{egg:id}/variables/{variable:id}', [Admin\Nests\EggVariableController::class, 'update'])->name('admin.nests.egg.variables.edit');

        Route::delete('/view/{nest:id}', [Admin\Nests\NestController::class, 'destroy']);
        Route::delete('/egg/{egg:id}', [Admin\Nests\EggController::class, 'destroy']);
        Route::delete('/egg/{egg:id}/variables/{variable:id}', [Admin\Nests\EggVariableController::class, 'destroy']);
    });
});
