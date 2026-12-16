import { Extension } from '@codemirror/state';
import { foldService, StreamLanguage, StreamParser } from '@codemirror/language';
import { javascript } from '@codemirror/lang-javascript';
import { python } from '@codemirror/lang-python';
import { html } from '@codemirror/lang-html';
import { json } from '@codemirror/lang-json';
import { css } from '@codemirror/lang-css';
import { yaml } from '@codemirror/lang-yaml';

const modeAliases: Record<string, string> = {
    'text/css': 'css',
    'text/x-scss': 'scss',
    'text/x-sass': 'sass',
    'text/x-diff': 'diff',
    'text/x-dockerfile': 'dockerfile',
    'text/x-go': 'go',
    'text/x-csrc': 'clike',
    'text/x-chdr': 'clike',
    'text/x-c++src': 'cpp',
    'text/x-c++hdr': 'cpp',
    'text/x-java': 'java',
    'text/x-csharp': 'csharp',
    'text/x-objectivec': 'objectivec',
    'text/x-scala': 'scala',
    'text/x-kotlin': 'kotlin',
    'text/html': 'htmlmixed',
    'text/x-httpd-php': 'php',
    'application/json': 'json',
    'application/javascript': 'javascript',
    'text/javascript': 'javascript',
    'text/jsx': 'jsx',
    'text/x-lua': 'lua',
    'text/markdown': 'gfm',
    'text/x-nginx-conf': 'nginx',
    'text/x-perl': 'perl',
    'text/x-python': 'python',
    'text/x-ruby': 'ruby',
    'text/x-rustsrc': 'rust',
    'text/x-sh': 'shell',
    'text/x-sql': 'sql',
    'text/x-swift': 'swift',
    'text/x-toml': 'toml',
    'text/x-vue': 'vue',
    'application/xml': 'xml',
    'text/xml': 'xml',
    'text/x-yaml': 'yaml',
    'application/x-httpd-php': 'php',
    'text/x-php': 'php',
    'text/x-markdown': 'markdown',
    'text/x-gfm': 'gfm',
    'text/typescript': 'typescript',
    'application/typescript': 'typescript',
    'text/typescript-jsx': 'tsx',
    'text/tsx': 'tsx',
    'text/x-properties': 'properties',
    'text/x-ini': 'properties',
    'text/x-protobuf': 'protobuf',
    'text/x-brainfuck': 'brainfuck',
    'text/x-dart': 'dart',
    'text/x-handlebars-template': 'handlebars',
    'text/x-erlang': 'erlang',
    'text/x-pug': 'pug',
    'text/x-http': 'http',
    'message/http': 'http',
    'text/x-julia': 'julia',
    'text/x-rpm-spec': 'rpm',
    'text/x-twig': 'twig',
    'text/x-smarty': 'smarty',
    'text/x-shellscript': 'shell',
    'application/yaml': 'yaml',
    'text/yaml': 'yaml',
    'text/x-mysql': 'mysql',
    'text/x-pgsql': 'pgsql',
    'application/x-ejs': 'htmlembedded',
    'script/x-vue': 'vue',
};

export function modeName(mode: string) {
    return Object.prototype.hasOwnProperty.call(modeAliases, mode) ? modeAliases[mode] : mode;
}

