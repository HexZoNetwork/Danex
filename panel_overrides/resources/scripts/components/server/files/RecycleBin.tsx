import React, { useState } from 'react';
import { createPortal } from 'react-dom';
import Can from '@/components/elements/Can';
import { ServerContext } from '@/state/server';
import useFileManagerSwr from '@/plugins/useFileManagerSwr';
import { cleanup, Entry, listBin, purge, restore } from './recycleFiles';

const button = 'rounded-md border border-neutral-700 px-2.5 py-1.5 text-xs text-neutral-300 transition-colors hover:text-white';
const size = (bytes: number) => `${(bytes / 1048576).toFixed(2)} MiB`;

function Bin({ uuid }: { uuid: string }) {
    const { mutate } = useFileManagerSwr();
    const [open, setOpen] = useState(false);
    const [busy, setBusy] = useState(false);
    const [error, setError] = useState('');
    const [confirmItems, setConfirmItems] = useState<Entry[] | null>(null);
    const [entries, setEntries] = useState<Entry[]>([]);
    const [limits, setLimits] = useState({ days: 30, mib: 0 });
    const key = `recycle-bin:${uuid}`;
    const candidates = cleanup(entries, limits.days, limits.mib);
    const used = entries.reduce((sum, item) => sum + (item.directory ? 0 : item.bytes), 0);

    const refresh = async (action?: () => Promise<void>) => {
        setBusy(true);
        setError('');
        try {
            if (action) await action();
        } catch (e) {
            setError(e instanceof Error ? e.message : 'File operation failed.');
        } finally {
            if (action) mutate();
        }
        try {
            setEntries(await listBin(uuid));
        } catch {
            setEntries([]);
            setError('Unable to read /.recycle-bin. Check permissions and refresh.');
        } finally {
            setBusy(false);
        }
    };

    const show = () => {
        try {
            const saved = JSON.parse(localStorage.getItem(key) || 'null');
            if (saved && [saved.days, saved.mib].every((n) => Number.isSafeInteger(n) && n >= 0)) {
                setLimits({ days: saved.days, mib: saved.mib });
            }
        } catch {
            /* Browser storage is optional. */
        }
        setOpen(true);
        refresh();
    };

    const remove = (items: Entry[]) => {
        setConfirmItems(items);
    };

    const confirmRemove = () => {
        const items = confirmItems;
        setConfirmItems(null);
        if (items?.length) {
            refresh(() => purge(uuid, items));
        }
    };

    return (
        <>
            <button type="button" className={`${button} danex-toolbar-btn`} onClick={show}>
                Recycle Bin
            </button>
            {open &&
                createPortal(
                    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black bg-opacity-70 p-4">
                        <section
                            role="dialog"
                            aria-modal="true"
                            aria-label="Recycle Bin"
                            className="w-full max-w-2xl overflow-auto rounded-xl p-5 text-sm text-neutral-200"
                            style={{ background: '#181613', maxHeight: '90vh' }}
                        >
                            <div className="flex items-center gap-2">
                                <h3 className="mr-auto text-lg font-semibold">Recycle Bin</h3>
                                <button type="button" className={button} disabled={busy} onClick={() => refresh()}>
                                    Refresh
                                </button>
                                <button type="button" className={button} disabled={busy} onClick={() => setOpen(false)}>
                                    Close
                                </button>
                            </div>
                            <p className="my-3">
                                {entries.length} items in /.recycle-bin · {size(used)} excluding folders. Recycled items
                                still use server disk space.
                            </p>
                            <Can action="file.delete">
                                <div className="flex flex-wrap items-center gap-2">
                                    {(['days', 'mib'] as const).map((field) => (
                                        <label key={field}>
                                            {field === 'days' ? 'Retention (days)' : 'File storage (MiB)'}
                                            <input
                                                className="ml-2 w-24 rounded bg-neutral-800 p-2"
                                                type="number"
                                                min="0"
                                                value={limits[field]}
                                                onChange={(event) => {
                                                    const value = Number(event.target.value);
                                                    if (!Number.isSafeInteger(value) || value < 0) return;
                                                    const next = { ...limits, [field]: value };
                                                    setLimits(next);
                                                    try {
                                                        localStorage.setItem(key, JSON.stringify(next));
                                                    } catch {
                                                        setError('Limits apply only for this session.');
                                                    }
                                                }}
                                            />
                                        </label>
                                    ))}
                                    <button
                                        type="button"
                                        className={button}
                                        disabled={busy || !candidates.length}
                                        onClick={() => remove(candidates)}
                                    >
                                        Clean up ({candidates.length})
                                    </button>
                                </div>
                                <p className="my-2 text-xs">
                                    Limits apply in this browser. Zero disables a limit. Cleanup permanently deletes
                                    marked items after confirmation, oldest first. Folders use the age limit only.
                                </p>
                            </Can>
                            {error && (
                                <p role="alert" className="text-red-300">
                                    {error}
                                </p>
                            )}
                            {busy ? (
                                <p role="status">Working…</p>
                            ) : (
                                !entries.length && !error && <p>Recycle Bin is empty.</p>
                            )}
                            {entries.map((item) => (
                                <div
                                    key={item.name}
                                    className="flex flex-wrap items-center gap-2 border-t border-neutral-700 py-3"
                                >
                                    <div className="mr-auto break-all">
                                        {item.path}
                                        <br />
                                        <small>
                                            {new Date(item.time).toLocaleString()} ·{' '}
                                            {item.directory ? 'Folder' : size(item.bytes)}
                                            {candidates.includes(item) && ' · Marked for cleanup'}
                                        </small>
                                    </div>
                                    <Can action="file.update">
                                        <button
                                            type="button"
                                            className={button}
                                            disabled={busy}
                                            onClick={() => refresh(() => restore(uuid, item))}
                                        >
                                            Restore
                                        </button>
                                    </Can>
                                    <Can action="file.delete">
                                        <button
                                            type="button"
                                            className={button + ' text-red-300'}
                                            disabled={busy}
                                            onClick={() => remove([item])}
                                        >
                                            Delete permanently
                                        </button>
                                    </Can>
                                </div>
                            ))}
                        </section>
                    </div>,
                    document.body
                )}
            {confirmItems !== null &&
                createPortal(
                    <div
                        style={{
                            position: 'fixed',
                            inset: 0,
                            zIndex: 10000,
                            display: 'flex',
                            alignItems: 'center',
                            justifyContent: 'center',
                            padding: '1rem',
                            background: 'rgba(0, 0, 0, 0.68)',
                        }}
                        onClick={(event) => {
                            if (event.target === event.currentTarget) setConfirmItems(null);
                        }}
                    >
                        <div
                            role="dialog"
                            aria-modal="true"
                            aria-labelledby="recycle-delete-title"
                            style={{
                                width: '100%',
                                maxWidth: '24rem',
                                background: '#f2eee6',
                                color: '#12110f',
                                border: '1px solid rgba(18, 17, 15, 0.18)',
                                borderRadius: '0.5rem',
                                padding: '1rem',
                                boxShadow: '0 24px 70px rgba(0, 0, 0, 0.45)',
                                boxSizing: 'border-box',
                            }}
                            onClick={(event) => event.stopPropagation()}
                        >
                            <h3 id="recycle-delete-title" style={{ margin: '0 0 0.5rem', color: '#0a0908', fontSize: '1.125rem', fontWeight: 600 }}>
                                Delete permanently
                            </h3>
                            <p style={{ margin: '0 0 0.5rem', color: '#2b2925', fontSize: '0.875rem', lineHeight: 1.5 }}>
                                Permanently delete {confirmItems.length} item(s)? This cannot be undone.
                            </p>
                            {confirmItems.slice(0, 10).map((item) => (
                                <p key={item.path} style={{ margin: '0.125rem 0', color: '#4a4640', fontSize: '0.75rem', wordBreak: 'break-all' }}>
                                    {item.path}
                                </p>
                            ))}
                            {confirmItems.length > 10 && (
                                <p style={{ margin: '0.125rem 0', color: '#4a4640', fontSize: '0.75rem' }}>and {confirmItems.length - 10} more</p>
                            )}
                            <div style={{ marginTop: '1rem', display: 'flex', justifyContent: 'flex-end', gap: '0.5rem' }}>
                                <button
                                    type="button"
                                    style={{
                                        border: 0,
                                        background: 'transparent',
                                        color: '#4a4640',
                                        borderRadius: '0.375rem',
                                        padding: '0.6rem 0.9rem',
                                        fontSize: '0.875rem',
                                        cursor: 'pointer',
                                        minHeight: '40px',
                                    }}
                                    onClick={() => setConfirmItems(null)}
                                >
                                    Cancel
                                </button>
                                <button
                                    type="button"
                                    style={{
                                        border: 0,
                                        background: '#b42318',
                                        color: '#ffffff',
                                        borderRadius: '0.375rem',
                                        padding: '0.6rem 0.9rem',
                                        fontSize: '0.875rem',
                                        fontWeight: 600,
                                        cursor: 'pointer',
                                        minHeight: '40px',
                                    }}
                                    onClick={confirmRemove}
                                >
                                    Delete permanently
                                </button>
                            </div>
                        </div>
                    </div>,
                    document.body
                )}
        </>
    );
}

export default function RecycleBin() {
    const uuid = ServerContext.useStoreState((state) => state.server.data!.uuid);
    return (
        <Can action="file.read">
            <Bin key={uuid} uuid={uuid} />
        </Can>
    );
}
