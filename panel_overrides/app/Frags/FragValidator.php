<?php

namespace Pterodactyl\Frags;

use RecursiveDirectoryIterator;
use RecursiveIteratorIterator;
use FilesystemIterator;

class FragValidator
{
    public const SCHEMA_VERSION = 2;
    public const SUPPORTED_SCHEMAS = [1, 2];
    public const TYPES = ['theme', 'security', 'tool', 'plugin'];
    public const CAPABILITIES = [
        'assets',
        'inject',
        'headers',
        'boot',
        'routes.admin',
        'routes.client',
        'routes.public',
        'admin',
        'settings',
        'lifecycle',
        'migrations',
        'commands',
    ];
    public const INJECT_TARGETS = [
        'head',
        'bodyStart',
        'bodyEnd',
        'loginHead',
        'loginBodyStart',
        'loginBodyEnd',
        'adminHead',
        'adminBodyStart',
        'adminBodyEnd',
    ];
    public const SETTINGS_TYPES = ['string', 'text', 'integer', 'number', 'boolean', 'select', 'json', 'color', 'url', 'email', 'password'];
    public const LIFECYCLE_EVENTS = ['install', 'upgrade', 'uninstall', 'health'];

    private const ID_PATTERN = '/^[a-z0-9][a-z0-9._-]{1,63}$/';
    private const SEMVER_PATTERN = '/^\d+\.\d+\.\d+(?:-[0-9A-Za-z.-]+)?(?:\+[0-9A-Za-z.-]+)?$/';
    private const REQUIREMENT_PATTERN = '/^(?:>=|<=|>|<|=|\^|~)?v?\d+(?:\.\d+){0,2}(?:-[0-9A-Za-z.-]+)?$/';
    private const HEADER_NAME_PATTERN = '/^[A-Za-z0-9-]{1,64}$/';
    private const PERMISSION_PATTERN = '/^[a-z0-9][a-z0-9._-]{0,127}$/';
    private const ICON_PATTERN = '/^fa-[a-z0-9-]{1,64}$/';
    private const SETTING_KEY_PATTERN = '/^[A-Za-z0-9_.-]{1,64}$/';
    private const INTEGRITY_PATTERN = '/^sha(256|384|512)-[A-Za-z0-9+\/=]+$/';

    public function __construct(
        private readonly bool $phpLint = true,
        private readonly int $phpLintLimit = 250,
    ) {
    }

