<style>
    .pp-theme .content-header > h1 > small {
        display: block;
        margin-top: 4px;
        color: #b0aaa0;
        font-size: 12px;
    }
    .pp-theme .content {
        position: relative;
    }
    .pp-theme .pp-tabs {
        display: flex;
        gap: 8px;
        overflow-x: auto;
        overflow-y: hidden;
        border-bottom: 0;
        margin-bottom: 14px;
        padding: 8px;
        background: #12110f;
        border: 1px solid rgba(242, 238, 230, 0.22);
        border-radius: 12px;
        box-shadow: 0 12px 34px rgba(0, 0, 0, 0.22);
        scrollbar-width: thin;
    }
    .pp-theme .pp-tabs > li {
        float: none;
        flex: 0 0 auto;
    }
    .pp-theme .pp-tabs > li > a {
        background: #12110f;
        border: 1px solid rgba(242, 238, 230, 0.2);
        color: #d8d2c7;
        margin-right: 0;
        border-radius: 9px;
        letter-spacing: 0.04em;
        text-transform: uppercase;
        font-size: 12px;
        white-space: nowrap;
        transition: transform 160ms ease, border-color 160ms ease, background 160ms ease, box-shadow 160ms ease;
    }
    .pp-theme .pp-tabs > li > a:hover,
    .pp-theme .pp-tabs > li > a:focus {
        background: rgba(242, 238, 230, 0.12);
        color: #f2eee6;
        border-color: rgba(242, 238, 230, 0.46);
        transform: translateY(-1px);
    }
    @media (prefers-reduced-motion: reduce) {
        .pp-theme *::before,
        .pp-theme *::after {
            animation: none !important;
        }
        .pp-theme .pp-tabs > li > a:hover,
        .pp-theme .pp-tabs > li > a:focus {
            transform: none !important;
        }
    }
    .pp-theme .pp-tabs > li.active > a,
    .pp-theme .pp-tabs > li.active > a:hover,
    .pp-theme .pp-tabs > li.active > a:focus {
        background: #e8e2d6;
        color: #0a0908;
        border-color: rgba(242, 238, 230, 0.18);
        box-shadow: none;
    }
    .pp-theme .box,
    .pp-theme .box.box-primary,
    .pp-theme .box.box-solid,
    .pp-theme .panel,
    .pp-theme .well {
        background: #12110f !important;
        border: 1px solid rgba(242, 238, 230, 0.22) !important;
        border-radius: 12px !important;
        box-shadow: 0 14px 38px rgba(0, 0, 0, 0.34), inset 0 1px 0 rgba(242, 238, 230, 0.035) !important;
        color: #d8d2c7;
        overflow: hidden;
    }
    .pp-theme .box-header,
    .pp-theme .box.box-solid > .box-header,
    .pp-theme .panel-heading {
        background: #181613 !important;
        color: #f2eee6 !important;
        border-bottom: 1px solid rgba(242, 238, 230, 0.2) !important;
    }
    .pp-theme .box-title,
    .pp-theme .panel-title,
    .pp-theme h3,
    .pp-theme h4 {
        color: #f2eee6 !important;
        letter-spacing: 0.03em;
    }
    .pp-theme .box-footer,
    .pp-theme .panel-footer,
    .pp-theme .modal-footer {
        background: #12110f !important;
        border-top: 1px solid rgba(242, 238, 230, 0.18) !important;
    }
    .pp-theme .form-control,
    .pp-theme input[type="text"],
    .pp-theme input[type="number"],
    .pp-theme input[type="password"],
    .pp-theme input[type="email"],
    .pp-theme input[type="url"],
    .pp-theme input[type="search"],
    .pp-theme select,
    .pp-theme textarea {
        background: #0d0c0a !important;
        border: 1px solid rgba(242, 238, 230, 0.28) !important;
        color: #f2eee6 !important;
        border-radius: 9px !important;
        box-shadow: inset 0 1px 0 rgba(242, 238, 230, 0.035) !important;
        transition: border-color 160ms ease, box-shadow 160ms ease, background 160ms ease;
    }
    .pp-theme .form-control:focus,
    .pp-theme input:focus,
    .pp-theme select:focus,
    .pp-theme textarea:focus {
        border-color: #e8e2d6 !important;
        box-shadow: 0 0 0 2px rgba(242, 238, 230, 0.22), inset 0 1px 0 rgba(242, 238, 230, 0.04) !important;
        background: #12110f !important;
        outline: none !important;
    }
    .pp-theme .control-label,
    .pp-theme label,
    .pp-theme .help-block,
    .pp-theme .text-muted {
        color: #b0aaa0 !important;
    }
    .pp-theme .pp-runtime-status {
        min-height: 80px;
        max-height: 240px;
        overflow: auto;
        white-space: pre-wrap;
        background: #12110f;
        border: 1px solid rgba(242, 238, 230, 0.22);
        border-radius: 6px;
        color: #d8d2c7;
        padding: 10px;
        margin-bottom: 10px;
        box-shadow: inset 0 1px 0 rgba(242, 238, 230, 0.04);
    }
    .pp-theme .pp-table {
        background: #12110f;
        color: #d8d2c7;
    }
    .pp-theme .table:not(.pp-table) {
        background: #12110f !important;
        color: #d8d2c7 !important;
        border-color: rgba(242, 238, 230, 0.16) !important;
    }
    .pp-theme .table:not(.pp-table) > thead > tr > th,
    .pp-theme .table:not(.pp-table) > tbody > tr > th {
        background: #181613 !important;
        color: #b0aaa0 !important;
        border-color: rgba(242, 238, 230, 0.22) !important;
        text-transform: uppercase;
        font-size: 11px;
        letter-spacing: 0.08em;
    }
    .pp-theme .table:not(.pp-table) > tbody > tr > td {
        background: #12110f !important;
        color: #d8d2c7 !important;
        border-color: rgba(242, 238, 230, 0.14) !important;
        transition: background 160ms ease, box-shadow 160ms ease;
    }
    .pp-theme .table-striped:not(.pp-table) > tbody > tr:nth-of-type(even) > td,
    .pp-theme .table-striped:not(.pp-table) > tbody > tr:nth-of-type(even) > th {
        background: #12110f !important;
    }
    .pp-theme .table-hover:not(.pp-table) > tbody > tr:hover > td,
    .pp-theme .table:not(.pp-table) > tbody > tr:hover > td {
        background: rgba(242, 238, 230, 0.11) !important;
        box-shadow: inset 3px 0 0 #e8e2d6;
    }
    .pp-theme .pp-table > thead > tr > th {
        background: #181613 !important;
        color: #b0aaa0 !important;
        border-color: rgba(242, 238, 230, 0.22) !important;
        text-transform: uppercase;
        font-size: 11px;
        letter-spacing: 0.08em;
    }
    .pp-theme .pp-table > tbody > tr > td,
    .pp-theme .pp-table > tbody > tr > th {
        border-color: rgba(242, 238, 230, 0.16) !important;
    }
    .pp-theme .pp-table.table-striped > tbody > tr:nth-of-type(odd) > td,
    .pp-theme .pp-table.table-striped > tbody > tr:nth-of-type(odd) > th {
        background: #12110f !important;
        color: #d8d2c7 !important;
    }
    .pp-theme .pp-table.table-striped > tbody > tr:nth-of-type(even) > td,
    .pp-theme .pp-table.table-striped > tbody > tr:nth-of-type(even) > th {
        background: #12110f !important;
        color: #d8d2c7 !important;
    }
    .pp-theme .pp-table > tbody > tr:hover > td,
    .pp-theme .pp-table > tbody > tr:hover > th {
        background: rgba(242, 238, 230, 0.1) !important;
    }
    .pp-theme .pp-table code {
        background: #1e1c18;
        color: #b0aaa0;
        border: 1px solid rgba(242, 238, 230, 0.18);
    }
    .pp-theme .pp-event-detail {
        display: block;
        max-width: min(100%, 34rem);
        max-height: 4.8rem;
        overflow: auto;
        white-space: pre-wrap;
        word-break: break-word;
        overflow-wrap: anywhere;
        line-height: 1.35;
    }
    .pp-theme code,
    .pp-theme pre {
        background: #0d0c0a !important;
        color: #b0aaa0 !important;
        border: 1px solid rgba(242, 238, 230, 0.2) !important;
        border-radius: 8px !important;
    }
    .pp-theme .btn {
        border-radius: 9px !important;
        border: 1px solid rgba(242, 238, 230, 0.28) !important;
        background: #181613 !important;
        color: #f2eee6 !important;
        font-weight: 700;
        letter-spacing: 0.02em;
        transition: transform 160ms ease, box-shadow 160ms ease, border-color 160ms ease, background 160ms ease;
        box-shadow: inset 0 1px 0 rgba(242, 238, 230, 0.04);
    }
    .pp-theme .btn:hover,
    .pp-theme .btn:focus {
        transform: translateY(-1px);
        border-color: #e8e2d6 !important;
        box-shadow: none;
        outline: none !important;
    }
    .pp-theme .btn-primary,
    .pp-theme .btn-info {
        background: #e8e2d6 !important;
        border-color: rgba(242, 238, 230, 0.18) !important;
        color: #0a0908 !important;
        box-shadow: none;
    }
    .pp-theme .btn-success {
        background: #181613 !important;
        border-color: rgba(232, 226, 214, 0.55) !important;
        color: #d8d2c7 !important;
        box-shadow: none;
    }
    .pp-theme .btn-warning {
        background: #181613 !important;
        border-color: rgba(176, 170, 160, 0.58) !important;
        color: #d8d2c7 !important;
        box-shadow: none;
    }
    .pp-theme .btn-danger {
        background: #181613 !important;
        border-color: rgba(216, 195, 184, 0.56) !important;
        color: #d8d2c7 !important;
        box-shadow: none;
    }
    .pp-theme .label,
    .pp-theme .badge {
        border-radius: 999px;
        border: 1px solid rgba(242, 238, 230, 0.22);
        background: #1e1c18;
        color: #d8d2c7;
        font-weight: 700;
    }
    .pp-theme .label-success,
    .pp-theme .badge-success {
        background: rgba(232, 226, 214, 0.16) !important;
        border-color: rgba(232, 226, 214, 0.42);
        color: #d8d2c7 !important;
    }
    .pp-theme .label-warning,
    .pp-theme .badge-warning {
        background: rgba(176, 170, 160, 0.16) !important;
        border-color: rgba(176, 170, 160, 0.42);
        color: #d8d2c7 !important;
    }
    .pp-theme .label-danger,
    .pp-theme .badge-danger {
        background: rgba(216, 195, 184, 0.16) !important;
        border-color: rgba(216, 195, 184, 0.42);
        color: #d8d2c7 !important;
    }
    .pp-theme .alert,
    .pp-theme .callout {
        background: #12110f !important;
        border: 1px solid rgba(242, 238, 230, 0.22) !important;
        border-left-width: 3px !important;
        color: #d8d2c7 !important;
        border-radius: 10px !important;
        box-shadow: 0 10px 30px rgba(0,0,0,0.22);
    }
    .pp-theme .alert-danger,
    .pp-theme .callout-danger {
        border-left-color: #d8c3b8 !important;
    }
    .pp-theme .alert-warning,
    .pp-theme .callout-warning {
        border-left-color: #b0aaa0 !important;
    }
    .pp-theme .alert-success,
    .pp-theme .callout-success {
        border-left-color: #e8e2d6 !important;
    }
    .pp-theme .progress {
        background: #0d0c0a !important;
        border: 1px solid rgba(242, 238, 230, 0.16);
        border-radius: 999px;
        overflow: hidden;
    }
    .pp-theme .progress-bar {
        background: #e8e2d6 !important;
        box-shadow: none;
    }
    .pp-theme .pagination > li > a,
    .pp-theme .pagination > li > span {
        background: #12110f !important;
        color: #d8d2c7 !important;
        border-color: rgba(242, 238, 230, 0.24) !important;
    }
    .pp-theme .pagination > .active > a,
    .pp-theme .pagination > .active > span {
        background: #e8e2d6 !important;
        color: #0a0908 !important;
        border-color: rgba(242,238,230,0.18) !important;
    }
    .pp-theme .select2-container--default .select2-selection--single,
    .pp-theme .select2-container--default .select2-selection--multiple {
        background: #0d0c0a !important;
        border-color: rgba(242, 238, 230, 0.28) !important;
        color: #f2eee6 !important;
    }
    .pp-theme .dataTables_wrapper,
    .pp-theme .dataTables_info,
    .pp-theme .dataTables_length,
    .pp-theme .dataTables_filter {
        color: #b0aaa0 !important;
    }
    .pp-theme .pp-tabs {
        position: sticky;
        top: 0;
        z-index: 8;
        border-radius: 10px;
    }
    .pp-theme .pp-tabs > li > a::before {
        content: "";
        display: inline-block;
        width: 7px;
        height: 7px;
        margin-right: 8px;
        border-radius: 999px;
        background: #2a2823;
        border: 1px solid rgba(242, 238, 230, 0.35);
        vertical-align: 1px;
        transition: background 160ms ease, box-shadow 160ms ease;
    }
    .pp-theme .pp-tabs > li.active > a::before {
        background: #e8e2d6;
        box-shadow: none;
    }
    .pp-theme .box {
        position: relative;
        transform: translateZ(0);
        animation: pp-card-in 260ms cubic-bezier(0.4, 0, 0.2, 1) both;
    }
    .pp-theme .box:hover,
    .pp-theme .panel:hover,
    .pp-theme .well:hover {
        border-color: rgba(242, 238, 230, 0.28) !important;
        box-shadow: 0 18px 44px rgba(0, 0, 0, 0.36) !important;
    }
    .pp-theme .form-inline {
        display: flex;
        align-items: flex-end;
        flex-wrap: wrap;
        gap: 10px;
    }
    .pp-theme .form-inline .form-group,
    .pp-theme .form-inline .btn {
        margin-left: 0 !important;
        margin-right: 0 !important;
    }
    .pp-theme .btn {
        min-height: 38px;
        display: inline-flex !important;
        align-items: center;
        justify-content: center;
        gap: 7px;
        padding: 9px 14px !important;
        line-height: 1.15 !important;
        white-space: normal;
        text-align: center;
        position: relative;
        overflow: hidden;
    }
    .pp-theme .label-info,
    .pp-theme .badge-info {
        background: rgba(176, 170, 160, 0.15) !important;
        border-color: rgba(176, 170, 160, 0.42);
        color: #d8d2c7 !important;
    }
    .pp-theme .text-danger { color: #d8d2c7 !important; }
    .pp-theme .text-warning { color: #d8d2c7 !important; }
    .pp-theme .text-success { color: #d8d2c7 !important; }
    .pp-theme .qf-summary,
    .pp-theme .pp-rum-grid {
        display: grid;
        grid-template-columns: repeat(3, minmax(0, 1fr));
        gap: 10px;
    }
    .pp-theme .qf-card,
    .pp-theme .pp-rum-card,
    .pp-theme .pp-console,
    .pp-theme .pp-pty-wrap,
    .pp-theme .pp-dark-shell,
    .pp-theme .qf-shell {
        background: #0d0c0a !important;
        border: 1px solid rgba(242, 238, 230, 0.24) !important;
        border-radius: 12px !important;
        color: #d8d2c7 !important;
        box-shadow: inset 0 1px 0 rgba(242, 238, 230, 0.035), 0 12px 34px rgba(0, 0, 0, 0.24) !important;
    }
    .pp-theme .qf-card {
        padding: 12px;
    }
    .pp-theme .qf-card .label,
    .pp-theme .pp-rum-label,
    .pp-theme .qf-meta {
        color: #b0aaa0 !important;
    }
    .pp-theme .qf-card .value,
    .pp-theme .qf-title,
    .pp-theme .pp-rum-value {
        color: #f2eee6 !important;
    }
    .pp-theme .pp-rum-value {
        font-size: 30px;
        font-weight: 800;

    }
    .pp-theme .pp-pill.good { background: rgba(232, 226, 214, 0.18) !important; color: #d8d2c7 !important; border: 1px solid rgba(232, 226, 214, 0.42); }
    .pp-theme .pp-pill.ni { background: rgba(176, 170, 160, 0.18) !important; color: #d8d2c7 !important; border: 1px solid rgba(176, 170, 160, 0.42); }
    .pp-theme .pp-pill.poor { background: rgba(216, 195, 184, 0.18) !important; color: #d8d2c7 !important; border: 1px solid rgba(216, 195, 184, 0.42); }
    .pp-theme .pp-console-output,
    .pp-theme #pp-pty-terminal,
    .pp-theme textarea[style],
    .pp-theme pre {
        background: #0a0908 !important;
        border-color: rgba(242, 238, 230, 0.24) !important;
        color: #d8d2c7 !important;
    }
    .pp-theme .qf-group.panel,
    .pp-theme .qf-group .panel-heading,
    .pp-theme .qf-group .panel-body,
    .pp-theme .qf-group .panel-collapse {
        background: #12110f !important;
        border-color: rgba(242, 238, 230, 0.22) !important;
    }
    .pp-theme .qf-group .panel-title > a {
        color: #f2eee6 !important;
    }
    @keyframes pp-card-in {
        from { opacity: 0; transform: translateY(8px); }
        to { opacity: 1; transform: translateY(0); }
    }
    .pp-theme input[type="checkbox"] {
        -webkit-appearance: none;
        appearance: none;
        width: 18px;
        height: 18px;
        margin: 0 6px 0 0;
        border: 1px solid rgba(242, 238, 230, 0.34);
        border-radius: 4px;
        background: #181613;
        display: inline-block;
        vertical-align: middle;
        position: relative;
        cursor: pointer;
        transition: all 120ms ease;
    }
    .pp-theme input[type="checkbox"]:hover {
        border-color: #e8e2d6;
    }
    .pp-theme input[type="checkbox"]:focus {
        outline: none;
        box-shadow: 0 0 0 2px rgba(242, 238, 230, 0.28);
    }
    .pp-theme input[type="checkbox"]:checked {
        background: #e8e2d6;
        border-color: #b0aaa0;
    }
    .pp-theme input[type="checkbox"]:checked::after {
        content: "";
        position: absolute;
        left: 5px;
        top: 1px;
        width: 5px;
        height: 10px;
        border: solid #0a0908;
        border-width: 0 2px 2px 0;
        transform: rotate(45deg);
    }
    .pp-theme input[type="checkbox"]:disabled {
        opacity: 0.6;
        cursor: not-allowed;
    }
    .pp-theme .checkbox > label {
        display: inline-flex;
        align-items: center;
        gap: 6px;
    }
    .pp-theme .pp-toggle-field {
        margin-bottom: 16px;
    }
    .pp-theme .pp-text-toggle {
        display: flex;
        align-items: center;
        gap: 12px;
        width: 100%;
        min-height: 72px;
        padding: 12px;
        background: var(--el7-surface-strong);
        border: 1px solid rgba(242, 238, 230, 0.28);
        border-radius: 14px;
        cursor: pointer;
        user-select: none;
        box-shadow: 0 12px 30px rgba(0, 0, 0, 0.22);
        transition: border-color 160ms ease, box-shadow 160ms ease, transform 160ms ease, background 160ms ease;
    }
    .pp-theme .pp-text-toggle:hover,
    .pp-theme .pp-text-toggle:focus-within {
        border-color: rgba(242, 238, 230, 0.62);
        box-shadow: 0 0 0 2px rgba(242, 238, 230, 0.18), 0 18px 40px rgba(0, 0, 0, 0.3);
        transform: translateY(-1px);
    }
    .pp-theme .pp-text-toggle-input {
        position: absolute !important;
        width: 1px !important;
        height: 1px !important;
        margin: -1px !important;
        padding: 0 !important;
        border: 0 !important;
        clip: rect(0 0 0 0) !important;
        clip-path: inset(50%) !important;
        overflow: hidden !important;
        white-space: nowrap !important;
    }
    .pp-theme .pp-text-toggle-frame {
        position: relative;
        flex: 0 0 118px;
        height: 42px;
        display: grid;
        grid-template-columns: 1fr 1fr;
        align-items: center;
        padding: 3px;
        background: #0a0908;
        border: 1px solid rgba(216, 195, 184, 0.38);
        border-radius: 999px;
        box-shadow: inset 0 1px 2px rgba(0, 0, 0, 0.35);
        overflow: hidden;
    }
    .pp-theme .pp-text-toggle-core {
        position: absolute;
        top: 3px;
        left: 3px;
        width: calc(50% - 3px);
        height: calc(100% - 6px);
        background: #d8c3b8;
        border-radius: 999px;
        box-shadow: none;
        transform: translateX(100%);
        transition: transform 180ms ease, background 180ms ease, box-shadow 180ms ease;
    }
    .pp-theme .pp-text-toggle-option {
        position: relative;
        z-index: 1;
        text-align: center;
        color: #d8d2c7;
        font-size: 11px;
        font-weight: 900;
        letter-spacing: 0.12em;

    }
    .pp-theme .pp-text-toggle-input:checked + .pp-text-toggle-frame {
        border-color: rgba(232, 226, 214, 0.58);
        box-shadow: inset 0 1px 10px rgba(0, 0, 0, 0.5);
    }
    .pp-theme .pp-text-toggle-input:checked + .pp-text-toggle-frame .pp-text-toggle-core {
        background: var(--el7-accent);
        box-shadow: none;
        transform: translateX(0);
    }
    .pp-theme .pp-toggle-copy {
        display: flex;
        min-width: 0;
        flex-direction: column;
        gap: 4px;
    }
    .pp-theme .pp-toggle-title {
        color: #f2eee6;
        font-weight: 800;
        letter-spacing: 0.04em;
        text-transform: uppercase;
    }
    .pp-theme .pp-toggle-state {
        font-size: 12px;
        font-weight: 700;
        letter-spacing: 0.03em;
    }
    .pp-theme .pp-toggle-state-on {
        display: none;
        color: #d8d2c7;
    }
    .pp-theme .pp-toggle-state-off {
        display: inline;
        color: #d8d2c7;
    }
    .pp-theme .pp-text-toggle-input:checked ~ .pp-toggle-copy .pp-toggle-state-on {
        display: inline;
    }
    .pp-theme .pp-text-toggle-input:checked ~ .pp-toggle-copy .pp-toggle-state-off {
        display: none;
    }
    .pp-theme .pp-text-toggle-input:focus-visible + .pp-text-toggle-frame {
        outline: 2px solid #b0aaa0;
        outline-offset: 3px;
    }
    @media (prefers-reduced-motion: reduce) {
        .pp-theme .pp-text-toggle,
        .pp-theme .pp-text-toggle-core {
            transition: none !important;
            transform: none !important;
        }
        .pp-theme .pp-text-toggle-input:checked + .pp-text-toggle-frame .pp-text-toggle-core {
            left: 3px;
            transform: none !important;
        }
        .pp-theme .pp-text-toggle-input:not(:checked) + .pp-text-toggle-frame .pp-text-toggle-core {
            left: calc(50% + 0px);
            transform: none !important;
        }
    }
    @media (max-width: 767px) {
        .pp-theme .content {
            padding: 10px !important;
        }
        .pp-theme .box-body,
        .pp-theme .box-header {
            padding: 12px !important;
        }
        .pp-theme .pp-tabs {
            gap: 6px;
            padding: 6px;
            margin-left: -2px;
            margin-right: -2px;
            max-width: 100%;
        }
        .pp-theme .pp-tabs > li > a {
            padding: 7px 10px;
            font-size: 10px;
        }
        .pp-theme .pp-table {
            min-width: 620px;
        }
        .pp-theme .pp-ads-inventory {
            display: grid;
            gap: 12px;
        }
        .pp-theme .pp-ad-card {
            background: var(--el7-surface);
            border: 1px solid rgba(242, 238, 230, 0.3);
            border-radius: 14px;
            padding: 12px;
            box-shadow: 0 14px 34px rgba(0, 0, 0, 0.28);
        }
        .pp-theme .pp-ad-head,
        .pp-theme .pp-ad-actions {
            display: flex;
            align-items: center;
            justify-content: space-between;
            gap: 8px;
            margin-bottom: 10px;
        }
        .pp-theme .pp-ad-actions {
            margin: 10px 0 0;
            padding-top: 10px;
            border-top: 1px solid rgba(242, 238, 230, 0.14);
        }
        .pp-theme .pp-ad-delete {
            margin-top: 8px;
            text-align: right;
        }
        .pp-theme .pp-ad-meta {
            color: #b0aaa0;
            font-size: 11px;
            letter-spacing: 0.06em;
            text-transform: uppercase;
        }
        .pp-theme .pp-ad-id {
            border: 1px solid rgba(242, 238, 230, 0.26);
            border-radius: 999px;
            color: #b0aaa0;
            font-weight: 800;
            padding: 3px 8px;
        }
        .pp-theme .pp-ad-enabled {
            display: inline-flex;
            align-items: center;
            gap: 5px;
            margin: 0;
        }
        .pp-theme .pp-ad-grid {
            display: grid;
            grid-template-columns: repeat(2, minmax(0, 1fr));
            gap: 9px;
            padding: 10px;
            background: rgba(10, 9, 8, 0.7);
            border: 1px solid rgba(242, 238, 230, 0.14);
            border-radius: 12px;
        }
        .pp-theme .pp-ad-field label {
            display: block;
            margin-bottom: 3px;
            font-size: 10px;
            letter-spacing: 0.08em;
            text-transform: uppercase;
        }
        .pp-theme .pp-ad-wide {
            grid-column: 1 / -1;
        }
        .pp-theme .pp-ads-inventory .form-control {
            min-width: 0;
        }
        @media (max-width: 767px) {
            .pp-theme .pp-ad-grid {
                grid-template-columns: 1fr;
            }
        }
        .pp-theme .box-body.table-responsive,
        .pp-theme .table-responsive {
            overflow-x: auto;
            -webkit-overflow-scrolling: touch;
        }
        .pp-theme textarea.form-control {
            min-height: 150px;
            max-height: 42vh;
            overflow: auto;
        }
        .pp-theme .table-responsive {
            border: 1px solid rgba(242, 238, 230, 0.18);
            border-radius: 10px;
        }
        .pp-theme .box-body {
            overflow-x: auto;
        }
        .pp-theme .box-info .box-body > .row > [class*="col-sm-3"] {
            margin-bottom: 8px;
        }
        .pp-theme .box-info .box-body > .row > [class*="col-sm-3"] > p,
        .pp-theme .box-info .box-body > .row > [class*="col-sm-3"] > h4 {
            margin-left: 0;
            margin-right: 0;
        }
        .pp-theme .box-info .box-body > .row > [class*="col-sm-3"] > p {
            margin-bottom: 3px;
            font-size: 11px;
            text-transform: uppercase;
            letter-spacing: 0.06em;
        }
        .pp-theme .box-info .box-body > .row > [class*="col-sm-3"] > h4 {
            margin-top: 0;
            margin-bottom: 0;
            font-size: 16px;
        }
        .pp-theme .box-info .box-body > .row > [class*="col-sm-3"] {
            background: #181613;
            border: 1px solid rgba(242, 238, 230, 0.18);
            border-radius: 10px;
            padding-top: 8px;
            padding-bottom: 8px;
        }
        .pp-theme .btn {
            margin-bottom: 6px;
            width: 100%;
        }
        .pp-theme .pp-ad-actions .btn,
        .pp-theme .pp-ad-delete .btn {
            width: auto;
            min-width: 118px;
            margin-bottom: 0;
        }
        .pp-theme .form-inline {
            display: block;
        }
        .pp-theme .form-inline .form-group {
            margin-bottom: 8px;
        }
        .pp-theme .pp-text-toggle {
            align-items: flex-start;
            flex-direction: column;
        }
        .pp-theme .pp-text-toggle-frame {
            flex-basis: auto;
            width: 118px;
        }
        .pp-theme .qf-summary,
        .pp-theme .pp-rum-grid {
            grid-template-columns: 1fr;
        }
    }
</style>
