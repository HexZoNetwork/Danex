import type { FileObject } from '@/api/server/files/loadDirectory';
export type SortKey = 'name' | 'size' | 'modified' | 'type';
export type SortDirection = 'asc' | 'desc';

const extensionOf = (name: string) => {
    const dot = name.lastIndexOf('.');
    return dot > 0 ? name.slice(dot + 1).toLowerCase() : '';
};

export function pageSelection(rows: { name: string }[], selected: string[]) {
    const page = new Set(rows.map((row) => row.name));
    const current = new Set(selected);
    return {
        checked: rows.length > 0 && rows.every((row) => current.has(row.name)),
        toggle: (checked: boolean) =>
            checked
                ? Array.from(new Set([...selected, ...Array.from(page)]))
                : selected.filter((name) => !page.has(name)),
    };
}
const collator = new Intl.Collator(undefined, { numeric: true, sensitivity: 'base' });
export function sortFiles(files: FileObject[], key: SortKey, direction: SortDirection, pinned: string[] = []) {
    const pins = new Set(pinned);
    return [...files].sort((left, right) => {
        const group =
            Number(pins.has(right.name)) - Number(pins.has(left.name)) || Number(left.isFile) - Number(right.isFile);
        if (group) return group;
        let result = 0;
        if (key === 'size') result = left.size - right.size;
        if (key === 'modified') result = left.modifiedAt.getTime() - right.modifiedAt.getTime();
        if (key === 'type') result = collator.compare(extensionOf(left.name), extensionOf(right.name));
        return (direction === 'asc' ? 1 : -1) * (result || collator.compare(left.name, right.name));
    });
}

const validName = (name: string) => !!name && name !== '.' && name !== '..' && !/[/\\\0]/.test(name);
export const validPath = (path: unknown): path is string =>
    typeof path === 'string' && (path === '/' || (path.startsWith('/') && path.slice(1).split('/').every(validName)));
export const child = (base: string, name: string) => (base === '/' ? '' : base) + '/' + name;
export function planMove(source: string, names: string[], target: string, existing: string[]) {
    if (!validPath(source) || !validPath(target) || source === target || !names.length || !names.every(validName))
        throw new Error('Choose another destination folder.');
    const occupied = new Set(existing);
    return names.map((name) => {
        const path = child(source, name);
        if (target === path || target.startsWith(path + '/')) throw new Error('Cannot move a folder inside itself.');
        if (occupied.has(name)) throw new Error(`Destination already contains ${name}.`);
        occupied.add(name);
        return { from: path.slice(1), to: child(target, name).slice(1) };
    });
}

export function preferences(
    raw: Partial<
        Record<'pins' | 'bookmarks' | 'expanded' | 'recent' | 'second' | 'grid' | 'tree' | 'split', unknown>
    > | null
) {
    const paths = (value: unknown, fallback: string[] = []) =>
        Array.isArray(value) ? Array.from(new Set(value.filter(validPath))).slice(0, 100) : fallback;
    return {
        pins: paths(raw?.pins),
        bookmarks: paths(raw?.bookmarks),
        expanded: paths(raw?.expanded, ['/']),
        recent: paths(raw?.recent).slice(0, 10),
        second: raw && validPath(raw.second) ? raw.second : '/',
        grid: raw?.grid === true,
        tree: raw?.tree !== false,
        split: raw?.split === true,
    };
}
export const remember = (paths: string[], path: string) =>
    [path, ...paths.filter((entry) => entry !== path)].slice(0, 10);
