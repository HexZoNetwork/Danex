import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import styled from 'styled-components/macro';
import { FontAwesomeIcon } from '@fortawesome/react-fontawesome';
import {
    faBolt,
    faBook,
    faBrain,
    faCheck,
    faChevronLeft,
    faCommentDots,
    faExclamationTriangle,
    faHistory,
    faPaperPlane,
    faPlus,
    faStopCircle,
    faTimes,
    faTrash,
} from '@fortawesome/free-solid-svg-icons';
import {
    createAiSession,
    createAiSkill,
    cancelAiRun,
    deleteAiSession,
    deleteAiSkill,
    getAiConfig,
    getAiMemory,
    getAiProfile,
    getAiSession,
    listAiSessions,
    listAiSkills,
    resumeAiChat,
    saveAiMemory,
    saveAiProfile,
    sendAiToolResult,
    streamAiChat,
    updateAiSkill,
} from '@/api/ai/aiChat';
import type { AiConfig, AiEvent, AiProfile, AiSession, AiSessionMeta, AiSkill, AiToolCall } from '@/api/ai/aiChat';
import { executeClientTool } from '@/components/ai/bridge';
import { editorReviewPrompt, readEditorSnapshot, type EditorReviewMode } from '@/components/ai/editorReview';

type Position = { x: number; y: number };
type Size = { w: number; h: number };
type DockTab = 'chat' | 'sessions' | 'agent' | 'memory';
type ToolChip = {
    call_id: string;
    name: string;
    status: 'running' | 'ok' | 'error';
    arguments?: string;
    preview?: string;
};
type ChatItem = {
    id: string;
    kind: 'user' | 'assistant' | 'error' | 'note';
    text: string;
    thinking?: string;
    tools?: ToolChip[];
    step?: number;
};
type AiQuestionOption = {
    label: string;
    description?: string;
    value?: string;
};
type AiQuestion = {
    header?: string;
    question: string;
    type?: string;
    options?: AiQuestionOption[];
    placeholder?: string;
    required?: boolean;
    allow_other?: boolean;
};
type QuestionRequest = {
    call_id: string;
    questions: AiQuestion[];
};

const parseQuestionRequest = (callId: string, raw: unknown): QuestionRequest | null => {
    if (!callId) return null;
    const payload = raw as { questions?: unknown } | undefined;
    const source = payload && typeof payload === 'object' && Array.isArray(payload.questions) ? payload.questions : [];
    const questions: AiQuestion[] = source
        .slice(0, 5)
        .map((item: unknown): AiQuestion | null => {
            if (typeof item === 'string') return { question: item };
            if (!item || typeof item !== 'object') return null;
            const record = item as Record<string, unknown>;
            if (typeof record.question !== 'string' || !record.question.trim()) return null;
            const options = Array.isArray(record.options)
                ? record.options
                      .map((option: unknown): AiQuestionOption | null => {
                          if (typeof option === 'string') return { label: option };
                          if (!option || typeof option !== 'object') return null;
                          const entry = option as Record<string, unknown>;
                          const label = String(entry.label ?? entry.value ?? '').trim();
                          if (!label) return null;

                          return {
                              label,
                              description: entry.description ? String(entry.description) : undefined,
                              value: entry.value ? String(entry.value) : undefined,
                          };
                      })
                      .filter((option): option is AiQuestionOption => option !== null)
                : [];

            return {
                header: record.header ? String(record.header) : undefined,
                question: String(record.question),
                type:
                    typeof record.type === 'string' &&
                    ['select', 'multi_select', 'text', 'confirm'].includes(record.type)
                        ? record.type
                        : undefined,
                options,
                placeholder: record.placeholder ? String(record.placeholder) : undefined,
                required: record.required !== false,
                allow_other: record.allow_other !== false,
            };
        })
        .filter((question): question is AiQuestion => question !== null);

    return questions.length ? { call_id: callId, questions } : null;
};

const SESSION_KEY = 'hexai:session';
const PANEL_MIN_W = 340;
const PANEL_MIN_H = 380;

const uid = () => Date.now().toString(36) + Math.random().toString(36).slice(2, 7);

const clamp = (value: number, min: number, max: number) => Math.max(min, Math.min(max, value));

const formatBytes = (bytes?: number) => {
    if (!bytes || bytes < 0) return '0 B';
    const units = ['B', 'KB', 'MB', 'GB'];
    let value = bytes;
    let unit = 0;
    while (value >= 1024 && unit < units.length - 1) {
        value /= 1024;
        unit += 1;
    }

    return `${value.toFixed(value >= 10 || unit === 0 ? 0 : 1)} ${units[unit]}`;
};

const formatTime = (seconds?: number) => {
    if (!seconds) return '';
    try {
        return new Date(seconds * 1000).toLocaleString(undefined, {
            month: 'short',
            day: 'numeric',
            hour: '2-digit',
            minute: '2-digit',
        });
    } catch {
        return '';
    }
};

const safePreview = (value: unknown) => {
    if (typeof value === 'string') return value.slice(0, 1200);
    try {
        return JSON.stringify(value).slice(0, 1200);
    } catch {
        return String(value).slice(0, 1200);
    }
};

const summarizeTools = (tools: ToolChip[]) => {
    const counts = new Map<string, number>();
    tools.forEach((tool) => counts.set(tool.name, (counts.get(tool.name) || 0) + 1));
    const names = Array.from(counts.entries())
        .sort((left, right) => right[1] - left[1])
        .slice(0, 4)
        .map(([name, count]) => (count > 1 ? `${name} ×${count}` : name));

    return `${names.join(' · ')}${counts.size > 4 ? ' · …' : ''}`;
};

const Panel = styled.div.attrs({ className: 'hexai-panel' })`
    position: fixed;
    z-index: 9998;
    display: flex;
    flex-direction: column;
    overflow: hidden;
    border-radius: 14px;
    border: 1px solid rgba(242, 238, 230, 0.14);
    background: #0f0e0c;
    color: #f2eee6;
    font-family: 'IBM Plex Sans', ui-sans-serif, system-ui, -apple-system, sans-serif;
    box-shadow: 0 30px 80px rgba(0, 0, 0, 0.6);
`;

const Head = styled.div.attrs({ className: 'hexai-head' })`
    display: flex;
    align-items: center;
    gap: 10px;
    padding: 12px 12px 12px 14px;
    border-bottom: 1px solid rgba(242, 238, 230, 0.1);
    background: linear-gradient(180deg, #181613 0%, #12110f 100%);
    cursor: grab;
    touch-action: none;
    user-select: none;

    &:active {
        cursor: grabbing;
    }
`;

const Dot = styled.span<{ live?: boolean }>`
    width: 9px;
    height: 9px;
    flex: 0 0 auto;
    border-radius: 999px;
    background: ${(props) => (props.live ? '#9ecf8b' : '#e8e2d6')};
    box-shadow: ${(props) => (props.live ? '0 0 0 4px rgba(158, 207, 139, 0.12)' : 'none')};
`;

const Title = styled.div`
    display: flex;
    flex-direction: column;
    min-width: 0;
    flex: 1 1 auto;
`;

const Name = styled.span`
    font-size: 13px;
    font-weight: 600;
    letter-spacing: 0.12em;
    text-transform: uppercase;
`;

const Sub = styled.span`
    margin-top: 1px;
    overflow: hidden;
    color: #857f75;
    font-size: 10.5px;
    letter-spacing: 0.02em;
    text-overflow: ellipsis;
    white-space: nowrap;
`;

const IconButton = styled.button`
    display: inline-flex;
    align-items: center;
    justify-content: center;
    width: 28px;
    height: 28px;
    flex: 0 0 auto;
    border: 1px solid transparent;
    border-radius: 7px;
    background: transparent;
    color: #b0aaa0;
    font-size: 12px;
    cursor: pointer;
    transition: background 120ms, color 120ms, border-color 120ms;

    &:hover {
        border-color: rgba(242, 238, 230, 0.14);
        background: rgba(242, 238, 230, 0.06);
        color: #f2eee6;
    }

    &:disabled {
        opacity: 0.4;
        cursor: default;
    }
`;

const Tabs = styled.div.attrs({ className: 'hexai-tabs' })`
    display: flex;
    gap: 4px;
    padding: 7px 10px;
    border-bottom: 1px solid rgba(242, 238, 230, 0.08);
    background: #12110f;
`;

const Tab = styled.button<{ active?: boolean }>`
    flex: 1 1 0;
    padding: 5px 8px;
    border: 1px solid ${(props) => (props.active ? 'rgba(232, 226, 214, 0.24)' : 'transparent')};
    border-radius: 6px;
    background: ${(props) => (props.active ? 'rgba(232, 226, 214, 0.1)' : 'transparent')};
    color: ${(props) => (props.active ? '#f2eee6' : '#857f75')};
    font-size: 10.5px;
    font-weight: 600;
    letter-spacing: 0.09em;
    text-transform: uppercase;
    cursor: pointer;

    &:hover {
        color: #f2eee6;
    }
`;

const Body = styled.div`
    position: relative;
    display: flex;
    flex: 1 1 auto;
    flex-direction: column;
    min-height: 0;
`;

const Scroll = styled.div`
    flex: 1 1 auto;
    overflow-y: auto;
    padding: 14px;
    scrollbar-width: thin;
    scrollbar-color: rgba(242, 238, 230, 0.18) transparent;

    &::-webkit-scrollbar {
        width: 7px;
    }

    &::-webkit-scrollbar-thumb {
        border-radius: 4px;
        background: rgba(242, 238, 230, 0.16);
    }
`;

const Empty = styled.div`
    display: flex;
    flex-direction: column;
    gap: 12px;
    align-items: flex-start;
    padding: 6px 2px;
    color: #857f75;
    font-size: 12.5px;
    line-height: 1.6;
`;

const Prompt = styled.button`
    padding: 7px 10px;
    border: 1px solid rgba(242, 238, 230, 0.14);
    border-radius: 8px;
    background: rgba(242, 238, 230, 0.035);
    color: #cfc9bf;
    font-size: 11.5px;
    text-align: left;
    cursor: pointer;

    &:hover {
        border-color: rgba(242, 238, 230, 0.28);
        background: rgba(242, 238, 230, 0.07);
        color: #f2eee6;
    }
`;

const Row = styled.div<{ kind: ChatItem['kind'] }>`
    display: flex;
    margin-bottom: 12px;
    justify-content: ${(props) => (props.kind === 'user' ? 'flex-end' : 'flex-start')};
`;

