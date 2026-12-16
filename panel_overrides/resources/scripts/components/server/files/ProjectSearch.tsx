import React, { useEffect, useRef, useState } from 'react';
import { createPortal } from 'react-dom';
import { FontAwesomeIcon } from '@fortawesome/react-fontawesome';
import { faSearch } from '@fortawesome/free-solid-svg-icons';
import { useHistory, useLocation } from 'react-router';
import http from '@/api/http';
import { ServerContext } from '@/state/server';
import { usePermissions } from '@/plugins/usePermissions';
import { Entry, Hit, searchProject } from './workspaceSearch';
import { openInEditor, shortcut } from './workspaceLinks';

type Mode = 'files' | 'content' | 'commands';
const titles = { files: 'Quick open', content: 'Search in files', commands: 'Command palette' };
const field = { background: '#0d0c0a', color: '#f2eee6', border: '1px solid rgba(242, 238, 230, 0.18)', padding: 8, borderRadius: 6, minWidth: 0, flex: 1 };
const button = { background: '#241f1a', color: '#e2cba1', border: '1px solid rgba(196, 168, 122, 0.32)', borderRadius: 6, padding: '6px 10px', cursor: 'pointer' };
const bar: React.CSSProperties = { display: 'flex', alignItems: 'center', gap: 10, flexWrap: 'wrap' };
export default function ProjectSearch() {
    const { uuid, id } = ServerContext.useStoreState((s) => s.server.data!);
    const [canList, canRead] = usePermissions(['file.read', 'file.read-content']);
    const history = useHistory();
    const { pathname } = useLocation();
    const editor = /\/files\/(edit|new)\/?$/.test(pathname);
    const [mode, setMode] = useState<Mode | null>(null);
    const [query, setQuery] = useState('');
    const [include, setInclude] = useState('');
    const [exclude, setExclude] = useState('.git, node_modules, vendor, .trash');
    const [regex, setRegex] = useState(false);
    const [hits, setHits] = useState<Hit[]>([]);
    const [status, setStatus] = useState('');
    const [busy, setBusy] = useState(false);
    const [index, setIndex] = useState(0);
    const active = useRef<AbortController | null>(null);
    const input = useRef<HTMLInputElement>(null);
    const debounce = useRef<number>();
    const cancel = () => {
        window.clearTimeout(debounce.current);
        active.current?.abort();
        active.current = null;
        setBusy(false);
        setStatus('Cancelled');
    };
    const reset = () => {
        cancel();
        setHits([]);
        setIndex(0);
        setStatus('');
    };
    const show = (next: Mode | null) => {
        reset();
        setQuery('');
        setMode(next);
        input.current?.focus();
    };
    useEffect(() => {
        if (!canList || !canRead) return;
        const key = (e: KeyboardEvent) => {
            const next = (e.ctrlKey || e.metaKey) && !e.altKey ? shortcut(e.key, e.shiftKey) : null;
            if (!next && !(mode && e.key === 'Escape')) return;
            e.preventDefault();
            e.stopPropagation();
            show(next);
        };
        window.addEventListener('keydown', key, true);
        return () => window.removeEventListener('keydown', key, true);
    }, [mode, canList, canRead]);
    useEffect(() => () => active.current?.abort(), [uuid, canList, canRead]);
    const search = async () => {
        if (!query || mode === 'commands') return;
        reset();
        const controller = new AbortController();
        active.current = controller;
        const { signal } = controller;
        setBusy(true);
        setStatus('Searching…');
        const base = `/api/client/servers/${uuid}/files`;
        try {
            const result = await searchProject(
                {
                    list: async (directory) => {
                        const { data } = await http.get(`${base}/list`, { params: { directory }, signal });
                        return data.data.map((row: { attributes: Entry }) => row.attributes);
                    },
                    read: async (file) =>
                        (
                            await http.get<string>(`${base}/contents`, {
                                params: { file },
                                signal,
                                responseType: 'text',
                                transformResponse: [(text: string) => text],
                            })
                        ).data,
                },
                { query, include, exclude, regex, content: mode === 'content' },
                signal
            );
            if (signal.aborted) return;
            setHits(result.hits);
            setStatus(
                `${result.hits.length} matches · ${result.skipped} skipped${
                    result.limited ? ' · Search limit reached' : ''
                }`
            );
        } catch (error) {
            if (!signal.aborted) setStatus(error instanceof Error ? error.message : 'Search failed');
        } finally {
            if (!signal.aborted) {
                setBusy(false);
                active.current = null;
            }
        }
    };
    useEffect(() => {
        if (mode !== 'files' || !query || regex) return;
        debounce.current = window.setTimeout(search, 300);
        return () => window.clearTimeout(debounce.current);
    }, [mode, query, include, exclude, regex]);
    if (!canList || !canRead) return null;
    const open = (hit: Hit) => {
        show(null);
        if (editor) openInEditor(hit);
        else history.push(`/server/${id}/files/edit#${hit.path.split('/').map(encodeURIComponent).join('/')}`);
    };
    const commands = [
        { label: 'Quick open  ·  Ctrl+P', run: () => show('files') },
        { label: 'Search in files  ·  Ctrl+Shift+F', run: () => show('content') },
        ...(editor
            ? [
                  {
                      label: 'Toggle console',
                      run: () => {
                          show(null);
                          window.dispatchEvent(new Event('danex:console'));
                      },
                  },
              ]
            : []),
    ];
    const rows =
        mode === 'commands'
            ? commands.filter((c) => c.label.toLowerCase().includes(query.toLowerCase()))
            : hits.map((h) => ({
                  label: h.path + (h.preview !== undefined ? `:${h.line}  ${h.preview}` : ''),
                  run: () => open(h),
              }));
    return (
        <>
            <button
                type="button"
                className="danex-search-trigger"
                title="Quick open (Ctrl+P) · Search (Ctrl+Shift+F) · Commands (Ctrl+Shift+P)"
                aria-label="Search and commands"
                style={{ ...button, fontSize: 12, padding: '4px 8px', display: 'inline-flex', alignItems: 'center', gap: 6 }}
                onClick={() => show('commands')}
            >
                <FontAwesomeIcon icon={faSearch} />
                <span className="danex-search-label">Search &amp; commands</span>
            </button>
            {mode &&
                createPortal(
                    <div
                        style={{ position: 'fixed', inset: 0, zIndex: 10000, background: 'rgba(0, 0, 0, 0.65)', padding: '8vh 12px' }}
                        onMouseDown={(e) => {
                            if (e.target === e.currentTarget) show(null);
                        }}
                    >
                        <section
                            role="dialog"
                            aria-label={titles[mode]}
                            style={{
                                background: '#171512',
                                color: '#ece7de',
                                border: '1px solid rgba(242, 238, 230, 0.18)',
                                padding: 16,
                                borderRadius: 10,
                                maxWidth: 680,
                                maxHeight: '84vh',
                                overflow: 'auto',
                                margin: 'auto',
                                display: 'grid',
                                gap: 12,
                            }}
                        >
                            <div style={bar}>
                                <strong style={{ flex: 1 }}>{titles[mode]}</strong>
                                <button type="button" style={button} onClick={() => show(null)}>
                                    Close · Esc
                                </button>
                            </div>
                            <div style={bar}>
                                <input
                                    autoFocus
                                    ref={input}
                                    aria-label={titles[mode]}
                                    placeholder={titles[mode]}
                                    maxLength={256}
                                    style={field}
                                    value={query}
                                    onChange={(e) => {
                                        reset();
                                        setQuery(e.target.value);
                                    }}
                                    onKeyDown={(e) => {
                                        if (e.key === 'Enter') {
                                            e.preventDefault();
                                            if (rows[index]) rows[index].run();
                                            else if (!busy) search();
                                        }
                                        if (rows.length && ['ArrowDown', 'ArrowUp'].includes(e.key)) {
                                            e.preventDefault();
                                            const next =
                                                (index + rows.length + (e.key === 'ArrowDown' ? 1 : -1)) % rows.length;
                                            setIndex(next);
                                            document
                                                .getElementById(`workspace-hit-${next}`)
                                                ?.scrollIntoView({ block: 'nearest' });
                                        }
                                    }}
                                />
                                {mode !== 'commands' && (
                                    <>
                                        <label>
                                            <input
                                                type="checkbox"
                                                checked={regex}
                                                onChange={(e) => {
                                                    reset();
                                                    setRegex(e.target.checked);
                                                }}
                                            />{' '}
                                            Regex
                                        </label>
                                        <button type="button" style={button} onClick={busy ? cancel : search}>
                                            {busy ? 'Cancel' : 'Search'}
                                        </button>
                                    </>
                                )}
                            </div>
                            {mode !== 'commands' && (
                                <>
                                    <div style={bar}>
                                        <input
                                            aria-label="Include globs"
                                            maxLength={160}
                                            style={field}
                                            placeholder="Include **/*.js, *.ts"
                                            value={include}
                                            onChange={(e) => {
                                                reset();
                                                setInclude(e.target.value);
                                            }}
                                        />
                                        <input
                                            aria-label="Exclude globs"
                                            maxLength={160}
                                            style={field}
                                            placeholder="Exclude globs"
                                            value={exclude}
                                            onChange={(e) => {
                                                reset();
                                                setExclude(e.target.value);
                                            }}
                                        />
                                    </div>
                                    <small role="status">
                                        {status ||
                                            'Comma-separated globs · 200 results · 80 folders · 120 text files up to 512 KiB each'}
                                    </small>
                                </>
                            )}
                            <div style={{ maxHeight: '45vh', overflow: 'auto' }}>
                                {rows.map((row, i) => (
                                    <button
                                        type="button"
                                        id={`workspace-hit-${i}`}
                                        key={i}
                                        style={{
                                            display: 'block',
                                            textAlign: 'left',
                                            width: '100%',
                                            padding: 8,
                                            overflowWrap: 'anywhere',
                                            background: index === i ? 'rgba(196, 168, 122, 0.16)' : 'transparent',
                                            border: 0,
                                            color: index === i ? '#f2eee6' : '#c9c2b7',
                                        }}
                                        onClick={row.run}
                                    >
                                        {row.label}
                                    </button>
                                ))}
                            </div>
                        </section>
                    </div>,
                    document.body
                )}
        </>
    );
}
