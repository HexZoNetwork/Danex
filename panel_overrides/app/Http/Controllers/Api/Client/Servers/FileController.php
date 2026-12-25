<?php

namespace Pterodactyl\Http\Controllers\Api\Client\Servers;

use Carbon\CarbonImmutable;
use Illuminate\Http\Response;
use Pterodactyl\Models\Server;
use Pterodactyl\Models\Permission;
use Illuminate\Support\Facades\Cache;
use Illuminate\Http\JsonResponse;
use Illuminate\Support\Facades\Log;
use Pterodactyl\Facades\Activity;
use Pterodactyl\Enum\JwtScope;
use Pterodactyl\Exceptions\Http\HttpForbiddenException;
use Pterodactyl\Exceptions\Http\Connection\DaemonConnectionException;
use Pterodactyl\Services\Nodes\NodeJWTService;
use Pterodactyl\Repositories\Wings\DaemonFileRepository;
use Pterodactyl\Transformers\Api\Client\FileObjectTransformer;
use Pterodactyl\Http\Controllers\Api\Client\ClientApiController;
use Pterodactyl\Http\Requests\Api\Client\ClientApiRequest;
use Pterodactyl\Http\Requests\Api\Client\Servers\Files\CopyFileRequest;
use Pterodactyl\Http\Requests\Api\Client\Servers\Files\PullFileRequest;
use Pterodactyl\Http\Requests\Api\Client\Servers\Files\ListFilesRequest;
use Pterodactyl\Http\Requests\Api\Client\Servers\Files\ChmodFilesRequest;
use Pterodactyl\Http\Requests\Api\Client\Servers\Files\DeleteFileRequest;
use Pterodactyl\Http\Requests\Api\Client\Servers\Files\RenameFileRequest;
use Pterodactyl\Http\Requests\Api\Client\Servers\Files\CreateFolderRequest;
use Pterodactyl\Http\Requests\Api\Client\Servers\Files\CompressFilesRequest;
use Pterodactyl\Http\Requests\Api\Client\Servers\Files\DecompressFilesRequest;
use Pterodactyl\Http\Requests\Api\Client\Servers\Files\GetFileContentsRequest;
use Pterodactyl\Http\Requests\Api\Client\Servers\Files\WriteFileContentRequest;

class FileController extends ClientApiController
{
    private const QUARANTINE_SEGMENT = '.dann_quarantine';
    private const CONTAINER_HOME = '/home/container';
    private const INSTALLER_ALIAS_PREFIX = '/var/lib/pterodactyl/volumes/';

    public function __construct(
        private NodeJWTService $jwtService,
        private DaemonFileRepository $fileRepository,
    ) {
        parent::__construct();
    }

    private function normalizePath(?string $path): string
    {
        $normalized = rawurldecode((string) ($path ?? ''));
        if (preg_match('/[\x00-\x1F\x7F]/', $normalized) === 1) {
            throw new HttpForbiddenException('Invalid path characters.');
        }
        $normalized = trim(str_replace('\\', '/', $normalized));
        if ($normalized === '') {
            return '/';
        }

        $normalized = preg_replace('#/+#', '/', $normalized) ?? $normalized;
        if (!str_starts_with($normalized, '/')) {
            $normalized = '/' . $normalized;
        }

        $segments = explode('/', $normalized);
        $resolved = [];
        foreach ($segments as $segment) {
            $segment = trim($segment);
            if ($segment === '' || $segment === '.') {
                continue;
            }
            if ($segment === '..') {
                if ($resolved !== []) {
                    array_pop($resolved);
                }
                continue;
            }
            $resolved[] = $segment;
        }

        $rebuilt = '/' . implode('/', $resolved);

        return $rebuilt === '' ? '/' : $rebuilt;
    }

    private function toDaemonPath(?string $path): string
    {
        $normalized = $this->normalizePath($path);
        if ($this->isInstallerVolumeAliasPath($normalized)) {
            $normalized = $this->stripInstallerVolumeAlias($normalized);
        }
        if ($normalized === self::CONTAINER_HOME) {
            return '/';
        }
        if (str_starts_with($normalized, self::CONTAINER_HOME . '/')) {
            $stripped = substr($normalized, strlen(self::CONTAINER_HOME));
            return $stripped === '' ? '/' : $stripped;
        }

        return $normalized;
    }

