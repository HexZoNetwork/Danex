<?php

namespace Pterodactyl\Services\Nodes\AutoConfigure;

use phpseclib3\Crypt\PublicKeyLoader;
use phpseclib3\Crypt\RSA;
use phpseclib3\Net\SSH2;
use RuntimeException;

class RemoteProvisioner
{
    public function generateEphemeralKeyPair(): array
    {
        $private = RSA::createKey(4096);

        return [
            'private' => $private->toString('PKCS8'),
            'public' => $private->getPublicKey()->toString('OpenSSH'),
        ];
    }

    public function bootstrapWithPassword(string $host, int $port, string $username, string $password, string $publicKey, int $timeout, string $expectedFingerprint): array
    {
        $ssh = new SSH2($host, $port, $timeout);
        $hostKey = $ssh->getServerPublicHostKey();
        if (!is_string($hostKey) || trim($hostKey) === '') {
            throw new RuntimeException('ssh_host_key_unavailable');
        }
        $this->verifyPinnedFingerprint($hostKey, $expectedFingerprint);

        if (!$ssh->login($username, $password)) {
            throw new RuntimeException('ssh_password_login_failed');
        }

        $safeKey = str_replace("'", "'\\''", trim($publicKey));
        if ($safeKey === '') {
            throw new RuntimeException('ssh_public_key_missing');
        }
        $cmd = "set -e; umask 077; mkdir -p ~/.ssh; chmod 700 ~/.ssh; touch ~/.ssh/authorized_keys; chmod 600 ~/.ssh/authorized_keys; grep -qFx -- '$safeKey' ~/.ssh/authorized_keys || printf '%s\\n' '$safeKey' >> ~/.ssh/authorized_keys; grep -qFx -- '$safeKey' ~/.ssh/authorized_keys";
        $ssh->exec($cmd);
        if ((int) $ssh->getExitStatus() !== 0) {
            throw new RuntimeException('ssh_key_install_failed');
        }

        return [
            'host_fingerprint' => $this->fingerprintFromHostKey($hostKey),
        ];
    }

    public function fingerprintFromHostKey(string $hostKey): string
    {
        $parts = preg_split('/\s+/', trim($hostKey));
        if (!is_array($parts) || count($parts) < 1) {
            return '';
        }

        $blobB64 = $parts[1] ?? $parts[0];
        $blob = base64_decode($blobB64, true);
        if (!is_string($blob) || $blob === '') {
            return '';
        }

        return 'SHA256:' . rtrim(base64_encode(hash('sha256', $blob, true)), '=');
    }

    public function verifyPinnedFingerprint(string $actualHostKey, string $expectedFingerprint): void
    {
        $expected = trim($expectedFingerprint);
        if ($expected === '') {
            throw new RuntimeException('host_fingerprint_missing');
        }

        $actual = $this->fingerprintFromHostKey($actualHostKey);
        if ($actual === '') {
            throw new RuntimeException('ssh_host_key_unavailable');
        }

        $expected = preg_replace('/=+$/', '', $expected) ?? $expected;
        if (!hash_equals($expected, $actual)) {
            throw new RuntimeException('host_fingerprint_mismatch');
        }
    }

    public function runWithPrivateKey(string $host, int $port, string $username, string $privateKeyPem, string $script, int $timeout, string $expectedFingerprint): array
    {
        $ssh = new SSH2($host, $port, $timeout);
        $hostKey = $ssh->getServerPublicHostKey();
        if (!is_string($hostKey) || trim($hostKey) === '') {
            throw new RuntimeException('ssh_host_key_unavailable');
        }
        $this->verifyPinnedFingerprint($hostKey, $expectedFingerprint);
        $key = PublicKeyLoader::loadPrivateKey($privateKeyPem);
        if (!$ssh->login($username, $key)) {
            throw new RuntimeException('ssh_key_login_failed');
        }

        $cmd = "bash -s <<'__PTERO_SCRIPT__'\n" . $script . "\n__PTERO_SCRIPT__\n";
        $output = (string) $ssh->exec($cmd);
        $exitCode = $ssh->getExitStatus();

        return [
            'output' => $output,
            'exit_code' => $exitCode,
        ];
    }

    public function revokeEphemeralKey(string $host, int $port, string $username, string $privateKeyPem, string $publicKey, int $timeout, string $expectedFingerprint): void
    {
        $ssh = new SSH2($host, $port, $timeout);
        $hostKey = $ssh->getServerPublicHostKey();
        if (!is_string($hostKey) || trim($hostKey) === '') {
            return;
        }
        $this->verifyPinnedFingerprint($hostKey, $expectedFingerprint);
        $key = PublicKeyLoader::loadPrivateKey($privateKeyPem);
        if (!$ssh->login($username, $key)) {
            return;
        }

        $safeKey = str_replace("'", "'\\''", trim($publicKey));
        if ($safeKey === '') {
            return;
        }
        $cmd = "if [ -f ~/.ssh/authorized_keys ]; then umask 077; grep -vxF -- '$safeKey' ~/.ssh/authorized_keys > ~/.ssh/authorized_keys.tmp || true; if [ -s ~/.ssh/authorized_keys.tmp ]; then mv ~/.ssh/authorized_keys.tmp ~/.ssh/authorized_keys; else rm -f ~/.ssh/authorized_keys.tmp; : > ~/.ssh/authorized_keys; fi; chmod 600 ~/.ssh/authorized_keys; fi";
        $ssh->exec($cmd);
    }
}
