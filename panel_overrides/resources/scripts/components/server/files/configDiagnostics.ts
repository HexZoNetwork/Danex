import { parseDocument } from 'yaml';
import { parse } from 'smol-toml';

type Diagnostic = { line: number; message: string };

export function configDiagnostics(path: string, text: string): Diagnostic[] {
    const name = path.toLowerCase().split('/').pop() || '';
    if (text.length > 512 * 1024 || !/\.(json|ya?ml|toml)$|^server\.properties$/.test(name)) return [];
    try {
        if (name.endsWith('.json')) JSON.parse(text);
        else if (name.endsWith('.toml')) parse(text);
        else if (/\.ya?ml$/.test(name)) {
            return parseDocument(text)
                .errors.slice(0, 30)
                .map((error) => ({
                    line: error.linePos?.[0].line || 1,
                    message: error.message,
                }));
        } else {
            const issues: Diagnostic[] = [];
            const keys = new Set<string>();
            const lines = text.split('\n');
            for (let index = 0; index < lines.length; index++) {
                const raw = lines[index];
                const entry = raw.trim();
                if (!entry || /^[#!]/.test(entry)) continue;
                const [key, ...parts] = entry.split(/\s*[=:]\s*/);
                const value = parts.join('=');
                const report = (message: string) => issues.push({ line: index + 1, message });
                if (!parts.length || !key) report('Expected key=value');
                else if (keys.has(key)) report(`Duplicate property: ${key}`);
                else if (
                    /^(server-port|rcon\.port|query\.port)$/.test(key) &&
                    (!/^\d+$/.test(value) || +value < 1 || +value > 65535)
                )
                    report('Port must be 1–65535');
                else if (
                    /^(online-mode|pvp|white-list|enable-rcon|enable-query|allow-flight|hardcore)$/.test(key) &&
                    !/^(true|false)$/i.test(value)
                )
                    report(`${key} expects true or false`);
                keys.add(key);
                if (issues.length >= 30) break;
            }
            return issues;
        }
    } catch (error) {
        const message = error instanceof Error ? error.message : String(error);
        const line = Number(message.match(/line\s+(\d+)/i)?.[1]) || Number((error as { line?: number }).line) || 1;
        return [{ line, message }];
    }
    return [];
}
