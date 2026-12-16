<?php

namespace Pterodactyl\Http\Controllers\Api\Client\Servers;

final class UploadStage
{
    public function __construct(private string $root, private int $quota = 2147483648) {}

    public function process(string $owner, string $server, string $id, string $path, int $size,
        string $action, int $offset, string $body, callable $send): int
    {
        if ($size < 0 || $size > 1073741824 || strlen($body) > 4194304) {
            throw new \DomainException('Upload size exceeds the limit.', 413);
        }
        if (!str_starts_with($path, '/') || strlen($path) > 4096 || preg_match('/[\x00-\x1f\x7f"\\\\]/', $path)) {
            throw new \DomainException('Invalid upload path.', 422);
        }
        foreach (explode('/', substr($path, 1)) as $segment) {
            if (trim($segment) !== $segment || strlen($segment) > 255 || in_array(strtolower($segment), ['', '.', '..', '.dann_quarantine'], true)) {
                throw new \DomainException('Invalid upload path segment.', 422);
            }
        }
        if (!is_dir($this->root) && !@mkdir($this->root, 0700, true) && !is_dir($this->root)) {
            throw new \RuntimeException('Cannot create upload staging directory.');
        }
        if (!in_array($action, ['chunk', 'finish', 'status', 'cancel'], true) || ($action === 'chunk' && $body === '')) {
            throw new \DomainException('Invalid upload operation.', 422);
        }
        // Serialize accounting and writes. Release before contacting Wings.
        $lock = fopen($this->root.'/quota.lock', 'c');
        if (!$lock || !flock($lock, LOCK_EX)) throw new \RuntimeException('Upload lock unavailable.');
        clearstatcache();
        $used = $count = 0;
        foreach (glob($this->root.'/*.{part,done}', GLOB_BRACE) as $file) {
            if (filemtime($file) < time() - 86400 && unlink($file)) continue;
            $used += filesize($file);
            ++$count;
        }
        $key = hash('sha256', serialize([$owner, $server, $id, $path, $size]));
        $part = $this->root.'/'.$key.'.part';
        $done = $this->root.'/'.$key.'.done';
        if (is_file($done)) return -1;
        if ($action === 'status') return is_file($part) ? filesize($part) : 0;
        if (!is_file($part) && $count >= 4096 && $action !== 'cancel') {
            throw new \DomainException('Too many staged uploads.', 507);
        }
        if ($action === 'cancel' && !is_file($part)) return 0;
        $stream = fopen($part, 'a+b');
        if (!$stream || !flock($stream, LOCK_EX | LOCK_NB)) {
            throw new \DomainException('Upload busy.', 409);
        }
        if ($action === 'cancel') {
            if (is_file($part)) unlink($part);
            return 0;
        }
        $length = fstat($stream)['size'];
        if ($action === 'finish' && $length !== $size) {
            throw new \DomainException('Incomplete upload.', 409);
        }
        try {
            if ($action === 'chunk') {
                if ($offset < $length && fseek($stream, $offset) === 0 && fread($stream, strlen($body)) === $body) {
                    return $length;
                }
                if ($offset !== $length || $offset + strlen($body) > $size) {
                    throw new \DomainException('Invalid chunk offset.', 409);
                }
                if ($used + strlen($body) > $this->quota || disk_free_space($this->root) < 134217728 + strlen($body)) {
                    throw new \DomainException('Insufficient upload space.', 507);
                }
                if (fwrite($stream, $body) !== strlen($body) || !fflush($stream)) {
                    ftruncate($stream, $length);
                    throw new \DomainException('Chunk write failed.', 507);
                }
                return $length + strlen($body);
            }
            // A fixed set of locks also serializes different uploads to one destination.
            $bucket = substr(hash('sha256', $server.$path), 0, 2);
            $target = fopen($this->root.'/'.$bucket.'.lock', 'c');
            if (!$target || !flock($target, LOCK_EX | LOCK_NB)) throw new \DomainException('Destination busy.', 409);
            touch($part);
            flock($lock, LOCK_UN);
            // Guzzle owns its stream. Keep the locked handle open until the receipt is written.
            $send(fopen($part, 'rb'));
            flock($lock, LOCK_EX);
            touch($done);
            unlink($part);
            return -1;
        } finally {
            if (is_resource($stream)) fclose($stream);
        }
    }
}
