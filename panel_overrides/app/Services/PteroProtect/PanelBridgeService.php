<?php

namespace Pterodactyl\Services\PteroProtect;

use RuntimeException;

class PanelBridgeService
{
    /**
     * @return array<string,mixed>
     */
    public function health(): array
    {
        $version = $this->panelVersion();
        $manifest = $this->manifest();
        $legacy = version_compare($version, '2.0.0', '<');

        return [
            'panel_version' => $version,
            'legacy' => $legacy,
            'mode' => $legacy ? 'legacy-overrides' : ($manifest === null ? 'unsupported' : 'extension-bridge'),
            'manifest' => $manifest,
            'manifest_path' => $this->manifestPath(),
            'capabilities' => $this->capabilities($legacy, $manifest !== null),
        ];
    }

    public function panelVersion(): string
    {
        $version = (string) config('app.version', '0.0.0');
        return $version !== '' ? $version : '0.0.0';
    }

    /**
     * @return array<string,mixed>|null
     */
    public function manifest(): ?array
    {
        $path = $this->manifestPath();
        if ($path === null || !is_file($path)) {
            return null;
        }

        $raw = file_get_contents($path);
        if ($raw === false) {
            return null;
        }
        $decoded = json_decode($raw, true);
        if (!is_array($decoded) || ($decoded['id'] ?? '') !== 'danex') {
            return null;
        }

        return $decoded;
    }

    public function manifestPath(): ?string
    {
        $candidates = [
            base_path('pterodactyl-extension.json'),
            base_path('panel_overrides/pterodactyl-extension.json'),
            dirname(__DIR__, 3) . '/pterodactyl-extension.json',
        ];
        foreach ($candidates as $candidate) {
            if (is_file($candidate)) {
                return $candidate;
            }
        }

        return null;
    }

    /**
     * @return array<string,string>
     */
    public function capabilities(bool $legacy, bool $hasManifest): array
    {
        $capabilities = [];
        foreach ([
            'protect-admin',
            'quarantine-ledger',
            'action-guard',
            'rule-test',
            'node-check',
            'waf-middleware',
            'challenge-pages',
        ] as $capability) {
            if ($legacy) {
                $capabilities[$capability] = 'legacy';
            } elseif ($hasManifest) {
                $capabilities[$capability] = 'bridge';
            } else {
                $capabilities[$capability] = 'unavailable';
            }
        }

        return $capabilities;
    }

    public function assertCompatible(): void
    {
        $health = $this->health();
        if ($health['mode'] === 'unsupported') {
            throw new RuntimeException('Danex bridge manifest is missing for this Pterodactyl version.');
        }
    }
}
