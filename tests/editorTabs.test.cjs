const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const ts = require('../panel_overrides/node_modules/typescript');
const folder = __dirname + '/../panel_overrides/resources/scripts/components/server/files/';
const tabs = {};
if (fs.existsSync(folder + 'editorTabs.ts')) {
    const code = ts.transpileModule(fs.readFileSync(folder + 'editorTabs.ts', 'utf8'), {
        compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2020 },
    });
    new Function('exports', code.outputText)(tabs);
}

test('switching, splitting and closing a pane retain the original editor and unsaved buffer', () => {
    const group = new tabs.EditorTabs('/one');
    const first = group.active;
    first.content = 'unsaved';
    first.cursor.line = 42;
    group.open('/two', true);
    assert.equal(group.secondary.path, '/two');
    group.open('/three');
    assert.equal(group.secondary.path, '/two');
    group.open('/one');
    assert.equal(group.active, first);
    assert.equal(group.active.content, 'unsaved');
    assert.equal(group.active.cursor.line, 42);
    assert.equal(group.items.length, 3);
    group.close(group.secondary);
    assert.equal(group.secondary, undefined);
    assert.equal(group.active, first);
});

test('a pending save only advances its own baseline and blocks duplicate writes and close', async () => {
    const group = new tabs.EditorTabs('/one');
    const first = group.active;
    first.base = 'original';
    first.content = 'snapshot';
    let release;
    const pending = first.save('/one', (path, base, text) => {
        assert.deepEqual([path, base, text], ['/one', 'original', 'snapshot']);
        return new Promise(resolve => { release = resolve; });
    });
    first.content = 'newer';
    await first.save('/one', () => assert.fail('duplicate save'));
    group.open('/two');
    group.close(first);
    assert.ok(group.items.includes(first));
    release();
    await pending;
    assert.equal(first.base, 'snapshot');
    assert.equal(first.content, 'newer');
    assert.equal(first.dirty, true);
    assert.equal(group.active.path, '/two');
    await assert.rejects(first.save('/one', async () => { throw Error('conflict'); }), /conflict/);
    assert.equal(first.saving, false);
    assert.equal(first.base, 'snapshot');
});

test('stale drafts are dismissed on typing or undo, and new files use a null baseline', async () => {
    const tab = new tabs.EditorTabs('/folder', true).active;
    tab.load('', { content: 'earlier', savedAt: 1 });
    assert.equal(tab.offer.content, 'earlier');
    tab.edit('replacement');
    assert.equal(tab.offer, null);
    tab.edit('');
    assert.equal(tab.draft, null);
    tab.edit('persist');
    assert.equal(tab.draft, 'persist');
    await tab.save('/folder/file', async (_, base) => assert.equal(base, null));
    assert.equal(tab.draft, null);
    tab.load('persist', { content: 'persist', savedAt: 1 });
    assert.equal(tab.offer, null);
});

test('the editor uses stable tab keys and connects workspace tools once outside the tab loop', () => {
    const source = fs.readFileSync(folder + 'FileEditContainer.tsx', 'utf8');
    for (const component of ['ProjectSearch', 'CodemirrorEditor']) {
        assert.equal(source.split('<' + component).length, 2, component);
    }
    for (const token of ['key={tab.id}', 'workspacePath={absolutePath}', 'active={isActivePane}',
        'guardedSave(', "from './saveGuard'", 'configDiagnostics(', "addEventListener('danex:open'", "removeEventListener('danex:open'",
        "addEventListener('danex:console'", "new CustomEvent('danex:editor'"]) {
        assert.ok(source.includes(token), token);
    }
    assert.ok(!source.includes('rows.slice(0, 160)'));
    assert.ok(!/SmartReview|WorkspaceConsole|RevisionHistory/.test(source));
    for (const removed of ['SmartReview.tsx', 'smartReviewModel.ts', 'WorkspaceConsole.tsx', 'RevisionHistory.tsx']) {
        assert.ok(!fs.existsSync(folder + removed), removed);
    }
});
