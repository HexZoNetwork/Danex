import React, { useEffect, useRef, useState } from 'react';
import * as eslint from 'eslint-linter-browserify';
import getFileContents from '@/api/server/files/getFileContents';
import http, { httpErrorToHuman } from '@/api/http';
import SpinnerOverlay from '@/components/elements/SpinnerOverlay';
import ProjectSearch from './ProjectSearch';
import { guardedSave, EditSource } from './saveGuard';
import { configDiagnostics } from './configDiagnostics';
import { EditorTab, EditorTabs } from './editorTabs';
import FileManagerBreadcrumbs from '@/components/server/files/FileManagerBreadcrumbs';
import { useHistory, useLocation, useParams } from 'react-router';
import FileNameModal from '@/components/server/files/FileNameModal';
import Can from '@/components/elements/Can';
import FlashMessageRender from '@/components/FlashMessageRender';
import PageContentBlock from '@/components/elements/PageContentBlock';
import tw from 'twin.macro';
import styled from 'styled-components/macro';
import Button from '@/components/elements/Button';
import Select from '@/components/elements/Select';
import modes from '@/modes';
import useFlash from '@/plugins/useFlash';
import { ServerContext } from '@/state/server';
import ErrorBoundary from '@/components/elements/ErrorBoundary';
import { encodePathSegments, hashToPath } from '@/helpers';
import { basename, dirname, join } from 'pathe';
import CodemirrorEditor, { EditorApi, EditorPosition } from '@/components/elements/CodemirrorEditor';
import DiffReviewModal, { DiffHunk } from '@/components/server/files/DiffReviewModal';
import { FontAwesomeIcon } from '@fortawesome/react-fontawesome';
import {
    faChevronDown,
    faChevronRight,
    faEllipsisH,
    faFileAlt,
    faExclamationTriangle,
    faFolder,
    faFolderOpen,
    faTerminal,
    faTimes,
} from '@fortawesome/free-solid-svg-icons';
import Console from '@/components/server/console/Console';
import PowerButtons from '@/components/server/console/PowerButtons';

type QuickFile = {
    name: string;
    isFile: boolean;
};

type BubblePanel = 'files' | 'console';
type BottomDockPanel = 'problems' | BubblePanel;
type ResizeTarget = 'files' | 'console' | null;
type BubblePosition = { x: number; y: number };
type BubbleDrag = { panel: BubblePanel; offsetX: number; offsetY: number; startX: number; startY: number; moved: boolean };
type DirectoryFiles = Record<string, QuickFile[]>;
type LoadingMap = Record<string, boolean>;
type OpenMap = Record<string, boolean>;
type ProblemSeverity = 'error' | 'warning' | 'info';
type Problem = { file: string; line: number; severity: ProblemSeverity; message: string };
const clamp = (value: number, min: number, max: number) => Math.min(Math.max(value, min), max);
const isMarkdownMode = (file: string, mode: string) => /(?:^|\.)(md|markdown|mdown|mkdn)$/i.test(file) || mode === 'text/markdown';

type Draft = { content: string; savedAt: number };
type AiEditPreview = { path: string | null; content?: string; hunks?: DiffHunk[]; summary?: string };

const DRAFT_PREFIX = 'danex:file-draft:';
const draftStorageKey = (uuid: string, path: string) => `${DRAFT_PREFIX}${uuid}:${path}`;

const readDraft = (uuid: string, path: string): Draft | null => {
    try {
        const raw = localStorage.getItem(draftStorageKey(uuid, path));
        if (!raw) return null;
        const parsed = JSON.parse(raw) as Partial<Draft>;
        if (typeof parsed.content !== 'string') return null;
        return { content: parsed.content, savedAt: typeof parsed.savedAt === 'number' ? parsed.savedAt : Date.now() };
    } catch {
        return null;
    }
};

const writeDraft = (uuid: string, path: string, content: string) => {
    try {
        localStorage.setItem(draftStorageKey(uuid, path), JSON.stringify({ content, savedAt: Date.now() }));
    } catch {
        return;
    }
};

const clearDraft = (uuid: string, path: string) => {
    try {
        localStorage.removeItem(draftStorageKey(uuid, path));
    } catch {
        return;
    }
};

const clampPosition = (position: EditorPosition, content: string): EditorPosition => {
    const lines = content.split('\n');
    const line = clamp(position.line, 0, Math.max(0, lines.length - 1));
    const ch = clamp(position.ch, 0, lines[line]?.length ?? 0);
    return { line, ch };
};

const positionOffset = (content: string, position: EditorPosition) => {
    const lines = content.split('\n');
    let offset = 0;
    for (let index = 0; index < position.line && index < lines.length; index++) {
        offset += lines[index].length + 1;
    }
    return Math.min(offset + position.ch, content.length);
};

const applyHunks = (content: string, hunks: DiffHunk[]): string => {
    let next = content;
    const ordered = [...hunks].sort((left, right) => right.from.line - left.from.line || right.from.ch - left.from.ch);
    ordered.forEach((hunk) => {
        const from = clampPosition(hunk.from, next);
        const to = clampPosition(hunk.to, next);
        const start = positionOffset(next, from);
        const end = positionOffset(next, to);
        next = next.slice(0, start) + hunk.text + next.slice(Math.max(start, end));
    });

    return next;
};

const isEditorPosition = (value: unknown): value is EditorPosition => {
    if (!value || typeof value !== 'object') return false;
    const position = value as Record<string, unknown>;
    return typeof position.line === 'number' && typeof position.ch === 'number';
};

const isDiffHunk = (value: unknown): value is DiffHunk => {
    if (!value || typeof value !== 'object') return false;
    const hunk = value as Record<string, unknown>;
    return isEditorPosition(hunk.from) && isEditorPosition(hunk.to) && typeof hunk.text === 'string';
};

const parseAiEdit = (value: unknown): AiEditPreview | null => {
    let payload = value;
    if (typeof payload === 'string') {
        try {
            payload = JSON.parse(payload);
        } catch {
            return null;
        }
    }
    if (!payload || typeof payload !== 'object') return null;

    const record = payload as Record<string, unknown>;
    const hunks = Array.isArray(record.hunks) ? record.hunks.filter(isDiffHunk) : undefined;
    const content = typeof record.content === 'string' ? record.content : undefined;
    if (content === undefined && !hunks?.length) return null;

    return {
        path: typeof record.path === 'string' ? record.path : null,
        content,
        hunks,
        summary: typeof record.summary === 'string' ? record.summary : undefined,
    };
};

const applyAiEdit = (current: string, edit: AiEditPreview) =>
    edit.hunks?.length ? applyHunks(current, edit.hunks) : edit.content ?? current;

const lineFromJsonError = (content: string, message: string) => {
    const position = message.match(/position (\d+)/i)?.[1];
    if (!position) return 1;

    return content.slice(0, Number(position)).split('\n').length;
};

const isJavaScriptMode = (file: string, mode: string) =>
    /\.(?:js|cjs|mjs)$/i.test(file) || mode === 'application/javascript' || mode === 'text/javascript';

