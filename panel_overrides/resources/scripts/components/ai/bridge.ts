export type EditorPosition = { line: number; ch: number };

export type EditorSelection = {
    from: EditorPosition;
    to: EditorPosition;
    text: string;
    startLine: number;
    endLine: number;
};

export type AiEditorBridge = {
    get: () => string | null;
    set: (content: string) => void;
    save: (source?: 'editor' | 'ai') => void;
    filename?: string;
    isDirty?: () => boolean;
    selection?: () => EditorSelection | null;
    cursor?: () => { line: number; ch: number; selectionLength: number };
    replaceRange?: (text: string, from?: EditorPosition, to?: EditorPosition) => void;
    preview?: (payload: unknown) => boolean;
};

export type AiTerminalBridge = {
    run: (command: string) => boolean;
};

declare global {
    interface Window {
        __HEX_AI_EDITOR__?: AiEditorBridge;
        __HEX_AI_TERMINAL__?: AiTerminalBridge;
        __HEX_AI_NAVIGATE__?: (path: string) => void;
        __HEX_AI_OPEN__?: (prompt?: string) => void;
        __HEX_AI_TOGGLE__?: () => void;
        __HEX_AI_UI_UNTIL__?: number;
    }
}

const markUiActivity = (ms = 10000) => {
    if (typeof window !== 'undefined') {
        window.__HEX_AI_UI_UNTIL__ = Math.max(window.__HEX_AI_UI_UNTIL__ || 0, Date.now() + ms);
    }
};

const uiHeaders = (): Record<string, string> =>
    typeof window !== 'undefined' && Date.now() < (window.__HEX_AI_UI_UNTIL__ || 0) ? { 'X-HexAI-UI': '1' } : {};

const MAX_TEXT = 16000;

const clip = (value: string, limit = MAX_TEXT): string => {
    if (value.length <= limit) return value;

    return value.slice(0, limit) + `\n[truncated ${value.length - limit} chars]`;
};

const sleep = (ms: number) => new Promise((resolve) => window.setTimeout(resolve, ms));

const isVisible = (element: HTMLElement) => {
    const rect = element.getBoundingClientRect();

    return rect.width > 1 && rect.height > 1 && window.getComputedStyle(element).visibility !== 'hidden';
};

const elementLabel = (element: Element): string => {
    const html = element as HTMLElement;
    const input = element as HTMLInputElement;

    return (
        (input.value && element.tagName === 'INPUT' ? '' : '') ||
        (html.innerText || '').replace(/\s+/g, ' ').trim() ||
        input.value ||
        element.getAttribute('aria-label') ||
        element.getAttribute('placeholder') ||
        element.getAttribute('title') ||
        ''
    ).slice(0, 160);
};

const findClickable = (selector?: string, text?: string): HTMLElement | null => {
    if (selector) {
        const found = document.querySelector(selector);
        if (found instanceof HTMLElement) return found;
    }
    if (!text) return null;

    const wanted = text.replace(/\s+/g, ' ').trim().toLowerCase();
    const candidates = Array.from(
        document.querySelectorAll<HTMLElement>(
            'button, a, [role="button"], input[type="submit"], input[type="button"], summary, label, li'
        )
    ).filter(isVisible);

    return (
        candidates.find((element) => elementLabel(element).toLowerCase() === wanted) ||
        candidates.find((element) => elementLabel(element).toLowerCase().includes(wanted)) ||
        candidates.find((element) => (element.getAttribute('aria-label') || '').toLowerCase().includes(wanted)) ||
        null
    );
};

