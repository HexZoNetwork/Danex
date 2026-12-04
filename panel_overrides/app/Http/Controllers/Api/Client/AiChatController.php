<?php

namespace Pterodactyl\Http\Controllers\Api\Client;

use Illuminate\Http\JsonResponse;
use Illuminate\Http\Request;
use Illuminate\Support\Facades\Log;
use Symfony\Component\HttpFoundation\StreamedResponse;
use Throwable;

class AiChatController extends ClientApiController
{
    private const SESSION_PATTERN = '[A-Za-z0-9_-]{8,64}';
    private const RUN_TOKEN_MEMO = 'hexai-run';
    private const MAX_MESSAGE_LENGTH = 60000;
    private const MAX_CONTEXT_SELECTION = 4000;

    public function config(Request $request): JsonResponse
    {
        $secret = $this->secret();

        return new JsonResponse([
            'enabled' => $this->enabled() && $secret !== '',
            'maxSteps' => (int) config('pteroprotect.ai.max_steps', 150),
            'sessionMaxBytes' => (int) config('pteroprotect.ai.session_max_bytes', 524288000),
            'model' => (string) config('pteroprotect.ai.model', 'deepseek-v4.1-flash-free'),
            'gateway' => $this->gatewayUrl(),
            'capabilities' => [
                'panelControl' => true,
                'codeEditor' => true,
                'terminal' => true,
                'browser' => true,
                'shell' => true,
                'sandbox' => true,
                'serverSecurity' => true,
            ],
        ]);
    }

    public function sessions(Request $request): JsonResponse
    {
        return $this->proxyJson($request, 'GET', '/v1/sessions');
    }

    public function createSession(Request $request): JsonResponse
    {
        return $this->proxyJson($request, 'POST', '/v1/sessions', []);
    }

    public function show(Request $request, string $session): JsonResponse
    {
        return $this->proxyJson($request, 'GET', '/v1/sessions/' . $session);
    }

    public function stream(Request $request, string $session): StreamedResponse
    {
        if (!$this->enabled() || $this->secret() === '') {
            return $this->streamError('AI chat is not enabled on this panel.');
        }

        $after = max(-1, (int) $request->query('after', -1));
        $user = (string) $request->user()->id;
        $path = '/v1/sessions/' . $session . '/stream';
        $headers = $this->signedHeaders($user, 'GET', $path);
        $headers[] = 'Accept: text/event-stream';
        $url = $this->gatewayUrl() . $path . '?after=' . $after;

        return new StreamedResponse(function () use ($url, $headers) {
            while (ob_get_level() > 0) {
                @ob_end_flush();
            }
            @ini_set('zlib.output_compression', '0');
            @set_time_limit(0);

            $ch = curl_init($url);
            curl_setopt_array($ch, [
                CURLOPT_HTTPGET => true,
                CURLOPT_HTTPHEADER => $headers,
                CURLOPT_CONNECTTIMEOUT => 10,
                CURLOPT_TIMEOUT => 0,
                CURLOPT_RETURNTRANSFER => false,
                CURLOPT_WRITEFUNCTION => function ($curl, string $chunk): int {
                    echo $chunk;
                    @flush();
                    return strlen($chunk);
                },
            ]);

            $ok = curl_exec($ch);
            if ($ok === false) {
                $message = curl_error($ch);
                Log::warning('hexai gateway stream failed', ['error' => $message]);
                echo "event: error\ndata: " . json_encode([
                    'type' => 'error',
                    'message' => 'AI gateway is unreachable: ' . $message,
                ]) . "\n\n";
                @flush();
            }
            curl_close($ch);
        }, 200, [
            'Content-Type' => 'text/event-stream; charset=utf-8',
            'Cache-Control' => 'no-cache, no-transform',
            'X-Accel-Buffering' => 'no',
            'Connection' => 'keep-alive',
        ]);
    }

    public function cancelRun(Request $request, string $session): JsonResponse
    {
        return $this->proxyJson($request, 'POST', '/v1/sessions/' . $session . '/cancel', []);
    }

    public function destroy(Request $request, string $session): JsonResponse
    {
        return $this->proxyJson($request, 'DELETE', '/v1/sessions/' . $session);
    }

    public function memory(Request $request): JsonResponse
    {
        return $this->proxyJson($request, 'GET', '/v1/memory');
    }

    public function memorySave(Request $request): JsonResponse
    {
        $validated = $request->validate([
            'content' => 'present|string|max:200000',
        ]);

        return $this->proxyJson($request, 'PUT', '/v1/memory', ['content' => (string) $validated['content']]);
    }

    public function profile(Request $request): JsonResponse
    {
        return $this->proxyJson($request, 'GET', '/v1/profile');
    }