    private function isInstallerVolumeAliasPath(string $normalized): bool
    {
        return str_starts_with($normalized, self::INSTALLER_ALIAS_PREFIX);
    }

    private function stripInstallerVolumeAlias(string $normalized): string
    {
        $suffix = substr($normalized, strlen(self::INSTALLER_ALIAS_PREFIX));
        if (!is_string($suffix) || $suffix === '') {
            return '/';
        }

        $parts = explode('/', ltrim($suffix, '/'));
        if ($parts === []) {
            return '/';
        }

        // First segment is volume identifier; remainder is actual file path.
        array_shift($parts);
        if ($parts === []) {
            return '/';
        }

        return '/' . implode('/', $parts);
    }

    private function isHostRestrictedPath(string $normalized): bool
    {
        return preg_match('#^/(?:var/lib/pterodactyl|etc|proc|sys|root|dev)(?:/|$)#i', $normalized) === 1;
    }

    private function joinPath(?string $root, ?string $child = null): string
    {
        $base = $this->normalizePath($root);
        $leaf = trim(str_replace('\\', '/', $child ?? ''));
        if ($leaf === '') {
            return $base;
        }

        if (str_starts_with($leaf, '/')) {
            return $this->normalizePath($leaf);
        }

        return $this->normalizePath(($base === '/' ? '' : $base) . '/' . $leaf);
    }

    private function touchesQuarantine(?string $path): bool
    {
        return preg_match('#(^|/)' . preg_quote(self::QUARANTINE_SEGMENT, '#') . '($|/)#', $this->normalizePath($path)) === 1;
    }

    private function assertAllowedPath(?string $path): void
    {
        $normalized = $this->normalizePath($path);
        if ($this->isHostRestrictedPath($normalized) && !$this->isInstallerVolumeAliasPath($normalized)) {
            throw new HttpForbiddenException('Akses dibatasi hanya di /home/container.');
        }
        if ($this->touchesQuarantine($normalized)) {
            throw new HttpForbiddenException('Protected quarantine files cannot be managed from the panel.');
        }
    }

    private function assertAllowedFiles(?string $root, array $files): void
    {
        $this->assertAllowedPath($root);

        foreach ($files as $file) {
            if (is_string($file)) {
                $this->assertAllowedPath($this->joinPath($root, $file));
                continue;
            }

            if (!is_array($file)) {
                continue;
            }

            foreach (['from', 'to', 'name', 'file', 'path'] as $key) {
                if (array_key_exists($key, $file) && is_string($file[$key])) {
                    $candidate = in_array($key, ['from', 'name', 'file'], true)
                        ? $this->joinPath($root, $file[$key])
                        : $file[$key];
                    $this->assertAllowedPath($candidate);
                }
            }
        }
    }

    /**
     * Wings rejects rename payloads that contain traversal segments, even when
     * the panel-normalized target remains inside /home/container. Send a clean
     * root-relative payload so moving from a child directory to ../ works
     * without weakening Laravel-side path checks.
     */
    private function normalizeRenameFilesForDaemon(?string $root, array $files): array
    {
        $normalized = [];

        foreach ($files as $file) {
            if (!is_array($file)) {
                continue;
            }

            $from = $this->toDaemonPath($this->joinPath($root, (string) ($file['from'] ?? '')));
            $toInput = (string) ($file['to'] ?? '');
            $to = str_starts_with(str_replace('\\', '/', $toInput), '/')
                ? $this->toDaemonPath($toInput)
                : $this->toDaemonPath($this->joinPath($root, $toInput));

            $normalized[] = [
                'from' => ltrim($from, '/'),
                'to' => ltrim($to, '/'),
            ];
        }

        return $normalized;
    }

