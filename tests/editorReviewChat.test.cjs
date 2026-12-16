const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const base = __dirname + '/../panel_overrides/';
const ts = require(base + 'node_modules/typescript');

function loadReview() {
    const exports = {};
    const file = base + 'resources/scripts/components/ai/editorReview.ts';
    if (!fs.existsSync(file)) return exports;
    const code = ts.transpileModule(fs.readFileSync(file, 'utf8'), {
        fileName: 'editorReview.ts',
        compilerOptions: { target: ts.ScriptTarget.ES2020, module: ts.ModuleKind.CommonJS },
    });
    new Function('require', 'exports', code.outputText)(() => ({}), exports);
    return exports;
}

const review = loadReview();
const snapshot = {
    path: '/app/index.ts',
    text: 'private const outside = 1;\nfoo();\nsecret trailing',
    selection: { text: 'foo();', startLine: 2, endLine: 2 },
};

test('selection review prompts share only the selection and require a range', () => {
    for (const mode of ['explain', 'docs']) {
        const message = review.editorReviewPrompt(mode, snapshot).message;
        assert.match(message, /foo\(\);/);
        assert.doesNotMatch(message, /private|outside|secret trailing/);
        assert.match(message, /Do not modify files/);
    }
    for (const mode of ['explain', 'docs', 'fix']) {
        assert.throws(() => review.editorReviewPrompt(mode, { ...snapshot, selection: null }), /Select code/);
        assert.throws(
            () => review.editorReviewPrompt(mode, { ...snapshot, selection: { ...snapshot.selection, text: '  \n ' } }),
            /Select code/
        );
    }
});

test('fix prompts review through the existing preview tools before applying', () => {
    const result = review.editorReviewPrompt('fix', snapshot, 'TS2322 wrong type');
    assert.match(result.message, /Use editor_replace_selection or editor_preview_edit/);
    assert.match(result.message, /approve/);
    assert.match(result.message, /TS2322 wrong type/);
    assert.match(result.message, /foo\(\);/);
    assert.doesNotMatch(result.message, /private|secret trailing/);
});

test('file review is bounded and reads the active editor bridge', () => {
    global.window = {
        __HEX_AI_EDITOR__: {
            filename: '/server/app.js',
            get: () => 'line\n'.repeat(10000),
            selection: () => ({ text: '', startLine: 1, endLine: 1 }),
        },
    };
    const live = review.readEditorSnapshot();
    assert.equal(live.path, '/server/app.js');
    assert.equal(live.selection, null);
    const result = review.editorReviewPrompt('review', live);
    assert.match(result.message, /\/server\/app\.js/);
    assert.match(result.message, /truncated/);
    assert.ok(result.message.length < 20000);
    assert.throws(
        () => review.editorReviewPrompt('review', { path: '/../escape', text: 'x', selection: null }),
        /Invalid/
    );
    global.window = {};
    assert.equal(review.readEditorSnapshot(), null);
    assert.throws(() => review.editorReviewPrompt('review', null), /Open a file/);
});

test('chat dock hosts review actions and editor reuses its console pane', () => {
    const dock = fs.readFileSync(base + 'resources/scripts/components/ai/AiChatDock.tsx', 'utf8');
    for (const token of [
        'editorReviewPrompt',
        'readEditorSnapshot',
        "addEventListener('danex:editor'",
        'Explain selection',
        'Fix selection',
        'Review file',
    ]) {
        assert.ok(dock.includes(token), token);
    }
    assert.ok(!dock.includes('SmartReview'));

    const editor = fs.readFileSync(base + 'resources/scripts/components/server/files/FileEditContainer.tsx', 'utf8');
    assert.ok(!/SmartReview|WorkspaceConsole/.test(editor));
    for (const token of ["addEventListener('danex:console'", 'danex:editor']) {
        assert.ok(editor.includes(token), token);
    }
    for (const removed of ['SmartReview.tsx', 'smartReviewModel.ts', 'WorkspaceConsole.tsx']) {
        assert.ok(!fs.existsSync(base + 'resources/scripts/components/server/files/' + removed), removed);
    }

    const consoleSource = fs.readFileSync(base + 'resources/scripts/components/server/console/Console.tsx', 'utf8');
    for (const token of ['registerLinkProvider', 'stackFrame', 'openInEditor']) {
        assert.ok(consoleSource.includes(token), token);
    }
});
