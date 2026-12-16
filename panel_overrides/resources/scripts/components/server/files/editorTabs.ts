import type { EditorApi } from '../../elements/CodemirrorEditor';

export class EditorTab {
    content = '';
    base = '';
    status: 'idle' | 'loading' | 'ready' | 'error' = 'idle';
    error = '';
    jump?: number;
    offer: { content: string; savedAt: number } | null = null;

    load(value: string, draft: EditorTab['offer']) {
        this.content = this.base = value;
        this.offer = draft?.content === value ? null : draft;
        this.status = 'ready';
    }

    edit(next: string) {
        this.content = next;
        this.offer = null;
    }

    get draft() {
        return this.dirty ? this.content : null;
    }

    saving = false;

    get dirty() {
        return this.content !== this.base;
    }

    async save(path: string, write: (path: string, base: string | null, text: string) => Promise<void>) {
        if (this.saving) return;
        this.saving = true;
        const snapshot = this.content;
        try {
            await write(path, this.isNew ? null : this.base, snapshot);
            this.base = snapshot;
            this.path = path;
            this.isNew = false;
        } finally {
            this.saving = false;
        }
    }
    cursor = { line: 1, ch: 1, selectionLength: 0 };
    mode = 'text/plain';
    editorApiRef: { current: EditorApi | null } = { current: null };

    constructor(public readonly id: number, public path: string, public isNew: boolean) {}
}

// The tab identity also keys the mounted CodeMirror instance, including after Save As.
export class EditorTabs {
    items: EditorTab[] = [];
    primary: EditorTab;
    secondary?: EditorTab;
    active: EditorTab;
    private nextId = 0;

    constructor(path: string, isNew = false) {
        this.primary = this.active = this.open(path, false, isNew);
    }

    open(path: string, split = false, isNew = false) {
        let tab = this.items.find((item) => item.path === path && item.isNew === isNew);
        if (!tab) {
            tab = new EditorTab(this.nextId++, path, isNew);
            this.items.push(tab);
        }
        if (split && tab !== this.primary) this.secondary = tab;
        else if (tab !== this.secondary) this.primary = tab;
        this.active = tab;
        return tab;
    }

    close(tab: EditorTab) {
        if (tab.saving || this.items.length <= 1) return;
        this.items = this.items.filter((item) => item !== tab);
        if (tab === this.primary) {
            this.primary = this.secondary || this.items[this.items.length - 1];
            this.secondary = undefined;
        }
        if (tab === this.secondary) this.secondary = undefined;
        if (tab === this.active) this.active = this.primary;
    }
}
