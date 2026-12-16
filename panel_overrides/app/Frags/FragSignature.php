<?php

namespace Pterodactyl\Frags;

use RecursiveDirectoryIterator;
use RecursiveIteratorIterator;
use FilesystemIterator;
use RuntimeException;

class FragSignature
{
    public const FILE = 'frag.sig';
    public const ALGORITHM = 'ed25519';

    public function verify(string $directory, array $trustedKeys = []): array
    {
        $root = realpath($directory);
        if ($root === false || !is_dir($root)) {
            return $this->result('invalid', false, [], ['Frag directory does not exist.']);
        }
        $signaturePath = $root . DIRECTORY_SEPARATOR . self::FILE;
        if (!is_file($signaturePath)) {
            return $this->result('unsigned', false, [], [], ['Frag is not signed.']);
        }
        $decoded = json_decode((string) file_get_contents($signaturePath), true);
        if (!is_array($decoded) || array_is_list($decoded)) {
            return $this->result('invalid', true, [], ['frag.sig must contain a JSON object.']);
        }
        $errors = [];
        if (($decoded['version'] ?? null) !== 1) {
            $errors[] = 'frag.sig has an unsupported version.';
        }
        if (($decoded['algorithm'] ?? null) !== self::ALGORITHM) {
            $errors[] = 'frag.sig must use the ed25519 algorithm.';
        }
        $keyId = $decoded['keyId'] ?? null;
        if (!is_string($keyId) || preg_match('/^sha256:[a-f0-9]{64}$/', $keyId) !== 1) {
            $errors[] = 'frag.sig has an invalid keyId.';
        }
        $signedAt = $decoded['signedAt'] ?? null;
        if (!is_string($signedAt) || trim($signedAt) === '') {
            $errors[] = 'frag.sig has an invalid signedAt value.';
        }
        $manifestHash = $this->normalizeHash($decoded['manifestHash'] ?? null);
        if ($manifestHash === null) {
            $errors[] = 'frag.sig has an invalid manifestHash.';
        }
        $files = $decoded['files'] ?? null;
        if (!is_array($files) || array_is_list($files)) {
            $errors[] = 'frag.sig has an invalid files map.';
            $files = [];
        }
        $signature = $decoded['signature'] ?? null;
        if (!is_string($signature) || base64_decode($signature, true) === false) {
            $errors[] = 'frag.sig has an invalid signature.';
        }
        if ($errors !== []) {
            return $this->result('invalid', true, $decoded, $errors);
        }

        $actual = $this->collectHashes($root);
        $listed = [];
        foreach ($files as $relative => $hash) {
            if (!is_string($relative)) {
                $errors[] = 'frag.sig files map contains an invalid path.';
                continue;
            }
            $normalized = ltrim(str_replace('\\', '/', $relative), '/');
            if ($normalized === '' || $normalized === self::FILE || in_array('..', explode('/', $normalized), true)) {
                $errors[] = 'frag.sig files map contains an unsafe path: ' . $relative . '.';
                continue;
            }
            $normalizedHash = $this->normalizeHash($hash);
            if ($normalizedHash === null) {
                $errors[] = 'frag.sig has an invalid hash for ' . $relative . '.';
                continue;
            }
            if (!array_key_exists($normalized, $actual)) {
                $errors[] = 'frag.sig lists a missing file: ' . $relative . '.';
                continue;
            }
            if (!hash_equals($actual[$normalized], $normalizedHash)) {
                $errors[] = 'frag.sig hash mismatch for ' . $relative . '.';
            }
            $listed[$normalized] = (string) $hash;
        }
        foreach (array_keys($actual) as $relative) {
            if (!array_key_exists($relative, $listed)) {
                $errors[] = 'frag.sig does not cover the file: ' . $relative . '.';
            }
        }
        if ($manifestHash !== null && isset($actual['frag.json']) && !hash_equals($actual['frag.json'], $manifestHash)) {
            $errors[] = 'frag.sig manifestHash does not match frag.json.';
        }
        if ($errors !== []) {
            return $this->result('invalid', true, $decoded, $errors);
        }

        if (!function_exists('sodium_crypto_sign_verify_detached')) {
            return $this->result('unknown', true, $decoded, [], ['The sodium extension is unavailable; the signature could not be verified.']);
        }
        $publicKey = $this->lookupTrustedKey((string) $keyId, $trustedKeys);
        if ($publicKey === null) {
            return $this->result('unknown', true, $decoded, [], ['The signing key is not trusted by this panel.']);
        }
        $payload = $this->payload($decoded, $listed);
        $rawSignature = base64_decode((string) $signature, true);
        if ($rawSignature === false || sodium_crypto_sign_verify_detached($rawSignature, $payload, $publicKey) !== true) {
            return $this->result('invalid', true, $decoded, ['frag.sig signature verification failed.']);
        }

        return $this->result('valid', true, $decoded);
    }

