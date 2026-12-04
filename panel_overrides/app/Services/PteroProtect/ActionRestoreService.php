<?php

namespace Pterodactyl\Services\PteroProtect;

use Illuminate\Support\Facades\Artisan;
use Pterodactyl\Models\ActionLedger;
use Symfony\Component\Process\Process;
use Throwable;

class ActionRestoreService
{
    public function __construct(private ActionLedgerService $ledger)
    {
    }

    /**
     * @return array{ok:bool,message:string,path:?string}
     */
    public function restore(ActionLedger $entry, string $reason, int $actorId): array
    {
        $reason = trim($reason);
        if (mb_strlen($reason) < 10) {
            return ['ok' => false, 'message' => 'Restore reason must be at least 10 characters.', 'path' => null];
        }

        if ($entry->action_type !== ActionLedger::TYPE_QUARANTINE && $entry->action_type !== ActionLedger::TYPE_SUSPEND) {
            return ['ok' => false, 'message' => 'Only applied quarantine or suspension actions can be reversed.', 'path' => null];
        }
        if ($entry->status !== ActionLedger::STATUS_APPLIED) {
            return ['ok' => false, 'message' => 'Only applied actions can be reversed.', 'path' => null];
        }
        if ($entry->reverses_action_id !== null) {
            return ['ok' => false, 'message' => 'This ledger entry is already a reversal event.', 'path' => null];
        }
        if (ActionLedger::query()->where('reverses_action_id', $entry->action_id)->exists()) {
            return ['ok' => false, 'message' => 'This action already has a reversal entry.', 'path' => null];
        }
        if ($entry->expires_at !== null && $entry->expires_at->isPast()) {
            return ['ok' => false, 'message' => 'The restore window for this action has expired.', 'path' => null];
        }

        if ($entry->action_type === ActionLedger::TYPE_SUSPEND) {
            return $this->unsuspend($entry, $reason, $actorId);
        }

        $source = (string) ($entry->quarantine_path ?? '');
        $target = (string) ($entry->source_path ?? '');
        $uuid = (string) ($entry->server_uuid ?? '');
        if ($source === '' || $target === '' || $uuid === '') {
            return ['ok' => false, 'message' => 'The ledger entry is missing its restore paths.', 'path' => null];
        }

        $volumeRoot = rtrim((string) config('pteroprotect.paths.volumes', '/var/lib/pterodactyl/volumes'), '/');
        $serverRoot = $volumeRoot . '/' . $uuid;
        $dirName = $this->quarantineDirName();
        if (!is_file($source)) {
            $migrated = $this->quarantineRoot() . '/' . $uuid . '/' . $dirName . '/' . basename($source);
            if (is_file($migrated)) {
                $source = $migrated;
            }
        }
        $quarantineRoot = null;
        foreach ([$this->quarantineRoot() . '/' . $uuid . '/' . $dirName, $serverRoot . '/' . $dirName] as $candidate) {
            if ($this->isConfined($source, $candidate)) {
                $quarantineRoot = $candidate;
                break;
            }
        }
        if ($quarantineRoot === null || !$this->isConfined($source, $quarantineRoot)
            || !$this->isConfined($target, $serverRoot)) {
            return ['ok' => false, 'message' => 'Restore paths are outside the server volume.', 'path' => null];
        }
        if (str_contains($source, "\0") || str_contains($target, "\0") || str_contains($source, '..') || str_contains($target, '..')) {
            return ['ok' => false, 'message' => 'Restore paths contain unsafe segments.', 'path' => null];
        }

        $script = $this->scriptPath();
        if ($script === null) {
            return ['ok' => false, 'message' => 'Restore helper is not installed. Run setup.sh first.', 'path' => null];
        }

        $command = [$script,
            '--source', $source,
            '--target', $target,
            '--volume-root', $volumeRoot,
            '--quarantine-root', $quarantineRoot,
            '--expected-size', (string) (int) $entry->size_bytes,
        ];
        if (is_string($entry->sha256) && preg_match('/^[a-f0-9]{64}$/i', $entry->sha256) === 1) {
            $command[] = '--expected-sha256';
            $command[] = strtolower($entry->sha256);
        }

        if (function_exists('posix_geteuid') && posix_geteuid() !== 0) {
            array_unshift($command, '/usr/bin/sudo', '-n');
        }

        $process = new Process($command);
        $process->setTimeout(60);
        $process->run();
        if (!$process->isSuccessful()) {
            $output = trim($process->getOutput() . "\n" . $process->getErrorOutput());
            return ['ok' => false, 'message' => 'Restore failed: ' . ($output !== '' ? $output : 'helper returned an error'), 'path' => null];
        }

        $this->ledger->record([
            'action_type' => ActionLedger::TYPE_RESTORE,
            'status' => ActionLedger::STATUS_APPLIED,
            'reverses_action_id' => $entry->action_id,
            'server_id' => $entry->server_id,
            'server_uuid' => $entry->server_uuid,
            'user_id' => $entry->user_id,
            'actor_type' => 'admin',
            'actor_id' => $actorId,
            'source_path' => $target,
            'quarantine_path' => null,
            'file_name' => $entry->file_name,
            'sha256' => $entry->sha256,
            'size_bytes' => $entry->size_bytes,
            'reason' => $reason,
            'policy_version' => $entry->policy_version,
            'evidence_json' => [
                'restored_from' => $source,
                'restored_to' => $target,
                'reverses' => $entry->action_id,
            ],
        ]);

        return ['ok' => true, 'message' => 'Quarantined file restored.', 'path' => $target];
    }

