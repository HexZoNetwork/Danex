import {
    child,
    preferences,
    remember,
    planMove,
    validPath,
    pageSelection,
    SortKey,
    SortDirection,
    sortFiles,
} from './fileWorkspace';
import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import http, { httpErrorToHuman } from '@/api/http';
import { CSSTransition } from 'react-transition-group';
import Spinner from '@/components/elements/Spinner';
import FileObjectRow from '@/components/server/files/FileObjectRow';
import FileManagerBreadcrumbs from '@/components/server/files/FileManagerBreadcrumbs';
import loadDirectory, { FileObject } from '@/api/server/files/loadDirectory';
import NewDirectoryButton from '@/components/server/files/NewDirectoryButton';
import { NavLink, useHistory, useLocation } from 'react-router-dom';
import Can from '@/components/elements/Can';
import { ServerError } from '@/components/elements/ScreenBlock';
import tw from 'twin.macro';
import { Button } from '@/components/elements/button/index';
import Select from '@/components/elements/Select';
import { FontAwesomeIcon } from '@fortawesome/react-fontawesome';
import { faArrowDown, faArrowUp, faFileAlt, faSearch, faTimes } from '@fortawesome/free-solid-svg-icons';
import { ServerContext } from '@/state/server';
import useFileManagerSwr, { getDirectorySwrKey } from '@/plugins/useFileManagerSwr';
import MassActionsBar from '@/components/server/files/MassActionsBar';
import UploadButton from '@/components/server/files/UploadButton';
import FileUploadProgress from '@/components/server/files/FileUploadProgress';
import FilePreviewModal from '@/components/server/files/FilePreviewModal';
import ServerContentBlock from '@/components/elements/ServerContentBlock';
import { useStoreActions, useStoreState } from '@/state/hooks';
import ErrorBoundary from '@/components/elements/ErrorBoundary';
import { FileActionCheckbox } from '@/components/server/files/SelectFileCheckbox';
import ProjectSearch from './ProjectSearch';
import ArchiveBrowser from './ArchiveBrowser';
import RecycleBin from './RecycleBin';
import { DirectoryTree, SecondPane, parentPath } from './WorkspacePanes';
import { trigger } from 'swr';
import { usePermissions } from '@/plugins/usePermissions';
import { encodePathSegments, hashToPath } from '@/helpers';
import { isPreviewable } from '@/components/server/files/preview';
import style from './style.module.css';

const dedupeFiles = (files: FileObject[]) => {
    const seen = new Set<string>();
    return files.filter((file) => {
        if (seen.has(file.name)) return false;
        seen.add(file.name);
        return true;
    });
};

const ToolButton = ({
    active,
    className = '',
    style,
    ...props
}: React.ButtonHTMLAttributes<HTMLButtonElement> & { active?: boolean }) => (
    <button
        type={'button'}
        {...props}
        className={`rounded-md border px-2 py-1 text-xs transition-colors ${className}`}
        style={{
            ...style,
            borderColor: active ? 'rgba(196, 168, 122, 0.7)' : 'rgba(242, 238, 230, 0.16)',
            background: active ? 'rgba(196, 168, 122, 0.18)' : 'transparent',
            color: active ? '#f0d9ae' : '#b8b1a6',
        }}
    />
);