const BubbleText = styled.div<{ kind: ChatItem['kind'] }>`
    max-width: 88%;
    padding: 9px 11px;
    border: 1px solid
        ${(props) =>
            props.kind === 'user'
                ? 'rgba(232, 226, 214, 0.2)'
                : props.kind === 'error'
                ? 'rgba(209, 118, 96, 0.35)'
                : props.kind === 'note'
                ? 'rgba(158, 207, 139, 0.25)'
                : 'rgba(242, 238, 230, 0.09)'};
    border-radius: ${(props) => (props.kind === 'user' ? '11px 11px 3px 11px' : '11px 11px 11px 3px')};
    background: ${(props) =>
        props.kind === 'user'
            ? 'rgba(232, 226, 214, 0.13)'
            : props.kind === 'error'
            ? 'rgba(209, 118, 96, 0.1)'
            : props.kind === 'note'
            ? 'rgba(158, 207, 139, 0.07)'
            : 'rgba(242, 238, 230, 0.035)'};
    color: ${(props) => (props.kind === 'error' ? '#e3a294' : props.kind === 'note' ? '#a9c39d' : '#e9e4da')};
    font-size: 12.5px;
    line-height: 1.62;
    white-space: normal;
    word-break: break-word;

    p {
        margin: 0 0 6px;
        white-space: pre-wrap;
    }

    p:last-child {
        margin-bottom: 0;
    }

    h1,
    h2,
    h3,
    h4,
    h5,
    h6 {
        margin: 9px 0 5px;
        line-height: 1.32;
        font-weight: 650;
        color: #f2eee6;
    }

    h1:first-child,
    h2:first-child,
    h3:first-child,
    h4:first-child,
    h5:first-child,
    h6:first-child {
        margin-top: 0;
    }

    h1 {
        font-size: 16px;
    }

    h2 {
        font-size: 14.5px;
    }

    h3 {
        font-size: 13.5px;
    }

    h4,
    h5,
    h6 {
        font-size: 12.5px;
        letter-spacing: 0.02em;
    }

    ul,
    ol {
        margin: 4px 0 7px;
        padding-left: 18px;
    }

    li {
        margin: 2px 0;
    }

    li > p {
        margin: 0;
        white-space: normal;
    }

    li > ul,
    li > ol {
        margin: 2px 0;
    }

    blockquote {
        margin: 6px 0;
        padding: 3px 0 3px 9px;
        border-left: 2px solid rgba(158, 207, 139, 0.4);
        color: #b9b2a7;
    }

    a {
        color: #9ecf8b;
        text-decoration: underline;
        text-underline-offset: 2px;
    }

    code {
        padding: 1px 4px;
        border-radius: 4px;
        background: rgba(242, 238, 230, 0.08);
        color: #d9d3c8;
        font-family: 'JetBrains Mono', ui-monospace, SFMono-Regular, Menlo, monospace;
        font-size: 11px;
    }

    hr {
        margin: 9px 0;
        border: 0;
        border-top: 1px solid rgba(242, 238, 230, 0.14);
    }

    .md-table {
        margin: 7px 0;
        overflow-x: auto;
    }

    table {
        width: 100%;
        border-collapse: collapse;
        font-size: 11.5px;
    }

    th,
    td {
        padding: 4px 7px;
        border: 1px solid rgba(242, 238, 230, 0.13);
        text-align: left;
        vertical-align: top;
    }

    th {
        background: rgba(242, 238, 230, 0.06);
        color: #e9e4da;
        font-weight: 600;
    }

    .spoiler {
        border-radius: 3px;
        background: rgba(242, 238, 230, 0.16);
        color: transparent;
        cursor: help;
    }

    .spoiler:hover {
        background: rgba(242, 238, 230, 0.06);
        color: inherit;
    }

    pre {
        margin: 7px 0;
        padding: 9px;
        overflow-x: auto;
        border-radius: 7px;
        background: #080807;
        color: #d9d3c8;
        font-family: 'JetBrains Mono', ui-monospace, SFMono-Regular, Menlo, monospace;
        font-size: 11.5px;
        line-height: 1.55;
        white-space: pre;
    }

    pre code {
        padding: 0;
        background: transparent;
        font-size: inherit;
    }
`;

const AssistantCard = styled.div`
    display: flex;
    flex-direction: column;
    gap: 6px;
    max-width: 92%;
    min-width: 0;
`;

const ThinkingBox = styled.div`
    max-width: 100%;
    overflow: hidden;
    border: 1px solid rgba(232, 226, 214, 0.12);
    border-radius: 9px;
    background: rgba(232, 226, 214, 0.03);
`;

const ThinkingHead = styled.button`
    display: flex;
    align-items: center;
    gap: 7px;
    width: 100%;
    padding: 7px 9px;
    border: 0;
    background: transparent;
    color: #a9a399;
    font-size: 11px;
    letter-spacing: 0.03em;
    text-align: left;
    cursor: pointer;

    &:hover {
        color: #e9e4da;
        background: rgba(242, 238, 230, 0.04);
    }

    span:last-child {
        margin-left: auto;
        color: #857f75;
    }
`;

const ThinkingBody = styled.pre`
    max-height: 260px;
    margin: 0;
    padding: 8px 10px 10px;
    overflow: auto;
    border-top: 1px solid rgba(242, 238, 230, 0.08);
    color: #b9b2a7;
    font-family: 'JetBrains Mono', ui-monospace, SFMono-Regular, Menlo, monospace;
    font-size: 10.5px;
    line-height: 1.55;
    white-space: pre-wrap;
    word-break: break-word;
`;

const Activity = styled.div`
    max-width: 100%;
    overflow: hidden;
    border: 1px solid rgba(232, 226, 214, 0.1);
    border-radius: 8px;
    background: rgba(242, 238, 230, 0.02);
`;

const ActivityHead = styled.button`
    display: flex;
    align-items: center;
    gap: 6px;
    width: 100%;
    min-width: 0;
    padding: 6px 8px;
    border: 0;
    background: transparent;
    color: #9d978c;
    font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
    font-size: 10px;
    text-align: left;
    cursor: pointer;

    &:hover {
        background: rgba(242, 238, 230, 0.04);
        color: #e9e4da;
    }

    span:last-child {
        margin-left: auto;
        color: #857f75;
    }
`;

const ActivitySummary = styled.span`
    min-width: 0;
    overflow: hidden;
    color: #756f66;
    text-overflow: ellipsis;
    white-space: nowrap;
`;

const ToolRow = styled.div`
    display: flex;
    flex-wrap: wrap;
    gap: 4px;
    padding: 0 8px 7px;
`;

const Chip = styled.button<{ status: ToolChip['status'] }>`
    max-width: 100%;
    overflow: hidden;
    padding: 3px 6px;
    border: 1px solid
        ${(props) =>
            props.status === 'running'
                ? 'rgba(232, 226, 214, 0.18)'
                : props.status === 'error'
                ? 'rgba(209, 118, 96, 0.4)'
                : 'rgba(158, 207, 139, 0.28)'};
    border-radius: 6px;
    background: ${(props) => (props.status === 'error' ? 'rgba(209, 118, 96, 0.08)' : 'rgba(242, 238, 230, 0.04)')};
    color: ${(props) => (props.status === 'error' ? '#e3a294' : '#a9a399')};
    font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
    font-size: 10px;
    text-overflow: ellipsis;
    white-space: nowrap;
    cursor: pointer;
`;

const ToolOutput = styled.pre`
    max-height: 140px;
    margin: 0 8px 8px;
    padding: 8px;
    overflow: auto;
    border-radius: 6px;
    background: #080807;
    color: #9d978c;
    font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
    font-size: 10px;
    line-height: 1.5;
    white-space: pre-wrap;
`;

const Composer = styled.div`
    padding: 9px 10px 10px;
    border-top: 1px solid rgba(242, 238, 230, 0.1);
    background: #12110f;
`;

const StepBar = styled.div`
    display: flex;
    align-items: center;
    gap: 7px;
    margin-bottom: 7px;
    color: #857f75;
    font-size: 10px;
    letter-spacing: 0.04em;
`;

const Meter = styled.div`
    flex: 1 1 auto;
    height: 3px;
    overflow: hidden;
    border-radius: 99px;
    background: rgba(242, 238, 230, 0.08);
`;

const MeterFill = styled.div<{ pct: number; busy?: boolean }>`
    width: ${(props) => `${Math.max(2, Math.min(100, props.pct))}%`};
    height: 100%;
    border-radius: 99px;
    background: ${(props) => (props.busy ? '#e8e2d6' : 'rgba(232, 226, 214, 0.45)')};
    transition: width 220ms ease;
`;

const InputRow = styled.div`
    display: flex;
    align-items: flex-end;
    gap: 8px;
    padding: 8px;
    border: 1px solid rgba(242, 238, 230, 0.14);
    border-radius: 10px;
    background: #0b0b09;
`;

const Input = styled.textarea`
    flex: 1 1 auto;
    min-height: 22px;
    max-height: 120px;
    padding: 2px;
    resize: none;
    border: 0;
    background: transparent;
    color: #f2eee6;
    font-family: inherit;
    font-size: 12.5px;
    line-height: 1.55;
    outline: none;

    &::placeholder {
        color: #6f6a61;
    }
`;

const Send = styled.button`
    display: inline-flex;
    align-items: center;
    justify-content: center;
    width: 30px;
    height: 30px;
    flex: 0 0 auto;
    border: 0;
    border-radius: 8px;
    background: #e8e2d6;
    color: #0a0908;
    font-size: 12px;
    cursor: pointer;

    &:disabled {
        background: rgba(232, 226, 214, 0.14);
        color: #6f6a61;
        cursor: default;
    }
`;

const Stop = styled(Send)`
    background: rgba(209, 118, 96, 0.2);
    color: #e3a294;
`;

const SessionRow = styled.div`
    display: flex;
    align-items: center;
    gap: 8px;
    padding: 8px;
    border: 1px solid rgba(242, 238, 230, 0.08);
    border-radius: 8px;
    background: rgba(242, 238, 230, 0.025);
    cursor: pointer;

    &:hover {
        border-color: rgba(242, 238, 230, 0.18);
        background: rgba(242, 238, 230, 0.055);
    }
`;

const SessionMain = styled.div`
    flex: 1 1 auto;
    min-width: 0;
`;

const SessionTitle = styled.div`
    overflow: hidden;
    color: #e9e4da;
    font-size: 12px;
    font-weight: 500;
    text-overflow: ellipsis;
    white-space: nowrap;
`;

const SessionMeta = styled.div`
    margin-top: 2px;
    color: #857f75;
    font-size: 10px;
`;

const MemoryArea = styled.textarea`
    width: 100%;
    min-height: 320px;
    padding: 10px;
    resize: vertical;
    border: 1px solid rgba(242, 238, 230, 0.12);
    border-radius: 8px;
    background: #0b0b09;
    color: #e9e4da;
    font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
    font-size: 11.5px;
    line-height: 1.6;
    outline: none;
`;

const TextInput = styled.input`
    width: 100%;
    margin-top: 6px;
    padding: 8px 10px;
    border: 1px solid rgba(242, 238, 230, 0.12);
    border-radius: 8px;
    background: #0b0b09;
    color: #e9e4da;
    font-size: 12px;
    outline: none;
`;

const SectionTitle = styled.div`
    margin: 14px 0 6px;
    color: #a9a296;
    font-size: 10px;
    font-weight: 600;
    letter-spacing: 0.08em;
    text-transform: uppercase;
`;

const SkillStack = styled.div`
    display: flex;
    flex-direction: column;
    gap: 6px;
    margin: 8px 0;
`;

const FooterNote = styled.div`
    margin-top: 8px;
    color: #6f6a61;
    font-size: 10px;
    line-height: 1.5;
`;

const Resize = styled.div`
    position: absolute;
    right: 0;
    bottom: 0;
    width: 16px;
    height: 16px;
    cursor: nwse-resize;
    touch-action: none;
    background: linear-gradient(
        135deg,
        transparent 0 45%,
        rgba(242, 238, 230, 0.2) 45% 55%,
        transparent 55% 70%,
        rgba(242, 238, 230, 0.2) 70% 80%,
        transparent 80%
    );
`;