    public function directory(ListFilesRequest $request, Server $server): array
    {
        $this->assertAllowedPath($request->get('directory') ?? '/');
        $directory = $this->toDaemonPath($request->get('directory') ?? '/');

        $contents = $this->fileRepository
            ->setServer($server)
            ->getDirectory($directory);

        return $this->fractal->collection($contents)
            ->transformWith($this->getTransformer(FileObjectTransformer::class))
            ->toArray();
    }

    public function contents(GetFileContentsRequest $request, Server $server): Response
    {
        $this->assertAllowedPath($request->get('file'));
        $file = $this->toDaemonPath($request->get('file'));

        $response = $this->fileRepository->setServer($server)->getContent(
            $file,
            config('pterodactyl.files.max_edit_size')
        );

        Activity::event('server:file.read')->property('file', $file)->log();

        return new Response($response, Response::HTTP_OK, ['Content-Type' => 'text/plain']);
    }

    public function download(GetFileContentsRequest $request, Server $server): array
    {
        $this->assertAllowedPath($request->get('file'));
        $file = $this->toDaemonPath($request->get('file'));

        $token = $this->jwtService
            ->setExpiresAt(CarbonImmutable::now()->addMinutes(15))
            ->setScopes(JwtScope::FileDownload)
            ->setUser($request->user())
            ->setClaims([
                'file_path' => rawurldecode($file),
                'server_uuid' => $server->uuid,
            ])
            ->handle($server->node, $request->user()->id . $server->uuid);

        Activity::event('server:file.download')->property('file', $file)->log();

        return [
            'object' => 'signed_url',
            'attributes' => [
                'url' => sprintf(
                    '%s/download/file?token=%s',
                    $server->node->getConnectionAddress(),
                    $token->toString()
                ),
            ],
        ];
    }

    public function history(GetFileContentsRequest $request, Server $server): JsonResponse
    {
        $this->assertAllowedPath($request->get('file'));
        $file = $this->toDaemonPath($request->get('file'));
        return new JsonResponse(
            FileRevisions::read($server->id, (int) $request->user()->id, $file),
            200,
            ['Cache-Control' => 'private, no-store']
        );
    }

    public function edits(ClientApiRequest $request, Server $server): JsonResponse
    {
        $this->authorize(Permission::ACTION_ACTIVITY_READ, $server);
        $this->authorize(Permission::ACTION_FILE_READ, $server);

        $page = max(1, (int) $request->query('page', 1));
        $perPage = min(100, max(1, (int) $request->query('per_page', 25)));

        return new JsonResponse(
            FileRevisions::listForServer($server->id, $perPage, $page),
            200,
            ['Cache-Control' => 'private, no-store']
        );
    }

    public function editDiff(ClientApiRequest $request, Server $server, int $revision): JsonResponse
    {
        $this->authorize(Permission::ACTION_ACTIVITY_READ, $server);
        $this->authorize(Permission::ACTION_FILE_READ, $server);
        $this->authorize(Permission::ACTION_FILE_READ_CONTENT, $server);

        $row = FileRevisions::findForServer($server->id, $revision);
        abort_if($row === null, 404, 'That saved edit is no longer available.');

        $file = $this->toDaemonPath($row->path);
        $this->assertAllowedPath($file);

        $repo = $this->fileRepository->setServer($server);
        try {
            $current = $repo->getContent($file, config('pterodactyl.files.max_edit_size'));
        } catch (DaemonConnectionException $exception) {
            if ($exception->getStatusCode() !== 404) {
                throw $exception;
            }
            $current = null;
        }

        return new JsonResponse([
            'path' => $row->path,
            'content' => $row->content,
            'current' => $current,
        ], 200, ['Cache-Control' => 'private, no-store']);
    }

