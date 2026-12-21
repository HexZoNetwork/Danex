import React, { memo, useEffect, useRef, useState } from 'react';
import { createPortal } from 'react-dom';
import { FontAwesomeIcon } from '@fortawesome/react-fontawesome';
import {
    faBoxOpen,
    faCopy,
    faEllipsisH,
    faFileArchive,
    faFileDownload,
    faLevelUpAlt,
    faPencilAlt,
    faTrashAlt,
} from '@fortawesome/free-solid-svg-icons';
import { FileObject } from '@/api/server/files/loadDirectory';
import { ServerContext } from '@/state/server';
import http from '@/api/http';
import { folder, recycleFiles } from './recycleFiles';
import useFileManagerSwr from '@/plugins/useFileManagerSwr';
import useFlash from '@/plugins/useFlash';
import { join } from 'pathe';
import tw from 'twin.macro';
import Can from '@/components/elements/Can';
import isEqual from 'react-fast-compare';

const menuStyle: React.CSSProperties = {
    position: 'fixed',
    zIndex: 9999,
    width: '12rem',
    background: '#12110f',
    border: '1px solid rgba(242, 238, 230, 0.28)',
    borderRadius: '0.5rem',
    padding: '0.5rem',
    boxShadow: '0 18px 48px rgba(0, 0, 0, 0.55)',
};

const rowStyle = (danger = false): React.CSSProperties => ({
    display: 'flex',
    alignItems: 'center',
    width: '100%',
    gap: '0.5rem',
    padding: '0.5rem',
    borderRadius: '0.375rem',
    color: danger ? '#d8d2c7' : '#d8d2c7',
    background: 'transparent',
    border: 0,
    cursor: 'pointer',
    textAlign: 'left',
});

type MenuPoint = { x: number; y: number };
type EditMode = 'rename' | 'move';

const BusySpinner = () => (
    <svg width={'40'} height={'40'} viewBox={'0 0 40 40'} style={{ display: 'block', margin: '0 auto 1rem' }} aria-hidden>
        <circle cx={'20'} cy={'20'} r={'16'} fill={'none'} stroke={'rgba(18, 17, 15, 0.18)'} strokeWidth={'4'} />
        <path d={'M20 4a16 16 0 0 1 16 16'} fill={'none'} stroke={'#4a4640'} strokeLinecap={'round'} strokeWidth={'4'}>
            <animateTransform attributeName={'transform'} dur={'0.85s'} from={'0 20 20'} repeatCount={'indefinite'} to={'360 20 20'} type={'rotate'} />
        </path>
    </svg>
);

const clampMenuToViewport = (point: MenuPoint, menu?: HTMLDivElement | null): MenuPoint => {
    const width = menu?.offsetWidth || 192;
    const height = menu?.offsetHeight || 320;

    return {
        x: Math.min(Math.max(8, point.x), Math.max(8, window.innerWidth - width - 8)),
        y: Math.min(Math.max(8, point.y), Math.max(8, window.innerHeight - height - 8)),
    };
};