const defaultBubblePos = (): Position => {
    if (typeof window === 'undefined') return { x: 0, y: 0 };
    const mobile = window.innerWidth <= 700;
    const size = mobile ? 46 : 54;
    const margin = mobile ? 14 : 18;
    return {
        x: Math.max(8, window.innerWidth - size - margin),
        y: Math.max(8, window.innerHeight - size - margin),
    };
};

const Launcher = styled.button.attrs({ className: 'hexai-launcher' })<{ left: number; top: number; live?: boolean }>`
    position: fixed;
    z-index: 9999;
    left: ${(props) => `${props.left}px`};
    top: ${(props) => `${props.top}px`};
    display: flex;
    align-items: center;
    justify-content: center;
    width: 54px;
    height: 54px;
    border: 1px solid rgba(242, 238, 230, 0.22);
    border-radius: 50%;
    background: #12110f;
    color: #e8e2d6;
    font-size: 17px;
    box-shadow: 0 14px 40px rgba(0, 0, 0, 0.55);
    cursor: grab;
    touch-action: none;
    user-select: none;

    &:hover {
        border-color: rgba(242, 238, 230, 0.4);
        background: #1b1916;
    }
`;

const LiveDot = styled.span`
    position: absolute;
    top: 6px;
    right: 6px;
    width: 8px;
    height: 8px;
    border-radius: 50%;
    background: #9ecf8b;
    box-shadow: 0 0 0 3px rgba(158, 207, 139, 0.15);
`;

const MD_ESCAPE = '\\`*_{}[]()#+-.!~>|';
const SAFE_HREF = /^(?:https?:\/\/|mailto:)/i;
const isEscaped = (text: string, index: number) => {
    let slashes = 0;
    for (let cursor = index - 1; cursor >= 0 && text[cursor] === '\\'; cursor -= 1) slashes += 1;

    return slashes % 2 === 1;
};

const findDelimiter = (text: string, start: number, delimiter: string) => {
    let cursor = start;
    while (cursor < text.length) {
        const found = text.indexOf(delimiter, cursor);
        if (found === -1) return -1;
        if (!isEscaped(text, found)) return found;
        cursor = found + delimiter.length;
    }

    return -1;
};

const safeHref = (raw: string) => {
    const href = raw.trim();
    return SAFE_HREF.test(href) ? href : '';
};

