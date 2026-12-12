<?php

namespace Pterodactyl\Frags;

class Frag
{
    public function __construct(
        public readonly string $id,
        public readonly string $path,
        public readonly array $manifest,
        public readonly bool $enabled,
        public readonly array $settings = [],
    ) {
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

    public function styles(): array
    {
        return $this->assetList('css');
    }

    public function scripts(): array
    {
        return $this->assetList('js');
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

        return ['label' => trim($menu['label']), 'icon' => $icon];
    }

    public function routesFile(): ?string
    {
        return $this->safeFile((string) ($this->manifest['routes'] ?? ''));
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

        return is_array($defaults) ? array_replace($defaults, $this->settings) : $this->settings;
    }

    public function setting(string $key, mixed $default = null): mixed
    {
        return $this->settings[$key] ?? $default;
    }

    public function hasAdminPage(): bool
    {
        return $this->adminView() !== null;
    }

    public function assetList(string $kind): array
    {
        $assets = $this->manifest['assets'][$kind] ?? [];
        if (!is_array($assets)) {
            return [];
        }

        $valid = [];
        foreach ($assets as $asset) {
            $relative = ltrim(str_replace('\\', '/', (string) $asset), '/');
            if ($this->safeFile($relative) !== null) {
                $valid[] = $relative;
            }
        }

        return $valid;
    }

    public function safeFile(string $relative): ?string
    {
        $relative = ltrim(str_replace('\\', '/', $relative), '/');
        if ($relative === '' || str_contains($relative, "\0")) {
            return null;
        }

        $root = realpath($this->path);
        $file = realpath($this->path . DIRECTORY_SEPARATOR . $relative);
        if ($root === false || $file === false || !str_starts_with($file, $root . DIRECTORY_SEPARATOR)) {
            return null;
        }

        return $file;
    }
}
