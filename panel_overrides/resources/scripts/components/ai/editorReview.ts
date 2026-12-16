export type EditorReviewMode = 'explain' | 'fix' | 'docs' | 'review';

export type EditorReviewSelection = {
    text: string;
    startLine: number;
    endLine: number;
};

export type EditorReviewSnapshot = {
    path: string;
    text: string;
    selection: EditorReviewSelection | null;
};

export type EditorReviewPrompt = {
    mode: EditorReviewMode;
    path: string;
    message: string;
};

const MAX_SELECTION = 12000;
const MAX_FILE = 16000;

const validPath = (path: unknown): path is string => {
    if (typeof path !== 'string' || path.length < 2 || path[0] !== '/') return false;
    if (/[\\\x00-\x1f]/.test(path)) return false;
    return !path.slice(1).split('/').some((part) => !part || part === '.' || part === '..');
};

const clip = (text: string, limit: number) =>
    text.length <= limit ? text : `${text.slice(0, limit)}\n[truncated ${text.length - limit} characters]`;

const fenced = (text: string) => {
    const runs = text.match(/`+/g) || [];
    const fence = '`'.repeat(Math.max(3, ...runs.map((run) => run.length + 1)));
    return `${fence}\n${text}\n${fence}`;
};

export const readEditorSnapshot = (): EditorReviewSnapshot | null => {
    if (typeof window === 'undefined') return null;
    const editor = window.__HEX_AI_EDITOR__;
    if (!editor || !validPath(editor.filename)) return null;
    let text: string | null | undefined;
    try {
        text = editor.get();
    } catch {
        return null;
    }
    if (typeof text !== 'string') return null;

    let selection: EditorReviewSelection | null = null;
    try {
        const current = editor.selection?.();
        if (current && typeof current.text === 'string' && current.text.trim()) {
            selection = {
                text: current.text,
                startLine: Number.isSafeInteger(current.startLine) ? current.startLine : 1,
                endLine: Number.isSafeInteger(current.endLine) ? current.endLine : 1,
            };
        }
    } catch {
        selection = null;
    }

    return { path: editor.filename, text, selection };
};

export const editorReviewPrompt = (
    mode: EditorReviewMode,
    snapshot: EditorReviewSnapshot | null,
    instruction = ''
): EditorReviewPrompt => {
    if (!snapshot) throw new Error('Open a file in the editor first.');
    if (!validPath(snapshot.path)) throw new Error('Invalid editor file path.');
    const path = snapshot.path;

    if (mode === 'review') {
        return {
            mode,
            path,
            message: [
                `Review the open file ${path} in this chat.`,
                'Point out likely bugs, security and performance risks, and concrete improvements with line numbers.',
                'Do not modify files unless I ask.',
                '',
                fenced(clip(snapshot.text, MAX_FILE)),
            ].join('\n'),
        };
    }

    const selection = snapshot.selection;
    if (!selection || !selection.text.trim()) throw new Error('Select code in the editor first.');
    const start = Number.isSafeInteger(selection.startLine) ? selection.startLine : 1;
    const end = Number.isSafeInteger(selection.endLine) ? selection.endLine : start;
    const range = start === end ? `line ${start}` : `lines ${start}-${end}`;
    const snippet = clip(selection.text, MAX_SELECTION);

    if (mode === 'fix') {
        const trimmed = instruction.trim();
        const reason = trimmed ? ` for this diagnostic: ${clip(trimmed, 2000)}` : '';
        return {
            mode,
            path,
            message: [
                `Fix the selected code in ${path} (${range})${reason}.`,
                'Use editor_replace_selection or editor_preview_edit so the diff is previewed and I approve it before it is applied.',
                'If the fix needs surrounding context, read it with the editor tools first. Summarize the change in this chat.',
                '',
                fenced(snippet),
            ].join('\n'),
        };
    }

    if (mode === 'docs') {
        return {
            mode,
            path,
            message: [
                `Propose documentation for the selected code in ${path} (${range}).`,
                'Show the suggested change in this chat. Do not modify files until I ask.',
                '',
                fenced(snippet),
            ].join('\n'),
        };
    }

    return {
        mode,
        path,
        message: [
            `Explain the selected code in ${path} (${range}) in this chat.`,
            'Cover what it does, edge cases and risks. Do not modify files.',
            '',
            fenced(snippet),
        ].join('\n'),
    };
};
