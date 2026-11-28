<?php

use Illuminate\Database\Migrations\Migration;
use Illuminate\Database\Schema\Blueprint;
use Illuminate\Support\Facades\Schema;

return new class extends Migration {
    public function up(): void
    {
        Schema::create('action_ledger', function (Blueprint $table) {
            $table->id();
            $table->char('action_id', 32)->unique();
            $table->string('action_type', 32)->index();
            $table->string('status', 24)->default('applied')->index();
            $table->char('reverses_action_id', 32)->nullable()->unique();

            $table->unsignedInteger('server_id')->nullable()->index();
            $table->string('server_uuid', 64)->nullable()->index();
            $table->unsignedInteger('user_id')->nullable()->index();

            $table->string('actor_type', 24)->default('system');
            $table->unsignedInteger('actor_id')->nullable();

            $table->text('source_path')->nullable();
            $table->text('quarantine_path')->nullable();
            $table->string('file_name', 512)->nullable();
            $table->char('sha256', 64)->nullable();
            $table->unsignedBigInteger('size_bytes')->default(0);
            $table->text('reason')->nullable();
            $table->string('policy_version', 64)->nullable();
            $table->text('evidence_json')->nullable();

            $table->char('prev_hash', 64)->nullable();
            $table->char('entry_hash', 64);

            $table->timestamp('expires_at')->nullable();
            $table->timestamp('reversed_at')->nullable();
            $table->text('reversal_reason')->nullable();
            $table->text('restored_path')->nullable();
            $table->unsignedInteger('restored_by')->nullable();

            $table->timestamps();

            $table->index(['action_type', 'status', 'created_at']);
            $table->index(['server_uuid', 'created_at']);
        });
    }

    public function down(): void
    {
        Schema::dropIfExists('action_ledger');
    }
};
