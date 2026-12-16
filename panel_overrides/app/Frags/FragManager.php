<?php

namespace Pterodactyl\Frags;

use Illuminate\Support\Facades\Artisan;
use Illuminate\Support\Facades\File;
use Illuminate\Support\Facades\Log;
use Illuminate\Support\Facades\Route;
use Pterodactyl\Http\Middleware\AdminAuthenticate;
use Pterodactyl\Http\Middleware\RequireTwoFactorAuthentication;
use RecursiveDirectoryIterator;
use RecursiveIteratorIterator;
use FilesystemIterator;
use RuntimeException;
use Throwable;
use ZipArchive;

class FragManager
{
    private ?array $cache = null;

    private array $errors = [];

    private array $lastWarnings = [];

    private readonly string $storagePath;

    private readonly string $backupPath;

    private readonly string $lockFile;

    private readonly string $auditFile;

    private readonly string $runtimeErrorsFile;

    private readonly string $safeModeFile;

    private readonly string $tmpPath;

    private readonly FragSettings $settingsStore;

    private readonly FragValidator $validator;

    private readonly FragSignature $signature;

    private readonly ?FragRegistry $registry;

    private array $options;

    public function __construct(
        private readonly string $basePath,
        private readonly string $statePath,
        private readonly string $settingsPath,
        private readonly bool $allowUploads = true,
        ?string $storagePath = null,
        ?FragValidator $validator = null,
        ?FragSettings $settingsStore = null,
        ?FragSignature $signature = null,
        ?FragRegistry $registry = null,
        array $options = [],
    ) {
        $this->storagePath = $storagePath ?: dirname($this->statePath);
        $this->backupPath = $this->storagePath . DIRECTORY_SEPARATOR . 'backups';
        $this->lockFile = $this->storagePath . DIRECTORY_SEPARATOR . 'installed.json';
        $this->auditFile = $this->storagePath . DIRECTORY_SEPARATOR . 'audit.log';
        $this->runtimeErrorsFile = $this->storagePath . DIRECTORY_SEPARATOR . 'errors.json';
        $this->safeModeFile = $this->storagePath . DIRECTORY_SEPARATOR . 'safe-mode.json';
        $this->tmpPath = $this->storagePath . DIRECTORY_SEPARATOR . 'tmp';
        $this->options = array_replace([
            'require_signature' => false,
            'trusted_keys' => [],
            'backup_limit' => 5,
            'php_lint' => true,
            'allow_symlinks' => false,
            'extract_max_mb' => 100,
            'max_files' => 5000,
        ], $options);
        $this->settingsStore = $settingsStore ?? new FragSettings($this->settingsPath);
        $this->validator = $validator ?? new FragValidator((bool) $this->options['php_lint']);
        $this->signature = $signature ?? new FragSignature();
        $this->registry = $registry;

        File::ensureDirectoryExists($this->basePath);
        File::ensureDirectoryExists($this->storagePath);
        File::ensureDirectoryExists($this->settingsPath);
        File::ensureDirectoryExists($this->backupPath);
        File::ensureDirectoryExists($this->tmpPath);
    }

    public function all(): array
    {
        if ($this->cache !== null) {
            return $this->cache;
        }

        $state = $this->readJson($this->statePath);
        $frags = [];
        $this->errors = [];
        foreach (File::directories($this->basePath) as $directory) {
            $manifestPath = $directory . DIRECTORY_SEPARATOR . 'frag.json';
            if (!is_file($manifestPath)) {
                continue;
            }

            $manifest = $this->readJson($manifestPath);
            $id = (string) ($manifest['id'] ?? basename($directory));
            if (!preg_match('/^[a-z0-9][a-z0-9._-]{1,63}$/', $id)) {
                $this->errors[] = basename($directory) . ': invalid id';
                continue;
            }
            if (isset($frags[$id])) {
                $this->errors[] = basename($directory) . ': duplicate Frag id ' . $id;
                continue;
            }
            if (!in_array((string) ($manifest['type'] ?? 'plugin'), FragValidator::TYPES, true)) {
                $this->errors[] = $id . ': invalid type';
                continue;
            }

            try {
                $saved = $this->settingsStore->loadSaved($id, $manifest);
            } catch (Throwable $exception) {
                $this->recordError($id, 'settings', $exception);
                $saved = [];
            }

            $frags[$id] = new Frag(
                $id,
                $directory,
                $manifest,
                (bool) ($state[$id] ?? false),
                $saved,
            );
        }

        ksort($frags);
        uasort($frags, static function (Frag $left, Frag $right): int {
            return $left->priority() <=> $right->priority() ?: strcmp($left->id, $right->id);
        });
        $this->cache = $frags;

        return $frags;
    }

    public function errors(): array
    {
        $this->all();

        return $this->errors;
    }

    public function runtimeErrors(): array
    {
        $errors = $this->readJson($this->runtimeErrorsFile);
        $entries = $errors['entries'] ?? [];

        return is_array($entries) ? array_reverse(array_slice($entries, -50)) : [];
    }

    public function lastWarnings(): array
    {
        return $this->lastWarnings;
    }

    public function enabled(): array
    {
        if ($this->safeMode()) {
            return [];
        }

        return array_filter($this->all(), static fn (Frag $frag): bool => $frag->enabled);
    }

