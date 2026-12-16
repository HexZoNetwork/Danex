<?php

namespace Pterodactyl\Frags;

use Illuminate\Support\Facades\Http;
use RuntimeException;

class FragRegistry
{
    public function __construct(
        private readonly string $file,
        private readonly ?string $url = null,
    ) {
    }

    public function file(): string
    {
        return $this->file;
    }

    public function load(): array
    {
        if (!is_file($this->file)) {
            return $this->empty();
        }
        $decoded = json_decode((string) file_get_contents($this->file), true);
        if (!is_array($decoded) || array_is_list($decoded)) {
            return $this->empty();
        }
        $frags = $decoded['frags'] ?? ($decoded['packages'] ?? []);
        if (!is_array($frags) || array_is_list($frags)) {
            $frags = [];
        }

        return [
            'schemaVersion' => (int) ($decoded['schemaVersion'] ?? 1),
            'updatedAt' => is_string($decoded['updatedAt'] ?? null) ? $decoded['updatedAt'] : null,
            'frags' => $frags,
        ];
    }

    public function refresh(): array
    {
        if ($this->url === null || trim($this->url) === '') {
            throw new RuntimeException('No Frag registry URL is configured.');
        }
        $response = Http::timeout(20)->acceptJson()->get($this->url);
        if (!$response->successful()) {
            throw new RuntimeException('The Frag registry returned HTTP ' . $response->status() . '.');
        }
        $decoded = $response->json();
        if (!is_array($decoded) || array_is_list($decoded)) {
            throw new RuntimeException('The Frag registry did not return a JSON object.');
        }
        $frags = $decoded['frags'] ?? ($decoded['packages'] ?? null);
        if (!is_array($frags) || array_is_list($frags)) {
            throw new RuntimeException('The Frag registry has no frags map.');
        }
        $index = [
            'schemaVersion' => (int) ($decoded['schemaVersion'] ?? 1),
            'updatedAt' => is_string($decoded['updatedAt'] ?? null) ? $decoded['updatedAt'] : gmdate('c'),
            'frags' => $frags,
        ];
        $this->write($index);

        return $index;
    }

    public function latest(string $id): ?array
    {
        $entry = $this->load()['frags'][$id] ?? null;

        return is_array($entry) && !array_is_list($entry) ? $entry : null;
    }

    public function updateFor(array $manifest): ?array
    {
        $id = $manifest['id'] ?? null;
        $current = $manifest['version'] ?? null;
        if (!is_string($id) || !is_string($current)) {
            return null;
        }
        $entry = $this->latest($id);
        if ($entry === null || !is_string($entry['version'] ?? null)) {
            return null;
        }

        return version_compare($entry['version'], $current, '>') ? $entry : null;
    }

    public function download(string $id, string $destination): array
    {
        $entry = $this->latest($id);
        if ($entry === null) {
            throw new RuntimeException('That Frag is not present in the registry.');
        }
        $source = $entry['url'] ?? null;
        if (is_string($source) && preg_match('#^https?://#i', $source) === 1) {
            $response = Http::timeout(60)->get($source);
            if (!$response->successful()) {
                throw new RuntimeException('The registry package returned HTTP ' . $response->status() . '.');
            }
            $bytes = $response->body();
        } elseif (is_string($source) && $source !== '') {
            $path = $this->isAbsolute($source) ? $source : dirname($this->file) . DIRECTORY_SEPARATOR . $source;
            if (!is_file($path)) {
                throw new RuntimeException('The registry package file is missing: ' . $source . '.');
            }
            $bytes = (string) file_get_contents($path);
        } elseif (is_string($entry['path'] ?? null) && $entry['path'] !== '') {
            $path = $this->isAbsolute($entry['path']) ? $entry['path'] : dirname($this->file) . DIRECTORY_SEPARATOR . $entry['path'];
            if (!is_file($path)) {
                throw new RuntimeException('The registry package file is missing.');
            }
            $bytes = (string) file_get_contents($path);
        } else {
            throw new RuntimeException('That registry entry has no package URL or path.');
        }
        $expected = $this->normalizeHash($entry['sha256'] ?? null);
        $actual = hash('sha256', $bytes);
        if ($expected !== null && !hash_equals($expected, $actual)) {
            throw new RuntimeException('The registry package checksum does not match.');
        }
        $directory = dirname($destination);
        if (!is_dir($directory) && !mkdir($directory, 0755, true) && !is_dir($directory)) {
            throw new RuntimeException('Could not create the registry download directory.');
        }
        if (file_put_contents($destination, $bytes) === false) {
            throw new RuntimeException('Could not write the registry package.');
        }

        return ['path' => $destination, 'entry' => $entry, 'sha256' => $actual];
    }

    private function write(array $index): void
    {
        $directory = dirname($this->file);
        if (!is_dir($directory) && !mkdir($directory, 0755, true) && !is_dir($directory)) {
            throw new RuntimeException('Could not create the Frag registry directory.');
        }
        $tmp = $this->file . '.tmp-' . bin2hex(random_bytes(4));
        $encoded = json_encode($index, JSON_PRETTY_PRINT | JSON_UNESCAPED_SLASHES | JSON_UNESCAPED_UNICODE);
        if ($encoded === false || file_put_contents($tmp, $encoded) === false) {
            @unlink($tmp);
            throw new RuntimeException('Could not write the Frag registry.');
        }
        if (!rename($tmp, $this->file)) {
            @unlink($tmp);
            throw new RuntimeException('Could not replace the Frag registry.');
        }
    }

    private function normalizeHash(mixed $hash): ?string
    {
        if (!is_string($hash)) {
            return null;
        }
        $hash = strtolower(trim($hash));
        if (str_starts_with($hash, 'sha256:')) {
            $hash = substr($hash, 7);
        }

        return preg_match('/^[a-f0-9]{64}$/', $hash) === 1 ? $hash : null;
    }

    private function isAbsolute(string $path): bool
    {
        return str_starts_with($path, '/') || preg_match('#^[A-Za-z]:[\\\\/]#', $path) === 1;
    }

    private function empty(): array
    {
        return ['schemaVersion' => 1, 'updatedAt' => null, 'frags' => []];
    }
}
