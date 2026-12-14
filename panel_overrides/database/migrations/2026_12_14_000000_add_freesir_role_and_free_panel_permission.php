<?php

use Illuminate\Database\Migrations\Migration;
use Illuminate\Support\Facades\DB;
use Pterodactyl\Roles\Permissions;
use Pterodactyl\Roles\Role;

return new class () extends Migration {
    public function up(): void
    {
        $now = now();
        $permission = Permissions::FREE_PANEL_RECEIVE;

        $roleId = DB::table('staff_roles')->where('alias', Role::FREESIR_ALIAS)->value('id');
        if (!$roleId) {
            DB::table('staff_roles')->insert([
                'name' => 'Freesir',
                'alias' => Role::FREESIR_ALIAS,
                'rank' => 1,
                'parent_id' => null,
                'is_system' => true,
                'permissions' => json_encode([$permission]),
                'created_at' => $now,
                'updated_at' => $now,
            ]);
        } else {
            DB::table('staff_roles')->where('id', $roleId)->update([
                'name' => 'Freesir',
                'rank' => 1,
                'parent_id' => null,
                'is_system' => true,
                'permissions' => json_encode([$permission]),
                'updated_at' => $now,
            ]);
        }

        DB::table('staff_roles')
            ->whereIn('alias', [Role::OWNER_ALIAS, Role::ADMINISTRATOR_ALIAS])
            ->update([
                'permissions' => json_encode(Permissions::all()),
                'updated_at' => $now,
            ]);
    }

    public function down(): void
    {
        DB::table('staff_roles')
            ->where('alias', Role::FREESIR_ALIAS)
            ->where('is_system', true)
            ->delete();
    }
};
