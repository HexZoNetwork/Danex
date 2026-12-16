import React, { useEffect, useRef, useState } from 'react';
import axios from 'axios';
import http from '@/api/http';
import getFileUploadUrl from '@/api/server/files/getFileUploadUrl';
import { ServerContext } from '@/state/server';
import { usePermissions } from '@/plugins/usePermissions';
import useFileManagerSwr from '@/plugins/useFileManagerSwr';
import { ArchiveEntry, archivePath, downloadBytes, extractFiles, maxArchiveBytes, readArchive } from './archive';

export default function ArchiveBrowser() {
    const uuid = ServerContext.useStoreState((s) => s.server.data!.uuid);
    const directory = ServerContext.useStoreState((s) => s.files.directory);
    const [list, read, create, archive] = usePermissions([
        'file.read',
        'file.read-content',
        'file.create',
        'file.archive',
    ]);
    if (!list || !read) return null;
    return (
        <Browser
            key={JSON.stringify([uuid, directory, create, archive])}
            uuid={uuid}
            directory={directory}
            writable={create && archive}
        />
    );
}

const field = { background: '#0d0c0a', color: '#f2eee6', border: '1px solid rgba(242, 238, 230, 0.18)', borderRadius: 6, padding: 6, maxWidth: '100%' };
function Browser({ uuid, directory, writable }: { uuid: string; directory: string; writable: boolean }) {
    const { data, mutate } = useFileManagerSwr();
    const archives = data?.filter((file) => file.isFile && /\.(zip|tar)$/i.test(file.name)) || [];
    const [entries, setEntries] = useState<ArchiveEntry[]>([]);
    const [selected, setSelected] = useState<string[]>([]);
    const [status, setStatus] = useState('');
    const [busy, setBusy] = useState(false);
    const [folder, setFolder] = useState('');
    const active = useRef<AbortController | null>(null);
    useEffect(
        () => () => {
            active.current?.abort();
            active.current = null;
        },
        []
    );
    if (!archives.length && !status) return null;
    const api = `/api/client/servers/${uuid}/files`;
    const browse = async (name: string) => {
        setSelected([]);
        setEntries([]);
        setStatus('');
        const file = archives.find((item) => item.name === name);
        if (!file || active.current) return;
        const controller = new AbortController();
        active.current = controller;
        setBusy(true);
        setStatus('Reading archive…');
        try {
            if (file.size > maxArchiveBytes || archivePath(name) !== name || name.includes('/')) throw new Error();
            const { signal } = controller;
            const response = await http.get(`${api}/download`, {
                params: { file: directory.replace(/\/$/, '') + '/' + name },
                signal,
            });
            const url = response.data?.attributes?.url;
            if (typeof url !== 'string' || !url) throw new Error();
            const bytes = await downloadBytes(
                await fetch(url, { signal, credentials: 'omit', referrerPolicy: 'no-referrer' }),
                file.size
            );
            const files = readArchive(bytes, name);
            if (signal.aborted) return;
            setEntries(files);
            setStatus(`${files.length} files`);
            setFolder(`extracted-${crypto.getRandomValues(new Uint32Array(2)).join('-')}`);
        } catch {
            if (active.current)
                setStatus('Could not read this archive. Check download access, size, format and file paths.');
        } finally {
            if (active.current) {
                active.current = null;
                setBusy(false);
            }
        }
    };
    const extract = async () => {
        if (!writable || !selected.length || active.current) return;
        const controller = new AbortController();
        active.current = controller;
        const { signal } = controller;
        setBusy(true);
        setStatus('Extracting…');
        try {
            await extractFiles(
                directory,
                folder,
                entries.filter((e) => selected.includes(e.path)),
                {
                    list: async (dir) => {
                        const response = await http.get(`${api}/list`, { params: { directory: dir }, signal });
                        return response.data.data.map((row: { attributes: { name: string } }) => row.attributes.name);
                    },
                    mkdir: async (root, name) => {
                        await http.post(`${api}/create-folder`, { root, name }, { signal });
                    },
                    upload: async (dir, name, bytes) => {
                        const form = new FormData();
                        form.append('files', new Blob([bytes]), name);
                        await axios.post(await getFileUploadUrl(uuid), form, { params: { directory: dir }, signal });
                    },
                }
            );
            if (!signal.aborted) {
                setStatus(`Extracted ${selected.length} files to ${folder}`);
                setSelected([]);
                setFolder('');
            }
        } catch {
            if (!signal.aborted)
                setStatus(
                    'Extraction stopped. Check for existing names, invalid paths or incomplete uploads before retrying.'
                );
        } finally {
            if (!signal.aborted) {
                active.current = null;
                setBusy(false);
                void mutate();
            }
        }
    };
    return (
        <details className="archive_details" style={{ margin: 0, fontSize: 12 }}>
            <summary
                className="danex-toolbar-btn"
                style={{
                    cursor: 'pointer',
                    borderRadius: 6,
                    border: '1px solid rgba(242, 238, 230, 0.16)',
                    padding: '4px 8px',
                    color: '#b8b1a6',
                }}
            >
                Archives {writable ? '' : '· Browse only'}
            </summary>
            <p style={{ marginTop: 6, maxWidth: 360, color: '#8d877d' }}>ZIP or TAR · 16 MiB input and expanded · 1,000 entries · up to 50 files per extraction</p>
            <select
                style={field}
                aria-label="Archive"
                disabled={busy}
                defaultValue=""
                onChange={(e) => browse(e.currentTarget.value)}
            >
                <option value="">Choose an archive</option>
                {archives.map((file) => (
                    <option key={file.name} disabled={file.size > maxArchiveBytes} value={file.name}>
                        {file.name}
                        {file.size > maxArchiveBytes ? ' (too large)' : ''}
                    </option>
                ))}
            </select>
            <p role="status" style={{ color: '#8d877d' }}>{status}</p>
            <div style={{ maxHeight: 260, overflow: 'auto' }}>
                {entries.map(({ path, size }) => {
                    const checked = selected.includes(path);
                    return (
                        <label key={path} style={{ display: 'block', overflowWrap: 'anywhere' }}>
                            {writable && (
                                <input
                                    type="checkbox"
                                    disabled={busy || (!checked && selected.length >= 50)}
                                    checked={checked}
                                    onChange={() =>
                                        setSelected(
                                            checked ? selected.filter((p) => p !== path) : selected.concat(path)
                                        )
                                    }
                                />
                            )}{' '}
                            <bdi>{path}</bdi> · {size.toLocaleString()} B
                        </label>
                    );
                })}
            </div>
            {writable && entries.length > 0 && (
                <div>
                    <label>
                        New folder in {directory}{' '}
                        <input
                            style={field}
                            value={folder}
                            disabled={busy}
                            onChange={(e) => setFolder(e.currentTarget.value)}
                        />
                    </label>{' '}
                    <button
                        style={field}
                        type="button"
                        disabled={busy || !folder || !selected.length}
                        onClick={extract}
                    >
                        Extract selected ({selected.length})
                    </button>
                </div>
            )}
        </details>
    );
}