    public function validate(string $directory): array
    {
        $errors = [];
        $warnings = [];
        $root = realpath($directory);

        if ($root === false || !is_dir($root)) {
            return [
                'ok' => false,
                'errors' => ['Frag directory does not exist.'],
                'warnings' => [],
                'manifest' => null,
                'directory' => $directory,
            ];
        }

        $manifestPath = $root . DIRECTORY_SEPARATOR . 'frag.json';
        if (!is_file($manifestPath)) {
            return [
                'ok' => false,
                'errors' => ['frag.json not found at the Frag root.'],
                'warnings' => [],
                'manifest' => null,
                'directory' => $root,
            ];
        }

        $raw = (string) file_get_contents($manifestPath);
        $manifest = json_decode($raw, true);
        if (!is_array($manifest) || array_is_list($manifest)) {
            return [
                'ok' => false,
                'errors' => ['frag.json must contain a JSON object.'],
                'warnings' => [],
                'manifest' => null,
                'directory' => $root,
            ];
        }

        $this->validateIdentity($manifest, $root, $errors, $warnings);
        $schemaVersion = $this->schemaVersion($manifest, $errors);
        $this->validateCapabilities($manifest, $schemaVersion, $errors, $warnings);
        $this->assertNoNestedSymlinks($root, $errors);

        if (isset($manifest['requires']) && !$this->validateRequirements($manifest['requires'], 'requires', $errors)) {
            // Requirements errors are collected by validateRequirements.
        }
        if (isset($manifest['conflicts'])) {
            $this->validateConstraints($manifest['conflicts'], 'conflicts', $errors);
        }
        if (isset($manifest['provides'])) {
            $this->validateProvides($manifest['provides'], $errors, $warnings);
        }
        if (isset($manifest['settingsSchema'])) {
            $this->validateSettingsSchema($manifest, $root, $errors, $warnings);
        }
        if (isset($manifest['settings']) && (!is_array($manifest['settings']) || array_is_list($manifest['settings']))) {
            $errors[] = 'settings must be a JSON object.';
        }
        if (isset($manifest['assets'])) {
            $this->validateAssets($manifest['assets'], $root, $errors, $warnings);
        }
        if (isset($manifest['inject'])) {
            $this->validateInject($manifest['inject'], $root, $errors, $warnings);
        }
        if (isset($manifest['headers'])) {
            $this->validateHeaders($manifest['headers'], $errors);
        }
        if (isset($manifest['boot'])) {
            $this->validateFileField($manifest['boot'], 'boot', $root, '.php', $errors, $warnings);
        }
        if (isset($manifest['routes'])) {
            $this->validateRoutes($manifest['routes'], $root, $errors, $warnings);
        }
        if (isset($manifest['admin'])) {
            $this->validateAdmin($manifest['admin'], $root, $errors, $warnings);
        }
        if (isset($manifest['lifecycle'])) {
            $this->validateLifecycle($manifest['lifecycle'], $root, $errors, $warnings);
        }
        if (isset($manifest['migrations'])) {
            $this->validateMigrations($manifest['migrations'], $root, $errors, $warnings);
        }
        if (isset($manifest['commands'])) {
            $this->validateCommands($manifest['commands'], $root, $errors, $warnings);
        }
        if (isset($manifest['priority'])) {
            if (!is_int($manifest['priority']) || $manifest['priority'] < 0 || $manifest['priority'] > 1000) {
                $errors[] = 'priority must be an integer from 0 to 1000.';
            }
        }
        foreach (['description', 'author', 'homepage', 'license'] as $field) {
            if (isset($manifest[$field]) && !is_string($manifest[$field])) {
                $errors[] = $field . ' must be a string.';
            }
        }

        $this->typeWarnings($manifest, $errors, $warnings);

        if ($this->phpLint) {
            $this->lintPhp($root, $manifest, $errors, $warnings);
        }

        return [
            'ok' => $errors === [],
            'errors' => array_values(array_unique($errors)),
            'warnings' => array_values(array_unique($warnings)),
            'manifest' => $manifest,
            'directory' => $root,
        ];
    }

    private function validateIdentity(array $manifest, string $root, array &$errors, array &$warnings): void
    {
        if (!isset($manifest['id']) || !is_string($manifest['id']) || !preg_match(self::ID_PATTERN, $manifest['id'])) {
            $errors[] = 'id must match ' . self::ID_PATTERN . '.';
        } elseif ($manifest['id'] !== basename($root)) {
            $warnings[] = 'id does not match the directory name (' . basename($root) . ').';
        }
        if (!isset($manifest['name']) || !is_string($manifest['name']) || trim($manifest['name']) === '') {
            $errors[] = 'name is required.';
        }
        if (!isset($manifest['version']) || !is_string($manifest['version']) || !preg_match(self::SEMVER_PATTERN, trim($manifest['version']))) {
            $errors[] = 'version must be semver, for example 1.2.3.';
        }
        if (!isset($manifest['type']) || !is_string($manifest['type']) || !in_array($manifest['type'], self::TYPES, true)) {
            $errors[] = 'type must be one of ' . implode(', ', self::TYPES) . '.';
        }
    }

    private function schemaVersion(array $manifest, array &$errors): int
    {
        if (!array_key_exists('schemaVersion', $manifest)) {
            return 1;
        }
        if (!is_int($manifest['schemaVersion']) || !in_array($manifest['schemaVersion'], self::SUPPORTED_SCHEMAS, true)) {
            $errors[] = 'schemaVersion must be one of ' . implode(', ', self::SUPPORTED_SCHEMAS) . '.';

            return 1;
        }

        return $manifest['schemaVersion'];
    }

