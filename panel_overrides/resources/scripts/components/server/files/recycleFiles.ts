import http from '@/api/http';

export const folder = '.recycle-bin';
const root = `/${folder}`;
const api = (uuid: string) => `/api/client/servers/${uuid}/files`;
type Item = { name: string; size: number; is_file: boolean; is_symlink?: boolean };
export type Entry = { name: string; path: string; time: number; bytes: number; directory: boolean };

async function list(uuid: string, directory: string): Promise<Item[]> {
    const { data } = await http.get(`${api(uuid)}/list`, { params: { directory } });
    return data.data.map((row: { attributes: Item }) => row.attributes);
}

async function exists(uuid: string) {
    const item = (await list(uuid, '/')).find((item) => item.name === folder);
    if (item && (item.is_file || item.is_symlink)) throw new Error(`${root} must be a regular directory.`);
    return Boolean(item);
}

// Percent escapes and surrounding whitespace are normalized by FileController.
const valid = (part: string) =>
    !!part && part.trim() === part && part !== '.' && part !== '..' && !/[\\/%\x00-\x1f\x7f]/.test(part);
const safe = (path: string) =>
    path.startsWith('/') &&
    path.slice(1).split('/').every(valid) &&
    ![root, '/home/container', '/var/lib/pterodactyl'].some(
        (prefix) => path === prefix || path.startsWith(prefix + '/')
    );

// ASCII-only names survive URL decoding and keep metadata with the file across sessions.
const encode = (path: string) =>
    btoa(String.fromCharCode(...Array.from(new TextEncoder().encode(path))))
        .replace(/\//g, '_')
        .replace(/\+/g, '-')
        .replace(/=+$/, '');

export async function recycleFiles(uuid: string, directory: string, names: string[]) {
    const prefix = directory.replace(/\/+$/, '');
    const files = names.map((name) => {
        const from = `${prefix}/${name}`;
        if (!valid(name) || !safe(from)) throw new Error('This path cannot be recycled safely.');
        const id = Array.from(crypto.getRandomValues(new Uint32Array(3)), (n) => n.toString(16).padStart(8, '0')).join(
            ''
        );
        const stored = `v1-${Date.now()}-${id}-${encode(from)}`;
        if (stored.length > 255) throw new Error('Path too long to recycle. Shorten it first.');
        return { from, to: `${root}/${stored}` };
    });
    if (!(await exists(uuid))) await http.post(`${api(uuid)}/create-folder`, { root: '/', name: folder });
    await http.put(`${api(uuid)}/rename`, { root: '/', files });
}

export async function listBin(uuid: string): Promise<Entry[]> {
    if (!(await exists(uuid))) return [];
    const entries: Entry[] = [];
    for (const item of await list(uuid, root)) {
        const match = /^v1-(\d{13})-[a-f0-9]{24}-([\w-]+)$/.exec(item.name);
        if (!match) continue;
        try {
            const binary = atob(match[2].replace(/_/g, '/').replace(/-/g, '+'));
            const path = new TextDecoder('utf-8', { fatal: true }).decode(
                Uint8Array.from(binary, (c) => c.charCodeAt(0))
            );
            if (safe(path) && encode(path) === match[2]) {
                entries.push({
                    name: item.name,
                    path,
                    time: Number(match[1]),
                    bytes: item.size,
                    directory: !item.is_file,
                });
            }
        } catch {
            // Ignore unrelated or damaged entries, including during cleanup.
        }
    }
    return entries.sort((a, b) => b.time - a.time);
}

export async function restore(uuid: string, entry: Entry) {
    const { path, name } = entry;
    if (!safe(path) || !valid(name)) throw new Error('Invalid recycle bin entry.');
    const index = path.lastIndexOf('/');
    const items = await list(uuid, path.slice(0, index) || '/');
    if (items.some((item) => item.name === path.slice(index + 1))) {
        throw new Error(`${path} already exists. Move or rename it before restoring.`);
    }
    await http.put(`${api(uuid)}/rename`, { root: '/', files: [{ from: `${root}/${name}`, to: path }] });
}

// listBin returns newest first. Keep the newest entries within both limits.
export function cleanup(entries: Entry[], days: number, mib: number, now = Date.now()) {
    let used = 0;
    return entries.filter((entry) => {
        if (days > 0 && now - entry.time >= days * 86400000) return true;
        used += entry.directory ? 0 : entry.bytes;
        return mib > 0 && used > mib * 1048576 && !entry.directory;
    });
}

export async function purge(uuid: string, entries: Entry[]) {
    const files = entries.map((entry) => entry.name);
    if (!files.length || files.some((name) => !/^v1-\d{13}-[a-f0-9]{24}-[\w-]+$/.test(name))) {
        throw new Error('Invalid recycle bin selection.');
    }
    await http.post(`${api(uuid)}/delete`, { root, files });
}