    public function safeMode(): bool
    {
        if (!is_file($this->safeModeFile)) {
            return false;
        }
        $state = $this->readJson($this->safeModeFile);

        return ($state['enabled'] ?? false) === true;
    }

    public function setSafeMode(bool $enabled): void
    {
        $this->withLock(function () use ($enabled): void {
            $this->writeJson($this->safeModeFile, [
                'enabled' => $enabled,
                'updated_at' => gmdate('c'),
            ]);
            $this->audit($enabled ? 'safe_mode.on' : 'safe_mode.off');
            $this->cache = null;
            $this->clearCaches();
        });
    }

    public function adminMenu(callable $can): array
    {
        $items = [];
        foreach ($this->enabled() as $frag) {
            $menu = $frag->adminMenu();
            if ($menu === null || $frag->adminView() === null || ($frag->schemaVersion() >= 2 && !$frag->can('admin'))) {
                continue;
            }
            $permission = $frag->adminPermission();
            if ($permission !== null && !$can($permission)) {
                continue;
            }
            $items[] = [
                'id' => $frag->id,
                'label' => $menu['label'],
                'icon' => $menu['icon'],
                'group' => $menu['group'] ?? 'Frags',
                'order' => $menu['order'] ?? 100,
                'route' => 'admin.frags.tool',
                'params' => ['id' => $frag->id],
                'path' => 'admin/frags/' . $frag->id,
            ];
        }
        usort($items, static fn (array $left, array $right): int => ($left['order'] <=> $right['order']) ?: strcmp($left['id'], $right['id']));

        return $items;
    }

    public function find(string $id): ?Frag
    {
        return $this->all()[$id] ?? null;
    }

    public function setEnabled(string $id, bool $enabled): Frag
    {
        $this->withLock(function () use ($id, $enabled): void {
            $frag = $this->find($id);
            if (!$frag) {
                throw new RuntimeException('Frag not found.');
            }

            if ($enabled) {
                $validation = $this->validator->validate($frag->path);
                if (!$validation['ok']) {
                    throw new RuntimeException('This Frag cannot be enabled.' . "\n" . implode("\n", $validation['errors']));
                }
                $signature = $this->signatureStatus($frag);
                if ($signature['status'] === 'invalid') {
                    throw new RuntimeException('This Frag has an invalid signature.' . "\n" . implode("\n", $signature['errors']));
                }
                if (($this->options['require_signature'] ?? false) && $signature['status'] !== 'valid') {
                    throw new RuntimeException('This panel requires a trusted Frag signature.');
                }
                $dependencies = $this->dependencyStatus($frag, true);
                if (!$dependencies['ok']) {
                    throw new RuntimeException($this->dependencyMessage($dependencies));
                }
                $this->runMigrations($frag);
                if ($this->lockEntry($id) === null) {
                    $this->runLifecycle($frag, 'install', ['first_enable' => true]);
                }
            } else {
                $dependents = $this->enabledDependents($id);
                if ($dependents !== []) {
                    throw new RuntimeException('Cannot disable ' . $id . '; it is required by: ' . implode(', ', $dependents) . '.');
                }
            }

            $state = $this->readJson($this->statePath);
            if ($enabled) {
                $state[$id] = true;
            } else {
                unset($state[$id]);
            }
            $this->writeJson($this->statePath, $state);
            $this->updateLock($id, ['enabled' => $enabled, 'updated_at' => gmdate('c')]);
            $this->audit($enabled ? 'enable' : 'disable', ['frag' => $id]);
            $this->cache = null;
            $this->clearCaches();
        });

        $frag = $this->find($id);
        if (!$frag) {
            throw new RuntimeException('Frag not found.');
        }

        return $frag;
    }

    public function saveSettings(string $id, array $settings): array
    {
        $result = [];
        $this->withLock(function () use ($id, $settings, &$result): void {
            $frag = $this->find($id);
            if (!$frag) {
                throw new RuntimeException('Frag not found.');
            }
            $result = $this->settingsStore->save($id, $frag->manifest, $settings);
            $this->audit('settings', ['frag' => $id]);
            $this->cache = null;
        });

        return $result;
    }

    public function remove(string $id, bool $force = false): void
    {
        $this->withLock(function () use ($id, $force): void {
            $frag = $this->find($id);
            if (!$frag) {
                throw new RuntimeException('Frag not found.');
            }
            if (!$force) {
                $dependents = $this->enabledDependents($id);
                if ($dependents !== []) {
                    throw new RuntimeException('Cannot remove ' . $id . '; it is required by: ' . implode(', ', $dependents) . '. Disable the dependent Frags first.');
                }
            }
            if ($force) {
                try {
                    $this->runLifecycle($frag, 'uninstall');
                } catch (Throwable $exception) {
                    $this->recordError($id, 'uninstall', $exception);
                }
            } else {
                $this->runLifecycle($frag, 'uninstall');
            }
            $backup = $this->nextBackupPath($id) . '-removed';
            $this->moveDirectory($frag->path, $backup);
            $state = $this->readJson($this->statePath);
            unset($state[$id]);
            $this->writeJson($this->statePath, $state);
            File::delete($this->settingsStore->path($id));
            $this->updateLock($id, null);
            $this->audit('remove', ['frag' => $id, 'backup' => $backup]);
            $this->cache = null;
            $this->clearCaches();
        });
    }