const FileDropdownMenu = ({ file }: { file: FileObject }) => {
    const buttonRef = useRef<HTMLButtonElement | null>(null);
    const menuRef = useRef<HTMLDivElement | null>(null);
    const inputRef = useRef<HTMLInputElement | null>(null);
    const [openAt, setOpenAt] = useState<MenuPoint | null>(null);
    const [editMode, setEditMode] = useState<EditMode | null>(null);
    const [editValue, setEditValue] = useState(file.name);
    const [busyLabel, setBusyLabel] = useState<string | null>(null);
    const [confirmDelete, setConfirmDelete] = useState(false);

    const uuid = ServerContext.useStoreState((state) => state.server.data!.uuid);
    const directory = ServerContext.useStoreState((state) => state.files.directory);
    const { mutate } = useFileManagerSwr();
    const { clearAndAddHttpError, clearFlashes } = useFlash();

    const close = () => setOpenAt(null);

    const openFromButton = (event: React.MouseEvent) => {
        event.preventDefault();
        event.stopPropagation();
        const rect = buttonRef.current?.getBoundingClientRect();
        const x = rect ? rect.left : event.clientX;
        const y = rect ? rect.bottom + 6 : event.clientY;
        setOpenAt(clampMenuToViewport({ x, y }, menuRef.current));
    };

    useEffect(() => {
        const onContext = (event: Event) => {
            const custom = event as CustomEvent<MenuPoint>;
            if (!custom.detail) return;
            setOpenAt(clampMenuToViewport(custom.detail, menuRef.current));
        };
        window.addEventListener(`pterodactyl:files:ctx:${file.key}`, onContext as EventListener);
        return () => window.removeEventListener(`pterodactyl:files:ctx:${file.key}`, onContext as EventListener);
    }, [file.key]);

    useEffect(() => {
        if (!openAt) return;
        const onPointerDown = (event: MouseEvent) => {
            if (menuRef.current?.contains(event.target as Node) || buttonRef.current?.contains(event.target as Node)) return;
            close();
        };
        const onKeyDown = (event: KeyboardEvent) => {
            if (event.key === 'Escape') close();
        };
        window.addEventListener('mousedown', onPointerDown);
        window.addEventListener('keydown', onKeyDown);
        return () => {
            window.removeEventListener('mousedown', onPointerDown);
            window.removeEventListener('keydown', onKeyDown);
        };
    }, [openAt]);

    useEffect(() => {
        if (editMode) {
            window.setTimeout(() => inputRef.current?.focus(), 0);
        }
    }, [editMode]);

    const apiPath = `/api/client/servers/${uuid}/files`;
    const filePath = join(directory, file.name);

    const run = (label: string, callback: () => Promise<unknown>) => {
        setBusyLabel(label);
        clearFlashes('files');
        close();
        callback()
            .then(() => mutate())
            .catch((error) => clearAndAddHttpError({ key: 'files', error }))
            .finally(() => setBusyLabel(null));
    };

    const download = () => {
        setBusyLabel('Preparing download...');
        clearFlashes('files');
        close();
        http.get(`${apiPath}/download`, { params: { file: filePath } })
            .then(({ data }) => {
                const url = data?.attributes?.url;
                if (typeof url === 'string' && url.length > 0) {
                    window.location.href = url;
                    return;
                }
                throw new Error('Download URL is unavailable.');
            })
            .catch((error) => clearAndAddHttpError({ key: 'files', error }))
            .finally(() => window.setTimeout(() => setBusyLabel(null), 350));
    };

    const openEditModal = (mode: EditMode) => {
        close();
        setEditValue(file.name);
        setEditMode(mode);
    };

    const submitEdit = (event: React.FormEvent) => {
        event.preventDefault();
        const next = editValue.trim();
        if (!editMode || !next || next === file.name) {
            setEditMode(null);
            return;
        }

        const mode = editMode;
        setEditMode(null);
        run(mode === 'move' ? 'Moving file...' : 'Renaming file...', () =>
            http.put(`${apiPath}/rename`, { root: directory, files: [{ from: file.name, to: next }] })
        );
    };

    const copy = () => run('Copying file...', () => http.post(`${apiPath}/copy`, { location: filePath }));
    const archive = () => run('Creating archive...', () => http.post(`${apiPath}/compress`, { root: directory, files: [file.name] }));
    const unarchive = () => run('Extracting archive...', () => http.post(`${apiPath}/decompress`, { root: directory, file: file.name }));
    const confirmRemove = () => {
        close();
        setConfirmDelete(true);
    };

    const remove = () => {
        setConfirmDelete(false);
        run('Deleting file...', () => http.post(`${apiPath}/delete`, { root: directory, files: [file.name] }));
    };

    const Row = ({ icon, label, onClick, danger = false }: { icon: any; label: string; onClick: () => void; danger?: boolean }) => (
        <button
            type={'button'}
            disabled={Boolean(busyLabel)}
            style={{ ...rowStyle(danger), opacity: busyLabel ? 0.55 : 1 }}
            onClick={(event) => {
                event.preventDefault();
                event.stopPropagation();
                if (!busyLabel) onClick();
            }}
            onMouseEnter={(event) => {
                event.currentTarget.style.background = danger ? 'rgba(216, 195, 184, 0.14)' : 'rgba(242, 238, 230, 0.12)';
                event.currentTarget.style.color = '#f2eee6';
            }}
            onMouseLeave={(event) => {
                event.currentTarget.style.background = 'transparent';
                event.currentTarget.style.color = danger ? '#d8d2c7' : '#d8d2c7';
            }}
        >
            <FontAwesomeIcon icon={icon} fixedWidth />
            <span>{label}</span>
        </button>
    );

    const editTitle = editMode === 'move' ? 'Move file or folder' : 'Rename file or folder';
    const editLabel = editMode === 'move' ? 'New path' : 'New name';

    return (
        <>
            <button
                ref={buttonRef}
                type={'button'}
                aria-label={`Open actions for ${file.name}`}
                css={tw`px-4 py-2 text-neutral-400 hover:text-white focus:outline-none`}
                onClick={openFromButton}
                onMouseDown={(event) => event.stopPropagation()}
            >
                <FontAwesomeIcon icon={faEllipsisH} />
            </button>
            {openAt &&
                createPortal(
                    <div
                        ref={menuRef}
                        style={{ ...menuStyle, left: openAt.x, top: openAt.y }}
                        onContextMenu={(event) => event.preventDefault()}
                        onMouseDown={(event) => event.stopPropagation()}
                        onClick={(event) => event.stopPropagation()}
                    >
                        {busyLabel && <div css={tw`px-2 pb-1 text-[11px] text-neutral-500`}>{busyLabel}</div>}
                        <Can action={'file.update'}>
                            <Row icon={faPencilAlt} label={'Rename'} onClick={() => openEditModal('rename')} />
                            <Row icon={faLevelUpAlt} label={'Move'} onClick={() => openEditModal('move')} />
                        </Can>
                        {file.isFile && (
                            <Can action={'file.create'}>
                                <Row icon={faCopy} label={'Copy'} onClick={copy} />
                            </Can>
                        )}
                        {file.isArchiveType() ? (
                            <Can action={'file.archive'}>
                                <Row icon={faBoxOpen} label={'Unarchive'} onClick={unarchive} />
                            </Can>
                        ) : (
                            <Can action={'file.archive'}>
                                <Row icon={faFileArchive} label={'Archive'} onClick={archive} />
                            </Can>
                        )}
                        {file.isFile && (
                            <Can action={'file.read-content'}>
                                <Row icon={faFileDownload} label={'Download'} onClick={download} />
                            </Can>
                        )}
                        <Can action={'file.delete'}>
                            {!directory.split('/').includes(folder) && file.name !== folder && (
                                <Can action={['file.update', 'file.create']}>
                                    <Row icon={faBoxOpen} label={'Move to Recycle Bin'} onClick={() =>
                                        run('Moving to Recycle Bin...', () => recycleFiles(uuid, directory, [file.name]))
                                    } />
                                </Can>
                            )}
                            <Row icon={faTrashAlt} label={'Delete permanently'} onClick={confirmRemove} danger />
                        </Can>
                    </div>,
                    document.body
                )}
            {confirmDelete &&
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
                            if (event.target === event.currentTarget) setConfirmDelete(false);
                        }}
                    >
                        <div
                            role={'dialog'}
                            aria-modal={'true'}
                            aria-labelledby={`delete-confirm-title-${file.key}`}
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
                            <h3
                                id={`delete-confirm-title-${file.key}`}
                                style={{ margin: '0 0 0.5rem', color: '#0a0908', fontSize: '1.125rem', fontWeight: 600 }}
                            >
                                Delete permanently
                            </h3>
                            <p style={{ margin: 0, color: '#2b2925', fontSize: '0.875rem', lineHeight: 1.5 }}>
                                Permanently delete{' '}
                                <span style={{ color: '#0a0908', fontWeight: 600, wordBreak: 'break-all' }}>{file.name}</span>? This cannot be undone.
                            </p>
                            <div style={{ marginTop: '1rem', display: 'flex', justifyContent: 'flex-end', gap: '0.5rem' }}>
                                <button
                                    type={'button'}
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
                                    onClick={() => setConfirmDelete(false)}
                                >
                                    Cancel
                                </button>
                                <button
                                    type={'button'}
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
                                    onClick={remove}
                                >
                                    Delete permanently
                                </button>
                            </div>
                        </div>
                    </div>,
                    document.body
                )}
            {editMode &&
                createPortal(
                    <div
                        css={tw`fixed inset-0 z-50 flex items-center justify-center bg-black bg-opacity-70 p-4`}
                        onMouseDown={() => setEditMode(null)}
                    >
                        <form
                            css={tw`w-full max-w-lg rounded-lg border p-4 shadow-2xl`}
                            style={{ background: '#12110f', borderColor: 'rgba(242, 238, 230, 0.32)' }}
                            onMouseDown={(event) => event.stopPropagation()}
                            onSubmit={submitEdit}
                        >
                            <h3 css={tw`mb-3 text-lg font-semibold text-neutral-100`}>{editTitle}</h3>
                            <label css={tw`mb-1 block text-xs tracking-wide text-neutral-400`} htmlFor={`file-action-${file.key}`}>
                                {editLabel}
                            </label>
                            <input
                                ref={inputRef}
                                id={`file-action-${file.key}`}
                                value={editValue}
                                onChange={(event) => setEditValue(event.currentTarget.value)}
                                css={tw`w-full rounded border px-3 py-2 text-sm text-neutral-100 focus:outline-none`}
                                style={{ background: '#181613', borderColor: 'rgba(242, 238, 230, 0.28)' }}
                            />
                            {editMode === 'move' && (
                                <p css={tw`mt-2 text-xs text-neutral-500`}>
                                    Enter a path relative to the current directory, for example <span css={tw`text-neutral-300`}>folder/{file.name}</span>.
                                </p>
                            )}
                            <div css={tw`mt-4 flex justify-end gap-2`}>
                                <button type={'button'} css={tw`rounded px-3 py-2 text-sm text-neutral-300 hover:text-white`} onClick={() => setEditMode(null)}>
                                    Cancel
                                </button>
                                <button type={'submit'} css={tw`rounded px-3 py-2 text-sm font-semibold`} style={{ background: '#e8e2d6', color: '#0a0908' }}>
                                    {editMode === 'move' ? 'Move' : 'Rename'}
                                </button>
                            </div>
                        </form>
                    </div>,
                    document.body
                )}
            {busyLabel &&
                createPortal(
                    <div
                        role={'status'}
                        aria-live={'polite'}
                        style={{
                            position: 'fixed',
                            inset: 0,
                            zIndex: 10001,
                            display: 'flex',
                            alignItems: 'center',
                            justifyContent: 'center',
                            padding: '1rem',
                            background: 'rgba(0, 0, 0, 0.45)',
                        }}
                    >
                        <div
                            style={{
                                width: '100%',
                                maxWidth: '20rem',
                                background: '#f2eee6',
                                color: '#12110f',
                                border: '1px solid rgba(18, 17, 15, 0.18)',
                                borderRadius: '0.75rem',
                                padding: '1.25rem',
                                textAlign: 'center',
                                boxShadow: '0 24px 70px rgba(0, 0, 0, 0.45)',
                                boxSizing: 'border-box',
                            }}
                        >
                            <BusySpinner />
                            <p style={{ margin: 0, color: '#0a0908', fontSize: '0.875rem', fontWeight: 600 }}>{busyLabel}</p>
                            <p style={{ margin: '0.25rem 0 0', color: '#5a554e', fontSize: '0.75rem', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>{file.name}</p>
                        </div>
                    </div>,
                    document.body
                )}
        </>
    );
};

export default memo(FileDropdownMenu, isEqual);
