<?php

namespace Pterodactyl\Frags;

class FragAssets
{
    private array $styles = [];

    private array $scripts = [];

    public function addStyle(string $url, array $attributes = []): void
    {
        $this->styles[$url] = $this->normalizeAttributes($attributes, false);
    }

    public function addScript(string $url, bool|array $attributes = true): void
    {
        $attributes = is_array($attributes) ? $attributes : ['defer' => $attributes];
        $this->scripts[$url] = $this->normalizeAttributes($attributes, true);
    }

    public function styles(): array
    {
        return array_keys($this->styles);
    }

    public function scripts(): array
    {
        $scripts = [];
        foreach ($this->scripts as $url => $attributes) {
            $scripts[$url] = (bool) ($attributes['defer'] ?? false);
        }

        return $scripts;
    }

    public function styleEntries(): array
    {
        return $this->styles;
    }

    public function scriptEntries(): array
    {
        return $this->scripts;
    }

    public function renderStyles(): string
    {
        $html = '';
        foreach ($this->styles as $url => $attributes) {
            $html .= '<link rel="stylesheet" href="' . $this->escape($url) . '"' . $this->renderAttributes($attributes, false) . '>' . PHP_EOL;
        }

        return $html;
    }

    public function renderScripts(): string
    {
        $html = '';
        foreach ($this->scripts as $url => $attributes) {
            $html .= '<script src="' . $this->escape($url) . '"' . $this->renderAttributes($attributes, true) . '></script>' . PHP_EOL;
        }

        return $html;
    }

    private function normalizeAttributes(array $attributes, bool $script): array
    {
        $normalized = [];
        foreach (['defer', 'async', 'module', 'nomodule'] as $flag) {
            if ($script && isset($attributes[$flag])) {
                $normalized[$flag] = (bool) $attributes[$flag];
            }
        }
        foreach (['integrity', 'crossorigin', 'media', 'nonce'] as $attribute) {
            if (isset($attributes[$attribute]) && is_string($attributes[$attribute]) && $attributes[$attribute] !== '') {
                $normalized[$attribute] = $attributes[$attribute];
            }
        }
        if ($script && ($normalized['module'] ?? false)) {
            unset($normalized['defer']);
        }

        return $normalized;
    }

    private function renderAttributes(array $attributes, bool $script): string
    {
        $html = '';
        foreach ($attributes as $name => $value) {
            if ($script && in_array($name, ['defer', 'async', 'nomodule'], true)) {
                if ($value) {
                    $html .= ' ' . $name;
                }
                continue;
            }
            if ($script && $name === 'module') {
                if ($value) {
                    $html .= ' type="module"';
                }
                continue;
            }
            if (in_array($name, ['integrity', 'crossorigin', 'media', 'nonce'], true)) {
                $html .= ' ' . $name . '="' . $this->escape((string) $value) . '"';
            }
        }

        return $html;
    }

    private function escape(string $value): string
    {
        return htmlspecialchars($value, ENT_QUOTES | ENT_SUBSTITUTE, 'UTF-8');
    }
}