    public function installFromZip(string $zipPath, array $options = []): Frag
    {
        $this->lastWarnings = [];
        $installed = null;
        $this->withLock(function () use ($zipPath, $options, &$installed): void {
            if (!$this->allowUploads) {
                throw new RuntimeException('Frag uploads are disabled.');
            }
            if (!class_exists(ZipArchive::class)) {
                throw new RuntimeException('The PHP zip extension is required to install Frags.');
            }
            if (!is_file($zipPath)) {
                throw new RuntimeException('The uploaded archive could not be read.');
            }

            $zip = new ZipArchive();
            if ($zip->open($zipPath) !== true) {
                throw new RuntimeException('The uploaded archive could not be opened.');
            }
            $tmp = $this->tmpPath . DIRECTORY_SEPARATOR . 'install-' . bin2hex(random_bytes(8));
            File::ensureDirectoryExists($tmp);
            $backup = null;
            $destination = null;
            $upgrade = false;
            try {
                $this->inspectZip($zip);
                if (!$zip->extractTo($tmp)) {
                    throw new RuntimeException('The archive could not be extracted.');
                }
            } finally {
                $zip->close();
            }

            try {
                $this->assertNoSymlinks($tmp);
                $root = $this->locateRoot($tmp);
                $validation = $this->validator->validate($root);
                if (!$validation['ok']) {
                    throw new RuntimeException('Frag validation failed.' . "\n" . implode("\n", $validation['errors']));
                }
                $manifest = $validation['manifest'];
                $id = (string) ($manifest['id'] ?? '');
                $expected = isset($options['expected_id']) ? (string) $options['expected_id'] : null;
                if ($expected !== null && $id !== $expected) {
                    throw new RuntimeException('The archive contains ' . $id . ', not ' . $expected . '.');
                }
                $signature = $this->signature->verify($root, (array) ($this->options['trusted_keys'] ?? []));
                if ($signature['status'] === 'invalid') {
                    throw new RuntimeException('Frag signature verification failed.' . "\n" . implode("\n", $signature['errors']));
                }
                if (($this->options['require_signature'] ?? false) && $signature['status'] !== 'valid') {
                    throw new RuntimeException('This panel requires a trusted Frag signature.');
                }
                $this->lastWarnings = array_merge($validation['warnings'], $signature['warnings']);
                $destination = $this->basePath . DIRECTORY_SEPARATOR . $id;
                $existing = $this->find($id);
                $oldLockEntry = $this->lockEntry($id);
                $force = (bool) ($options['force'] ?? false);
                if ($existing !== null) {
                    if (!$force) {
                        throw new RuntimeException('A Frag with this id is already installed.');
                    }
                    $allowDowngrade = (bool) ($options['allow_downgrade'] ?? false);
                    if (!$allowDowngrade && version_compare($manifest['version'], $existing->version(), '<=')) {
                        throw new RuntimeException('The new version must be greater than the installed version.');
                    }
                    $upgrade = true;
                    $backup = $this->nextBackupPath($id);
                    $this->moveDirectory($existing->path, $backup);
                } elseif (is_dir($destination)) {
                    throw new RuntimeException('The Frag destination already exists.');
                }

                try {
                    $this->moveDirectory($root, $destination);
                } catch (Throwable $exception) {
                    if ($backup !== null) {
                        $this->moveDirectory($backup, $destination);
                    }
                    throw $exception;
                }

                $wasEnabled = $existing?->enabled ?? false;
                $enable = (bool) ($options['enable'] ?? false) || $wasEnabled;
                $this->cache = null;
                $newFrag = new Frag($id, $destination, $manifest, $enable, $this->settingsStore->loadSaved($id, $manifest));
                if ($enable) {
                    $dependencies = $this->dependencyStatus($newFrag, true);
                    if (!$dependencies['ok']) {
                        $this->rollbackInstall($destination, $backup, $upgrade, $oldLockEntry);
                        throw new RuntimeException($this->dependencyMessage($dependencies));
                    }
                }

                try {
                    $this->runMigrations($newFrag);
                    $this->runLifecycle($newFrag, $upgrade ? 'upgrade' : 'install');
                    $this->runLifecycle($newFrag, 'health');
                } catch (Throwable $exception) {
                    $this->rollbackInstall($destination, $backup, $upgrade, $oldLockEntry);
                    throw $exception;
                }

                $state = $this->readJson($this->statePath);
                if ($enable) {
                    $state[$id] = true;
                } else {
                    unset($state[$id]);
                }
                $this->writeJson($this->statePath, $state);
                $this->recordLock($newFrag, $existing, $backup, $upgrade, (string) ($options['source'] ?? 'upload'));
                $this->audit($upgrade ? 'upgrade' : 'install', [
                    'frag' => $id,
                    'version' => $manifest['version'],
                    'backup' => $backup,
                    'signature' => $signature['status'],
                ]);
                if ($backup !== null) {
                    $this->pruneBackups($id);
                }
                $this->cache = null;
                $this->clearCaches();
                $installed = $this->find($id);
                if ($installed === null) {
                    throw new RuntimeException('The installed Frag could not be loaded.');
                }
            } finally {
                if (is_dir($tmp)) {
                    File::deleteDirectory($tmp);
                }
            }
        });

        if (!$installed instanceof Frag) {
            throw new RuntimeException('The Frag could not be installed.');
        }

        return $installed;
    }

