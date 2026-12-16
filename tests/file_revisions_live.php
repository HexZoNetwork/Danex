<?php
use Illuminate\Support\Facades\DB;
use Pterodactyl\Http\Controllers\Api\Client\Servers\FileRevisions;

$serverId = (int) (DB::table('servers')->value('id') ?? 1);
$userId = (int) (DB::table('users')->value('id') ?? 1);
$path = '/live-revision-check.txt';
DB::table('file_revisions')->where('path', $path)->delete();

FileRevisions::snapshot($serverId, $userId, $path, 'first');
FileRevisions::snapshot($serverId, $userId, $path, 'second');
FileRevisions::snapshot($serverId, $userId, $path, 'second');
$rows = FileRevisions::read($serverId, $userId, $path);
assert(count($rows) === 2);
assert($rows[0]['content'] === 'second');
assert(!str_contains((string) DB::table('file_revisions')->where('path', $path)->value('content'), 'second'));

for ($i = 0; $i < 14; $i++) {
    FileRevisions::snapshot($serverId, $userId, $path, 'edit-'.$i);
}
assert(count(FileRevisions::read($serverId, $userId, $path)) === 10);
assert(count(FileRevisions::read($serverId, $userId, '/other.txt')) === 0);
DB::table('file_revisions')->where('path', $path)->delete();
echo "live revision storage ok\n";