    private function validateCapabilities(array $manifest, int $schemaVersion, array &$errors, array &$warnings): void
    {
        $declared = [];
        if (isset($manifest['capabilities'])) {
            if (!is_array($manifest['capabilities']) || !array_is_list($manifest['capabilities'])) {
                $errors[] = 'capabilities must be an array of capability names.';
            } else {
                foreach ($manifest['capabilities'] as $capability) {
                    if (!is_string($capability) || !in_array($capability, self::CAPABILITIES, true)) {
                        $errors[] = 'capabilities contains an unknown capability: ' . (is_scalar($capability) ? (string) $capability : gettype($capability)) . '.';
                        continue;
                    }
                    if (in_array($capability, $declared, true)) {
                        $warnings[] = 'capabilities contains a duplicate: ' . $capability . '.';
                    }
                    $declared[] = $capability;
                }
            }
        }

        if ($schemaVersion < 2) {
            return;
        }

        $required = [];
        foreach (['assets', 'inject', 'headers', 'boot', 'admin', 'settings', 'lifecycle', 'migrations', 'commands'] as $field) {
            if (isset($manifest[$field])) {
                $required[] = $field === 'settingsSchema' ? 'settings' : $field;
            }
        }
        if (isset($manifest['settingsSchema'])) {
            $required[] = 'settings';
        }
        if (isset($manifest['routes'])) {
            if (is_string($manifest['routes'])) {
                $required[] = 'routes.admin';
            } elseif (is_array($manifest['routes'])) {
                foreach (['admin', 'client', 'public'] as $scope) {
                    if (isset($manifest['routes'][$scope])) {
                        $required[] = 'routes.' . $scope;
                    }
                }
            }
        }
        foreach (array_unique($required) as $capability) {
            if (!in_array($capability, $declared, true)) {
                $errors[] = 'schemaVersion 2 manifest must declare the "' . $capability . '" capability.';
            }
        }
    }

    private function validateRequirements(mixed $requires, string $field, array &$errors): bool
    {
        if (!is_array($requires) || array_is_list($requires)) {
            $errors[] = $field . ' must be an object of package names to version ranges.';

            return false;
        }
        $ok = true;
        foreach ($requires as $name => $range) {
            if (!is_string($name) || ($name !== 'danex' && $name !== 'pterodactyl' && !preg_match(self::ID_PATTERN, $name))) {
                $errors[] = $field . ' key is invalid: ' . (is_scalar($name) ? (string) $name : gettype($name)) . '.';
                $ok = false;
                continue;
            }
            if (!$this->validRange($range)) {
                $errors[] = $field . '.' . $name . ' must be a semver range such as >=1.0.0.';
                $ok = false;
            }
        }

        return $ok;
    }

    private function validateConstraints(mixed $constraints, string $field, array &$errors): void
    {
        if (!is_array($constraints)) {
            $errors[] = $field . ' must be an array or object of Frag ids to version ranges.';

            return;
        }
        if (array_is_list($constraints)) {
            foreach ($constraints as $id) {
                if (!is_string($id) || !preg_match(self::ID_PATTERN, $id)) {
                    $errors[] = $field . ' contains an invalid Frag id.';
                }
            }

            return;
        }
        $this->validateRequirements($constraints, $field, $errors);
    }

    private function validateProvides(mixed $provides, array &$errors, array &$warnings): void
    {
        if (!is_array($provides) || !array_is_list($provides)) {
            $errors[] = 'provides must be an array of Frag ids.';

            return;
        }
        foreach ($provides as $id) {
            if (!is_string($id) || !preg_match(self::ID_PATTERN, $id)) {
                $errors[] = 'provides contains an invalid Frag id.';
            }
        }
        if (count($provides) !== count(array_unique($provides))) {
            $warnings[] = 'provides contains duplicates.';
        }
    }

