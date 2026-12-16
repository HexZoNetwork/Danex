<?php

namespace Pterodactyl\Frags;

class Frag
{
    private array $assetCache = [];

    public function __construct(
        public readonly string $id,
        public readonly string $path,
        public readonly array $manifest,
        public readonly bool $enabled,
        public readonly array $settings = [],
    ) {
    }

    public function schemaVersion(): int
    {
        return (int) ($this->manifest['schemaVersion'] ?? 1);
    }

    public function name(): string
    {
        return (string) ($this->manifest['name'] ?? $this->id);
    }

    public function version(): string
    {
        return (string) ($this->manifest['version'] ?? '0.0.0');
    }

    public function type(): string
    {
        return (string) ($this->manifest['type'] ?? 'plugin');
    }

    public function description(): string
    {
        return (string) ($this->manifest['description'] ?? '');
    }

    public function author(): string
    {
        return (string) ($this->manifest['author'] ?? '');
    }

    public function homepage(): ?string
    {
        $value = $this->manifest['homepage'] ?? null;

        return is_string($value) && $value !== '' ? $value : null;
    }

    public function priority(): int
    {
        $priority = $this->manifest['priority'] ?? 10;

        return is_int($priority) ? max(0, min(1000, $priority)) : 10;
    }

    public function headers(): array
    {
        $headers = $this->manifest['headers'] ?? [];

        return is_array($headers) ? $headers : [];
    }

    public function capabilities(): array
    {
        if (isset($this->manifest['capabilities']) && is_array($this->manifest['capabilities'])) {
            return array_values(array_filter($this->manifest['capabilities'], 'is_string'));
        }

        $capabilities = [];
        if (!empty($this->manifest['assets'])) {
            $capabilities[] = 'assets';
        }
        if (!empty($this->manifest['inject'])) {
            $capabilities[] = 'inject';
        }
        if (!empty($this->manifest['headers'])) {
            $capabilities[] = 'headers';
        }
        if (isset($this->manifest['boot'])) {
            $capabilities[] = 'boot';
        }
        if (isset($this->manifest['routes'])) {
            if (is_string($this->manifest['routes'])) {
                $capabilities[] = 'routes.admin';
            } elseif (is_array($this->manifest['routes'])) {
                foreach (['admin', 'client', 'public'] as $scope) {
                    if (isset($this->manifest['routes'][$scope])) {
                        $capabilities[] = 'routes.' . $scope;
                    }
                }
            }
        }
        if (isset($this->manifest['admin'])) {
            $capabilities[] = 'admin';
        }
        if (isset($this->manifest['settings']) || isset($this->manifest['settingsSchema'])) {
            $capabilities[] = 'settings';
        }
        if (isset($this->manifest['lifecycle'])) {
            $capabilities[] = 'lifecycle';
        }
        if (isset($this->manifest['migrations'])) {
            $capabilities[] = 'migrations';
        }
        if (isset($this->manifest['commands'])) {
            $capabilities[] = 'commands';
        }

        return array_values(array_unique($capabilities));
    }

    public function can(string $capability): bool
    {
        return in_array($capability, $this->capabilities(), true);
    }

    public function requires(): array
    {
        $requires = $this->manifest['requires'] ?? [];

        return is_array($requires) && !array_is_list($requires) ? $requires : [];
    }

    public function conflicts(): array
    {
        $conflicts = $this->manifest['conflicts'] ?? [];

        return is_array($conflicts) ? $conflicts : [];
    }

    public function provides(): array
    {
        $provides = $this->manifest['provides'] ?? [];

        return is_array($provides) ? array_values(array_filter($provides, 'is_string')) : [];
    }

    public function settingsSchema(): array
    {
        $schema = $this->manifest['settingsSchema'] ?? [];

        return is_array($schema) && !array_is_list($schema) ? $schema : [];
    }

