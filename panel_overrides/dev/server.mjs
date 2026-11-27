import { createServer } from 'node:http';
import { createReadStream, existsSync, readFileSync, statSync, watch } from 'node:fs';
import { extname, join, normalize, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const here = fileURLToPath(new URL('.', import.meta.url));
const devRoot = resolve(here);
const panelRoot = resolve(here, '..');
const fontFile = resolve(panelRoot, 'public/assets/b33a81b76947ac354369.woff2');
const port = Number(process.env.PORT || 5177);
const host = process.env.HOST || '127.0.0.1';

const files = ['index.html', 'styles.css', 'app.js'];
const missing = files.filter((file) => !existsSync(join(devRoot, file)));

if (process.argv.includes('--check')) {
    if (missing.length) {
        console.error(`missing preview files: ${missing.join(', ')}`);
        process.exit(1);
    }
    console.log(`preview ok: ${devRoot}`);
    process.exit(0);
}

if (missing.length) {
    console.error(`missing preview files: ${missing.join(', ')}`);
    process.exit(1);
}

const types = {
    '.html': 'text/html; charset=utf-8',
    '.css': 'text/css; charset=utf-8',
    '.js': 'text/javascript; charset=utf-8',
    '.json': 'application/json; charset=utf-8',
    '.svg': 'image/svg+xml',
    '.woff2': 'font/woff2',
    '.png': 'image/png',
    '.ico': 'image/x-icon',
};

const clients = new Set();

const liveReload = `
<script>
(() => {
    if (!('EventSource' in window)) return;
    const events = new EventSource('/__dev/events');
    events.addEventListener('reload', () => window.location.reload());
})();
</script>`;

const server = createServer((request, response) => {
    const url = new URL(request.url || '/', `http://${request.headers.host || 'localhost'}`);

    if (url.pathname === '/__dev/events') {
        response.writeHead(200, {
            'Content-Type': 'text/event-stream',
            'Cache-Control': 'no-cache',
            Connection: 'keep-alive',
        });
        response.write('retry: 1000\n\n');
        clients.add(response);
        request.on('close', () => clients.delete(response));
        return;
    }

    if (url.pathname === '/fonts/plex.woff2' && existsSync(fontFile)) {
        response.writeHead(200, {
            'Content-Type': 'font/woff2',
            'Cache-Control': 'public, max-age=3600',
        });
        createReadStream(fontFile).pipe(response);
        return;
    }

    let filePath = join(devRoot, normalize(decodeURIComponent(url.pathname)).replace(/^(\.\.[/\\])+/, ''));

    if (url.pathname === '/' || url.pathname === '') {
        filePath = join(devRoot, 'index.html');
    } else if (!statSync(filePath, { throwIfNoEntry: false })?.isFile()) {
        filePath = join(devRoot, 'index.html');
    }

    if (!resolve(filePath).startsWith(devRoot)) {
        response.writeHead(403, { 'Content-Type': 'text/plain; charset=utf-8' });
        response.end('Forbidden');
        return;
    }

    const extension = extname(filePath);
    const contentType = types[extension] || 'application/octet-stream';

    if (extension === '.html') {
        const html = readFileSync(filePath, 'utf8').replace('</body>', `${liveReload}</body>`);
        response.writeHead(200, {
            'Content-Type': contentType,
            'Cache-Control': 'no-store',
        });
        response.end(html);
        return;
    }

    response.writeHead(200, {
        'Content-Type': contentType,
        'Cache-Control': extension === '.woff2' ? 'public, max-age=3600' : 'no-store',
    });
    createReadStream(filePath).pipe(response);
});

let timer = null;
watch(devRoot, { persistent: true }, () => {
    if (timer) clearTimeout(timer);
    timer = setTimeout(() => {
        for (const client of clients) client.write('event: reload\ndata: changed\n\n');
    }, 120);
});

server.listen(port, host, () => {
    console.log(`DANEX panel preview  http://${host}:${port}`);
    console.log('No dependencies. Edit panel_overrides/dev/ and the page reloads.');
});