    private function validateSettingsSchema(array $manifest, string $root, array &$errors, array &$warnings): void
    {
        if (!is_array($manifest['settingsSchema']) || array_is_list($manifest['settingsSchema'])) {
            $errors[] = 'settingsSchema must be an object.';

            return;
        }
        $schema = $manifest['settingsSchema'];
        $defaults = isset($manifest['settings']) && is_array($manifest['settings']) ? $manifest['settings'] : [];
        foreach ($schema as $key => $definition) {
            if (!is_string($key) || !preg_match(self::SETTING_KEY_PATTERN, $key)) {
                $errors[] = 'settingsSchema key is invalid: ' . (is_scalar($key) ? (string) $key : gettype($key)) . '.';
                continue;
            }
            if (!is_array($definition) || array_is_list($definition)) {
                $errors[] = 'settingsSchema.' . $key . ' must be an object.';
                continue;
            }
            $type = $definition['type'] ?? 'string';
            if (!is_string($type) || !in_array($type, self::SETTINGS_TYPES, true)) {
                $errors[] = 'settingsSchema.' . $key . '.type must be one of ' . implode(', ', self::SETTINGS_TYPES) . '.';
                continue;
            }
            foreach (['label', 'help', 'placeholder', 'pattern', 'min', 'max'] as $property) {
                if (isset($definition[$property]) && !is_string($definition[$property]) && !is_numeric($definition[$property])) {
                    $errors[] = 'settingsSchema.' . $key . '.' . $property . ' has an invalid type.';
                }
            }
            if (isset($definition['label']) && !is_string($definition['label'])) {
                $errors[] = 'settingsSchema.' . $key . '.label must be a string.';
            }
            if (isset($definition['secret']) && !is_bool($definition['secret'])) {
                $errors[] = 'settingsSchema.' . $key . '.secret must be a boolean.';
            }
            if (isset($definition['required']) && !is_bool($definition['required'])) {
                $errors[] = 'settingsSchema.' . $key . '.required must be a boolean.';
            }
            if ($type === 'select') {
                if (!isset($definition['options']) || !is_array($definition['options']) || $definition['options'] === []) {
                    $errors[] = 'settingsSchema.' . $key . '.options is required for a select field.';
                }
            }
            if (isset($definition['pattern'])) {
                if (!is_string($definition['pattern']) || @preg_match('/' . str_replace('/', '\\/', $definition['pattern']) . '/', '') === false) {
                    $errors[] = 'settingsSchema.' . $key . '.pattern is not a valid regular expression.';
                }
            }
            $default = $definition['default'] ?? ($defaults[$key] ?? null);
            if ($default !== null) {
                $this->validateSettingValue($key, $definition, $default, 'settingsSchema.' . $key . '.default', $errors);
            }
            if (isset($definition['min']) || isset($definition['max'])) {
                if (!in_array($type, ['integer', 'number'], true)) {
                    $warnings[] = 'settingsSchema.' . $key . ' uses min/max on a non-numeric field.';
                }
            }
        }
        if (isset($manifest['settings']) && is_array($manifest['settings'])) {
            foreach (array_keys($manifest['settings']) as $key) {
                if (!isset($schema[$key])) {
                    $warnings[] = 'settings.' . $key . ' has no settingsSchema entry.';
                }
            }
        }
    }

    private function validateSettingValue(string $key, array $definition, mixed $value, string $label, array &$errors): void
    {
        $type = $definition['type'] ?? 'string';
        if ($type === 'boolean') {
            if (!is_bool($value)) {
                $errors[] = $label . ' must be a boolean.';
            }

            return;
        }
        if ($type === 'integer') {
            if (!is_int($value)) {
                $errors[] = $label . ' must be an integer.';
            }
        } elseif (in_array($type, ['number'], true)) {
            if (!is_int($value) && !is_float($value)) {
                $errors[] = $label . ' must be a number.';
            }
        } elseif ($type === 'json') {
            if (!is_array($value) && !is_object($value)) {
                $errors[] = $label . ' must be a JSON object or array.';
            }
        } else {
            if (!is_string($value)) {
                $errors[] = $label . ' must be a string.';
            }
        }
        if (($type === 'integer' || $type === 'number') && is_numeric($value)) {
            if (isset($definition['min']) && is_numeric($definition['min']) && $value < $definition['min']) {
                $errors[] = $label . ' is below the minimum.';
            }
            if (isset($definition['max']) && is_numeric($definition['max']) && $value > $definition['max']) {
                $errors[] = $label . ' is above the maximum.';
            }
        }
        if ($type === 'select' && isset($definition['options']) && is_array($definition['options'])) {
            if (!in_array($value, $definition['options'], true)) {
                $errors[] = $label . ' is not one of the allowed options.';
            }
        }
        if (is_string($value) && isset($definition['pattern']) && is_string($definition['pattern']) && $definition['pattern'] !== '') {
            if (@preg_match('/' . str_replace('/', '\\/', $definition['pattern']) . '/', $value) !== 1) {
                $errors[] = $label . ' does not match the required pattern.';
            }
        }
    }