    public function assetEntries(string $kind): array
    {
        if (isset($this->assetCache[$kind])) {
            return $this->assetCache[$kind];
        }
        $assets = $this->manifest['assets'][$kind] ?? [];
        if (!is_array($assets)) {
            return $this->assetCache[$kind] = [];
        }
        $valid = [];
        foreach ($assets as $asset) {
            $entry = $this->normalizeAsset($asset, $kind);
            if ($entry !== null) {
                $valid[] = $entry;
            }
        }

        return $this->assetCache[$kind] = $valid;
    }

    public function styles(): array
    {
        return array_column($this->assetEntries('css'), 'path');
    }

    public function scripts(): array
    {
        return array_column($this->assetEntries('js'), 'path');
    }

    public function bootFile(): ?string
    {
        return $this->safeFile((string) ($this->manifest['boot'] ?? 'boot.php'));
    }

    public function adminView(): ?string
    {
        $admin = $this->manifest['admin'] ?? [];

        return $this->safeFile(is_array($admin) ? (string) ($admin['view'] ?? '') : '');
    }

    public function adminPermission(): ?string
    {
        $admin = $this->manifest['admin'] ?? [];
        $permission = is_array($admin) ? ($admin['permission'] ?? null) : null;

        return is_string($permission) && preg_match('/^[a-z0-9][a-z0-9._-]{0,127}$/', $permission) === 1
            ? $permission
            : null;
    }

    public function adminManagePermission(): ?string
    {
        $admin = $this->manifest['admin'] ?? [];
        $permission = is_array($admin) ? ($admin['managePermission'] ?? null) : null;

        return is_string($permission) && preg_match('/^[a-z0-9][a-z0-9._-]{0,127}$/', $permission) === 1
            ? $permission
            : null;
    }

    public function adminMenu(): ?array
    {
        $admin = $this->manifest['admin'] ?? [];
        $menu = is_array($admin) ? ($admin['menu'] ?? null) : null;
        if (!is_array($menu) || !is_string($menu['label'] ?? null) || trim($menu['label']) === '') {
            return null;
        }

        $icon = $menu['icon'] ?? 'fa-puzzle-piece';
        if (!is_string($icon) || preg_match('/^fa-[a-z0-9-]{1,64}$/', $icon) !== 1) {
            $icon = 'fa-puzzle-piece';
        }
        $group = isset($menu['group']) && is_string($menu['group']) ? trim($menu['group']) : 'Frags';
        $order = isset($menu['order']) && is_int($menu['order']) ? max(0, min(1000, $menu['order'])) : 100;

        return ['label' => trim($menu['label']), 'icon' => $icon, 'group' => $group, 'order' => $order];
    }

    public function routesFile(string $scope = 'admin'): ?string
    {
        $routes = $this->manifest['routes'] ?? null;
        if (is_string($routes)) {
            $path = $scope === 'admin' ? $routes : null;
        } elseif (is_array($routes)) {
            $path = $routes[$scope] ?? null;
        } else {
            $path = null;
        }

        return is_string($path) ? $this->safeFile($path) : null;
    }

    public function lifecycleFile(string $event): ?string
    {
        $lifecycle = $this->manifest['lifecycle'] ?? [];
        if (!is_array($lifecycle) || !isset($lifecycle[$event]) || !is_string($lifecycle[$event])) {
            return null;
        }

        return $this->safeFile($lifecycle[$event]);
    }

    public function migrations(): array
    {
        $migrations = $this->manifest['migrations'] ?? [];
        $files = [];
        if (is_string($migrations)) {
            $directory = $this->safeDirectory($migrations);
            if ($directory !== null) {
                $files = glob($directory . DIRECTORY_SEPARATOR . '*.php') ?: [];
            }
        } elseif (is_array($migrations)) {
            foreach ($migrations as $file) {
                if (is_string($file) && ($resolved = $this->safeFile($file)) !== null) {
                    $files[] = $resolved;
                }
            }
        }
        sort($files);

        return $files;
    }