    public function installFromRegistry(string $id): Frag
    {
        if ($this->registry === null) {
            throw new RuntimeException('No Frag registry is configured.');
        }
        $zip = $this->tmpPath . DIRECTORY_SEPARATOR . 'registry-' . $id . '-' . bin2hex(random_bytes(6)) . '.zip';
        try {
            $this->registry->download($id, $zip);

            return $this->installFromZip($zip, [
                'force' => true,
                'expected_id' => $id,
                'source' => 'registry',
            ]);
        } finally {
            @unlink($zip);
        }
    }

    public function rollback(string $id): Frag
    {
        $this->withLock(function () use ($id): void {
            $frag = $this->find($id);
            if (!$frag) {
                throw new RuntimeException('Frag not found.');
            }
            $backups = $this->listBackups($id);
            if ($backups === []) {
                throw new RuntimeException('No backups are available for this Frag.');
            }
            $latest = $backups[count($backups) - 1];
            $preserved = $this->nextBackupPath($id) . '-pre-rollback';
            $this->moveDirectory($frag->path, $preserved);
            try {
                $this->moveDirectory($latest, $frag->path);
            } catch (Throwable $exception) {
                $this->moveDirectory($preserved, $frag->path);
                throw $exception;
            }
            $this->cache = null;
            $this->pruneBackups($id);
            $newFrag = $this->find($id);
            if ($newFrag !== null) {
                $this->runLifecycle($newFrag, 'health');
                $this->updateLock($id, [
                    'version' => $newFrag->version(),
                    'hash' => hash_file('sha256', $newFrag->path . DIRECTORY_SEPARATOR . 'frag.json'),
                    'updated_at' => gmdate('c'),
                ]);
            }
            $this->audit('rollback', ['frag' => $id, 'backup' => $latest]);
            $this->cache = null;
            $this->clearCaches();
        });

        $frag = $this->find($id);
        if (!$frag) {
            throw new RuntimeException('Frag not found after rollback.');
        }

        return $frag;
    }

    public function exportZip(string $id): string
    {
        if (!class_exists(ZipArchive::class)) {
            throw new RuntimeException('The PHP zip extension is required to export Frags.');
        }
        $frag = $this->find($id);
        if (!$frag) {
            throw new RuntimeException('Frag not found.');
        }
        $output = $this->tmpPath . DIRECTORY_SEPARATOR . 'export-' . $id . '-' . bin2hex(random_bytes(6)) . '.zip';
        $zip = new ZipArchive();
        if ($zip->open($output, ZipArchive::CREATE | ZipArchive::OVERWRITE) !== true) {
            throw new RuntimeException('Could not create the Frag export.');
        }
        try {
            $iterator = new RecursiveIteratorIterator(
                new RecursiveDirectoryIterator($frag->path, FilesystemIterator::SKIP_DOTS)
            );
            foreach ($iterator as $file) {
                if (!$file->isFile() || $file->isLink()) {
                    continue;
                }
                $relative = str_replace('\\', '/', substr($file->getPathname(), strlen($frag->path) + 1));
                if (preg_match('#^(\.git|node_modules)/#', $relative) === 1 || $relative === '.DS_Store') {
                    continue;
                }
                $zip->addFile($file->getPathname(), $relative);
            }
        } finally {
            $zip->close();
        }

        return $output;
    }

    public function boot(Hooks $hooks, FragAssets $assets): void
    {
        if ($this->safeMode()) {
            return;
        }
        foreach ($this->enabled() as $frag) {
            try {
                if (($frag->schemaVersion() >= 2 && !$frag->can('assets'))) {
                    // Capability enforcement still allows v1 manifests for compatibility.
                } else {
                    foreach ($frag->assetEntries('css') as $entry) {
                        $assets->addStyle($this->assetUrl($frag, $entry['path']), $entry['attributes']);
                    }
                    foreach ($frag->assetEntries('js') as $entry) {
                        $assets->addScript($this->assetUrl($frag, $entry['path']), $entry['attributes']);
                    }
                }

                if (!($frag->schemaVersion() >= 2 && !$frag->can('boot'))) {
                    $boot = $frag->bootFile();
                    if ($boot !== null) {
                        $manager = $this;
                        (static function (string $__boot) use ($frag, $hooks, $assets, $manager): void {
                            $settings = $frag->settings();
                            require $__boot;
                        })($boot);
                    }
                }

                foreach (['admin', 'client', 'public'] as $scope) {
                    if ($frag->schemaVersion() >= 2 && !$frag->can('routes.' . $scope)) {
                        continue;
                    }
                    $routes = $frag->routesFile($scope);
                    if ($routes !== null) {
                        $this->loadRoutes($frag, $routes, $scope, $hooks, $assets);
                    }
                }

                if (app()->runningInConsole() && !($frag->schemaVersion() >= 2 && !$frag->can('commands'))) {
                    $this->bootCommands($frag);
                }
            } catch (Throwable $exception) {
                $this->recordError($frag->id, 'boot', $exception);
            }
        }
    }

    public function assetUrl(Frag $frag, string $asset): string
    {
        $segments = array_map('rawurlencode', explode('/', $asset));
        $version = $frag->version();
        $file = $frag->safeFile($asset);
        if ($file !== null) {
            $version .= '-' . filemtime($file) . '-' . filesize($file);
        }

        return url('frags/assets/' . rawurlencode($frag->id) . '/' . implode('/', $segments) . '?v=' . rawurlencode($version));
    }