    private function validateAssets(mixed $assets, string $root, array &$errors, array &$warnings): void
    {
        if (!is_array($assets) || array_is_list($assets)) {
            $errors[] = 'assets must be an object.';

            return;
        }
        foreach (array_keys($assets) as $kind) {
            if (!in_array($kind, ['css', 'js'], true)) {
                $warnings[] = 'assets.' . $kind . ' is not used by the panel.';
            }
        }
        foreach (['css', 'js'] as $kind) {
            if (!isset($assets[$kind])) {
                continue;
            }
            if (!is_array($assets[$kind]) || !array_is_list($assets[$kind])) {
                $errors[] = 'assets.' . $kind . ' must be an array.';
                continue;
            }
            foreach ($assets[$kind] as $asset) {
                $entry = $this->assetEntry($asset, $kind, 'assets.' . $kind, $root, $errors, $warnings);
                if ($entry === null) {
                    continue;
                }
                $expected = $kind === 'css' ? '.css' : '.js';
                if (!str_ends_with(strtolower($entry), $expected)) {
                    $warnings[] = 'assets.' . $kind . ' entry does not end in ' . $expected . ': ' . $entry . '.';
                }
            }
        }
    }

    private function assetEntry(mixed $asset, string $kind, string $label, string $root, array &$errors, array &$warnings): ?string
    {
        if (is_string($asset)) {
            $resolved = $this->resolveInside($root, $asset);
            if ($resolved === null) {
                $errors[] = $label . ' contains an unsafe or missing path: ' . $asset . '.';

                return null;
            }

            return $asset;
        }
        if (!is_array($asset) || !isset($asset['path']) || !is_string($asset['path'])) {
            $errors[] = $label . ' entry must be a path or an object with a path.';

            return null;
        }
        $resolved = $this->resolveInside($root, $asset['path']);
        if ($resolved === null) {
            $errors[] = $label . ' contains an unsafe or missing path: ' . $asset['path'] . '.';

            return null;
        }
        foreach (['defer', 'async', 'module', 'nomodule'] as $flag) {
            if (isset($asset[$flag]) && !is_bool($asset[$flag])) {
                $errors[] = $label . '.' . $flag . ' must be a boolean.';
            }
        }
        if (isset($asset['integrity']) && (!is_string($asset['integrity']) || preg_match(self::INTEGRITY_PATTERN, $asset['integrity']) !== 1)) {
            $errors[] = $label . '.integrity must be a sha256/384/512 SRI string.';
        }
        if (isset($asset['crossorigin']) && !in_array($asset['crossorigin'], ['anonymous', 'use-credentials'], true)) {
            $errors[] = $label . '.crossorigin must be anonymous or use-credentials.';
        }
        if (isset($asset['media']) && !is_string($asset['media'])) {
            $errors[] = $label . '.media must be a string.';
        }
        if ($kind === 'css' && (($asset['defer'] ?? false) || ($asset['async'] ?? false) || ($asset['module'] ?? false))) {
            $warnings[] = $label . ' uses script-only attributes on CSS.';
        }

        return $asset['path'];
    }