const findField = (selector?: string, label?: string): HTMLInputElement | HTMLTextAreaElement | HTMLElement | null => {
    if (selector) {
        const found = document.querySelector(selector);
        if (found instanceof HTMLElement) return found;
    }
    if (!label) return null;

    const wanted = label.replace(/\s+/g, ' ').trim().toLowerCase();
    const fields = Array.from(
        document.querySelectorAll<HTMLElement>('input, textarea, [contenteditable="true"]')
    ).filter(isVisible);

    const labelFor = (field: HTMLElement) => {
        const id = field.getAttribute('id');
        const explicit = id ? document.querySelector(`label[for="${id}"]`) : null;

        return (
            field.getAttribute('aria-label') ||
            field.getAttribute('placeholder') ||
            field.getAttribute('name') ||
            (explicit ? (explicit as HTMLElement).innerText : '') ||
            ''
        )
            .replace(/\s+/g, ' ')
            .trim()
            .toLowerCase();
    };

    return (
        fields.find((field) => labelFor(field) === wanted) ||
        fields.find((field) => labelFor(field).includes(wanted)) ||
        null
    );
};

const setFieldValue = (field: HTMLElement, value: string) => {
    field.focus();
    if (field.isContentEditable) {
        field.textContent = value;
        field.dispatchEvent(new InputEvent('input', { bubbles: true, data: value, inputType: 'insertText' }));
        return;
    }

    const input = field as HTMLInputElement | HTMLTextAreaElement;
    const proto = field instanceof HTMLTextAreaElement ? HTMLTextAreaElement.prototype : HTMLInputElement.prototype;
    const setter = Object.getOwnPropertyDescriptor(proto, 'value')?.set;
    if (setter) {
        setter.call(input, value);
    } else {
        input.value = value;
    }
    input.dispatchEvent(new Event('input', { bubbles: true }));
    input.dispatchEvent(new Event('change', { bubbles: true }));
};

const xsrfToken = (): string => {
    const match = document.cookie.match(/(?:^|;\s*)XSRF-TOKEN=([^;]+)/);

    return match ? decodeURIComponent(match[1]) : '';
};

const panelFetch = async (method: string, path: string, body?: unknown): Promise<any> => {
    if (!path.startsWith('/api/client/')) {
        throw new Error('panel_api only allows /api/client/ paths');
    }
    const token = xsrfToken();
    const options: RequestInit = {
        method,
        credentials: 'same-origin',
        headers: {
            Accept: 'application/json',
            'X-Requested-With': 'XMLHttpRequest',
            ...uiHeaders(),
            ...(method.toUpperCase() === 'GET' || !token ? {} : { 'X-XSRF-TOKEN': token }),
            ...(body === undefined ? {} : { 'Content-Type': 'application/json' }),
        },
    };
    if (body !== undefined) options.body = JSON.stringify(body);

    const response = await fetch(path, options);
    const text = await response.text();
    let parsed: unknown = text;
    try {
        parsed = JSON.parse(text);
    } catch {
        // keep raw text
    }

    return {
        status: response.status,
        ok: response.ok,
        body: typeof parsed === 'string' ? clip(parsed) : parsed,
    };
};

const fileWrite = async (server: string, file: string, content: string) => {
    const path = `/api/client/servers/${encodeURIComponent(server)}/files/write?file=${encodeURIComponent(file)}`;
    const token = xsrfToken();
    const response = await fetch(path, {
        method: 'POST',
        credentials: 'same-origin',
        headers: {
            'Content-Type': 'text/plain',
            Accept: 'application/json',
            'X-Requested-With': 'XMLHttpRequest',
            ...uiHeaders(),
            ...(token ? { 'X-XSRF-TOKEN': token } : {}),
        },
        body: content,
    });
    const text = await response.text();

    return { status: response.status, ok: response.ok, body: clip(text, 2000) };
};

const fileRead = async (server: string, file: string) => {
    const path = `/api/client/servers/${encodeURIComponent(server)}/files/contents?file=${encodeURIComponent(file)}`;
    const response = await fetch(path, {
        credentials: 'same-origin',
        headers: { Accept: 'text/plain', 'X-Requested-With': 'XMLHttpRequest' },
    });
    const text = await response.text();

    return { status: response.status, ok: response.ok, text };
};

