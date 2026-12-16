import { v4 } from 'uuid';
import { ChunkUpload, UploadControl } from './chunkUpload';
import http from '@/api/http';
import tw from 'twin.macro';
import { Button } from '@/components/elements/button/index';
import React, { useEffect, useRef, useState } from 'react';
import { ModalMask } from '@/components/elements/Modal';
import Fade from '@/components/elements/Fade';
import useEventListener from '@/plugins/useEventListener';
import { useFlashKey } from '@/plugins/useFlash';
import useFileManagerSwr from '@/plugins/useFileManagerSwr';
import { ServerContext } from '@/state/server';
import { WithClassname } from '@/components/types';
import Portal from '@/components/elements/Portal';
import { CloudUploadIcon } from '@heroicons/react/outline';
import { FontAwesomeIcon } from '@fortawesome/react-fontawesome';
import { faFolderOpen, faUpload } from '@fortawesome/free-solid-svg-icons';
import { join } from 'pathe';
import style from './style.module.css';

const MAX_FOLDER_FILES = 2_000;
const UPLOAD_CONCURRENCY = 4;

type PreparedUpload = { file: File; path: string };
type FsEntry = {
    isFile: boolean;
    isDirectory: boolean;
    name: string;
    fullPath: string;
    file?: (success: (file: File) => void, error?: (error: DOMException) => void) => void;
    createReader?: () => FsReader;
};
type FsReader = {
    readEntries: (success: (entries: FsEntry[]) => void, error?: (error: DOMException) => void) => void;
};

const trimPath = (value: string) => value.replace(/\\/g, '/').replace(/^\/+/, '').replace(/\/+$/, '');

const errorMessage = (error: any): string =>
    String(error?.response?.data?.errors?.[0]?.detail || error?.response?.data?.message || error?.message || '').toLowerCase();

const folderAlreadyExists = (error: any) =>
    error?.response?.status === 409 || errorMessage(error).includes('already exists') || errorMessage(error).includes('file exists');

const readFileEntry = (entry: FsEntry) =>
    new Promise<File>((resolve, reject) => {
        if (!entry.file) {
            reject(new Error(`Unable to read ${entry.name}.`));
            return;
        }
        entry.file(resolve, reject);
    });

const readAllEntries = (reader: FsReader) =>
    new Promise<FsEntry[]>((resolve, reject) => {
        const entries: FsEntry[] = [];
        const read = () =>
            reader.readEntries((batch) => {
                if (!batch.length) {
                    resolve(entries);
                    return;
                }
                entries.push(...batch);
                read();
            }, reject);
        read();
    });

const walkEntry = async (entry: FsEntry, files: PreparedUpload[], directories: Set<string>): Promise<void> => {
    if (files.length + directories.size > MAX_FOLDER_FILES) {
        throw new Error(`Folder upload is limited to ${MAX_FOLDER_FILES} entries.`);
    }

    if (entry.isFile) {
        const file = await readFileEntry(entry);
        files.push({ file, path: trimPath(entry.fullPath || file.name) });
        return;
    }

    if (!entry.isDirectory) return;

    const path = trimPath(entry.fullPath || entry.name);
    if (path) directories.add(path);
    const reader = entry.createReader?.();
    if (!reader) return;

    const children = await readAllEntries(reader);
    for (const child of children) {
        await walkEntry(child, files, directories);
    }
};

const collectDropEntries = async (
    dataTransfer: DataTransfer
): Promise<{ files: PreparedUpload[]; directories: Set<string> }> => {
    const entries = Array.from(dataTransfer.items || [])
        .map((item) => (item as any).webkitGetAsEntry?.() as FsEntry | null)
        .filter((entry): entry is FsEntry => Boolean(entry));
    const files: PreparedUpload[] = [];
    const directories = new Set<string>();

    if (!entries.length) {
        Array.from(dataTransfer.files).forEach((file) => {
            files.push({ file, path: trimPath(file.webkitRelativePath || file.name) });
        });
        return { files, directories };
    }

    for (const entry of entries) {
        await walkEntry(entry, files, directories);
    }

    const seen = new Set<string>();
    return {
        files: files.filter((item) => {
            if (seen.has(item.path)) return false;
            seen.add(item.path);
            return true;
        }),
        directories,
    };
};

const collectDirectories = (paths: string[]) => {
    const directories = new Set<string>();
    paths.forEach((path) => {
        const segments = path.split('/').filter(Boolean);
        for (let index = 1; index < segments.length; index++) {
            directories.add(segments.slice(0, index).join('/'));
        }
    });

    return directories;
};

