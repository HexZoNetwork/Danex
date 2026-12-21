jest.mock('@/api/http', () => ({ get: jest.fn(), post: jest.fn(), put: jest.fn() }), { virtual: true });
const http = require('@/api/http');
const bin = require('./recycleFiles');
const list = (...names) => ({
    data: { data: names.map((name) => ({ attributes: { name, size: 5, is_file: name !== bin.folder } })) },
});
beforeEach(() => {
    jest.resetAllMocks();
    http.get.mockResolvedValue(list());
});

test('bulk recycle creates server bin and recovers original paths from listing alone', async () => {
    await bin.recycleFiles('s', '/world', ['a b', '雪']);
    expect(http.post).toHaveBeenCalledWith('/api/client/servers/s/files/create-folder', {
        root: '/',
        name: bin.folder,
    });
    const [url, { root, files }] = http.put.mock.calls[0];
    expect([url, root]).toEqual(['/api/client/servers/s/files/rename', '/']);
    expect(files.map((f) => f.from)).toEqual(['/world/a b', '/world/雪']);
    http.get
        .mockResolvedValueOnce(list(bin.folder))
        .mockResolvedValueOnce(list('unrelated', ...files.map((f) => f.to.split('/').pop())));
    expect((await bin.listBin('s')).map((e) => e.path).sort()).toEqual(files.map((f) => f.from));
});

test('restore refuses a collision then moves to the original free path', async () => {
    await bin.recycleFiles('s', '/world', ['a']);
    const from = http.put.mock.calls[0][1].files[0].to;
    http.get.mockResolvedValueOnce(list(bin.folder)).mockResolvedValueOnce(list(from.split('/').pop()));
    const [entry] = await bin.listBin('s');
    http.put.mockClear();
    http.get.mockResolvedValueOnce(list('a'));
    await expect(bin.restore('s', entry)).rejects.toThrow(/exists/);
    expect(http.put).not.toHaveBeenCalled();
    await bin.restore('s', entry);
    expect(http.get).toHaveBeenLastCalledWith('/api/client/servers/s/files/list', { params: { directory: '/world' } });
    expect(http.put).toHaveBeenCalledWith('/api/client/servers/s/files/rename', {
        root: '/',
        files: [{ from, to: '/world/a' }],
    });
});

test('cleanup selects expired and oldest excess items, with deletion limited to explicit entries', async () => {
    const now = Date.now();
    const items = [0, 1, 2].map((i) => ({
        time: now - i * 86400000,
        bytes: 1048576,
        name: `v1-${now}-${'a'.repeat(24)}-L2${i}x`,
    }));
    expect(bin.cleanup(items, 2, 0, now)).toEqual([items[2]]);
    expect(bin.cleanup(items, 0, 1, now)).toEqual(items.slice(1));
    expect(bin.cleanup(items, 0, 0, now)).toEqual([]);
    expect(http.post).not.toHaveBeenCalled();
    await bin.purge('s', [items[1]]);
    expect(http.post).toHaveBeenCalledWith('/api/client/servers/s/files/delete', {
        root: `/${bin.folder}`,
        files: [items[1].name],
    });
});

jest.mock(
    '@/state/server',
    () => ({ ServerContext: { useStoreState: (select) => select({ server: { data: { uuid: 's' } } }) } }),
    { virtual: true }
);
jest.mock('@/plugins/useFileManagerSwr', () => () => ({}), { virtual: true });
jest.mock(
    '@/components/elements/Can',
    () =>
        ({ children }) =>
            children,
    { virtual: true }
);
jest.mock('@/components/elements/dialog', () => ({ Dialog: { Confirm: () => null } }), { virtual: true });
test('ships Recycle Bin entry and distinct actions in both menus', () => {
    expect(require('fs').readFileSync(`${__dirname}/RecycleBin.tsx`, 'utf8')).toContain('Recycle Bin');
    for (const name of ['FileDropdownMenu', 'MassActionsBar']) {
        const source = require('fs').readFileSync(`${__dirname}/${name}.tsx`, 'utf8');
        expect(source).toContain('recycleFiles(uuid, directory,');
        expect(source).toContain('Delete permanently');
    }
    for (const name of ['FileDropdownMenu', 'RecycleBin']) {
        const source = require('fs').readFileSync(`${__dirname}/${name}.tsx`, 'utf8');
        expect(source).not.toContain('window.confirm');
        expect(source).toContain('This cannot be undone');
        expect(source).toContain('aria-modal');
        expect(source).toContain('Delete permanently');
        expect(source).toContain('#f2eee6');
        expect(/role=\{?["']dialog["']\}?/.test(source)).toBe(true);
    }
});
