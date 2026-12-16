import { EditorView, keymap, hoverTooltip, showTooltip, Tooltip } from '@codemirror/view';
import { EditorState, Text } from '@codemirror/state';
import { Completion, CompletionContext } from '@codemirror/autocomplete';
import { syntaxTree } from '@codemirror/language';

interface SymbolInfo extends Completion {
    detail: string;
    info: string;
    at?: number;
}
const builtins: Record<string, string[][]> = {
    javascript: [
        ['setTimeout(callback, delay, ...args)', 'Run a callback once after a delay in milliseconds.'],
        ['fetch(resource, options)', 'Request a resource and return a promise for the response.'],
        ['log(...values)', 'Write values to the console.'],
        ['parse(text, reviver)', 'Parse a JSON string into a JavaScript value.'],
        ['stringify(value, replacer, space)', 'Serialize a value into JSON text.'],
    ],
    python: [
        ['print(*objects, sep, end, file, flush)', 'Write objects to a text stream, separated by sep.'],
        ['len(obj)', 'Return the number of items in an object.'],
        ['range(start, stop, step)', 'Create a sequence of integers excluding stop.'],
        ['open(file, mode, encoding)', 'Open a file and return a file object.'],
    ],
    lua: [
        ['print(...)', 'Print values to standard output.'],
        ['pairs(table)', 'Iterate over key-value pairs.'],
    ],
    php: [
        ['strlen(string)', 'Return the length of a string in bytes.'],
        ['count(value)', 'Count elements of an array or countable object.'],
    ],
    sql: [
        ['COUNT(expression)', 'Count non-null values.'],
        ['SUM(expression)', 'Sum non-null values.'],
    ],
    shell: [['printf(format, arguments)', 'Write formatted output.']],
};
const keywords: Record<string, string> = {
    sql: 'SELECT FROM WHERE INSERT INTO UPDATE SET DELETE JOIN ON AS GROUP BY ORDER LIMIT CREATE TABLE VALUES',
    lua: 'local function return if then else end for do while',
    php: 'function class public private return echo if else foreach',
    shell: 'echo export if then fi for do done case esac function',
    rust: 'fn let mut pub impl struct enum match use',
    go: 'func var const type struct return defer range package import',
    json: 'true false null',
    yaml: 'true false null',
    xml: 'version encoding xmlns',
    ruby: 'def end class module require unless do',
};

// Cache by immutable document. Bound work on large log files and minified lines.
const cache = new WeakMap<Text, SymbolInfo[]>();
function declarations(state: EditorState) {
    const { doc } = state;
    const cached = cache.get(doc);
    if (cached) return cached;
    const result: SymbolInfo[] = [];
    const declaration =
        /(?:^|[;{}]\s*)\s*(?:(?:export|default|async|public|private|static|pub|local)\s+)*(function|def|fn|func|class|interface|const|let|var|type|struct|enum|local)\s+([\w$]+)\s*(?:=\s*(?:async\s*)?(?:function\s*)?)?(\([^)]*\))?/;
    for (let n = 1; n <= doc.lines && result.length < 3000; n++) {
        const line = doc.line(n);
        if (line.from > 1000000) break;
        if (line.length > 4096) continue;
        const match = declaration.exec(line.text);
        if (!match) continue;
        const [, kind, label, params] = match;
        const at = line.from + match.index + match[0].indexOf(label, match[0].indexOf(kind) + kind.length);
        if (/Comment|String/.test(syntaxTree(state).resolveInner(at, 1).name)) continue;
        const previous = n > 1 ? doc.line(n - 1).text.trim() : '';
        const comment = previous.match(/^(?:\/\/\/?|#|--|\/\*\*?)\s*(.*?)\s*(?:\*\/)?$/)?.[1];
        result.push({
            label,
            at,
            detail: params ? label + params : kind + ' ' + label,
            type: params ? 'function' : kind === 'class' ? 'class' : 'variable',
            info: `${comment ? comment + ' · ' : ''}Defined on line ${n}`,
            boost: 40,
        });
    }
    cache.set(doc, result);
    return result;
}

export function assistance(mode: string) {
    const family = ['javascript', 'jsx', 'typescript', 'tsx'].includes(mode)
        ? 'javascript'
        : ['mysql', 'pgsql'].includes(mode)
        ? 'sql'
        : mode;
    const library: SymbolInfo[] = (Object.prototype.hasOwnProperty.call(builtins, family) ? builtins[family] : []).map(
        ([detail, info]) => ({ label: detail.split('(')[0], type: 'function', detail, info, boost: 10 })
    );
    const words = (Object.prototype.hasOwnProperty.call(keywords, family) ? keywords[family] : '')
        .split(' ')
        .filter(Boolean)
        .map((label) => ({ label, type: 'keyword' }));
    const autocomplete = (context: CompletionContext) => {
        const word = context.matchBefore(/[\w$]+/);
        if (!word && !context.explicit) return null;
        const node = syntaxTree(context.state).resolveInner(context.pos, -1);
        if (/Comment|String/.test(node.name)) return null;
        return {
            from: word?.from ?? context.pos,
            options: [...declarations(context.state), ...library, ...words],
            validFor: /^[\w$]*$/,
        };
    };
    const lookup = (state: EditorState, name: string) =>
        declarations(state).find((s) => s.label === name) || library.find((s) => s.label === name);
    function signature(state: EditorState) {
        const { head, empty } = state.selection.main;
        if (!empty) return null;
        const before = state.sliceDoc(Math.max(0, head - 512), head);
        let depth = 0;
        for (let i = before.length - 1; i >= 0; --i) {
            if (before[i] === ')') depth++;
            if (before[i] !== '(' || depth-- > 0) continue;
            const name = before.slice(0, i).match(/([\w$]+)\s*$/)?.[1];
            const symbol = name && lookup(state, name);
            return symbol && symbol.type === 'function' ? tooltip(head, symbol) : null;
        }
        return null;
    }
    const jump = (view: EditorView, pos: number) => {
        const word = view.state.wordAt(pos);
        if (!word) return false;
        const anchor = lookup(view.state, view.state.sliceDoc(word.from, word.to))?.at;
        if (anchor === undefined) return false;
        view.dispatch({ selection: { anchor }, effects: EditorView.scrollIntoView(anchor, { y: 'center' }) });
        view.focus();
        return true;
    };
    return [
        EditorState.languageData.of(() => [{ autocomplete }]),
        hoverTooltip(({ state }, pos) => {
            const word = state.wordAt(pos);
            if (!word) return null;
            const symbol = lookup(state, state.sliceDoc(word.from, word.to));
            return symbol ? { ...tooltip(word.from, symbol), end: word.to } : null;
        }),
        showTooltip.compute(['doc', 'selection'], signature),
        keymap.of([{ key: 'F12', run: (view) => jump(view, view.state.selection.main.head) }]),
        EditorView.domEventHandlers({
            mousedown(event, view) {
                if (!(event.ctrlKey || event.metaKey) || event.button !== 0) return false;
                const pos = view.posAtCoords({ x: event.clientX, y: event.clientY });
                return pos !== null && jump(view, pos);
            },
        }),
    ];
}

function tooltip(pos: number, symbol: SymbolInfo): Tooltip {
    return {
        pos,
        above: true,
        create() {
            const dom = document.createElement('div');
            dom.style.cssText = 'padding:6px 10px;max-width:32rem;white-space:pre-wrap;overflow-wrap:anywhere';
            dom.textContent = `${symbol.detail}\n${symbol.info}`;
            return { dom };
        },
    };
}
