<?php

use Illuminate\Database\Migrations\Migration;
use Illuminate\Support\Facades\DB;
use Pterodactyl\Roles\Role;

return new class () extends Migration {
    public function up(): void
    {
        $roleId = DB::table('staff_roles')->where('alias', Role::FREESIR_ALIAS)->value('id');
        if (!$roleId) {
            return;
        }

        DB::table('users')
            ->where('role', 'freesir')
            ->whereNull('staff_role_id')
            ->update(['staff_role_id' => (int) $roleId]);
    }

    public function down(): void
    {
        $roleId = DB::table('staff_roles')->where('alias', Role::FREESIR_ALIAS)->value('id');
        if (!$roleId) {
            return;
        }

        DB::table('users')
            ->where('role', 'freesir')
            ->where('staff_role_id', (int) $roleId)
            ->update(['staff_role_id' => null]);
    }
};
