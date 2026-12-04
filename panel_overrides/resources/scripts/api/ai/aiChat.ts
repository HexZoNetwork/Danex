import http from '@/api/http';

export interface AiConfig {
    enabled: boolean;
    maxSteps: number;
    sessionMaxBytes: number;
    model: string;
    gateway: string;
    capabilities: Record<string, boolean>;
}

export interface AiSessionMeta {
    id: string;
    title: string;
    created?: number;
    updated?: number;
    bytes?: number;
    messages?: number;
    compactions?: number;
    steps?: number;
}

export interface AiToolCall {
    id: string;
    type?: string;
    function: { name: string; arguments: string };
}

export interface AiMessage {
    role: 'system' | 'user' | 'assistant' | 'tool';
    content?: string | null;
    reasoning?: string;
    tool_calls?: AiToolCall[];
    tool_call_id?: string;
}

export interface AiSession {
    id: string;
    title: string;
    created?: number;
    updated?: number;
    messages: AiMessage[];
    summary?: string;
    compactions?: number;
    steps?: number;
    bytes?: number;
    running?: boolean;
    run_seq?: number;
    run_id?: number;
}

export interface AiEvent {
    type: string;
    [key: string]: any;
}

export interface AiProfile {
    name: string;
    instructions: string;
    updated?: number;
}

export interface AiSkill {
    id: string;
    name: string;
    description: string;
    content: string;
    enabled: boolean;
    created?: number;
    updated?: number;
}

export interface AiContextState {
    tokens: number;
    limit: number;
    percent: number;
    compact_at: number;
    trigger_tokens: number;
    should_compact: boolean;
}

export const getAiConfig = async (): Promise<AiConfig> => {
    const { data } = await http.get('/api/client/ai/config');

    return data;
};

export const listAiSessions = async (): Promise<{ sessions: AiSessionMeta[]; bytes: number }> => {
    const { data } = await http.get('/api/client/ai/sessions');

    return data;
};

export const createAiSession = async (): Promise<AiSession> => {
    const { data } = await http.post('/api/client/ai/sessions');

    return data.session;
};

export const getAiSession = async (id: string): Promise<AiSession> => {
    const { data } = await http.get(`/api/client/ai/sessions/${encodeURIComponent(id)}`);

    return data.session;
};

export const deleteAiSession = async (id: string): Promise<void> => {
    await http.delete(`/api/client/ai/sessions/${encodeURIComponent(id)}`);
};

export const getAiMemory = async (): Promise<string> => {
    const { data } = await http.get('/api/client/ai/memory');

    return data.content || '';
};

export const saveAiMemory = async (content: string): Promise<string> => {
    const { data } = await http.put('/api/client/ai/memory', { content });

    return data.content || '';
};

export const getAiProfile = async (): Promise<AiProfile> => {
    const { data } = await http.get('/api/client/ai/profile');

    return data.profile;
};

export const saveAiProfile = async (name: string, instructions: string): Promise<AiProfile> => {
    const { data } = await http.put('/api/client/ai/profile', { name, instructions });

    return data.profile;
};

export const listAiSkills = async (): Promise<AiSkill[]> => {
    const { data } = await http.get('/api/client/ai/skills');

    return data.skills || [];
};

export const createAiSkill = async (payload: {
    name: string;
    description: string;
    content: string;
    enabled: boolean;
}): Promise<AiSkill> => {
    const { data } = await http.post('/api/client/ai/skills', payload);

    return data.skill;
};

export const updateAiSkill = async (
    id: string,
    payload: Partial<Pick<AiSkill, 'name' | 'description' | 'content' | 'enabled'>>
): Promise<AiSkill> => {
    const { data } = await http.put(`/api/client/ai/skills/${encodeURIComponent(id)}`, payload);

    return data.skill;
};

export const deleteAiSkill = async (id: string): Promise<void> => {
    await http.delete(`/api/client/ai/skills/${encodeURIComponent(id)}`);
};

export const sendAiToolResult = async (callId: string, result: unknown): Promise<void> => {
    await http.post('/api/client/ai/tool-result', { call_id: callId, result });
};

const parseEvent = (chunk: string): AiEvent | null => {
    const lines = chunk.split('\n');
    let data = '';
    for (const line of lines) {
        if (line.startsWith('data:')) {
            data += line.slice(5).trimStart();
        }
    }
    if (!data) return null;
    try {
        return JSON.parse(data) as AiEvent;
    } catch {
        return null;
    }
};

export const streamAiChat = async (
    payload: { session_id?: string | null; message: string; context: Record<string, unknown> },
    onEvent: (event: AiEvent) => void,
    signal: AbortSignal
): Promise<void> => {
    const cookie = document.cookie.match(/(?:^|;\s*)XSRF-TOKEN=([^;]+)/);
    const response = await fetch('/api/client/ai/chat', {
        method: 'POST',
        credentials: 'same-origin',
        headers: {
            'Content-Type': 'application/json',
            Accept: 'text/event-stream',
            'X-Requested-With': 'XMLHttpRequest',
            ...(cookie ? { 'X-XSRF-TOKEN': decodeURIComponent(cookie[1]) } : {}),
        },
        body: JSON.stringify(payload),
        signal,
    });

    await consumeEventStream(response, onEvent);
};

export const resumeAiChat = async (
    sessionId: string,
    after: number,
    onEvent: (event: AiEvent) => void,
    signal: AbortSignal
): Promise<void> => {
    const response = await fetch(
        `/api/client/ai/sessions/${encodeURIComponent(sessionId)}/stream?after=${Math.max(-1, after)}`,
        {
            method: 'GET',
            credentials: 'same-origin',
            headers: {
                Accept: 'text/event-stream',
                'X-Requested-With': 'XMLHttpRequest',
            },
            signal,
        }
    );

    await consumeEventStream(response, onEvent);
};

export const cancelAiRun = async (sessionId: string): Promise<void> => {
    await http.post(`/api/client/ai/sessions/${encodeURIComponent(sessionId)}/cancel`);
};

const consumeEventStream = async (
    response: Response,
    onEvent: (event: AiEvent) => void
): Promise<void> => {
    if (!response.ok) {
        const text = await response.text();
        throw new Error(text.slice(0, 500) || `AI request failed (${response.status})`);
    }
    if (!response.body) {
        throw new Error('This browser cannot stream AI responses.');
    }

    const reader = response.body.getReader();
    const decoder = new TextDecoder();
    let buffer = '';

    for (;;) {
        const { done, value } = await reader.read();
        if (done) break;
        buffer += decoder.decode(value, { stream: true });

        let boundary = buffer.indexOf('\n\n');
        while (boundary >= 0) {
            const chunk = buffer.slice(0, boundary).replace(/\r/g, '');
            buffer = buffer.slice(boundary + 2);
            const event = parseEvent(chunk);
            if (event) onEvent(event);
            boundary = buffer.indexOf('\n\n');
        }
    }

    if (buffer.trim()) {
        const event = parseEvent(buffer.replace(/\r/g, ''));
        if (event) onEvent(event);
    }
};
