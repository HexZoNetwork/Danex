import type { Hit } from './workspaceSearch';
export function shortcut(key: string, shift: boolean) {
    if (key.toLowerCase() === 'p') return shift ? 'commands' : 'files';
    return shift && key.toLowerCase() === 'f' ? 'content' : null;
}
export function openInEditor({ path, line }: Hit, target: EventTarget = window) {
    target.dispatchEvent(new CustomEvent('danex:open', { detail: { path, line } }));
}
export function stackFrame(text: string) {
    const match = /(?:^|[\s("'])((?:file:\/\/)?[\w@.+/\-]+\.[\w]+)(?::|["'], line )(\d+)(?::\d+)?/.exec(text);
    if (!match) return null;
    const path = match[1]
        .replace(/^file:\/\//, '')
        .replace(/^\/home\/container\//, '')
        .replace(/^(?:\.\/|\/)/, '');
    const line = Number(match[2]);
    if (
        !Number.isSafeInteger(line) ||
        line < 1 ||
        path.split('/').some((part) => !part || part === '..' || part === '.')
    )
        return null;
    const start = match.index + match[0].indexOf(match[1]);
    return { path: '/' + path, line, start, end: match.index + match[0].length };
}