function parseInline(text: string, keyPrefix = 'md'): React.ReactNode[] {
    const output: React.ReactNode[] = [];
    const starIsBold = !text.includes('**');
    let plain = '';
    let cursor = 0;
    const flush = () => {
        if (plain) {
            output.push(plain);
            plain = '';
        }
    };
    const push = (node: React.ReactNode) => {
        flush();
        output.push(node);
    };
    const nested = (value: string, index: number) => parseInline(value, `${keyPrefix}-${index}`);

    while (cursor < text.length) {
        const char = text[cursor];
        const key = `${keyPrefix}-${cursor}`;

        if (char === '\\' && cursor + 1 < text.length && MD_ESCAPE.includes(text[cursor + 1])) {
            plain += text[cursor + 1];
            cursor += 2;
            continue;
        }

        if (char === '`') {
            const end = findDelimiter(text, cursor + 1, '`');
            if (end !== -1) {
                push(<code key={key}>{text.slice(cursor + 1, end)}</code>);
                cursor = end + 1;
                continue;
            }
        }

        if (char === '[') {
            const link = /^\[([^\]\n]+)\]\(([^)\s]+)(?:\s+"[^"]*")?\)/.exec(text.slice(cursor));
            if (link) {
                const href = safeHref(link[2]);
                const label = nested(link[1], cursor);
                push(
                    href ? (
                        <a key={key} href={href} target={'_blank'} rel={'noopener noreferrer'}>
                            {label}
                        </a>
                    ) : (
                        <span key={key}>{label}</span>
                    )
                );
                cursor += link[0].length;
                continue;
            }
        }

        if (text.startsWith('**', cursor)) {
            const end = findDelimiter(text, cursor + 2, '**');
            if (end !== -1 && end > cursor + 2) {
                push(<strong key={key}>{nested(text.slice(cursor + 2, end), cursor)}</strong>);
                cursor = end + 2;
                continue;
            }
        }

        if (text.startsWith('__', cursor)) {
            const end = findDelimiter(text, cursor + 2, '__');
            if (end !== -1 && end > cursor + 2) {
                const inner = nested(text.slice(cursor + 2, end), cursor);
                push(starIsBold ? <u key={key}>{inner}</u> : <strong key={key}>{inner}</strong>);
                cursor = end + 2;
                continue;
            }
        }

        if (text.startsWith('~~', cursor)) {
            const end = findDelimiter(text, cursor + 2, '~~');
            if (end !== -1 && end > cursor + 2) {
                push(<del key={key}>{nested(text.slice(cursor + 2, end), cursor)}</del>);
                cursor = end + 2;
                continue;
            }
        }

        if (text.startsWith('||', cursor)) {
            const end = findDelimiter(text, cursor + 2, '||');
            if (end !== -1 && end > cursor + 2) {
                push(
                    <span key={key} className={'spoiler'}>
                        {nested(text.slice(cursor + 2, end), cursor)}
                    </span>
                );
                cursor = end + 2;
                continue;
            }
        }

        if (char === '*' || char === '_' || char === '~') {
            const before = cursor === 0 ? ' ' : text[cursor - 1];
            const after = text[cursor + 1] || '';
            if (/[\s([{>"'“‘]/.test(before) && !/\s/.test(after)) {
                const end = findDelimiter(text, cursor + 1, char);
                const next = end === -1 ? '' : text[end + 1] || ' ';
                if (
                    end !== -1 &&
                    end > cursor + 1 &&
                    !/\s/.test(text[end - 1]) &&
                    (end + 1 === text.length || /[\s.,!?;:)\]}»"'”’]/.test(next))
                ) {
                    const inner = nested(text.slice(cursor + 1, end), cursor);
                    if (char === '~') {
                        push(<del key={key}>{inner}</del>);
                    } else if (char === '*') {
                        push(React.createElement(starIsBold ? 'strong' : 'em', { key }, inner));
                    } else {
                        push(<em key={key}>{inner}</em>);
                    }
                    cursor = end + 1;
                    continue;
                }
            }
        }

        if (
            (char === 'h' || char === 'H') &&
            /^https?:\/\//i.test(text.slice(cursor)) &&
            (cursor === 0 || /[\s([{>"'“‘]/.test(text[cursor - 1]))
        ) {
            const match = /^https?:\/\/[^\s<>"']+/i.exec(text.slice(cursor));
            if (match) {
                let href = match[0];
                let trailing = '';
                while (href.length > 0 && /[.,;:!?)\]]/.test(href[href.length - 1])) {
                    trailing = href[href.length - 1] + trailing;
                    href = href.slice(0, -1);
                }
                if (href.length > 8) {
                    push(
                        <a key={key} href={href} target={'_blank'} rel={'noopener noreferrer'}>
                            {href}
                        </a>
                    );
                    cursor += href.length;
                    if (trailing) plain += trailing;
                    continue;
                }
            }
        }

        plain += char;
        cursor += 1;
    }

    flush();
    return output;
}

const isTableSeparator = (line: string) => /^\s*\|?\s*:?-{3,}:?\s*(?:\|\s*:?-{3,}:?\s*)*\|?\s*$/.test(line);

const splitTableRow = (line: string) =>
    line
        .trim()
        .replace(/^\|/, '')
        .replace(/\|$/, '')
        .split('|')
        .map((cell) => cell.trim());

const listMatch = (line: string) => /^(\s*)([-*+]|\d+[.)])\s+(.*)$/.exec(line);

const isBlockStart = (lines: string[], index: number) => {
    const line = lines[index];
    const trimmed = line.trim();
    if (!trimmed) return true;
    if (/^(`{3,}|~{3,})/.test(trimmed)) return true;
    if (/^#{1,6}\s+/.test(trimmed)) return true;
    if (/^>\s?/.test(trimmed)) return true;
    if (/^(?:\*{3,}|-{3,}|_{3,})$/.test(trimmed)) return true;
    if (listMatch(line)) return true;
    if (line.includes('|') && index + 1 < lines.length && isTableSeparator(lines[index + 1])) return true;

    return false;
};

function parseBlocks(source: string): React.ReactNode[] {
    const lines = source.replace(/\r\n?/g, '\n').split('\n');
    const blocks: React.ReactNode[] = [];
    let cursor = 0;

    while (cursor < lines.length) {
        const line = lines[cursor];
        const key = `block-${cursor}`;

        if (!line.trim()) {
            cursor += 1;
            continue;
        }

        const fence = /^\s*(`{3,}|~{3,})(.*)$/.exec(line);
        if (fence) {
            const marker = fence[1][0];
            const length = fence[1].length;
            const close = new RegExp('^\\s*' + marker + '{' + length + ',}\\s*$');
            const code: string[] = [];
            let end = cursor + 1;
            while (end < lines.length && !close.test(lines[end])) {
                code.push(lines[end]);
                end += 1;
            }
            blocks.push(
                <pre key={key}>
                    <code>{code.join('\n')}</code>
                </pre>
            );
            cursor = end < lines.length ? end + 1 : end;
            continue;
        }

        const heading = /^\s{0,3}(#{1,6})\s+(.*?)\s*#*\s*$/.exec(line);
        if (heading) {
            const tag = `h${heading[1].length}` as 'h1' | 'h2' | 'h3' | 'h4' | 'h5' | 'h6';
            blocks.push(React.createElement(tag, { key }, parseInline(heading[2], key)));
            cursor += 1;
            continue;
        }

        if (/^\s{0,3}(?:\*{3,}|-{3,}|_{3,})\s*$/.test(line)) {
            blocks.push(<hr key={key} />);
            cursor += 1;
            continue;
        }

        if (/^\s{0,3}>\s?/.test(line)) {
            const quote: string[] = [];
            let end = cursor;
            while (end < lines.length) {
                const match = /^\s{0,3}>\s?(.*)$/.exec(lines[end]);
                if (!match) break;
                quote.push(match[1]);
                end += 1;
            }
            blocks.push(<blockquote key={key}>{parseBlocks(quote.join('\n'))}</blockquote>);
            cursor = end;
            continue;
        }

        const firstItem = listMatch(line);
        if (firstItem) {
            const ordered = /^\d/.test(firstItem[2]);
            const baseIndent = firstItem[1].length;
            const start = ordered ? parseInt(firstItem[2], 10) : undefined;
            const items: string[][] = [];
            let end = cursor;
            while (end < lines.length) {
                const match = listMatch(lines[end]);
                if (!match) break;
                const indent = match[1].length;
                const itemOrdered = /^\d/.test(match[2]);
                if (itemOrdered !== ordered || indent < baseIndent) break;
                if (indent > baseIndent) {
                    if (!items.length) break;
                    items[items.length - 1].push(lines[end].slice(baseIndent));
                } else {
                    items.push([match[3]]);
                }
                end += 1;
            }
            const list = items.map((item, index) => <li key={`${key}-${index}`}>{parseBlocks(item.join('\n'))}</li>);
            blocks.push(
                ordered ? (
                    <ol key={key} start={start}>
                        {list}
                    </ol>
                ) : (
                    <ul key={key}>{list}</ul>
                )
            );
            cursor = end;
            continue;
        }

        if (line.includes('|') && cursor + 1 < lines.length && isTableSeparator(lines[cursor + 1])) {
            const header = splitTableRow(line);
            const rows: string[][] = [];
            let end = cursor + 2;
            while (end < lines.length && lines[end].includes('|') && lines[end].trim()) {
                rows.push(splitTableRow(lines[end]));
                end += 1;
            }
            blocks.push(
                <div key={key} className={'md-table'}>
                    <table>
                        <thead>
                            <tr>
                                {header.map((cell, index) => (
                                    <th key={`${key}-h-${index}`}>{parseInline(cell, `${key}-h-${index}`)}</th>
                                ))}
                            </tr>
                        </thead>
                        <tbody>
                            {rows.map((row, rowIndex) => (
                                <tr key={`${key}-r-${rowIndex}`}>
                                    {header.map((_, cellIndex) => (
                                        <td key={`${key}-r-${rowIndex}-${cellIndex}`}>
                                            {parseInline(row[cellIndex] || '', `${key}-r-${rowIndex}-${cellIndex}`)}
                                        </td>
                                    ))}
                                </tr>
                            ))}
                        </tbody>
                    </table>
                </div>
            );
            cursor = end;
            continue;
        }

        const paragraph: string[] = [];
        let end = cursor;
        while (end < lines.length && lines[end].trim() && (end === cursor || !isBlockStart(lines, end))) {
            paragraph.push(lines[end]);
            end += 1;
        }
        if (end === cursor) {
            paragraph.push(line);
            end += 1;
        }
        blocks.push(
            <p key={key}>
                {paragraph.map((value, index) => (
                    <React.Fragment key={`${key}-${index}`}>
                        {index > 0 && <br />}
                        {parseInline(value, `${key}-${index}`)}
                    </React.Fragment>
                ))}
            </p>
        );
        cursor = end;
    }

    return blocks;
}

const renderText = (text: string) => parseBlocks(text);

const AssistantMessage = React.memo(({ item }: { item: ChatItem }) => {
    const [thinkingOpen, setThinkingOpen] = useState(false);
    const [activityOpen, setActivityOpen] = useState(false);
    const [selectedTool, setSelectedTool] = useState('');
    const tools = item.tools || [];
    const running = tools.filter((tool) => tool.status === 'running').length;
    const failed = tools.filter((tool) => tool.status === 'error').length;
    const selected = tools.find((tool) => tool.call_id === selectedTool);

    return (
        <Row kind={'assistant'}>
            <AssistantCard>
                {item.thinking && (
                    <ThinkingBox>
                        <ThinkingHead
                            type={'button'}
                            onClick={() => setThinkingOpen((prev) => !prev)}
                            aria-expanded={thinkingOpen}
                        >
                            <FontAwesomeIcon icon={faBrain} />
                            <span>Thinking{item.step ? ` · step ${item.step}` : ''}</span>
                            <span>{thinkingOpen ? '▾' : '▸'}</span>
                        </ThinkingHead>
                        {thinkingOpen && <ThinkingBody>{item.thinking}</ThinkingBody>}
                    </ThinkingBox>
                )}
                {item.text && <BubbleText kind={'assistant'}>{renderText(item.text)}</BubbleText>}
                {tools.length > 0 && (
                    <Activity>
                        <ActivityHead
                            type={'button'}
                            onClick={() => setActivityOpen((prev) => !prev)}
                            aria-expanded={activityOpen}
                        >
                            <FontAwesomeIcon icon={faBolt} />
                            <span>
                                {tools.length} tool call{tools.length === 1 ? '' : 's'}
                                {running ? ' · working' : failed ? ` · ${failed} failed` : ' · done'}
                            </span>
                            <ActivitySummary>{summarizeTools(tools)}</ActivitySummary>
                            <span>{activityOpen ? '▾' : '▸'}</span>
                        </ActivityHead>
                        {activityOpen && (
                            <>
                                <ToolRow>
                                    {tools.map((tool) => (
                                        <Chip
                                            key={tool.call_id}
                                            type={'button'}
                                            status={tool.status}
                                            title={tool.preview || tool.name}
                                            onClick={() =>
                                                setSelectedTool((prev) => (prev === tool.call_id ? '' : tool.call_id))
                                            }
                                        >
                                            {tool.status === 'running' ? '…' : tool.status === 'error' ? '!' : '✓'}{' '}
                                            {tool.name}
                                        </Chip>
                                    ))}
                                </ToolRow>
                                {selected && (
                                    <ToolOutput>
                                        {selected.arguments ? `arguments:\n${selected.arguments}\n\n` : ''}
                                        {selected.preview || 'running…'}
                                    </ToolOutput>
                                )}
                            </>
                        )}
                    </Activity>
                )}
            </AssistantCard>
        </Row>
    );
});

const QuestionCard = React.memo(
    ({
        request,
        onSubmit,
    }: {
        request: QuestionRequest;
        onSubmit: (answers: Array<{ header: string; question: string; type: string; answer: string | string[] }>) => Promise<boolean>;
    }) => {
        const [answers, setAnswers] = useState<Record<number, string | string[]>>({});
        const [others, setOthers] = useState<Record<number, string>>({});
        const [busy, setBusy] = useState(false);
        const [error, setError] = useState('');

        const effective = (index: number) => {
            const other = (others[index] || '').trim();
            if (other) return other;

            return answers[index];
        };

        const missing = request.questions.map((question, index) => {
            if (question.required === false) return false;
            const value = effective(index);
            if (Array.isArray(value)) return value.length === 0;

            return !String(value ?? '').trim();
        });
        const ready = !missing.some(Boolean);

        const setValue = (index: number, value: string | string[]) =>
            setAnswers((prev) => ({ ...prev, [index]: value }));

        const toggle = (index: number, value: string) => {
            const current = answers[index];
            const list = Array.isArray(current) ? [...current] : [];
            const at = list.indexOf(value);
            if (at >= 0) list.splice(at, 1);
            else list.push(value);
            setValue(index, list);
        };

        const submit = async () => {
            if (!ready || busy) return;
            setBusy(true);
            setError('');
            const payload = request.questions.map((question, index) => {
                const type =
                    question.type === 'multi_select' || question.type === 'text' || question.type === 'confirm'
                        ? question.type
                        : question.options?.length
                        ? 'select'
                        : 'text';

                return {
                    header: question.header || '',
                    question: question.question,
                    type,
                    answer: effective(index),
                };
            });
            const ok = await onSubmit(payload);
            if (!ok) {
                setBusy(false);
                setError('Could not send the answer. Retry in a moment.');
            }
        };

        return (
            <div
                style={{
                    margin: '10px 0 4px',
                    border: '1px solid rgba(148,163,184,0.35)',
                    borderRadius: 12,
                    background: 'rgba(15,23,42,0.55)',
                    padding: 12,
                    display: 'grid',
                    gap: 10,
                }}
            >
                {request.questions.map((question, index) => {
                    const type =
                        question.type === 'multi_select' || question.type === 'text' || question.type === 'confirm'
                            ? question.type
                            : question.options?.length
                            ? 'select'
                            : 'text';
                    const options =
                        type === 'confirm' && (!question.options || question.options.length === 0)
                            ? [
                                  { label: 'Yes', description: 'Confirm and continue' },
                                  { label: 'No', description: 'Cancel' },
                              ]
                            : question.options || [];
                    const value = answers[index];
                    const other = others[index] || '';

                    return (
                        <div key={`${request.call_id}-${index}`} style={{ display: 'grid', gap: 6 }}>
                            {question.header && (
                                <div style={{ fontSize: 11, letterSpacing: 0.4, color: '#7dd3fc', fontWeight: 700 }}>
                                    {question.header}
                                </div>
                            )}
                            <div style={{ fontSize: 13, color: '#e8e2d6', lineHeight: 1.45 }}>
                                {question.question}
                                {question.required !== false && <span style={{ color: '#fb7185' }}> *</span>}
                            </div>
                            {(type === 'select' || type === 'multi_select' || type === 'confirm') && (
                                <div style={{ display: 'grid', gap: 6 }}>
                                    {options.map((option) => {
                                        const optionValue = option.value || option.label;
                                        const checked =
                                            type === 'multi_select'
                                                ? Array.isArray(value) && value.includes(optionValue)
                                                : value === optionValue;

                                        return (
                                            <label
                                                key={optionValue}
                                                style={{
                                                    display: 'flex',
                                                    gap: 8,
                                                    alignItems: 'flex-start',
                                                    padding: '8px 10px',
                                                    borderRadius: 9,
                                                    border: checked
                                                        ? '1px solid rgba(56,189,248,0.75)'
                                                        : '1px solid rgba(148,163,184,0.25)',
                                                    background: checked
                                                        ? 'rgba(14,116,144,0.22)'
                                                        : 'rgba(2,6,23,0.35)',
                                                    cursor: 'pointer',
                                                }}
                                            >
                                                <input
                                                    type={type === 'multi_select' ? 'checkbox' : 'radio'}
                                                    name={`${request.call_id}-${index}`}
                                                    checked={checked}
                                                    onChange={() =>
                                                        type === 'multi_select'
                                                            ? toggle(index, optionValue)
                                                            : setValue(index, optionValue)
                                                    }
                                                    style={{ marginTop: 3 }}
                                                />
                                                <span style={{ display: 'grid', gap: 2 }}>
                                                    <span style={{ fontSize: 12.5, color: '#f1f5f9', fontWeight: 600 }}>
                                                        {option.label}
                                                    </span>
                                                    {option.description && (
                                                        <span style={{ fontSize: 11.5, color: '#94a3b8', lineHeight: 1.4 }}>
                                                            {option.description}
                                                        </span>
                                                    )}
                                                </span>
                                            </label>
                                        );
                                    })}
                                </div>
                            )}
                            {type === 'text' && (
                                <textarea
                                    value={String(value ?? '')}
                                    onChange={(event) => setValue(index, event.target.value)}
                                    placeholder={question.placeholder || 'Type your answer…'}
                                    rows={2}
                                    style={{
                                        width: '100%',
                                        resize: 'vertical',
                                        borderRadius: 9,
                                        border: '1px solid rgba(148,163,184,0.35)',
                                        background: 'rgba(2,6,23,0.55)',
                                        color: '#f1f5f9',
                                        padding: '9px 10px',
                                        fontSize: 12.5,
                                        fontFamily: 'inherit',
                                        boxSizing: 'border-box',
                                    }}
                                />
                            )}
                            {(type === 'select' || type === 'multi_select') && question.allow_other !== false && (
                                <input
                                    value={other}
                                    onChange={(event) => setOthers((prev) => ({ ...prev, [index]: event.target.value }))}
                                    placeholder={'Other…'}
                                    style={{
                                        width: '100%',
                                        borderRadius: 9,
                                        border: '1px solid rgba(148,163,184,0.25)',
                                        background: 'rgba(2,6,23,0.35)',
                                        color: '#f1f5f9',
                                        padding: '8px 10px',
                                        fontSize: 12,
                                        boxSizing: 'border-box',
                                    }}
                                />
                            )}
                            {missing[index] && (type === 'text' || (type === 'select' && options.length === 0)) && (
                                <div style={{ fontSize: 11, color: '#fda4af' }}>Required</div>
                            )}
                        </div>
                    );
                })}
                <div style={{ display: 'flex', gap: 8, alignItems: 'center' }}>
                    <button
                        type={'button'}
                        onClick={() => void submit()}
                        disabled={!ready || busy}
                        style={{
                            border: 0,
                            borderRadius: 9,
                            padding: '8px 14px',
                            background: ready && !busy ? '#0891b2' : 'rgba(148,163,184,0.25)',
                            color: ready && !busy ? '#ecfeff' : '#94a3b8',
                            fontWeight: 700,
                            cursor: ready && !busy ? 'pointer' : 'not-allowed',
                        }}
                    >
                        {busy ? 'Sending…' : 'Submit answer'}
                    </button>
                    {error && <span style={{ fontSize: 11.5, color: '#fda4af' }}>{error}</span>}
                </div>
            </div>
        );
    }
);

const Message = React.memo(({ item }: { item: ChatItem }) => {
    if (item.kind === 'assistant') {
        return <AssistantMessage item={item} />;
    }

    return (
        <Row kind={item.kind}>
            <BubbleText kind={item.kind}>{renderText(item.text)}</BubbleText>
        </Row>
    );
});

const AiChatDock = () => {
    const [open, setOpen] = useState(false);
    const [tab, setTab] = useState<DockTab>('chat');
    const [config, setConfig] = useState<AiConfig | null>(null);
    const [loadError, setLoadError] = useState('');
    const [items, setItems] = useState<ChatItem[]>([]);
    const [input, setInput] = useState('');
    const [pending, setPending] = useState('');
    const [questionRequest, setQuestionRequest] = useState<QuestionRequest | null>(null);
    const [streaming, setStreaming] = useState(false);
    const [step, setStep] = useState(0);
    const [sessionId, setSessionId] = useState<string | null>(null);
    const [sessions, setSessions] = useState<AiSessionMeta[]>([]);
    const [sessionBytes, setSessionBytes] = useState(0);
    const [memory, setMemory] = useState('');
    const [memorySaved, setMemorySaved] = useState('');
    const [memoryBusy, setMemoryBusy] = useState(false);
    const [profile, setProfile] = useState<AiProfile>({ name: 'HexAI', instructions: '' });
    const [profileSaved, setProfileSaved] = useState<AiProfile>({ name: 'HexAI', instructions: '' });
    const [profileBusy, setProfileBusy] = useState(false);
    const [skills, setSkills] = useState<AiSkill[]>([]);
    const [skillId, setSkillId] = useState('');
    const [skillName, setSkillName] = useState('');
    const [skillDescription, setSkillDescription] = useState('');
    const [skillContent, setSkillContent] = useState('');
    const [skillEnabled, setSkillEnabled] = useState(true);
    const [skillBusy, setSkillBusy] = useState(false);
    const [isMobile, setIsMobile] = useState(() => typeof window !== 'undefined' && window.innerWidth <= 700);
    const [panelPos, setPanelPos] = useState<Position | null>(null);
    const [panelSize, setPanelSize] = useState<Size>({ w: 420, h: 620 });
    const [bubblePos, setBubblePos] = useState<Position>(defaultBubblePos);
    const [editorPath, setEditorPath] = useState<string | null>(() =>
        typeof window !== 'undefined' && typeof window.__HEX_AI_EDITOR__?.filename === 'string'
            ? window.__HEX_AI_EDITOR__.filename
            : null
    );

    const abortRef = useRef<AbortController | null>(null);
    const dragRef = useRef<{ dx: number; dy: number } | null>(null);
    const bubbleDragRef = useRef<{ sx: number; sy: number; x: number; y: number; moved: boolean } | null>(null);
    const bubbleMovedRef = useRef(false);
    const resizeRef = useRef<{ sx: number; sy: number; w: number; h: number } | null>(null);
    const scrollRef = useRef<HTMLDivElement | null>(null);
    const inputRef = useRef<HTMLTextAreaElement | null>(null);
    const canceledRef = useRef(false);
    const turnRef = useRef(0);
    const sessionIdRef = useRef<string | null>(null);
    const runSeqRef = useRef(-1);
    const answeredQuestionsRef = useRef<Set<string>>(new Set());

    const maxSteps = config?.maxSteps || 150;

    useEffect(() => {
        const syncEditor = () => {
            const filename = window.__HEX_AI_EDITOR__?.filename;
            setEditorPath(typeof filename === 'string' && filename ? filename : null);
        };
        const onEditor = (event: Event) => {
            const detail = (event as CustomEvent<{ open?: boolean; path?: string }>).detail;
            if (detail?.open && typeof detail.path === 'string') setEditorPath(detail.path);
            else syncEditor();
        };
        window.addEventListener('danex:editor', onEditor);
        syncEditor();
        return () => window.removeEventListener('danex:editor', onEditor);
    }, []);

    const scrollToEnd = useCallback(() => {
        const node = scrollRef.current;
        if (!node) return;
        node.scrollTop = node.scrollHeight;
    }, []);

    const applySession = useCallback((session: AiSession) => {
        const next: ChatItem[] = [];
        const loadedTools = new Map<string, ToolChip>();
        const pendingQuestions: Array<{ call_id: string; arguments: unknown }> = [];
        let current: ChatItem | null = null;
        const ensureAssistant = () => {
            if (!current) {
                current = { id: uid(), kind: 'assistant', text: '' };
                next.push(current);
            }

            return current;
        };

        if (session.summary) {
            next.push({ id: uid(), kind: 'note', text: 'Earlier context was compacted into a summary.' });
        }
        (session.messages || []).forEach((message) => {
            if (message.role === 'user' && message.content) {
                current = null;
                next.push({ id: uid(), kind: 'user', text: String(message.content) });
            } else if (message.role === 'assistant') {
                const item = ensureAssistant();
                if (message.reasoning && String(message.reasoning).trim()) {
                    const reasoning = String(message.reasoning);
                    item.thinking = item.thinking ? `${item.thinking}\n\n${reasoning}` : reasoning;
                }
                if (message.content && String(message.content).trim()) {
                    const content = String(message.content);
                    item.text = item.text ? `${item.text}\n\n${content}` : content;
                }
                (message.tool_calls || []).forEach((call: AiToolCall) => {
                    const callId = String(call.id || uid());
                    const name = String(call.function?.name || 'tool');
                    const chip: ToolChip = {
                        call_id: callId,
                        name,
                        status: 'running',
                        arguments: safePreview(call.function?.arguments || ''),
                    };
                    item.tools = [...(item.tools || []), chip];
                    loadedTools.set(callId, chip);
                    if (name === 'question') {
                        let parsed: unknown = {};
                        try {
                            parsed = JSON.parse(String(call.function?.arguments || '{}'));
                        } catch {
                            parsed = {};
                        }
                        pendingQuestions.push({ call_id: callId, arguments: parsed });
                    }
                });
            } else if (message.role === 'tool' && message.tool_call_id) {
                const chip = loadedTools.get(String(message.tool_call_id));
                const at = pendingQuestions.findIndex((entry) => entry.call_id === String(message.tool_call_id));
                if (at >= 0) pendingQuestions.splice(at, 1);
                if (chip) {
                    const preview = String(message.content || '');
                    chip.status =
                        preview.trimStart().startsWith('{"error"') || preview.startsWith('sandbox error')
                            ? 'error'
                            : 'ok';
                    chip.preview = preview.slice(0, 4000);
                }
            }
        });
        const pending = pendingQuestions.length ? pendingQuestions[pendingQuestions.length - 1] : null;
        const restoredQuestion = pending ? parseQuestionRequest(pending.call_id, pending.arguments) : null;
        setQuestionRequest(restoredQuestion);
        setItems(next);
        setSessionId(session.id);
        sessionIdRef.current = session.id;
        setStep(session.steps || 0);
        localStorage.setItem(SESSION_KEY, session.id);
    }, []);

    const refreshSessions = useCallback(async () => {
        try {
            const data = await listAiSessions();
            setSessions(data.sessions || []);
            setSessionBytes(data.bytes || 0);
        } catch {
            setSessions([]);
        }
    }, []);

    const updateAssistant = useCallback((updater: (item: ChatItem) => ChatItem) => {
        setItems((prev) => {
            const next = [...prev];
            let index = -1;
            for (let cursor = next.length - 1; cursor >= 0; cursor -= 1) {
                if (next[cursor].kind === 'assistant') {
                    index = cursor;
                    break;
                }
                if (next[cursor].kind === 'user' || next[cursor].kind === 'note' || next[cursor].kind === 'error') {
                    break;
                }
            }
            if (index === -1) {
                next.push(updater({ id: uid(), kind: 'assistant', text: '' }));
            } else {
                next[index] = updater(next[index]);
            }

            return next;
        });
    }, []);

    const upsertTool = useCallback(
        (chip: ToolChip) => {
            updateAssistant((item) => {
                const nextTools = [...(item.tools || [])];
                const index = nextTools.findIndex((entry) => entry.call_id === chip.call_id);
                if (index === -1) {
                    nextTools.push(chip);
                } else {
                    nextTools[index] = { ...nextTools[index], ...chip };
                }

                return { ...item, tools: nextTools.slice(-200) };
            });
        },
        [updateAssistant]
    );

    const openQuestion = useCallback((event: AiEvent) => {
        const request = parseQuestionRequest(String(event.call_id || ''), event.arguments);
        if (!request || answeredQuestionsRef.current.has(request.call_id)) return;
        setQuestionRequest(request);
    }, []);

    const submitQuestion = useCallback(
        async (
            request: QuestionRequest,
            answers: Array<{ header: string; question: string; type: string; answer: string | string[] }>
        ) => {
            const result: Record<string, unknown> = {
                answers,
                submitted_at: new Date().toISOString(),
            };
            if (answers.length === 1) result.answer = answers[0].answer;

            const send = () => sendAiToolResult(request.call_id, result);
            try {
                await send();
            } catch {
                try {
                    await new Promise((resolve) => window.setTimeout(resolve, 700));
                    await send();
                } catch {
                    return false;
                }
            }
            answeredQuestionsRef.current.add(request.call_id);
            setQuestionRequest(null);
            upsertTool({
                call_id: request.call_id,
                name: 'question',
                status: 'ok',
                preview: safePreview(result),
            });

            return true;
        },
        [upsertTool]
    );

    const runClientTool = useCallback(
        async (event: AiEvent) => {
            if (String(event.name) === 'question') {
                openQuestion(event);

                return;
            }
            let result: unknown;
            try {
                result = await executeClientTool(
                    String(event.name),
                    (event.arguments || {}) as Record<string, unknown>
                );
            } catch (error) {
                result = { error: (error as Error).message || String(error) };
            }
            const failed =
                typeof result === 'object' &&
                result !== null &&
                ('error' in result || (result as { clicked?: boolean }).clicked === false);
            upsertTool({
                call_id: String(event.call_id),
                name: String(event.name),
                status: failed ? 'error' : 'ok',
                preview: safePreview(result),
            });
            try {
                await sendAiToolResult(String(event.call_id), result);
            } catch {
                window.setTimeout(() => {
                    void sendAiToolResult(String(event.call_id), result).catch(() => undefined);
                }, 700);
            }
        },
        [openQuestion, upsertTool]
    );

    const applyStreamEvent = useCallback(
        (event: AiEvent, turn: number) => {
            if (turnRef.current !== turn) return;
            if (typeof event.seq === 'number') {
                runSeqRef.current = event.seq;
                const active = sessionIdRef.current;
                if (active) localStorage.setItem(`hexai:seq:${active}`, String(event.seq));
            }
            switch (event.type) {
                case 'meta':
                    if (event.session_id) {
                        const id = String(event.session_id);
                        sessionIdRef.current = id;
                        setSessionId(id);
                        localStorage.setItem(SESSION_KEY, id);
                    }
                    break;
                case 'step':
                    setStep(Number(event.step) || 0);
                    break;
                case 'assistant': {
                    const content = String(event.content || '').trim();
                    if (content) {
                        updateAssistant((item) => ({
                            ...item,
                            text: item.text ? `${item.text}\n\n${content}` : content,
                            step: Number(event.step) || item.step || 0,
                        }));
                    }
                    break;
                }
                case 'thinking': {
                    const content = String(event.content || '').trim();
                    if (content) {
                        updateAssistant((item) => ({
                            ...item,
                            thinking: item.thinking ? `${item.thinking}\n\n${content}` : content,
                            step: Number(event.step) || item.step || 0,
                        }));
                    }
                    break;
                }
                case 'tool':
                    upsertTool({
                        call_id: String(event.call_id),
                        name: String(event.name),
                        status: 'running',
                        arguments: safePreview(event.arguments || ''),
                    });
                    break;
                case 'tool_call':
                    void runClientTool(event);
                    break;
                case 'tool_result':
                    upsertTool({
                        call_id: String(event.call_id),
                        name: String(event.name),
                        status: String(event.preview || '').startsWith('{"error"') ? 'error' : 'ok',
                        preview: String(event.preview || ''),
                    });
                    break;
                case 'compacting':
                    setItems((prev) => [...prev, { id: uid(), kind: 'note', text: 'Compacting older context…' }]);
                    break;
                case 'compacted':
                    setItems((prev) => [
                        ...prev,
                        {
                            id: uid(),
                            kind: 'note',
                            text: `Context compacted (${Number(event.compactions) || 1} total).`,
                        },
                    ]);
                    break;
                case 'error':
                    setItems((prev) => [
                        ...prev,
                        { id: uid(), kind: 'error', text: String(event.message || 'Unknown error') },
                    ]);
                    break;
                case 'done':
                    setStep(Number(event.steps) || 0);
                    break;
            }
        },
        [runClientTool, upsertTool, updateAssistant]
    );

    const send = useCallback(
        async (raw: string) => {
            const text = raw.trim();
            if (!text || !config?.enabled) return;

            if (text.startsWith('/')) {
                const command = text.split(/\s+/)[0].toLowerCase();
                if (command === '/help') {
                    setInput('');
                    setItems((prev) => [
                        ...prev,
                        {
                            id: uid(),
                            kind: 'assistant',
                            text: [
                                'Commands:',
                                '/help — this list',
                                '/status — session, model, steps and context usage',
                                '/questions — show the pending form in this tab',
                                '',
                                'New chat, stop, sessions, memory and agent settings already have panel buttons, so no duplicate commands.',
                            ].join('\n'),
                        },
                    ]);
                    return;
                }
                if (command === '/status') {
                    setInput('');
                    setItems((prev) => [
                        ...prev,
                        {
                            id: uid(),
                            kind: 'assistant',
                            text: [
                                `session: ${sessionId || 'none'}`,
                                `model: ${config.model || 'unknown'}`,
                                `steps: ${step}/${config.maxSteps}`,
                                `session bytes: ${sessionBytes}`,
                                `pending question: ${questionRequest ? `${questionRequest.questions.length} in this tab` : 'none'}`,
                                `gateway: ${config.gateway || 'offline'}`,
                            ].join('\n'),
                        },
                    ]);
                    return;
                }
                if (command === '/questions') {
                    setInput('');
                    setItems((prev) => [
                        ...prev,
                        {
                            id: uid(),
                            kind: questionRequest ? 'note' : 'error',
                            text: questionRequest
                                ? 'The pending question form is shown below.'
                                : 'No pending question in this tab. Reload the session if it was answered elsewhere.',
                        },
                    ]);
                    return;
                }
                setInput('');
                setItems((prev) => [
                    ...prev,
                    { id: uid(), kind: 'error', text: `Unknown command ${command}. Try /help.` },
                ]);
                return;
            }

            if (streaming) return;

            const turn = turnRef.current + 1;
            turnRef.current = turn;
            runSeqRef.current = -1;
            setInput('');
            setItems((prev) => [...prev, { id: uid(), kind: 'user', text }]);
            setStreaming(true);
            setStep(0);
            canceledRef.current = false;

            const controller = new AbortController();
            abortRef.current = controller;
            const match = window.location.pathname.match(/^\/server\/([^/]+)/);
            const context = {
                path: window.location.pathname + window.location.search,
                title: document.title,
                server: match?.[1],
                selection: window.getSelection()?.toString().slice(0, 4000) || '',
            };

            try {
                await streamAiChat(
                    { session_id: sessionId, message: text, context },
                    (event: AiEvent) => applyStreamEvent(event, turn),
                    controller.signal
                );
            } catch (error) {
                if ((error as Error).name !== 'AbortError' && turnRef.current === turn) {
                    setItems((prev) => [
                        ...prev,
                        { id: uid(), kind: 'error', text: (error as Error).message || String(error) },
                    ]);
                }
            } finally {
                if (turnRef.current === turn) {
                    setStreaming(false);
                    abortRef.current = null;
                    void refreshSessions();
                }
            }
        },
        [applyStreamEvent, config, questionRequest, refreshSessions, sessionBytes, sessionId, step, streaming]
    );

    const runReview = useCallback(
        (mode: EditorReviewMode) => {
            if (!config?.enabled || streaming) return;
            try {
                const prompt = editorReviewPrompt(mode, readEditorSnapshot());
                setTab('chat');
                setOpen(true);
                void send(prompt.message);
            } catch (error) {
                setTab('chat');
                setOpen(true);
                setItems((prev) => [
                    ...prev,
                    { id: uid(), kind: 'error', text: error instanceof Error ? error.message : String(error) },
                ]);
            }
        },
        [config?.enabled, send, streaming]
    );

    const resumeSession = useCallback(
        async (id: string, after: number) => {
            const turn = turnRef.current + 1;
            turnRef.current = turn;
            runSeqRef.current = after - 1;
            setStreaming(true);
            canceledRef.current = false;
            const controller = new AbortController();
            abortRef.current = controller;

            try {
                await resumeAiChat(id, after, (event: AiEvent) => applyStreamEvent(event, turn), controller.signal);
            } catch (error) {
                if ((error as Error).name !== 'AbortError' && turnRef.current === turn) {
                    setItems((prev) => [
                        ...prev,
                        { id: uid(), kind: 'error', text: (error as Error).message || String(error) },
                    ]);
                }
            } finally {
                if (turnRef.current === turn) {
                    setStreaming(false);
                    abortRef.current = null;
                    void refreshSessions();
                }
            }
        },
        [applyStreamEvent, refreshSessions]
    );

    const stop = useCallback(() => {
        canceledRef.current = true;
        const active = sessionIdRef.current;
        if (active) void cancelAiRun(active).catch(() => undefined);
        abortRef.current?.abort();
        setStreaming(false);
        setQuestionRequest(null);
    }, []);

    const newChat = useCallback(async () => {
        turnRef.current += 1;
        if (streaming) stop();
        try {
            const session = await createAiSession();
            applySession(session);
            setTab('chat');
            setItems([]);
            setStep(0);
            setQuestionRequest(null);
            void refreshSessions();
            inputRef.current?.focus();
        } catch (error) {
            setItems((prev) => [
                ...prev,
                { id: uid(), kind: 'error', text: (error as Error).message || 'Could not create a session.' },
            ]);
        }
    }, [applySession, refreshSessions, stop, streaming]);

    const openSession = useCallback(
        async (id: string) => {
            if (streaming && sessionIdRef.current === id) {
                setTab('chat');
                setOpen(true);
                return;
            }
            turnRef.current += 1;
            if (streaming) stop();
            try {
                const session = await getAiSession(id);
                applySession(session);
                setQuestionRequest(null);
                setTab('chat');
                setOpen(true);
                if (session.running) {
                    void resumeSession(session.id, (session.run_seq ?? -1) + 1);
                }
            } catch (error) {
                setItems((prev) => [
                    ...prev,
                    { id: uid(), kind: 'error', text: (error as Error).message || 'Could not load that session.' },
                ]);
            }
        },
        [applySession, resumeSession, stop, streaming]
    );

    const removeSession = useCallback(
        async (id: string) => {
            try {
                await deleteAiSession(id);
                if (sessionId === id) {
                    turnRef.current += 1;
                    localStorage.removeItem(SESSION_KEY);
                    setSessionId(null);
                    setItems([]);
                    setStep(0);
                    setQuestionRequest(null);
                }
                void refreshSessions();
            } catch {
                void refreshSessions();
            }
        },
        [refreshSessions, sessionId]
    );

    useEffect(() => {
        let cancelled = false;
        (async () => {
            try {
                const cfg = await getAiConfig();
                if (cancelled) return;
                setConfig(cfg);
                let available: AiSessionMeta[] = [];
                try {
                    const data = await listAiSessions();
                    available = data.sessions || [];
                    if (!cancelled) {
                        setSessions(available);
                        setSessionBytes(data.bytes || 0);
                    }
                } catch {
                    available = [];
                }
                const saved = localStorage.getItem(SESSION_KEY);
                if (saved) {
                    if (!available.some((entry) => entry.id === saved)) {
                        localStorage.removeItem(SESSION_KEY);
                    } else {
                        try {
                            const session = await getAiSession(saved);
                            if (!cancelled) {
                                applySession(session);
                                if (session.running) {
                                    void resumeSession(session.id, (session.run_seq ?? -1) + 1);
                                }
                            }
                        } catch {
                            localStorage.removeItem(SESSION_KEY);
                        }
                    }
                }
                if (!cancelled) void refreshSessions();
            } catch (error) {
                if (!cancelled) {
                    setLoadError((error as Error).message || 'AI gateway is unavailable.');
                    setConfig({
                        enabled: false,
                        maxSteps: 150,
                        sessionMaxBytes: 0,
                        model: '',
                        gateway: '',
                        capabilities: {},
                    });
                }
            }
        })();

        return () => {
            cancelled = true;
            abortRef.current?.abort();
        };
    }, [applySession, refreshSessions, resumeSession]);

    useEffect(() => {
        const onResize = () => {
            setIsMobile(window.innerWidth <= 700);
            setPanelPos((prev) => {
                if (!prev) return prev;

                return {
                    x: clamp(prev.x, 8, Math.max(8, window.innerWidth - 320)),
                    y: clamp(prev.y, 8, Math.max(8, window.innerHeight - 240)),
                };
            });
            setBubblePos((prev) => {
                if (!bubbleMovedRef.current) {
                    return defaultBubblePos();
                }

                const size = window.innerWidth <= 700 ? 46 : 54;
                return {
                    x: clamp(prev.x, 8, Math.max(8, window.innerWidth - size - 8)),
                    y: clamp(prev.y, 8, Math.max(8, window.innerHeight - size - 8)),
                };
            });
        };
        window.addEventListener('resize', onResize);

        const onOpen = (event: Event) => {
            setOpen(true);
            const detail = (event as CustomEvent<{ prompt?: string }>).detail;
            if (detail?.prompt) setPending(String(detail.prompt));
        };
        const onToggle = () => setOpen((prev) => !prev);
        window.addEventListener('hexai:open', onOpen);
        window.addEventListener('hexai:toggle', onToggle);
        window.__HEX_AI_OPEN__ = (prompt?: string) => {
            setOpen(true);
            if (prompt) setPending(prompt);
        };
        window.__HEX_AI_TOGGLE__ = () => setOpen((prev) => !prev);

        return () => {
            window.removeEventListener('resize', onResize);
            window.removeEventListener('hexai:open', onOpen);
            window.removeEventListener('hexai:toggle', onToggle);
            delete window.__HEX_AI_OPEN__;
            delete window.__HEX_AI_TOGGLE__;
        };
    }, []);

    useEffect(() => {
        if (!open) return;
        if (!panelPos) {
            setPanelPos({
                x: Math.max(8, window.innerWidth - panelSize.w - 22),
                y: Math.max(8, window.innerHeight - panelSize.h - 22),
            });
        }
        inputRef.current?.focus();
    }, [open, panelPos, panelSize.h, panelSize.w]);

    useEffect(() => {
        if (!open || !config?.enabled) return;
        if (tab === 'sessions') void refreshSessions();
        if (tab === 'memory') {
            getAiMemory()
                .then((content) => {
                    setMemory(content);
                    setMemorySaved(content);
                })
                .catch(() => undefined);
        }
        if (tab === 'agent') {
            getAiProfile()
                .then((next) => {
                    setProfile(next);
                    setProfileSaved(next);
                })
                .catch(() => undefined);
            listAiSkills()
                .then((next) => {
                    setSkills(next);
                    const first = next[0];
                    if (first && !skillId) {
                        setSkillId(first.id);
                        setSkillName(first.name);
                        setSkillDescription(first.description);
                        setSkillContent(first.content);
                        setSkillEnabled(first.enabled);
                    }
                })
                .catch(() => undefined);
        }
    }, [tab, open, config?.enabled, refreshSessions]);

    useEffect(() => {
        if (!open || !pending || streaming || !config?.enabled) return;
        const prompt = pending;
        setPending('');
        void send(prompt);
    }, [open, pending, streaming, config?.enabled, send]);

    useEffect(() => {
        if (!streaming) return;
        scrollToEnd();
    }, [items, streaming, scrollToEnd]);

    const saveMemory = useCallback(async () => {
        setMemoryBusy(true);
        try {
            const saved = await saveAiMemory(memory);
            setMemory(saved);
            setMemorySaved(saved);
        } finally {
            setMemoryBusy(false);
        }
    }, [memory]);

    const selectSkill = useCallback((skill: AiSkill) => {
        setSkillId(skill.id);
        setSkillName(skill.name);
        setSkillDescription(skill.description);
        setSkillContent(skill.content);
        setSkillEnabled(skill.enabled);
    }, []);

    const newSkill = useCallback(() => {
        setSkillId('');
        setSkillName('');
        setSkillDescription('');
        setSkillContent('');
        setSkillEnabled(true);
    }, []);

    const saveProfile = useCallback(async () => {
        setProfileBusy(true);
        try {
            const saved = await saveAiProfile(profile.name, profile.instructions);
            setProfile(saved);
            setProfileSaved(saved);
        } finally {
            setProfileBusy(false);
        }
    }, [profile]);

    const saveSkill = useCallback(async () => {
        if (!skillName.trim()) return;
        setSkillBusy(true);
        try {
            const payload = {
                name: skillName.trim(),
                description: skillDescription,
                content: skillContent,
                enabled: skillEnabled,
            };
            if (skillId) {
                const updated = await updateAiSkill(skillId, payload);
                setSkills((prev) => prev.map((skill) => (skill.id === updated.id ? updated : skill)));
                selectSkill(updated);
            } else {
                const created = await createAiSkill(payload);
                setSkills((prev) => [...prev, created]);
                selectSkill(created);
            }
        } finally {
            setSkillBusy(false);
        }
    }, [skillId, skillName, skillDescription, skillContent, skillEnabled, selectSkill]);

    const removeSkill = useCallback(
        async (id: string) => {
            setSkillBusy(true);
            try {
                await deleteAiSkill(id);
                setSkills((prev) => prev.filter((skill) => skill.id !== id));
                if (skillId === id) newSkill();
            } finally {
                setSkillBusy(false);
            }
        },
        [skillId, newSkill]
    );

    const onHeaderPointerDown = (event: React.PointerEvent<HTMLDivElement>) => {
        if (isMobile || !panelPos) return;
        if ((event.target as HTMLElement).closest('button, a, input, textarea, select, [role="button"]')) return;
        (event.currentTarget as HTMLElement).setPointerCapture?.(event.pointerId);
        dragRef.current = { dx: event.clientX - panelPos.x, dy: event.clientY - panelPos.y };
    };

    const onHeaderPointerMove = (event: React.PointerEvent<HTMLDivElement>) => {
        if (!dragRef.current) return;
        setPanelPos({
            x: clamp(event.clientX - dragRef.current.dx, 0, Math.max(0, window.innerWidth - 140)),
            y: clamp(event.clientY - dragRef.current.dy, 0, Math.max(0, window.innerHeight - 46)),
        });
    };

    const onHeaderPointerUp = () => {
        dragRef.current = null;
    };

    const onResizeDown = (event: React.PointerEvent<HTMLDivElement>) => {
        event.stopPropagation();
        (event.currentTarget as HTMLElement).setPointerCapture?.(event.pointerId);
        resizeRef.current = { sx: event.clientX, sy: event.clientY, w: panelSize.w, h: panelSize.h };
    };

    const onResizeMove = (event: React.PointerEvent<HTMLDivElement>) => {
        if (!resizeRef.current) return;
        const limits = resizeRef.current;
        setPanelSize({
            w: clamp(limits.w + event.clientX - limits.sx, PANEL_MIN_W, Math.max(PANEL_MIN_W, window.innerWidth - 16)),
            h: clamp(limits.h + event.clientY - limits.sy, PANEL_MIN_H, Math.max(PANEL_MIN_H, window.innerHeight - 16)),
        });
    };

    const onResizeUp = () => {
        resizeRef.current = null;
    };

    const onBubbleDown = (event: React.PointerEvent<HTMLButtonElement>) => {
        (event.currentTarget as HTMLElement).setPointerCapture?.(event.pointerId);
        bubbleDragRef.current = {
            sx: event.clientX,
            sy: event.clientY,
            x: bubblePos.x,
            y: bubblePos.y,
            moved: false,
        };
    };

    const onBubbleMove = (event: React.PointerEvent<HTMLButtonElement>) => {
        const state = bubbleDragRef.current;
        if (!state) return;
        const dx = event.clientX - state.sx;
        const dy = event.clientY - state.sy;
        if (Math.abs(dx) > 4 || Math.abs(dy) > 4) state.moved = true;
        if (!state.moved) return;
        bubbleMovedRef.current = true;
        const size = window.innerWidth <= 700 ? 46 : 54;
        setBubblePos({
            x: clamp(state.x + dx, 8, Math.max(8, window.innerWidth - size - 8)),
            y: clamp(state.y + dy, 8, Math.max(8, window.innerHeight - size - 8)),
        });
    };

    const onBubbleUp = () => {
        const state = bubbleDragRef.current;
        bubbleDragRef.current = null;
        if (state && !state.moved) setOpen(true);
    };

    const panelStyle: React.CSSProperties = isMobile
        ? { left: 0, top: 0, width: '100%', height: '100%', borderRadius: 0, border: 0 }
        : {
              left: panelPos?.x ?? 0,
              top: panelPos?.y ?? 0,
              width: panelSize.w,
              height: panelSize.h,
          };

    const stepPct = maxSteps > 0 ? (step / maxSteps) * 100 : 0;
    const subtitle = config?.enabled
        ? `${config.model || 'model'} · ${maxSteps} steps`
        : loadError || 'gateway unavailable';
    const charCount = useMemo(() => memory.length, [memory]);
    const profileDirty = profile.name !== profileSaved.name || profile.instructions !== profileSaved.instructions;

    return (
        <>
            {!open && !(isMobile && editorPath) && (
                <Launcher
                    left={bubblePos.x}
                    top={bubblePos.y}
                    live={streaming}
                    type={'button'}
                    aria-label={'Open HexAI assistant'}
                    title={'HexAI assistant'}
                    onPointerDown={onBubbleDown}
                    onPointerMove={onBubbleMove}
                    onPointerUp={onBubbleUp}
                >
                    <FontAwesomeIcon icon={faCommentDots} />
                    {streaming && <LiveDot />}
                </Launcher>
            )}

            {open && (
                <Panel style={panelStyle}>
                    <Head
                        onPointerDown={onHeaderPointerDown}
                        onPointerMove={onHeaderPointerMove}
                        onPointerUp={onHeaderPointerUp}
                    >
                        <Dot live={streaming} />
                        <Title>
                            <Name>HexAI</Name>
                            <Sub>{subtitle}</Sub>
                        </Title>
                        <IconButton type={'button'} title={'Sessions'} onClick={() => setTab('sessions')}>
                            <FontAwesomeIcon icon={faHistory} />
                        </IconButton>
                        <IconButton type={'button'} title={'Memory'} onClick={() => setTab('memory')}>
                            <FontAwesomeIcon icon={faBrain} />
                        </IconButton>
                        <IconButton type={'button'} title={'Agent profile and skills'} onClick={() => setTab('agent')}>
                            <FontAwesomeIcon icon={faBook} />
                        </IconButton>
                        <IconButton type={'button'} title={'New chat'} onClick={() => void newChat()}>
                            <FontAwesomeIcon icon={faPlus} />
                        </IconButton>
                        <IconButton type={'button'} title={'Close'} onClick={() => setOpen(false)}>
                            <FontAwesomeIcon icon={faTimes} />
                        </IconButton>
                    </Head>

                    <Tabs>
                        <Tab type={'button'} active={tab === 'chat'} onClick={() => setTab('chat')}>
                            Chat
                        </Tab>
                        <Tab type={'button'} active={tab === 'sessions'} onClick={() => setTab('sessions')}>
                            Sessions
                        </Tab>
                        <Tab type={'button'} active={tab === 'agent'} onClick={() => setTab('agent')}>
                            Agent
                        </Tab>
                        <Tab type={'button'} active={tab === 'memory'} onClick={() => setTab('memory')}>
                            Memory
                        </Tab>
                    </Tabs>

                    <Body>
                        {tab === 'chat' && (
                            <>
                                <Scroll ref={scrollRef}>
                                    {!config?.enabled && (
                                        <Empty>
                                            <div>
                                                <FontAwesomeIcon icon={faExclamationTriangle} /> {subtitle}
                                            </div>
                                            <div>
                                                Set PTEROPROTECT_AI_SHARED_SECRET and run the ai_gateway stack to enable
                                                the assistant.
                                            </div>
                                        </Empty>
                                    )}
                                    {config?.enabled && items.length === 0 && (
                                        <Empty>
                                            <div>
                                                I can read this panel page, click and type in it, edit files, run the
                                                server console, and work in an isolated shell. Ask for the outcome.
                                            </div>
                                            <Prompt
                                                type={'button'}
                                                onClick={() =>
                                                    void send('Read this page and tell me what I can do here.')
                                                }
                                            >
                                                Read this page
                                            </Prompt>
                                            <Prompt
                                                type={'button'}
                                                onClick={() =>
                                                    void send('Check the open editor and fix any errors you find.')
                                                }
                                            >
                                                Fix the open editor
                                            </Prompt>
                                            <Prompt
                                                type={'button'}
                                                onClick={() =>
                                                    void send(
                                                        'Write a small script in the server files that prints its environment, then show me the path.'
                                                    )
                                                }
                                            >
                                                Vibe-code a file
                                            </Prompt>
                                            <Prompt
                                                type={'button'}
                                                onClick={() =>
                                                    void send(
                                                        'Run a full security audit of this server: check container health, recent logs, and every uploaded or unzipped file for webshells, miners, reverse shells, symlinks, setuid files and suspicious archives. Report severity, exact paths and evidence.'
                                                    )
                                                }
                                            >
                                                Audit this server
                                            </Prompt>
                                        </Empty>
                                    )}
                                    {items.map((item) => (
                                        <Message key={item.id} item={item} />
                                    ))}
                                    {questionRequest && (
                                        <QuestionCard
                                            request={questionRequest}
                                            onSubmit={(answers) => submitQuestion(questionRequest, answers)}
                                        />
                                    )}
                                </Scroll>

                                <Composer>
                                    <StepBar>
                                        <span>
                                            {step}/{maxSteps}
                                        </span>
                                        <Meter>
                                            <MeterFill pct={stepPct} busy={streaming} />
                                        </Meter>
                                        {streaming && (
                                            <span>
                                                <FontAwesomeIcon icon={faBolt} /> live
                                            </span>
                                        )}
                                    </StepBar>
                                    {config?.enabled && editorPath && (
                                        <div
                                            aria-label={'Review the open editor in chat'}
                                            style={{
                                                display: 'flex',
                                                flexWrap: 'wrap',
                                                alignItems: 'center',
                                                gap: 6,
                                                marginBottom: 7,
                                            }}
                                        >
                                            <span
                                                title={`Review ${editorPath} in chat`}
                                                style={{
                                                    flex: '1 1 100%',
                                                    overflow: 'hidden',
                                                    textOverflow: 'ellipsis',
                                                    whiteSpace: 'nowrap',
                                                    color: '#857f75',
                                                    fontSize: 10,
                                                }}
                                            >
                                                Review {editorPath} in chat
                                            </span>
                                            {(
                                                [
                                                    ['explain', 'Explain selection'],
                                                    ['fix', 'Fix selection'],
                                                    ['review', 'Review file'],
                                                ] as Array<[EditorReviewMode, string]>
                                            ).map(([mode, label]) => (
                                                <Prompt
                                                    key={mode}
                                                    type={'button'}
                                                    onClick={() => runReview(mode)}
                                                    disabled={streaming}
                                                    style={{
                                                        padding: '4px 8px',
                                                        fontSize: 10.5,
                                                        opacity: streaming ? 0.5 : 1,
                                                    }}
                                                >
                                                    {label}
                                                </Prompt>
                                            ))}
                                        </div>
                                    )}
                                    <InputRow>
                                        <Input
                                            ref={inputRef}
                                            value={input}
                                            rows={1}
                                            placeholder={
                                                config?.enabled ? 'Tell HexAI what to do…' : 'AI gateway is offline'
                                            }
                                            disabled={!config?.enabled}
                                            onChange={(event) => setInput(event.target.value)}
                                            onKeyDown={(event) => {
                                                if (event.key === 'Enter' && !event.shiftKey) {
                                                    event.preventDefault();
                                                    void send(input);
                                                }
                                            }}
                                        />
                                        {streaming ? (
                                            <Stop type={'button'} title={'Stop'} onClick={stop}>
                                                <FontAwesomeIcon icon={faStopCircle} />
                                            </Stop>
                                        ) : (
                                            <Send
                                                type={'button'}
                                                title={'Send'}
                                                disabled={!input.trim() || !config?.enabled}
                                                onClick={() => void send(input)}
                                            >
                                                <FontAwesomeIcon icon={faPaperPlane} />
                                            </Send>
                                        )}
                                    </InputRow>
                                </Composer>
                            </>
                        )}

                        {tab === 'sessions' && (
                            <Scroll>
                                <Empty>
                                    <div style={{ display: 'flex', width: '100%', justifyContent: 'space-between' }}>
                                        <span>
                                            {sessions.length} sessions · {formatBytes(sessionBytes)}
                                        </span>
                                        <button
                                            type={'button'}
                                            onClick={() => void newChat()}
                                            style={{
                                                border: 0,
                                                background: 'transparent',
                                                color: '#e8e2d6',
                                                cursor: 'pointer',
                                                fontSize: 11,
                                            }}
                                        >
                                            + New chat
                                        </button>
                                    </div>
                                    {sessions.length === 0 && <div>No saved sessions yet.</div>}
                                    {sessions.map((session) => (
                                        <SessionRow
                                            key={session.id}
                                            style={{ width: '100%' }}
                                            onClick={() => void openSession(session.id)}
                                        >
                                            <SessionMain>
                                                <SessionTitle>{session.title || 'New chat'}</SessionTitle>
                                                <SessionMeta>
                                                    {formatTime(session.updated)} · {session.messages || 0} msgs ·{' '}
                                                    {formatBytes(session.bytes)}
                                                    {session.id === sessionId ? ' · current' : ''}
                                                </SessionMeta>
                                            </SessionMain>
                                            <IconButton
                                                type={'button'}
                                                title={'Delete session'}
                                                onClick={(event) => {
                                                    event.stopPropagation();
                                                    void removeSession(session.id);
                                                }}
                                            >
                                                <FontAwesomeIcon icon={faTrash} />
                                            </IconButton>
                                        </SessionRow>
                                    ))}
                                </Empty>
                            </Scroll>
                        )}

                        {tab === 'agent' && (
                            <Scroll>
                                <SectionTitle>Agent profile</SectionTitle>
                                <TextInput
                                    value={profile.name}
                                    placeholder={'Agent name'}
                                    onChange={(event) => setProfile((prev) => ({ ...prev, name: event.target.value }))}
                                />
                                <MemoryArea
                                    style={{ minHeight: 120, marginTop: 6 }}
                                    value={profile.instructions}
                                    placeholder={
                                        'Instructions for your agent: tone, rules, workflow, things it should always or never do…'
                                    }
                                    onChange={(event) =>
                                        setProfile((prev) => ({ ...prev, instructions: event.target.value }))
                                    }
                                />
                                <FooterNote>
                                    This profile is private to your panel user. Memory and skills are injected into
                                    every chat.
                                </FooterNote>
                                <div style={{ display: 'flex', gap: 8, marginTop: 8 }}>
                                    <Prompt
                                        type={'button'}
                                        onClick={() => void saveProfile()}
                                        disabled={profileBusy || !profileDirty}
                                    >
                                        <FontAwesomeIcon icon={faCheck} /> {profileBusy ? 'Saving…' : 'Save profile'}
                                    </Prompt>
                                </div>

                                <SectionTitle>Skills</SectionTitle>
                                <SkillStack>
                                    {skills.map((skill) => (
                                        <SessionRow
                                            key={skill.id}
                                            onClick={() => selectSkill(skill)}
                                            style={
                                                skill.id === skillId
                                                    ? { borderColor: 'rgba(232, 226, 214, 0.45)' }
                                                    : undefined
                                            }
                                        >
                                            <SessionMain>
                                                <SessionTitle>{skill.name}</SessionTitle>
                                                <SessionMeta>
                                                    {skill.description || 'no description'} ·{' '}
                                                    {skill.enabled ? 'enabled' : 'off'}
                                                </SessionMeta>
                                            </SessionMain>
                                            <IconButton
                                                type={'button'}
                                                title={'Delete skill'}
                                                onClick={(event) => {
                                                    event.stopPropagation();
                                                    void removeSkill(skill.id);
                                                }}
                                            >
                                                <FontAwesomeIcon icon={faTrash} />
                                            </IconButton>
                                        </SessionRow>
                                    ))}
                                </SkillStack>
                                <Prompt type={'button'} onClick={newSkill}>
                                    <FontAwesomeIcon icon={faPlus} /> New skill
                                </Prompt>

                                <SectionTitle>{skillId ? 'Edit skill' : 'New skill'}</SectionTitle>
                                <TextInput
                                    value={skillName}
                                    placeholder={'Skill name'}
                                    onChange={(event) => setSkillName(event.target.value)}
                                />
                                <TextInput
                                    value={skillDescription}
                                    placeholder={'Short description (when to use it)'}
                                    onChange={(event) => setSkillDescription(event.target.value)}
                                />
                                <MemoryArea
                                    style={{ minHeight: 160, marginTop: 6 }}
                                    value={skillContent}
                                    placeholder={'Skill body: procedure, commands, pitfalls, preferences…'}
                                    onChange={(event) => setSkillContent(event.target.value)}
                                />
                                <div style={{ display: 'flex', gap: 8, marginTop: 8 }}>
                                    <Prompt
                                        type={'button'}
                                        onClick={() => void saveSkill()}
                                        disabled={skillBusy || !skillName.trim()}
                                    >
                                        <FontAwesomeIcon icon={faCheck} /> {skillBusy ? 'Saving…' : 'Save skill'}
                                    </Prompt>
                                    <Prompt type={'button'} onClick={() => setTab('chat')}>
                                        <FontAwesomeIcon icon={faChevronLeft} /> Back to chat
                                    </Prompt>
                                </div>
                            </Scroll>
                        )}

                        {tab === 'memory' && (
                            <Scroll>
                                <MemoryArea
                                    value={memory}
                                    placeholder={'Durable facts HexAI should remember about you and this panel…'}
                                    onChange={(event) => setMemory(event.target.value)}
                                />
                                <FooterNote>
                                    {charCount} chars · private to your panel user · saved on the gateway volume
                                </FooterNote>
                                <div style={{ display: 'flex', gap: 8, marginTop: 8 }}>
                                    <Prompt
                                        type={'button'}
                                        onClick={() => void saveMemory()}
                                        disabled={memoryBusy || memory === memorySaved}
                                    >
                                        <FontAwesomeIcon icon={faCheck} /> {memoryBusy ? 'Saving…' : 'Save memory'}
                                    </Prompt>
                                    <Prompt type={'button'} onClick={() => setTab('chat')}>
                                        <FontAwesomeIcon icon={faChevronLeft} /> Back to chat
                                    </Prompt>
                                </div>
                            </Scroll>
                        )}
                    </Body>

                    {!isMobile && (
                        <Resize onPointerDown={onResizeDown} onPointerMove={onResizeMove} onPointerUp={onResizeUp} />
                    )}
                </Panel>
            )}
        </>
    );
};

export default AiChatDock;
