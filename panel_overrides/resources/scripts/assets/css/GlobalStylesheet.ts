import React from 'react';
import tw from 'twin.macro';
// @ts-expect-error untyped font file
import font from '@fontsource-variable/ibm-plex-sans/files/ibm-plex-sans-latin-wght-normal.woff2';

const css = `
    :root {
        --primary-purple: #e8e2d6;
        --secondary-blue: #b0aaa0;
        --white: #f2eee6;
        --black: #0a0908;
        --gray: #948e84;
        --accent-teal: #b0aaa0;
        --accent-pink: #b0aaa0;
        --accent-lime: #b0aaa0;
        --el7-accent-light: #f2eee6;
        --el7-bg-1: #0a0908;
        --el7-bg-2: #0e0d0b;
        --el7-bg-3: #12110f;
        --el7-surface: #12110f;
        --el7-surface-soft: #151310;
        --el7-surface-strong: #181613;
        --el7-surface-raised: #1e1c18;
        --el7-border: rgba(242, 238, 230, 0.26);
        --el7-border-soft: rgba(242, 238, 230, 0.16);
        --el7-accent: #e8e2d6;
        --el7-accent-2: #b0aaa0;
        --el7-text: #f2eee6;
        --el7-text-muted: #b0aaa0;
        --el7-text-dim: #948e84;
        --el7-danger: #d8c3b8;
        --el7-success: #e8e2d6;
        --el7-warning: #b0aaa0;
        --el7-shadow: none;
        --el7-shadow-deck: none;
        --el7-glow: none;
        --el7-telemetry-cyan: #b0aaa0;
        --el7-telemetry-amber: #b0aaa0;
        --el7-perspective: none;
        --el7-route-z: 0px;
        --el7-route-tilt: 0deg;
        --el7-duration-fast: 140ms;
        --el7-duration: 220ms;
        --el7-duration-slow: 360ms;
        --el7-ease: cubic-bezier(0.4, 0, 0.2, 1);
        --el7-ease-out: cubic-bezier(0.16, 1, 0.3, 1);
    }

    @keyframes danex-spinner-rotate {
        from { transform: rotate(0deg); }
        to { transform: rotate(360deg); }
    }

    @font-face {
        font-family: 'IBM Plex Sans';
        font-style: normal;
        font-display: swap;
        font-weight: 100 700;
        src: url(${font}) format('woff2-variations');
        unicode-range: U+0000-00FF,U+0131,U+0152-0153,U+02BB-02BC,U+02C6,U+02DA,U+02DC,U+0304,U+0308,U+0329,U+2000-206F,U+20AC,U+2122,U+2191,U+2193,U+2212,U+2215,U+FEFF,U+FFFD;
    }

    html {
        color-scheme: dark;
        overflow-x: clip;
        scrollbar-color: rgba(242, 238, 230, 0.16) transparent;
        scrollbar-width: thin;
    }

    body {
        ${tw`font-sans text-neutral-200`};
        font-family: 'IBM Plex Sans', ui-sans-serif, system-ui, sans-serif;
        letter-spacing: 0;
        overflow-x: clip;
        background: var(--el7-bg-1);
        min-height: 100vh;
        color: var(--el7-text);
        -webkit-font-smoothing: antialiased;
        -moz-osx-font-smoothing: grayscale;
    }

    h1, h2, h3, h4, h5, h6 {
        ${tw`font-medium tracking-normal font-header`};
    }

    p {
        ${tw`leading-snug font-sans`};
        color: inherit;
    }

    #app, #root {
        min-height: 100vh;
        position: relative;
        z-index: 1;
    }

    ::selection {
        background: rgba(232, 226, 214, 0.24);
        color: var(--el7-text);
    }

    a, button {
        transition: color var(--el7-duration) var(--el7-ease), border-color var(--el7-duration) var(--el7-ease), background-color var(--el7-duration) var(--el7-ease);
    }

    button {
        line-height: 1.15;
    }

    button + button,
    a + button,
    button + a {
        margin-left: 0.35rem;
    }

    @media (max-width: 640px) {
        button + button,
        a + button,
        button + a {
            margin-left: 0;
            margin-top: 0.35rem;
        }
    }

    .el7-glass {
        background: var(--el7-surface);
        border: 1px solid var(--el7-border);
        box-shadow: var(--el7-shadow);
    }

    .el7-route-shell {
        position: relative;
        padding: 0;
    }

    .el7-route-shell:has(a[href="https://pterodactyl.io"]) {
        display: flex;
        flex-direction: column;
        min-height: calc(100vh - 8rem);
    }

    .el7-route-shell:has(a[href="https://pterodactyl.io"]) > div:last-child {
        margin-top: auto;
    }

    .el7-route-shell:has(a[href="https://pterodactyl.io"]) > div:last-child p,
    .el7-route-shell:has(a[href="https://pterodactyl.io"]) > div:last-child p a {
        color: var(--el7-text-muted) !important;
    }

    .el7-route-panel,
    .el7-ops-card,
    .el7-hero-panel {
        position: relative;
        overflow: hidden;
        background: var(--el7-surface);
        border: 1px solid var(--el7-border-soft);
        border-radius: 1.05rem;
    }

    .el7-ops-card,
    .el7-lift-3d {
        transition: border-color var(--el7-duration) var(--el7-ease);
    }

    .el7-ops-card:hover,
    .el7-lift-3d:hover {
        border-color: var(--el7-border);
    }

    .el7-telemetry-kicker {
        color: var(--el7-text-muted);
        font-size: 0.75rem;
        font-weight: 500;
    }

    .danex-monitor-surface {
        position: relative;
        overflow: hidden;
        background: var(--el7-surface);
        border: 1px solid var(--el7-border-soft);
    }

    .danex-monitor-surface:hover {
        border-color: var(--el7-border);
    }

    .el7-panel,
    .el7-form-panel,
    .el7-table-shell,
    .el7-response {
        position: relative;
        overflow: hidden;
        background: var(--el7-surface);
        border: 1px solid var(--el7-border-soft);
        border-radius: 0.875rem;
    }

    .el7-panel > *,
    .el7-form-panel > *,
    .el7-table-shell > *,
    .el7-response > * {
        position: relative;
        z-index: 1;
    }

    .el7-kicker {
        color: var(--el7-text-muted);
        font-size: 0.75rem;
        font-weight: 500;
    }

    .el7-helper {
        color: var(--el7-text-dim);
        font-size: 0.78rem;
        line-height: 1.45;
    }

    .el7-response {
        padding: 0.75rem 0.875rem;
        color: var(--el7-text-muted);
    }

    .el7-response-success {
        border-color: var(--el7-border);
        background: rgba(232, 226, 214, 0.06);
        color: var(--el7-text);
    }

    .el7-response-error,
    .el7-response-warning {
        border-color: var(--el7-border);
        background: rgba(232, 226, 214, 0.035);
        color: var(--el7-text-muted);
    }

    .danex-view-toggle {
        color: var(--el7-text-muted);
        background: transparent;
    }

    .danex-view-toggle:hover {
        color: var(--el7-text);
        background: rgba(242, 238, 230, 0.06);
    }

    .danex-view-toggle[data-active="true"] {
        color: var(--el7-text);
        background: rgba(242, 238, 230, 0.12);
    }

    .danex-page-activity {
        width: calc(100% - 2rem) !important;
        max-width: none !important;
    }

    @media (max-width: 760px) {
        .danex-page-home,
        .danex-page-files,
        .danex-page-editor {
            margin: 0.65rem 0.7rem !important;
        }

        .danex-toolbar-btn {
            min-height: 2.4rem;
        }

        .danex-search-trigger {
            display: inline-flex !important;
            width: 2.4rem;
            height: 2.4rem;
            padding: 0 !important;
            align-items: center;
            justify-content: center;
            gap: 0 !important;
            flex: 0 0 auto;
        }

        .danex-search-trigger .danex-search-label {
            display: none;
        }

        .file-toolbar-row {
            gap: 0.45rem;
        }

        .file-toolbar-row .file-toolbar-sort {
            gap: 0.35rem;
        }

        .file-toolbar-row input,
        .file-toolbar-row select {
            min-height: 2.5rem;
            font-size: 16px;
        }

        .file-toolbar-filters {
            flex-wrap: wrap;
            gap: 0.45rem;
        }

        .file-toolbar-filters .danex-search-trigger {
            flex: 1 1 7rem;
            width: auto;
            height: auto;
            min-height: 2.5rem;
            padding: 0 0.5rem !important;
            gap: 0.35rem !important;
        }

        .file-toolbar-filters .danex-search-trigger .danex-search-label {
            display: inline;
            font-size: 11px;
            white-space: nowrap;
        }

        .file-toolbar-filters > .danex-toolbar-btn {
            flex: 1 1 5.5rem;
            min-height: 2.5rem;
            margin-left: 0 !important;
            padding: 0 0.5rem;
            font-size: 11px;
        }

        .file-toolbar-filters > :not(.danex-toolbar-btn):not(.danex-search-trigger) {
            min-height: 2.5rem;
        }

        .danex-page-editor button,
        .danex-page-files button {
            touch-action: manipulation;
        }

        .editor-toolbar {
            padding: 0.5rem !important;
            gap: 0.45rem !important;
        }

        .editor-tabs {
            width: 100%;
            flex: 0 0 100% !important;
        }

        .editor-tabs > div {
            min-height: 2.25rem;
            padding: 0.35rem 0.5rem;
        }

        .editor-tabs button {
            min-height: 2rem;
        }

        .editor-controls {
            width: 100%;
            justify-content: space-between;
            gap: 0.45rem !important;
        }

        .editor-controls .editor-mode {
            flex: 1 1 5rem;
            width: auto !important;
            min-width: 0;
            min-height: 2.5rem;
        }

        .editor-controls select {
            min-height: 2.5rem;
        }

        .danex-page-editor .cm-editor {
            font-size: 12px !important;
        }

        .danex-page-editor .cm-scroller {
            line-height: 1.35rem !important;
        }

        .danex-page-editor .cm-gutters {
            font-size: 11px !important;
        }

        .danex-page-editor .cm-lineNumbers .cm-gutterElement {
            padding: 0 7px !important;
            min-width: 0 !important;
        }

        .editor-dock-pill {
            min-height: 2.25rem;
            padding: 0.4rem 0.75rem;
            font-size: 11px;
        }
    }

    .hexai-editor-trigger {
        display: none;
    }

    @media (max-width: 700px) {
        .hexai-editor-trigger {
            display: inline-flex !important;
            align-items: center;
            justify-content: center;
            min-height: 2.5rem;
            flex: 0 0 auto;
        }

        .danex-page-home,
        .danex-page-files {
            padding-bottom: 4rem;
        }

        .hexai-launcher {
            width: 46px !important;
            height: 46px !important;
            font-size: 15px !important;
        }

        .hexai-panel {
            height: 100dvh !important;
            padding-bottom: env(safe-area-inset-bottom, 0px);
            box-sizing: border-box;
        }

        .hexai-head {
            gap: 6px !important;
            padding: 8px 8px 8px 10px !important;
        }

        .hexai-head button {
            width: 2.5rem !important;
            height: 2.5rem !important;
        }

        .hexai-tabs {
            padding: 6px !important;
            gap: 4px !important;
        }

        .hexai-tabs button {
            min-height: 2.5rem;
            font-size: 11px !important;
        }

        .hexai-panel textarea,
        .hexai-panel input {
            font-size: 16px !important;
        }

        .hexai-panel button[title='Send'],
        .hexai-panel button[title='Stop'] {
            width: 2.75rem !important;
            height: 2.75rem !important;
        }
    }

    input:not([type='checkbox']):not([type='radio']),
    textarea,
    select {
        min-height: 2.5rem;
        background-color: var(--el7-surface-strong) !important;
        border: 1px solid var(--el7-border-soft) !important;
        border-radius: 0.625rem !important;
        color: var(--el7-text) !important;
        box-shadow: none;
        transition: border-color var(--el7-duration-fast) var(--el7-ease), box-shadow var(--el7-duration-fast) var(--el7-ease), background-color var(--el7-duration-fast) var(--el7-ease);
    }

    select {
        appearance: auto;
        cursor: pointer;
    }

    input:not([type='checkbox']):not([type='radio']):focus,
    textarea:focus,
    select:focus {
        border-color: var(--el7-border) !important;
        box-shadow: 0 0 0 3px rgba(242, 238, 230, 0.08) !important;
    }

    input::placeholder,
    textarea::placeholder {
        color: var(--el7-text-dim) !important;
    }

    label {
        color: var(--el7-text-muted);
        font-weight: 600;
    }

    fieldset {
        border-color: var(--el7-border-soft);
    }

    input:disabled,
    textarea:disabled,
    select:disabled,
    input[readonly],
    textarea[readonly] {
        opacity: 0.68;
        cursor: not-allowed;
        background-color: var(--el7-bg-2) !important;
    }

    .CodeMirror .CodeMirror-selected,
    .CodeMirror-focused .CodeMirror-selected,
    .cm-s-ayu-mirage .CodeMirror-selected,
    .cm-s-ayu-mirage div.CodeMirror-selected,
    .CodeMirror-selectedtext,
    .pp-cm-selected-text,
    .CodeMirror-line::selection,
    .CodeMirror-line > span::selection,
    .CodeMirror-line > span > span::selection {
        background: rgba(232, 226, 214, 0.22) !important;
        color: var(--el7-text) !important;
        opacity: 1 !important;

    }

    [class*='bg-neutral-'],
    [class*='bg-gray-'],
    [class*='bg-slate-'],
    [class*='bg-zinc-'],
    [class*='bg-primary-'],
    [class*='bg-blue-'],
    [class*='bg-cyan-'],
    [class*='bg-purple-'] {
        background-color: var(--el7-surface) !important;
    }

    [class*='hover:bg-neutral-']:hover,
    [class*='hover:bg-gray-']:hover,
    [class*='hover:bg-primary-']:hover,
    [class*='hover:bg-blue-']:hover,
    [class*='hover:bg-cyan-']:hover,
    [class*='hover:bg-purple-']:hover {
        background-color: var(--el7-surface-raised) !important;
    }

    [class*='border-neutral-'],
    [class*='border-gray-'],
    [class*='border-slate-'],
    [class*='border-zinc-'],
    [class*='border-primary-'],
    [class*='border-blue-'],
    [class*='border-cyan-'],
    [class*='border-purple-'] {
        border-color: var(--el7-border-soft) !important;
    }

    [class*='text-blue-'],
    [class*='text-cyan-'],
    [class*='text-primary-'],
    [class*='text-purple-'] {
        color: var(--el7-accent) !important;
    }

    [class*='hover:text-blue-']:hover,
    [class*='hover:text-cyan-']:hover,
    [class*='hover:text-primary-']:hover,
    [class*='hover:text-purple-']:hover {
        color: var(--el7-accent-light) !important;
    }

    .text-neutral-50,
    .text-neutral-100,
    .text-white {
        color: var(--el7-text) !important;
    }

    .text-neutral-200,
    .text-neutral-300 {
        color: #d8d2c7 !important;
    }

    .text-neutral-400,
    .text-neutral-500 {
        color: var(--el7-text-muted) !important;
    }

    .text-neutral-600,
    .text-neutral-700 {
        color: var(--el7-text-dim) !important;
    }

    [class*='ring-blue-'],
    [class*='ring-cyan-'],
    [class*='ring-primary-'],
    [class*='ring-purple-'],
    [class*='focus:ring-blue-'],
    [class*='focus:ring-cyan-'],
    [class*='focus:ring-primary-'],
    [class*='focus:ring-purple-'] {
        --tw-ring-color: rgba(242, 238, 230, 0.28) !important;
    }

    [class*='bg-red-'],
    [class*='hover:bg-red-']:hover,
    [class*='bg-green-'],
    [class*='hover:bg-green-']:hover,
    [class*='bg-yellow-'],
    [class*='hover:bg-yellow-']:hover,
    [class*='bg-amber-'],
    [class*='hover:bg-amber-']:hover {
        background-color: rgba(232, 226, 214, 0.07) !important;
        border-color: var(--el7-border) !important;
        color: var(--el7-text) !important;
    }

    [class*='text-red-'],
    [class*='text-green-'],
    [class*='text-yellow-'],
    [class*='text-amber-'] {
        color: var(--el7-text-muted) !important;
    }

    [class*='bg-red-'] svg,
    [class*='bg-green-'] svg,
    [class*='bg-yellow-'] svg,
    [class*='bg-amber-'] svg {
        color: currentColor !important;
    }

    [class*='shadow'],
    [class*='shadow-'] {
        --tw-shadow-color: rgba(0, 0, 0, 0.45) !important;
    }

    table,
    [role='table'] {
        width: 100%;
        border-collapse: separate;
        border-spacing: 0;
        border-color: var(--el7-border-soft) !important;
        background: var(--el7-surface) !important;
    }

    thead,
    [role='rowgroup']:first-child {
        background: var(--el7-surface-strong) !important;
    }

    th {
        color: var(--el7-text-muted) !important;
        font-size: 0.75rem;
    }

    th,
    td {
        border-color: var(--el7-border-soft) !important;
    }

    tr,
    [role='row'] {
        transition: background-color 220ms var(--el7-ease);
    }

    tr:hover,
    [role='row']:hover {
        background-color: rgba(242, 238, 230, 0.035) !important;
    }

    .group:hover,
    a:hover > [class*='rounded'],
    button:hover > [class*='rounded'] {
        border-color: var(--el7-border);
    }

    pre,
    code,
    kbd {
        background: var(--el7-surface-raised) !important;
        border-color: var(--el7-border-soft) !important;
        color: var(--el7-text) !important;
    }

    .fade-enter,
    .fade-appear {
        opacity: 0;
    }

    .fade-enter-active,
    .fade-appear-active {
        opacity: 1;
        transition: opacity 160ms var(--el7-ease);
    }

    .fade-exit {
        opacity: 1;
    }

    .fade-exit-active {
        opacity: 0;
        transition: opacity 120ms var(--el7-ease);
    }

    form {
        ${tw`m-0`};
    }

    textarea, select, input, button {
        ${tw`outline-none`};
    }

    textarea:focus-visible,
    select:focus-visible,
    input:focus-visible,
    button:focus-visible,
    a:focus-visible,
    [role='button']:focus-visible {
        outline: 2px solid var(--el7-accent) !important;
        outline-offset: 2px !important;
        box-shadow: 0 0 0 4px rgba(242, 238, 230, 0.1) !important;
    }

    select:hover {
        background-color: var(--el7-surface-raised) !important;
        border-color: var(--el7-border) !important;
    }

    select:focus,
    select:active,
    select:focus-visible {
        background-color: var(--el7-surface-raised) !important;
        border-color: var(--el7-accent) !important;
        box-shadow: 0 0 0 3px rgba(242, 238, 230, 0.1) !important;
    }

    [data-el7-spinner='true'] {
        animation-name: danex-spinner-rotate;
        animation-duration: 560ms;
        animation-timing-function: linear;
        animation-play-state: running !important;
        animation-iteration-count: infinite !important;
        transform-origin: 50% 50%;
    }

    .pagination,
    [class*='pagination'] {
        display: flex;
        align-items: center;
        flex-wrap: wrap;
        gap: 0.35rem;
    }

    .pagination button,
    .pagination a,
    [class*='pagination'] button,
    [class*='pagination'] a {
        display: inline-flex;
        align-items: center;
        justify-content: center;
        vertical-align: middle;
        margin-top: 0 !important;
    }

    @media (prefers-reduced-motion: reduce) {
        *:not([data-el7-keep-motion]):not([data-el7-spinner]),
        *:not([data-el7-keep-motion]):not([data-el7-spinner])::before,
        *:not([data-el7-keep-motion]):not([data-el7-spinner])::after,
        .danex-monitor-surface {
            animation-duration: 0.001ms !important;
            animation-iteration-count: 1 !important;
            transition-duration: 0.001ms !important;
            scroll-behavior: auto !important;
        }

        [data-el7-spinner='true'] {
            animation-duration: 1.15s !important;
        }

        html:focus-within {
            scroll-behavior: auto !important;
        }
    }

    input[type=number]::-webkit-outer-spin-button,
    input[type=number]::-webkit-inner-spin-button {
        -webkit-appearance: none !important;
        margin: 0;
    }

    input[type=number] {
        -moz-appearance: textfield !important;
    }

    /* Invisible reCAPTCHA: keep the badge from widening the viewport. */
    .grecaptcha-badge {
        display: none !important;
        visibility: hidden !important;
        opacity: 0 !important;
        pointer-events: none !important;
    }

    /* Scroll Bar Style */
    ::-webkit-scrollbar {
        background: none;
        width: 16px;
        height: 16px;
    }

    ::-webkit-scrollbar-thumb {
        border: solid 0 rgb(0 0 0 / 0%);
        border-right-width: 4px;
        border-left-width: 4px;
        -webkit-border-radius: 9px 4px;
        -webkit-box-shadow: inset 0 0 0 1px rgba(242, 238, 230, 0.24), inset 0 0 0 4px var(--el7-surface-raised);
    }

    ::-webkit-scrollbar-track-piece {
        margin: 4px 0;
    }

    ::-webkit-scrollbar-thumb:horizontal {
        border-right-width: 0;
        border-left-width: 0;
        border-top-width: 4px;
        border-bottom-width: 4px;
        -webkit-border-radius: 4px 9px;
    }

    ::-webkit-scrollbar-corner {
        background: transparent;
    }
`;

const GlobalStylesheet = () =>
    React.createElement('style', {
        'data-danex-global': '',
        dangerouslySetInnerHTML: { __html: css },
    });

export default GlobalStylesheet;
