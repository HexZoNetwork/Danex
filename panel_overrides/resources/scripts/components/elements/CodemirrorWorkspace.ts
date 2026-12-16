import { Prec, StateEffect, StateField } from '@codemirror/state';
import { Decoration, EditorView, keymap, WidgetType } from '@codemirror/view';

interface Preview {
    text: string;
    offset: number;
}
const preview = StateEffect.define<Preview | null>();
class Suggestion extends WidgetType {
    constructor(readonly text: string) {
        super();
    }
    toDOM(view: EditorView) {
        const span = document.createElement('span');
        span.style.cssText = 'color:#91a5b8; white-space:pre-wrap';
        span.textContent = this.text;
        for (const accept of [true, false]) {
            const button = document.createElement('button');
            button.type = 'button';
            button.style.cssText = 'margin-left:6px;color:#ffcc66';
            button.textContent = accept ? 'Accept (Tab)' : 'Reject (Esc)';
            button.onmousedown = (e) => e.preventDefault();
            button.onclick = () => resolvePreview(view, accept);
            span.appendChild(button);
        }
        return span;
    }
}
const pending = StateField.define<Preview | null>({
    create: () => null,
    update(value, tr) {
        if (tr.docChanged || tr.selection) return null;
        for (const effect of tr.effects) if (effect.is(preview)) return effect.value;
        return value;
    },
    provide: (field) =>
        EditorView.decorations.from(field, (value) =>
            value
                ? Decoration.set([
                      Decoration.widget({ widget: new Suggestion(value.text), side: 1 }).range(value.offset),
                  ])
                : Decoration.none
        ),
});
function resolvePreview(view: EditorView, accept: boolean) {
    const current = view.state.field(pending);
    if (!current) return false;
    const insert = view.state.toText(current.text);
    view.dispatch(
        accept
            ? {
                  changes: { from: current.offset, insert },
                  selection: { anchor: current.offset + insert.length },
                  scrollIntoView: true,
              }
            : { effects: preview.of(null) }
    );
    view.focus();
    return true;
}
export const suggestions = [
    pending,
    Prec.highest(
        keymap.of([
            { key: 'Tab', run: (view) => resolvePreview(view, true) },
            { key: 'Escape', run: (view) => resolvePreview(view, false) },
        ])
    ),
];

export function bindWorkspace(view: EditorView, path: string) {
    const context = (event: Event) => {
        const { detail } = event as CustomEvent;
        const { from, to } = view.state.selection.main;
        if (typeof detail === 'function') detail({ path, text: view.state.doc.toString(), from, to });
    };
    const suggest = (event: Event) => {
        const data = (event as CustomEvent).detail;
        if (
            !data ||
            data.path !== path ||
            typeof data.text !== 'string' ||
            !data.text ||
            !Number.isInteger(data.offset) ||
            data.offset < 0 ||
            data.offset > view.state.doc.length ||
            data.base !== view.state.doc.toString()
        )
            return;
        view.dispatch({
            effects: [preview.of({ text: data.text, offset: data.offset }), EditorView.scrollIntoView(data.offset)],
        });
        view.focus();
    };
    window.addEventListener('danex:context', context);
    window.addEventListener('danex:suggest', suggest);
    return () => {
        window.removeEventListener('danex:context', context);
        window.removeEventListener('danex:suggest', suggest);
        if (view.dom.isConnected && view.state.field(pending)) view.dispatch({ effects: preview.of(null) });
    };
}
