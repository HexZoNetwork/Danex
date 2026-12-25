import useSWR from 'swr';
import http, { PaginatedResult } from '@/api/http';
import { ServerContext } from '@/state/server';

export type FileEditSource = 'editor' | 'ai' | 'restore';

export interface FileEdit {
    id: number;
    path: string;
    source: FileEditSource;
    userId: number;
    username: string;
    email: string | null;
    timestamp: number;
}

export type FileEditPage = PaginatedResult<FileEdit>;

export const fileEditKey = (uuid: string | undefined, page: number, perPage = 25) =>
    uuid ? ['server-file-edits', uuid, page, perPage] : null;

export const useFileEdits = (page = 1, perPage = 25) => {
    const uuid = ServerContext.useStoreState((state) => state.server.data?.uuid);

    return useSWR<FileEditPage>(fileEditKey(uuid, page, perPage), async () => {
        const { data } = await http.get(`/api/client/servers/${uuid}/files/edits`, {
            params: { page, per_page: perPage },
        });

        return data as FileEditPage;
    }, {
        revalidateOnFocus: false,
    });
};

export const fetchFileEditDiff = async (
    uuid: string,
    revision: number
): Promise<{ path: string; content: string; current: string | null }> => {
    const { data } = await http.get(`/api/client/servers/${uuid}/files/edits/${revision}`);

    return data as { path: string; content: string; current: string | null };
};

export const restoreFileEdit = async (uuid: string, revision: number): Promise<{ path: string; unchanged: boolean }> => {
    const { data } = await http.post(`/api/client/servers/${uuid}/files/edits/${revision}/restore`);

    return data as { path: string; unchanged: boolean };
};
