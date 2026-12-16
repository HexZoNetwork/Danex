import { UploadControl } from './chunkUpload';
import React from 'react';
import { FontAwesomeIcon } from '@fortawesome/react-fontawesome';
import { faTimes, faCloudUploadAlt } from '@fortawesome/free-solid-svg-icons';
import { ServerContext } from '@/state/server';

const formatBytes = (bytes: number): string => {
    if (!Number.isFinite(bytes) || bytes <= 0) return '0 B';
    const units = ['B', 'KB', 'MB', 'GB'];
    let value = bytes;
    let unit = 0;
    while (value >= 1024 && unit < units.length - 1) {
        value /= 1024;
        unit++;
    }
    return `${value.toFixed(value >= 100 || unit === 0 ? 0 : 1)} ${units[unit]}`;
};

export default () => {
    const uploads = ServerContext.useStoreState((state) => state.files.uploads);
    const cancelFileUpload = ServerContext.useStoreActions((actions) => actions.files.cancelFileUpload);
    const entries = Object.entries<{ abort: AbortController; loaded: number; total: number }>(uploads);

    if (!entries.length) return null;

    return (
        <div
            aria-live={'polite'}
            className={'mb-4 max-h-96 overflow-auto rounded-lg border'}
            style={{ background: '#12110f', borderColor: 'rgba(242, 238, 230, 0.22)' }}
        >
            <div className={'flex items-center gap-2 border-b px-3 py-2 text-xs font-semibold uppercase tracking-wide text-neutral-200'}
                style={{ borderColor: 'rgba(242, 238, 230, 0.14)' }}>
                <FontAwesomeIcon icon={faCloudUploadAlt} className={'h-3.5 w-3.5 animate-pulse'} />
                <span>Uploading {entries.length} file{entries.length === 1 ? '' : 's'}</span>
            </div>
            <div className={'divide-y'} style={{ borderColor: 'rgba(242, 238, 230, 0.1)' }}>
                {entries.map(([name, upload]) => {
                    const total = Math.max(0, Number(upload.total) || 0);
                    const loaded = Math.max(0, Math.min(Number(upload.loaded) || 0, total || Number(upload.loaded) || 0));
                    const percent = total > 0 ? Math.min(100, Math.round((loaded / total) * 100)) : 0;
                    const job = upload.abort instanceof UploadControl ? upload.abort.job : undefined;
                    const done = job ? job.state === 'Complete' : total > 0 && loaded >= total;

                    return (
                        <div key={name} className={'px-3 py-2.5'}>
                            <div className={'mb-1.5 flex items-center gap-2 text-sm text-neutral-100'}>
                                <span className={'min-w-0 flex-1 truncate'} title={name}>{name}</span>
                                <span className={'shrink-0 text-xs tabular-nums text-neutral-400'}>
                                    {done ? 'Complete' : total > 0 ? `${percent}%` : 'Starting…'}
                                </span>
                                {job?.state === 'Uploading' && <button type='button' onClick={() => job.pause()}>Pause</button>}
                                {job?.state === 'Paused' && <button type='button' onClick={() => void job.start()}>Resume</button>}
                                {job?.state === 'Failed' && <button type='button' onClick={() => void job.start()}>Retry</button>}
                                {job?.state === 'Duplicate' && <>
                                    <button type='button' onClick={() => void job.start(true)}>Replace</button>
                                    <button type='button' onClick={() => job.cancel()}>Skip</button>
                                </>}
                                {!done && job?.state !== 'Finalizing' && <button
                                    type={'button'}
                                    title={'Cancel upload'}
                                    aria-label={`Cancel upload of ${name}`}
                                    className={'shrink-0 rounded p-1 text-neutral-400 transition hover:bg-neutral-700/40 hover:text-red-300'}
                                    onClick={() => job ? job.cancel() : cancelFileUpload(name)}
                                >
                                    <FontAwesomeIcon icon={faTimes} className={'h-3 w-3'} />
                                </button>}
                            </div>
                            <div className={'h-1.5 overflow-hidden rounded-full bg-neutral-700/60'}>
                                {total > 0 ? (
                                    <div
                                        className={'h-full rounded-full bg-primary-500 transition-all duration-200 ease-out'}
                                        style={{ width: `${Math.max(percent, percent === 0 && !done ? 2 : 0)}%` }}
                                    />
                                ) : (
                                    <div className={'h-full w-1/3 animate-pulse rounded-full bg-primary-500'} />
                                )}
                            </div>
                            <div className={'mt-1 flex justify-between text-[11px] tabular-nums text-neutral-500'}>
                                <span>{formatBytes(loaded)} of {formatBytes(total)}</span>
                                <span>{job?.message || job?.state || 'Uploading'}</span>
                            </div>
                        </div>
                    );
                })}
            </div>
        </div>
    );
};