    public function restoreEdit(ClientApiRequest $request, Server $server, int $revision): JsonResponse
    {
        $this->authorize(Permission::ACTION_FILE_UPDATE, $server);
        $this->authorize(Permission::ACTION_FILE_READ_CONTENT, $server);

        $row = FileRevisions::findForServer($server->id, $revision);
        abort_if($row === null, 404, 'That saved edit is no longer available.');

        $file = $this->toDaemonPath($row->path);
        $this->assertAllowedPath($file);

        $repo = $this->fileRepository->setServer($server);
        $changed = false;
        Cache::lock('editor-write:'.$server->uuid, 60)->block(5, function () use ($request, $row, $file, $repo, $server, &$changed) {
            try {
                $current = $repo->getContent($file, config('pterodactyl.files.max_edit_size'));
            } catch (DaemonConnectionException $exception) {
                if ($exception->getStatusCode() !== 404) {
                    throw $exception;
                }
                $current = null;
            }

            if ($current === $row->content) {
                return;
            }

            if ($current !== null) {
                FileRevisions::snapshot(
                    $server->id,
                    (int) $request->user()->id,
                    $file,
                    $current,
                    'restore'
                );
            }

            $repo->putContent($file, $row->content);
            $changed = true;
        });

        if ($changed) {
            Activity::event('server:file.restore')->property('file', $file)->log();
        }

        return new JsonResponse(['path' => $file, 'unchanged' => !$changed], 200);
    }

    public function write(WriteFileContentRequest $request, Server $server): JsonResponse
    {
        $this->assertAllowedPath($request->get('file'));
        $file = $this->toDaemonPath($request->get('file'));

        $expected = $request->header('X-Editor-Base');
        $source = $request->header('X-Editor-Source', 'editor');
        $source = in_array($source, ['editor', 'ai'], true) ? $source : 'editor';
        $repo = $this->fileRepository->setServer($server);
        Cache::lock('editor-write:'.$server->uuid, 60)->block(5, function () use ($request, $expected, $source, $file, $repo, $server) {
            if ($expected === 'new') {
                abort_unless($request->user()->can(Permission::ACTION_FILE_CREATE, $server), 403);
                $names = array_column($repo->getDirectory(dirname($file)), 'name');
                abort_if(in_array(basename($file), $names, true), 409, 'File already exists. Choose another name.');
            } elseif ($expected !== null) {
                abort_unless($request->user()->can(Permission::ACTION_FILE_READ_CONTENT, $server), 403);
                $current = $repo->getContent($file, config('pterodactyl.files.max_edit_size'));
                if (!FileRevisions::matches($expected, $current)) {
                    return false;
                }
                if ($current !== $request->getContent()) {
                    FileRevisions::snapshot($server->id, (int) $request->user()->id, $file, $current, $source);
                }
            }
            $repo->putContent($file, $request->getContent());

            return true;
        }) || abort(409, 'File changed on the server. Review the changes before saving.');

        Activity::event('server:file.write')->property('file', $file)->log();

        return new JsonResponse([], Response::HTTP_NO_CONTENT);
    }

    public function create(CreateFolderRequest $request, Server $server): JsonResponse
    {
        $this->assertAllowedPath($request->input('root', '/'));
        $this->assertAllowedPath($this->joinPath($request->input('root', '/'), $request->input('name')));
        $root = $this->toDaemonPath($request->input('root', '/'));

        $this->fileRepository
            ->setServer($server)
            ->createDirectory($request->input('name'), $root);

        Activity::event('server:file.create-directory')
            ->property('name', $request->input('name'))
            ->property('directory', $root)
            ->log();

        return new JsonResponse([], Response::HTTP_NO_CONTENT);
    }

    public function rename(RenameFileRequest $request, Server $server): JsonResponse
    {
        $this->assertAllowedFiles($request->input('root'), $request->input('files'));
        $root = '/';
        $files = $this->normalizeRenameFilesForDaemon($request->input('root'), $request->input('files'));

        try {
            $this->fileRepository
                ->setServer($server)
                ->renameFiles($root, $files);
        } catch (DaemonConnectionException $exception) {
            $previous = $exception->getPrevious();
            $response = method_exists($previous, 'getResponse') ? $previous->getResponse() : null;

            Log::warning('PteroProtect file rename rejected by daemon', [
                'server_uuid' => $server->uuid,
                'user_id' => $request->user()?->id,
                'input_root' => $request->input('root'),
                'daemon_root' => $root,
                'files' => $files,
                'status' => $exception->getStatusCode(),
                'request_id' => method_exists($exception, 'getRequestId') ? $exception->getRequestId() : null,
                'daemon_body' => $response ? substr($response->getBody()->__toString(), 0, 500) : null,
            ]);

            throw $exception;
        }

        Activity::event('server:file.rename')
            ->property('directory', $root)
            ->property('files', $files)
            ->log();

        return new JsonResponse([], Response::HTTP_NO_CONTENT);
    }

