<?php

use Pterodactyl\Models\Server;
use Pterodactyl\Models\User;

$servers = Server::query()->count();
$suspended = Server::query()->where('status', 'suspended')->count();
$users = User::query()->count();

?>
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>Fleet Stats</title>
    <style>
        body { margin: 0; padding: 48px 24px; background: #0a0908; color: #f2eee6; font-family: system-ui, sans-serif; }
        main { max-width: 880px; margin: 0 auto; }
        a { color: #7cd8ff; }
        .grid { display: grid; gap: 16px; grid-template-columns: repeat(auto-fit, minmax(180px, 1fr)); margin: 28px 0; }
        .card { border: 1px solid rgba(242, 238, 230, 0.14); border-radius: 14px; padding: 22px; background: #121110; }
        .value { font-size: 42px; font-weight: 700; margin-top: 8px; }
        .label { color: #b0aaa0; text-transform: uppercase; letter-spacing: 0.08em; font-size: 12px; }
    </style>
</head>
<body>
<main>
    <p><a href="/admin/frags">&larr; Back to Frags</a></p>
    <h1>Fleet Stats</h1>
    <p>Live totals from the panel database.</p>
    <div class="grid">
        <section class="card"><div class="label">Servers</div><div class="value"><?= e((string) $servers) ?></div></section>
        <section class="card"><div class="label">Suspended</div><div class="value"><?= e((string) $suspended) ?></div></section>
        <section class="card"><div class="label">Users</div><div class="value"><?= e((string) $users) ?></div></section>
    </div>
</main>
</body>
</html>
