<?php

use Illuminate\Database\Migrations\Migration;
use Illuminate\Database\Schema\Blueprint;
use Illuminate\Support\Facades\Schema;

return new class () extends Migration {
    public function up(): void
    {
        Schema::table('file_revisions', function (Blueprint $table) {
            $table->string('source', 16)->default('editor')->after('path');
            $table->index(['server_id', 'created_at'], 'file_revisions_server_created');
        });
    }

    public function down(): void
    {
        Schema::table('file_revisions', function (Blueprint $table) {
            $table->dropIndex('file_revisions_server_created');
            $table->dropColumn('source');
        });
    }
};
