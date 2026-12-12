<?php

namespace Pterodactyl\Frags;

class FragAssets
{
    private array $styles = [];

    private array $scripts = [];

    public function addStyle(string $url): void
    {
        $this->styles[$url] = true;
    }

    public function addScript(string $url, bool $defer = true): void
    {
        $this->scripts[$url] = $defer;
    }

    public function styles(): array
    {
        return array_keys($this->styles);
    }

    public function scripts(): array
    {
        return $this->scripts;
    }

    public function renderStyles(): string
    {
        $html = '';
        foreach ($this->styles() as $url) {
            $html .= '<link rel="stylesheet" href="' . e($url) . '">' . PHP_EOL;
        }

        return $html;
    }

    public function renderScripts(): string
    {
        $html = '';
        foreach ($this->scripts() as $url => $defer) {
            $html .= '<script src="' . e($url) . '"' . ($defer ? ' defer' : '') . '></script>' . PHP_EOL;
        }

        return $html;
    }
}
