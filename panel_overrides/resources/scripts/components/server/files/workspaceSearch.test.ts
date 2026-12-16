import { searchProject } from './workspaceSearch';
const file = (name: string, size = 10) => ({ name, is_file: true, size });
const directory = (name: string) => ({ name, is_file: false });
const source = {
    list: async (path: string) =>
        path === '/'
            ? [directory('src'), directory('node_modules'), file('main.js'), file('link.js') as any].map((x) => ({
                  ...x,
                  is_symlink: x.name === 'link.js',
              }))
            : [file('main.js'), file('main.ts'), file('test.js')],
    read: async () => 'first\nfoo42',
};
const options = { query: 'main', content: false, regex: false, include: '**/*.js', exclude: 'node_modules, **/test.*' };
it('searches nested names with globs, pruning exclusions and links without reading content', async () => {
    const list = jest.fn(source.list),
        read = jest.fn(source.read);
    const { hits } = await searchProject({ list, read }, options, new AbortController().signal);
    expect(hits.map((h) => h.path)).toEqual(['/main.js', '/src/main.js']);
    expect(list).toHaveBeenCalledTimes(2);
    expect(read).not.toHaveBeenCalled();
});

it('returns one-based matching lines, skips binary and oversized files and caps results', async () => {
    const read = jest.fn(async (path: string) => (path === '/binary.js' ? '\0foo' : 'first\r\n' + 'foo\n'.repeat(500)));
    const result = await searchProject(
        { list: async () => [file('big.js', 2000000), file('binary.js'), file('index.js')], read },
        { ...options, content: true, query: 'foo' },
        new AbortController().signal
    );
    expect(read).toHaveBeenCalledTimes(2);
    expect(result.hits[0]).toEqual({ path: '/index.js', line: 2, preview: 'foo' });
    expect(result.hits).toHaveLength(200);
    expect(result.limited).toBe(true);
});
it('stops after cancellation during listing', async () => {
    const ctl = new AbortController();
    const read = jest.fn(source.read);
    await expect(
        searchProject(
            {
                list: async () => {
                    ctl.abort();
                    return [file('main.js')];
                },
                read,
            },
            { ...options, content: true },
            ctl.signal
        )
    ).rejects.toThrow(/cancel/i);
    expect(read).not.toHaveBeenCalled();
});

it('evaluates regex in a separate worker and reports invalid expressions', async () => {
    const { Worker: Thread } = require('worker_threads');
    const { workerCode } = require('./workspaceSearch');
    class WorkerAdapter {
        thread = new Thread(
            `const {parentPort}=require('worker_threads');const self={postMessage:v=>parentPort.postMessage(v)};${workerCode};parentPort.on('message',data=>self.onmessage({data}));`,
            { eval: true }
        );
        onmessage = (e: any) => {};
        constructor() {
            this.thread.on('message', (data: unknown) => this.onmessage({ data }));
        }
        postMessage(value: unknown) {
            this.thread.postMessage(value);
        }
        terminate() {
            this.thread.terminate();
        }
    }
    const original = global.Worker;
    global.Worker = WorkerAdapter as any;
    try {
        const search = (query: string) =>
            searchProject(source, { ...options, query, content: true, regex: true }, new AbortController().signal);
        expect((await search('^foo[0-9]+$')).hits.map((h) => h.line)).toEqual([2, 2]);
        await expect(search('[')).rejects.toThrow(/invalid/i);
    } finally {
        global.Worker = original;
    }
});

import { stackFrame, shortcut, openInEditor } from './workspaceLinks';
it('maps stack locations to server paths without accepting traversal or URLs', () => {
    expect(stackFrame(' at fn (/home/container/src/main.ts:84:7)')).toMatchObject({ path: '/src/main.ts', line: 84 });
    expect(stackFrame('  File "src/app.py", line 9, in run')).toMatchObject({ path: '/src/app.py', line: 9 });
    expect(stackFrame('at ../bad.js:10')).toBeNull();
    expect(stackFrame('https://example.com/main.js:4')).toBeNull();
});
it('routes shortcuts and opens the exact editor line', () => {
    expect(shortcut('P', true)).toBe('commands');
    expect(shortcut('p', false)).toBe('files');
    expect(shortcut('f', true)).toBe('content');
    expect(shortcut('f', false)).toBeNull();
    const target = new EventTarget();
    const opened = jest.fn();
    target.addEventListener('danex:open', opened);
    openInEditor({ path: '/src/main.js', line: 7, preview: 'hello' }, target);
    expect(opened.mock.calls[0][0].detail).toEqual({ path: '/src/main.js', line: 7 });
});
