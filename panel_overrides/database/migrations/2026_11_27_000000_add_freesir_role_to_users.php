<?php

use Illuminate\Database\Migrations\Migration;
use Illuminate\Database\Schema\Blueprint;
use Illuminate\Support\Facades\DB;
use Illuminate\Support\Facades\Schema;

return new class extends Migration {
    public function up(): void
    {
        if (!Schema::hasColumn('users', 'role')) {
            Schema::table('users', function (Blueprint $table) {
                $table->string('role', 32)->default('user')->after('root_admin');
            });
        }

        // Accounts created through the old madeinweb registration flow were
        // tagged by name_last. That was a role, not a person's surname.
        DB::table('users')
            ->where('name_last', 'madeinweb')
            ->update(['role' => 'freesir', 'name_last' => '']);

        if (Schema::hasTable('registration_otp_requests')) {
            DB::table('registration_otp_requests')
                ->where('name_last', 'madeinweb')
                ->update(['name_last' => '']);
        }
    }

    public function down(): void
    {
        if (Schema::hasColumn('users', 'role')) {
            Schema::table('users', function (Blueprint $table) {
                $table->dropColumn('role');
            });
        }
    }
};
