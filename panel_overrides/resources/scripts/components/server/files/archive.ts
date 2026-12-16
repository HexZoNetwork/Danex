import { inflateSync } from 'fflate';

export function archivePath(raw: string): string {
    const path = raw.replace(/^\.\//, '');
    const parts = path.split('/');
    if (
        path.length > 512 ||
        parts.length > 16 ||
        /[\\:%"\u0000-\u001f\u007f\u202a-\u202e\u2066-\u2069]/u.test(path) ||
        parts.some(
            (part) => !part || part.trim() !== part || part.endsWith('.') || new TextEncoder().encode(part).length > 255
        )
    ) {
        throw new Error('Unsafe archive path.');
    }
    return path;
}

export const maxArchiveBytes = 16 * 1024 * 1024;
export interface ArchiveEntry {
    path: string;
    size: number;
    read: () => Uint8Array;
}
const decoder = new TextDecoder('utf-8', { fatal: true, ignoreBOM: true });
function check(ok: boolean) {
    if (!ok) throw new Error('Unsupported, corrupt or oversized archive.');
}

function readTar(bytes: Uint8Array) {
    const files: ArchiveEntry[] = [];
    let offset = 0;
    let count = 0;
    while (offset + 512 <= bytes.length) {
        const header = bytes.subarray(offset, offset + 512);
        if (!header.some(Boolean)) {
            check(offset + 1024 <= bytes.length && !bytes.subarray(offset).some(Boolean));
            return files;
        }
        check(++count <= 1000);
        const text = (start: number, length: number) =>
            decoder.decode(header.subarray(start, start + length)).split('\0')[0];
        const octal = (start: number, length: number) => {
            const field = text(start, length).trim();
            check(/^[0-7]+$/.test(field));
            return parseInt(field, 8);
        };
        check(header.reduce((sum, b, i) => sum + (i >= 148 && i < 156 ? 32 : b), 0) === octal(148, 8));
        const size = octal(124, 12);
        const prefix = text(257, 6) === 'ustar' ? text(345, 155) : '';
        const name = (prefix ? prefix + '/' : '') + text(0, 100);
        const start = offset + 512;
        offset = start + Math.ceil(size / 512) * 512;
        check(offset <= bytes.length);
        if (header[156] === 53) {
            check(size === 0);
            if (name !== './' && name !== '.') archivePath(name.replace(/\/$/, ''));
            continue;
        }
        check(header[156] === 0 || header[156] === 48);
        files.push({ path: archivePath(name), size, read: () => bytes.subarray(start, start + size) });
    }
    throw new Error('Truncated TAR archive.');
}

export function readArchive(bytes: Uint8Array, name: string): ArchiveEntry[] {
    check(bytes.length <= maxArchiveBytes && /\.(zip|tar)$/i.test(name));
    const entries = /\.zip$/i.test(name) ? readZip(bytes) : readTar(bytes);
    const names = new Set(entries.map((e) => e.path.normalize().toLowerCase()));
    check(names.size === entries.length);
    names.forEach((path) => {
        for (let i = path.indexOf('/'); i >= 0; i = path.indexOf('/', i + 1)) check(!names.has(path.slice(0, i)));
    });
    return entries;
}

const crcTable = Uint32Array.from({ length: 256 }, (_, n) => {
    for (let i = 0; i < 8; i++) n = (n >>> 1) ^ (n & 1 ? 0xedb88320 : 0);
    return n;
});

// Inspect the central directory without allocating output based on untrusted sizes.
function readZip(bytes: Uint8Array) {
    const view = new DataView(bytes.buffer, bytes.byteOffset, bytes.length);
    const word = (i: number) => view.getUint16(i, true);
    const uint = (i: number) => view.getUint32(i, true);
    let end = bytes.length - 22;
    while (
        end >= 0 &&
        end >= bytes.length - 65557 &&
        (uint(end) !== 0x06054b50 || end + 22 + word(end + 20) !== bytes.length)
    )
        end--;
    check(end >= 0 && end >= bytes.length - 65557 && uint(end + 4) === 0);
    const count = word(end + 10);
    let cursor = uint(end + 16);
    const central = cursor;
    check(count <= 1000 && count === word(end + 8) && cursor + uint(end + 12) === end);
    const entries: ArchiveEntry[] = [];
    let total = 0;
    for (let i = 0; i < count; i++) {
        check(cursor + 46 <= end && uint(cursor) === 0x02014b50);
        const flags = word(cursor + 8),
            method = word(cursor + 10),
            crc = uint(cursor + 16);
        const compressed = uint(cursor + 20),
            size = uint(cursor + 24),
            length = word(cursor + 28);
        const type = uint(cursor + 38) >>> 28,
            local = uint(cursor + 42);
        total += size;
        check(total <= maxArchiveBytes && length <= 2048 && !(flags & ~0x80e) && (method === 0 || method === 8));
        check(
            local + 30 <= central &&
                uint(local) === 0x04034b50 &&
                word(local + 6) === flags &&
                word(local + 8) === method &&
                word(local + 26) === length
        );
        const start = local + 30 + length + word(local + 28);
        check(start + compressed <= central && (method !== 0 || compressed === size));
        const name = decoder.decode(bytes.subarray(cursor + 46, cursor + 46 + length));
        check(name === decoder.decode(bytes.subarray(local + 30, local + 30 + length)));
        cursor += 46 + length + word(cursor + 30) + word(cursor + 32);
        if (name.endsWith('/')) {
            check((!type || type === 4) && size === 0);
            if (name !== './') archivePath(name.slice(0, -1));
            continue;
        }
        check(!type || type === 8);
        entries.push({
            path: archivePath(name),
            size,
            read: () => {
                const input = bytes.subarray(start, start + compressed);
                const out = method === 0 ? input : inflateSync(input, { out: new Uint8Array(size + 1) });
                check(out.length === size);
                let sum = -1;
                for (let j = 0; j < out.length; j++) sum = (sum >>> 8) ^ crcTable[(sum ^ out[j]) & 255];
                check(~sum >>> 0 === crc);
                return out;
            },
        });
    }
    check(cursor === end);
    return entries;
}

export async function downloadBytes(response: Response, expected: number) {
    check(Number.isSafeInteger(expected) && expected > 0 && expected <= maxArchiveBytes && response.ok);
    if (!response.body) throw new Error('Download unavailable.');
    const reader = response.body.getReader();
    const bytes = new Uint8Array(expected);
    let offset = 0;
    try {
        for (;;) {
            const { done, value } = await reader.read();
            if (done) break;
            check(offset + value.length <= expected);
            bytes.set(value, offset);
            offset += value.length;
        }
        check(offset === expected);
        return bytes;
    } finally {
        await reader.cancel();
    }
}

interface Destination {
    list: (dir: string) => Promise<string[]>;
    mkdir: (dir: string, name: string) => Promise<void>;
    upload: (dir: string, name: string, bytes: Uint8Array) => Promise<void>;
}
export async function extractFiles(base: string, folder: string, selected: ArchiveEntry[], io: Destination) {
    check(selected.length > 0 && selected.length <= 50 && archivePath(folder) === folder && !folder.includes('/'));
    const files = selected.map((entry) => ({
        parts: [folder, ...archivePath(entry.path).split('/')],
        bytes: entry.read(),
    }));
    const created = new Set<string>();
    for (const { parts, bytes } of files) {
        let dir = base;
        for (let index = 0; index < parts.length; index++) {
            const name = parts[index];
            const path = dir.replace(/\/$/, '') + '/' + name;
            if (!created.has(path)) {
                const names = await io.list(dir);
                if (names.some((n) => n.normalize().toLowerCase() === name.normalize().toLowerCase()))
                    throw new Error('Destination exists.');
                if (index === parts.length - 1) await io.upload(dir, name, bytes);
                else {
                    await io.mkdir(dir, name);
                    created.add(path);
                }
            }
            dir = path;
        }
    }
}
