import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { httpErrorToHuman } from '@/api/http';
import { CSSTransition } from 'react-transition-group';
import Spinner from '@/components/elements/Spinner';
import FileObjectRow from '@/components/server/files/FileObjectRow';
import FileManagerBreadcrumbs from '@/components/server/files/FileManagerBreadcrumbs';
import { FileObject } from '@/api/server/files/loadDirectory';
import NewDirectoryButton from '@/components/server/files/NewDirectoryButton';
import { NavLink, useLocation } from 'react-router-dom';
import Can from '@/components/elements/Can';
import { ServerError } from '@/components/elements/ScreenBlock';
import tw from 'twin.macro';
import { Button } from '@/components/elements/button/index';
import Select from '@/components/elements/Select';
import { FontAwesomeIcon } from '@fortawesome/react-fontawesome';
import { faArrowDown, faArrowUp, faFileAlt, faSearch, faTimes } from '@fortawesome/free-solid-svg-icons';
import { ServerContext } from '@/state/server';
import useFileManagerSwr from '@/plugins/useFileManagerSwr';
import MassActionsBar from '@/components/server/files/MassActionsBar';
import UploadButton from '@/components/server/files/UploadButton';
import FileUploadProgress from '@/components/server/files/FileUploadProgress';
import FilePreviewModal from '@/components/server/files/FilePreviewModal';
import ServerContentBlock from '@/components/elements/ServerContentBlock';
import { useStoreActions } from '@/state/hooks';
import ErrorBoundary from '@/components/elements/ErrorBoundary';
import { FileActionCheckbox } from '@/components/server/files/SelectFileCheckbox';
import { hashToPath } from '@/helpers';
import { isPreviewable } from '@/components/server/files/preview';
import style from './style.module.css';

type SortKey = 'name' | 'size' | 'modified' | 'type';
type SortDirection = 'asc' | 'desc';

const extensionOf = (name: string) => {
    const dot = name.lastIndexOf('.');
    return dot > 0 ? name.slice(dot + 1).toLowerCase() : '';
};

const dedupeFiles = (files: FileObject[]) => {
    const seen = new Set<string>();
    return files.filter((file) => {
        if (seen.has(file.name)) return false;
        seen.add(file.name);
        return true;
    });
};

const sortFiles = (files: FileObject[], key: SortKey, direction: SortDirection): FileObject[] => {
    const folders = files
        .filter((file) => !file.isFile)
        .sort((left, right) => left.name.localeCompare(right.name));
    const regularFiles = files
        .filter((file) => file.isFile)
        .sort((left, right) => {
            let result = 0;
            if (key === 'size') result = left.size - right.size;
            if (key === 'modified') result = left.modifiedAt.getTime() - right.modifiedAt.getTime();
            if (key === 'type') result = extensionOf(left.name).localeCompare(extensionOf(right.name));
            if (result === 0) result = left.name.localeCompare(right.name);

            return direction === 'desc' ? -result : result;
        });

    return [...folders, ...regularFiles];
};