function isFileOrDirectory(event: DragEvent): boolean {
    if (!event.dataTransfer?.types) {
        return false;
    }

    return Array.from(event.dataTransfer.types).some((value) => value.toLowerCase() === 'files');
}

export default ({ className }: WithClassname) => {
    const fileUploadInput = useRef<HTMLInputElement>(null);
    const folderUploadInput = useRef<HTMLInputElement>(null);

    const [visible, setVisible] = useState(false);
    const timeouts = useRef<NodeJS.Timeout[]>([]);

    const { mutate } = useFileManagerSwr();
    const { addError, clearAndAddHttpError } = useFlashKey('files');

    const uuid = ServerContext.useStoreState((state) => state.server.data!.uuid);
    const directory = ServerContext.useStoreState((state) => state.files.directory);
    const { removeFileUpload, pushFileUpload } = ServerContext.useStoreActions(
        (actions) => actions.files
    );

    useEventListener(
        'dragenter',
        (e) => {
            e.preventDefault();
            e.stopPropagation();
            if (isFileOrDirectory(e)) {
                setVisible(true);
            }
        },
        { capture: true }
    );

    useEventListener(
        'dragover',
        (e) => {
            if (!isFileOrDirectory(e)) return;
            e.preventDefault();
            e.stopPropagation();
            setVisible(true);
        },
        { capture: true }
    );

    useEventListener(
        'dragleave',
        (e) => {
            const event = e as DragEvent;
            if (
                event.clientX <= 0 ||
                event.clientY <= 0 ||
                event.clientX >= window.innerWidth ||
                event.clientY >= window.innerHeight
            ) {
                setVisible(false);
            }
        },
        { capture: true }
    );

    useEventListener(
        'drop',
        (e) => {
            if (!isFileOrDirectory(e)) return;
            e.preventDefault();
            e.stopPropagation();
            setVisible(false);
            if (e.dataTransfer) {
                void onDropSubmission(e.dataTransfer);
            }
        },
        { capture: true }
    );

    useEventListener('keydown', () => setVisible(false));

    useEffect(() => {
        return () => timeouts.current.forEach(clearTimeout);
    }, []);

    const active = useRef(new Set<string>());

    const createDirectories = async (directories: Set<string>) => {
        const ordered = Array.from(directories)
            .filter(Boolean)
            .sort((left, right) => {
                const depth = left.split('/').length - right.split('/').length;
                return depth === 0 ? left.localeCompare(right) : depth;
            });

        for (const path of ordered) {
            const segments = path.split('/');
            const name = segments.pop();
            if (!name) continue;
            const parent = segments.join('/');

            try {
                await http.post(`/api/client/servers/${uuid}/files/create-folder`, {
                    root: join(directory, parent),
                    name,
                });
            } catch (error) {
                if (!folderAlreadyExists(error)) throw error;
            }
        }
    };

    const uploadOne = async ({ file, path }: PreparedUpload) => {
        const target = join('/', directory, path);
        if (active.current.has(target)) return;
        const id = v4();
        active.current.add(target);
        const job: ChunkUpload = new ChunkUpload(file, async (action, offset, chunk, replace) => {
            const form = new FormData();
            form.append('upload_id', id);
            form.append('path', target);
            form.append('size', String(file.size));
            form.append('action', action);
            form.append('offset', String(offset));
            form.append('replace', replace ? '1' : '0');
            if (chunk) form.append('chunk', chunk, 'chunk.bin');
            const { data } = await http.post(`/api/client/servers/${uuid}/files/upload-chunk`, form, {
                headers: { 'Content-Type': 'multipart/form-data' },
                timeout: action === 'finish' ? 320000 : 120000,
            });
            return data.offset;
        }, () => {
            if (job.state === 'Cancelled') {
                active.current.delete(target);
                removeFileUpload(target);
                return;
            }
            pushFileUpload({ name: target, data: { abort: control, loaded: job.loaded, total: file.size } });
            if (job.state === 'Complete') {
                timeouts.current.push(setTimeout(() => {
                    active.current.delete(target);
                    removeFileUpload(target);
                    void mutate();
                }, 500));
            }
        });
        const control: UploadControl = new UploadControl(job);
        await job.start();
    };

    const uploadEntries = async (prepared: PreparedUpload[], directories: Set<string>) => {
        clearAndAddHttpError();

        if (!prepared.length) {
            addError('No files were found to upload.', 'Error');
            return;
        }
        if (prepared.length > MAX_FOLDER_FILES) {
            addError(`Upload is limited to ${MAX_FOLDER_FILES} files at a time.`, 'Error');
            return;
        }

        try {
            await createDirectories(directories);
        } catch (error) {
            clearAndAddHttpError(error);
            return;
        }

        const queue = [...prepared];
        const failed: { path: string; error: unknown }[] = [];
        const worker = async () => {
            while (queue.length) {
                const item = queue.shift();
                if (!item) break;
                try {
                    await uploadOne(item);
                } catch (error) {
                    failed.push({ path: item.path, error });
                    active.current.delete(join('/', directory, item.path));
                }
            }
        };

        await Promise.all(
            Array.from({ length: Math.min(UPLOAD_CONCURRENCY, queue.length) }, () => worker())
        );
        await mutate();

        if (failed.length) {
            addError(`${failed.length} of ${prepared.length} files failed to upload.`, 'Error');
            clearAndAddHttpError(failed[0].error);
        }
    };

    const onFileSubmission = (files: FileList | File[]) => {
        const prepared = Array.from(files).map((file) => ({
            file,
            path: trimPath(file.webkitRelativePath || file.name),
        }));
        void uploadEntries(prepared, collectDirectories(prepared.map((item) => item.path)));
    };

    const onFolderSubmission = (files: FileList | File[]) => {
        const prepared = Array.from(files).map((file) => ({
            file,
            path: trimPath(file.webkitRelativePath || file.name),
        }));
        void uploadEntries(prepared, collectDirectories(prepared.map((item) => item.path)));
    };

    const onDropSubmission = async (dataTransfer: DataTransfer) => {
        try {
            const { files, directories } = await collectDropEntries(dataTransfer);
            await uploadEntries(files, directories);
        } catch (error) {
            clearAndAddHttpError(error);
        }
    };

    return (
        <>
            <Portal>
                <Fade appear in={visible} timeout={75} key={'upload_modal_mask'} unmountOnExit>
                    <ModalMask
                        onClick={() => setVisible(false)}
                        onDragOver={(e) => e.preventDefault()}
                        onDrop={(e) => {
                            e.preventDefault();
                            e.stopPropagation();

                            setVisible(false);
                            if (e.dataTransfer) {
                                void onDropSubmission(e.dataTransfer);
                            }
                        }}
                    >
                        <div className={'w-full flex items-center justify-center pointer-events-none'}>
                            <div
                                className={
                                    'flex items-center space-x-4 bg-black w-full ring-4 ring-neutral-200 ring-opacity-60 rounded p-6 mx-10 max-w-sm'
                                }
                            >
                                <CloudUploadIcon className={'w-10 h-10 flex-shrink-0'} />
                                <p className={'font-header flex-1 text-lg text-neutral-100 text-center'}>
                                    Drag and drop files or folders to upload.
                                </p>
                            </div>
                        </div>
                    </ModalMask>
                </Fade>
            </Portal>
            <input
                type={'file'}
                ref={fileUploadInput}
                css={tw`hidden`}
                onChange={(e) => {
                    if (!e.currentTarget.files) return;

                    onFileSubmission(e.currentTarget.files);
                    if (fileUploadInput.current) {
                        fileUploadInput.current.value = '';
                    }
                }}
                multiple
            />
            <input
                type={'file'}
                ref={folderUploadInput}
                css={tw`hidden`}
                onChange={(e) => {
                    if (!e.currentTarget.files) return;

                    onFolderSubmission(e.currentTarget.files);
                    if (folderUploadInput.current) {
                        folderUploadInput.current.value = '';
                    }
                }}
                multiple
                {...({ webkitdirectory: '', directory: '' } as any)}
            />
            <Button
                className={className}
                title={'Upload files'}
                aria-label={'Upload files'}
                variant={'secondary'}
                onClick={() => fileUploadInput.current && fileUploadInput.current.click()}
            >
                <FontAwesomeIcon icon={faUpload} className={style.action_icon} />
                <span className={style.action_label}>Upload</span>
            </Button>
            <Button
                className={className}
                title={'Upload folder'}
                aria-label={'Upload folder'}
                variant={'secondary'}
                onClick={() => folderUploadInput.current && folderUploadInput.current.click()}
            >
                <FontAwesomeIcon icon={faFolderOpen} className={style.action_icon} />
                <span className={style.action_label}>Upload folder</span>
            </Button>
        </>
    );
};
