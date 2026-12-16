export type SendChunk = (action: 'chunk' | 'status' | 'finish' | 'cancel', offset: number, chunk?: Blob, replace?: boolean) => Promise<number>;

export class ChunkUpload {
    state = 'Queued';
    loaded = 0;
    constructor(readonly file: Blob, private send: SendChunk, private changed: () => void, private chunkSize = 1024 * 1024) {}

    message = '';
    private cancelled = false;

    cancel() {
        if (['Finalizing', 'Complete', 'Cancelled'].includes(this.state)) return;
        this.cancelled = true;
        if (!['Uploading', 'Pausing'].includes(this.state)) void this.discard();
        else this.pause();
    }

    private async discard() {
        this.state = 'Cancelled';
        this.changed();
        await this.send('cancel', 0).catch(() => undefined);
    }

    pause() {
        if (this.state === 'Uploading') this.state = 'Pausing';
        this.changed();
    }

    private stopped(offset: number) {
        if (this.state !== 'Pausing') return false;
        if (this.cancelled) return true;
        this.loaded = offset;
        this.state = 'Paused';
        this.changed();
        return true;
    }

    private async request(...args: Parameters<SendChunk>) {
        try {
            return await this.send(...args);
        } catch (error: any) {
            if (error?.response?.status !== 429 || this.cancelled) throw error;
            this.message = 'Rate limited. Retrying in one minute…';
            this.changed();
            await new Promise((resolve) => setTimeout(resolve, 61000));
            this.message = '';
            if (this.cancelled || this.state === 'Pausing') return args[1];
            return this.send(...args);
        }
    }

    async start(replace = false) {
        if (this.state === 'Duplicate' && replace) this.state = 'Queued';
        if (!['Queued', 'Failed', 'Paused'].includes(this.state)) return;
        this.message = '';
        this.state = 'Uploading';
        this.changed();
        try {
            let offset = await this.request('status', 0);
            if (offset >= 0 && this.stopped(offset)) return;
            while (offset !== -1 && offset < this.file.size) {
                this.loaded = offset;
                this.changed();
                const part = this.file.slice(offset, offset + this.chunkSize);
                const next = await this.request('chunk', offset, part);
                if (this.stopped(next)) return;
                if (next !== offset + part.size) throw new Error('Unexpected upload offset.');
                offset = next;
            }
            this.loaded = this.file.size;
            this.state = 'Finalizing';
            this.changed();
            if (offset !== -1 && await this.request('finish', offset, undefined, replace) !== -1) throw new Error('Upload incomplete.');
            this.state = 'Complete';
        } catch (error: any) {
            this.message = error?.response?.data?.message || error?.message || 'Upload failed.';
            this.state = error?.response?.status === 412 ? 'Duplicate' : 'Failed';
        } finally {
            if (this.cancelled) await this.discard();
        }
        this.changed();
    }
}

// Preserve the manager's existing AbortController-based cancellation contract.
export class UploadControl extends AbortController {
    constructor(readonly job: ChunkUpload) {
        super();
        this.signal.addEventListener('abort', () => job.cancel(), { once: true });
    }
}