    public static function keyIdForPublicKey(string $rawPublicKey): string
    {
        return 'sha256:' . hash('sha256', $rawPublicKey);
    }

    public function payload(array $signature, array $files): string
    {
        $payload = [
            'version' => $signature['version'] ?? 1,
            'algorithm' => $signature['algorithm'] ?? self::ALGORITHM,
            'keyId' => $signature['keyId'] ?? '',
            'signedAt' => $signature['signedAt'] ?? '',
            'manifestHash' => $signature['manifestHash'] ?? '',
            'files' => $files,
        ];

        return $this->canonicalJson($payload);
    }

    public function canonicalJson(mixed $value): string
    {
        $normalized = $this->canonicalize($value);
        $encoded = json_encode($normalized, JSON_UNESCAPED_SLASHES | JSON_UNESCAPED_UNICODE);
        if ($encoded === false) {
            throw new RuntimeException('Could not encode the signature payload.');
        }

        return $encoded;
    }

    private function canonicalize(mixed $value): mixed
    {
        if (!is_array($value)) {
            return $value;
        }
        if (array_is_list($value)) {
            return array_map(fn ($item) => $this->canonicalize($item), $value);
        }
        ksort($value);
        foreach ($value as $key => $item) {
            $value[$key] = $this->canonicalize($item);
        }

        return $value;
    }

    private function collectHashes(string $root): array
    {
        $hashes = [];
        $iterator = new RecursiveIteratorIterator(
            new RecursiveDirectoryIterator($root, FilesystemIterator::SKIP_DOTS)
        );
        foreach ($iterator as $file) {
            if (!$file->isFile() || $file->isLink()) {
                continue;
            }
            $relative = substr($file->getPathname(), strlen($root) + 1);
            $relative = str_replace('\\', '/', $relative);
            if ($relative === self::FILE || preg_match('#^(\.git|node_modules)/#', $relative) === 1 || $relative === '.DS_Store') {
                continue;
            }
            $hashes[$relative] = hash_file('sha256', $file->getPathname());
        }
        ksort($hashes);

        return $hashes;
    }

    private function normalizeHash(mixed $hash): ?string
    {
        if (!is_string($hash)) {
            return null;
        }
        $hash = strtolower(trim($hash));
        if (str_starts_with($hash, 'sha256:')) {
            $hash = substr($hash, 7);
        }

        return preg_match('/^[a-f0-9]{64}$/', $hash) === 1 ? $hash : null;
    }

    private function lookupTrustedKey(string $keyId, array $trustedKeys): ?string
    {
        $value = $trustedKeys[$keyId] ?? null;
        if (!is_string($value)) {
            return null;
        }
        $value = trim($value);
        if (str_contains($value, 'BEGIN PUBLIC KEY')) {
            $resource = openssl_pkey_get_public($value);
            if ($resource === false) {
                return null;
            }
            $details = openssl_pkey_get_details($resource);
            $der = $details['key'] ?? '';
            $der = preg_replace('/-----[^-]+-----|\s+/', '', (string) $der);
            $binary = base64_decode((string) $der, true);
        } else {
            $binary = base64_decode($value, true);
        }
        if ($binary === false) {
            return null;
        }
        if (strlen($binary) === 32) {
            return $binary;
        }
        if (strlen($binary) === 44 && str_starts_with(bin2hex($binary), '302a300506032b6570032100')) {
            return substr($binary, -32);
        }

        return null;
    }

    private function result(string $status, bool $signed, array $signature, array $errors = [], array $warnings = []): array
    {
        return [
            'status' => $status,
            'signed' => $signed,
            'keyId' => isset($signature['keyId']) && is_string($signature['keyId']) ? $signature['keyId'] : null,
            'signedAt' => isset($signature['signedAt']) && is_string($signature['signedAt']) ? $signature['signedAt'] : null,
            'errors' => array_values(array_unique($errors)),
            'warnings' => array_values(array_unique($warnings)),
        ];
    }
}
