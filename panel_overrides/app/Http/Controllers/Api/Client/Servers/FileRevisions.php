<?php

namespace Pterodactyl\Http\Controllers\Api\Client\Servers;

use Illuminate\Support\Carbon;
use Illuminate\Support\Facades\Crypt;
use Illuminate\Support\Facades\DB;

final class FileRevisions
{
    private const TTL = 604800;
    private const MAX_PER_PATH = 10;
    private const MAX_PER_USER = 100;
    private const MAX_BYTES = 8388608;

    public static function matches(string $expected, string $content): bool
    {
        return hash_equals($expected, hash('sha256', $content));
    }

    public static function read(int $serverId, int $userId, string $path): array
    {
        $rows = DB::table('file_revisions')
            ->where('server_id', $serverId)
            ->where('user_id', $userId)
            ->where('path_hash', hash('sha256', $path))
            ->where('created_at', '>', Carbon::now()->subSeconds(self::TTL))
            ->orderByDesc('created_at')
            ->orderByDesc('id')
            ->limit(self::MAX_PER_PATH)
            ->get(['content', 'created_at']);

        return $rows->map(fn ($row) => [
            'time' => Carbon::parse($row->created_at)->getTimestamp(),
            'content' => Crypt::decryptString($row->content),
        ])->all();
    }

    public static function snapshot(int $serverId, int $userId, string $path, string $content, string $source = 'editor'): void
    {
        abort_if(strlen($content) > self::MAX_BYTES, 413, 'File exceeds editor history capacity.');
        $source = in_array($source, ['editor', 'ai', 'restore'], true) ? $source : 'editor';
        $hash = hash('sha256', $path);
        $latest = DB::table('file_revisions')
            ->where('server_id', $serverId)
            ->where('user_id', $userId)
            ->where('path_hash', $hash)
            ->orderByDesc('id')
            ->value('content');

        if ($latest !== null && Crypt::decryptString($latest) === $content) {
            return;
        }

        DB::table('file_revisions')->insert([
            'server_id' => $serverId,
            'user_id' => $userId,
            'path_hash' => $hash,
            'path' => $path,
            'source' => $source,
            'content' => Crypt::encryptString($content),
            'created_at' => Carbon::now(),
        ]);

        self::prune($serverId, $userId, $hash);
    }

    public static function listForServer(int $serverId, int $perPage, int $page): array
    {
        $paginator = DB::table('file_revisions')
            ->leftJoin('users', 'users.id', '=', 'file_revisions.user_id')
            ->where('file_revisions.server_id', $serverId)
            ->where('file_revisions.created_at', '>', Carbon::now()->subSeconds(self::TTL))
            ->orderByDesc('file_revisions.created_at')
            ->orderByDesc('file_revisions.id')
            ->select([
                'file_revisions.id',
                'file_revisions.path',
                'file_revisions.source',
                'file_revisions.user_id',
                'file_revisions.created_at',
                'users.username',
                'users.email',
            ])
            ->paginate($perPage, ['*'], 'page', max(1, $page));

        $items = collect($paginator->items())->map(fn ($row) => [
            'id' => (int) $row->id,
            'path' => $row->path,
            'source' => in_array($row->source, ['editor', 'ai', 'restore'], true) ? $row->source : 'editor',
            'userId' => (int) $row->user_id,
            'username' => $row->username ?: 'Deleted user',
            'email' => $row->email,
            'timestamp' => Carbon::parse($row->created_at)->getTimestamp(),
        ])->all();

        return [
            'items' => $items,
            'pagination' => [
                'total' => $paginator->total(),
                'count' => $paginator->count(),
                'perPage' => $paginator->perPage(),
                'currentPage' => $paginator->currentPage(),
                'totalPages' => $paginator->lastPage(),
            ],
        ];
    }

    public static function findForServer(int $serverId, int $id): ?object
    {
        $row = DB::table('file_revisions')
            ->where('server_id', $serverId)
            ->where('id', $id)
            ->where('created_at', '>', Carbon::now()->subSeconds(self::TTL))
            ->first(['id', 'path', 'content', 'source', 'created_at']);

        if (!$row) {
            return null;
        }

        try {
            $row->content = Crypt::decryptString($row->content);
        } catch (\Throwable) {
            return null;
        }

        return $row;
    }

    private static function prune(int $serverId, int $userId, string $hash): void
    {
        $scope = fn () => DB::table('file_revisions')
            ->where('server_id', $serverId)
            ->where('user_id', $userId);

        $scope()->where('created_at', '<=', Carbon::now()->subSeconds(self::TTL))->delete();

        $keep = $scope()->orderByDesc('id')->limit(self::MAX_PER_USER)->pluck('id');
        if ($keep->isNotEmpty()) {
            $scope()->whereNotIn('id', $keep)->delete();
        }

        $perPath = $scope()->where('path_hash', $hash)->orderByDesc('id')->offset(self::MAX_PER_PATH)->limit(1000)->pluck('id');
        if ($perPath->isNotEmpty()) {
            DB::table('file_revisions')->whereIn('id', $perPath)->delete();
        }
    }
}