const stream = (parser: StreamParser<unknown>) => StreamLanguage.define(parser);
const loaders: Record<string, () => Promise<Extension>> = {
    javascript: async () => javascript(),
    jsx: async () => javascript({ jsx: true }),
    typescript: async () => javascript({ typescript: true }),
    tsx: async () => javascript({ jsx: true, typescript: true }),
    htmlmixed: async () => html(),
    css: async () => css(),
    python: async () => python(),
    json: async () => json(),
    yaml: async () => yaml(),
    brainfuck: async () => stream((await import('@codemirror/legacy-modes/mode/brainfuck')).brainfuck),
    clike: async () => stream((await import('@codemirror/legacy-modes/mode/clike')).c),
    dart: async () => stream((await import('@codemirror/legacy-modes/mode/clike')).dart),
    diff: async () => stream((await import('@codemirror/legacy-modes/mode/diff')).diff),
    dockerfile: async () => stream((await import('@codemirror/legacy-modes/mode/dockerfile')).dockerFile),
    erlang: async () => stream((await import('@codemirror/legacy-modes/mode/erlang')).erlang),
    gfm: async () => compatibility('gfm', import('codemirror/mode/gfm/gfm')),
    go: async () => stream((await import('@codemirror/legacy-modes/mode/go')).go),
    handlebars: async () => compatibility('handlebars', import('codemirror/mode/handlebars/handlebars')),
    htmlembedded: async () => compatibility('htmlembedded', import('codemirror/mode/htmlembedded/htmlembedded')),
    http: async () => stream((await import('@codemirror/legacy-modes/mode/http')).http),
    julia: async () => stream((await import('@codemirror/legacy-modes/mode/julia')).julia),
    lua: async () => stream((await import('@codemirror/legacy-modes/mode/lua')).lua),
    markdown: async () => compatibility('markdown', import('codemirror/mode/markdown/markdown')),
    nginx: async () => stream((await import('@codemirror/legacy-modes/mode/nginx')).nginx),
    perl: async () => stream((await import('@codemirror/legacy-modes/mode/perl')).perl),
    php: async () => compatibility('php', import('codemirror/mode/php/php')),
    properties: async () => stream((await import('@codemirror/legacy-modes/mode/properties')).properties),
    protobuf: async () => stream((await import('@codemirror/legacy-modes/mode/protobuf')).protobuf),
    pug: async () => stream((await import('@codemirror/legacy-modes/mode/pug')).pug),
    rpm: async () => stream((await import('@codemirror/legacy-modes/mode/rpm')).rpmSpec),
    ruby: async () => stream((await import('@codemirror/legacy-modes/mode/ruby')).ruby),
    rust: async () => stream((await import('@codemirror/legacy-modes/mode/rust')).rust),
    sass: async () => stream((await import('@codemirror/legacy-modes/mode/sass')).sass),
    shell: async () => stream((await import('@codemirror/legacy-modes/mode/shell')).shell),
    smarty: async () => compatibility('smarty', import('codemirror/mode/smarty/smarty')),
    sql: async () => stream((await import('@codemirror/legacy-modes/mode/sql')).standardSQL),
    swift: async () => stream((await import('@codemirror/legacy-modes/mode/swift')).swift),
    toml: async () => stream((await import('@codemirror/legacy-modes/mode/toml')).toml),
    twig: async () => compatibility('twig', import('codemirror/mode/twig/twig')),
    vue: async () => compatibility('vue', import('codemirror/mode/vue/vue')),
    xml: async () => stream((await import('@codemirror/legacy-modes/mode/xml')).xml),
    cpp: async () => stream((await import('@codemirror/legacy-modes/mode/clike')).cpp),
    java: async () => stream((await import('@codemirror/legacy-modes/mode/clike')).java),
    scala: async () => stream((await import('@codemirror/legacy-modes/mode/clike')).scala),
    kotlin: async () => stream((await import('@codemirror/legacy-modes/mode/clike')).kotlin),
    csharp: async () => stream((await import('@codemirror/legacy-modes/mode/clike')).csharp),
    objectivec: async () => stream((await import('@codemirror/legacy-modes/mode/clike')).objectiveC),
    scss: async () => stream((await import('@codemirror/legacy-modes/mode/css')).sCSS),
    mysql: async () => stream((await import('@codemirror/legacy-modes/mode/sql')).mySQL),
    pgsql: async () => stream((await import('@codemirror/legacy-modes/mode/sql')).pgSQL),
};

// Only these mixed modes lack a CM6 legacy parser. Reuse their tokenizer, never a CM5 editor.
async function compatibility(name: string, registration: Promise<unknown>) {
    const { default: cm } = await import('codemirror');
    await registration;
    const parser = cm.getMode({ indentUnit: 4, tabSize: 4 }, name);
    const result = StreamLanguage.define({
        name,
        startState: () => cm.startState(parser),
        copyState: parser.copyState,
        token: (input, state) => {
            const line = new cm.StringStream(input.string);
            line.tabSize = 4;
            line.pos = input.pos;
            line.start = input.start;
            const token = parser.token!(line, state);
            input.pos = line.pos;
            return token?.replace(/\bheader(?:-([1-6]))?\b/g, (_, level) => 'heading' + (level || '')) || null;
        },
        blankLine: parser.blankLine,
    });
    return result;
}

export async function loadEditorMode(mode: string): Promise<Extension> {
    const name = modeName(mode);
    if (!Object.prototype.hasOwnProperty.call(loaders, name)) return [];
    const support = await loaders[name]();
    if (!(support instanceof StreamLanguage)) return support;
    return [
        support,
        foldService.of(({ doc }, start, from) => {
            const line = doc.lineAt(start);
            if (!line.text.trim()) return null;
            const heading = name === 'markdown' || name === 'gfm' ? line.text.match(/^(#{1,6})\s/)?.[1] : undefined;
            const indent = line.text.search(/\S/);
            let to = from;
            for (let n = line.number + 1; n <= doc.lines; n++) {
                const next = doc.line(n);
                if (!next.text.trim()) continue;
                if (heading) {
                    const level = next.text.match(/^(#{1,6})\s/)?.[1];
                    if (level && level.length <= heading.length) break;
                } else if (next.text.search(/\S/) <= indent) break;
                to = next.to;
            }
            return to > from ? { from, to } : null;
        }),
    ];
}
