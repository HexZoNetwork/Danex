import { assistance } from './CodemirrorAssistance';
import { loadEditorMode, modeName } from './CodemirrorLanguages';
import { suggestions, bindWorkspace } from './CodemirrorWorkspace';
import React, { useEffect, useRef } from 'react';
import { basicSetup } from 'cm6';
import { Compartment, EditorState, Prec } from '@codemirror/state';
import { EditorView, keymap, highlightTrailingWhitespace } from '@codemirror/view';
import { indentUnit } from '@codemirror/language';
import { indentWithTab } from '@codemirror/commands';
import modes from '@/modes';

export type EditorPosition = { line: number; ch: number };

export type EditorSelection = {
    from: EditorPosition;
    to: EditorPosition;
    text: string;
    startLine: number;
    endLine: number;
};

export type EditorApi = {
    get: () => string;
    set: (content: string) => void;
    focus: () => void;
    getSelection: () => EditorSelection;
    replaceRange: (text: string, from?: EditorPosition, to?: EditorPosition) => void;
    setCursor: (position: EditorPosition) => void;
    getCursor: () => EditorPosition;
};

export interface Props {
    style?: React.CSSProperties;
    initialContent?: string;
    mode: string;
    filename?: string;
    workspacePath?: string;
    active?: boolean;
    jumpToLine?: number;
    onModeChanged: (mode: string) => void;
    fetchContent: (callback: () => Promise<string>) => void;
    onContentSaved: () => void;
    onContentChanged?: (content: string) => void;
    onCursorChanged?: (cursor: { line: number; ch: number; selectionLength: number }) => void;
    onReady?: (api: EditorApi | null) => void;
}

const findModeByFilename = (filename: string) => {
    for (let i = 0; i < modes.length; i++) {
        const info = modes[i];

        if (info.file && info.file.test(filename)) {
            return info;
        }
    }

    const dot = filename.lastIndexOf('.');
    const ext = dot > -1 && filename.substring(dot + 1, filename.length);

    if (ext) {
        for (let i = 0; i < modes.length; i++) {
            const info = modes[i];
            if (info.ext) {
                for (let j = 0; j < info.ext.length; j++) {
                    if (info.ext[j] === ext) {
                        return info;
                    }
                }
            }
        }
    }

    return undefined;
};

const theme = EditorView.theme(
    {
        '&': { height: '100%', borderRadius: '4px', background: '#171b24', color: '#f2eee6', fontSize: '13px' },
        '.cm-scroller': { overflow: 'auto', lineHeight: '1.45rem' },
        '.cm-content': { caretColor: '#ffcc66' },
        '.cm-cursor': { borderLeftColor: '#ffcc66' },
        '.cm-gutters, .cm-tooltip, .cm-panels': { backgroundColor: '#212733', color: '#cbccc6', border: 'none' },
        '.cm-lineNumbers .cm-gutterElement': { padding: '0 12px' },
        '&.cm-focused .cm-selectionBackground, .cm-selectionBackground, .cm-content ::selection': {
            backgroundColor: '#645b51',
        },
        '.cm-activeLine, .cm-activeLineGutter': { backgroundColor: '#ffffff0d' },
    },
    { dark: true }
);

function position(state: EditorState, offset: number) {
    const line = state.doc.lineAt(offset);
    return { line: line.number - 1, ch: offset - line.from };
}

function offset(state: EditorState, pos: EditorPosition) {
    const line = state.doc.line(Math.max(1, Math.min(state.doc.lines, pos.line + 1)));
    return line.from + Math.min(line.length, Math.max(0, pos.ch));
}

function cursorActivity(state: EditorState, props: Props) {
    const { head, from, to } = state.selection.main;
    const pos = position(state, head);
    props.onCursorChanged?.({ line: pos.line + 1, ch: pos.ch + 1, selectionLength: to - from });
}

const language = new Compartment();

