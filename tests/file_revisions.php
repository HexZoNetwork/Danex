<?php
require __DIR__.'/../panel_overrides/app/Http/Controllers/Api/Client/Servers/FileRevisions.php';
use Pterodactyl\Http\Controllers\Api\Client\Servers\FileRevisions;

assert(FileRevisions::matches(hash('sha256', 'abc'), 'abc'));
assert(!FileRevisions::matches(hash('sha256', 'abc'), 'abcd'));
assert(!FileRevisions::matches('new', ''));
assert(!FileRevisions::matches(hash('sha256', ''), 'x'));
echo "revision checks passed\n";
