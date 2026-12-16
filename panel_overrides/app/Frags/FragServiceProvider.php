<?php

namespace Pterodactyl\Frags;

use Illuminate\Support\Facades\Blade;
use Illuminate\Support\Facades\Route;
use Illuminate\Support\ServiceProvider;

class FragServiceProvider extends ServiceProvider
{
    public function register(): void
    {
        $this->mergeConfigFrom(config_path('frags.php'), 'frags');

        $this->app->singleton(FragManager::class, function () {
            $settingsPath = storage_path('app/frags/settings');
            $options = [
                'require_signature' => (bool) config('frags.require_signature', false),
                'trusted_keys' => (array) config('frags.trusted_keys', []),
                'backup_limit' => (int) config('frags.backup_limit', 5),
                'extract_max_mb' => (int) config('frags.extract_max_mb', 100),
                'max_files' => (int) config('frags.max_files', 5000),
                'php_lint' => (bool) config('frags.php_lint', true),
            ];
            $registryUrl = config('frags.registry_url');
            $registry = new FragRegistry(
                (string) config('frags.registry_path', storage_path('app/frags/registry.json')),
                is_string($registryUrl) && trim($registryUrl) !== '' ? trim($registryUrl) : null,
            );

            return new FragManager(
                base_path((string) config('frags.path', 'frags')),
                storage_path('app/frags/state.json'),
                $settingsPath,
                (bool) config('frags.allow_uploads', true),
                null,
                new FragValidator((bool) ($options['php_lint'] ?? true)),
                new FragSettings($settingsPath),
                new FragSignature(),
                $registry,
                $options,
            );
        });
        $this->app->singleton(Hooks::class);
        $this->app->singleton(FragAssets::class);
        $this->app->singleton(FragInjector::class);
    }

    public function boot(): void
    {
        Blade::directive('fragsStyles', fn () => "<?php echo app(\\Pterodactyl\\Frags\\FragAssets::class)->renderStyles(); ?>");
        Blade::directive('fragsScripts', fn () => "<?php echo app(\\Pterodactyl\\Frags\\FragAssets::class)->renderScripts(); ?>");

        foreach ([
            'fragsHead' => 'head',
            'fragsBodyStart' => 'bodyStart',
            'fragsBodyEnd' => 'bodyEnd',
            'fragsLoginHead' => 'loginHead',
            'fragsLoginBodyStart' => 'loginBodyStart',
            'fragsLoginBodyEnd' => 'loginBodyEnd',
            'fragsAdminHead' => 'adminHead',
            'fragsAdminBodyStart' => 'adminBodyStart',
            'fragsAdminBodyEnd' => 'adminBodyEnd',
        ] as $directive => $target) {
            Blade::directive($directive, fn () => sprintf(
                "<?php echo app(\\Pterodactyl\\Frags\\FragInjector::class)->render('%s'); ?>",
                $target
            ));
        }

        Route::get('/frags/assets/{id}/{path}', [FragController::class, 'asset'])
            ->where('path', '.*')
            ->name('frags.asset');

        if ((bool) config('frags.enabled', true)) {
            $kernel = $this->app->make(\Illuminate\Contracts\Http\Kernel::class);
            $kernel->appendMiddlewareToGroup('web', FragHeadersMiddleware::class);

            $this->app->make(FragManager::class)->boot(
                $this->app->make(Hooks::class),
                $this->app->make(FragAssets::class),
            );
            $this->app->make(Hooks::class)->doAction('frags.booted');
        }
    }
}