export default () => {
    const id = ServerContext.useStoreState((state) => state.server.data!.id);
    const uuid = ServerContext.useStoreState((state) => state.server.data!.uuid);
    const { hash } = useLocation();
    const { data: files, error, mutate } = useFileManagerSwr();
    const directory = ServerContext.useStoreState((state) => state.files.directory);
    const clearFlashes = useStoreActions((actions) => actions.flashes.clearFlashes);
    const setDirectory = ServerContext.useStoreActions((actions) => actions.files.setDirectory);

    const setSelectedFiles = ServerContext.useStoreActions((actions) => actions.files.setSelectedFiles);
    const selectedFilesLength = ServerContext.useStoreState((state) => state.files.selectedFiles.length);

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

    const filteredFiles = useMemo(() => {
        if (!files) return [];
        const normalized = query.trim().toLowerCase();
        const matching = normalized
            ? dedupeFiles(files).filter((file) => file.name.toLowerCase().includes(normalized))
            : dedupeFiles(files);

        return sortFiles(matching, sortKey, sortDirection);
    }, [files, query, sortKey, sortDirection]);

    const visibleFiles = filteredFiles.slice(0, visibleCount);
    const previewFiles = useMemo(
        () => filteredFiles.filter((file) => file.isFile && isPreviewable(file.name)),
        [filteredFiles]
    );
    const previewIndex = previewName ? previewFiles.findIndex((file) => file.name === previewName) : -1;

    useEffect(() => {
        if (previewName && previewIndex < 0) setPreviewName(null);
    }, [previewName, previewIndex]);

    const onSelectAllClick = (e: React.ChangeEvent<HTMLInputElement>) => {
        setSelectedFiles(e.currentTarget.checked ? filteredFiles.map((file) => file.name) : []);
    };

    const onPreview = useCallback((name: string) => setPreviewName(name), []);
    const onNavigatePreview = useCallback(
        (index: number) => setPreviewName(previewFiles[index]?.name ?? null),
        [previewFiles]
    );

    if (error) {
        return <ServerError message={httpErrorToHuman(error)} onRetry={() => mutate()} />;
    }

    return (
        <ServerContentBlock title={'File Manager'} showFlashKey={'files'}>
            <ErrorBoundary>
                <div
                    className={'flex flex-col md:flex-row md:items-center mb-4 rounded-lg border p-2.5 sm:p-3 gap-2.5 sm:gap-3'}
                    style={{
                        background: '#12110f',
                        borderColor: 'rgba(242, 238, 230, 0.22)',
                        boxShadow: '0 18px 48px rgba(0, 0, 0, 0.42)',
                    }}
                >
                    <FileManagerBreadcrumbs
                        renderLeft={
                            <FileActionCheckbox
                                type={'checkbox'}
                                css={tw`mx-1 sm:mx-2`}
                                checked={filteredFiles.length > 0 && selectedFilesLength === filteredFiles.length}
                                onChange={onSelectAllClick}
                            />
                        }
                    />
                    <Can action={'file.create'}>
                        <div className={style.manager_actions}>
                            <NewDirectoryButton />
                            <UploadButton />
                            <NavLink to={`/server/${id}/files/new${window.location.hash}`} aria-label={'Create new file'}>
                                <Button title={'Create new file'}>
                                    <FontAwesomeIcon icon={faFileAlt} className={style.action_icon} />
                                    <span className={style.action_label}>New File</span>
                                </Button>
                            </NavLink>
                        </div>
                    </Can>
                </div>
                <div
                    className={'mb-4 flex flex-col gap-2 rounded-lg border p-2.5 sm:flex-row sm:items-center'}
                    style={{
                        background: '#12110f',
                        borderColor: 'rgba(242, 238, 230, 0.16)',
                    }}
                >
                    <div css={tw`relative min-w-0 flex-1`}>
                        <FontAwesomeIcon
                            icon={faSearch}
                            css={tw`pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-xs`}
                            style={{ color: '#8f897f' }}
                        />
                        <input
                            value={query}
                            onChange={(event) => setQuery(event.currentTarget.value)}
                            placeholder={'Search this directory…'}
                            aria-label={'Search this directory'}
                            css={tw`w-full rounded-lg border py-2 pl-8 pr-8 text-sm text-neutral-100 focus:outline-none`}
                            style={{ background: '#181613', borderColor: 'rgba(242, 238, 230, 0.24)' }}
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
                    <div css={tw`flex items-center gap-2`}>
                        <div css={tw`w-36`}>
                            <Select value={sortKey} onChange={(event) => setSortKey(event.currentTarget.value as SortKey)}>
                                <option value={'name'}>Sort: Name</option>
                                <option value={'size'}>Sort: Size</option>
                                <option value={'modified'}>Sort: Modified</option>
                                <option value={'type'}>Sort: Type</option>
                            </Select>
                        </div>
                        <button
                            type={'button'}
                            title={sortDirection === 'asc' ? 'Ascending' : 'Descending'}
                            aria-label={sortDirection === 'asc' ? 'Sort ascending' : 'Sort descending'}
                            css={tw`flex h-10 w-10 items-center justify-center rounded-lg border text-neutral-300 transition hover:text-neutral-100`}
                            style={{ background: '#181613', borderColor: 'rgba(242, 238, 230, 0.24)' }}
                            onClick={() => setSortDirection((current) => (current === 'asc' ? 'desc' : 'asc'))}
                        >
                            <FontAwesomeIcon icon={sortDirection === 'asc' ? faArrowUp : faArrowDown} />
                        </button>
                    </div>
                    <p css={tw`text-2xs tracking-wide text-neutral-500 sm:ml-2 sm:whitespace-nowrap`}>
                        {filteredFiles.length === 0
                            ? 'No matches'
                            : `Showing ${Math.min(visibleCount, filteredFiles.length)} of ${filteredFiles.length}${query ? ' matching' : ''}`}
                    </p>
                </div>
            </ErrorBoundary>
            <FileUploadProgress />
            {!files ? (
                <Spinner size={'large'} centered />
            ) : (
                <>
                    {!files.length ? (
                        <p css={tw`text-sm text-neutral-400 text-center`}>This directory seems to be empty.</p>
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
                            <div>
                                {visibleFiles.map((file) => (
                                    <FileObjectRow key={file.key} file={file} onPreview={onPreview} />
                                ))}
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
                        </CSSTransition>
                    )}
                </>
            )}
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
};
