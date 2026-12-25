import React, { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { format, formatDistanceToNowStrict } from 'date-fns';
import { ArrowSmLeftIcon, ClockIcon, CodeIcon, RefreshIcon, SparklesIcon } from '@heroicons/react/solid';
import Spinner from '@/components/elements/Spinner';
import PaginationFooter from '@/components/elements/table/PaginationFooter';
import { useFlashKey } from '@/plugins/useFlash';
import { httpErrorToHuman } from '@/api/http';
import { ServerContext } from '@/state/server';
import DiffReviewModal from '@/components/server/files/DiffReviewModal';
import { FileEdit, FileEditSource, fetchFileEditDiff, restoreFileEdit, useFileEdits } from '@/api/server/edits';

const editHash = (path: string) => `#${path.split('/').map(encodeURIComponent).join('/')}`;

const sourceMeta: Record<FileEditSource, { label: string; color: string; background: string }> = {
    ai: { label: 'AI edit', color: '#f0d9ae', background: 'rgba(196, 168, 122, 0.18)' },
    editor: { label: 'Editor', color: '#ddd6ca', background: 'rgba(242, 238, 230, 0.1)' },
    restore: { label: 'Pre-restore', color: '#cfe3bd', background: 'rgba(138, 160, 130, 0.18)' },
};

const SourceBadge = ({ source }: { source: FileEditSource }) => {
    const meta = sourceMeta[source] || sourceMeta.editor;

    return (
        <span
            className={'inline-flex w-[88px] shrink-0 items-center justify-center rounded px-1.5 py-0.5 text-[11px] font-medium '}
            style={{ color: meta.color, background: meta.background }}
        >
            {source === 'ai' ? (
                <SparklesIcon className={'w-3 h-3 mr-1'} />
            ) : source === 'restore' ? (
                <RefreshIcon className={'w-3 h-3 mr-1'} />
            ) : (
                <CodeIcon className={'w-3 h-3 mr-1'} />
            )}
            {meta.label}
        </span>
    );
};

export default () => {
    const uuid = ServerContext.useStoreState((state) => state.server.data!.uuid);
    const id = ServerContext.useStoreState((state) => state.server.data!.id);
    const { clearAndAddHttpError } = useFlashKey('server:edits');
    const [page, setPage] = useState(1);
    const [confirming, setConfirming] = useState<number | null>(null);
    const [restoring, setRestoring] = useState<number | null>(null);
    const [opening, setOpening] = useState<number | null>(null);
    const [diff, setDiff] = useState<{ edit: FileEdit; content: string; current: string | null } | null>(null);
    const [notice, setNotice] = useState<string | null>(null);
    const { data, error, isValidating, mutate } = useFileEdits(page);

    useEffect(() => {
        if (error) {
            clearAndAddHttpError(error);
        }
    }, [error]);

    useEffect(() => {
        if (!notice) return;
        const timer = window.setTimeout(() => setNotice(null), 5000);

        return () => window.clearTimeout(timer);
    }, [notice]);

    const openDiff = async (edit: FileEdit) => {
        setOpening(edit.id);
        try {
            const result = await fetchFileEditDiff(uuid, edit.id);
            setDiff({ edit, content: result.content, current: result.current });
        } catch (diffError) {
            clearAndAddHttpError(diffError instanceof Error ? diffError : new Error(httpErrorToHuman(diffError)));
        } finally {
            setOpening(null);
        }
    };

    const restore = async (edit: FileEdit) => {
        setRestoring(edit.id);
        setConfirming(null);
        try {
            const result = await restoreFileEdit(uuid, edit.id);
            setNotice(result.unchanged ? `${edit.path} already matches that version.` : `${edit.path} restored. The previous contents were saved as a new edit.`);
            await mutate();
        } catch (restoreError) {
            clearAndAddHttpError(restoreError instanceof Error ? restoreError : new Error(httpErrorToHuman(restoreError)));
        } finally {
            setRestoring(null);
        }
    };

    if (!data && isValidating) {
        return <Spinner centered />;
    }

    if (!data?.items.length) {
        return (
            <div
                className={'rounded-lg border px-6 py-12 text-center'}
                style={{ background: '#12110f', borderColor: 'rgba(242, 238, 230, 0.14)' }}
            >
                <CodeIcon className={'w-8 h-8 mx-auto mb-3 text-neutral-500'} />
                <p className={'text-sm text-neutral-300'}>No file edits have been recorded yet.</p>
                <p className={'mt-1 text-xs text-neutral-500'}>Saves from the code editor and AI dock will appear here for 7 days.</p>
            </div>
        );
    }

    return (
        <div>
            {notice && (
                <div
                    className={'mb-3 rounded-md border px-3 py-2 text-sm'}
                    style={{ borderColor: 'rgba(138, 160, 130, 0.4)', background: 'rgba(138, 160, 130, 0.1)', color: '#c7d8ba' }}
                >
                    {notice}
                </div>
            )}
            <div
                className={'rounded-lg border overflow-hidden'}
                style={{ background: '#12110f', borderColor: 'rgba(242, 238, 230, 0.22)' }}
            >
                {data.items.map((edit) => (
                    <div
                        key={edit.id}
                        className={'border-b last:border-0 px-4 py-3 transition-colors'}
                        style={{ borderColor: 'rgba(242, 238, 230, 0.12)', background: confirming === edit.id ? 'rgba(196, 168, 122, 0.05)' : undefined }}
                    >
                        <div className={'flex flex-wrap items-start gap-3'}>
                            <div className={'min-w-0 flex-1'}>
                                <div className={'flex flex-wrap items-center gap-2'}>
                                    <SourceBadge source={edit.source} />
                                    <Link
                                        to={`/server/${id}/files/edit${editHash(edit.path)}`}
                                        className={'truncate font-mono text-sm text-gray-100 hover:text-white'}
                                        title={edit.path}
                                    >
                                        /{edit.path.replace(/^\/+/, '')}
                                    </Link>
                                </div>
                                <div className={'mt-1 flex flex-wrap items-center gap-x-2 gap-y-1 text-xs text-neutral-400'}>
                                    <span>{edit.username}</span>
                                    <span className={'text-neutral-700'}>/</span>
                                    <span className={'inline-flex items-center'}>
                                        <ClockIcon className={'w-3 h-3 mr-1'} />
                                        <span title={format(edit.timestamp * 1000, 'MMM do, yyyy H:mm:ss')}>
                                            {formatDistanceToNowStrict(edit.timestamp * 1000, { addSuffix: true })}
                                        </span>
                                    </span>
                                </div>
                            </div>
                            <div className={'flex items-center gap-2'}>
                                <button
                                    type={'button'}
                                    disabled={opening !== null}
                                    onClick={() => openDiff(edit)}
                                    className={'inline-flex items-center rounded-md border px-2.5 py-1.5 text-xs text-neutral-300 transition-colors hover:text-white disabled:opacity-50'}
                                    style={{ borderColor: 'rgba(242, 238, 230, 0.16)' }}
                                >
                                    <CodeIcon className={'w-3.5 h-3.5 mr-1'} />
                                    {opening === edit.id ? 'Loading…' : 'Open'}
                                </button>
                                <button
                                    type={'button'}
                                    disabled={restoring !== null}
                                    onClick={() => setConfirming(confirming === edit.id ? null : edit.id)}
                                    className={'inline-flex items-center rounded-md border px-2.5 py-1.5 text-xs transition-colors disabled:opacity-50'}
                                    style={{ borderColor: 'rgba(196, 168, 122, 0.35)', color: '#e2cba1', background: 'rgba(196, 168, 122, 0.06)' }}
                                >
                                    <ArrowSmLeftIcon className={'w-3.5 h-3.5 mr-1'} />
                                    {restoring === edit.id ? 'Restoring…' : 'Restore'}
                                </button>
                            </div>
                        </div>
                        {confirming === edit.id && (
                            <div className={'mt-3 flex flex-wrap items-center gap-3 rounded-md border px-3 py-2 text-xs'}
                                style={{ borderColor: 'rgba(196, 168, 122, 0.3)', background: 'rgba(196, 168, 122, 0.06)' }}>
                                <span className={'text-neutral-300'}>
                                    Replace the current <span className={'font-mono'}>/{edit.path}</span> with this version? The current contents are saved first.
                                </span>
                                <div className={'ml-auto flex items-center gap-2'}>
                                    <button type={'button'} className={'rounded px-2 py-1 text-neutral-400 hover:text-white'} onClick={() => setConfirming(null)}>
                                        Cancel
                                    </button>
                                    <button
                                        type={'button'}
                                        className={'rounded-md px-2.5 py-1 font-medium'}
                                        style={{ background: '#c4a87a', color: '#151310' }}
                                        onClick={() => restore(edit)}
                                    >
                                        Restore version
                                    </button>
                                </div>
                            </div>
                        )}
                    </div>
                ))}
            </div>
            <PaginationFooter pagination={data.pagination} onPageSelect={setPage} />
            {diff && (
                <DiffReviewModal
                    title={'File edit history'}
                    filename={diff.edit.path}
                    summary={`${diff.edit.username} · ${format(diff.edit.timestamp * 1000, 'MMM do, yyyy H:mm:ss')} · previous vs current`}
                    original={diff.content}
                    proposed={diff.current ?? ''}
                    notice={diff.current === null
                        ? 'The current file no longer exists on the server. Red lines are from the saved version.'
                        : 'Red lines are from the saved version; green lines are in the current file.'}
                    cancelLabel={'Close'}
                    onCancel={() => setDiff(null)}
                />
            )}
        </div>
    );
};
