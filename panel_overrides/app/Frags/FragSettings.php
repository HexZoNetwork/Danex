<?php

namespace Pterodactyl\Frags;

use Illuminate\Support\Facades\Crypt;
use Illuminate\Support\Facades\Log;
use RuntimeException;
use Throwable;

class FragSettings
{
    public function __construct(private readonly string $settingsPath)
    {
    }

    public function path(string $id): string
    {
        return $this->settingsPath . DIRECTORY_SEPARATOR . $id . '.json';
    }

    public function schema(array $manifest): array
    {
        $schema = $manifest['settingsSchema'] ?? [];

        return is_array($schema) && !array_is_list($schema) ? $schema : [];
    }

    public function defaults(array $manifest): array
    {
        $defaults = isset($manifest['settings']) && is_array($manifest['settings']) ? $manifest['settings'] : [];
        $schema = $this->schema($manifest);
        $schemaDefaults = [];
        foreach ($schema as $key => $definition) {
            if (is_array($definition) && array_key_exists('default', $definition)) {
                $schemaDefaults[$key] = $definition['default'];
            }
        }

        return array_replace($defaults, $schemaDefaults);
    }

    public function loadSaved(string $id, array $manifest): array
    {
        $path = $this->path($id);
        if (!is_file($path)) {
            return [];
        }
        $decoded = json_decode((string) file_get_contents($path), true);
        if (!is_array($decoded) || array_is_list($decoded)) {
            return [];
        }
        $schema = $this->schema($manifest);
        $saved = [];
        foreach ($decoded as $key => $value) {
            if (isset($schema[$key]['secret']) && $schema[$key]['secret'] === true) {
                if (is_array($value) && isset($value['__encrypted']) && is_string($value['__encrypted'])) {
                    try {
                        $value = json_decode(Crypt::decryptString($value['__encrypted']), true);
                    } catch (Throwable $exception) {
                        Log::warning('Frag secret setting could not be decrypted', [
                            'frag' => $id,
                            'key' => $key,
                            'error' => $exception->getMessage(),
                        ]);
                        continue;
                    }
                }
            }
            $saved[$key] = $value;
        }

        return $saved;
    }

    public function load(string $id, array $manifest): array
    {
        return $this->merge($manifest, $this->loadSaved($id, $manifest));
    }

    public function merge(array $manifest, array $saved): array
    {
        return array_replace($this->defaults($manifest), $saved);
    }

    public function secretsPresent(string $id, array $manifest): array
    {
        $saved = $this->loadSaved($id, $manifest);
        $present = [];
        foreach ($this->schema($manifest) as $key => $definition) {
            if (($definition['secret'] ?? false) === true) {
                $present[$key] = isset($saved[$key]) && $saved[$key] !== '' && $saved[$key] !== null;
            }
        }

        return $present;
    }