    public function profileSave(Request $request): JsonResponse
    {
        $validated = $request->validate([
            'name' => 'present|string|max:80',
            'instructions' => 'present|string|max:20000',
        ]);

        return $this->proxyJson($request, 'PUT', '/v1/profile', [
            'name' => (string) $validated['name'],
            'instructions' => (string) $validated['instructions'],
        ]);
    }

    public function skills(Request $request): JsonResponse
    {
        return $this->proxyJson($request, 'GET', '/v1/skills');
    }

    public function skillCreate(Request $request): JsonResponse
    {
        $validated = $request->validate([
            'name' => 'required|string|max:80',
            'description' => 'nullable|string|max:300',
            'content' => 'nullable|string|max:40000',
            'enabled' => 'nullable|boolean',
        ]);

        return $this->proxyJson($request, 'POST', '/v1/skills', [
            'name' => (string) $validated['name'],
            'description' => (string) ($validated['description'] ?? ''),
            'content' => (string) ($validated['content'] ?? ''),
            'enabled' => (bool) ($validated['enabled'] ?? true),
        ]);
    }

    public function skillUpdate(Request $request, string $skill): JsonResponse
    {
        $validated = $request->validate([
            'name' => 'sometimes|string|max:80',
            'description' => 'sometimes|string|max:300',
            'content' => 'sometimes|string|max:40000',
            'enabled' => 'sometimes|boolean',
        ]);

        return $this->proxyJson($request, 'PUT', '/v1/skills/' . $skill, $validated);
    }

    public function skillDelete(Request $request, string $skill): JsonResponse
    {
        return $this->proxyJson($request, 'DELETE', '/v1/skills/' . $skill);
    }

    public function toolResult(Request $request): JsonResponse
    {
        $validated = $request->validate([
            'call_id' => 'required|string|max:80',
            'result' => 'present',
        ]);

        return $this->proxyJson($request, 'POST', '/v1/tool-result', [
            'call_id' => (string) $validated['call_id'],
            'result' => $validated['result'],
        ], 60);
    }

    public function chat(Request $request): StreamedResponse
    {
        if (!$this->enabled() || $this->secret() === '') {
            return $this->streamError('AI chat is not enabled on this panel.');
        }

        $validated = $request->validate([
            'message' => 'required|string|max:' . self::MAX_MESSAGE_LENGTH,
            'session_id' => 'nullable|string|regex:/^[A-Za-z0-9_-]{8,64}$/',
            'context' => 'nullable|array',
        ]);

        $user = (string) $request->user()->id;
        $payload = json_encode([
            'session_id' => $validated['session_id'] ?? null,
            'message' => (string) $validated['message'],
            'context' => (object) $this->sanitiseContext($validated['context'] ?? []),
        ], JSON_UNESCAPED_SLASHES | JSON_UNESCAPED_UNICODE);

        $headers = $this->signedHeaders($user, 'POST', '/v1/chat');
        $headers[] = 'Content-Type: application/json';
        $headers[] = 'Accept: text/event-stream';
        $panelToken = $this->issueRunToken($request);
        if ($panelToken !== '') {
            $headers[] = 'X-HexAI-Panel-Token: ' . $panelToken;
        }

        $url = $this->gatewayUrl() . '/v1/chat';

        return new StreamedResponse(function () use ($url, $payload, $headers) {
            while (ob_get_level() > 0) {
                @ob_end_flush();
            }
            @ini_set('zlib.output_compression', '0');
            @set_time_limit(0);

            $ch = curl_init($url);
            curl_setopt_array($ch, [
                CURLOPT_POST => true,
                CURLOPT_POSTFIELDS => $payload,
                CURLOPT_HTTPHEADER => $headers,
                CURLOPT_CONNECTTIMEOUT => 10,
                CURLOPT_TIMEOUT => 0,
                CURLOPT_RETURNTRANSFER => false,
                CURLOPT_WRITEFUNCTION => function ($curl, string $chunk): int {
                    echo $chunk;
                    @flush();
                    return strlen($chunk);
                },
            ]);

            $ok = curl_exec($ch);
            if ($ok === false) {
                $message = curl_error($ch);
                Log::warning('hexai gateway stream failed', ['error' => $message]);
                echo "event: error\ndata: " . json_encode([
                    'type' => 'error',
                    'message' => 'AI gateway is unreachable: ' . $message,
                ]) . "\n\n";
                @flush();
            }
            curl_close($ch);
        }, 200, [
            'Content-Type' => 'text/event-stream; charset=utf-8',
            'Cache-Control' => 'no-cache, no-transform',
            'X-Accel-Buffering' => 'no',
            'Connection' => 'keep-alive',
        ]);
    }

