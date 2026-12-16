import React, { useState } from 'react';
import useSWR from 'swr';
import { FontAwesomeIcon } from '@fortawesome/react-fontawesome';
import {
    faArrowUp,
    faChevronRight,
    faExchangeAlt,
    faExternalLinkAlt,
    faFileAlt,
    faFolder,
    faHome,
    faSearch,
    faSyncAlt,
} from '@fortawesome/free-solid-svg-icons';
import { formatDistanceToNow } from 'date-fns';
import loadDirectory, { FileObject } from '@/api/server/files/loadDirectory';
import { getDirectorySwrKey } from '@/plugins/useFileManagerSwr';
import { child, sortFiles, SortDirection, SortKey } from './fileWorkspace';
import { bytesToString } from '@/lib/formatters';

interface Navigation {
    uuid: string;
    path: string;
    open: (path: string) => void;
    drop: (path: string) => React.HTMLAttributes<HTMLElement>;
}
interface TreeProps extends Navigation {
    expanded: string[];
    toggle: (path: string) => void;
    current: string;
}
function useDirectory(uuid: string, path: string, enabled = true) {
    return useSWR<FileObject[]>(enabled ? getDirectorySwrKey(uuid, path) : null, () => loadDirectory(uuid, path), {
        errorRetryCount: 1,
    });
}
export function DirectoryTree(props: TreeProps) {
    const { uuid, path, expanded, current, toggle, open, drop } = props;
    const expandedHere = expanded.includes(path);
    const { data, error, mutate } = useDirectory(uuid, path, expandedHere);
    const [limit, setLimit] = useState(60);
    const folders =
        expandedHere && data
            ? sortFiles(
                  data.filter((file) => !file.isFile && !file.isSymlink),
                  'name',
                  'asc'
              )
            : [];
    return (
        <div>
            <div className="flex items-center" {...drop(path)}>
                <button
                    type="button"
                    aria-expanded={expandedHere}
                    aria-label={`Toggle ${path}`}
                    className="p-1"
                    onClick={() => toggle(path)}
                >
                    {expandedHere ? '▾' : '▸'}
                </button>
                <button
                    type="button"
                    title={path}
                    className="truncate text-left flex-1 py-1"
                    aria-current={current === path ? 'page' : undefined}
                    style={{ color: current === path ? '#ffcc7d' : undefined }}
                    onClick={() => open(path)}
                >
                    {path.split('/').pop() || 'Root'}
                </button>
            </div>
            {expandedHere && (
                <div className="pl-3 border-l border-neutral-700">
                    {error ? (
                        <button type="button" onClick={() => mutate()}>
                            Retry
                        </button>
                    ) : !data ? (
                        'Loading…'
                    ) : (
                        folders
                            .slice(0, limit)
                            .map((file) => <DirectoryTree {...props} key={file.name} path={child(path, file.name)} />)
                    )}
                    {folders.length > limit && (
                        <button type="button" onClick={() => setLimit(limit + 60)}>
                            More folders
                        </button>
                    )}
                </div>
            )}
        </div>
    );
}
export const parentPath = (path: string) => path.slice(0, path.lastIndexOf('/')) || '/';
interface PaneProps extends Navigation {
    drag: (path: string, name: string) => React.HTMLAttributes<HTMLElement>;
    swap: () => void;
    sortKey: SortKey;
    direction: SortDirection;
    onFile?: (path: string) => void;
}
interface PaneActionProps extends React.ButtonHTMLAttributes<HTMLButtonElement> {
    icon: React.ComponentProps<typeof FontAwesomeIcon>['icon'];
    label: string;
}

const PaneAction = ({ icon, label, className, ...props }: PaneActionProps) => (
    <button
        type={'button'}
        title={label}
        aria-label={label}
        className={`inline-flex h-6 w-6 shrink-0 items-center justify-center rounded-md border border-transparent text-[11px] text-neutral-400 transition hover:border-white/10 hover:bg-white/5 hover:text-neutral-100 disabled:cursor-default disabled:opacity-30 ${className || ''}`}
        {...props}
    >
        <FontAwesomeIcon icon={icon} />
    </button>
);