const eslintLinter = new eslint.Linter();
const eslintGlobals = [
    'Array', 'ArrayBuffer', 'Atomics', 'BigInt', 'BigInt64Array', 'BigUint64Array', 'Boolean', 'Buffer',
    'DataView', 'Date', 'Error', 'EvalError', 'Float32Array', 'Float64Array', 'Function', 'Infinity', 'Int16Array',
    'Int32Array', 'Int8Array', 'Intl', 'JSON', 'Map', 'Math', 'NaN', 'Number', 'Object', 'Promise', 'Proxy',
    'RangeError', 'Reflect', 'RegExp', 'Set', 'String', 'Symbol', 'SyntaxError', 'TypeError', 'URIError',
    'Uint16Array', 'Uint32Array', 'Uint8Array', 'Uint8ClampedArray', 'WeakMap', 'WeakSet', 'WebAssembly',
    'clearInterval', 'clearTimeout', 'console', 'document', 'exports', 'fetch', 'global', 'globalThis', 'localStorage',
    'module', 'navigator', 'process', 'require', 'sessionStorage', 'setInterval', 'setTimeout', 'URL', 'URLSearchParams',
    'window', 'parseFloat', 'parseInt', 'decodeURI', 'decodeURIComponent', 'encodeURI', 'encodeURIComponent',
    'isFinite', 'isNaN',
].reduce<Record<string, 'readonly'>>((globals, name) => ({ ...globals, [name]: 'readonly' }), {});

const javascriptSourceType = (file: string) => /\.cjs$/i.test(file) ? 'commonjs' : 'module';

const eslintConfigForFile = (file: string) => ({
    languageOptions: {
        ecmaVersion: 'latest' as const,
        sourceType: javascriptSourceType(file) as 'module' | 'commonjs',
        globals: eslintGlobals,
        parserOptions: {
            ecmaFeatures: {
                jsx: true,
            },
        },
    },
    rules: {
        'constructor-super': 2,
        'for-direction': 2,
        'getter-return': 2,
        'no-async-promise-executor': 2,
        'no-class-assign': 2,
        'no-compare-neg-zero': 2,
        'no-cond-assign': 2,
        'no-const-assign': 2,
        'no-constant-binary-expression': 2,
        'no-constant-condition': 2,
        'no-control-regex': 2,
        'no-debugger': 1,
        'no-dupe-args': 2,
        'no-dupe-class-members': 2,
        'no-dupe-else-if': 2,
        'no-dupe-keys': 2,
        'no-duplicate-case': 2,
        'no-empty-character-class': 2,
        'no-empty-pattern': 2,
        'no-ex-assign': 2,
        'no-extra-boolean-cast': 2,
        'no-fallthrough': 2,
        'no-func-assign': 2,
        'no-import-assign': 2,
        'no-inner-declarations': 2,
        'no-invalid-regexp': 2,
        'no-irregular-whitespace': 2,
        'no-loss-of-precision': 2,
        'no-misleading-character-class': 2,
        'no-new-native-nonconstructor': 2,
        'no-obj-calls': 2,
        'no-prototype-builtins': 2,
        'no-redeclare': 2,
        'no-regex-spaces': 2,
        'no-self-assign': 2,
        'no-setter-return': 2,
        'no-shadow-restricted-names': 2,
        'no-sparse-arrays': 2,
        'no-this-before-super': 2,
        'no-undef': 2,
        'no-unexpected-multiline': 2,
        'no-unreachable': 2,
        'no-unsafe-finally': 2,
        'no-unsafe-negation': 2,
        'no-unsafe-optional-chaining': 2,
        'no-unused-labels': 2,
        'no-useless-backreference': 2,
        'require-yield': 2,
        'use-isnan': 2,
        'valid-typeof': 2,
    },
});

const parseJavaScriptProblems = (file: string, content: string): Problem[] => {
    try {
        return eslintLinter.verify(content, eslintConfigForFile(file) as any, { filename: file })
            .filter((message) => message.severity > 0)
            .map((message) => ({
                file,
                line: message.line || 1,
                severity: message.severity === 2 ? 'error' : 'warning',
                message: message.ruleId ? `${message.ruleId}: ${message.message}` : message.message,
            }));
    } catch (error) {
        return [{
            file,
            line: 1,
            severity: 'error',
            message: error instanceof Error ? error.message : 'ESLint failed to parse this JavaScript file',
        }];
    }
};

const parseSyntaxProblems = (file: string, content: string, mode: string): Problem[] => {
    if (!file || isMarkdownMode(file, mode)) return [];

    const trimmed = content.trim();
    if (!trimmed) return [];

    if (mode === 'application/json' || /\.(json|mcmeta|lock)$/i.test(file)) {
        try {
            JSON.parse(trimmed);
            return [];
        } catch (error) {
            return [{
                file,
                line: lineFromJsonError(content, error instanceof Error ? error.message : ''),
                severity: 'error',
                message: error instanceof Error ? error.message : 'Invalid JSON syntax',
            }];
        }
    }

    if (isJavaScriptMode(file, mode)) {
        return parseJavaScriptProblems(file, content);
    }

    return [];
};

const nudgeLayoutEngines = () => {
    if (typeof window === 'undefined') return;
    window.requestAnimationFrame(() => window.dispatchEvent(new Event('resize')));
};

const DockTabButton = styled.button<{ active?: boolean }>`
    position: relative;
    display: inline-flex;
    height: 3rem;
    width: 3rem;
    align-items: center;
    justify-content: center;
    border: 1px solid ${({ active }) => active ? 'var(--el7-accent)' : 'rgba(242, 238, 230, 0.16)'};
    border-radius: 10px;
    padding: 0;
    background: ${({ active }) => active ? 'var(--el7-accent)' : 'var(--el7-surface-strong)'};
    color: ${({ active }) => active ? '#0a0908' : '#d8d2c7'};
    box-shadow: 0 6px 16px rgba(0, 0, 0, 0.3);
    cursor: grab;
    transition: transform 140ms ease, border-color 140ms ease, background 140ms ease;

    &:hover {
        transform: translateX(-2px);
        border-color: rgba(242, 238, 230, 0.34);
    }

    &:active { cursor: grabbing; }
    &:focus { outline: none; }

    .dock-tab-icon {
        display: inline-flex;
        height: 1.65rem;
        width: 1.65rem;
        align-items: center;
        justify-content: center;
        border-radius: 7px;
        background: transparent;
        color: inherit;
    }
`;

const DockTabGlyph = ({ icon }: { icon: any }) => (
    <span className={'dock-tab-icon'}><FontAwesomeIcon icon={icon} fixedWidth /></span>
);

const NavPill = ({ active, children, onClick }: { active: boolean; children: React.ReactNode; onClick: () => void }) => (
    <button
        type={'button'}
        className={'editor-dock-pill'}
        css={tw`relative rounded-md px-3 py-1 text-2xs font-semibold tracking-wide transition-colors duration-150 focus:outline-none`}
        style={{
            background: active ? 'rgba(242, 238, 230, 0.22)' : 'rgba(24, 22, 19, 0.86)',
            border: `1px solid ${active ? 'rgba(176, 170, 160, 0.58)' : 'rgba(242, 238, 230, 0.18)'}`,
            color: active ? '#f2eee6' : '#b0aaa0',
            boxShadow: active ? 'inset 0 -2px 0 rgba(176, 170, 160, 0.72)' : 'none',
        }}
        onClick={onClick}
    >
        {children}
    </button>
);

