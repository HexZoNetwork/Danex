import React, { useEffect, useMemo } from 'react';
import { createPortal } from 'react-dom';
import { FontAwesomeIcon } from '@fortawesome/react-fontawesome';
import { faCode, faTimes } from '@fortawesome/free-solid-svg-icons';
import tw from 'twin.macro';

type DiffOp = { type: 'same' | 'add' | 'remove'; text: string };
type DiffRow = { op: DiffOp; gap: boolean };

export type DiffHunk = {
    from: { line: number; ch: number };
    to: { line: number; ch: number };
    text: string;
};

const DIFF_CELL_BUDGET = 4_000_000;
const MAX_RENDERED_ROWS = 3_000;

const diffLines = (before: string, after: string): DiffOp[] => {
    const beforeLines = before.split('\n');
    const afterLines = after.split('\n');
    const operations: DiffOp[] = [];

    let start = 0;
    while (start < beforeLines.length && start < afterLines.length && beforeLines[start] === afterLines[start]) {
        operations.push({ type: 'same', text: beforeLines[start] });
        start++;
    }

    let endBefore = beforeLines.length;
    let endAfter = afterLines.length;
    while (endBefore > start && endAfter > start && beforeLines[endBefore - 1] === afterLines[endAfter - 1]) {
        endBefore--;
        endAfter--;
    }

    const beforeMiddle = beforeLines.slice(start, endBefore);
    const afterMiddle = afterLines.slice(start, endAfter);

    if (beforeMiddle.length * afterMiddle.length > DIFF_CELL_BUDGET) {
        beforeMiddle.forEach((text) => operations.push({ type: 'remove', text }));
        afterMiddle.forEach((text) => operations.push({ type: 'add', text }));
    } else {
        const rows = beforeMiddle.length + 1;
        const columns = afterMiddle.length + 1;
        const table: Uint32Array[] = Array.from({ length: rows }, () => new Uint32Array(columns));

        for (let i = 1; i < rows; i++) {
            for (let j = 1; j < columns; j++) {
                table[i][j] =
                    beforeMiddle[i - 1] === afterMiddle[j - 1]
                        ? table[i - 1][j - 1] + 1
                        : Math.max(table[i - 1][j], table[i][j - 1]);
            }
        }

        const reversed: DiffOp[] = [];
        let i = beforeMiddle.length;
        let j = afterMiddle.length;
        while (i > 0 && j > 0) {
            if (beforeMiddle[i - 1] === afterMiddle[j - 1]) {
                reversed.push({ type: 'same', text: beforeMiddle[i - 1] });
                i--;
                j--;
            } else if (table[i - 1][j] >= table[i][j - 1]) {
                reversed.push({ type: 'remove', text: beforeMiddle[i - 1] });
                i--;
            } else {
                reversed.push({ type: 'add', text: afterMiddle[j - 1] });
                j--;
            }
        }
        while (i > 0) {
            reversed.push({ type: 'remove', text: beforeMiddle[i - 1] });
            i--;
        }
        while (j > 0) {
            reversed.push({ type: 'add', text: afterMiddle[j - 1] });
            j--;
        }
        operations.push(...reversed.reverse());
    }

    for (let k = endBefore; k < beforeLines.length; k++) {
        operations.push({ type: 'same', text: beforeLines[k] });
    }

    return operations;
};

const withContext = (operations: DiffOp[]): DiffRow[] => {
    const keep = new Set<number>();
    operations.forEach((operation, index) => {
        if (operation.type === 'same') return;
        for (let cursor = Math.max(0, index - 3); cursor <= Math.min(operations.length - 1, index + 3); cursor++) {
            keep.add(cursor);
        }
    });

    if (keep.size === 0) {
        return operations.map((op) => ({ op, gap: false }));
    }

    const rows: DiffRow[] = [];
    let previous = -2;
    operations.forEach((operation, index) => {
        if (!keep.has(index)) return;
        rows.push({ op: operation, gap: index > previous + 1 });
        previous = index;
    });

    return rows;
};

const backgroundFor = (type: DiffOp['type']) => {
    if (type === 'add') return 'rgba(96, 170, 128, 0.16)';
    if (type === 'remove') return 'rgba(200, 112, 104, 0.16)';
    return 'transparent';
};

const colorFor = (type: DiffOp['type']) => {
    if (type === 'add') return '#a7d8b7';
    if (type === 'remove') return '#e0aaa4';
    return '#a8a299';
};