    private function validateInject(mixed $inject, string $root, array &$errors, array &$warnings): void
    {
        if (!is_array($inject) || array_is_list($inject)) {
            $errors[] = 'inject must be an object.';

            return;
        }
        foreach ($inject as $target => $entries) {
            if (!is_string($target) || !in_array($target, self::INJECT_TARGETS, true)) {
                $errors[] = 'inject target is not supported: ' . (is_scalar($target) ? (string) $target : gettype($target)) . '.';
                continue;
            }
            if (!is_array($entries) || !array_is_list($entries)) {
                $errors[] = 'inject.' . $target . ' must be an array.';
                continue;
            }
            foreach ($entries as $entry) {
                if (!is_string($entry)) {
                    $errors[] = 'inject.' . $target . ' entries must be paths.';
                    continue;
                }
                $resolved = $this->resolveInside($root, $entry);
                if ($resolved === null) {
                    $errors[] = 'inject.' . $target . ' contains an unsafe or missing path: ' . $entry . '.';
                    continue;
                }
                if (!preg_match('/\.(php|html?)$/i', $resolved)) {
                    $warnings[] = 'inject.' . $target . ' entry will be injected as HTML: ' . $entry . '.';
                }
            }
        }
    }

    private function validateHeaders(mixed $headers, array &$errors): void
    {
        if (!is_array($headers) || array_is_list($headers)) {
            $errors[] = 'headers must be an object.';

            return;
        }
        foreach ($headers as $name => $value) {
            if (!is_string($name) || preg_match(self::HEADER_NAME_PATTERN, $name) !== 1) {
                $errors[] = 'header name is invalid: ' . (is_scalar($name) ? (string) $name : gettype($name)) . '.';
            }
            if (!is_scalar($value) || preg_match('/[\r\n]/', (string) $value) === 1) {
                $errors[] = 'header value is invalid for ' . (is_scalar($name) ? (string) $name : 'header') . '.';
            }
        }
    }

    private function validateFileField(mixed $value, string $label, string $root, string $extension, array &$errors, array &$warnings): void
    {
        if (!is_string($value)) {
            $errors[] = $label . ' must be a path string.';

            return;
        }
        $resolved = $this->resolveInside($root, $value);
        if ($resolved === null) {
            $errors[] = $label . ' must point at an existing file inside the Frag.';

            return;
        }
        if (!str_ends_with(strtolower($resolved), $extension)) {
            $warnings[] = $label . ' file does not end in ' . $extension . '.';
        }
    }

    private function validateRoutes(mixed $routes, string $root, array &$errors, array &$warnings): void
    {
        if (is_string($routes)) {
            $this->validateFileField($routes, 'routes', $root, '.php', $errors, $warnings);

            return;
        }
        if (!is_array($routes) || array_is_list($routes)) {
            $errors[] = 'routes must be a path or an object with admin, client, or public scopes.';

            return;
        }
        foreach (array_keys($routes) as $scope) {
            if (!in_array($scope, ['admin', 'client', 'public'], true)) {
                $errors[] = 'routes scope is not supported: ' . (is_scalar($scope) ? (string) $scope : gettype($scope)) . '.';
            }
        }
        foreach (['admin', 'client', 'public'] as $scope) {
            if (isset($routes[$scope])) {
                $this->validateFileField($routes[$scope], 'routes.' . $scope, $root, '.php', $errors, $warnings);
            }
        }
    }

