<?php

use Illuminate\Database\Migrations\Migration;
use Illuminate\Database\Schema\Blueprint;
use Illuminate\Support\Facades\Schema;

return new class () extends Migration {
    public function up(): void
    {
        Schema::create('file_revisions', function (Blueprint $table) {
            $table->increments('id');
            $table->unsignedInteger('server_id');
            $table->unsignedInteger('user_id');
            $table->char('path_hash', 64);
            $table->text('path');
            $table->longText('content');
            $table->timestamp('created_at')->useCurrent();
            $table->index(['server_id', 'user_id', 'path_hash', 'created_at'], 'file_revisions_lookup');
            $table->index(['server_id', 'user_id', 'created_at'], 'file_revisions_prune');
        });
    }

    public function down(): void
    {
        Schema::dropIfExists('file_revisions');
    }
};
