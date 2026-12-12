<?php

namespace Pterodactyl\Frags;

class Hooks
{
    private array $actions = [];

    private array $filters = [];

    public function addAction(string $hook, callable $callback, int $priority = 10): void
    {
        $this->actions[$hook][$priority][] = $callback;
    }

    public function doAction(string $hook, mixed ...$args): void
    {
        foreach ($this->callbacks($this->actions, $hook) as $callback) {
            $callback(...$args);
        }
    }

    public function addFilter(string $hook, callable $callback, int $priority = 10): void
    {
        $this->filters[$hook][$priority][] = $callback;
    }

    public function applyFilters(string $hook, mixed $value, mixed ...$args): mixed
    {
        foreach ($this->callbacks($this->filters, $hook) as $callback) {
            $value = $callback($value, ...$args);
        }

        return $value;
    }

    private function callbacks(array $registry, string $hook): array
    {
        if (!isset($registry[$hook])) {
            return [];
        }

        $priorities = $registry[$hook];
        ksort($priorities);

        return array_merge(...array_values($priorities));
    }
}