const Panel = ({
    title,
    children,
    actions,
    compact = false,
}: {
    title: string;
    children: React.ReactNode;
    actions?: React.ReactNode;
    compact?: boolean;
}) => (
    <div
        css={tw`flex min-h-0 flex-col overflow-hidden rounded-lg border transition-all duration-150 ease-out`}
        style={{
            height: compact ? '100%' : 'calc(100vh - 15.5rem)',
            maxHeight: compact ? undefined : '42rem',
            background: '#12110f',
            borderColor: 'rgba(242, 238, 230, 0.14)',
        }}
    >
        <div css={tw`flex items-center justify-between border-b px-3 py-2`} style={{ borderColor: 'rgba(242, 238, 230, 0.14)', background: '#181613' }}>
            <p css={tw`text-2xs font-semibold tracking-wide`} style={{ color: '#b0aaa0' }}>{title}</p>
            {actions || <span css={tw`h-1.5 w-1.5 rounded-full`} style={{ background: '#e8e2d6' }} />}
        </div>
        {children}
    </div>
);

const sortQuickFiles = (files: QuickFile[]) =>
    [...files]
        .sort((a, b) => a.name.localeCompare(b.name))
        .sort((a, b) => (a.isFile === b.isFile ? 0 : a.isFile ? 1 : -1));

const QuickExplorer = ({
    uuid,
    openFile,
    currentPath,
    onOpenSplit,
    actions,
}: {
    uuid: string;
    openFile: (path: string) => void;
    currentPath: string;
    onOpenSplit: (path: string) => void;
    actions?: React.ReactNode;
}) => {
    const [rootDirectory, setRootDirectory] = useState(dirname(currentPath || '/'));
    const [directoryFiles, setDirectoryFiles] = useState<DirectoryFiles>({});
    const [loading, setLoading] = useState<LoadingMap>({});
    const [open, setOpen] = useState<OpenMap>({});
    const [error, setError] = useState('');
    const [reloadKey, setReloadKey] = useState(0);

    const loadDirectory = (path: string) => {
        setLoading((state) => ({ ...state, [path]: true }));
        setError('');

        return http.get(`/api/client/servers/${uuid}/files/list`, { params: { directory: path } })
            .then(({ data }) => {
                const rows = (data?.data || []) as Array<{ attributes?: any }>;
                const files = rows.map((row) => {
                    const attributes = row.attributes || row;
                    return {
                        name: String(attributes.name || ''),
                        isFile: String(attributes.mode || '').startsWith('-') || attributes.is_file === true || attributes.isFile === true,
                    };
                }).filter((file) => file.name.length > 0);

                setDirectoryFiles((state) => ({ ...state, [path]: files }));
            })
            .catch((error) => setError(httpErrorToHuman(error)))
            .then(() => setLoading((state) => ({ ...state, [path]: false })));
    };

    useEffect(() => {
        const nextRoot = dirname(currentPath || '/');
        setRootDirectory(nextRoot);
        setOpen((state) => ({ ...state, [nextRoot]: true }));
        loadDirectory(nextRoot);
    }, [currentPath, reloadKey]);

    useEffect(() => {
        setOpen((state) => ({ ...state, [rootDirectory]: true }));
        if (!directoryFiles[rootDirectory] && !loading[rootDirectory]) {
            loadDirectory(rootDirectory);
        }
    }, [rootDirectory]);

    const currentName = currentPath.split('/').filter(Boolean).pop();
    const fullPath = (directory: string, name: string) => join(directory, name);

    const toggleDirectory = (path: string) => {
        const next = !open[path];
        setOpen((state) => ({ ...state, [path]: next }));
        if (next && !directoryFiles[path]) {
            loadDirectory(path);
        }
    };

    const renamePath = (path: string, isFile: boolean) => {
        const name = basename(path);
        const next = window.prompt(`Rename ${isFile ? 'file' : 'folder'}`, name)?.trim();
        if (!next || next === name || next.includes('/')) return;

        const root = dirname(path);
        http.put(`/api/client/servers/${uuid}/files/rename`, { root, files: [{ from: name, to: next }] })
            .then(() => {
                if (isFile) {
                    if (path === currentPath) {
                        openFile(join(root, next));
                    }
                }
                setReloadKey((key) => key + 1);
                loadDirectory(root);
            })
            .catch((error) => setError(httpErrorToHuman(error)));
    };

    const moveFileToFolder = (fromPath: string, folderPath: string) => {
        if (!fromPath || fromPath === folderPath || dirname(fromPath) === folderPath) return;

        const root = dirname(fromPath);
        const name = basename(fromPath);
        const target = join(folderPath, name);

        http.put(`/api/client/servers/${uuid}/files/rename`, { root, files: [{ from: name, to: target }] })
            .then(() => {
                loadDirectory(root);
                loadDirectory(folderPath);
                if (fromPath === currentPath) {
                    openFile(target);
                }
            })
            .catch((error) => setError(httpErrorToHuman(error)));
    };

    const renderDirectory = (directory: string, depth = 0): React.ReactNode => {
        const rows = sortQuickFiles(directoryFiles[directory] || []);
        const indent = depth * 12;

        return (
            <div key={directory}>
                {loading[directory] && <p css={tw`px-3 py-2 text-xs text-neutral-500`}>Loading folder...</p>}
                {rows.map((file, index) => {
                    const path = fullPath(directory, file.name);
                    const isCurrent = file.isFile && file.name === currentName && dirname(currentPath) === directory;
                    const isOpen = !!open[path];

                    return (
                        <div key={`${path}_${index}`}>
                            <div
                                className={'group'}
                                draggable={file.isFile}
                                onDragStart={(event) => {
                                    if (!file.isFile) return;
                                    event.dataTransfer.setData('text/plain', path);
                                    event.dataTransfer.effectAllowed = 'copyMove';
                                }}
                                onDragOver={(event) => {
                                    if (!file.isFile) {
                                        event.preventDefault();
                                        event.dataTransfer.dropEffect = 'move';
                                    }
                                }}
                                onDrop={(event) => {
                                    if (file.isFile) return;
                                    event.preventDefault();
                                    moveFileToFolder(event.dataTransfer.getData('text/plain'), path);
                                }}
                                css={tw`flex items-center gap-1 rounded-full px-2 py-1.5 text-xs transition-all duration-200 hover:translate-x-1 hover:bg-neutral-900 hover:text-neutral-100`}
                                style={{
                                    paddingLeft: `${10 + indent}px`,
                                    color: isCurrent ? '#d8d2c7' : '#b0aaa0',
                                    background: isCurrent ? 'rgba(242, 238, 230, 0.16)' : 'rgba(242, 238, 230, 0.015)',
                                }}
                            >
                                <button
                                    type={'button'}
                                    css={tw`flex min-w-0 flex-1 items-center gap-2 text-left focus:outline-none`}
                                    onClick={() => file.isFile ? openFile(path) : toggleDirectory(path)}
                                >
                                    <span css={tw`w-4 flex-shrink-0 text-neutral-600`}>
                                        {file.isFile ? '├─' : <FontAwesomeIcon icon={isOpen ? faChevronDown : faChevronRight} fixedWidth />}
                                    </span>
                                    <FontAwesomeIcon icon={file.isFile ? faFileAlt : isOpen ? faFolderOpen : faFolder} fixedWidth />
                                    <span css={tw`truncate`}>{file.name}</span>
                                </button>
                                {file.isFile && (
                                    <button type='button' title='Open in split' aria-label={`Split ${path}`} onClick={() => onOpenSplit(path)}>◫</button>
                                )}
                                <button
                                    type={'button'}
                                    css={tw`flex-shrink-0 rounded-full px-2 py-1 text-neutral-500 opacity-0 transition-all duration-150 hover:bg-black hover:bg-opacity-30 hover:text-neutral-100 group-hover:opacity-100 focus:opacity-100 focus:outline-none`}
                                    onClick={(event) => {
                                        event.preventDefault();
                                        event.stopPropagation();
                                        renamePath(path, file.isFile);
                                    }}
                                    title={'Rename'}
                                >
                                    <FontAwesomeIcon icon={faEllipsisH} />
                                </button>
                            </div>
                            {!file.isFile && isOpen && renderDirectory(path, depth + 1)}
                        </div>
                    );
                })}
                {!loading[directory] && rows.length === 0 && <p css={tw`px-3 py-2 text-xs text-neutral-500`}>Folder kosong.</p>}
            </div>
        );
    };

    return (
        <Panel title={'Explorer'} actions={actions} compact>
            <button
                type={'button'}
                css={tw`mx-3 mt-3 rounded-full border px-3 py-2 text-left text-2xs text-neutral-400 transition hover:text-neutral-100`}
                style={{ background: '#0a0908', borderColor: 'rgba(242, 238, 230, 0.18)' }}
                onClick={() => toggleDirectory(rootDirectory)}
            >
                /home/container{rootDirectory === '/' ? '' : rootDirectory}
            </button>
            <div css={tw`min-h-0 flex-1 overflow-y-auto p-3`}>
                {!!error && <p css={tw`mb-2 rounded-2xl px-3 py-2 text-xs text-neutral-300`} style={{ background: 'rgba(216, 195, 184, 0.1)' }}>{error}</p>}
                {rootDirectory !== '/' && (
                    <button
                        type={'button'}
                        css={tw`mb-1 flex w-full items-center gap-2 rounded-full px-3 py-2 text-left text-xs text-neutral-400 transition-all duration-200 hover:bg-neutral-900 hover:text-neutral-100`}
                        onClick={() => setRootDirectory(dirname(rootDirectory))}
                    >
                        <span css={tw`text-neutral-600`}>└</span>
                        <FontAwesomeIcon icon={faFolderOpen} fixedWidth />
                        <span>..</span>
                    </button>
                )}
                {renderDirectory(rootDirectory)}
            </div>
        </Panel>
    );
};

