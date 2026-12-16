export interface Entry {
    name: string;
    is_file: boolean;
    is_symlink?: boolean;
    mode?: string;
    size?: number;
}
interface Source {
    list: (path: string) => Promise<Entry[]>;
    read: (path: string) => Promise<string>;
}
export interface Hit {
    path: string;
    line: number;
    preview?: string;
}
interface Options {
    query: string;
    content: boolean;
    regex: boolean;
    include: string;
    exclude: string;
}

// Match ** across directory boundaries. Single stars and question marks stay in one segment.
function globs(value: string) {
    const patterns = value
        .split(',')
        .map((s) => s.trim().replace(/^\//, '').replace(/\/$/, ''))
        .filter(Boolean)
        .map((pattern) => pattern.split('/'));
    return (path: string) =>
        patterns.some((parts) => {
            const names = path.slice(1).split('/');
            const matches = (pattern: string, name: string) => {
                let i = 0,
                    j = 0,
                    star = -1,
                    start = 0;
                while (j < name.length) {
                    if (pattern[i] === '*') {
                        star = i++;
                        start = j;
                    } else if (pattern[i] === '?' || pattern[i] === name[j]) {
                        i++;
                        j++;
                    } else if (star >= 0) {
                        i = star + 1;
                        j = ++start;
                    } else return false;
                }
                return /^\**$/.test(pattern.slice(i));
            };
            if (parts.length === 1) return matches(parts[0], names[names.length - 1]);
            let ends = new Set([0]);
            for (const part of parts) {
                const next = new Set<number>();
                ends.forEach((i) => {
                    if (part === '**') {
                        for (; i <= names.length; i++) next.add(i);
                    } else if (i < names.length && matches(part, names[i])) next.add(i + 1);
                });
                ends = next;
            }
            return ends.has(names.length);
        });
}
export const workerCode = `
self.onmessage = ({data: {query, text, limit}}) => {
 try {
 const pattern = new RegExp(query, 'i');
 const hits = [];
 const lines = text.split(/\\r?\\n/);
 for(let i=0;i<lines.length && hits.length<limit;i++){
 if(pattern.test(lines[i]))hits.push({line:i+1,preview:lines[i].slice(0,200)});
 }
 self.postMessage({hits});
 } catch {self.postMessage({error:'Invalid regular expression'});}
};`;
function makeWorker() {
    const url = URL.createObjectURL(new Blob([workerCode], { type: 'text/javascript' }));
    try {
        return new Worker(url);
    } finally {
        URL.revokeObjectURL(url);
    }
}
function match(worker: Worker, signal: AbortSignal, query: string, text: string, limit: number) {
    let cleanup = () => {};
    return new Promise<Array<{ line: number; preview: string }>>((resolve, reject) => {
        const abort = () => reject(new Error('Cancelled'));
        const timer = setTimeout(() => reject(new Error('Regex timed out')), 1000);
        signal.addEventListener('abort', abort);
        worker.onmessage = ({ data }) => (data.error ? reject(new Error(data.error)) : resolve(data.hits));
        worker.onerror = () => reject(new Error('Regex worker unavailable'));
        worker.postMessage({ query, text, limit });
        cleanup = () => {
            clearTimeout(timer);
            signal.removeEventListener('abort', abort);
        };
    }).finally(() => cleanup());
}
export async function searchProject(source: Source, options: Options, signal: AbortSignal) {
    const include = globs(options.include),
        exclude = globs(options.exclude);
    let skipped = 0,
        limited = false,
        visited = 0,
        reads = 0,
        bytes = 0;
    const check = () => {
        if (signal.aborted) throw new Error('Cancelled');
    };
    const query = options.query.toLowerCase();
    const queue = ['/'],
        hits: Hit[] = [];
    check();
    const worker = options.regex ? makeWorker() : null;
    try {
        if (worker) await match(worker, signal, options.query, '', 0);
        outer: for (let i = 0; i < queue.length; i++) {
            check();
            let entries: Entry[];
            try {
                entries = await source.list(queue[i]);
            } catch (error) {
                check();
                if (i === 0) throw error;
                skipped++;
                continue;
            }
            check();
            for (const entry of entries) {
                if (++visited > 5000) {
                    limited = true;
                    break outer;
                }
                if (
                    entry.is_symlink ||
                    entry.mode?.startsWith('l') ||
                    !entry.name ||
                    /[/\\\0]|^\.{1,2}$/.test(entry.name)
                )
                    continue;
                const path = queue[i] + entry.name;
                if (exclude(path)) continue;
                if (!entry.is_file) {
                    if (queue.length < 80) queue.push(path + '/');
                    else limited = true;
                    continue;
                }
                if (options.include.trim() && !include(path)) continue;
                if (options.content) {
                    if (
                        entry.size === undefined ||
                        entry.size > 512 * 1024 ||
                        entry.size < 0 ||
                        /\.(zip|jar|png|gif|jpe?g|webp|gz|mp[34]|pdf|exe|dll|class|woff2?)$/i.test(path)
                    ) {
                        skipped++;
                        continue;
                    }
                    if (++reads > 120 || (bytes += entry.size) > 8 * 1024 * 1024) {
                        limited = true;
                        break outer;
                    }
                    let text: string;
                    try {
                        text = await source.read(path);
                    } catch {
                        check();
                        skipped++;
                        continue;
                    }
                    check();
                    if (text.length > 512 * 1024 || text.includes('\0')) {
                        skipped++;
                        continue;
                    }
                    if (worker) {
                        for (const hit of await match(worker, signal, options.query, text, 200 - hits.length))
                            hits.push({ path, ...hit });
                    } else {
                        const lines = text.split(/\r?\n/);
                        for (let j = 0; j < lines.length; j++) {
                            if (lines[j].toLowerCase().includes(query))
                                hits.push({ path, line: j + 1, preview: lines[j].slice(0, 200) });
                            if (hits.length >= 200) {
                                limited = true;
                                break outer;
                            }
                        }
                    }
                } else if (
                    worker
                        ? (await match(worker, signal, options.query, path, 1)).length
                        : path.toLowerCase().includes(query)
                )
                    hits.push({ path, line: 1 });
                if (hits.length >= 200) {
                    limited = true;
                    break outer;
                }
            }
        }
        return { hits, limited, skipped };
    } finally {
        worker?.terminate();
    }
}
