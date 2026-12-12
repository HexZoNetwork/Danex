<?php

namespace Pterodactyl\Frags;

use Closure;
use Illuminate\Http\Request;

class FragHeadersMiddleware
{
    public function __construct(private FragManager $manager)
    {
    }

    public function handle(Request $request, Closure $next): mixed
    {
        $response = $next($request);

        foreach ($this->manager->enabled() as $frag) {
            if ($frag->type() !== 'security') {
                continue;
            }
            foreach ($frag->headers() as $name => $value) {
                if (!is_string($name) || !preg_match('/^[A-Za-z0-9-]{1,64}$/', $name) || !is_scalar($value)) {
                    continue;
                }
                $response->headers->set($name, str_replace(["\r", "\n"], '', (string) $value));
            }
        }

        return $response;
    }
}