    private function validateAdmin(mixed $admin, string $root, array &$errors, array &$warnings): void
    {
        if (!is_array($admin) || array_is_list($admin)) {
            $errors[] = 'admin must be an object.';

            return;
        }
        if (isset($admin['view'])) {
            $this->validateFileField($admin['view'], 'admin.view', $root, '.php', $errors, $warnings);
        }
        foreach (['permission', 'managePermission'] as $field) {
            if (isset($admin[$field]) && (!is_string($admin[$field]) || preg_match(self::PERMISSION_PATTERN, $admin[$field]) !== 1)) {
                $errors[] = 'admin.' . $field . ' must be a permission name such as frags.view.';
            }
        }
        if (isset($admin['menu'])) {
            if (!is_array($admin['menu']) || array_is_list($admin['menu'])) {
                $errors[] = 'admin.menu must be an object.';
            } else {
                if (!isset($admin['menu']['label']) || !is_string($admin['menu']['label']) || trim($admin['menu']['label']) === '') {
                    $errors[] = 'admin.menu.label is required.';
                }
                if (isset($admin['menu']['icon']) && (!is_string($admin['menu']['icon']) || preg_match(self::ICON_PATTERN, $admin['menu']['icon']) !== 1)) {
                    $errors[] = 'admin.menu.icon must be a Font Awesome class such as fa-puzzle-piece.';
                }
                if (isset($admin['menu']['group']) && !is_string($admin['menu']['group'])) {
                    $errors[] = 'admin.menu.group must be a string.';
                }
                if (isset($admin['menu']['order']) && (!is_int($admin['menu']['order']) || $admin['menu']['order'] < 0 || $admin['menu']['order'] > 1000)) {
                    $errors[] = 'admin.menu.order must be an integer from 0 to 1000.';
                }
            }
            if (!isset($admin['view']) || !is_string($admin['view']) || $admin['view'] === '') {
                $errors[] = 'admin.menu requires admin.view.';
            }
        }
    }

    private function validateLifecycle(mixed $lifecycle, string $root, array &$errors, array &$warnings): void
    {
        if (!is_array($lifecycle) || array_is_list($lifecycle)) {
            $errors[] = 'lifecycle must be an object.';

            return;
        }
        foreach ($lifecycle as $event => $file) {
            if (!is_string($event) || !in_array($event, self::LIFECYCLE_EVENTS, true)) {
                $errors[] = 'lifecycle event is not supported: ' . (is_scalar($event) ? (string) $event : gettype($event)) . '.';
                continue;
            }
            $this->validateFileField($file, 'lifecycle.' . $event, $root, '.php', $errors, $warnings);
        }
    }

    private function validateMigrations(mixed $migrations, string $root, array &$errors, array &$warnings): void
    {
        if (is_string($migrations)) {
            $directory = $this->resolveInside($root, $migrations);
            if ($directory === null || !is_dir($directory)) {
                $errors[] = 'migrations must point at an existing directory inside the Frag.';

                return;
            }
            foreach (glob($directory . DIRECTORY_SEPARATOR . '*.php') ?: [] as $file) {
                if (!is_file($file)) {
                    $errors[] = 'migrations contains an invalid file: ' . basename($file) . '.';
                }
            }

            return;
        }
        if (!is_array($migrations) || !array_is_list($migrations)) {
            $errors[] = 'migrations must be a directory path or an array of PHP files.';

            return;
        }
        foreach ($migrations as $file) {
            $this->validateFileField($file, 'migrations', $root, '.php', $errors, $warnings);
        }
    }

    private function validateCommands(mixed $commands, string $root, array &$errors, array &$warnings): void
    {
        if (is_string($commands)) {
            $this->validateFileField($commands, 'commands', $root, '.php', $errors, $warnings);

            return;
        }
        if (!is_array($commands) || !array_is_list($commands)) {
            $errors[] = 'commands must be a path or an array of PHP files.';

            return;
        }
        foreach ($commands as $file) {
            $this->validateFileField($file, 'commands', $root, '.php', $errors, $warnings);
        }
    }

    private function typeWarnings(array $manifest, array &$errors, array &$warnings): void
    {
        $hasInjections = isset($manifest['inject']) && is_array($manifest['inject'])
            && array_filter($manifest['inject'], static fn ($entries) => is_array($entries) && $entries !== []) !== [];
        if (($manifest['type'] ?? null) === 'theme' && empty($manifest['assets']['css']) && !$hasInjections) {
            $warnings[] = 'theme has no CSS assets or injection files.';
        }
        if (($manifest['type'] ?? null) === 'security' && empty($manifest['headers'])) {
            $warnings[] = 'security Frag has no headers.';
        }
        if (($manifest['type'] ?? null) === 'tool' && empty($manifest['admin']['view'])) {
            $warnings[] = 'tool Frag has no admin.view.';
        }
        if (($manifest['type'] ?? null) === 'plugin' && empty($manifest['boot']) && empty($manifest['routes']) && empty($manifest['assets']['js']) && !$hasInjections) {
            $warnings[] = 'plugin has no boot file, routes file, JS asset, or injection.';
        }
    }

