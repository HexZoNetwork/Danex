<?php

use Illuminate\Support\Facades\Route;
use Pterodactyl\Roles\Http\RolesController;

// /admin/roles: guarded by roles.* permissions, see Pterodactyl\Roles\Permissions.
Route::get('/', [RolesController::class, 'index'])->name('admin.roles');
Route::post('/assign', [RolesController::class, 'assign'])->name('admin.roles.assign');
Route::get('/create', [RolesController::class, 'create'])->name('admin.roles.create');
Route::post('/', [RolesController::class, 'store'])->name('admin.roles.store');
Route::get('/{role}', [RolesController::class, 'view'])->whereNumber('role')->name('admin.roles.view');
Route::patch('/{role}', [RolesController::class, 'update'])->whereNumber('role')->name('admin.roles.update');
Route::delete('/{role}', [RolesController::class, 'destroy'])->whereNumber('role')->name('admin.roles.destroy');