    public function validate(array $manifest, array $values): array
    {
        $errors = [];
        $schema = $this->schema($manifest);
        foreach ($schema as $key => $definition) {
            if (!is_array($definition)) {
                continue;
            }
            $label = (string) ($definition['label'] ?? $key);
            $exists = array_key_exists($key, $values);
            $value = $values[$key] ?? null;
            $empty = !$exists || $value === null || $value === '';
            if (($definition['required'] ?? false) === true && $empty) {
                $errors[] = $label . ' is required.';
                continue;
            }
            if ($empty) {
                continue;
            }
            $type = (string) ($definition['type'] ?? 'string');
            if ($type === 'boolean') {
                if (!is_bool($value) && !in_array($value, [0, 1, '0', '1'], true)) {
                    $errors[] = $label . ' must be true or false.';
                }
                continue;
            }
            if ($type === 'integer') {
                if (filter_var($value, FILTER_VALIDATE_INT) === false) {
                    $errors[] = $label . ' must be an integer.';
                    continue;
                }
                $value = (int) $value;
            } elseif ($type === 'number') {
                if (!is_numeric($value)) {
                    $errors[] = $label . ' must be a number.';
                    continue;
                }
                $value = (float) $value;
            } elseif ($type === 'json') {
                if (is_string($value)) {
                    $decoded = json_decode($value, true);
                    if (json_last_error() !== JSON_ERROR_NONE) {
                        $errors[] = $label . ' must be valid JSON.';
                        continue;
                    }
                    $value = $decoded;
                }
                if (!is_array($value)) {
                    $errors[] = $label . ' must be a JSON object or array.';
                    continue;
                }
            } else {
                if (!is_scalar($value)) {
                    $errors[] = $label . ' must be a string.';
                    continue;
                }
                $value = (string) $value;
                if ($type === 'url' && filter_var($value, FILTER_VALIDATE_URL) === false) {
                    $errors[] = $label . ' must be a valid URL.';
                    continue;
                }
                if ($type === 'email' && filter_var($value, FILTER_VALIDATE_EMAIL) === false) {
                    $errors[] = $label . ' must be a valid email address.';
                    continue;
                }
                if ($type === 'color' && preg_match('/^#[0-9a-fA-F]{3,8}$/', $value) !== 1) {
                    $errors[] = $label . ' must be a hex color such as #7cd8ff.';
                    continue;
                }
            }
            if (($type === 'integer' || $type === 'number') && is_numeric($value)) {
                if (isset($definition['min']) && is_numeric($definition['min']) && $value < $definition['min']) {
                    $errors[] = $label . ' must be at least ' . $definition['min'] . '.';
                }
                if (isset($definition['max']) && is_numeric($definition['max']) && $value > $definition['max']) {
                    $errors[] = $label . ' must be at most ' . $definition['max'] . '.';
                }
            }
            if ($type === 'select' && isset($definition['options']) && is_array($definition['options']) && !in_array($value, $definition['options'], true)) {
                $errors[] = $label . ' is not one of the allowed options.';
            }
            if (isset($definition['pattern']) && is_string($definition['pattern']) && $definition['pattern'] !== '') {
                if (@preg_match('/' . str_replace('/', '\\/', $definition['pattern']) . '/', (string) $value) !== 1) {
                    $errors[] = $label . ' does not match the required pattern.';
                }
            }
        }

        return $errors;
    }

    public function save(string $id, array $manifest, array $values): array
    {
        $errors = $this->validate($manifest, $values);
        if ($errors !== []) {
            throw new RuntimeException(implode("\n", $errors));
        }
        $schema = $this->schema($manifest);
        $existing = $this->loadSaved($id, $manifest);
        $stored = [];
        foreach ($values as $key => $value) {
            if (!is_string($key) && !is_int($key)) {
                continue;
            }
            $key = (string) $key;
            $definition = $schema[$key] ?? null;
            $secret = is_array($definition) && ($definition['secret'] ?? false) === true;
            $type = is_array($definition) ? (string) ($definition['type'] ?? 'string') : 'string';
            if ($type === 'json' && is_string($value)) {
                $value = json_decode($value, true);
            }
            if ($type === 'boolean') {
                $value = $value === true || $value === 1 || $value === '1' || $value === 'true';
            } elseif ($type === 'integer' && $value !== '') {
                $value = (int) $value;
            } elseif ($type === 'number' && $value !== '') {
                $value = (float) $value;
            }
            if ($secret) {
                if ($value === null || $value === '') {
                    if (array_key_exists($key, $existing)) {
                        $value = $existing[$key];
                    } else {
                        continue;
                    }
                }
                $stored[$key] = ['__encrypted' => Crypt::encryptString(json_encode($value, JSON_UNESCAPED_SLASHES | JSON_UNESCAPED_UNICODE))];
                continue;
            }
            $stored[$key] = $value;
        }
        $this->write($id, $stored);

        return $this->merge($manifest, $this->loadSaved($id, $manifest));
    }

    private function write(string $id, array $data): void
    {
        $path = $this->path($id);
        $directory = dirname($path);
        if (!is_dir($directory) && !mkdir($directory, 0755, true) && !is_dir($directory)) {
            throw new RuntimeException('Could not create the Frag settings directory.');
        }
        $tmp = $path . '.tmp-' . bin2hex(random_bytes(4));
        $encoded = json_encode($data, JSON_PRETTY_PRINT | JSON_UNESCAPED_SLASHES | JSON_UNESCAPED_UNICODE);
        if ($encoded === false || file_put_contents($tmp, $encoded) === false) {
            @unlink($tmp);
            throw new RuntimeException('Could not write Frag settings.');
        }
        if (!rename($tmp, $path)) {
            @unlink($tmp);
            throw new RuntimeException('Could not replace Frag settings.');
        }
    }
}
