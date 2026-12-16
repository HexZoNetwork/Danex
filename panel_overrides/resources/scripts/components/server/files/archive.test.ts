import { archivePath } from './archive';

test('keeps nested names relative and rejects ambiguous paths', () => {
    expect(archivePath('./dir/file.txt')).toBe('dir/file.txt');
    for (const path of ['../x', '/x', 'C:/x', 'x\\y', 'x//y', 'x/./y', 'x/..', 'x%2fy', 'x\0']) {
        expect(() => archivePath(path)).toThrow();
    }
});

import { readArchive } from './archive';

function tar(type = '0') {
    const bytes = new Uint8Array(2048);
    bytes.set(new TextEncoder().encode('./docs/a'));
    bytes.set(new TextEncoder().encode('00000000002'), 124);
    bytes.fill(32, 148, 156);
    bytes[156] = type.charCodeAt(0);
    bytes.set(new TextEncoder().encode(bytes.reduce((a, b) => a + b).toString(8)), 148);
    bytes.set([255, 0], 512);
    return bytes;
}

test('reads binary TAR files and rejects links, corruption, truncation and oversized archives', () => {
    const [entry] = readArchive(tar(), 'a.tar');
    expect(entry.path).toBe('docs/a');
    expect(entry.read()).toEqual(new Uint8Array([255, 0]));
    for (const bad of [
        tar('2'),
        tar('1'),
        tar().slice(0, 513),
        tar().fill(0, 0, 1),
        new Uint8Array(17 * 1024 * 1024),
    ]) {
        expect(() => readArchive(bad, 'a.tar')).toThrow();
    }
});

import { zipSync } from 'fflate';

test('indexes ZIP files lazily and verifies size, type and integrity before writing', () => {
    const bin = new Uint8Array([255, 1, 0]);
    const zip = zipSync({ 'docs/a': bin, b: [bin, { level: 0 }] });
    const files = readArchive(zip, 'a.ZIP');
    expect(files.map((x) => x.path)).toEqual(['docs/a', 'b']);
    expect(files.map((x) => x.read())).toEqual([bin, bin]);
    for (const bad of [
        zipSync({ '../a': bin }),
        zipSync({ a: bin, './a': bin }),
        zipSync({ a: bin, 'a/b': bin }),
        zipSync({ a: [bin, { attrs: 0xa0000000 }] }),
        zip.slice(0, -1),
        zipSync({ a: new Uint8Array(16777217) }),
    ]) {
        expect(() => readArchive(bad, 'a.zip')).toThrow();
    }
    const broken = zipSync({ a: [bin, { level: 0 }] });
    broken[31] ^= 1;
    expect(() => readArchive(broken, 'a.zip')[0].read()).toThrow();
});

import { extractFiles, downloadBytes } from './archive';

test('only uploads selected entries under a fresh folder, aborting on existing names', async () => {
    const files = readArchive(zipSync({ 'docs/a': new Uint8Array([1]), skip: new Uint8Array([2]) }), 'a.zip');
    const io = { list: jest.fn(async (_dir: string): Promise<string[]> => []), mkdir: jest.fn(), upload: jest.fn() };
    await extractFiles('/base', 'new', [files[0]], io);
    expect(io.mkdir.mock.calls).toEqual([
        ['/base', 'new'],
        ['/base/new', 'docs'],
    ]);
    expect(io.upload.mock.calls).toEqual([['/base/new/docs', 'a', new Uint8Array([1])]]);
    for (const conflict of ['new', 'docs', 'a']) {
        io.list.mockResolvedValue([conflict]);
        await expect(extractFiles('/base', 'new', [files[0]], io)).rejects.toThrow();
    }
    expect(io.upload).toHaveBeenCalledTimes(1);
});

test('bounds actual download even with no content-length', async () => {
    await expect(downloadBytes(new Response('abc'), 3)).resolves.toEqual(new Uint8Array([97, 98, 99]));
    await expect(downloadBytes(new Response('abcd'), 3)).rejects.toThrow();
});