const QuickConsole = ({ actions }: { actions?: React.ReactNode }) => (
    <Panel title={'Console'} actions={actions} compact>
        <div css={tw`min-h-0 flex-1 overflow-hidden p-3 pb-2`}>
            <div css={tw`h-full overflow-hidden rounded-lg`}>
                <Console />
            </div>
        </div>
        <PowerButtons className={'grid grid-cols-3 gap-2 border-t p-3'} />
    </Panel>
);

const ProblemList = ({ problems, onProblemClick }: { problems: Problem[]; onProblemClick: (problem: Problem) => void }) => (
    <div css={tw`h-full min-h-0 flex-1 overflow-y-auto px-2 py-2`}>
        {problems.length === 0 ? (
            <div css={tw`flex h-full flex-col items-center justify-center text-center text-sm text-neutral-500`}>
                <FontAwesomeIcon icon={faExclamationTriangle} css={tw`mb-3 text-2xl`} style={{ color: '#b1aca3' }} />
                <p css={tw`font-semibold text-neutral-300`}>No Problems</p>
                <p css={tw`mt-1 max-w-md text-xs`}>Syntax issues from the currently open code file will appear here.</p>
            </div>
        ) : (
            <div css={tw`space-y-1`}>
                {problems.map((problem, index) => (
                    <button
                        key={`${problem.file}:${problem.line}:${index}`}
                        type={'button'}
                        css={tw`flex w-full items-start gap-3 rounded-2xl px-3 py-2 text-left text-xs transition-all duration-150 hover:bg-neutral-900 hover:text-neutral-100 focus:outline-none`}
                        style={{ color: problem.severity === 'error' ? '#d8d2c7' : problem.severity === 'warning' ? '#d8d2c7' : '#d8d2c7' }}
                        onClick={() => onProblemClick(problem)}
                    >
                        <span css={tw`mt-0.5 h-2 w-2 flex-shrink-0 rounded-full`} style={{ background: problem.severity === 'error' ? '#d8c3b8' : problem.severity === 'warning' ? '#b0aaa0' : '#a09c94' }} />
                        <span css={tw`min-w-0 flex-1`}>
                            <span css={tw`block truncate font-semibold text-neutral-200`}>{problem.file}</span>
                            <span css={tw`block text-neutral-400`}>Line {problem.line} · {problem.message}</span>
                        </span>
                    </button>
                ))}
            </div>
        )}
    </div>
);


const draftPath = (tab: EditorTab) => tab.isNew ? `new:${tab.path}` : tab.path;
const bindContent = () => undefined;

export default function FileEditContainer() {
    const uuid = ServerContext.useStoreState((state) => state.server.data!.uuid);
    return <Workspace key={uuid} uuid={uuid} />;
}