    /**
     * @return array{ok:bool,message:string,path:?string}
     */
    private function unsuspend(ActionLedger $entry, string $reason, int $actorId): array
    {
        $serverId = (int) $entry->server_id;
        if ($serverId <= 0) {
            return ['ok' => false, 'message' => 'The suspension entry has no server id.', 'path' => null];
        }

        try {
            $code = Artisan::call('p:server:guard-suspension', [
                'server' => $serverId,
                '--action' => 'unsuspend',
                '--reason' => $reason,
            ]);
        } catch (Throwable $exception) {
            return ['ok' => false, 'message' => 'Unsuspend failed: ' . $exception->getMessage(), 'path' => null];
        }
        if ($code !== 0) {
            return ['ok' => false, 'message' => 'The panel refused to unsuspend this server.', 'path' => null];
        }

        $this->ledger->record([
            'action_type' => ActionLedger::TYPE_RESTORE,
            'status' => ActionLedger::STATUS_APPLIED,
            'reverses_action_id' => $entry->action_id,
            'server_id' => $entry->server_id,
            'server_uuid' => $entry->server_uuid,
            'user_id' => $entry->user_id,
            'actor_type' => 'admin',
            'actor_id' => $actorId,
            'source_path' => null,
            'quarantine_path' => null,
            'file_name' => null,
            'sha256' => null,
            'size_bytes' => 0,
            'reason' => $reason,
            'policy_version' => $entry->policy_version,
            'evidence_json' => [
                'action' => 'unsuspend',
                'server_id' => $serverId,
                'reverses' => $entry->action_id,
            ],
        ]);

        return ['ok' => true, 'message' => 'Server suspension reversed.', 'path' => null];
    }

    private function quarantineRoot(): string
    {
        $home = rtrim((string) config('pteroprotect.paths.home', '/pteroprotect'), '/');
        $raw = @file_get_contents($home . '/config.json');
        $config = is_string($raw) ? json_decode($raw, true) : null;
        $root = is_array($config) ? ($config['runtime']['quarantine_root'] ?? null) : null;
        if (is_string($root) && str_starts_with($root, '/')
            && !str_contains($root, '/../') && !str_contains($root, "\0")) {
            return rtrim($root, '/');
        }

        return '/pteroprotect/quarantine';
    }

    private function quarantineDirName(): string
    {
        $home = rtrim((string) config('pteroprotect.paths.home', '/pteroprotect'), '/');
        $raw = @file_get_contents($home . '/config.json');
        $config = is_string($raw) ? json_decode($raw, true) : null;
        $name = is_array($config) ? ($config['runtime']['quarantine_dir_name'] ?? null) : null;
        if (is_string($name) && preg_match('/^\.[A-Za-z0-9._-]{1,64}$/', $name) === 1) {
            return $name;
        }

        return '.dann_quarantine';
    }

    private function isConfined(string $path, string $root): bool
    {
        $root = rtrim($root, '/');
        if ($path === '' || !str_starts_with($path, '/')) {
            return false;
        }
        $normalized = $this->normalize($path);
        $rootNormalized = $this->normalize($root);

        return $normalized !== $rootNormalized && str_starts_with($normalized, $rootNormalized . '/');
    }

    private function normalize(string $path): string
    {
        $parts = [];
        foreach (explode('/', $path) as $part) {
            if ($part === '' || $part === '.') {
                continue;
            }
            if ($part === '..') {
                array_pop($parts);
                continue;
            }
            $parts[] = $part;
        }

        return '/' . implode('/', $parts);
    }

    private function scriptPath(): ?string
    {
        $candidates = [
            (string) config('pteroprotect.paths.action_restore', ''),
            '/pteroprotect/scripts/action_restore.sh',
            base_path('../scripts/action_restore.sh'),
            base_path('scripts/action_restore.sh'),
        ];
        foreach ($candidates as $candidate) {
            if ($candidate !== '' && is_file($candidate) && is_executable($candidate)) {
                return $candidate;
            }
        }

        return null;
    }
}
