<?php

namespace Pterodactyl\Frags;

use Illuminate\Support\Facades\Log;
use Throwable;

class FragInjector
{
    private const MAX_BYTES = 8388608;

    public function __construct(
        private readonly FragManager $manager,
        private readonly Hooks $hooks,
        private readonly FragAssets $assets,
    ) {
    }

    public function render(string $target): string
    {
        if (!(bool) config('frags.enabled', true)) {
            return '';
        }

        $html = '';
        foreach ($this->manager->enabled() as $frag) {
            foreach ($frag->injections($target) as $relative) {
                $file = $frag->safeFile($relative);
                if ($file === null) {
                    continue;
                }

                $chunk = $this->renderFile($frag, $file, $target);
                if ($chunk === null) {
                    continue;
                }
                if (strlen($html) + strlen($chunk) > self::MAX_BYTES) {
                    Log::warning('Frag injection exceeded the output limit', [
                        'frag' => $frag->id,
                        'target' => $target,
                    ]);
                    break 2;
                }

                $html .= $chunk;
            }
        }

        return $html;
    }

    private function renderFile(Frag $frag, string $file, string $target): ?string
    {
        $level = ob_get_level();

        try {
            if (strtolower((string) pathinfo($file, PATHINFO_EXTENSION)) === 'php') {
                ob_start();

                $manager = $this->manager;
                $hooks = $this->hooks;
                $assets = $this->assets;

                (static function (string $__file) use ($frag, $manager, $hooks, $assets, $target): void {
                    $settings = $frag->settings();
                    require $__file;
                })($file);

                $output = (string) ob_get_clean();
            } else {
                if (filesize($file) > self::MAX_BYTES) {
                    Log::warning('Frag injection file is too large', [
                        'frag' => $frag->id,
                        'target' => $target,
                        'file' => $file,
                    ]);

                    return null;
                }
                $output = (string) file_get_contents($file);
            }
        } catch (Throwable $exception) {
            while (ob_get_level() > $level) {
                ob_end_clean();
            }
            Log::warning('Frag injection failed', [
                'frag' => $frag->id,
                'target' => $target,
                'file' => $file,
                'error' => $exception->getMessage(),
            ]);

            return null;
        }

        if (strlen($output) > self::MAX_BYTES) {
            Log::warning('Frag injection output is too large', [
                'frag' => $frag->id,
                'target' => $target,
            ]);

            return null;
        }

        return $output;
    }
}
