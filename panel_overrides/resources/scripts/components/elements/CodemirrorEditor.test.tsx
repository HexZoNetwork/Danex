/** @jest-environment jsdom */
import { currentCompletions, startCompletion } from '@codemirror/autocomplete';
import { language, foldable } from '@codemirror/language';
import { waitFor } from '@testing-library/react';
import React from 'react';
import { fireEvent, render } from '@testing-library/react';
import Editor, { EditorApi, Props } from './CodemirrorEditor';
import { EditorView } from '@codemirror/view';

jest.mock('@/modes', () => [{ mime: 'text/x-python', ext: ['py'] }], { virtual: true });

Object.assign(Range.prototype, {
    getBoundingClientRect: () => document.body.getBoundingClientRect(),
    getClientRects: () => [],
});

function mount(options: Partial<Props> = {}) {
    let api!: EditorApi;
    const props = {
        mode: 'text/plain',
        initialContent: 'a\nbc',
        workspacePath: '/main.py',
        onModeChanged: jest.fn(),
        fetchContent: jest.fn(),
        onContentSaved: jest.fn(),
        onCursorChanged: jest.fn(),
        onContentChanged: jest.fn(),
        onReady: (value: EditorApi | null) => {
            if (value) api = value;
        },
        ...options,
    };
    const result = render(<Editor {...props} />);
    const content = result.container.querySelector<HTMLElement>('.cm-content');
    expect(content).toBeTruthy();
    const view = EditorView.findFromDOM(content!)!;
    return { ...result, api, view, props, key: (key: string) => fireEvent.keyDown(content!, { key }) };
}

test('CM6 preserves editor API, cursor coordinates, history reset, mode detection and save', async () => {
    const { api, view, props } = mount({ filename: 'main.py', jumpToLine: 2 });
    expect(props.onModeChanged).toHaveBeenCalledWith('text/x-python');
    expect(api.getCursor()).toEqual({ line: 1, ch: 0 });
    view.dispatch({ selection: { anchor: 4, head: 1 } });
    expect(api.getSelection()).toEqual({
        from: { line: 0, ch: 1 },
        to: { line: 1, ch: 2 },
        text: '\nbc',
        startLine: 1,
        endLine: 2,
    });
    expect(props.onCursorChanged).toHaveBeenLastCalledWith({ line: 1, ch: 2, selectionLength: 3 });
    api.replaceRange('B', { line: 1, ch: 0 }, { line: 1, ch: 1 });
    expect(props.onContentChanged).toHaveBeenCalledWith('a\nBc');
    api.set('reset');
    fireEvent.keyDown(view.contentDOM, { key: 'z', ctrlKey: true });
    expect(await (props.fetchContent as jest.Mock).mock.calls[0][0]()).toBe('reset');
    fireEvent.keyDown(view.contentDOM, { key: 's', ctrlKey: true });
    expect(props.onContentSaved).toHaveBeenCalledTimes(1);
});

test('active workspace reports offsets and previews only current suggestions until accepted or rejected', () => {
    const { api, view, key, container, rerender, props } = mount();
    mount({ active: false });
    view.dispatch({ selection: { anchor: 4, head: 2 } });
    const detail = jest.fn();
    window.dispatchEvent(new CustomEvent('danex:context', { detail }));
    expect(detail).toHaveBeenCalledTimes(1);
    expect(detail).toHaveBeenCalledWith({ path: '/main.py', text: 'a\nbc', from: 2, to: 4 });
    const suggest = (extra = {}) =>
        window.dispatchEvent(
            new CustomEvent('danex:suggest', {
                detail: { path: '/main.py', base: 'a\nbc', text: '<tag>', offset: 2, ...extra },
            })
        );
    suggest({ path: '/wrong' });
    suggest({ base: 'stale' });
    suggest({ offset: 9 });
    expect(container.textContent).not.toContain('<tag>');
    suggest();
    expect(container.textContent).toContain('<tag>');
    expect(api.get()).toBe('a\nbc');
    key('Escape');
    expect(container.textContent).not.toContain('<tag>');
    suggest();
    api.replaceRange('!');
    expect(container.textContent).not.toContain('<tag>');
    api.set('a\nbc');
    suggest();
    key('Tab');
    expect(api.get()).toBe('a\n<tag>bc');
    rerender(<Editor {...props} active={false} />);
    window.dispatchEvent(new CustomEvent('danex:context', { detail }));
    expect(detail).toHaveBeenCalledTimes(1);
});