    public function commandFiles(): array
    {
        $commands = $this->manifest['commands'] ?? [];
        if (is_string($commands)) {
            $commands = [$commands];
        }
        if (!is_array($commands)) {
            return [];
        }
        $files = [];
        foreach ($commands as $file) {
            if (is_string($file) && ($resolved = $this->safeFile($file)) !== null) {
                $files[] = $resolved;
            }
        }

        return $files;
    }

    public function injections(string $target): array
    {
        $inject = $this->manifest['inject'] ?? [];
        $entries = is_array($inject) ? ($inject[$target] ?? []) : [];
        if (!is_array($entries)) {
            return [];
        }

        $valid = [];
        foreach ($entries as $entry) {
            if (!is_string($entry)) {
                continue;
            }
            $relative = ltrim(str_replace('\\', '/', $entry), '/');
            if ($relative === '' || $this->safeFile($relative) === null) {
                continue;
            }
            $valid[] = $relative;
        }

        return $valid;
    }

    public function settings(): array
    {
        $defaults = $this->manifest['settings'] ?? [];
        $defaults = is_array($defaults) ? $defaults : [];
        foreach ($this->settingsSchema() as $key => $definition) {
            if (is_array($definition) && array_key_exists('default', $definition)) {
                $defaults[$key] = $definition['default'];
            }
        }

        return array_replace($defaults, $this->settings);
    }

    public function setting(string $key, mixed $default = null): mixed
    {
        $settings = $this->settings();

        return $settings[$key] ?? $default;
    }

    public function hasAdminPage(): bool
    {
        return $this->adminView() !== null;
    }

    public function assetList(string $kind): array
    {
        return array_column($this->assetEntries($kind), 'path');
    }

    public function safeFile(string $relative): ?string
    {
        $relative = ltrim(str_replace('\\', '/', $relative), '/');
        if ($relative === '' || str_contains($relative, "\0") || in_array('..', explode('/', $relative), true)) {
            return null;
        }

        $root = realpath($this->path);
        $file = realpath($this->path . DIRECTORY_SEPARATOR . $relative);
        if ($root === false || $file === false || ($file !== $root && !str_starts_with($file, $root . DIRECTORY_SEPARATOR))) {
            return null;
        }

        return $file;
    }

    public function safeDirectory(string $relative): ?string
    {
        $directory = $this->safeFile($relative);

        return $directory !== null && is_dir($directory) ? $directory : null;
    }

    private function normalizeAsset(mixed $asset, string $kind): ?array
    {
        $path = null;
        $attributes = [];
        if (is_string($asset)) {
            $path = $asset;
        } elseif (is_array($asset) && isset($asset['path']) && is_string($asset['path'])) {
            $path = $asset['path'];
            foreach (['defer', 'async', 'module', 'nomodule'] as $flag) {
                if (isset($asset[$flag])) {
                    $attributes[$flag] = (bool) $asset[$flag];
                }
            }
            foreach (['integrity', 'crossorigin', 'media', 'nonce'] as $attribute) {
                if (isset($asset[$attribute]) && is_string($asset[$attribute])) {
                    $attributes[$attribute] = $asset[$attribute];
                }
            }
        }
        if ($path === null) {
            return null;
        }
        $relative = ltrim(str_replace('\\', '/', $path), '/');
        $file = $this->safeFile($relative);
        if ($file === null) {
            return null;
        }
        if ($kind === 'js' && !array_key_exists('defer', $attributes) && !($attributes['module'] ?? false) && !($attributes['async'] ?? false)) {
            $attributes['defer'] = true;
        }
        if (($attributes['module'] ?? false) === true) {
            unset($attributes['defer']);
        }
        if (!isset($attributes['integrity'])) {
            $hash = hash_file('sha384', $file, true);
            if ($hash !== false) {
                $attributes['integrity'] = 'sha384-' . base64_encode($hash);
            }
        }

        return ['path' => $relative, 'attributes' => $attributes];
    }
}