    public function signatureStatus(Frag $frag): array
    {
        return $this->signature->verify($frag->path, (array) ($this->options['trusted_keys'] ?? []));
    }

    public function dependencyStatus(Frag $frag, ?bool $enabling = null): array
    {
        $enabling ??= !$frag->enabled;
        $state = $this->readJson($this->statePath);
        $enabled = [];
        foreach ($this->all() as $id => $item) {
            $active = $id === $frag->id ? $enabling : (bool) ($state[$id] ?? false);
            if ($active) {
                $enabled[$id] = $item;
            }
        }
        $missing = [];
        $mismatch = [];
        foreach ($frag->requires() as $name => $range) {
            if ($name === 'danex' || $name === 'pterodactyl') {
                continue;
            }
            if (!isset($enabled[$name])) {
                $provided = false;
                foreach ($enabled as $other) {
                    if (in_array($name, $other->provides(), true)) {
                        $provided = true;
                        break;
                    }
                }
                if (!$provided) {
                    $missing[] = $name;
                }
                continue;
            }
            if (!$this->satisfies($enabled[$name]->version(), (string) $range)) {
                $mismatch[] = $name;
            }
        }
        $conflicts = [];
        foreach ($enabled as $id => $other) {
            if ($id === $frag->id) {
                continue;
            }
            $conflicts = array_merge($conflicts, $this->conflictingIds($frag, $other));
        }
        $dependents = [];
        foreach ($enabled as $id => $other) {
            if ($id !== $frag->id && array_key_exists($frag->id, $other->requires())) {
                $dependents[] = $id;
            }
        }

        return [
            'ok' => $missing === [] && $mismatch === [] && $conflicts === [],
            'missing' => array_values(array_unique($missing)),
            'mismatch' => array_values(array_unique($mismatch)),
            'conflicts' => array_values(array_unique($conflicts)),
            'dependents' => array_values(array_unique($dependents)),
        ];
    }

    public function enabledDependents(string $id): array
    {
        $dependents = [];
        foreach ($this->enabled() as $frag) {
            if ($frag->id !== $id && array_key_exists($id, $frag->requires())) {
                $dependents[] = $frag->id;
            }
        }

        return $dependents;
    }

    public function validateInstalled(): array
    {
        $results = [];
        foreach ($this->all() as $frag) {
            $validation = $this->validator->validate($frag->path);
            $signature = $this->signatureStatus($frag);
            $dependencies = $this->dependencyStatus($frag, $frag->enabled);
            $results[$frag->id] = [
                'ok' => $validation['ok'] && $signature['status'] !== 'invalid' && $dependencies['ok'],
                'errors' => array_merge($validation['errors'], $signature['errors'], $dependencies['missing'], $dependencies['mismatch'], $dependencies['conflicts']),
                'warnings' => array_merge($validation['warnings'], $signature['warnings']),
                'signature' => $signature,
                'dependencies' => $dependencies,
            ];
        }

        return $results;
    }

    public function listBackups(string $id): array
    {
        $root = $this->backupPath . DIRECTORY_SEPARATOR . $id;
        if (!is_dir($root)) {
            return [];
        }
        $backups = [];
        foreach (File::directories($root) as $directory) {
            if (preg_match('/^\d+$/', basename($directory)) === 1) {
                $backups[] = $directory;
            }
        }
        sort($backups, SORT_STRING);

        return $backups;
    }

    public function registry(): ?FragRegistry
    {
        return $this->registry;
    }

    public function registryIndex(): array
    {
        return $this->registry?->load() ?? ['schemaVersion' => 1, 'updatedAt' => null, 'frags' => []];
    }

    public function updates(): array
    {
        if ($this->registry === null) {
            return [];
        }
        $updates = [];
        foreach ($this->all() as $frag) {
            $entry = $this->registry->updateFor($frag->manifest);
            if ($entry !== null) {
                $updates[$frag->id] = $entry;
            }
        }

        return $updates;
    }

    public function dependencyMessage(array $status): string
    {
        $parts = [];
        if ($status['missing'] !== []) {
            $parts[] = 'missing: ' . implode(', ', $status['missing']);
        }
        if ($status['mismatch'] !== []) {
            $parts[] = 'version mismatch: ' . implode(', ', $status['mismatch']);
        }
        if ($status['conflicts'] !== []) {
            $parts[] = 'conflicts: ' . implode(', ', $status['conflicts']);
        }

        return 'Frag dependencies are not satisfied (' . implode('; ', $parts) . ').';
    }

    public function recordError(string $frag, string $area, Throwable $exception): void
    {
        try {
            $data = $this->readJson($this->runtimeErrorsFile);
            $entries = is_array($data['entries'] ?? null) ? $data['entries'] : [];
            $entries[] = [
                'at' => gmdate('c'),
                'frag' => $frag,
                'area' => $area,
                'error' => $exception->getMessage(),
            ];
            $this->writeJson($this->runtimeErrorsFile, ['entries' => array_slice($entries, -100)]);
        } catch (Throwable) {
            // Logging must never take down the panel.
        }
        Log::warning('Frag runtime error', [
            'frag' => $frag,
            'area' => $area,
            'error' => $exception->getMessage(),
        ]);
    }