test('switches every previous editor mode without losing unsaved changes', async () => {
    const { api, view, props, rerender } = mount();
    api.replaceRange('!');
    for (const mode of [
        'brainfuck',
        'clike',
        'css',
        'dart',
        'diff',
        'dockerfile',
        'erlang',
        'gfm',
        'go',
        'handlebars',
        'htmlembedded',
        'htmlmixed',
        'http',
        'javascript',
        'jsx',
        'julia',
        'lua',
        'markdown',
        'nginx',
        'perl',
        'php',
        'properties',
        'protobuf',
        'pug',
        'python',
        'rpm',
        'ruby',
        'rust',
        'sass',
        'shell',
        'smarty',
        'sql',
        'swift',
        'toml',
        'twig',
        'vue',
        'xml',
        'yaml',
        'text/x-scss',
        'text/x-java',
        'application/json',
    ]) {
        rerender(<Editor {...props} mode={mode} />);
        await waitFor(() => expect(view.state.facet(language)).toBeTruthy());
        rerender(<Editor {...props} mode="text/plain" />);
        await waitFor(() => expect(view.state.facet(language)).toBeNull());
    }
    expect(api.get()).toBe('!a\nbc');
}, 20000);

test('Python completion suggests documented builtins and functions defined in the file', async () => {
    const { view } = mount({ mode: 'text/x-python', initialContent: 'def greet(name): pass\n' });
    await waitFor(() => expect(view.state.facet(language)).toBeTruthy());
    view.dispatch({ selection: { anchor: view.state.doc.length } });
    startCompletion(view);
    await waitFor(() =>
        expect(currentCompletions(view.state)).toEqual(
            expect.arrayContaining([
                expect.objectContaining({ label: 'greet', detail: 'greet(name)' }),
                expect.objectContaining({ label: 'print', info: expect.any(String) }),
            ])
        )
    );
    expect(currentCompletions(view.state).some((c) => c.label === 'setTimeout')).toBe(false);
});

test('signature help shows the local function and documentation, then F12 goes to its definition', async () => {
    const { api, key, view, container } = mount({
        mode: 'text/javascript',
        initialContent: '// Adds two numbers\nfunction sum(a, b) {}\nsum(',
    });
    await waitFor(() => expect(view.state.facet(language)).toBeTruthy());
    api.setCursor({ line: 2, ch: 4 });
    expect(container.querySelector('.cm-tooltip')?.textContent).toContain('sum(a, b)');
    expect(container.querySelector('.cm-tooltip')?.textContent).toContain('Adds two numbers');
    api.setCursor({ line: 2, ch: 2 });
    key('F12');
    expect(api.getCursor()).toEqual({ line: 1, ch: 9 });
});

test('hover documents language-specific builtins', async () => {
    const { view, container } = mount({ mode: 'text/x-python', initialContent: 'print' });
    await waitFor(() => expect(view.state.facet(language)).toBeTruthy());
    jest.spyOn(view, 'posAtCoords').mockReturnValue(2);
    jest.spyOn(view, 'coordsAtPos').mockReturnValue({ top: 0, left: 0, right: 10, bottom: 10 });
    fireEvent.mouseMove(view.contentDOM.querySelector('.cm-line')!, { clientX: 3, clientY: 4 });
    await waitFor(() => expect(container.querySelector('.cm-tooltip')?.textContent).toContain('Write objects'));
});

test('legacy modes retain indentation and Markdown section folding', async () => {
    const warnings = jest.spyOn(console, 'warn');
    const { api, view, rerender, props } = mount({ mode: 'lua', initialContent: 'function run()\n    print(1)\nend' });
    await waitFor(() => expect(view.state.facet(language)).toBeTruthy());
    expect(foldable(view.state, 0, 14)).toEqual({ from: 14, to: 27 });
    rerender(<Editor {...props} mode="text/markdown" initialContent={'# Main\nBody\n# Next'} />);
    await waitFor(() => expect(view.state.facet(language)?.name).toBe('gfm'));
    expect(warnings).not.toHaveBeenCalledWith(expect.stringContaining('Unknown highlighting tag'));
    warnings.mockRestore();
    expect(api.get()).toContain('Body');
    expect(foldable(view.state, 0, 6)).toEqual({ from: 6, to: 11 });
});