function Workspace({ storageKey }: { storageKey: string }) {
    const id = ServerContext.useStoreState((state) => state.server.data!.id);
    const uuid = ServerContext.useStoreState((state) => state.server.data!.uuid);
    const { hash } = useLocation();
    const { data: files, error, mutate } = useFileManagerSwr();
    const directory = ServerContext.useStoreState((state) => state.files.directory);
    const clearFlashes = useStoreActions((actions) => actions.flashes.clearFlashes);
    const setDirectory = ServerContext.useStoreActions((actions) => actions.files.setDirectory);

    const setSelectedFiles = ServerContext.useStoreActions((actions) => actions.files.setSelectedFiles);
    const selectedFiles = ServerContext.useStoreState((state) => state.files.selectedFiles);

    const [query, setQuery] = useState('');
    const [sortKey, setSortKey] = useState<SortKey>('name');
    const [sortDirection, setSortDirection] = useState<SortDirection>('asc');
    const [visibleCount, setVisibleCount] = useState(100);
    const [previewName, setPreviewName] = useState<string | null>(null);

    useEffect(() => {
        clearFlashes('files');
        setSelectedFiles([]);
        setDirectory(hashToPath(hash));
        setPreviewName(null);
        setQuery('');
        setVisibleCount(100);
    }, [hash]);

    useEffect(() => {
        mutate();
    }, [directory]);

    useEffect(() => {
        setVisibleCount(100);
    }, [directory, query, sortKey, sortDirection]);

    useEffect(() => {
        setSelectedFiles([]);
    }, [query]);

    const history = useHistory();
    const [canMove] = usePermissions(['file.update']);
    const search = useRef<HTMLInputElement>(null);
    const [prefs, setPrefs] = useState(() => {
        try {
            return preferences(JSON.parse(localStorage.getItem(storageKey) || 'null'));
        } catch {
            return preferences(null);
        }
    });
    useEffect(() => {
        try {
            localStorage.setItem(storageKey, JSON.stringify(prefs));
        } catch {
            /* Storage may be disabled. */
        }
    }, [prefs, storageKey]);
    useEffect(() => {
        if (files && !error && validPath(directory) && directory === hashToPath(hash))
            setPrefs((prev) =>
                prev.recent[0] === directory ? prev : { ...prev, recent: remember(prev.recent, directory) }
            );
    }, [files, error, directory, hash]);
    useEffect(() => {
        if (!files || !selectedFiles.length) return;
        const available = new Set(files.map((file) => file.name));
        const remaining = selectedFiles.filter((name) => available.has(name));
        if (remaining.length !== selectedFiles.length) setSelectedFiles(remaining);
    }, [files, selectedFiles]);
    const toggle = (key: 'pins' | 'bookmarks' | 'expanded', path: string) =>
        setPrefs((prev) => ({
            ...prev,
            [key]: prev[key].includes(path)
                ? prev[key].filter((item) => item !== path)
                : [path, ...prev[key]].slice(0, 100),
        }));
    const flip = (key: 'split' | 'grid' | 'tree') => setPrefs((prev) => ({ ...prev, [key]: !prev[key] }));
    const open = (path: string) => history.push({ hash: encodePathSegments(path) });
    const openSecond = (path: string) => setPrefs((prev) => ({ ...prev, second: path }));
    const dragging = useRef<{ source: string; names: string[] } | null>(null);
    const [moving, setMoving] = useState(false);
    const [notice, setNotice] = useState('');
    const move = async (source: string, names: string[], target: string) => {
        if (!canMove || moving) return;
        setMoving(true);
        setNotice('');
        try {
            const existing = await loadDirectory(uuid, target);
            const pairs = planMove(
                source,
                names,
                target,
                existing.map((file) => file.name)
            );
            if (
                !window.confirm(
                    `Move ${names.length === 1 ? names[0] : names.length + ' items'} from ${source} to ${target}?`
                )
            )
                return;
            await http.put(`/api/client/servers/${uuid}/files/rename`, { root: '/', files: pairs });
            setNotice(`Moved ${names.length} to ${target}.`);
        } catch (err) {
            setNotice(err instanceof Error && !('response' in err) ? err.message : httpErrorToHuman(err));
        } finally {
            setMoving(false);
            [source, target].forEach((path) => trigger(getDirectorySwrKey(uuid, path)));
        }
    };
    const drag = (source: string, name: string): React.HTMLAttributes<HTMLElement> => ({
        draggable: canMove && !moving,
        onDragStart: (e) => {
            if (!canMove || moving) {
                e.preventDefault();
                return;
            }
            dragging.current = {
                source,
                names: source === directory && selectedFiles.includes(name) ? selectedFiles : [name],
            };
            e.dataTransfer.effectAllowed = 'move';
            e.dataTransfer.setData('application/x-danex-file', 'move');
        },
        onDragEnd: () => {
            dragging.current = null;
        },
    });
    const drop = (target: string): React.HTMLAttributes<HTMLElement> => ({
        onDragOver: (e) => {
            if (!canMove || !dragging.current) return;
            e.preventDefault();
            e.stopPropagation();
            e.dataTransfer.dropEffect = 'move';
        },
        onDrop: (e) => {
            const payload = dragging.current;
            if (!payload || !canMove) return;
            e.preventDefault();
            e.stopPropagation();
            dragging.current = null;
            void move(payload.source, payload.names, target);
        },
    });
    const filteredFiles = useMemo(() => {
        if (!files) return [];
        const normalized = query.trim().toLowerCase();
        const matching = normalized
            ? dedupeFiles(files).filter((file) => file.name.toLowerCase().includes(normalized))
            : dedupeFiles(files);

        return sortFiles(
            matching,
            sortKey,
            sortDirection,
            prefs.pins
                .filter((path) => parentPath(path) === directory)
                .map((path) => path.slice(path.lastIndexOf('/') + 1))
        );
    }, [files, query, sortKey, sortDirection, prefs.pins, directory]);

    const visibleFiles = filteredFiles.slice(0, visibleCount);
    const previewFiles = useMemo(
        () => filteredFiles.filter((file) => file.isFile && isPreviewable(file.name)),
        [filteredFiles]
    );
    const previewIndex = previewName ? previewFiles.findIndex((file) => file.name === previewName) : -1;

    useEffect(() => {
        if (previewName && previewIndex < 0) setPreviewName(null);
    }, [previewName, previewIndex]);

    const page = pageSelection(visibleFiles, selectedFiles);
    const savedSections = (['bookmarks', 'pins', 'recent'] as const).filter((key) => prefs[key].length > 0);
    useEffect(() => {
        const handle = (e: KeyboardEvent) => {
            if (
                e.defaultPrevented ||
                e.isComposing ||
                e.repeat ||
                previewName ||
                document.querySelector('[role="dialog"], [aria-modal="true"]') ||
                (e.target instanceof HTMLElement &&
                    e.target.closest('input,textarea,select,[contenteditable="true"],.CodeMirror'))
            )
                return;
            if (e.shiftKey) return;
            if (e.altKey && !e.metaKey && !e.ctrlKey && e.key === 'ArrowUp') open(parentPath(directory));
            else if (e.altKey) return;
            else if (e.ctrlKey || e.metaKey) {
                if (e.key.toLowerCase() !== 'a') return;
                setSelectedFiles(page.toggle(true));
            } else if (e.key === '/') search.current?.focus();
            else if (e.key === 'Escape') {
                setSelectedFiles([]);
                setQuery('');
            } else if (e.key === 'g') flip('grid');
            else if (e.key === 's') flip('split');
            else if (e.key === 'b') toggle('bookmarks', directory);
            else return;
            e.preventDefault();
        };
        window.addEventListener('keydown', handle);
        return () => window.removeEventListener('keydown', handle);
    });
    const onSelectAllClick = (e: React.ChangeEvent<HTMLInputElement>) => {
        setSelectedFiles(page.toggle(e.currentTarget.checked));
    };

    const onPreview = useCallback((name: string) => setPreviewName(name), []);
    const onNavigatePreview = useCallback(
        (index: number) => setPreviewName(previewFiles[index]?.name ?? null),
        [previewFiles]
    );

    const [treeOpen, setTreeOpen] = useState(false);
    const [toolsOpen, setToolsOpen] = useState(false);
    const [isMobile, setIsMobile] = useState(() => typeof window !== 'undefined' && window.innerWidth < 1024);

    useEffect(() => {
        const onResize = () => setIsMobile(window.innerWidth < 1024);
        window.addEventListener('resize', onResize);
        return () => window.removeEventListener('resize', onResize);
    }, []);

    useEffect(() => {
        if (!isMobile) {
            setTreeOpen(false);
        }
    }, [isMobile]);

    useEffect(() => {
        if (!treeOpen) return;
        const close = (event: KeyboardEvent) => {
            if (event.key === 'Escape') setTreeOpen(false);
        };
        window.addEventListener('keydown', close);
        return () => window.removeEventListener('keydown', close);
    }, [treeOpen]);

    if (error) {
        return <ServerError message={httpErrorToHuman(error)} onRetry={() => mutate()} />;
    }

    return (
        <ServerContentBlock title={'File Manager'} showFlashKey={'files'} className={'danex-page-files'}>
            <ErrorBoundary>
                <div
                    className={'mb-3 rounded-lg border p-2 sm:p-3'}
                    style={{
                        background: '#12110f',
                        borderColor: 'rgba(242, 238, 230, 0.18)',
                    }}
                >
                    <div className={'flex flex-col gap-2 sm:flex-row sm:items-center'}>
                        <FileManagerBreadcrumbs />
                        <Can action={'file.create'}>
                            <div className={style.manager_actions}>
                                <NewDirectoryButton />
                                <UploadButton />
                                <NavLink
                                    to={`/server/${id}/files/new${window.location.hash}`}
                                    aria-label={'Create new file'}
                                >
                                    <Button title={'Create new file'} variant={'secondary'}>
                                        <FontAwesomeIcon icon={faFileAlt} className={style.action_icon} />
                                        <span className={style.action_label}>New File</span>
                                    </Button>
                                </NavLink>
                            </div>
                        </Can>
                    </div>
                    <div
                        className={'file-toolbar-row mt-2 flex items-center gap-2 border-t pt-2'}
                        style={{ borderColor: 'rgba(242, 238, 230, 0.1)' }}
                    >
                        <div css={tw`relative min-w-0 flex-1`}>
                            <FontAwesomeIcon
                                icon={faSearch}
                                css={tw`pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-xs`}
                                style={{ color: '#8f897f' }}
                            />
                            <input
                                ref={search}
                                onKeyDown={(e) => {
                                    if (e.key === 'Escape') {
                                        setQuery('');
                                        e.currentTarget.blur();
                                    }
                                }}
                                value={query}
                                onChange={(event) => setQuery(event.currentTarget.value)}
                                placeholder={'Filter this folder…'}
                                aria-label={'Search this directory'}
                                css={tw`w-full rounded-md border py-1.5 pl-8 pr-8 text-sm text-neutral-100 focus:outline-none`}
                                style={{ background: '#0d0c0a', borderColor: 'rgba(242, 238, 230, 0.18)' }}
                            />
                            {query.length > 0 && (
                                <button
                                    type={'button'}
                                    aria-label={'Clear search'}
                                    title={'Clear search'}
                                    css={tw`absolute right-2 top-1/2 -translate-y-1/2 rounded-full p-1 text-neutral-400 hover:text-neutral-100`}
                                    onClick={() => setQuery('')}
                                >
                                    <FontAwesomeIcon icon={faTimes} />
                                </button>
                            )}
                        </div>
                        <div className={'file-toolbar-sort flex flex-none items-center gap-1.5'}>
                            <div className={'w-[6.6rem] sm:w-36'}>
                                <Select
                                    value={sortKey}
                                    onChange={(event) => setSortKey(event.currentTarget.value as SortKey)}
                                >
                                    <option value={'name'}>Name</option>
                                    <option value={'size'}>Size</option>
                                    <option value={'modified'}>Modified</option>
                                    <option value={'type'}>Type</option>
                                </Select>
                            </div>
                            <ToolButton
                                title={sortDirection === 'asc' ? 'Ascending' : 'Descending'}
                                aria-label={sortDirection === 'asc' ? 'Sort ascending' : 'Sort descending'}
                                onClick={() => setSortDirection((current) => (current === 'asc' ? 'desc' : 'asc'))}
                            >
                                <FontAwesomeIcon icon={sortDirection === 'asc' ? faArrowUp : faArrowDown} />
                            </ToolButton>
                        </div>
                    </div>
                    <div
                        className={'file-toolbar-filters mt-2 flex flex-wrap items-center gap-1.5 border-t pt-2'}
                        style={{ borderColor: 'rgba(242, 238, 230, 0.1)' }}
                    >
                        <ProjectSearch />
                        {(!isMobile || toolsOpen) && (
                            <>
                                <ArchiveBrowser />
                                <RecycleBin />
                                <span className={'mx-1 hidden h-4 w-px sm:block'} style={{ background: 'rgba(242, 238, 230, 0.14)' }} />
                                <ToolButton
                                    type={'button'}
                                    aria-pressed={isMobile ? treeOpen : prefs.tree}
                                    active={isMobile ? treeOpen : prefs.tree}
                                    onClick={() => (isMobile ? setTreeOpen(true) : flip('tree'))}
                                >
                                    Tree
                                </ToolButton>
                                <ToolButton type={'button'} aria-pressed={prefs.split} active={prefs.split} onClick={() => flip('split')}>
                                    {prefs.split ? 'Single pane' : 'Split panes'}
                                </ToolButton>
                                <ToolButton type={'button'} active={prefs.grid} onClick={() => flip('grid')}>
                                    {prefs.grid ? 'List view' : 'Grid view'}
                                </ToolButton>
                                <ToolButton
                                    type={'button'}
                                    active={prefs.bookmarks.includes(directory)}
                                    onClick={() => toggle('bookmarks', directory)}
                                >
                                    {prefs.bookmarks.includes(directory) ? 'Bookmarked' : 'Bookmark'}
                                </ToolButton>
                                <details className={'ml-auto text-2xs text-neutral-400'}>
                                    <summary className={'cursor-pointer select-none px-1 py-1 hover:text-neutral-300'}>Shortcuts</summary>
                                    <p className={'absolute right-2 z-20 mt-1 max-w-xs rounded-md border p-2'}
                                        style={{ background: '#181613', borderColor: 'rgba(242, 238, 230, 0.18)' }}>
                                        / Filter · Ctrl/⌘ A Select visible · Esc Clear · G Grid/list · S Split · B Bookmark · Alt ↑ Parent
                                    </p>
                                </details>
                            </>
                        )}
                        {isMobile && (
                            <button
                                type={'button'}
                                className={'danex-toolbar-btn ml-auto rounded-md border px-3 text-xs text-neutral-300'}
                                style={{ borderColor: 'rgba(242, 238, 230, 0.16)', background: 'transparent' }}
                                aria-expanded={toolsOpen}
                                onClick={() => setToolsOpen((open) => !open)}
                            >
                                {toolsOpen ? 'Hide tools' : 'Tools'}
                            </button>
                        )}
                    </div>
                </div>
            </ErrorBoundary>
            {(moving || notice) && (
                <p
                    role="status"
                    className={'mb-2 rounded-md border px-3 py-2 text-xs'}
                    style={{
                        borderColor: moving ? 'rgba(196, 168, 122, 0.3)' : 'rgba(242, 238, 230, 0.14)',
                        background: moving ? 'rgba(196, 168, 122, 0.07)' : 'rgba(242, 238, 230, 0.03)',
                        color: moving ? '#e2cba1' : '#b8b1a6',
                    }}
                >
                    {moving ? 'Moving…' : notice}
                </p>
            )}
            <div className="flex flex-col lg:flex-row gap-3">
                {(isMobile ? treeOpen : prefs.tree) && (
                    <>
                        {isMobile && (
                            <div
                                className="fixed inset-0 z-[60] bg-black/70"
                                aria-hidden="true"
                                onClick={() => setTreeOpen(false)}
                            />
                        )}
                        <aside
                            className={
                                isMobile
                                    ? 'fixed left-0 top-0 bottom-0 z-[70] w-[84vw] max-w-xs overflow-auto rounded-r-lg border-r p-3 text-sm'
                                    : 'lg:w-52 flex-shrink-0 text-sm rounded-lg p-3 border overflow-auto'
                            }
                            style={{
                                maxHeight: isMobile ? undefined : 'max(18rem, calc(100vh - 23rem))',
                                background: '#0f0e0c',
                                borderColor: 'rgba(242, 238, 230, 0.14)',
                            }}
                            role={isMobile ? 'dialog' : undefined}
                            aria-modal={isMobile ? true : undefined}
                            aria-label={isMobile ? 'Folder navigation' : undefined}
                        >
                            {isMobile && (
                                <div className="mb-3 flex items-center justify-between">
                                    <span className="text-[11px] uppercase tracking-wider text-neutral-400">Navigation</span>
                                    <button
                                        type="button"
                                        className="rounded-md border px-3 py-2 text-xs text-neutral-200"
                                        style={{ borderColor: 'rgba(242, 238, 230, 0.2)' }}
                                        onClick={() => setTreeOpen(false)}
                                    >
                                        Close
                                    </button>
                                </div>
                            )}
                            {savedSections.length === 0 ? (
                            <p className="mb-4 text-[11px] leading-relaxed text-neutral-500">
                                Bookmark or pin a folder to keep it here.
                            </p>
                        ) : (
                            savedSections.map((key) => (
                                <div className="mb-4" key={key}>
                                    <h3 className="uppercase tracking-wider text-[10px] text-neutral-500 mb-1.5">{key}</h3>
                                    {prefs[key].map((path) => (
                                        <div key={path} className="flex items-center gap-1 rounded hover:bg-white/5">
                                            <button
                                                type="button"
                                                className="flex-1 truncate py-1 text-left text-neutral-300 hover:text-white"
                                                title={key === 'pins' ? `Show in folder: ${path}` : path}
                                                onClick={() => open(key === 'pins' ? parentPath(path) : path)}
                                            >
                                                {path}
                                            </button>
                                            <button
                                                type="button"
                                                className="px-1 text-neutral-600 hover:text-neutral-300"
                                                aria-label={`Remove ${path} from ${key}`}
                                                onClick={() =>
                                                    setPrefs((prev) => ({
                                                        ...prev,
                                                        [key]: prev[key].filter((entry) => entry !== path),
                                                    }))
                                                }
                                            >
                                                ×
                                            </button>
                                        </div>
                                    ))}
                                </div>
                            ))
                        )}
                        <h3 className="uppercase tracking-wider text-[10px] text-neutral-500">Folders</h3>
                        <DirectoryTree
                            path="/"
                            current={directory}
                            expanded={prefs.expanded}
                            toggle={(path) => toggle('expanded', path)}
                            uuid={uuid}
                            drop={drop}
                            open={open}
                        />
                        </aside>
                    </>
                )}
                <div
                    className={`flex-1 min-w-0 grid gap-3 ${prefs.split ? 'grid-cols-1 lg:grid-cols-2' : ''}`}
                    style={prefs.split ? undefined : { gridTemplateColumns: 'minmax(0,1fr)' }}
                >
                    <section className="min-w-0" aria-label="Main pane" {...drop(directory)}>
                        <FileUploadProgress />
                        {!files ? (
                            <Spinner size={'large'} centered />
                        ) : (
                            <>
                                {!files.length ? (
                                    <p css={tw`text-sm text-neutral-400 text-center`}>
                                        This directory seems to be empty.
                                    </p>
                                ) : filteredFiles.length === 0 ? (
                                    <div css={tw`flex flex-col items-center gap-2 py-10 text-center`}>
                                        <p css={tw`text-sm text-neutral-300`}>No files match “{query}”.</p>
                                        <button
                                            type={'button'}
                                            css={tw`rounded-full px-3 py-2 text-xs font-semibold`}
                                            style={{ background: '#e8e2d6', color: '#0a0908' }}
                                            onClick={() => setQuery('')}
                                        >
                                            Clear search
                                        </button>
                                    </div>
                                ) : (
                                    <CSSTransition classNames={'fade'} timeout={150} appear in>
                                        <div
                                            className={'flex flex-col overflow-hidden rounded-lg border'}
                                            style={{
                                                background: '#12110f',
                                                borderColor: 'rgba(242, 238, 230, 0.22)',
                                                maxHeight: 'max(18rem, calc(100vh - 25rem))',
                                                contain: 'paint',
                                            }}
                                        >
                                            {prefs.split && (
                                                <div
                                                    className={
                                                        'flex flex-shrink-0 items-center gap-2 border-b px-2 py-1.5 text-[11px] text-neutral-400'
                                                    }
                                                    style={{
                                                        background: '#14120f',
                                                        borderColor: 'rgba(242, 238, 230, 0.12)',
                                                    }}
                                                >
                                                    <span
                                                        className={
                                                            'rounded px-1.5 py-0.5 text-[9px] font-semibold uppercase tracking-wider'
                                                        }
                                                        style={{ background: 'rgba(242, 238, 230, 0.06)' }}
                                                    >
                                                        Pane 1
                                                    </span>
                                                    <span
                                                        className={
                                                            'min-w-0 flex-1 truncate font-mono text-neutral-300'
                                                        }
                                                        title={directory}
                                                    >
                                                        {directory}
                                                    </span>
                                                    {canMove && (
                                                        <span
                                                            className={
                                                                'hidden shrink-0 text-[10px] text-neutral-500 md:inline'
                                                            }
                                                        >
                                                            Drag between panes
                                                        </span>
                                                    )}
                                                </div>
                                            )}
                                            <div
                                                className={'flex flex-shrink-0 flex-wrap items-center gap-2 border-b py-2 pl-[22px] pr-3 text-2xs'}
                                                style={{ borderColor: 'rgba(242, 238, 230, 0.12)', background: '#181613' }}
                                            >
                                                <FileActionCheckbox
                                                    type={'checkbox'}
                                                    aria-label={'Select all visible files'}
                                                    title={'Select all visible files'}
                                                    checked={page.checked}
                                                    onChange={onSelectAllClick}
                                                />
                                                <span className={'text-neutral-400'}>
                                                    {selectedFiles.length
                                                        ? `${selectedFiles.length} selected`
                                                        : `${filteredFiles.length} items`}
                                                </span>
                                                <div className={'ml-auto flex flex-wrap items-center gap-1.5'}>
                                                    {visibleFiles.length < filteredFiles.length && (
                                                        <ToolButton
                                                            type={'button'}
                                                            onClick={() => setSelectedFiles(page.toggle(true))}
                                                        >
                                                            Select visible ({visibleFiles.length})
                                                        </ToolButton>
                                                    )}
                                                    {!!selectedFiles.length && (
                                                        <ToolButton type={'button'} onClick={() => setSelectedFiles([])}>
                                                            Clear
                                                        </ToolButton>
                                                    )}
                                                </div>
                                            </div>
                                            <div className={'min-h-0 flex-1 overflow-y-auto p-1.5 sm:p-2'}>
                                                <div
                                                    style={
                                                        prefs.grid
                                                            ? {
                                                                  display: 'grid',
                                                                  gridTemplateColumns:
                                                                      'repeat(auto-fill,minmax(min(100%,16rem),1fr))',
                                                                  gap: 8,
                                                              }
                                                            : undefined
                                                    }
                                                >
                                                    {visibleFiles.map((file) => (
                                                        <FileObjectRow
                                                            key={file.key}
                                                            file={file}
                                                            onPreview={onPreview}
                                                            compact={prefs.grid || prefs.split || prefs.tree}
                                                            grid={prefs.grid}
                                                            pinned={prefs.pins.includes(child(directory, file.name))}
                                                            onPin={() => toggle('pins', child(directory, file.name))}
                                                            {...drag(directory, file.name)}
                                                            {...(!file.isFile && !file.isSymlink
                                                                ? drop(child(directory, file.name))
                                                                : {})}
                                                        />
                                                    ))}
                                                </div>
                                                {visibleCount < filteredFiles.length && (
                                                    <div css={tw`mt-3 flex justify-center`}>
                                                        <Button
                                                            type={'button'}
                                                            css={tw`rounded-full px-4 py-2 text-xs`}
                                                            onClick={() => setVisibleCount((current) => current + 100)}
                                                        >
                                                            Load {Math.min(100, filteredFiles.length - visibleCount)} more
                                                        </Button>
                                                    </div>
                                                )}
                                                <MassActionsBar />
                                            </div>
                                        </div>
                                    </CSSTransition>
                                )}
                            </>
                        )}
                    </section>
                    {prefs.split && (
                        <SecondPane
                            key={prefs.second}
                            uuid={uuid}
                            path={prefs.second}
                            open={openSecond}
                            drop={drop}
                            drag={drag}
                            sortKey={sortKey}
                            direction={sortDirection}
                            swap={() => {
                                openSecond(directory);
                                open(prefs.second);
                            }}
                            onFile={(target) => history.push(`/server/${id}/files/edit#${encodePathSegments(target)}`)}
                        />
                    )}
                </div>
            </div>
            {previewIndex >= 0 && (
                <FilePreviewModal
                    uuid={uuid}
                    directory={directory}
                    files={previewFiles}
                    index={previewIndex}
                    onClose={() => setPreviewName(null)}
                    onNavigate={onNavigatePreview}
                />
            )}
        </ServerContentBlock>
    );
}

export default function FileManagerContainer() {
    const user = useStoreState((state) => state.user.data!.uuid);
    const uuid = ServerContext.useStoreState((state) => state.server.data!.uuid);
    const storageKey = `danex:file-workspace:${user}:${uuid}`;
    return <Workspace key={storageKey} storageKey={storageKey} />;
}
