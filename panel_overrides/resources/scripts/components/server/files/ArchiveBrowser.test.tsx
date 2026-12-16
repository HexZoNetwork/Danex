import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import ArchiveBrowser from './ArchiveBrowser';

let mockPermissions = ['file.read', 'file.read-content'];
jest.mock(
    '@/plugins/usePermissions',
    () => ({ usePermissions: (keys: string[]) => keys.map((k) => mockPermissions.includes(k)) }),
    { virtual: true }
);
jest.mock(
    '@/state/server',
    () => ({
        ServerContext: {
            useStoreState: (fn: Function) => fn({ server: { data: { uuid: 'test' } }, files: { directory: '/docs' } }),
        },
    }),
    { virtual: true }
);
jest.mock(
    '@/plugins/useFileManagerSwr',
    () => () => ({ data: ['a.zip', 'b.tar', 'c.txt'].map((name) => ({ name, isFile: true, size: 100 })) }),
    { virtual: true }
);
jest.mock('@/api/http', () => ({}), { virtual: true });
jest.mock('@/api/server/files/getFileUploadUrl', () => jest.fn(), { virtual: true });

test('lists supported archives and gates access and extraction separately', () => {
    const render = () => renderToStaticMarkup(<ArchiveBrowser />);
    expect(render()).toContain('a.zip');
    expect(render()).toContain('b.tar');
    expect(render()).not.toContain('c.txt');
    expect(render()).toContain('Browse only');
    mockPermissions.push('file.create', 'file.archive');
    expect(render()).not.toContain('Browse only');
    mockPermissions = ['file.read'];
    expect(render()).toBe('');
});