const patchText = (
    text: string,
    oldString: string,
    newString: string,
    replaceAll: boolean
): { error?: string; updated?: string; count?: number } => {
    if (!oldString) return { error: 'old_string must not be empty' };
    const count = text.split(oldString).length - 1;
    if (count === 0) return { error: 'old_string was not found' };
    if (count > 1 && !replaceAll) {
        return { error: `old_string matches ${count} locations; add context or set replace_all` };
    }
    const updated = replaceAll ? text.split(oldString).join(newString) : text.replace(oldString, newString);

    return { updated, count };
};

export const executeClientTool = async (name: string, args: Record<string, any>): Promise<any> => {
    markUiActivity(name === 'panel_read' ? 2000 : 15000);
    switch (name) {
        case 'panel_read': {
            const text = (document.body?.innerText || '').replace(/\n{3,}/g, '\n\n');
            const buttons = Array.from(
                document.querySelectorAll<HTMLElement>(
                    'button, a[href], [role="button"], input[type="submit"], input[type="button"]'
                )
            )
                .filter(isVisible)
                .slice(0, 160)
                .map((element) => ({
                    tag: element.tagName.toLowerCase(),
                    text: elementLabel(element),
                    href: element.getAttribute('href') || undefined,
                    disabled: (element as HTMLButtonElement).disabled === true,
                }));
            const fields = Array.from(document.querySelectorAll<HTMLElement>('input, textarea, select'))
                .filter(isVisible)
                .slice(0, 80)
                .map((field) => ({
                    tag: field.tagName.toLowerCase(),
                    type: field.getAttribute('type') || undefined,
                    name: field.getAttribute('name') || undefined,
                    placeholder: field.getAttribute('placeholder') || undefined,
                    label: elementLabel(field) || undefined,
                }));

            return {
                url: window.location.href,
                title: document.title,
                text: clip(text),
                buttons,
                fields,
            };
        }
        case 'panel_click': {
            const element = findClickable(args.selector as string | undefined, args.text as string | undefined);
            if (!element) return { clicked: false, reason: 'element not found' };
            element.scrollIntoView({ block: 'center', inline: 'center' });
            const info = {
                tag: element.tagName.toLowerCase(),
                text: elementLabel(element),
                href: element.getAttribute('href') || undefined,
            };
            const anchor = element.closest('a');
            const href = anchor?.getAttribute('href') || '';
            if (
                anchor &&
                href.startsWith('/') &&
                !href.startsWith('//') &&
                !anchor.getAttribute('target') &&
                window.__HEX_AI_NAVIGATE__
            ) {
                window.__HEX_AI_NAVIGATE__(href);
                await sleep(650);

                return {
                    clicked: true,
                    navigated: true,
                    element: info,
                    url: window.location.href,
                    title: document.title,
                };
            }
            element.focus();
            element.click();
            await sleep(450);

            return { clicked: true, element: info, url: window.location.href, title: document.title };
        }
        case 'panel_type': {
            const field = findField(args.selector as string | undefined, args.label as string | undefined);
            if (!field) return { typed: false, reason: 'field not found' };
            field.scrollIntoView({ block: 'center' });
            setFieldValue(field, String(args.text ?? ''));
            await sleep(120);

            return { typed: true, tag: field.tagName.toLowerCase() };
        }
        case 'panel_select': {
            const field = findField(args.selector as string | undefined, args.label as string | undefined);
            if (!(field instanceof HTMLSelectElement)) return { selected: false, reason: 'select not found' };
            const wanted = String(args.value ?? '').trim().toLowerCase();
            const option = Array.from(field.options).find(
                (item) => item.value.toLowerCase() === wanted || (item.text || '').trim().toLowerCase() === wanted
            );
            if (!option) return { selected: false, reason: 'option not found' };
            field.value = option.value;
            field.dispatchEvent(new Event('input', { bubbles: true }));
            field.dispatchEvent(new Event('change', { bubbles: true }));
            await sleep(120);

            return { selected: true, value: option.value, label: (option.text || '').trim() };
        }
        case 'panel_wait_for': {
            const selector = String(args.selector || '').trim();
            const text = String(args.text || '').trim().toLowerCase();
            const timeout = Math.max(0, Math.min(15000, Number(args.timeout_ms) || 10000));
            const deadline = Date.now() + timeout;
            while (Date.now() <= deadline) {
                const element = selector ? document.querySelector(selector) : null;
                const bodyText = (document.body?.innerText || '').toLowerCase();
                if ((selector && element) || (text && bodyText.includes(text))) {
                    return { found: true, selector: selector || undefined, text: text || undefined };
                }
                await sleep(250);
            }

            return { found: false, timeout };
        }
        case 'panel_navigate': {
            const path = String(args.path || '');
            if (!path.startsWith('/')) throw new Error('path must begin with /');
            if (window.__HEX_AI_NAVIGATE__) {
                window.__HEX_AI_NAVIGATE__(path);
            } else {
                window.history.pushState({}, '', path);
                window.dispatchEvent(new PopStateEvent('popstate'));
            }
            await sleep(600);

            return { navigated: true, url: window.location.href };
        }
        case 'panel_api':
            return panelFetch(String(args.method || 'GET').toUpperCase(), String(args.path || ''), args.body);
        case 'panel_file_list': {
            const server = String(args.server || '');
            const directory = String(args.directory || '/');
            const path = `/api/client/servers/${encodeURIComponent(server)}/files/list?directory=${encodeURIComponent(
                directory
            )}`;

            return panelFetch('GET', path);
        }
        case 'panel_file_read': {
            const server = String(args.server || '');
            const file = String(args.file || '');
            const path = `/api/client/servers/${encodeURIComponent(server)}/files/contents?file=${encodeURIComponent(
                file
            )}`;
            const response = await fetch(path, {
                credentials: 'same-origin',
                headers: { Accept: 'text/plain', 'X-Requested-With': 'XMLHttpRequest', ...uiHeaders() },
            });
            const text = await response.text();

            return { status: response.status, ok: response.ok, content: clip(text) };
        }
        case 'panel_file_write':
            return fileWrite(String(args.server || ''), String(args.file || ''), String(args.content ?? ''));
        case 'panel_file_patch': {
            const server = String(args.server || '');
            const file = String(args.file || '');
            const current = await fileRead(server, file);
            if (!current.ok) return { patched: false, status: current.status, reason: 'file read failed' };
            const patch = patchText(
                current.text,
                String(args.old_string ?? ''),
                String(args.new_string ?? ''),
                Boolean(args.replace_all)
            );
            if (patch.error || patch.updated === undefined) return { patched: false, reason: patch.error };
            const written = await fileWrite(server, file, patch.updated);

            return {
                patched: written.ok,
                status: written.status,
                replacements: patch.count,
                before: current.text.length,
                after: patch.updated.length,
            };
        }
        case 'panel_file_delete': {
            const server = String(args.server || '');
            const files = Array.isArray(args.files) ? args.files.map((item: unknown) => String(item)) : [];
            const root = String(args.root || '/');
            if (!files.length) return { deleted: false, reason: 'files is empty' };
            const path = `/api/client/servers/${encodeURIComponent(server)}/files/delete`;

            return panelFetch('POST', path, { root, files });
        }
        case 'panel_file_rename': {
            const server = String(args.server || '');
            const root = String(args.root || '/');
            const from = String(args.from || '');
            const to = String(args.to || '');
            if (!from || !to) return { renamed: false, reason: 'from and to are required' };
            const path = `/api/client/servers/${encodeURIComponent(server)}/files/rename`;

            return panelFetch('PUT', path, { root, files: [{ from, to }] });
        }
        case 'panel_file_mkdir': {
            const server = String(args.server || '');
            const root = String(args.root || '/');
            const name = String(args.name || '');
            if (!name) return { created: false, reason: 'name is required' };
            const path = `/api/client/servers/${encodeURIComponent(server)}/files/create-folder`;

            return panelFetch('POST', path, { root, name });
        }
        case 'editor_read': {
            const editor = window.__HEX_AI_EDITOR__;
            if (!editor) return { available: false, reason: 'no code editor is open' };
            const content = editor.get() ?? '';
            const selection = editor.selection?.() ?? null;

            return {
                available: true,
                filename: editor.filename,
                dirty: editor.isDirty?.() ?? false,
                cursor: editor.cursor?.() ?? null,
                selection: selection
                    ? {
                          text: clip(selection.text),
                          startLine: selection.startLine,
                          endLine: selection.endLine,
                          from: selection.from,
                          to: selection.to,
                      }
                    : null,
                content: clip(content),
            };
        }
        case 'editor_selection': {
            const editor = window.__HEX_AI_EDITOR__;
            if (!editor) return { available: false, reason: 'no code editor is open' };
            const selection = editor.selection?.() ?? null;
            if (!selection?.text) return { available: true, filename: editor.filename, selected: false };

            return {
                available: true,
                filename: editor.filename,
                selected: true,
                text: clip(selection.text),
                startLine: selection.startLine,
                endLine: selection.endLine,
                from: selection.from,
                to: selection.to,
            };
        }
        case 'editor_preview_edit': {
            const editor = window.__HEX_AI_EDITOR__;
            if (!editor) return { available: false, reason: 'no code editor is open' };
            if (!editor.preview) return { available: false, reason: 'this editor does not support diff previews' };

            const hunks = Array.isArray(args.hunks) ? args.hunks : undefined;
            const content = typeof args.content === 'string' ? args.content : undefined;
            if (!hunks?.length && content === undefined) {
                return { available: true, previewed: false, reason: 'content or hunks are required' };
            }

            const previewed = editor.preview({
                path: editor.filename,
                content,
                hunks,
                summary: typeof args.summary === 'string' ? args.summary : undefined,
            });

            return { available: true, previewed, awaitingConfirmation: previewed };
        }
        case 'editor_replace_selection': {
            const editor = window.__HEX_AI_EDITOR__;
            if (!editor) return { available: false, reason: 'no code editor is open' };
            const selection = editor.selection?.() ?? null;
            if (!selection?.text) return { available: true, previewed: false, reason: 'no text is selected' };
            if (!editor.preview) return { available: false, reason: 'this editor does not support diff previews' };

            const previewed = editor.preview({
                path: editor.filename,
                summary: typeof args.summary === 'string' ? args.summary : undefined,
                hunks: [
                    {
                        from: selection.from,
                        to: selection.to,
                        text: String(args.text ?? ''),
                    },
                ],
            });

            return { available: true, previewed, awaitingConfirmation: previewed };
        }
        case 'editor_write': {
            const editor = window.__HEX_AI_EDITOR__;
            if (!editor) return { available: false, reason: 'no code editor is open' };
            editor.set(String(args.content ?? ''));

            return { available: true, written: true, chars: String(args.content ?? '').length };
        }
        case 'editor_patch': {
            const editor = window.__HEX_AI_EDITOR__;
            if (!editor) return { available: false, reason: 'no code editor is open' };
            const current = editor.get() ?? '';
            const patch = patchText(
                current,
                String(args.old_string ?? ''),
                String(args.new_string ?? ''),
                Boolean(args.replace_all)
            );
            if (patch.error || patch.updated === undefined) return { available: true, patched: false, reason: patch.error };
            editor.set(patch.updated);

            return {
                available: true,
                patched: true,
                replacements: patch.count,
                before: current.length,
                after: patch.updated.length,
            };
        }
        case 'editor_save': {
            const editor = window.__HEX_AI_EDITOR__;
            if (!editor) return { available: false, reason: 'no code editor is open' };
            editor.save();

            return { available: true, saved: true };
        }
        case 'terminal_run': {
            const terminal = window.__HEX_AI_TERMINAL__;
            if (!terminal) return { available: false, reason: 'no server console is open' };
            const ok = terminal.run(String(args.command || ''));

            return { available: true, sent: ok, command: String(args.command || '') };
        }
        case 'ui_wait': {
            const ms = Math.max(0, Math.min(15000, Number(args.ms) || 500));
            await sleep(ms);

            return { waited: ms };
        }
        default:
            throw new Error(`unknown client tool: ${name}`);
    }
};