    private function loadRoutes(Frag $frag, string $file, string $scope, Hooks $hooks, FragAssets $assets): void
    {
        try {
            $manager = $this;
            $middleware = match ($scope) {
                'admin' => ['web', 'auth.session', RequireTwoFactorAuthentication::class, AdminAuthenticate::class],
                'client' => ['web', 'auth.session', RequireTwoFactorAuthentication::class],
                'public' => ['web'],
            };
            $prefix = match ($scope) {
                'admin' => 'admin/frags/' . $frag->id,
                'client' => 'frags/client/' . $frag->id,
                'public' => 'frags/public/' . $frag->id,
            };
            $name = $scope === 'admin' ? 'frags.' . $frag->id . '.' : 'frags.' . $frag->id . '.' . $scope . '.';
            Route::middleware($middleware)
                ->prefix($prefix)
                ->name($name)
                ->group(static function () use ($frag, $file, $manager, $hooks, $assets, $scope): void {
                    $settings = $frag->settings();
                    require $file;
                });
        } catch (Throwable $exception) {
            $this->recordError($frag->id, 'routes.' . $scope, $exception);
        }
    }

    private function bootCommands(Frag $frag): void
    {
        foreach ($frag->commandFiles() as $file) {
            try {
                $manager = $this;
                $commands = (static function (string $__file) use ($frag, $manager): mixed {
                    $settings = $frag->settings();
                    return require $__file;
                })($file);
                if (is_array($commands) && $commands !== []) {
                    Artisan::starting(static function ($artisan) use ($commands): void {
                        $artisan->resolveCommands($commands);
                    });
                }
            } catch (Throwable $exception) {
                $this->recordError($frag->id, 'commands', $exception);
            }
        }
    }

    private function runLifecycle(Frag $frag, string $event, array $context = []): void
    {
        $file = $frag->lifecycleFile($event);
        if ($file === null) {
            return;
        }
        $level = ob_get_level();
        try {
            ob_start();
            $manager = $this;
            $hooks = app()->bound(Hooks::class) ? app(Hooks::class) : new Hooks();
            $assets = app()->bound(FragAssets::class) ? app(FragAssets::class) : new FragAssets();
            $result = (static function (string $__file) use ($frag, $manager, $hooks, $assets, $event, $context): mixed {
                $settings = $frag->settings();
                return require $__file;
            })($file);
            ob_end_clean();
            if ($result === false || (is_array($result) && ($result['ok'] ?? true) === false)) {
                throw new RuntimeException('Frag lifecycle "' . $event . '" reported failure.');
            }
        } catch (Throwable $exception) {
            while (ob_get_level() > $level) {
                ob_end_clean();
            }
            throw new RuntimeException('Frag lifecycle "' . $event . '" failed: ' . $exception->getMessage(), 0, $exception);
        }
    }

    private function runMigrations(Frag $frag): void
    {
        $files = $frag->migrations();
        if ($files === []) {
            return;
        }
        $lock = $this->readLock();
        $entry = $lock['frags'][$frag->id] ?? [];
        $applied = is_array($entry['migrations'] ?? null) ? $entry['migrations'] : [];
        foreach ($files as $file) {
            $name = basename($file);
            $hash = hash_file('sha256', $file);
            if (($applied[$name] ?? null) === $hash) {
                continue;
            }
            try {
                $manager = $this;
                (static function (string $__file) use ($frag, $manager): void {
                    $settings = $frag->settings();
                    require $__file;
                })($file);
            } catch (Throwable $exception) {
                throw new RuntimeException('Frag migration "' . $name . '" failed: ' . $exception->getMessage(), 0, $exception);
            }
            $applied[$name] = $hash;
            $lock['frags'][$frag->id] = array_replace($entry, [
                'id' => $frag->id,
                'migrations' => $applied,
                'updated_at' => gmdate('c'),
            ]);
            $this->writeLock($lock);
        }
    }

    private function inspectZip(ZipArchive $zip): void
    {
        $maxFiles = (int) ($this->options['max_files'] ?? 5000);
        $maxBytes = (int) ($this->options['extract_max_mb'] ?? 100) * 1024 * 1024;
        if ($zip->numFiles > $maxFiles) {
            throw new RuntimeException('The archive contains too many files.');
        }
        $total = 0;
        for ($index = 0; $index < $zip->numFiles; $index++) {
            $name = (string) $zip->getNameIndex($index);
            $normalized = str_replace('\\', '/', $name);
            if ($normalized === '' || str_contains($normalized, "\0") || str_starts_with($normalized, '/') || preg_match('#^[A-Za-z]:/#', $normalized) === 1) {
                throw new RuntimeException('The archive contains an unsafe path.');
            }
            $parts = explode('/', $normalized);
            if (in_array('..', $parts, true)) {
                throw new RuntimeException('The archive contains an unsafe path.');
            }
            if (in_array($parts[0], ['.git', 'node_modules'], true)) {
                throw new RuntimeException('The archive contains developer-only files.');
            }
            $stat = $zip->statIndex($index);
            $total += (int) ($stat['size'] ?? 0);
            if ($total > $maxBytes) {
                throw new RuntimeException('The archive expands beyond the allowed size.');
            }
            $operations = 0;
            $attributes = 0;
            if ($zip->getExternalAttributesIndex($index, $operations, $attributes)) {
                $mode = ($attributes >> 16) & 0170000;
                if ($mode === 0120000) {
                    throw new RuntimeException('The archive contains a symlink.');
                }
            }
        }
    }