    private function phpLintBinary(): ?string
    {
        if (PHP_SAPI === 'cli' && PHP_BINARY !== '') {
            return PHP_BINARY;
        }
        foreach ([
            PHP_BINDIR . '/php' . PHP_MAJOR_VERSION . '.' . PHP_MINOR_VERSION,
            PHP_BINDIR . '/php',
        ] as $candidate) {
            if (is_file($candidate) && is_executable($candidate)) {
                return $candidate;
            }
        }

        return null;
    }

    private function lintPhp(string $root, array $manifest, array &$errors, array &$warnings): void
    {
        $php = $this->phpLintBinary();
        if (!function_exists('exec') || $php === null) {
            $warnings[] = 'PHP lint was skipped because the PHP CLI binary is unavailable.';

            return;
        }
        $files = [];
        $iterator = new RecursiveIteratorIterator(
            new RecursiveDirectoryIterator($root, FilesystemIterator::SKIP_DOTS)
        );
        foreach ($iterator as $file) {
            if ($file->isFile() && !$file->isLink() && str_ends_with(strtolower($file->getFilename()), '.php')) {
                $relative = substr($file->getPathname(), strlen($root) + 1);
                if (preg_match('#^(\.git|node_modules)/#', str_replace('\\', '/', $relative)) === 1) {
                    continue;
                }
                $files[] = $file->getPathname();
                if (count($files) >= $this->phpLintLimit) {
                    $warnings[] = 'PHP lint stopped after ' . $this->phpLintLimit . ' files.';
                    break;
                }
            }
        }
        foreach ($files as $file) {
            $output = [];
            $code = 0;
            @exec(escapeshellarg($php) . ' -l ' . escapeshellarg($file) . ' 2>&1', $output, $code);
            if ($code !== 0) {
                $errors[] = 'PHP syntax error in ' . substr($file, strlen($root) + 1) . ': ' . trim(implode(' ', $output));
            }
        }
    }

    private function assertNoNestedSymlinks(string $root, array &$errors): void
    {
        $iterator = new RecursiveIteratorIterator(
            new RecursiveDirectoryIterator($root, FilesystemIterator::SKIP_DOTS),
            RecursiveIteratorIterator::SELF_FIRST
        );
        foreach ($iterator as $file) {
            if ($file->isLink()) {
                $relative = substr($file->getPathname(), strlen($root) + 1);
                if ($relative !== '' && !str_contains($relative, DIRECTORY_SEPARATOR)) {
                    continue;
                }
                $errors[] = 'Nested symlinks are not allowed: ' . $relative . '.';
            }
        }
    }

    public function resolveInside(string $root, string $relative): ?string
    {
        $relative = ltrim(str_replace('\\', '/', $relative), '/');
        if ($relative === '' || str_contains($relative, "\0") || in_array('..', explode('/', $relative), true)) {
            return null;
        }
        $base = realpath($root);
        if ($base === false) {
            return null;
        }
        $target = realpath($base . DIRECTORY_SEPARATOR . $relative);
        if ($target === false || ($target !== $base && !str_starts_with($target, $base . DIRECTORY_SEPARATOR))) {
            return null;
        }

        return $target;
    }

    private function validRange(mixed $range): bool
    {
        if (!is_string($range)) {
            return false;
        }
        $tokens = preg_split('/\s*(?:\|\||,|\s)\s*/', trim($range), -1, PREG_SPLIT_NO_EMPTY) ?: [];
        if ($tokens === []) {
            return false;
        }
        foreach ($tokens as $token) {
            if ($token !== '*' && strtolower($token) !== 'x' && preg_match(self::REQUIREMENT_PATTERN, $token) !== 1) {
                return false;
            }
        }

        return true;
    }
}
