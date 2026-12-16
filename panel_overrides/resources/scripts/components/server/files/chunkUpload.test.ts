import { ChunkUpload } from './chunkUpload';

test('resumes at the acknowledged byte after a lost reply', async () => {
    const offsets: number[] = [];
    let received = 0;
    const job = new ChunkUpload(new Blob(['abcdef']), async (action, offset, chunk) => {
        if (action === 'status') return received;
        if (action === 'finish') return -1;
        offsets.push(offset);
        received += chunk!.size;
        if (!offset) throw new Error('offline');
        return received;
    }, () => {}, 3);
    await job.start();
    expect(job.state).toBe('Failed');
    await job.start();
    expect(offsets).toEqual([0, 3]);
    expect(job.loaded).toBe(6);
    expect(job.state).toBe('Complete');
});

test('pause stops before the next chunk and resume completes', async () => {
    let received = 0;
    const job = new ChunkUpload(new Blob(['abcdef']), async (action, offset, chunk) => {
        if (action === 'status') return received;
        if (action === 'finish') return -1;
        if (!offset) job.pause();
        return received += chunk!.size;
    }, () => {}, 3);
    await job.start();
    expect(job.state).toBe('Paused');
    expect(received).toBe(3);
    await job.start();
    expect(received).toBe(6);
    expect(job.state).toBe('Complete');
});

test('requires explicit replacement when the target exists', async () => {
    const job = new ChunkUpload(new Blob([]), async (action, offset, chunk, replace) => {
        if (action === 'status') return 0;
        if (!replace) throw { response: { status: 412 } };
        return -1;
    }, () => {});
    await job.start();
    expect(job.state).toBe('Duplicate');
    await job.start(true);
    expect(job.state).toBe('Complete');
});

test('cancelling during a chunk discards staging after the request settles', async () => {
    const actions: string[] = [];
    const job = new ChunkUpload(new Blob(['a']), async (action) => {
        actions.push(action);
        if (action === 'chunk') job.cancel();
        return action === 'chunk' ? 1 : 0;
    }, () => {});
    await job.start();
    expect(actions).toEqual(['status', 'chunk', 'cancel']);
    expect(job.state).toBe('Cancelled');
});

test('waits for the rate limit window and retries the same chunk', async () => {
    jest.useFakeTimers({ doNotFake: ['performance'] });
    let attempts = 0;
    const job = new ChunkUpload(new Blob(['a']), async (action) => {
        if (action === 'status') return 0;
        if (action === 'finish') return -1;
        if (++attempts === 1) throw { response: { status: 429 } };
        return 1;
    }, () => {});
    const pending = job.start();
    await Promise.resolve();
    await Promise.resolve();
    for (let i = 0; i < 6; i++) await Promise.resolve();
    jest.advanceTimersByTime(61000);
    await pending;
    jest.useRealTimers();
    expect(attempts).toBe(2);
    expect(job.state).toBe('Complete');
});
