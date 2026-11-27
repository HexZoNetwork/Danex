<?php

namespace Pterodactyl\Http\Middleware;

use GuzzleHttp\Client;
use Illuminate\Http\Request;
use Illuminate\Http\Response;
use Pterodactyl\Events\Auth\FailedCaptcha;
use Illuminate\Contracts\Config\Repository;
use Illuminate\Contracts\Events\Dispatcher;
use Symfony\Component\HttpKernel\Exception\HttpException;

class VerifyReCaptcha
{
    public function __construct(private Dispatcher $dispatcher, private Repository $config)
    {
    }

    public function handle(Request $request, \Closure $next): mixed
    {
        if (!$this->config->get('recaptcha.enabled')) {
            return $next($request);
        }

        if ($request->filled('g-recaptcha-response')) {
            $client = new Client();
            $res = $client->post($this->config->get('recaptcha.domain'), [
                'form_params' => [
                    'secret' => $this->config->get('recaptcha.secret_key'),
                    'response' => $request->input('g-recaptcha-response'),
                ],
                'timeout' => 5,
                'connect_timeout' => 3,
            ]);

            if ($res->getStatusCode() === 200) {
                $result = json_decode($res->getBody());

                if (is_object($result) && (bool) ($result->success ?? false) && (!$this->config->get('recaptcha.verify_domain') || $this->isResponseVerified($result, $request))) {
                    return $next($request);
                }
            }
        }

        $this->dispatcher->dispatch(new FailedCaptcha($request->ip(), $request->userAgent()));

        throw new HttpException(Response::HTTP_UNPROCESSABLE_ENTITY, 'reCAPTCHA verification failed.');
    }

    private function isResponseVerified(\stdClass $result, Request $request): bool
    {
        if (!$this->config->get('recaptcha.verify_domain')) {
            return false;
        }

        // SEC-025: the Host header is client-controlled and must not decide which
        // hostname a reCAPTCHA token is valid for. Compare against the configured
        // application host instead.
        $expectedHost = parse_url((string) $this->config->get('app.url'), PHP_URL_HOST);
        $responseHost = strtolower(trim((string) ($result->hostname ?? '')));

        if (!is_string($expectedHost) || $expectedHost === '' || $responseHost === '') {
            return false;
        }

        return hash_equals(strtolower($expectedHost), $responseHost);
    }
}
