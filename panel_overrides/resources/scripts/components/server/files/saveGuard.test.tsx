/** @jest-environment jsdom */
import { fireEvent, screen } from '@testing-library/react';
import { createHash, webcrypto } from 'crypto';
import { TextEncoder } from 'util';
import http from '@/api/http';
import read from '@/api/server/files/getFileContents';
import { guardedSave } from './saveGuard';

jest.mock('@/api/http', () => ({ post: jest.fn(), get: jest.fn() }));
jest.mock('@/api/server/files/getFileContents', () => jest.fn());

Object.defineProperty(globalThis, 'crypto', { value: webcrypto });
Object.assign(globalThis, { TextEncoder });
const post = http.post as jest.Mock;
const digest = (text: string) => createHash('sha256').update(text).digest('hex');
beforeEach(() => {
    jest.resetAllMocks();
    post.mockRejectedValueOnce({ response: { status: 409 } });
    (read as jest.Mock).mockResolvedValue('remote');
});

test('retry uses the reviewed content hash, never an unconditional overwrite', async () => {
    const pending = guardedSave('uuid', '/x', 'original', 'edited');
    fireEvent.click(await screen.findByText('Replace reviewed server copy'));
    await pending;
    expect(post.mock.calls.map(call => call[2].headers['X-Editor-Base'])).toEqual([digest('original'), digest('remote')]);
});

test('cancelling a conflict makes no second write', async () => {
    const pending = guardedSave('uuid', '/x', 'original', 'edited');
    fireEvent.click(await screen.findByText('Cancel and keep editing'));
    await expect(pending).rejects.toThrow('cancelled');
    expect(post).toHaveBeenCalledTimes(1);
});

test('creation never retries over an existing file', async () => {
    await expect(guardedSave('uuid', '/x', null, 'edited')).rejects.toBeDefined();
    expect(post.mock.calls[0][2].headers['X-Editor-Base']).toBe('new');
    expect(read).not.toHaveBeenCalled();
});

test('AI saves are tagged so the activity log can identify them', async () => {
    post.mockReset();
    await guardedSave('uuid', '/x', 'original', 'edited', 'ai');
    expect(post.mock.calls[0][2].headers['X-Editor-Source']).toBe('ai');
});
