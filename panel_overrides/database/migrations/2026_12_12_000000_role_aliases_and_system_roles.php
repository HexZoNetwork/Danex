<?php

use Illuminate\Database\Migrations\Migration;
use Illuminate\Database\Schema\Blueprint;
use Illuminate\Support\Facades\DB;
use Illuminate\Support\Facades\Schema;
use Illuminate\Support\Str;
use Pterodactyl\Roles\Permissions;
use Pterodactyl\Roles\Role;

/*
 * Roles become first-class: every role gets an immutable alias, a parent for subrole checks and
 * the built-in Owner/Administrator pair. Root admins are moved onto the Owner role.
 */
return new class () extends Migration {
    public function up(): void
    {
        Schema::table('staff_roles', function (Blueprint $table) {
            $table->string('alias', 64)->nullable()->after('name');
            $table->unsignedInteger('parent_id')->nullable()->after('rank');
            $table->boolean('is_system')->default(false)->after('parent_id');
        });

        $used = [];
        foreach (DB::table('staff_roles')->orderBy('id')->get() as $role) {
            $base = Str::slug($role->name, '-') ?: 'role-' . $role->id;
            $alias = $base;
            $suffix = 2;
            while (in_array($alias, $used, true)) {
                $alias = $base . '-' . $suffix++;
            }
            $used[] = $alias;

            DB::table('staff_roles')->where('id', $role->id)->update(['alias' => $alias]);
        }

        $all = Permissions::all();
        $now = now();

        $ownerId = DB::table('staff_roles')->where('alias', Role::OWNER_ALIAS)->value('id');
        if (!$ownerId) {
            $ownerId = DB::table('staff_roles')->insertGetId([
                'name' => 'Owner',
                'alias' => Role::OWNER_ALIAS,
                'rank' => 255,
                'parent_id' => null,
                'is_system' => true,
                'permissions' => json_encode($all),
                'created_at' => $now,
                'updated_at' => $now,
            ]);
        } else {
            DB::table('staff_roles')->where('id', $ownerId)->update([
                'name' => 'Owner',
                'rank' => 255,
                'parent_id' => null,
                'is_system' => true,
                'permissions' => json_encode($all),
                'updated_at' => $now,
            ]);
        }

        $administratorId = DB::table('staff_roles')->where('alias', Role::ADMINISTRATOR_ALIAS)->value('id');
        if (!$administratorId) {
            $administratorId = DB::table('staff_roles')->insertGetId([
                'name' => 'Administrator',
                'alias' => Role::ADMINISTRATOR_ALIAS,
                'rank' => 254,
                'parent_id' => $ownerId,
                'is_system' => true,
                'permissions' => json_encode($all),
                'created_at' => $now,
                'updated_at' => $now,
            ]);
        } else {
            DB::table('staff_roles')->where('id', $administratorId)->update([
                'name' => 'Administrator',
                'rank' => 254,
                'parent_id' => $ownerId,
                'is_system' => true,
                'permissions' => json_encode($all),
                'updated_at' => $now,
            ]);
        }

        foreach (DB::table('staff_roles')->get() as $role) {
            if (in_array($role->id, [$ownerId, $administratorId], false)) {
                continue;
            }

            $permissions = json_decode($role->permissions, true) ?: [];
            if (in_array('servers.suspend', $permissions, true)) {
                $permissions[] = 'servers.unsuspend';
            }
            if ($role->alias === 'manager') {
                $permissions[] = 'roles.view';
            }

            DB::table('staff_roles')->where('id', $role->id)->update([
                'permissions' => json_encode(Permissions::withImplied(array_values(array_unique($permissions)))),
                'updated_at' => $now,
            ]);
        }

        DB::table('users')->where('root_admin', true)->update(['staff_role_id' => $ownerId]);

        Schema::table('staff_roles', function (Blueprint $table) {
            $table->unique('alias');
            $table->foreign('parent_id')->references('id')->on('staff_roles')->nullOnDelete();
        });
    }

    public function down(): void
    {
        Schema::table('staff_roles', function (Blueprint $table) {
            $table->dropForeign(['parent_id']);
            $table->dropUnique(['alias']);
            $table->dropColumn(['alias', 'parent_id', 'is_system']);
        });
    }
};
