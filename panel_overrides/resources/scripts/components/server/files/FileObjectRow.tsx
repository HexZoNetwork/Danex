import { FontAwesomeIcon } from '@fortawesome/react-fontawesome';
import { faFileAlt, faFileArchive, faFileImport, faFolder } from '@fortawesome/free-solid-svg-icons';
import { encodePathSegments } from '@/helpers';
import { differenceInHours, format, formatDistanceToNow } from 'date-fns';
import React, { memo } from 'react';
import { FileObject } from '@/api/server/files/loadDirectory';
import FileDropdownMenu from '@/components/server/files/FileDropdownMenu';
import { ServerContext } from '@/state/server';
import { NavLink, useRouteMatch } from 'react-router-dom';
import isEqual from 'react-fast-compare';
import SelectFileCheckbox from '@/components/server/files/SelectFileCheckbox';
import { usePermissions } from '@/plugins/usePermissions';
import { join } from 'pathe';
import { bytesToString } from '@/lib/formatters';
import { isPreviewable } from '@/components/server/files/preview';
import styles from './style.module.css';

const Clickable: React.FC<{ file: FileObject; onPreview?: (name: string) => void; compact?: boolean }> = memo(
    ({ file, children, onPreview, compact }) => {
        const [canRead] = usePermissions(['file.read']);
        const [canReadContents] = usePermissions(['file.read-content']);
        const directory = ServerContext.useStoreState((state) => state.files.directory);

        const match = useRouteMatch();
        const layout = compact ? { gridTemplateColumns: '32px minmax(0,1fr)' } : undefined;
        const previewable = file.isFile && isPreviewable(file.name) && canReadContents && Boolean(onPreview);

        if (previewable && onPreview) {
            return (
                <button
                    type={'button'}
                    className={styles.details}
                    style={{
                        ...layout,
                        background: 'transparent',
                        border: 0,
                        padding: 0,
                        color: 'inherit',
                        font: 'inherit',
                        textAlign: 'left',
                        cursor: 'pointer',
                    }}
                    onClick={() => onPreview(file.name)}
                    aria-label={`Preview ${file.name}`}
                >
                    {children}
                </button>
            );
        }

        return (file.isFile && (!file.isEditable() || !canReadContents)) || (!file.isFile && !canRead) ? (
            <div className={styles.details} style={layout}>
                {children}
            </div>
        ) : (
            <NavLink
                draggable={false}
                style={layout}
                className={styles.details}
                to={`${match.url}${file.isFile ? '/edit' : ''}#${encodePathSegments(join(directory, file.name))}`}
            >
                {children}
            </NavLink>
        );
    },
    isEqual
);

const formattedModifiedAt = (date: Date) =>
    Math.abs(differenceInHours(date, new Date())) > 48
        ? format(date, 'MMM do, yyyy h:mma')
        : formatDistanceToNow(date, { addSuffix: true });

interface RowProps extends React.HTMLAttributes<HTMLDivElement> {
    file: FileObject;
    onPreview?: (name: string) => void;
    onPin?: () => void;
    pinned?: boolean;
    compact?: boolean;
    grid?: boolean;
}
const FileObjectRow = ({ file, onPreview, onPin, pinned, compact, grid, ...events }: RowProps) => {
    const modifiedAt = formattedModifiedAt(file.modifiedAt);
    const sizeLabel = file.isFile ? bytesToString(file.size) : 'Folder';
    const modifiedTitle = file.modifiedAt.toString();

    return (
        <div
            {...events}
            className={`${styles.file_row}${grid ? ' ' + styles.file_row_grid : ''}`}
            style={{ gridTemplateColumns: '40px minmax(0,1fr) 66px' }}
            key={file.name}
            onContextMenu={(e) => {
                e.preventDefault();
                e.stopPropagation();
                window.dispatchEvent(
                    new CustomEvent(`pterodactyl:files:ctx:${file.key}`, { detail: { x: e.clientX, y: e.clientY } })
                );
            }}
        >
            <div className={styles.select_cell}>
                <SelectFileCheckbox name={file.name} />
            </div>
            <Clickable compact={compact} file={file} onPreview={onPreview}>
                <div className={styles.icon_wrap} data-file-type={file.isFile ? 'file' : 'folder'} aria-hidden>
                    {file.isFile ? (
                        <FontAwesomeIcon
                            icon={file.isSymlink ? faFileImport : file.isArchiveType() ? faFileArchive : faFileAlt}
                        />
                    ) : (
                        <FontAwesomeIcon icon={faFolder} />
                    )}
                </div>
                <div className={styles.content}>
                    <div className={styles.name}>{file.name}</div>
                    <div
                        className={styles.meta_mobile}
                        style={compact ? { display: 'flex' } : undefined}
                        title={modifiedTitle}
                    >
                        <span>{sizeLabel}</span>
                        <span className={styles.meta_dot}>•</span>
                        <span>{modifiedAt}</span>
                    </div>
                </div>
                {!compact && (
                    <>
                        <div className={styles.size_desktop}>{file.isFile ? sizeLabel : null}</div>
                        <div className={styles.date_desktop} title={modifiedTitle}>
                            {modifiedAt}
                        </div>
                    </>
                )}
            </Clickable>
            <div className={styles.actions}>
                {onPin && (
                    <button
                        type="button"
                        aria-pressed={pinned}
                        title={pinned ? 'Unpin' : 'Pin to top'}
                        aria-label={`${pinned ? 'Unpin' : 'Pin'} ${file.name}`}
                        className={styles.pin_toggle}
                        onClick={onPin}
                    >
                        {pinned ? '★' : '☆'}
                    </button>
                )}
                <FileDropdownMenu file={file} />
            </div>
        </div>
    );
};

export default memo(FileObjectRow);
