import React, { useEffect, useState } from 'react';
import { createPortal } from 'react-dom';
import { FontAwesomeIcon } from '@fortawesome/react-fontawesome';
import { faChevronLeft, faChevronRight, faDownload, faFileAlt, faTimes } from '@fortawesome/free-solid-svg-icons';
import tw from 'twin.macro';
import { join } from 'pathe';
import http, { httpErrorToHuman } from '@/api/http';
import Spinner from '@/components/elements/Spinner';
import { FileObject } from '@/api/server/files/loadDirectory';
import { bytesToString } from '@/lib/formatters';
import { PreviewKind, previewKind } from './preview';

type Props = {
    uuid: string;
    directory: string;
    files: FileObject[];
    index: number;
    onClose: () => void;
    onNavigate: (index: number) => void;
};

const kindLabel: Record<PreviewKind, string> = {
    image: 'Image',
    audio: 'Audio',
    video: 'Video',
    pdf: 'PDF document',
};

export default ({ uuid, directory, files, index, onClose, onNavigate }: Props) => {
    const file = files[index];
    const kind = file ? previewKind(file.name) : null;
    const [url, setUrl] = useState('');
    const [loading, setLoading] = useState(false);
    const [error, setError] = useState('');

    useEffect(() => {
        if (!file || !kind) return;

        let cancelled = false;
        setUrl('');
        setError('');
        setLoading(true);

        http.get(`/api/client/servers/${uuid}/files/download`, { params: { file: join(directory, file.name) } })
            .then(({ data }) => {
                const next = data?.attributes?.url;
                if (typeof next === 'string' && next.length > 0) {
                    if (!cancelled) setUrl(next);
                    return;
                }
                throw new Error('Download URL is unavailable.');
            })
            .catch((requestError) => {
                if (!cancelled) setError(httpErrorToHuman(requestError));
            })
            .finally(() => {
                if (!cancelled) setLoading(false);
            });

        return () => {
            cancelled = true;
        };
    }, [uuid, directory, file?.name, kind]);

    useEffect(() => {
        const onKeyDown = (event: KeyboardEvent) => {
            if (event.key === 'Escape') onClose();
            if (event.key === 'ArrowLeft' && index > 0) onNavigate(index - 1);
            if (event.key === 'ArrowRight' && index < files.length - 1) onNavigate(index + 1);
        };

        window.addEventListener('keydown', onKeyDown);
        return () => window.removeEventListener('keydown', onKeyDown);
    }, [index, files.length, onClose, onNavigate]);

    useEffect(() => {
        const previous = document.body.style.overflow;
        document.body.style.overflow = 'hidden';
        return () => {
            document.body.style.overflow = previous;
        };
    }, []);

    if (!file || !kind) return null;

    const download = () => {
        if (url) window.location.assign(url);
    };

    const media = () => {
        if (loading) return <Spinner size={'large'} centered />;
        if (error) {
            return (
                <div css={tw`flex max-w-md flex-col items-center gap-2 px-4 text-center`}>
                    <FontAwesomeIcon icon={faFileAlt} css={tw`text-2xl`} style={{ color: '#b0aaa0' }} />
                    <p css={tw`text-sm`} style={{ color: '#d8d2c7' }}>{error}</p>
                    <button
                        type={'button'}
                        css={tw`mt-2 rounded-full px-4 py-2 text-xs font-semibold`}
                        style={{ background: '#e8e2d6', color: '#0a0908' }}
                        onClick={onClose}
                    >
                        Close
                    </button>
                </div>
            );
        }
        if (!url) return null;

        if (kind === 'image') {
            return <img src={url} alt={file.name} css={tw`max-h-full max-w-full object-contain`} style={{ maxHeight: '72vh' }} />;
        }

        if (kind === 'video') {
            return (
                <video
                    key={url}
                    src={url}
                    controls
                    autoPlay
                    css={tw`max-h-full max-w-full`}
                    style={{ maxHeight: '72vh', background: '#000' }}
                />
            );
        }

        if (kind === 'audio') {
            return (
                <div css={tw`flex w-full max-w-xl flex-col items-center gap-4 rounded-xl border p-6`} style={{ borderColor: 'rgba(242, 238, 230, 0.2)', background: '#12110f' }}>
                    <FontAwesomeIcon icon={faFileAlt} css={tw`text-3xl`} style={{ color: '#b0aaa0' }} />
                    <p css={tw`max-w-full truncate text-sm`} style={{ color: '#d8d2c7' }}>{file.name}</p>
                    <audio key={url} src={url} controls autoPlay css={tw`w-full`} />
                </div>
            );
        }

        return (
            <iframe
                src={url}
                title={file.name}
                style={{ width: 'min(92vw, 1100px)', height: '72vh', border: 0, background: '#fff' }}
            />
        );
    };

    return createPortal(
        <div
            css={tw`fixed inset-0 z-50 flex items-center justify-center p-2 sm:p-5`}
            style={{ background: 'rgba(0, 0, 0, 0.84)' }}
            onMouseDown={onClose}
            role={'dialog'}
            aria-modal={'true'}
            aria-label={`Preview ${file.name}`}
        >
            <div
                css={tw`flex max-h-full w-full max-w-6xl flex-col overflow-hidden rounded-xl border shadow-2xl`}
                style={{ background: '#12110f', borderColor: 'rgba(242, 238, 230, 0.28)' }}
                onMouseDown={(event) => event.stopPropagation()}
            >
                <div css={tw`flex items-center gap-2 border-b px-3 py-2`} style={{ borderColor: 'rgba(242, 238, 230, 0.16)', background: '#181613' }}>
                    <button
                        type={'button'}
                        aria-label={'Previous file'}
                        title={'Previous file'}
                        disabled={index <= 0}
                        css={tw`rounded-full p-2 text-neutral-300 transition hover:bg-neutral-800 disabled:cursor-not-allowed disabled:opacity-30`}
                        onClick={() => onNavigate(index - 1)}
                    >
                        <FontAwesomeIcon icon={faChevronLeft} />
                    </button>
                    <button
                        type={'button'}
                        aria-label={'Next file'}
                        title={'Next file'}
                        disabled={index >= files.length - 1}
                        css={tw`rounded-full p-2 text-neutral-300 transition hover:bg-neutral-800 disabled:cursor-not-allowed disabled:opacity-30`}
                        onClick={() => onNavigate(index + 1)}
                    >
                        <FontAwesomeIcon icon={faChevronRight} />
                    </button>
                    <div css={tw`min-w-0 flex-1 px-1`}>
                        <p css={tw`truncate text-sm font-semibold`} style={{ color: '#f2eee6' }}>{file.name}</p>
                        <p css={tw`text-2xs tracking-wide`} style={{ color: '#8f897f' }}>
                            {kindLabel[kind]} · {bytesToString(file.size)}
                        </p>
                    </div>
                    <button
                        type={'button'}
                        aria-label={'Download file'}
                        title={'Download file'}
                        disabled={!url}
                        css={tw`rounded-full p-2 text-neutral-300 transition hover:bg-neutral-800 disabled:cursor-not-allowed disabled:opacity-30`}
                        onClick={download}
                    >
                        <FontAwesomeIcon icon={faDownload} />
                    </button>
                    <button
                        type={'button'}
                        aria-label={'Close preview'}
                        title={'Close preview'}
                        css={tw`rounded-full p-2 text-neutral-300 transition hover:bg-neutral-800`}
                        onClick={onClose}
                    >
                        <FontAwesomeIcon icon={faTimes} />
                    </button>
                </div>
                <div css={tw`flex min-h-0 flex-1 items-center justify-center overflow-auto p-2 sm:p-4`} style={{ background: '#0a0908' }}>
                    {media()}
                </div>
                <div css={tw`flex items-center justify-between border-t px-3 py-1.5 text-2xs tracking-wide`} style={{ borderColor: 'rgba(242, 238, 230, 0.12)', color: '#8f897f', background: '#181613' }}>
                    <span>{index + 1} / {files.length}</span>
                    <span>Use ← → to move · Esc to close</span>
                </div>
            </div>
        </div>,
        document.body
    );
};
