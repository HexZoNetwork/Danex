<?php

namespace Pterodactyl\Services\PteroProtect;

use Illuminate\Support\Facades\DB;
use Pterodactyl\Models\ActionLedger;
use RuntimeException;

class ActionLedgerService
{
    public const GENESIS_HASH = '0000000000000000000000000000000000000000000000000000000000000000';

    /**
     * @param array<string,mixed> $data
     */
    public function record(array $data): ActionLedger
    {
        $type = (string) ($data['action_type'] ?? '');
        if (!in_array($type, [
            ActionLedger::TYPE_QUARANTINE,
            ActionLedger::TYPE_RESTORE,
            ActionLedger::TYPE_SUSPEND,
            ActionLedger::TYPE_BAN,
            ActionLedger::TYPE_FIREWALL,
        ], true)) {
            throw new RuntimeException('Unsupported action ledger type.');
        }

        $lock = DB::selectOne("SELECT GET_LOCK('danex_action_ledger', 5) AS acquired");
        if (!$lock || (int) $lock->acquired !== 1) {
            throw new RuntimeException('Could not lock the action ledger.');
        }

        try {
            return DB::transaction(function () use ($data, $type): ActionLedger {
                $previous = DB::table('action_ledger')->orderByDesc('id')->lockForUpdate()->first(['entry_hash']);
                $prevHash = $previous && is_string($previous->entry_hash) && $previous->entry_hash !== ''
                    ? $previous->entry_hash
                    : self::GENESIS_HASH;

                $entry = [
                    'action_id' => (string) ($data['action_id'] ?? bin2hex(random_bytes(16))),
                    'action_type' => $type,
                    'status' => (string) ($data['status'] ?? ActionLedger::STATUS_APPLIED),
                    'reverses_action_id' => $data['reverses_action_id'] ?? null,
                    'server_id' => isset($data['server_id']) ? (int) $data['server_id'] : null,
                    'server_uuid' => isset($data['server_uuid']) ? (string) $data['server_uuid'] : null,
                    'user_id' => isset($data['user_id']) ? (int) $data['user_id'] : null,
                    'actor_type' => (string) ($data['actor_type'] ?? 'admin'),
                    'actor_id' => isset($data['actor_id']) ? (int) $data['actor_id'] : null,
                    'source_path' => isset($data['source_path']) ? (string) $data['source_path'] : null,
                    'quarantine_path' => isset($data['quarantine_path']) ? (string) $data['quarantine_path'] : null,
                    'file_name' => isset($data['file_name']) ? (string) $data['file_name'] : null,
                    'sha256' => isset($data['sha256']) ? (string) $data['sha256'] : null,
                    'size_bytes' => (int) ($data['size_bytes'] ?? 0),
                    'reason' => isset($data['reason']) ? (string) $data['reason'] : null,
                    'policy_version' => isset($data['policy_version']) ? (string) $data['policy_version'] : null,
                    'evidence_json' => $this->encodeEvidence($data['evidence_json'] ?? null),
                    'prev_hash' => $prevHash,
                    'expires_at' => $data['expires_at'] ?? null,
                ];

                $entry['entry_hash'] = $this->hashEntry($entry);

                return ActionLedger::query()->create($entry);
            });
        } finally {
            DB::select('SELECT RELEASE_LOCK(?)', ['danex_action_ledger']);
        }
    }

    /**
     * @return array{ok:bool,checked:int,broken_at:?string}
     */
    public function verifyChain(int $limit = 0): array
    {
        $previous = self::GENESIS_HASH;
        $checked = 0;
        $lastId = 0;

        while ($limit <= 0 || $checked < $limit) {
            $take = $limit <= 0 ? 500 : min(500, $limit - $checked);
            $rows = DB::table('action_ledger')->where('id', '>', $lastId)->orderBy('id')->limit($take)->get();
            if ($rows->isEmpty()) {
                break;
            }

            foreach ($rows as $row) {
                $data = (array) $row;
                $expected = $this->hashEntry($data);
                if (!hash_equals((string) $row->prev_hash, $previous) || !hash_equals((string) $row->entry_hash, $expected)) {
                    return ['ok' => false, 'checked' => $checked, 'broken_at' => (string) $row->action_id];
                }
                $previous = (string) $row->entry_hash;
                $lastId = (int) $row->id;
                $checked++;
            }
        }

        return ['ok' => true, 'checked' => $checked, 'broken_at' => null];
    }

    /**
     * @param array<string,mixed> $entry
     */
    public function hashEntry(array $entry): string
    {
        $fields = [
            (string) ($entry['action_id'] ?? ''),
            (string) ($entry['action_type'] ?? ''),
            (string) ($entry['status'] ?? ''),
            (string) ($entry['reverses_action_id'] ?? ''),
            (string) ($entry['server_id'] ?? ''),
            (string) ($entry['server_uuid'] ?? ''),
            (string) ($entry['user_id'] ?? ''),
            (string) ($entry['actor_type'] ?? ''),
            (string) ($entry['actor_id'] ?? ''),
            (string) ($entry['source_path'] ?? ''),
            (string) ($entry['quarantine_path'] ?? ''),
            (string) ($entry['file_name'] ?? ''),
            (string) ($entry['sha256'] ?? ''),
            (string) ($entry['size_bytes'] ?? ''),
            (string) ($entry['reason'] ?? ''),
            (string) ($entry['evidence_json'] ?? ''),
            (string) ($entry['prev_hash'] ?? ''),
        ];

        return hash('sha256', implode('|', $fields));
    }

    private function encodeEvidence(mixed $evidence): ?string
    {
        if ($evidence === null) {
            return null;
        }
        if (is_string($evidence)) {
            return $evidence;
        }
        $encoded = json_encode($evidence, JSON_UNESCAPED_SLASHES | JSON_UNESCAPED_UNICODE);
        if ($encoded === false) {
            throw new RuntimeException('Unable to encode ledger evidence.');
        }

        return $encoded;
    }
}
