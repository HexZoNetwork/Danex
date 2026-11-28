<?php

namespace Pterodactyl\Services\PteroProtect;

class FeaturePackService
{
    /**
     * @return array<string,mixed>
     */
    public function summary(): array
    {
        $manifest = $this->manifest();
        $features = $manifest['features'] ?? [];
        $categories = [];
        foreach ($features as $feature) {
            if (!is_array($feature)) {
                continue;
            }
            $category = (string) ($feature['category'] ?? 'Other');
            $categories[$category][] = $feature;
        }
        ksort($categories);

        return [
            'schema_version' => $manifest['schema_version'] ?? 1,
            'source' => $manifest['_source'] ?? null,
            'count' => count($features),
            'categories' => $categories,
        ];
    }

    /**
     * @return array<string,mixed>
     */
    public function manifest(): array
    {
        foreach ($this->candidates() as $path) {
            if (!is_file($path)) {
                continue;
            }
            $raw = file_get_contents($path);
            if ($raw === false) {
                continue;
            }
            $decoded = json_decode($raw, true);
            if (!is_array($decoded) || !isset($decoded['features']) || !is_array($decoded['features'])) {
                continue;
            }
            $decoded['_source'] = $path;
            return $decoded;
        }

        return ['schema_version' => 1, 'features' => []];
    }

    /**
     * @return list<string>
     */
    private function candidates(): array
    {
        return [
            base_path('feature-pack.json'),
            base_path('panel_overrides/feature-pack.json'),
            dirname(__DIR__, 3) . '/feature-pack.json',
        ];
    }
}