export default function CodemirrorEditor(props: Props) {
    const { initialContent = '', filename, mode, jumpToLine, style, fetchContent, active = true } = props;
    const host = useRef<HTMLDivElement>(null);
    const editor = useRef<EditorView>();
    const resetContent = useRef<(text: string) => void>();
    const latest = useRef(props);
    latest.current = props;

    useEffect(() => {
        const extensions = [
            basicSetup,
            theme,
            suggestions,
            EditorView.lineWrapping,
            highlightTrailingWhitespace(),
            indentUnit.of('    '),
            EditorState.tabSize.of(4),
            EditorView.contentAttributes.of({ spellcheck: 'true', autocorrect: 'off', autocapitalize: 'off' }),
            Prec.high(
                keymap.of([
                    {
                        key: 'Mod-s',
                        run: () => {
                            latest.current.onContentSaved();
                            return true;
                        },
                    },
                ])
            ),
            keymap.of([indentWithTab]),
            EditorView.updateListener.of((update) => {
                if (update.docChanged) latest.current.onContentChanged?.(update.state.doc.toString());
                if (update.docChanged || update.selectionSet) cursorActivity(update.state, latest.current);
            }),
        ];
        const view = new EditorView({
            parent: host.current!,
            doc: initialContent,
            extensions: [...extensions, language.of([])],
        });
        const reset = (content: string) => {
            const changed = view.state.doc.toString() !== content;
            const current = language.get(view.state) || [];
            view.setState(EditorState.create({ doc: content, extensions: [...extensions, language.of(current)] }));
            if (changed) latest.current.onContentChanged?.(view.state.doc.toString());
            cursorActivity(view.state, latest.current);
        };
        resetContent.current = reset;
        editor.current = view;
        cursorActivity(view.state, latest.current);
        latest.current.onReady?.({
            get: () => view.state.doc.toString(),
            set: reset,
            focus: () => view.focus(),
            getSelection: () => {
                const { state } = view;
                const range = state.selection.main;
                const from = position(state, range.from),
                    to = position(state, range.to);
                return {
                    from,
                    to,
                    text: state.sliceDoc(range.from, range.to),
                    startLine: from.line + 1,
                    endLine: to.line + 1,
                };
            },
            replaceRange: (insert, start, end) => {
                const from = start ? offset(view.state, start) : view.state.selection.main.head;
                view.dispatch({ changes: { from, to: end ? offset(view.state, end) : from, insert } });
            },
            setCursor: (pos) => {
                view.dispatch({ selection: { anchor: offset(view.state, pos) }, scrollIntoView: true });
                view.focus();
            },
            getCursor: () => position(view.state, view.state.selection.main.head),
        });
        return () => {
            latest.current.onReady?.(null);
            view.destroy();
            editor.current = undefined;
        };
    }, []);

    useEffect(() => {
        const view = editor.current!;
        let cancelled = false;
        loadEditorMode(mode)
            .catch(() => [])
            .then((extension) => {
                if (!cancelled)
                    view.dispatch({ effects: language.reconfigure([extension, assistance(modeName(mode))]) });
            });
        return () => {
            cancelled = true;
        };
    }, [mode]);

    useEffect(() => {
        if (filename !== undefined) latest.current.onModeChanged(findModeByFilename(filename)?.mime || 'text/plain');
    }, [filename]);

    useEffect(() => {
        const view = editor.current!;
        if (view.state.doc.toString() !== initialContent) resetContent.current!(initialContent);
    }, [initialContent]);

    useEffect(() => {
        const view = editor.current!;
        fetchContent(async () => view.state.doc.toString());
    }, [fetchContent]);

    useEffect(() => {
        const view = editor.current!;
        if (!active) return;
        view.requestMeasure();
        return bindWorkspace(view, props.workspacePath ?? filename ?? '');
    }, [active, props.workspacePath, filename]);

    useEffect(() => {
        if (!jumpToLine || jumpToLine < 1) return;
        const view = editor.current!;
        const anchor = offset(view.state, { line: jumpToLine - 1, ch: 0 });
        view.dispatch({ selection: { anchor }, effects: EditorView.scrollIntoView(anchor, { y: 'center' }) });
        view.focus();
    }, [jumpToLine]);

    return (
        <div ref={host} style={{ minHeight: '16rem', height: 'calc(100vh - 20rem)', position: 'relative', ...style }} />
    );
}
