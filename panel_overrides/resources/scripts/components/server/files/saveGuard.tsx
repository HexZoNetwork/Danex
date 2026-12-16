import React from 'react';
import ReactDOM from 'react-dom';
import { diffLines } from 'diff';
import http from '@/api/http';
import getFileContents from '@/api/server/files/getFileContents';

export type EditSource = 'editor' | 'ai';

const overlay: React.CSSProperties = {
    position: 'fixed',
    inset: 0,
    background: 'rgba(0,0,0,.72)',
    zIndex: 10000,
    display: 'grid',
    placeItems: 'center',
    padding: 16,
};
const card: React.CSSProperties = {
    background: '#12110f',
    color: '#e8e2d6',
    width: 'min(92vw, 850px)',
    maxHeight: '88vh',
    overflow: 'auto',
    padding: 20,
    borderRadius: 10,
    border: '1px solid rgba(242, 238, 230, 0.22)',
    boxShadow: '0 24px 60px rgba(0, 0, 0, 0.55)',
};
const button: React.CSSProperties = {
    border: '1px solid rgba(242, 238, 230, 0.24)',
    background: '#181613',
    color: '#e8e2d6',
    borderRadius: 6,
    padding: '6px 12px',
    margin: 4,
};

function Comparison({ before, after }: { before: string; after: string }) {
    const changes = diffLines(before, after, { timeout: 120, maxEditLength: 2000 });

    return changes ? (
        <pre style={{ maxHeight: '50vh', overflow: 'auto', whiteSpace: 'pre-wrap' }}>
            {changes.map((part, i) => (
                <span key={i} style={{ background: part.added ? '#14532d' : part.removed ? '#7f1d1d' : undefined }}>
                    {part.value}
                </span>
            ))}
        </pre>
    ) : (
        <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr' }}>
            {[before, after].map((value, i) => (
                <pre key={i} style={{ overflow: 'auto', maxHeight: '50vh' }}>
                    {value}
                </pre>
            ))}
        </div>
    );
}

function confirmConflict(path: string, remote: string, next: string) {
    return new Promise<boolean>((resolve) => {
        const el = document.createElement('div');
        document.body.appendChild(el);
        const finish = (replace: boolean) => {
            ReactDOM.unmountComponentAtNode(el);
            el.remove();
            resolve(replace);
        };
        ReactDOM.render(
            <div style={overlay}>
                <section style={card} role='dialog' aria-modal='true' aria-label='Save conflict'>
                    <h2>{path} changed on the server</h2>
                    <p>Server copy in red · Your proposed changes in green</p>
                    <Comparison before={remote} after={next} />
                    <button type='button' style={button} autoFocus onClick={() => finish(false)}>
                        Cancel and keep editing
                    </button>
                    <button type='button' style={button} onClick={() => finish(true)}>
                        Replace reviewed server copy
                    </button>
                </section>
            </div>,
            el
        );
    });
}

export async function guardedSave(
    uuid: string,
    path: string,
    base: string | null,
    next: string,
    source: EditSource = 'editor'
): Promise<void> {
    const write = async (expected: string | null) => {
        const hash =
            expected === null
                ? 'new'
                : Array.from(
                      new Uint8Array(await crypto.subtle.digest('SHA-256', new TextEncoder().encode(expected))),
                      (byte) => byte.toString(16).padStart(2, '0')
                  ).join('');
        await http.post(`/api/client/servers/${uuid}/files/write`, next, {
            params: { file: path },
            headers: { 'Content-Type': 'text/plain', 'X-Editor-Base': hash, 'X-Editor-Source': source },
        });
    };
    try {
        await write(base);
    } catch (e) {
        if (base === null || (e as { response?: { status: number } }).response?.status !== 409) throw e;
        const remote = await getFileContents(uuid, path);
        if (remote === next) return;
        if (!(await confirmConflict(path, remote, next))) throw new Error('Save cancelled. Your edits are still open.');
        await write(remote);
    }
}