export function SecondPane({ uuid, path, open, drop, drag, swap, sortKey, direction, onFile }: PaneProps) {
    const { data, error, mutate } = useDirectory(uuid, path);
    const [limit, setLimit] = useState(100);
    const [query, setQuery] = useState('');
    const normalized = query.trim().toLowerCase();
    const rows = sortFiles(
        (data || []).filter((file) => file.name.toLowerCase().includes(normalized)),
        sortKey,
        direction
    );
    const atRoot = path === '/';

    return (
        <section
            aria-label={'Second pane'}
            className={'flex min-w-0 flex-col overflow-hidden rounded-lg border text-sm'}
            style={{
                background: '#12110f',
                borderColor: 'rgba(242, 238, 230, 0.22)',
                maxHeight: 'max(18rem, calc(100vh - 25rem))',
                contain: 'paint',
            }}
            {...drop(path)}
        >
            <div
                className={'flex flex-shrink-0 items-center gap-1 border-b px-2 py-1'}
                style={{ background: '#181613', borderColor: 'rgba(242, 238, 230, 0.12)' }}
            >
                <span
                    className={
                        'rounded px-1.5 py-0.5 text-[9px] font-semibold uppercase tracking-wider text-neutral-400'
                    }
                    style={{ background: 'rgba(242, 238, 230, 0.06)' }}
                >
                    Pane 2
                </span>
                <span className={'min-w-0 flex-1 truncate font-mono text-[11px] text-neutral-300'} title={path}>
                    {path}
                </span>
                <PaneAction icon={faHome} label={'Root folder'} disabled={atRoot} onClick={() => open('/')} />
                <PaneAction
                    icon={faArrowUp}
                    label={'Parent folder'}
                    disabled={atRoot}
                    onClick={() => open(parentPath(path))}
                />
                <PaneAction icon={faExchangeAlt} label={'Swap panes'} onClick={swap} />
                <PaneAction icon={faSyncAlt} label={'Refresh pane'} onClick={() => void mutate()} />
            </div>
            <div
                className={'flex flex-shrink-0 items-center gap-2 border-b px-2 py-0.5'}
                style={{ borderColor: 'rgba(242, 238, 230, 0.1)' }}
            >
                <div className={'relative min-w-0 flex-1'}>
                    <FontAwesomeIcon
                        icon={faSearch}
                        className={'pointer-events-none absolute left-2 top-1/2 -translate-y-1/2 text-[10px]'}
                        style={{ color: '#8f897f' }}
                    />
                    <input
                        className={
                            'h-[26px] min-h-0 w-full rounded-md border py-0 pl-7 pr-2 text-xs text-neutral-100 placeholder-neutral-500 focus:outline-none'
                        }
                        aria-label={'Search second pane'}
                        placeholder={'Filter this pane…'}
                        value={query}
                        onChange={(e) => {
                            setQuery(e.currentTarget.value);
                            setLimit(100);
                        }}
                        style={{
                            background: '#0d0c0a',
                            borderColor: 'rgba(242, 238, 230, 0.18)',
                            height: 26,
                            minHeight: 26,
                        }}
                    />
                </div>
                <span className={'shrink-0 text-[10px] text-neutral-500'}>{rows.length} items</span>
            </div>
            <div className={'min-h-0 flex-1 overflow-y-auto p-1.5 sm:p-2'}>
                {error ? (
                    <div className={'flex min-h-[8rem] flex-col items-center justify-center gap-2 px-4 text-center'}>
                        <p className={'text-xs text-neutral-300'}>Could not load this folder.</p>
                        <button
                            type={'button'}
                            className={
                                'rounded-md border border-white/10 px-2.5 py-1 text-[11px] text-neutral-300 hover:bg-white/5 hover:text-neutral-100'
                            }
                            onClick={() => void mutate()}
                        >
                            Retry
                        </button>
                    </div>
                ) : !data ? (
                    <p className={'px-2 py-8 text-center text-xs text-neutral-500'}>Loading…</p>
                ) : !rows.length ? (
                    <div className={'flex min-h-[8rem] flex-col items-center justify-center gap-2 px-4 text-center'}>
                        <FontAwesomeIcon icon={faFolder} className={'text-lg'} style={{ color: '#8f897f' }} />
                        <p className={'text-xs text-neutral-400'}>
                            {normalized ? 'No items match this filter.' : 'This folder is empty.'}
                        </p>
                    </div>
                ) : (
                    rows.slice(0, limit).map((file) => {
                        const target = child(path, file.name);
                        const isDir = !file.isFile && !file.isSymlink;
                        return (
                            <div
                                key={file.name}
                                className={
                                    'group flex min-h-[64px] items-center gap-2 rounded-md border-b border-white/[0.04] px-2 py-2 last:border-0 hover:bg-white/[0.035]'
                                }
                                {...drag(path, file.name)}
                                {...(isDir ? drop(target) : {})}
                            >
                                <FontAwesomeIcon
                                    icon={file.isFile ? faFileAlt : faFolder}
                                    className={'w-4 shrink-0 text-xs'}
                                    style={{ color: file.isFile ? '#8f897f' : '#c9b98f' }}
                                />
                                <button
                                    type={'button'}
                                    className={'flex min-w-0 flex-1 flex-col items-start text-left'}
                                    title={file.name}
                                    aria-label={isDir ? `Open folder ${file.name}` : `Edit file ${file.name}`}
                                    onClick={() => (isDir ? open(target) : onFile?.(target))}
                                >
                                    <span
                                        className={
                                            'w-full truncate text-neutral-300 transition group-hover:text-neutral-100'
                                        }
                                    >
                                        {file.name}
                                    </span>
                                    <span
                                        className={'mt-0.5 flex min-w-0 items-center gap-1 text-[10px] text-neutral-500'}
                                        title={file.modifiedAt.toString()}
                                    >
                                        <span className={'shrink-0'}>
                                            {isDir ? 'Folder' : bytesToString(file.size)}
                                        </span>
                                        <span className={'shrink-0'}>•</span>
                                        <span className={'truncate'}>
                                            {formatDistanceToNow(file.modifiedAt, { addSuffix: true })}
                                        </span>
                                    </span>
                                </button>
                                <FontAwesomeIcon
                                    icon={isDir ? faChevronRight : faExternalLinkAlt}
                                    className={'shrink-0 text-[10px] text-neutral-600 group-hover:text-neutral-400'}
                                />
                            </div>
                        );
                    })
                )}
                {rows.length > limit && (
                    <div className={'p-1 pt-2'}>
                        <button
                            type={'button'}
                            className={
                                'w-full rounded-md border border-white/10 py-1.5 text-[11px] text-neutral-400 transition hover:bg-white/5 hover:text-neutral-100'
                            }
                            onClick={() => setLimit(limit + 100)}
                        >
                            Load {Math.min(100, rows.length - limit)} more
                        </button>
                    </div>
                )}
            </div>
        </section>
    );
}