    private function assertNoSymlinks(string $directory): void
    {
        $iterator = new RecursiveIteratorIterator(
            new RecursiveDirectoryIterator($directory, FilesystemIterator::SKIP_DOTS),
            RecursiveIteratorIterator::SELF_FIRST
        );
        foreach ($iterator as $file) {
            if ($file->isLink()) {
                throw new RuntimeException('Frag archives may not contain symlinks.');
            }
        }
    }

    private function locateRoot(string $directory): string
    {
        $manifests = [];
        $iterator = new RecursiveIteratorIterator(
            new RecursiveDirectoryIterator($directory, FilesystemIterator::SKIP_DOTS)
        );
        foreach ($iterator as $file) {
            if ($file->isFile() && $file->getFilename() === 'frag.json') {
                $manifests[] = $file->getPathname();
            }
        }
        if (count($manifests) !== 1) {
            throw new RuntimeException('The archive must contain exactly one frag.json manifest.');
        }
        $root = dirname($manifests[0]);
        if ($root !== rtrim($directory, DIRECTORY_SEPARATOR) && dirname($root) !== rtrim($directory, DIRECTORY_SEPARATOR)) {
            throw new RuntimeException('The Frag manifest is nested too deeply in the archive.');
        }

        return $root;
    }

    private function rollbackInstall(string $destination, ?string $backup, bool $upgrade, ?array $oldLockEntry): void
    {
        if (is_dir($destination)) {
            File::deleteDirectory($destination);
        }
        if ($upgrade && $backup !== null && is_dir($backup)) {
            $this->moveDirectory($backup, $destination);
        }
        if ($oldLockEntry === null) {
            $this->updateLock(basename($destination), null);
        } else {
            $lock = $this->readLock();
            $lock['frags'][basename($destination)] = $oldLockEntry;
            $this->writeLock($lock);
        }
        $this->cache = null;
    }

    private function recordLock(Frag $frag, ?Frag $previous, ?string $backup, bool $upgrade, string $source): void
    {
        $lock = $this->readLock();
        $existing = $lock['frags'][$frag->id] ?? [];
        $now = gmdate('c');
        $lock['frags'][$frag->id] = array_replace($existing, [
            'id' => $frag->id,
            'version' => $frag->version(),
            'type' => $frag->type(),
            'hash' => hash_file('sha256', $frag->path . DIRECTORY_SEPARATOR . 'frag.json'),
            'source' => $source,
            'enabled' => $frag->enabled,
            'installed_at' => $existing['installed_at'] ?? $now,
            'updated_at' => $now,
            'previous_version' => $upgrade ? ($previous?->version()) : null,
            'backup' => $backup,
            'signature' => $this->signatureStatus($frag),
        ]);
        $this->writeLock($lock);
    }

    private function updateLock(string $id, ?array $values): void
    {
        $lock = $this->readLock();
        if ($values === null) {
            unset($lock['frags'][$id]);
        } else {
            $lock['frags'][$id] = array_replace($lock['frags'][$id] ?? ['id' => $id], $values);
        }
        $this->writeLock($lock);
    }

    private function lockEntry(string $id): ?array
    {
        $lock = $this->readLock();

        return is_array($lock['frags'][$id] ?? null) ? $lock['frags'][$id] : null;
    }

    private function readLock(): array
    {
        $lock = $this->readJson($this->lockFile);
        if (!isset($lock['frags']) || !is_array($lock['frags'])) {
            $lock = ['version' => 1, 'frags' => []];
        }

        return $lock;
    }

    private function writeLock(array $lock): void
    {
        $lock['version'] = 1;
        $lock['updated_at'] = gmdate('c');
        $this->writeJson($this->lockFile, $lock);
    }

    private function pruneBackups(string $id): void
    {
        $limit = max(1, (int) ($this->options['backup_limit'] ?? 5));
        $backups = $this->listBackups($id);
        while (count($backups) > $limit) {
            $oldest = array_shift($backups);
            if (is_string($oldest)) {
                File::deleteDirectory($oldest);
            }
        }
    }

    private function nextBackupPath(string $id): string
    {
        $root = $this->backupPath . DIRECTORY_SEPARATOR . $id;
        File::ensureDirectoryExists($root);
        do {
            $name = (string) (int) floor(microtime(true) * 1000000);
            $path = $root . DIRECTORY_SEPARATOR . $name;
        } while (file_exists($path));

        return $path;
    }

    private function moveDirectory(string $source, string $destination): void
    {
        if (!is_dir($source)) {
            throw new RuntimeException('The Frag directory is missing.');
        }
        File::ensureDirectoryExists(dirname($destination));
        if (@rename($source, $destination)) {
            return;
        }
        if (is_dir($destination)) {
            File::deleteDirectory($destination);
        }
        if (!File::copyDirectory($source, $destination)) {
            throw new RuntimeException('The Frag directory could not be moved.');
        }
        File::deleteDirectory($source);
    }

    private function satisfies(string $version, string $range): bool
    {
        foreach (preg_split('/\s*\|\|\s*/', trim($range)) ?: [] as $group) {
            $tokens = preg_split('/[\s,]+/', trim($group), -1, PREG_SPLIT_NO_EMPTY) ?: [];
            if ($tokens === []) {
                continue;
            }
            $all = true;
            foreach ($tokens as $token) {
                if (!$this->satisfiesToken($version, $token)) {
                    $all = false;
                    break;
                }
            }
            if ($all) {
                return true;
            }
        }

        return false;
    }

