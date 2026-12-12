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
            return new FragManager(
                base_path((string) config('frags.path', 'frags')),
                storage_path('app/frags/state.json'),
                storage_path('app/frags/settings'),
                (bool) config('frags.allow_uploads', true),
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
