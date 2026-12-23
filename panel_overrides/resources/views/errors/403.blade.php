<!DOCTYPE html>
<html lang="{{ str_replace('_', '-', app()->getLocale()) }}">
<head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>403 - Forbidden</title>
    <style>
        body { margin: 0; background: #101014; color: #e4e4e7; font-family: system-ui, -apple-system, sans-serif; }
        main { min-height: 100vh; display: flex; flex-direction: column; align-items: center; justify-content: center; padding: 24px; text-align: center; }
        .code { font-size: 72px; font-weight: 700; color: #71717a; }
        h1 { margin: 8px 0 12px; font-size: 24px; }
        p { margin: 0 0 20px; color: #a1a1aa; max-width: 480px; }
        .actions { display: flex; gap: 12px; flex-wrap: wrap; justify-content: center; }
        a { color: #e4e4e7; text-decoration: none; border: 1px solid #3f3f46; border-radius: 6px; padding: 8px 16px; }
        a:hover { background: #27272a; }
    </style>
</head>
<body>
    <main>
        <div class="code">403</div>
        <h1>Forbidden</h1>
        <p>You do not have permission to access this page. If you need this access, contact a panel owner or administrator.</p>
        <div class="actions">
            <a href="/">Back to dashboard</a>
            <a href="/admin">Admin home</a>
        </div>
    </main>
</body>
</html>