const Workspace = ({ uuid }: { uuid: string }) => {
    const { action } = useParams<{ action: 'new' | string }>();
    const [aiPreview, setAiPreview] = useState<AiEditPreview | null>(null);
    const [modalVisible, setModalVisible] = useState(false);
    const [minimizedPanes, setMinimizedPanes] = useState<Record<BubblePanel, boolean>>({ files: false, console: false });
    const [dockedPanes, setDockedPanes] = useState<Record<BubblePanel, boolean>>({ files: false, console: false });
    const [activeDockPanel, setActiveDockPanel] = useState<BottomDockPanel>('problems');
    const [bottomDockOpen, setBottomDockOpen] = useState(false);
    const [filePaneWidth, setFilePaneWidth] = useState(250);
    const [consolePaneWidth, setConsolePaneWidth] = useState(330);
    const [resizeTarget, setResizeTarget] = useState<ResizeTarget>(null);
    const [isDesktop, setIsDesktop] = useState(() => typeof window !== 'undefined' && window.innerWidth >= 1024);
    const aiPaths = useRef(new Set<string>());
    const [bubblePositions, setBubblePositions] = useState<Record<BubblePanel, BubblePosition>>(() => {
        const width = typeof window === 'undefined' ? 1280 : window.innerWidth;
        const height = typeof window === 'undefined' ? 720 : window.innerHeight;

        return {
            files: { x: width - 76, y: Math.round(height / 2) - 44 },
            console: { x: width - 76, y: Math.round(height / 2) + 12 },
        };
    });
    const [bubbleDrag, setBubbleDrag] = useState<BubbleDrag | null>(null);

    const history = useHistory();
    const { hash } = useLocation();

    const id = ServerContext.useStoreState((state) => state.server.data!.id);
    const setDirectory = ServerContext.useStoreActions((actions) => actions.files.setDirectory);
    const { addError, clearFlashes } = useFlash();
    const bubbleLayerRef = useRef<HTMLDivElement>(null);
    const bottomDockRef = useRef<HTMLDivElement>(null);
    const suppressBubbleClick = useRef(false);

    const routePath = join('/', hashToPath(hash) || '/');
    const [tabs] = useState(() => new EditorTabs(routePath, action === 'new'));
    const [, render] = React.useReducer((version: number) => version + 1, 0);
    const active = tabs.active;
    const { path: currentPath, cursor, mode, content, dirty, editorApiRef, offer: draftOffer } = active;
    const dirtyRef = useRef(false);
    dirtyRef.current = tabs.items.some((tab) => tab.dirty || tab.saving);
    const mounted = useRef(true);
    const pendingCreates = useRef(new Set<string>());
    const timers = useRef(new Map<EditorTab, number>());
    const route = `/server/${id}/files`;
    const setMode = (next: string) => { active.mode = next; render(); };
    const problems = React.useMemo<Problem[]>(() => active.status !== 'ready' ? [] : [
        ...(/\.json$/i.test(currentPath) && content.length <= 512 * 1024 ? [] : parseSyntaxProblems(currentPath, content, mode)),
        ...configDiagnostics(currentPath, content).map((issue): Problem => ({ ...issue, file: currentPath, severity: 'warning' })),
    ], [currentPath, content, mode, active.status]);

    const flushDraft = (tab: EditorTab) => {
        window.clearTimeout(timers.current.get(tab));
        timers.current.delete(tab);
        if (tab.offer || tab.status !== 'ready') return;
        if (tab.draft === null) clearDraft(uuid, draftPath(tab));
        else writeDraft(uuid, draftPath(tab), tab.draft);
    };
    const edit = (tab: EditorTab, next: string) => {
        if (next === tab.content || !tabs.items.includes(tab)) return;
        tab.edit(next);
        window.clearTimeout(timers.current.get(tab));
        if (!tab.dirty) flushDraft(tab);
        else timers.current.set(tab, window.setTimeout(() => flushDraft(tab), 600));
        render();
    };
    const replace = (tab: EditorTab, next: string) => {
        const api = tab.editorApiRef.current;
        if (api) {
            const lines = api.get().split('\n');
            const line = lines.length - 1;
            api.replaceRange(next, { line: 0, ch: 0 }, { line, ch: lines[line].length });
        }
        edit(tab, api?.get() ?? next);
    };
    const load = async (tab: EditorTab) => {
        if (tab.status !== 'idle' && tab.status !== 'error') return;
        tab.status = 'loading';
        render();
        try {
            const value = tab.isNew ? '' : await getFileContents(uuid, tab.path);
            if (!mounted.current || !tabs.items.includes(tab)) return;
            const draft = readDraft(uuid, draftPath(tab));
            tab.load(value, draft);
            if (draft && !tab.offer) clearDraft(uuid, draftPath(tab));
        } catch (error) {
            if (!mounted.current || !tabs.items.includes(tab)) return;
            tab.error = httpErrorToHuman(error);
            tab.status = 'error';
        }
        render();
    };
    const activate = (tab: EditorTab, replaceRoute = false) => {
        tabs.active = tab;
        setModalVisible(false);
        setAiPreview(null);
        const url = `${route}/${tab.isNew ? 'new' : 'edit'}#${encodePathSegments(tab.path)}`;
        if (history.location.pathname + history.location.hash !== url) {
            if (replaceRoute) history.replace(url);
            else history.push(url);
        }
        render();
        nudgeLayoutEngines();
    };
    const open = (path: string, split = false, line?: number, isNew = false) => {
        if (pendingCreates.current.has(path)) return;
        const tab = tabs.open(path, split, isNew);
        tab.jump = line;
        activate(tab);
        if (line && tab.editorApiRef.current) {
            tab.editorApiRef.current.setCursor({ line: line - 1, ch: 0 });
            tab.jump = undefined;
        }
        void load(tab);
    };
    const openSplitEditor = (path: string) => open(path, true);
    const jumpToProblem = (problem: Problem) => open(problem.file, false, problem.line, active.isNew);
    const close = (tab: EditorTab) => {
        if (tab.saving || (tab.dirty && !window.confirm(`Discard unsaved changes to ${tab.path}?`))) return;
        window.clearTimeout(timers.current.get(tab));
        timers.current.delete(tab);
        if (tab.dirty) clearDraft(uuid, draftPath(tab));
        tabs.close(tab);
        activate(tabs.active, true);
    };
    useEffect(() => {
        const tab = tabs.open(routePath, false, action === 'new');
        setDirectory(tab.isNew ? tab.path : dirname(tab.path));
        setModalVisible(false);
        setAiPreview(null);
        void load(tab);
        render();
        nudgeLayoutEngines();
    }, [routePath, action]);

    useEffect(() => {
        const onOpen = (event: Event) => {
            const detail = (event as CustomEvent).detail;
            if (typeof detail?.path !== 'string' || !detail.path.startsWith('/') || /[\\\x00-\x1f]/.test(detail.path)) return;
            if (detail.path.split('/').includes('..') || detail.path.endsWith('/')) return;
            open(join('/', detail.path), false, Number.isSafeInteger(detail.line) && detail.line > 0 ? detail.line : undefined);
        };
        const flush = () => Array.from(timers.current.keys()).forEach(flushDraft);
        const onBeforeUnload = (event: BeforeUnloadEvent) => {
            if (!dirtyRef.current) return;
            flush();
            event.preventDefault();
            event.returnValue = '';
        };
        const unblock = history.block((location): false | void => {
            if (!dirtyRef.current || location.pathname === `${route}/edit` || location.pathname === `${route}/new`) return;
            if (!window.confirm('Leave the editor with unsaved changes or pending saves?')) return false;
            flush();
        });
        window.addEventListener('danex:open', onOpen);
        window.addEventListener('beforeunload', onBeforeUnload);
        return () => {
            mounted.current = false;
            flush();
            unblock();
            window.removeEventListener('danex:open', onOpen);
            window.removeEventListener('beforeunload', onBeforeUnload);
        };
    }, [history, route]);

    const save = async (tab: EditorTab, name?: string, source?: EditSource) => {
        if (tab.saving || tab.status !== 'ready') return;
        if (tab.isNew && !name) return setModalVisible(true);
        const resolvedSource = source ?? (aiPaths.current.has(tab.path) ? 'ai' : 'editor');
        const path = name ? join('/', name) : tab.path;
        const creating = tab.isNew;
        const oldKey = draftPath(tab);
        if (creating && (pendingCreates.current.has(path) || tabs.items.some((item) => !item.isNew && item.path === path))) {
            return addError({ key: 'files:view', message: 'This file is already open.' });
        }
        if (creating) pendingCreates.current.add(path);
        clearFlashes('files:view');
        flushDraft(tab);
        try {
            const pending = tab.save(path, (target, base, next) => guardedSave(uuid, target, base, next, resolvedSource));
            render();
            await pending;
            if (!mounted.current) return;
            if (creating) clearDraft(uuid, oldKey);
            aiPaths.current.delete(tab.path);
            aiPaths.current.delete(oldKey);
            tab.offer = null;
            flushDraft(tab);
            if (creating && tabs.active === tab) activate(tab, true);
        } catch (error) {
            if (mounted.current) addError({ key: 'files:view', message: error instanceof Error ? error.message : httpErrorToHuman(error) });
        } finally {
            if (creating) pendingCreates.current.delete(path);
            if (mounted.current) render();
        }
    };
    const discardDraft = () => {
        clearDraft(uuid, draftPath(active));
        active.offer = null;
        render();
    };
    const restoreDraft = () => { if (draftOffer) replace(active, draftOffer.content); };
    const applyAiPreview = () => {
        if (aiPreview) {
            aiPaths.current.add(active.path);
            replace(active, applyAiEdit(active.content, aiPreview));
        }
        setAiPreview(null);
    };
    useEffect(() => {
        if (active.status !== 'ready') return;
        window.__HEX_AI_EDITOR__ = {
            filename: currentPath,
            get: () => editorApiRef.current?.get() ?? null,
            set: (next: string) => { aiPaths.current.add(active.path); replace(active, next); },
            save: () => { aiPaths.current.add(active.path); void save(active, undefined, 'ai'); },
            isDirty: () => active.dirty,
            selection: () => editorApiRef.current?.getSelection() ?? null,
            cursor: () => active.cursor,
            replaceRange: (text: string, from?: EditorPosition, to?: EditorPosition) => {
                editorApiRef.current?.replaceRange(text, from, to);
            },
            preview: (payload: unknown) => {
                const parsed = parseAiEdit(payload);
                if (!parsed) return false;
                setAiPreview(parsed);
                return true;
            },
        };
        window.dispatchEvent(new CustomEvent('danex:editor', { detail: { open: true, path: currentPath } }));
        return () => {
            delete window.__HEX_AI_EDITOR__;
            window.dispatchEvent(new CustomEvent('danex:editor', { detail: { open: false, path: currentPath } }));
        };
    }, [active, active.status, currentPath]);

    useEffect(() => {
        const onResize = () => {
            const desktop = window.innerWidth >= 1024;
            setIsDesktop(desktop);
        };

        onResize();
        window.addEventListener('resize', onResize);
        return () => window.removeEventListener('resize', onResize);
    }, []);

    useEffect(() => {
        if (!resizeTarget) return;

        const onMouseMove = (event: MouseEvent) => {
            if (resizeTarget === 'files') {
                setFilePaneWidth(clamp(event.clientX - 34, 220, 440));
                nudgeLayoutEngines();
                return;
            }

            setConsolePaneWidth(clamp(window.innerWidth - event.clientX - 66, 260, 520));
            nudgeLayoutEngines();
        };

        const onMouseUp = () => {
            setResizeTarget(null);
            nudgeLayoutEngines();
        };

        window.addEventListener('mousemove', onMouseMove);
        window.addEventListener('mouseup', onMouseUp);
        return () => {
            window.removeEventListener('mousemove', onMouseMove);
            window.removeEventListener('mouseup', onMouseUp);
        };
    }, [resizeTarget]);

    const minimizePane = (target: BubblePanel) => {
        setMinimizedPanes((state) => ({ ...state, [target]: true }));
        setDockedPanes((state) => ({ ...state, [target]: false }));
        setActiveDockPanel((panel) => (panel === target ? 'problems' : panel));
        nudgeLayoutEngines();
    };

    const dockPane = (target: BubblePanel) => {
        setDockedPanes((state) => ({ ...state, [target]: true }));
        setActiveDockPanel(target);
        setBottomDockOpen(true);
        nudgeLayoutEngines();
    };

    const restorePane = (target: BubblePanel) => {
        setMinimizedPanes((state) => ({ ...state, [target]: false }));
        setDockedPanes((state) => ({ ...state, [target]: false }));
        setActiveDockPanel((panel) => (panel === target ? 'problems' : panel));
        nudgeLayoutEngines();
    };

    useEffect(() => {
        const onConsole = () => {
            if (!isDesktop) {
                history.push(`/server/${id}/console`);
                return;
            }
            if (minimizedPanes.console) restorePane('console');
            else minimizePane('console');
        };
        window.addEventListener('danex:console', onConsole);
        return () => window.removeEventListener('danex:console', onConsole);
    }, [minimizedPanes.console, isDesktop, history, id]);

    useEffect(() => {
        if (!bubbleDrag) return;

        const onMouseMove = (event: MouseEvent) => {
            const layerRect = bubbleLayerRef.current?.getBoundingClientRect();
            const layerLeft = layerRect?.left || 0;
            const layerTop = layerRect?.top || 0;
            const layerWidth = layerRect?.width || window.innerWidth;
            const layerHeight = layerRect?.height || window.innerHeight;
            const nextX = clamp(event.clientX - layerLeft - bubbleDrag.offsetX, 12, layerWidth - 60);
            const nextY = clamp(event.clientY - layerTop - bubbleDrag.offsetY, 12, layerHeight - 60);
            const moved = bubbleDrag.moved || Math.abs(event.clientX - bubbleDrag.startX) > 4 || Math.abs(event.clientY - bubbleDrag.startY) > 4;

            setBubbleDrag((drag) => drag ? { ...drag, moved } : drag);
            setBubblePositions((positions) => ({ ...positions, [bubbleDrag.panel]: { x: nextX, y: nextY } }));
        };

        const onMouseUp = (event: MouseEvent) => {
            const dockRect = bottomDockRef.current?.getBoundingClientRect();
            const shouldDock = !!dockRect && event.clientX >= dockRect.left && event.clientX <= dockRect.right && event.clientY >= dockRect.top && event.clientY <= dockRect.bottom;

            if (bubbleDrag.moved || Math.abs(event.clientX - bubbleDrag.startX) > 4 || Math.abs(event.clientY - bubbleDrag.startY) > 4) {
                suppressBubbleClick.current = true;
                window.setTimeout(() => {
                    suppressBubbleClick.current = false;
                }, 0);
            }

            if (shouldDock) {
                dockPane(bubbleDrag.panel);
            }

            setBubbleDrag(null);
        };

        window.addEventListener('mousemove', onMouseMove);
        window.addEventListener('mouseup', onMouseUp);
        return () => {
            window.removeEventListener('mousemove', onMouseMove);
            window.removeEventListener('mouseup', onMouseUp);
        };
    }, [bubbleDrag]);

    const startBubbleDrag = (panel: BubblePanel, event: React.MouseEvent<HTMLButtonElement>) => {
        const rect = event.currentTarget.getBoundingClientRect();

        event.preventDefault();
        setBubbleDrag({
            panel,
            offsetX: event.clientX - rect.left,
            offsetY: event.clientY - rect.top,
            startX: event.clientX,
            startY: event.clientY,
            moved: false,
        });
    };

    const panelActions = (target: BubblePanel) => (
        <div css={tw`flex items-center gap-2`}>
            {isDesktop && (
                <button
                    type={'button'}
                    css={tw`relative rounded-full px-2 py-1 text-2xs font-bold tracking-wide transition hover:bg-primary-800 hover:bg-opacity-20 focus:outline-none`}
                    style={{ color: '#b0aaa0' }}
                    onClick={() => minimizePane(target)}
                >
                    Dock
                </button>
            )}
            <span css={tw`h-2 w-2 rounded-full`} style={{ background: 'rgba(176, 170, 160, 0.82)' }} />
        </div>
    );

    return (
        <PageContentBlock className={'danex-page-editor'}>
            <FlashMessageRender byKey={'files:view'} css={tw`mb-3 sm:mb-4`} />
            {draftOffer && (
                <div
                    css={tw`mb-4 flex flex-col gap-3 rounded-lg border px-4 py-3 sm:flex-row sm:items-center`}
                    style={{ background: '#141210', borderColor: 'rgba(200, 170, 110, 0.42)' }}
                >
                    <div css={tw`min-w-0 flex-1`}>
                        <p css={tw`text-sm text-neutral-200`}>An unsaved draft of this file was found on this device.</p>
                        <p css={tw`mt-0.5 text-2xs text-neutral-500`}>
                            Saved {new Date(draftOffer.savedAt).toLocaleString()}
                        </p>
                    </div>
                    <div css={tw`flex items-center gap-2`}>
                        <Button css={tw`rounded-full px-3 py-1.5 text-xs`} onClick={restoreDraft}>
                            Restore draft
                        </Button>
                        <button
                            type={'button'}
                            css={tw`rounded-full px-3 py-1.5 text-xs text-neutral-400 hover:text-neutral-100`}
                            onClick={discardDraft}
                        >
                            Discard
                        </button>
                    </div>
                </div>
            )}
            <ErrorBoundary>
                <div css={tw`mb-2 sm:mb-4 lg:hidden`}>
                    <FileManagerBreadcrumbs withinFileEditor isNewFile={action !== 'edit'} />
                </div>
            </ErrorBoundary>
            {hash.replace(/^#/, '').endsWith('.pteroignore') && (
                <div css={tw`mb-4 p-4 border-l-4 bg-neutral-900 rounded border-neutral-400`}>
                    <p css={tw`text-neutral-300 text-sm`}>
                        You&apos;re editing a <code css={tw`font-mono bg-black rounded py-px px-1`}>.pteroignore</code>{' '}
                        file. Any files or directories listed in here will be excluded from backups. Wildcards are
                        supported by using an asterisk (<code css={tw`font-mono bg-black rounded py-px px-1`}>*</code>).
                        You can negate a prior rule by prepending an exclamation point (
                        <code css={tw`font-mono bg-black rounded py-px px-1`}>!</code>).
                    </p>
                </div>
            )}
            <FileNameModal
                visible={modalVisible}
                onDismissed={() => setModalVisible(false)}
                onFileNamed={(name) => {
                    setModalVisible(false);
                    void save(active, name);
                }}
            />
            {aiPreview && (
                <DiffReviewModal
                    filename={aiPreview.path || currentPath || 'New file'}
                    summary={aiPreview.summary}
                    original={editorApiRef.current?.get() ?? content}
                    proposed={applyAiEdit(editorApiRef.current?.get() ?? content, aiPreview)}
                    onCancel={() => setAiPreview(null)}
                    onApply={applyAiPreview}
                />
            )}
                <div css={tw`relative min-h-0`}>
                    {isDesktop && (
                        <div ref={bubbleLayerRef} css={tw`pointer-events-none fixed inset-0 z-20 hidden lg:block`}>
                            {(['files', 'console'] as BubblePanel[])
                                .filter((panel) => minimizedPanes[panel] && !dockedPanes[panel])
                                .map((panel) => (
                                    <DockTabButton
                                        key={panel}
                                        type={'button'}
                                        active={bubbleDrag?.panel === panel}
                                        title={`${panel === 'files' ? 'Files' : 'Console'} — click to restore, drag onto Problems to dock`}
                                        style={{
                                            position: 'absolute',
                                            left: `${bubblePositions[panel].x}px`,
                                            top: `${bubblePositions[panel].y}px`,
                                            pointerEvents: 'auto',
                                            touchAction: 'none',
                                        }}
                                        onMouseDown={(event) => startBubbleDrag(panel, event)}
                                        onClick={() => {
                                            if (suppressBubbleClick.current) return;
                                            restorePane(panel);
                                        }}
                                    >
                                        <DockTabGlyph icon={panel === 'files' ? faFolderOpen : faTerminal} />
                                    </DockTabButton>
                                ))}
                        </div>
                    )}

                    <div
                        css={tw`min-w-0 overflow-hidden rounded-xl border`}
                        style={{ background: 'var(--el7-surface)', borderColor: 'var(--el7-border-soft)' }}
                    >
                        <div className={'editor-toolbar'} css={tw`flex flex-wrap items-center gap-2 border-b px-2 py-2`} style={{ borderColor: 'var(--el7-border-soft)', background: 'var(--el7-surface-strong)' }}>
                            <div className={'editor-tabs'} css={tw`flex min-w-0 flex-1 items-center gap-1 overflow-x-auto`}>
                                <span css={tw`mr-1 hidden flex-shrink-0 text-2xs uppercase tracking-wider text-neutral-500 sm:inline`}>
                                    Editor
                                </span>
                                {tabs.items.map((item) => (
                                    <div key={item.id} css={tw`flex flex-shrink-0 items-center gap-2 rounded-md border px-2 py-1 text-xs`}
                                        style={{
                                            borderColor: item === active ? 'var(--el7-accent)' : 'var(--el7-border-soft)',
                                            background: item === active ? 'rgba(242, 238, 230, 0.08)' : 'transparent',
                                        }}>
                                        <button type='button' title={item.path} aria-pressed={item === active}
                                            onClick={() => open(item.path, false, undefined, item.isNew)}>
                                            {item.isNew ? 'New file' : item.path}{item.dirty ? ' •' : ''}{item.saving ? ' Saving…' : ''}
                                        </button>
                                        {item !== tabs.primary && item !== tabs.secondary && (
                                            <button type='button' aria-label={`Split ${item.path}`} onClick={() => open(item.path, true, undefined, item.isNew)}>◫</button>
                                        )}
                                        {tabs.items.length > 1 && (
                                            <button type='button' disabled={item.saving} aria-label={`Close ${item.path}`} onClick={() => close(item)}>
                                                <FontAwesomeIcon icon={faTimes} />
                                            </button>
                                        )}
                                    </div>
                                ))}
                            </div>
                            <div className={'editor-controls'} css={tw`flex flex-wrap items-center justify-end gap-2`}>
                                <div css={tw`text-xs text-neutral-400`}>
                                    <ProjectSearch />
                                </div>
                                <div className={'editor-mode w-36 overflow-hidden rounded-md'}>
                                    <Select value={mode} onChange={(e) => setMode(e.currentTarget.value)}>
                                        {modes.map((mode) => (
                                            <option key={`${mode.name}_${mode.mime}`} value={mode.mime}>
                                                {mode.name}
                                            </option>
                                        ))}
                                    </Select>
                                </div>
                                {tabs.secondary && <button type='button' css={tw`text-xs text-neutral-400 hover:text-neutral-100`} onClick={() => {
                                    tabs.secondary = undefined;
                                    activate(tabs.primary);
                                }}>Unsplit</button>}
                                <button
                                    type={'button'}
                                    className={'hexai-editor-trigger rounded-md border px-3 text-xs text-neutral-200'}
                                    style={{ minHeight: '2.5rem', borderColor: 'var(--el7-border-soft)' }}
                                    onClick={() => window.dispatchEvent(new CustomEvent('hexai:open'))}
                                >
                                    HexAI
                                </button>
                                <Can action={active.isNew ? 'file.create' : 'file.update'}>
                                    <Button
                                        css={tw`min-h-[2.5rem] rounded-md px-3 py-1.5 text-xs`}
                                        disabled={active.saving || active.status !== 'ready'}
                                        onClick={() => save(active)}
                                    >
                                        {active.saving ? 'Saving…' : active.isNew ? 'Create File' : 'Save Content'}
                                    </Button>
                                </Can>
                            </div>
                        </div>

                        <div
                            css={tw`min-h-0 p-2`}
                            style={{
                                display: 'grid',
                                gridTemplateColumns: [
                                    isDesktop && !minimizedPanes.files ? `min(${filePaneWidth}px, 22vw)` : null,
                                    isDesktop && !minimizedPanes.files ? '10px' : null,
                                    'minmax(0, 1fr)',
                                    isDesktop && !minimizedPanes.console ? '10px' : null,
                                    isDesktop && !minimizedPanes.console ? `min(${consolePaneWidth}px, 26vw)` : null,
                                ]
                                    .filter(Boolean)
                                    .join(' '),
                                gap: 0,
                                alignItems: 'stretch',
                                gridTemplateRows: isDesktop ? 'minmax(0, 1fr)' : undefined,
                                height: isDesktop ? 'clamp(22rem, 56vh, 40rem)' : undefined,
                            }}
                        >
                            {isDesktop && !minimizedPanes.files && (
                                <div css={tw`min-h-0 min-w-0`}>
                                    <QuickExplorer
                                        uuid={uuid}
                                        openFile={(path) => open(path)}
                                        currentPath={currentPath}
                                        onOpenSplit={openSplitEditor}
                                        actions={panelActions('files')}
                                    />
                                </div>
                            )}
                            {isDesktop && !minimizedPanes.files && (
                                <button
                                    type={'button'}
                                    aria-label={'Resize file pane'}
                                    css={tw`mx-1 h-full rounded-full focus:outline-none`}
                                    style={{ cursor: 'col-resize', background: resizeTarget === 'files' ? 'rgba(176, 170, 160, 0.42)' : 'rgba(242, 238, 230, 0.12)' }}
                                    onMouseDown={(event) => {
                                        event.preventDefault();
                                        setResizeTarget('files');
                                    }}
                                />
                            )}

                            <div key='editor' css={tw`flex h-full min-h-0 min-w-0 flex-col`}>
                            {tabs.items.map((tab) => {
                                const absolutePath = tab.path;
                                const isActivePane = tab === active;
                                const visible = tab === tabs.primary || tab === tabs.secondary;
                                const focus = () => { if (tabs.active !== tab) activate(tab); };
                                return (
                                    <section key={tab.id} aria-label={absolutePath} onFocusCapture={focus} onMouseDown={focus}
                                        css={tw`relative min-w-0 overflow-hidden rounded border`}
                                        style={{ display: visible ? 'flex' : 'none', flexDirection: 'column',
                                            height: isDesktop ? (tabs.secondary ? '50%' : '100%') : tabs.secondary ? '34vh' : 'clamp(16rem, calc(100dvh - 25rem), 34rem)',
                                            order: tab === tabs.secondary ? 1 : 0,
                                            borderColor: isActivePane ? 'var(--el7-accent)' : 'var(--el7-border-soft)' }}>
                                        {tabs.secondary && <button type='button' onClick={focus} css={tw`block w-full flex-shrink-0 truncate px-2 text-left text-xs`}>{absolutePath}{tab.dirty ? ' •' : ''}</button>}
                                        {tab.status === 'error' ? <button type='button' onClick={() => load(tab)}>{tab.error} · Retry</button>
                                            : tab.status !== 'ready' ? <div css={tw`relative h-32`}><SpinnerOverlay visible /></div> : (
                                            <CodemirrorEditor
                                                style={{ flex: '1 1 0%', height: 'auto', minHeight: 0 }}
                                                filename={absolutePath}
                                                workspacePath={absolutePath}
                                                active={isActivePane}
                                                mode={tab.mode}
                                                jumpToLine={isActivePane ? tab.jump : undefined}
                                                initialContent={tab.content}
                                                fetchContent={bindContent}
                                                onModeChanged={(value) => { tab.mode = value; render(); }}
                                                onContentChanged={(text) => edit(tab, text)}
                                                onCursorChanged={(value) => { tab.cursor = value; if (tabs.active === tab) render(); }}
                                                onReady={(api: EditorApi | null) => { tab.editorApiRef.current = api; if (api) tab.jump = undefined; }}
                                                onContentSaved={() => save(tab)}
                                            />
                                        )}
                                    </section>
                                );
                            })}
                            </div>

                            {isDesktop && !minimizedPanes.console && (
                                <button
                                    type={'button'}
                                    aria-label={'Resize console pane'}
                                    css={tw`mx-1 h-full rounded-full focus:outline-none`}
                                    style={{ cursor: 'col-resize', background: resizeTarget === 'console' ? 'rgba(176, 170, 160, 0.42)' : 'rgba(242, 238, 230, 0.12)' }}
                                    onMouseDown={(event) => {
                                        event.preventDefault();
                                        setResizeTarget('console');
                                    }}
                                />
                            )}
                            {isDesktop && !minimizedPanes.console && (
                                <div css={tw`min-h-0 min-w-0`}>
                                    <QuickConsole actions={panelActions('console')} />
                                </div>
                            )}
                        </div>

                        <div
                            ref={bottomDockRef}
                            css={tw`mx-2 mb-2 flex min-h-0 flex-col`}
                        >
                            <div
                                css={tw`flex flex-wrap items-center gap-2 border-t px-1 py-1.5 text-2xs`}
                                style={{ borderColor: 'var(--el7-border-soft)' }}
                            >
                                <NavPill
                                    active={bottomDockOpen && activeDockPanel === 'problems'}
                                    onClick={() => {
                                        setActiveDockPanel('problems');
                                        setBottomDockOpen((open) => activeDockPanel === 'problems' ? !open : true);
                                    }}
                                >
                                    <FontAwesomeIcon icon={faExclamationTriangle} css={tw`mr-1`} />
                                    Problems <span css={tw`ml-1 text-neutral-500`}>{problems.length}</span>
                                </NavPill>
                                {dockedPanes.files && (
                                    <NavPill
                                        active={bottomDockOpen && activeDockPanel === 'files'}
                                        onClick={() => {
                                            setActiveDockPanel('files');
                                            setBottomDockOpen(true);
                                        }}
                                    >
                                        Files dock
                                    </NavPill>
                                )}
                                {dockedPanes.console && (
                                    <NavPill
                                        active={bottomDockOpen && activeDockPanel === 'console'}
                                        onClick={() => {
                                            setActiveDockPanel('console');
                                            setBottomDockOpen(true);
                                        }}
                                    >
                                        Console dock
                                    </NavPill>
                                )}
                                <span css={tw`ml-auto hidden tabular-nums text-neutral-500 lg:block`}>
                                    Ln {cursor.line}, Col {cursor.ch}
                                    {cursor.selectionLength > 0 ? ` · ${cursor.selectionLength} selected` : ''}
                                    {active.status === 'ready' ? (dirty ? ' · Unsaved' : ' · Saved') : ''}
                                </span>
                                <span css={tw`hidden text-neutral-600 md:block`}>Ctrl+S to save</span>
                            </div>
                            {bottomDockOpen && (
                                <div
                                    css={tw`mt-1 flex min-h-0 flex-col overflow-hidden rounded-lg border`}
                                    style={{
                                        height: activeDockPanel === 'console' && dockedPanes.console ? 'min(36rem, calc(100vh - 18rem))' : activeDockPanel === 'files' && dockedPanes.files ? '28rem' : '18rem',
                                        borderColor: bubbleDrag ? 'rgba(176, 170, 160, 0.52)' : 'var(--el7-border-soft)',
                                        background: '#0a0908',
                                    }}
                                >
                                    <div css={tw`min-h-0 flex-1 overflow-hidden`}>
                                        {activeDockPanel === 'files' && dockedPanes.files ? (
                                            <QuickExplorer
                                                uuid={uuid}
                                                openFile={(path) => open(path)}
                                                currentPath={currentPath}
                                                onOpenSplit={openSplitEditor}
                                                actions={panelActions('files')}
                                            />
                                        ) : activeDockPanel === 'console' && dockedPanes.console ? (
                                            <QuickConsole actions={panelActions('console')} />
                                        ) : (
                                            <ProblemList problems={problems} onProblemClick={jumpToProblem} />
                                        )}
                                    </div>
                                </div>
                            )}
                        </div>
                    </div>
                </div>
        </PageContentBlock>
    );
};
