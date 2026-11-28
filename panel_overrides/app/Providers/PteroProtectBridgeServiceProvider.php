<?php

namespace Pterodactyl\Providers;

use Illuminate\Support\ServiceProvider;

class PteroProtectBridgeServiceProvider extends ServiceProvider
{
    public function register(): void
    {
        $config = base_path('config/pteroprotect.php');
        if (is_file($config)) {
            $this->mergeConfigFrom($config, 'pteroprotect');
        }
    }

    public function boot(): void
    {
        $views = base_path('resources/views');
        if (is_dir($views)) {
            $this->loadViewsFrom($views, 'pteroprotect');
        }

        $routes = base_path('routes/admin.php');
        if (is_file($routes) && (bool) config('pteroprotect.bridge.load_routes', true)) {
            $this->loadRoutesFrom($routes);
        }
    }
}
