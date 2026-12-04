import type { AiEditorBridge, AiTerminalBridge } from '@/components/ai/bridge';

declare global {
    interface Window {
        __HEX_AI_EDITOR__?: AiEditorBridge;
        __HEX_AI_TERMINAL__?: AiTerminalBridge;
        __HEX_AI_NAVIGATE__?: (path: string) => void;
        __HEX_AI_OPEN__?: (prompt?: string) => void;
        __HEX_AI_TOGGLE__?: () => void;
    }
}

export {};