export default ({
    filename,
    summary,
    original,
    proposed,
    onApply,
    onCancel,
    title = 'Review AI edit',
    notice = 'This updates the editor buffer only. Nothing is written to the server until you save and approve the save.',
    cancelLabel = 'Discard',
    applyLabel = 'Apply to buffer',
}: {
    filename: string;
    summary?: string;
    original: string;
    proposed: string;
    onApply?: () => void;
    onCancel: () => void;
    title?: string;
    notice?: string;
    cancelLabel?: string;
    applyLabel?: string;
}) => {
    const operations = useMemo(() => diffLines(original, proposed), [original, proposed]);
    const rows = useMemo(() => withContext(operations), [operations]);
    const added = operations.filter((operation) => operation.type === 'add').length;
    const removed = operations.filter((operation) => operation.type === 'remove').length;

    useEffect(() => {
        const onKeyDown = (event: KeyboardEvent) => {
            if (event.key === 'Escape') onCancel();
        };
        window.addEventListener('keydown', onKeyDown);
        return () => window.removeEventListener('keydown', onKeyDown);
    }, [onCancel]);

    useEffect(() => {
        const previous = document.body.style.overflow;
        document.body.style.overflow = 'hidden';
        return () => {
            document.body.style.overflow = previous;
        };
    }, []);

    return createPortal(
        <div
            css={tw`fixed inset-0 z-50 flex items-center justify-center p-2 sm:p-5`}
            style={{ background: 'rgba(0, 0, 0, 0.84)' }}
            onMouseDown={onCancel}
            role={'dialog'}
            aria-modal={'true'}
            aria-label={title}
        >
            <div
                css={tw`flex max-h-full w-full max-w-7xl flex-col overflow-hidden rounded-xl border shadow-2xl`}
                style={{ background: '#12110f', borderColor: 'rgba(242, 238, 230, 0.28)' }}
                onMouseDown={(event) => event.stopPropagation()}
            >
                <div css={tw`flex items-center gap-2 border-b px-3 py-2`} style={{ borderColor: 'rgba(242, 238, 230, 0.16)', background: '#181613' }}>
                    <FontAwesomeIcon icon={faCode} css={tw`text-sm`} style={{ color: '#b0aaa0' }} />
                    <div css={tw`min-w-0 flex-1`}>
                        <p css={tw`text-sm font-semibold`} style={{ color: '#f2eee6' }}>{title}</p>
                        <p css={tw`truncate text-[11px] `} style={{ color: '#8f897f' }}>{filename || 'Open editor buffer'}</p>
                        {summary && (
                            <p css={tw`mt-1 truncate text-[11px]`} style={{ color: '#b0aaa0' }} title={summary}>
                                {summary}
                            </p>
                        )}
                    </div>
                    <span css={tw`rounded-full px-2 py-1 text-[11px] font-semibold`} style={{ background: 'rgba(96, 170, 128, 0.18)', color: '#a7d8b7' }}>+{added}</span>
                    <span css={tw`rounded-full px-2 py-1 text-[11px] font-semibold`} style={{ background: 'rgba(200, 112, 104, 0.18)', color: '#e0aaa4' }}>-{removed}</span>
                    <button
                        type={'button'}
                        aria-label={'Reject edit'}
                        title={'Reject edit'}
                        css={tw`rounded-full p-2 text-neutral-300 transition hover:bg-neutral-800`}
                        onClick={onCancel}
                    >
                        <FontAwesomeIcon icon={faTimes} />
                    </button>
                </div>
                <div css={tw`min-h-0 flex-1 overflow-auto font-mono text-xs`} style={{ background: '#0a0908' }}>
                    {rows.slice(0, MAX_RENDERED_ROWS).map(({ op, gap }, index) => (
                        <React.Fragment key={`${index}-${op.type}`}>
                            {gap && (
                                <div css={tw`px-3 py-1 text-center text-[11px] `} style={{ color: '#6f6a62', background: '#12110f' }}>
                                    …
                                </div>
                            )}
                            <div css={tw`flex min-w-0 items-start gap-2 px-3 py-0.5`} style={{ background: backgroundFor(op.type) }}>
                                <span css={tw`w-3 flex-shrink-0 select-none text-right`} style={{ color: colorFor(op.type) }}>
                                    {op.type === 'add' ? '+' : op.type === 'remove' ? '-' : ' '}
                                </span>
                                <pre css={tw`min-w-0 flex-1 whitespace-pre-wrap break-words`} style={{ color: colorFor(op.type) }}>
                                    {op.text || ' '}
                                </pre>
                            </div>
                        </React.Fragment>
                    ))}
                    {rows.length > MAX_RENDERED_ROWS && (
                        <div css={tw`px-3 py-2 text-center text-[11px]`} style={{ color: '#b0aaa0', background: '#12110f' }}>
                            Diff truncated at {MAX_RENDERED_ROWS} lines.
                        </div>
                    )}
                </div>
                <div css={tw`flex flex-col gap-3 border-t px-3 py-3 sm:flex-row sm:items-center`} style={{ borderColor: 'rgba(242, 238, 230, 0.16)', background: '#181613' }}>
                    <p css={tw`flex-1 text-[11px] leading-relaxed `} style={{ color: '#8f897f' }}>
                        {notice}
                    </p>
                    <div css={tw`flex justify-end gap-2`}>
                        <button
                            type={'button'}
                            css={tw`rounded-full px-4 py-2 text-xs font-semibold text-neutral-300 transition hover:bg-neutral-800`}
                            onClick={onCancel}
                        >
                            {cancelLabel}
                        </button>
                        {onApply && (
                            <button
                                type={'button'}
                                css={tw`rounded-full px-4 py-2 text-xs font-semibold`}
                                style={{ background: '#e8e2d6', color: '#0a0908' }}
                                onClick={onApply}
                            >
                                {applyLabel}
                            </button>
                        )}
                    </div>
                </div>
            </div>
        </div>,
        document.body
    );
};