    private function satisfiesToken(string $version, string $token): bool
    {
        $token = trim($token);
        if ($token === '' || $token === '*' || strtolower($token) === 'x') {
            return true;
        }
        $token = ltrim($token, 'v');
        if (str_starts_with($token, '^') || str_starts_with($token, '~')) {
            $operator = $token[0];
            $rawBase = substr($token, 1);
            $baseParts = explode('.', preg_replace('/[^0-9.].*$/', '', $rawBase) ?? '');
            $base = $this->normalizeVersion($rawBase);
            $parts = array_map('intval', explode('.', $base));
            if ($operator === '^') {
                if ($parts[0] > 0) {
                    $upper = ($parts[0] + 1) . '.0.0';
                } elseif ($parts[1] > 0) {
                    $upper = '0.' . ($parts[1] + 1) . '.0';
                } else {
                    $upper = '0.0.' . ($parts[2] + 1);
                }
            } else {
                $upper = count($baseParts) >= 2
                    ? $parts[0] . '.' . ($parts[1] + 1) . '.0'
                    : ($parts[0] + 1) . '.0.0';
            }

            return version_compare($version, $base, '>=') && version_compare($version, $upper, '<');
        }
        if (preg_match('/^(>=|<=|>|<|=)?\s*(.+)$/', $token, $matches) !== 1) {
            return false;
        }
        $operator = $matches[1] ?: '=';
        $target = $this->normalizeVersion($matches[2]);

        return version_compare($version, $target, $operator);
    }

    private function normalizeVersion(string $version): string
    {
        $version = preg_replace('/^[^0-9]*/', '', trim($version)) ?? '';
        $parts = explode('.', preg_replace('/[^0-9.].*$/', '', $version) ?? '');
        while (count($parts) < 3) {
            $parts[] = '0';
        }

        return implode('.', array_slice($parts, 0, 3));
    }

    private function conflictingIds(Frag $frag, Frag $other): array
    {
        $conflicts = [];
        $left = $frag->conflicts();
        if (array_is_list($left)) {
            if (in_array($other->id, $left, true)) {
                $conflicts[] = $other->id;
            }
        } elseif (isset($left[$other->id]) && $this->satisfies($other->version(), (string) $left[$other->id])) {
            $conflicts[] = $other->id;
        }
        $right = $other->conflicts();
        if (array_is_list($right)) {
            if (in_array($frag->id, $right, true)) {
                $conflicts[] = $other->id;
            }
        } elseif (isset($right[$frag->id]) && $this->satisfies($frag->version(), (string) $right[$frag->id])) {
            $conflicts[] = $other->id;
        }

        return array_values(array_unique($conflicts));
    }

    private function clearCaches(): void
    {
        clearstatcache(true);
        try {
            Artisan::call('route:clear');
        } catch (Throwable) {
            // Route caching is optional; a failed clear must not break installation.
        }
        if (function_exists('opcache_reset')) {
            @opcache_reset();
        }
    }

    private function audit(string $action, array $context = []): void
    {
        try {
            $entry = [
                'at' => gmdate('c'),
                'action' => $action,
                'frag' => $context['frag'] ?? null,
                'user' => null,
                'ip' => null,
                'context' => $context,
            ];
            try {
                $request = app('request');
                $entry['ip'] = $request->ip();
                $entry['user'] = $request->user()?->id;
            } catch (Throwable) {
                // CLI and early requests may not have a user.
            }
            if (is_file($this->auditFile) && filesize($this->auditFile) > 5 * 1024 * 1024) {
                @rename($this->auditFile, $this->auditFile . '.1');
            }
            file_put_contents(
                $this->auditFile,
                json_encode($entry, JSON_UNESCAPED_SLASHES | JSON_UNESCAPED_UNICODE) . PHP_EOL,
                FILE_APPEND | LOCK_EX
            );
        } catch (Throwable) {
            // Auditing is best-effort and must not break the operation.
        }
    }

    private function withLock(callable $callback): mixed
    {
        $handle = fopen($this->lockFile . '.lock', 'c+');
        if ($handle === false) {
            throw new RuntimeException('Could not acquire the Frag state lock.');
        }
        try {
            if (!flock($handle, LOCK_EX)) {
                throw new RuntimeException('Could not acquire the Frag state lock.');
            }

            return $callback();
        } finally {
            flock($handle, LOCK_UN);
            fclose($handle);
        }
    }

    private function readJson(string $path): array
    {
        if (!is_file($path)) {
            return [];
        }
        $decoded = json_decode((string) file_get_contents($path), true);

        return is_array($decoded) && !array_is_list($decoded) ? $decoded : [];
    }

    private function writeJson(string $path, array $data): void
    {
        File::ensureDirectoryExists(dirname($path));
        $tmp = $path . '.tmp-' . bin2hex(random_bytes(4));
        if (file_put_contents($tmp, json_encode($data, JSON_PRETTY_PRINT | JSON_UNESCAPED_SLASHES | JSON_UNESCAPED_UNICODE)) === false) {
            throw new RuntimeException('Could not write Frag state.');
        }
        if (!rename($tmp, $path)) {
            @unlink($tmp);
            throw new RuntimeException('Could not replace Frag state.');
        }
    }
}
