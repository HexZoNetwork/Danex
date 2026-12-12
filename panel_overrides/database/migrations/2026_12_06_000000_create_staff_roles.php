<?php

use Illuminate\Support\Facades\DB;
use Pterodactyl\Roles\Permissions;
use Illuminate\Support\Facades\Schema;
use Illuminate\Database\Schema\Blueprint;
use Illuminate\Database\Migrations\Migration;

/*
 * Staff roles (pterodactyl-roles add-on). Root admins are not touched: they keep full access.
 */
return new class () extends Migration {
    public function up(): void
    {
        Schema::create('staff_roles', function (Blueprint $table) {
            $table->increments('id');
            $table->string('name', 64)->unique();
            $table->unsignedTinyInteger('rank');
            $table->json('permissions');
            $table->timestamps();
        });

        Schema::table('users', function (Blueprint $table) {
            $table->unsignedInteger('staff_role_id')->nullable()->after('root_admin');
            $table->foreign('staff_role_id')->references('id')->on('staff_roles')->nullOnDelete();
        });

        $now = now();
        foreach (Permissions::DEFAULT_ROLES as $i => [$name, $permissions]) {
            DB::table('staff_roles')->insert([
                'name' => $name,
                'rank' => $i + 1,
                'permissions' => json_encode($permissions),
                'created_at' => $now,
                'updated_at' => $now,
            ]);
        }
    }

    public function down(): void
    {
        Schema::table('users', function (Blueprint $table) {
            $table->dropForeign(['staff_role_id']);
            $table->dropColumn('staff_role_id');
        });
        Schema::dropIfExists('staff_roles');
    }
};
