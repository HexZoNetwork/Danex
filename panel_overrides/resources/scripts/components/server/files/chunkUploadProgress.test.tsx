import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { ChunkUpload, UploadControl } from './chunkUpload';
import Progress from './FileUploadProgress';

const mockUploads: Record<string, unknown> = {};
jest.mock('@/state/server', () => ({ ServerContext: {
    useStoreState: () => mockUploads,
    useStoreActions: () => jest.fn(),
} }), { virtual: true });

test('renders progress and the relevant control for each transfer state', () => {
    const job = new ChunkUpload(new Blob(['xx']), async () => 0, () => {});
    mockUploads['/folder/example'] = { abort: new UploadControl(job), loaded: 1, total: 2 };
    for (const [state, label] of Object.entries({ Uploading: 'Pause', Paused: 'Resume', Failed: 'Retry', Duplicate: 'Replace' })) {
        job.state = state;
        const html = renderToStaticMarkup(<Progress />);
        expect(html).toContain(label);
        expect(html).toContain('50%');
        expect(html).toContain('/folder/example');
    }
});