    public function copy(CopyFileRequest $request, Server $server): JsonResponse
    {
        $this->assertAllowedPath($request->input('location'));
        $location = $this->toDaemonPath($request->input('location'));

        $this->fileRepository
            ->setServer($server)
            ->copyFile($location);

        Activity::event('server:file.copy')->property('file', $location)->log();

        return new JsonResponse([], Response::HTTP_NO_CONTENT);
    }

    public function compress(CompressFilesRequest $request, Server $server): array
    {
        $this->assertAllowedFiles($request->input('root'), $request->input('files'));
        $root = $this->toDaemonPath($request->input('root'));

        $file = $this->fileRepository->setServer($server)->compressFiles(
            $root,
            $request->input('files')
        );

        Activity::event('server:file.compress')
            ->property('directory', $root)
            ->property('files', $request->input('files'))
            ->log();

        return $this->fractal->item($file)
            ->transformWith($this->getTransformer(FileObjectTransformer::class))
            ->toArray();
    }

    public function decompress(DecompressFilesRequest $request, Server $server): JsonResponse
    {
        set_time_limit(300);
        $this->assertAllowedPath($this->joinPath($request->input('root'), $request->input('file')));
        $root = $this->toDaemonPath($request->input('root'));
        $filePath = ltrim($this->toDaemonPath($request->input('file')), '/');

        $this->fileRepository->setServer($server)->decompressFile(
            $root,
            $filePath
        );

        Activity::event('server:file.decompress')
            ->property('directory', $root)
            ->property('files', $filePath)
            ->log();

        return new JsonResponse([], JsonResponse::HTTP_NO_CONTENT);
    }

    public function delete(DeleteFileRequest $request, Server $server): JsonResponse
    {
        $this->assertAllowedFiles($request->input('root'), $request->input('files'));
        $root = $this->toDaemonPath($request->input('root'));

        $this->fileRepository->setServer($server)->deleteFiles(
            $root,
            $request->input('files')
        );

        Activity::event('server:file.delete')
            ->property('directory', $root)
            ->property('files', $request->input('files'))
            ->log();

        return new JsonResponse([], Response::HTTP_NO_CONTENT);
    }

    public function chmod(ChmodFilesRequest $request, Server $server): JsonResponse
    {
        $this->assertAllowedFiles($request->input('root'), $request->input('files'));
        $root = $this->toDaemonPath($request->input('root'));

        $this->fileRepository->setServer($server)->chmodFiles(
            $root,
            $request->input('files')
        );

        return new JsonResponse([], Response::HTTP_NO_CONTENT);
    }

    public function pull(PullFileRequest $request, Server $server): JsonResponse
    {
        $this->assertAllowedPath($request->input('directory'));
        $this->assertAllowedPath($this->joinPath($request->input('directory'), $request->input('filename')));
        $this->assertAllowedPullUrl((string) $request->input('url'));
        $directory = $this->toDaemonPath($request->input('directory'));
        $filename = ltrim($this->toDaemonPath($request->input('filename')), '/');

        $this->fileRepository->setServer($server)->pull(
            $request->input('url'),
            $directory,
            array_merge($request->safe(['use_header', 'foreground']), ['filename' => $filename])
        );

        Activity::event('server:file.pull')
            ->property('directory', $directory)
            ->property('url', $request->input('url'))
            ->log();

        return new JsonResponse([], Response::HTTP_NO_CONTENT);
    }

