<?php

namespace Pterodactyl\Frags;

use Illuminate\Support\Facades\File;
use Illuminate\Support\Facades\Log;
use Illuminate\Support\Facades\Route;
use Pterodactyl\Http\Middleware\AdminAuthenticate;
use Pterodactyl\Http\Middleware\RequireTwoFactorAuthentication;
use RuntimeException;
use Throwable;
use ZipArchive;

class FragManager
{
    private ?array $cache = null;

    private array $errors = [];

    public function __construct(
        private readonly string $basePath,
        private readonly string $statePath,
        private readonly string $settingsPath,
        private readonly bool $allowUploads = true,
    ) {
        File::ensureDirectoryExists($this->basePath);
        File::ensureDirectoryExists(dirname($this->statePath));
        File::ensureDirectoryExists($this->settingsPath);
    }

    public function all(): array
    {
        if ($this->cache !== null) {
            return $this->cache;
        }

        $state = $this->readJson($this->statePath);
        $frags = [];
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
            if (!in_array((string) ($manifest['type'] ?? 'plugin'), ['theme', 'security', 'tool', 'plugin'], true)) {
                $this->errors[] = $id . ': invalid type';
                continue;
            }

            $frags[$id] = new Frag(
                $id,
                $directory,
                $manifest,
                (bool) ($state[$id] ?? false),
                $this->readJson($this->settingsPath . DIRECTORY_SEPARATOR . $id . '.json'),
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

    public function enabled(): array
    {
        return array_filter($this->all(), static fn (Frag $frag): bool => $frag->enabled);
    }

    public function adminMenu(callable $can): array
    {
        $items = [];
        foreach ($this->enabled() as $frag) {
            $menu = $frag->adminMenu();
            if ($menu === null || $frag->adminView() === null) {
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
                'route' => 'admin.frags.tool',
                'params' => ['id' => $frag->id],
                'path' => 'admin/frags/' . $frag->id,
            ];
        }

        return $items;
    }

    public function find(string $id): ?Frag
    {
        return $this->all()[$id] ?? null;
    }

    public function setEnabled(string $id, bool $enabled): Frag
    {
        $frag = $this->find($id);
        if (!$frag) {
            throw new RuntimeException('Frag not found.');
        }

        $state = $this->readJson($this->statePath);
        if ($enabled) {
            $state[$id] = true;
        } else {
            unset($state[$id]);
        }
        $this->writeJson($this->statePath, $state);
        $this->cache = null;

        return $this->find($id);
    }

    public function saveSettings(string $id, array $settings): void
    {
        if (!$this->find($id)) {
            throw new RuntimeException('Frag not found.');
        }

        $this->writeJson($this->settingsPath . DIRECTORY_SEPARATOR . $id . '.json', $settings);
        $this->cache = null;
    }

    public function remove(string $id): void
    {
        $frag = $this->find($id);
        if (!$frag) {
            throw new RuntimeException('Frag not found.');
        }

        File::deleteDirectory($frag->path);
        $state = $this->readJson($this->statePath);
        unset($state[$id]);
        $this->writeJson($this->statePath, $state);
        File::delete($this->settingsPath . DIRECTORY_SEPARATOR . $id . '.json');
        $this->cache = null;
    }

    public function installFromZip(string $zipPath): Frag
    {
        if (!$this->allowUploads) {
            throw new RuntimeException('Frag uploads are disabled.');
        }
        if (!class_exists(ZipArchive::class)) {
            throw new RuntimeException('The PHP zip extension is required to install Frags.');
        }

        $zip = new ZipArchive();
        if ($zip->open($zipPath) !== true) {
            throw new RuntimeException('The uploaded archive could not be opened.');
        }

        $tmp = $this->settingsPath . DIRECTORY_SEPARATOR . 'tmp-' . bin2hex(random_bytes(6));
        File::ensureDirectoryExists($tmp);
        try {
            for ($i = 0; $i < $zip->numFiles; $i++) {
                $name = (string) $zip->getNameIndex($i);
                $normalized = str_replace('\\', '/', $name);
                if (str_starts_with($normalized, '/') || in_array('..', explode('/', $normalized), true)) {
                    throw new RuntimeException('The archive contains an unsafe path.');
                }
            }
            if (!$zip->extractTo($tmp)) {
                throw new RuntimeException('The archive could not be extracted.');
            }
        } finally {
            $zip->close();
        }

        $manifestPath = $this->findManifest($tmp);
        if ($manifestPath === null) {
            File::deleteDirectory($tmp);
            throw new RuntimeException('The archive does not contain a frag.json manifest.');
        }

        $root = dirname($manifestPath);
        $manifest = $this->readJson($manifestPath);
        $id = (string) ($manifest['id'] ?? basename($root));
        if (!preg_match('/^[a-z0-9][a-z0-9._-]{1,63}$/', $id)) {
            File::deleteDirectory($tmp);
            throw new RuntimeException('The archive has an invalid Frag id.');
        }
        if (!in_array((string) ($manifest['type'] ?? 'plugin'), ['theme', 'security', 'tool', 'plugin'], true)) {
            File::deleteDirectory($tmp);
            throw new RuntimeException('The archive has an invalid Frag type.');
        }

        $destination = $this->basePath . DIRECTORY_SEPARATOR . $id;
        if (file_exists($destination)) {
            File::deleteDirectory($tmp);
            throw new RuntimeException('A Frag with this id is already installed.');
        }

        if (!rename($root, $destination)) {
            File::deleteDirectory($tmp);
            throw new RuntimeException('The Frag could not be moved into place.');
        }
        File::deleteDirectory($tmp);
        $this->cache = null;

        return $this->find($id);
    }

    public function boot(Hooks $hooks, FragAssets $assets): void
    {
        foreach ($this->enabled() as $frag) {
            foreach ($frag->styles() as $asset) {
                $assets->addStyle($this->assetUrl($frag, $asset));
            }
            foreach ($frag->scripts() as $asset) {
                $assets->addScript($this->assetUrl($frag, $asset));
            }

            $boot = $frag->bootFile();
            if ($boot !== null) {
                try {
                    $manager = $this;
                    (static function (string $__boot) use ($frag, $hooks, $assets, $manager): void {
                        $settings = $frag->settings();
                        require $__boot;
                    })($boot);
                } catch (Throwable $exception) {
                    Log::warning('Frag boot failed', [
                        'frag' => $frag->id,
                        'error' => $exception->getMessage(),
                    ]);
                }
            }

            $routes = $frag->routesFile();
            if ($routes !== null) {
                $this->loadRoutes($frag, $routes, $hooks, $assets);
            }
        }
    }

    private function loadRoutes(Frag $frag, string $file, Hooks $hooks, FragAssets $assets): void
    {
        try {
            $manager = $this;

            Route::middleware([
                'web',
                'auth.session',
                RequireTwoFactorAuthentication::class,
                AdminAuthenticate::class,
            ])
                ->prefix('admin/frags/' . $frag->id)
                ->name('frags.' . $frag->id . '.')
                ->group(static function () use ($frag, $file, $manager, $hooks, $assets): void {
                    $settings = $frag->settings();
                    require $file;
                });
        } catch (Throwable $exception) {
            Log::warning('Frag routes failed', [
                'frag' => $frag->id,
                'error' => $exception->getMessage(),
            ]);
        }
    }

    public function assetUrl(Frag $frag, string $asset): string
    {
        $segments = array_map('rawurlencode', explode('/', $asset));

        return url('frags/assets/' . rawurlencode($frag->id) . '/' . implode('/', $segments));
    }

    private function findManifest(string $directory): ?string
    {
        $iterator = new \RecursiveIteratorIterator(
            new \RecursiveDirectoryIterator($directory, \FilesystemIterator::SKIP_DOTS)
        );
        foreach ($iterator as $file) {
            if ($file->isFile() && $file->getFilename() === 'frag.json') {
                return $file->getPathname();
            }
        }

        return null;
    }

    private function readJson(string $path): array
    {
        if (!is_file($path)) {
            return [];
        }

        $decoded = json_decode((string) file_get_contents($path), true);

        return is_array($decoded) ? $decoded : [];
    }

    private function writeJson(string $path, array $data): void
    {
        File::ensureDirectoryExists(dirname($path));
        $tmp = $path . '.tmp-' . bin2hex(random_bytes(4));
        if (file_put_contents($tmp, json_encode($data, JSON_PRETTY_PRINT | JSON_UNESCAPED_SLASHES)) === false) {
            throw new RuntimeException('Could not write Frag state.');
        }
        rename($tmp, $path);
    }
}
