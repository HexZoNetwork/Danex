<?php

use Illuminate\Database\Migrations\Migration;
use Illuminate\Support\Facades\DB;
use Pterodactyl\Roles\Permissions;
use Pterodactyl\Roles\Role;

return new class () extends Migration {
    public function up(): void
    {
        $now = now();
        $all = json_encode(Permissions::all());

        $ownerId = DB::table('staff_roles')->where('alias', Role::OWNER_ALIAS)->value('id');
        if (!$ownerId) {
            $ownerId = DB::table('staff_roles')->insertGetId([
                'name' => 'Owner',
                'alias' => Role::OWNER_ALIAS,
                'rank' => 255,
                'parent_id' => null,
                'is_system' => true,
                'permissions' => $all,
                'created_at' => $now,
                'updated_at' => $now,
            ]);
        } else {
            DB::table('staff_roles')->where('id', $ownerId)->update([
                'name' => 'Owner',
                'rank' => 255,
                'parent_id' => null,
                'is_system' => true,
                'permissions' => $all,
                'updated_at' => $now,
            ]);
        }

        $coOwnerId = DB::table('staff_roles')->where('alias', Role::CO_OWNER_ALIAS)->value('id');
        if (!$coOwnerId) {
            DB::table('staff_roles')->insert([
                'name' => 'Co-Owner',
                'alias' => Role::CO_OWNER_ALIAS,
                'rank' => 254,
                'parent_id' => $ownerId,
                'is_system' => true,
                'permissions' => $all,
                'created_at' => $now,
                'updated_at' => $now,
            ]);
        } else {
            DB::table('staff_roles')->where('id', $coOwnerId)->update([
                'name' => 'Co-Owner',
                'rank' => 254,
                'parent_id' => $ownerId,
                'is_system' => true,
                'permissions' => $all,
                'updated_at' => $now,
            ]);
        }

        DB::table('staff_roles')->where('alias', Role::ADMINISTRATOR_ALIAS)->update([
            'name' => 'Administrator',
            'rank' => 253,
            'parent_id' => $ownerId,
            'is_system' => true,
            'permissions' => json_encode(Permissions::delegatedAdministrator()),
            'updated_at' => $now,
        ]);
    }

    public function down(): void
    {
        DB::table('staff_roles')
            ->where('alias', Role::CO_OWNER_ALIAS)
            ->where('is_system', true)
            ->delete();

        DB::table('staff_roles')->where('alias', Role::ADMINISTRATOR_ALIAS)->update([
            'rank' => 254,
            'permissions' => json_encode(Permissions::all()),
            'updated_at' => now(),
        ]);
    }
};
