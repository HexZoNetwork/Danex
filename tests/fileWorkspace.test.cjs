const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const folder = __dirname + '/../panel_overrides/resources/scripts/components/server/files/';
const source = (name) => fs.readFileSync(folder + name, 'utf8');
const ts = require('../panel_overrides/node_modules/typescript');
const model = {};
if (fs.existsSync(folder + 'fileWorkspace.ts')) {
    const js = ts.transpileModule(source('fileWorkspace.ts'), {
        compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2020 },
    });
    new Function('exports', js.outputText)(model);
}
test('visible selection uses membership and retains explicitly selected off-page names', () => {
    const rows = [{ name: 'a' }, { name: 'b' }];
    const selection = model.pageSelection(rows, ['a', 'c']);
    assert.equal(selection.checked, false);
    assert.deepEqual(selection.toggle(true), ['a', 'c', 'b']);
    assert.deepEqual(selection.toggle(false), ['c']);
    assert.equal(model.pageSelection(rows, ['a', 'b', 'c']).checked, true);
    const manager = source('FileManagerContainer.tsx');
    assert.ok(
        manager.includes('pageSelection(visibleFiles, selectedFiles)') && manager.includes('Select visible (')
    );
});
test('folder-first natural sort respects direction, size and pinned entries', () => {
    const rows = ['f2', 'f10', 'a', 'b'].map((name, i) => ({ name, isFile: i < 2, size: 4 - i }));
    const order = (key, dir, pinned = []) => model.sortFiles(rows, key, dir, pinned).map((row) => row.name);
    assert.deepEqual(order('name', 'desc'), ['b', 'a', 'f10', 'f2']);
    assert.deepEqual(order('size', 'asc', ['f2']), ['f2', 'b', 'a', 'f10']);
    assert.equal(rows[0].name, 'f2');
});
test('moves use root-relative pairs and reject invalid, recursive, colliding and same-directory drops', () => {
    assert.deepEqual(model.planMove('/a', ['x #', 'y'], '/', []), [
        { from: 'a/x #', to: 'x #' },
        { from: 'a/y', to: 'y' },
    ]);
    for (const [source, names, target, existing] of [
        ['/', ['a'], '/a/b', []],
        ['/a', ['b'], '/a', []],
        ['/', ['..'], '/b', []],
        ['/', ['a'], '/b', ['a']],
        ['/', ['a'], '/b/../c', []],
    ])
        assert.throws(() => model.planMove(source, names, target, existing));
});
test('file row anchors the absolutely positioned selection checkbox', () => {
    const css = source('style.module.css');
    const start = css.indexOf('.file_row {');
    const block = css.slice(start, css.indexOf('}', start));
    assert.match(block, /position:\s*relative/);
});
test('workspace preferences restore only valid paths and keep recent folders bounded', () => {
    const prefs = model.preferences({
        expanded: ['/', '/etc', null, '/../'],
        bookmarks: ['/ok'],
        pins: ['/p'],
        second: '/two',
        grid: true,
    });
    assert.deepEqual(prefs.expanded, ['/', '/etc']);
    assert.deepEqual(prefs.bookmarks, ['/ok']);
    assert.deepEqual(prefs.pins, ['/p']);
    assert.equal(prefs.second, '/two');
    assert.equal(prefs.grid, true);
    assert.equal(model.preferences(null).second, '/');
    const recent = model.remember(
        Array.from({ length: 15 }, (_, i) => '/' + i),
        '/3'
    );
    assert.equal(recent[0], '/3');
    assert.equal(new Set(recent).size, 10);
});
test('manager mounts tools once and connects both panes, tree, shortcuts and grid', () => {
    const main = source('FileManagerContainer.tsx');
    for (const name of ['ProjectSearch', 'ArchiveBrowser', 'RecycleBin', 'DirectoryTree', 'SecondPane'])
        assert.equal(main.split('<' + name).length, 2, name);
    for (const token of [
        'onDragStart',
        'onDrop',
        'planMove',
        'file.update',
        'localStorage',
        'keydown',
        'gridTemplateColumns',
        'getDirectorySwrKey',
    ])
        assert.ok(main.includes(token), token);
    assert.ok(source('FileObjectRow.tsx').includes('onPin'));
});
