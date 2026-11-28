<?php

namespace Pterodactyl\Models;

use Illuminate\Database\Eloquent\Model;

class ActionLedger extends Model
{
    protected $table = 'action_ledger';

    public const TYPE_QUARANTINE = 'quarantine';
    public const TYPE_RESTORE = 'restore';
    public const TYPE_SUSPEND = 'suspend';
    public const TYPE_BAN = 'ban';
    public const TYPE_FIREWALL = 'firewall';

    public const STATUS_APPLIED = 'applied';
    public const STATUS_REVERSED = 'reversed';
    public const STATUS_EXPIRED = 'expired';
    public const STATUS_FAILED = 'failed';

    protected $fillable = [
        'action_id',
        'action_type',
        'status',
        'reverses_action_id',
        'server_id',
        'server_uuid',
        'user_id',
        'actor_type',
        'actor_id',
        'source_path',
        'quarantine_path',
        'file_name',
        'sha256',
        'size_bytes',
        'reason',
        'policy_version',
        'evidence_json',
        'prev_hash',
        'entry_hash',
        'expires_at',
        'reversed_at',
        'reversal_reason',
        'restored_path',
        'restored_by',
    ];

    protected $casts = [
        'size_bytes' => 'int',
        'server_id' => 'int',
        'user_id' => 'int',
        'actor_id' => 'int',
        'restored_by' => 'int',
        'expires_at' => 'datetime',
        'reversed_at' => 'datetime',
    ];
}