    private function proxyJson(Request $request, string $method, string $path, ?array $body = null, int $timeout = 120): JsonResponse
    {
        if (!$this->enabled() || $this->secret() === '') {
            return new JsonResponse(['error' => 'AI chat is not enabled on this panel.'], 503);
        }

        $user = (string) $request->user()->id;
        $headers = $this->signedHeaders($user, $method, $path);
        $headers[] = 'Content-Type: application/json';
        $headers[] = 'Accept: application/json';

        $ch = curl_init($this->gatewayUrl() . $path);
        $options = [
            CURLOPT_CUSTOMREQUEST => $method,
            CURLOPT_RETURNTRANSFER => true,
            CURLOPT_CONNECTTIMEOUT => 10,
            CURLOPT_TIMEOUT => $timeout,
            CURLOPT_HTTPHEADER => $headers,
        ];
        if ($body !== null) {
            $options[CURLOPT_POSTFIELDS] = json_encode($body, JSON_UNESCAPED_SLASHES | JSON_UNESCAPED_UNICODE);
        }
        curl_setopt_array($ch, $options);
        $raw = curl_exec($ch);
        $status = (int) curl_getinfo($ch, CURLINFO_HTTP_CODE);
        $error = curl_error($ch);
        curl_close($ch);

        if ($raw === false) {
            Log::warning('hexai gateway request failed', ['path' => $path, 'error' => $error]);
            return new JsonResponse(['error' => 'AI gateway is unreachable.'], 502);
        }

        $decoded = json_decode((string) $raw, true);
        if (!is_array($decoded)) {
            return new JsonResponse(['error' => 'AI gateway returned an invalid response.'], 502);
        }

        return new JsonResponse($decoded, $status >= 400 ? $status : 200);
    }

    private function issueRunToken(Request $request): string
    {
        try {
            $user = $request->user();
            if (!$user) {
                return '';
            }
            $user->tokens()
                ->where('memo', self::RUN_TOKEN_MEMO)
                ->where('created_at', '<', now()->subHours(12))
                ->delete();
            $identifier = \Pterodactyl\Models\ApiKey::generateTokenIdentifier(\Pterodactyl\Models\ApiKey::TYPE_ACCOUNT);
            $plain = \Illuminate\Support\Str::random(\Pterodactyl\Models\ApiKey::KEY_LENGTH);
            $user->tokens()->forceCreate([
                'user_id' => $user->id,
                'key_type' => \Pterodactyl\Models\ApiKey::TYPE_ACCOUNT,
                'identifier' => $identifier,
                'token' => encrypt($plain),
                'memo' => self::RUN_TOKEN_MEMO,
                'allowed_ips' => [],
            ]);

            return $identifier . $plain;
        } catch (Throwable $e) {
            Log::warning('hexai run token issue failed', ['error' => $e->getMessage()]);

            return '';
        }
    }

    private function signedHeaders(string $user, string $method, string $path): array
    {
        $timestamp = (string) time();
        $signature = hash_hmac(
            'sha256',
            $user . '|' . $timestamp . '|' . strtoupper($method) . '|' . $path,
            $this->secret()
        );

        return [
            'X-HexAI-User: ' . $user,
            'X-HexAI-Ts: ' . $timestamp,
            'X-HexAI-Signature: ' . $signature,
        ];
    }

    private function sanitiseContext(array $context): array
    {
        $clean = [];
        foreach (['path', 'title', 'server', 'serverName'] as $key) {
            if (isset($context[$key]) && is_scalar($context[$key])) {
                $clean[$key] = mb_substr((string) $context[$key], 0, 500);
            }
        }
        if (isset($context['selection']) && is_scalar($context['selection'])) {
            $clean['selection'] = mb_substr((string) $context['selection'], 0, self::MAX_CONTEXT_SELECTION);
        }

        return $clean;
    }

    private function streamError(string $message): StreamedResponse
    {
        return new StreamedResponse(function () use ($message) {
            echo "event: error\ndata: " . json_encode(['type' => 'error', 'message' => $message]) . "\n\n";
            @flush();
        }, 200, [
            'Content-Type' => 'text/event-stream; charset=utf-8',
            'Cache-Control' => 'no-cache, no-transform',
            'X-Accel-Buffering' => 'no',
        ]);
    }

    private function enabled(): bool
    {
        return (bool) config('pteroprotect.ai.enabled', true);
    }

    private function secret(): string
    {
        return (string) config('pteroprotect.ai.shared_secret', '');
    }

    private function gatewayUrl(): string
    {
        return rtrim((string) config('pteroprotect.ai.gateway_url', 'http://127.0.0.1:18190'), '/');
    }
}