    /**
     * SEC-020: Pterodactyl accepts a user-supplied URL and asks Wings to fetch it.
     * Without a scheme/host check a panel user can make the node reach metadata
     * services, localhost-only daemons, or private networks. Only public HTTP(S)
     * endpoints on standard web ports are allowed here. DNS is resolved and every
     * returned address is checked; Wings performs the actual connection.
     */
    private function assertAllowedPullUrl(string $url): void
    {
        $parts = parse_url(trim($url));
        if (!is_array($parts)) {
            throw new HttpForbiddenException('The pull URL is invalid.');
        }

        $scheme = strtolower((string) ($parts['scheme'] ?? ''));
        if (!in_array($scheme, ['http', 'https'], true)) {
            throw new HttpForbiddenException('Only http and https pull URLs are allowed.');
        }

        if (isset($parts['user']) || isset($parts['pass'])) {
            throw new HttpForbiddenException('Pull URLs with embedded credentials are not allowed.');
        }

        $port = $parts['port'] ?? null;
        if ($port !== null && !in_array((int) $port, [80, 443], true)) {
            throw new HttpForbiddenException('Only standard HTTP and HTTPS ports are allowed for pull URLs.');
        }

        $host = strtolower(trim((string) ($parts['host'] ?? '')));
        if ($host === '' || str_contains($host, 'localhost') || str_ends_with($host, '.local') || str_ends_with($host, '.internal')) {
            throw new HttpForbiddenException('The pull URL host is not allowed.');
        }

        $addresses = [];
        if (filter_var($host, FILTER_VALIDATE_IP)) {
            $addresses[] = $host;
        } else {
            $ipv4 = @gethostbynamel($host);
            if (is_array($ipv4)) {
                $addresses = array_merge($addresses, $ipv4);
            }

            $ipv6 = @dns_get_record($host, DNS_AAAA);
            if (is_array($ipv6)) {
                foreach ($ipv6 as $record) {
                    $address = (string) ($record['ipv6'] ?? '');
                    if ($address !== '') {
                        $addresses[] = $address;
                    }
                }
            }
        }

        if ($addresses === []) {
            throw new HttpForbiddenException('The pull URL host could not be resolved.');
        }

        foreach (array_unique($addresses) as $address) {
            if ($this->isUnsafePullAddress($address)) {
                throw new HttpForbiddenException('The pull URL resolves to a private or reserved address.');
            }
        }
    }

    private function isUnsafePullAddress(string $ip): bool
    {
        if (filter_var($ip, FILTER_VALIDATE_IP, FILTER_FLAG_IPV4)) {
            $long = ip2long($ip);
            if ($long === false) {
                return true;
            }

            foreach ([
                ['0.0.0.0', 8], ['10.0.0.0', 8], ['100.64.0.0', 10], ['127.0.0.0', 8],
                ['169.254.0.0', 16], ['172.16.0.0', 12], ['192.0.0.0', 24], ['192.0.2.0', 24],
                ['192.168.0.0', 16], ['198.18.0.0', 15], ['198.51.100.0', 24], ['203.0.113.0', 24],
                ['224.0.0.0', 4], ['240.0.0.0', 4],
            ] as [$network, $bits]) {
                $mask = (0xFFFFFFFF << (32 - $bits)) & 0xFFFFFFFF;
                if (($long & $mask) === (ip2long($network) & $mask)) {
                    return true;
                }
            }

            return false;
        }

        if (filter_var($ip, FILTER_VALIDATE_IP, FILTER_FLAG_IPV6)) {
            $packed = inet_pton($ip);
            if ($packed === false) {
                return true;
            }

            $lower = strtolower($ip);
            if ($lower === '::' || $lower === '::1') {
                return true;
            }

            $first = ord($packed[0]);
            $second = ord($packed[1]);

            // fc00::/7 (unique local), fe80::/10 (link local), ff00::/8 (multicast).
            if (($first & 0xfe) === 0xfc || ($first === 0xfe && ($second & 0xc0) === 0x80) || $first === 0xff) {
                return true;
            }

            // 2001:db8::/32 documentation range.
            if (str_starts_with($lower, '2001:db8:')) {
                return true;
            }

            // IPv4-mapped ::ffff:0:0/96: validate the embedded IPv4 address.
            if (str_starts_with($lower, '::ffff:') && strlen($packed) === 16) {
                $embedded = inet_ntop(substr($packed, 12, 4));

                return $embedded === false || $this->isUnsafePullAddress($embedded);
            }

            return false;
        }

        return true;
    }
}
