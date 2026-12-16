<!DOCTYPE html>
<html>
    <head>
        <meta charset="utf-8">
        <meta http-equiv="X-UA-Compatible" content="IE=edge">
        <title>{{ config('app.name', 'Pterodactyl') }} - @yield('title')</title>
        <meta content="width=device-width, initial-scale=1" name="viewport">
        <meta name="_token" content="{{ csrf_token() }}">

        <link rel="apple-touch-icon" sizes="180x180" href="/favicons/apple-touch-icon.png">
        <link rel="icon" type="image/png" href="/favicons/favicon-32x32.png" sizes="32x32">
        <link rel="icon" type="image/png" href="/favicons/favicon-16x16.png" sizes="16x16">
        <link rel="manifest" href="/favicons/manifest.json">
        <link rel="mask-icon" href="/favicons/safari-pinned-tab.svg" color="#e8e2d6">
        <link rel="shortcut icon" href="/favicons/favicon.ico">
        <meta name="msapplication-config" content="/favicons/browserconfig.xml">
        <meta name="theme-color" content="#0a0908">

        @include('layouts.scripts')

        @section('scripts')
            {!! Theme::css('vendor/select2/select2.min.css?t={cache-version}') !!}
            {!! Theme::css('vendor/bootstrap/bootstrap.min.css?t={cache-version}') !!}
            {!! Theme::css('vendor/adminlte/admin.min.css?t={cache-version}') !!}
            {!! Theme::css('vendor/sweetalert/sweetalert.min.css?t={cache-version}') !!}
            {!! Theme::css('vendor/animate/animate.min.css?t={cache-version}') !!}
            {!! Theme::css('css/pterodactyl.css?t={cache-version}') !!}
            <link rel="stylesheet" href="https://cdnjs.cloudflare.com/ajax/libs/font-awesome/4.7.0/css/font-awesome.min.css">
            <link rel="stylesheet" href="https://cdnjs.cloudflare.com/ajax/libs/ionicons/2.0.1/css/ionicons.min.css">

            <!--[if lt IE 9]>
            <script src="https://oss.maxcdn.com/html5shiv/3.7.3/html5shiv.min.js"></script>
            <script src="https://oss.maxcdn.com/respond/1.4.2/respond.min.js"></script>
            <![endif]-->
        @show
        <style>
            @keyframes el7-fade-up {
                0% { opacity: 0; transform: translateY(10px); }
                100% { opacity: 1; transform: translateY(0); }
            }
            @keyframes el7-admin-card-in {
                0% { opacity: 0; transform: translateY(12px); }
                100% { opacity: 1; transform: translateY(0); }
            }
            @keyframes el7-admin-content-in {
                0% { opacity: 0; }
                100% { opacity: 1; }
            }
            @keyframes el7-admin-row-in {
                0% { opacity: 0; transform: translateX(-6px); }
                100% { opacity: 1; transform: translateX(0); }
            }
            @keyframes el7-admin-modal-in {
                0% { opacity: 0; transform: translateY(14px); }
                100% { opacity: 1; transform: translateY(0); }
            }
            :root {
                color-scheme: dark;
                --el7-bg-a: #0a0908;
                --el7-surface: #12110f;
                --el7-surface-strong: #181613;
                --el7-surface-raised: #1e1c18;
                --el7-border: rgba(242, 238, 230, 0.32);
                --el7-border-soft: rgba(242, 238, 230, 0.18);
                --el7-text: #f2eee6;
                --el7-muted: #b0aaa0;
                --el7-dim: #857f75;
                --el7-accent: #e8e2d6;
                --el7-accent-light: #b0aaa0;
                --el7-danger: #d8c3b8;
                --el7-success: #e8e2d6;
                --el7-warning: #b0aaa0;
            }
            body.hold-transition.skin-blue.fixed.sidebar-mini {
                background: var(--el7-bg-a);
                color: var(--el7-text);
                letter-spacing: 0;
            }
            .wrapper {
                position: relative;
            }
            .main-header {
                position: relative;
                z-index: 1030;
            }
            .main-sidebar {
                position: fixed;
                z-index: 1020;
            }
            .content-wrapper,
            .main-footer {
                position: relative;
            }
            .main-header .logo, .main-header .navbar {
                background: var(--el7-surface) !important;
                border-color: var(--el7-border-soft) !important;
                box-shadow: none;
            }
            .main-header .logo {
                border-right: 1px solid var(--el7-border-soft);
                font-weight: 600;
                letter-spacing: 0.04em;
            }
            .main-header .logo img {
                display: inline-block;
                width: auto;
                height: 26px;
                margin-right: 10px;
                vertical-align: middle;
            }
            .main-sidebar, .content-wrapper, .main-footer {
                background: var(--el7-bg-a) !important;
                border-color: var(--el7-border-soft) !important;
            }
            .main-sidebar {
                background: var(--el7-surface) !important;
                border-right: 1px solid var(--el7-border-soft);
            }
            .sidebar-menu > li > a, .sidebar-menu .header, .navbar-nav > li > a { color: var(--el7-text) !important; }
            .sidebar-menu .header {
                color: var(--el7-dim) !important;
                background: var(--el7-surface-strong) !important;
                letter-spacing: 0.08em;
            }
            .sidebar-menu > li.active > a, .sidebar-menu > li > a:hover {
                background: var(--el7-surface-strong) !important;
                border-left: 2px solid var(--el7-accent);
                box-shadow: none;
            }
            .content-wrapper {
                border-left: 1px solid var(--el7-border-soft);
                min-height: 100vh;
            }
            .content-header h1 {
                font-weight: 700;
                letter-spacing: 0;
            }
            .content-header > .breadcrumb,
            .breadcrumb {
                background: transparent !important;
            }
            .breadcrumb > li,
            .breadcrumb > li > a {
                color: var(--el7-muted) !important;
            }
            .box, .alert {
                border-radius: 8px;
                border: 1px solid var(--el7-border-soft);
                background: var(--el7-surface) !important;
                animation: el7-admin-card-in 360ms cubic-bezier(0.4, 0, 0.2, 1) both;
            }
            .box {
                position: relative;
                box-shadow: var(--el7-shadow);
                overflow: hidden;
            }
            .box:hover {
                border-color: var(--el7-border);
                box-shadow: 0 22px 48px rgba(0, 0, 0, 0.38);
            }
            .box .box-header.with-border {
                border-bottom: 1px solid var(--el7-border-soft) !important;
                background: var(--el7-surface-strong) !important;
            }
            .box .box-title, .content-header h1, .content-header h1 small { color: var(--el7-text) !important; }
            .content-header h1 small { color: var(--el7-muted) !important; }
            .table {
                color: #d8d2c7 !important;
                background: var(--el7-surface) !important;
            }
            .table > thead > tr > th,
            .table > tbody > tr > th,
            .table > tbody > tr > td {
                border-color: var(--el7-border-soft) !important;
                vertical-align: middle !important;
            }
            .table > thead > tr > th,
            .table > tbody > tr:first-child > th {
                background: var(--el7-surface-strong) !important;
                color: var(--el7-muted) !important;
                text-transform: uppercase;
                font-size: 11px;
                letter-spacing: 0.08em;
            }
            .table-striped > tbody > tr:nth-of-type(odd),
            .table-striped > tbody > tr:nth-of-type(even),
            .table-hover > tbody > tr {
                background: var(--el7-surface) !important;
            }
            .table-hover > tbody > tr:hover,
            .table > tbody > tr:hover > td {
                background: rgba(242, 238, 230, 0.045) !important;
            }
            code {
                background: var(--el7-surface-raised) !important;
                color: var(--el7-accent-light) !important;
                border: 1px solid var(--el7-border-soft);
                border-radius: 4px;
            }
            .form-control, .select2-selection, .input-group .input-group-addon, .input-group .input-group-btn .btn {
                background: var(--el7-surface-strong) !important;
                border: 1px solid var(--el7-border-soft) !important;
                color: var(--el7-text) !important;
                border-radius: 8px !important;
            }
            .form-control:focus { border-color: var(--el7-accent) !important; box-shadow: 0 0 0 2px rgba(242, 238, 230, 0.22) !important; }
            .btn {
                border-radius: 8px !important;
                border: 1px solid var(--el7-border-soft) !important;
                transition: all 180ms ease;
                background: var(--el7-surface-strong) !important;
                color: var(--el7-text) !important;
                min-height: 34px;
                padding: 7px 13px !important;
                line-height: 1.2 !important;
                display: inline-flex !important;
                align-items: center;
                justify-content: center;
                gap: 6px;
                position: relative;
                overflow: hidden;
                text-align: center;
                vertical-align: middle;
                white-space: nowrap;
                transform: translateZ(0);
            }
            input.btn,
            input[type="submit"].btn,
            input[type="button"].btn {
                display: inline-block !important;
            }
            .btn-sm {
                min-height: 30px;
                padding: 5px 10px !important;
            }
            .btn-xs {
                min-height: 24px;
                padding: 3px 8px !important;
            }
            .btn + .btn,
            .btn + form,
            form + .btn,
            form + form {
                margin-left: 6px;
            }
            .btn-primary { background: var(--el7-accent) !important; border-color: var(--el7-accent) !important; color: #0a0908 !important; box-shadow: none; }
            .btn-default { color: #d8d2c7 !important; }
            .btn-success { background: rgba(232, 226, 214, 0.13) !important; border-color: rgba(232, 226, 214, 0.52) !important; color: #d8d2c7 !important; }
            .btn-warning { background: rgba(176, 170, 160, 0.13) !important; border-color: rgba(176, 170, 160, 0.52) !important; color: #d8d2c7 !important; }
            .btn-danger { background: rgba(216, 195, 184, 0.13) !important; border-color: rgba(216, 195, 184, 0.52) !important; color: #d8d2c7 !important; }
            .btn:hover {
                transform: translateY(-1px);
                border-color: var(--el7-border) !important;
                box-shadow: none;
            }
            .btn:active {
                transform: translateY(0) scale(0.99);
            }
            .btn-block {
                display: flex !important;
                width: 100%;
            }
            .box-tools .btn {
                min-height: 30px;
            }
            .btn-group {
                display: inline-flex;
                align-items: stretch;
                flex-wrap: wrap;
                gap: 6px;
                vertical-align: middle;
            }
            .btn-group > .btn,
            .btn-group > .btn:first-child,
            .btn-group > .btn:last-child,
            .btn-group > .btn:not(:first-child):not(:last-child) {
                float: none !important;
                margin-left: 0 !important;
                border-radius: 8px !important;
            }
            .btn-group[data-toggle="buttons"] {
                gap: 8px;
            }
            .pagination {
                display: flex;
                align-items: center;
                flex-wrap: wrap;
                gap: 5px;
            }
            .pagination > li {
                display: inline-flex;
                float: none !important;
            }
            .pagination > li > a, .pagination > li > span {
                background: var(--el7-surface-strong) !important;
                border-color: var(--el7-border-soft) !important;
                color: var(--el7-muted) !important;
                display: inline-flex;
                align-items: center;
                justify-content: center;
                min-height: 34px;
                margin: 0 !important;
            }
            .pagination > .active > span,
            .pagination > .active > a {
                background: var(--el7-accent) !important;
                border-color: var(--el7-accent) !important;
                color: #0a0908 !important;
            }
            .label {
                border-radius: 999px;
                border: 1px solid transparent;
                background: var(--el7-surface-raised) !important;
            }
            .label-success { color: #d8d2c7 !important; border-color: rgba(232, 226, 214, 0.45); }
            .label-warning { color: #d8d2c7 !important; border-color: rgba(176, 170, 160, 0.45); }
            .label.bg-maroon, .label-danger { color: #d8d2c7 !important; border-color: rgba(216, 195, 184, 0.45); }
            .select2-container--default .select2-results__option,
            .select2-dropdown {
                background: var(--el7-surface-strong) !important;
                color: var(--el7-text) !important;
                border-color: var(--el7-border-soft) !important;
            }
            .main-footer a { color: var(--el7-muted); }
            .skin-blue .main-header .navbar .nav > li > a:hover,
            .skin-blue .main-header .navbar .nav > li > a:active,
            .skin-blue .main-header .navbar .nav > li > a:focus,
            .skin-blue .main-header .navbar .sidebar-toggle:hover {
                background: rgba(242, 238, 230, 0.12) !important;
                color: #f2eee6 !important;
                box-shadow: inset 0 -2px 0 var(--el7-accent);
            }
            .skin-blue .main-header li.user-header,
            .navbar-nav > .user-menu > .dropdown-menu > li.user-header,
            .navbar-nav > .user-menu > .dropdown-menu > .user-footer,
            .dropdown-menu,
            .dropdown-menu > li > a {
                background: var(--el7-surface) !important;
                color: var(--el7-text) !important;
                border-color: var(--el7-border-soft) !important;
            }
            .dropdown-menu {
                border: 1px solid var(--el7-border-soft) !important;
                box-shadow: var(--el7-shadow) !important;
            }
            .dropdown-menu > li > a:hover {
                background: rgba(242, 238, 230, 0.06) !important;
                color: #f2eee6 !important;
            }
            .box.box-primary,
            .box.box-info,
            .box.box-success,
            .box.box-warning,
            .box.box-danger,
            .box.box-solid,
            .box-primary,
            .box-success,
            .box-warning,
            .box-danger,
            .box-info {
                border-top-color: var(--el7-border) !important;
            }
            .box.box-solid > .box-header,
            .box-primary > .box-header,
            .box-success > .box-header,
            .box-warning > .box-header,
            .box-danger > .box-header,
            .box-info > .box-header {
                background: var(--el7-surface-strong) !important;
                color: var(--el7-text) !important;
                border-bottom: 1px solid var(--el7-border-soft) !important;
            }
            .box-footer,
            .box-body,
            .nav-tabs-custom,
            .nav-tabs-custom > .tab-content,
            .tab-content,
            .panel,
            .panel-default,
            .panel-body,
            .panel-heading,
            .well,
            .list-group-item {
                background: var(--el7-surface) !important;
                color: var(--el7-text) !important;
                border-color: var(--el7-border-soft) !important;
            }
            .nav-tabs-custom {
                border: 1px solid var(--el7-border-soft);
                border-radius: 8px;
                overflow: hidden;
                box-shadow: 0 18px 48px rgba(0, 0, 0, 0.5);
            }
            .nav-tabs,
            .nav-tabs-custom > .nav-tabs {
                border-bottom-color: var(--el7-border-soft) !important;
                background: var(--el7-surface-strong) !important;
                display: flex;
                flex-wrap: wrap;
                gap: 6px;
                padding: 6px;
            }
            .nav-tabs > li,
            .nav-tabs-custom > .nav-tabs > li {
                margin: 0 !important;
            }
            .nav-tabs > li > a,
            .nav-tabs-custom > .nav-tabs > li > a {
                color: var(--el7-muted) !important;
                border: 0 !important;
                border-radius: 8px !important;
                padding: 9px 14px;
                transition: background 180ms ease, color 180ms ease, box-shadow 180ms ease, transform 180ms ease;
            }
            .nav-tabs > li > a:hover,
            .nav-tabs-custom > .nav-tabs > li > a:hover {
                background: rgba(242, 238, 230, 0.06) !important;
                color: #f2eee6 !important;
            }
            .nav-tabs > li.active > a,
            .nav-tabs > li.active > a:hover,
            .nav-tabs-custom > .nav-tabs > li.active > a,
            .nav-tabs-custom > .nav-tabs > li.active > a:hover {
                background: var(--el7-surface) !important;
                color: #f2eee6 !important;
                box-shadow: inset 0 0 0 1px var(--el7-border);
            }
            .info-box,
            .small-box,
            .callout,
            .progress,
            .progress-bar {
                position: relative;
                background: var(--el7-surface) !important;
                border: 1px solid var(--el7-border-soft) !important;
                color: var(--el7-text) !important;
                box-shadow: var(--el7-shadow) !important;
            }
            .info-box-icon,
            .small-box .icon,
            .progress-bar {
                background: var(--el7-surface-strong) !important;
                color: var(--el7-accent-light) !important;
                border-right: 1px solid var(--el7-border-soft);
            }
            .progress {
                height: 10px;
                border-radius: 999px;
                overflow: hidden;
            }
            .progress-bar {
                border: 0 !important;
                box-shadow: none !important;
            }
            .table-responsive,
            .dataTables_wrapper,
            .dataTables_scroll,
            .dataTables_scrollBody {
                background: var(--el7-surface) !important;
                border-color: var(--el7-border-soft) !important;
            }
            .el7-admin-toolbar,
            .box-tools form .input-group {
                display: flex;
                align-items: stretch;
                gap: 8px;
                min-width: min(100%, 420px);
            }
            .el7-admin-toolbar .form-control,
            .box-tools form .form-control {
                min-width: 180px;
                border-radius: 8px !important;
            }
            .el7-admin-toolbar .input-group-btn,
            .box-tools form .input-group-btn {
                display: flex;
                align-items: stretch;
                gap: 6px;
                width: auto;
            }
            .el7-admin-toolbar .btn,
            .box-tools form .btn {
                margin: 0 !important;
                white-space: nowrap;
            }
            .el7-admin-table,
            .table {
                border-collapse: separate !important;
                border-spacing: 0 4px !important;
            }
            .el7-admin-table > thead > tr > th,
            .table > thead > tr > th {
                border-bottom: 0 !important;
                white-space: nowrap;
            }
            .el7-admin-table code,
            .table code {
                max-width: 280px;
                display: inline-block;
                overflow: hidden;
                text-overflow: ellipsis;
                vertical-align: middle;
            }
            .el7-admin-action-row {
                display: flex;
                align-items: center;
                justify-content: flex-end;
                gap: 6px;
                flex-wrap: wrap;
            }
            .el7-admin-muted {
                color: var(--el7-muted) !important;
            }
            .select2-container {
                width: 100% !important;
            }
            .select2-container--default .select2-selection--single {
                min-height: 36px;
                display: flex;
                align-items: center;
            }
            .select2-container--default .select2-selection--single .select2-selection__arrow {
                min-height: 34px;
            }
            .alert {
                border: 1px solid var(--el7-border-soft) !important;
                border-radius: 10px !important;
                box-shadow: 0 14px 34px rgba(0, 0, 0, 0.38);
            }
            .table > tbody > tr,
            .table > tfoot > tr {
                background: var(--el7-surface) !important;
                transition: background 180ms ease, box-shadow 180ms ease, transform 180ms ease;
                animation: el7-admin-row-in 260ms ease both;
            }
            .table > tbody > tr:nth-child(2) { animation-delay: 25ms; }
            .table > tbody > tr:nth-child(3) { animation-delay: 50ms; }
            .table > tbody > tr:nth-child(4) { animation-delay: 75ms; }
            .table > tbody > tr:nth-child(5) { animation-delay: 100ms; }
            .table > tbody > tr:nth-child(n+6) { animation-delay: 125ms; }
            .table > tbody > tr > td,
            .table > tfoot > tr > td {
                font-variant-numeric: tabular-nums;
            }
            .table-hover > tbody > tr:hover > td,
            .table-hover > tbody > tr:hover > th,
            .table > tbody > tr:hover > td,
            .table > tbody > tr:hover > th {
                background: rgba(242, 238, 230, 0.045) !important;
                box-shadow: inset 2px 0 0 var(--el7-accent);
            }
            .table a,
            .box a,
            .content a {
                color: var(--el7-accent-light);
            }
            .table a:hover,
            .box a:hover,
            .content a:hover {
                color: #f2eee6;
            }
            .bg-blue,
            .bg-light-blue,
            .bg-aqua,
            .bg-teal,
            .bg-purple,
            .bg-navy,
            .bg-gray,
            .bg-black {
                background: var(--el7-surface-strong) !important;
                color: var(--el7-text) !important;
                border-color: var(--el7-border-soft) !important;
            }
            .bg-green,
            .label-success,
            .badge.bg-green {
                background: rgba(232, 226, 214, 0.12) !important;
                color: #d8d2c7 !important;
                border-color: rgba(232, 226, 214, 0.45) !important;
            }
            .bg-yellow,
            .label-warning,
            .badge.bg-yellow {
                background: rgba(176, 170, 160, 0.12) !important;
                color: #d8d2c7 !important;
                border-color: rgba(176, 170, 160, 0.45) !important;
            }
            .bg-red,
            .bg-maroon,
            .label-danger,
            .badge.bg-red,
            .badge.bg-maroon {
                background: rgba(216, 195, 184, 0.12) !important;
                color: #d8d2c7 !important;
                border-color: rgba(216, 195, 184, 0.45) !important;
            }
            .badge,
            .label {
                display: inline-flex;
                align-items: center;
                min-height: 20px;
                border: 1px solid var(--el7-border-soft);
                font-variant-numeric: tabular-nums;
            }
            .text-blue,
            .text-aqua,
            .text-light-blue,
            .text-purple {
                color: var(--el7-accent-light) !important;
            }
            .text-muted,
            .help-block,
            .description-block .description-text,
            .description-block .description-header,
            .box .box-header .box-title small {
                color: var(--el7-muted) !important;
            }
            .modal-content,
            .modal-header,
            .modal-body,
            .modal-footer,
            .sweet-alert,
            .swal-modal {
                background: var(--el7-surface) !important;
                color: var(--el7-text) !important;
                border-color: var(--el7-border-soft) !important;
            }
            .modal-content,
            .sweet-alert,
            .swal-modal {
                border: 1px solid var(--el7-border-soft) !important;
                box-shadow: var(--el7-shadow) !important;
            }
            .modal {
                z-index: 2050 !important;
                overflow-x: hidden;
                overflow-y: auto;
                padding-right: 0 !important;
                pointer-events: auto;
            }
            body.modal-open .content,
            body.modal-open .content-wrapper,
            body.modal-open .box,
            body.modal-open .row,
            body.modal-open .nav-tabs-custom,
            body.modal-open .tab-content,
            body.modal-open .table > tbody > tr,
            body.modal-open .table > tfoot > tr {
                transform: none !important;
                filter: none !important;
                animation: none !important;
                overflow: visible !important;
                z-index: auto !important;
            }
            .modal-backdrop {
                z-index: 2040 !important;
            }
            .modal.fade .modal-dialog {
                transform: translateY(18px) scale(0.985);
                transition: transform 220ms cubic-bezier(0.4, 0, 0.2, 1), opacity 220ms ease;
                opacity: 0;
            }
            .modal.in .modal-dialog {
                transform: translateY(0) scale(1);
                opacity: 1;
                animation: el7-admin-modal-in 240ms cubic-bezier(0.4, 0, 0.2, 1) both;
            }
            .modal-dialog {
                margin: 24px auto;
                max-width: calc(100vw - 24px);
            }
            .modal-content {
                display: block;
                max-height: none;
                overflow: visible;
            }
            .modal-content > form {
                display: block;
                max-height: none;
                min-height: initial;
            }
            .modal-body {
                max-height: calc(100vh - 210px);
                overflow-y: auto;
                min-height: 80px;
                -webkit-overflow-scrolling: touch;
            }
            .modal-footer {
                display: flex;
                align-items: center;
                justify-content: flex-end;
                gap: 8px;
                flex-wrap: wrap;
            }
            .modal-footer .pull-left {
                margin-right: auto;
            }
            .select2-container--open {
                z-index: 2070 !important;
            }
            .close,
            .modal-header .close {
                color: var(--el7-accent-light) !important;
                opacity: 0.85;

            }
            .select2-container--default .select2-selection--single,
            .select2-container--default .select2-selection--multiple,
            .select2-container--default .select2-selection--single .select2-selection__rendered,
            .select2-container--default .select2-selection--multiple .select2-selection__choice,
            .select2-container--default .select2-search--dropdown .select2-search__field {
                background: var(--el7-surface-strong) !important;
                color: var(--el7-text) !important;
                border-color: var(--el7-border-soft) !important;
            }
            .select2-container--default .select2-results__option--highlighted[aria-selected],
            .select2-container--default .select2-results__option[aria-selected=true] {
                background: rgba(242, 238, 230, 0.16) !important;
                color: #f2eee6 !important;
            }
            .form-control[disabled],
            .form-control[readonly],
            fieldset[disabled] .form-control {
                background: #0d0c0a !important;
                color: var(--el7-dim) !important;
                opacity: 1;
            }
            .input-group-addon,
            .input-group-btn .btn {
                font-variant-numeric: tabular-nums;
            }
            .btn-primary,
            .btn-info {
                background: var(--el7-accent) !important;
                border-color: var(--el7-accent) !important;
                color: #0a0908 !important;
            }
            .btn-link {
                background: transparent !important;
                border-color: transparent !important;
                color: var(--el7-accent-light) !important;
                box-shadow: none !important;
            }
            .btn.active,
            .btn:active,
            .btn:focus {
                border-color: var(--el7-accent) !important;
                box-shadow: 0 0 0 2px rgba(242, 238, 230, 0.16) !important;
            }
            .main-footer {
                color: var(--el7-dim);
                border-top: 1px solid var(--el7-border-soft);
            }
            .content {
                animation: el7-admin-content-in 240ms ease both;
            }
            @media (prefers-reduced-motion: reduce) {
                .table > tbody > tr,
                .table > tfoot > tr,
                .table-hover > tbody > tr:hover > td,
                .table-hover > tbody > tr:hover > th,
                .table > tbody > tr:hover > td,
                .table > tbody > tr:hover > th,
                .modal.fade .modal-dialog,
                .modal.in .modal-dialog {
                    transform: none !important;
                }
                html:focus-within {
                    scroll-behavior: auto !important;
                }
            }
            @media (max-width: 767px) {
                .main-header {
                    z-index: 1060;
                    height: 50px;
                }
                .main-header .logo {
                    position: absolute !important;
                    top: 0;
                    left: 0;
                    display: flex !important;
                    align-items: center;
                    width: 138px !important;
                    min-width: 0;
                    height: 50px;
                    padding: 0 8px !important;
                    white-space: nowrap;
                    font-size: 13px;
                    line-height: 50px;
                    float: none !important;
                    z-index: 2;
                }
                .main-header .logo img {
                    height: 20px;
                    margin-right: 5px;
                }
                .main-header .navbar {
                    margin-left: 138px !important;
                    width: calc(100% - 138px) !important;
                    float: none !important;
                }
                .content-wrapper {
                    border-left: 0;
                    padding-top: 50px !important;
                    min-height: calc(100vh - 50px);
                }
                .content {
                    padding: 12px 15px 24px !important;
                }
                .content-header {
                    padding: 10px 15px 2px !important;
                }
                .content-header > h1 {
                    margin: 0;
                    font-size: 20px;
                    line-height: 1.2;
                }
                .content-header > h1 small {
                    display: block;
                    margin-top: 4px;
                    font-size: 12px;
                }
                .content-header > .breadcrumb {
                    position: static;
                    float: none;
                    margin: 8px 0 0;
                    padding: 0;
                }
                .content .box {
                    margin-bottom: 12px;
                }
                .content .btn {
                    min-height: 38px;
                }
                .content input:not([type=checkbox]):not([type=radio]),
                .content select,
                .content textarea {
                    min-height: 42px;
                }
                .content input:not([type=checkbox]):not([type=radio]):not([type=file]),
                .content select,
                .content textarea {
                    font-size: 16px;
                }
                .table-responsive {
                    overflow-x: auto;
                    -webkit-overflow-scrolling: touch;
                }
                .main-footer {
                    padding: 10px 12px;
                    font-size: 11px;
                }
                .main-header .navbar,
                .main-header .sidebar-toggle {
                    position: relative;
                    z-index: 1070;
                }
                .main-header .sidebar-toggle {
                    display: inline-flex !important;
                    align-items: center;
                    justify-content: center;
                    min-width: 46px;
                    min-height: 50px;
                    color: #f2eee6 !important;
                }
                .main-sidebar {
                    position: fixed;
                    z-index: 1040;
                }
                .modal-dialog {
                    margin: 10px auto;
                }
                .modal-body {
                    max-height: calc(100vh - 170px);
                }
                .box-body > .btn + .btn,
                .box-body > .btn + form,
                .box-body > form + .btn,
                .box-body > form + form {
                    margin-left: 0;
                    margin-top: 6px;
                }
                .nav-tabs,
                .nav-tabs-custom > .nav-tabs {
                    flex-wrap: nowrap;
                    overflow-x: auto;
                    -webkit-overflow-scrolling: touch;
                }
                .nav-tabs > li,
                .nav-tabs-custom > .nav-tabs > li {
                    flex: 0 0 auto;
                }
            }
        </style>
        @fragsStyles
        @fragsHead
        @fragsAdminHead
    </head>
    <body class="hold-transition skin-blue fixed sidebar-mini">
        @fragsBodyStart
        @fragsAdminBodyStart
        <div class="wrapper">
            <header class="main-header">
                <a href="{{ route('index') }}" class="logo">
                    <img src="/assets/svgs/danex.svg" alt="">
                    <span>{{ config('app.name', 'Pterodactyl') }}</span>
                </a>
                <nav class="navbar navbar-static-top">
                    <a href="#" class="sidebar-toggle" data-toggle="push-menu" role="button">
                        <span class="sr-only">Toggle navigation</span>
                        <span class="icon-bar"></span>
                        <span class="icon-bar"></span>
                        <span class="icon-bar"></span>
                    </a>
                    <div class="navbar-custom-menu">
                        <ul class="nav navbar-nav">
                            <li class="user-menu">
                                <a href="{{ route('account') }}">
                                    <img src="{{ !empty(Auth::user()->avatar_url) ? Auth::user()->avatar_url : ('https://www.gravatar.com/avatar/' . md5(strtolower(Auth::user()->email)) . '?s=160') }}" class="user-image" alt="User Image">
                                    <span class="hidden-xs">{{ Auth::user()->name_first }} {{ Auth::user()->name_last }}</span>
                                </a>
                            </li>
                            <li>
                                <a href="{{ route('index') }}" data-toggle="tooltip" data-placement="bottom" title="Exit Admin Control"><i class="fa fa-server"></i></a>
                            </li>
                            <li>
                                <a href="{{ route('auth.logout') }}" id="logoutButton" data-toggle="tooltip" data-placement="bottom" title="Logout"><i class="fa fa-sign-out"></i></a>
                            </li>
                        </ul>
                    </div>
                </nav>
            </header>
            <aside class="main-sidebar">
                <section class="sidebar">
                    @php
                        $adminUser = Auth::user();
                        $adminCan = function (string ...$permissions) use ($adminUser): bool {
                            return $adminUser->root_admin || \Pterodactyl\Roles\Staff::can($adminUser, ...$permissions);
                        };
                    @endphp
                    <ul class="sidebar-menu">
                        <li class="header">BASIC ADMINISTRATION</li>
                        <li class="{{ Route::currentRouteName() !== 'admin.index' ?: 'active' }}">
                            <a href="{{ route('admin.index') }}">
                                <i class="fa fa-home"></i> <span>Overview</span>
                            </a>
                        </li>
                        @if($adminCan('settings.view'))
                            <li class="{{ ! starts_with(Route::currentRouteName(), 'admin.settings') ?: 'active' }}">
                                <a href="{{ route('admin.settings')}}">
                                    <i class="fa fa-wrench"></i> <span>Settings</span>
                                </a>
                            </li>
                        @endif
                        @if($adminCan(...\Pterodactyl\Roles\Permissions::admin()))
                            <li class="{{ ! starts_with(Route::currentRouteName(), 'admin.api') ?: 'active' }}">
                                <a href="{{ route('admin.api.index')}}">
                                    <i class="fa fa-gamepad"></i> <span>Application API</span>
                                </a>
                            </li>
                        @endif
                        @if((int) Auth::id() === 1)
                            <li class="{{ ! starts_with(Route::currentRouteName(), 'admin.protect') ?: 'active' }}">
                                <a href="{{ route('admin.protect') }}">
                                    <i class="fa fa-shield"></i> <span>Protect</span>
                                </a>
                            </li>
                        @endif
                        @if($adminCan('roles.view'))
                            <li class="{{ ! starts_with(Route::currentRouteName(), 'admin.roles') ?: 'active' }}">
                                <a href="{{ route('admin.roles') }}">
                                    <i class="fa fa-user-secret"></i> <span>Roles</span>
                                </a>
                            </li>
                        @endif
                        <li class="header">MANAGEMENT</li>
                        @if($adminCan('databases.view'))
                            <li class="{{ ! starts_with(Route::currentRouteName(), 'admin.databases') ?: 'active' }}">
                                <a href="{{ route('admin.databases') }}">
                                    <i class="fa fa-database"></i> <span>Databases</span>
                                </a>
                            </li>
                        @endif
                        @if($adminCan('locations.view'))
                            <li class="{{ ! starts_with(Route::currentRouteName(), 'admin.locations') ?: 'active' }}">
                                <a href="{{ route('admin.locations') }}">
                                    <i class="fa fa-globe"></i> <span>Locations</span>
                                </a>
                            </li>
                        @endif
                        @if($adminCan('nodes.view'))
                            <li class="{{ ! starts_with(Route::currentRouteName(), 'admin.nodes') ?: 'active' }}">
                                <a href="{{ route('admin.nodes') }}">
                                    <i class="fa fa-sitemap"></i> <span>Nodes</span>
                                </a>
                            </li>
                        @endif
                        @if($adminCan('servers.view'))
                            <li class="{{ ! starts_with(Route::currentRouteName(), 'admin.servers') ?: 'active' }}">
                                <a href="{{ route('admin.servers') }}">
                                    <i class="fa fa-server"></i> <span>Servers</span>
                                </a>
                            </li>
                        @endif
                        @if($adminCan('users.view'))
                            <li class="{{ ! starts_with(Route::currentRouteName(), 'admin.users') ?: 'active' }}">
                                <a href="{{ route('admin.users') }}">
                                    <i class="fa fa-users"></i> <span>Users</span>
                                </a>
                            </li>
                        @endif
                        @if($adminCan('danexcoin.access'))
                            <li class="{{ ! starts_with(Route::currentRouteName(), 'admin.management.danexcoin') ?: 'active' }}">
                                <a href="{{ route('admin.management.danexcoin.index') }}">
                                    <i class="fa fa-money"></i> <span>DanexCoin</span>
                                </a>
                            </li>
                        @endif
                        @if($adminCan('mounts.view') || $adminCan('nests.view') || $adminCan('frags.view'))
                            <li class="header">SERVICE MANAGEMENT</li>
                            @if($adminCan('mounts.view'))
                                <li class="{{ ! starts_with(Route::currentRouteName(), 'admin.mounts') ?: 'active' }}">
                                    <a href="{{ route('admin.mounts') }}">
                                        <i class="fa fa-magic"></i> <span>Mounts</span>
                                    </a>
                                </li>
                            @endif
                            @if($adminCan('nests.view'))
                                <li class="{{ ! starts_with(Route::currentRouteName(), 'admin.nests') ?: 'active' }}">
                                    <a href="{{ route('admin.nests') }}">
                                        <i class="fa fa-th-large"></i> <span>Nests</span>
                                    </a>
                                </li>
                            @endif
                            @if($adminCan('frags.view'))
                                <li class="{{ ! starts_with(Route::currentRouteName(), 'admin.frags') ?: 'active' }}">
                                    <a href="{{ route('admin.frags.index') }}">
                                        <i class="fa fa-puzzle-piece"></i> <span>Frags</span>
                                    </a>
                                </li>
                                @foreach(app(\Pterodactyl\Frags\FragManager::class)->adminMenu($adminCan) as $fragMenuItem)
                                    <li class="{{ request()->is($fragMenuItem['path'] . '*') ? 'active' : '' }}">
                                        <a href="{{ route($fragMenuItem['route'], $fragMenuItem['params']) }}">
                                            <i class="fa {{ $fragMenuItem['icon'] }}"></i> <span>{{ $fragMenuItem['label'] }}</span>
                                        </a>
                                    </li>
                                @endforeach
                            @endif
                        @endif
                    </ul>
                </section>
            </aside>
            <div class="content-wrapper">
                <section class="content-header">
                    @yield('content-header')
                </section>
                <section class="content">
                    <div class="row">
                        <div class="col-xs-12">
                            @if (count($errors) > 0)
                                <div class="alert alert-danger">
                                    There was an error validating the data provided.<br><br>
                                    <ul>
                                        @foreach ($errors->all() as $error)
                                            <li>{{ $error }}</li>
                                        @endforeach
                                    </ul>
                                </div>
                            @endif
                            @foreach (Alert::getMessages() as $type => $messages)
                                @foreach ($messages as $message)
                                    <div class="alert alert-{{ $type }} alert-dismissable" role="alert">
                                        {{ $message }}
                                    </div>
                                @endforeach
                            @endforeach
                        </div>
                    </div>
                    @yield('content')
                </section>
            </div>
            <footer class="main-footer">
                <div class="pull-right small text-gray" style="margin-right:10px;margin-top:-7px;">
                    <strong><i class="fa fa-fw {{ $appIsGit ? 'fa-git-square' : 'fa-code-fork' }}"></i></strong> {{ $appVersion }}<br />
                    <strong><i class="fa fa-fw fa-clock-o"></i></strong> {{ round(microtime(true) - LARAVEL_START, 3) }}s
                </div>
                Copyright &copy; 2015 - {{ date('Y') }} <a href="https://pterodactyl.io/">Pterodactyl Software</a>.
            </footer>
        </div>
        @section('footer-scripts')
            <script src="/js/keyboard.polyfill.js" type="application/javascript"></script>
            <script>keyboardeventKeyPolyfill.polyfill();</script>

            {!! Theme::js('vendor/jquery/jquery.min.js?t={cache-version}') !!}
            {!! Theme::js('vendor/sweetalert/sweetalert.min.js?t={cache-version}') !!}
            {!! Theme::js('vendor/bootstrap/bootstrap.min.js?t={cache-version}') !!}
            {!! Theme::js('vendor/slimscroll/jquery.slimscroll.min.js?t={cache-version}') !!}
            {!! Theme::js('vendor/adminlte/app.min.js?t={cache-version}') !!}
            {!! Theme::js('vendor/bootstrap-notify/bootstrap-notify.min.js?t={cache-version}') !!}
            {!! Theme::js('vendor/select2/select2.full.min.js?t={cache-version}') !!}
            {!! Theme::js('js/admin/functions.js?t={cache-version}') !!}
            <script src="/js/autocomplete.js" type="application/javascript"></script>

            @if(Auth::user()->root_admin)
                <script>
                    $('#logoutButton').on('click', function (event) {
                        event.preventDefault();

                        var that = this;
                        swal({
                            title: 'Do you want to log out?',
                            type: 'warning',
                            showCancelButton: true,
                            confirmButtonColor: '#d8c3b8',
                            cancelButtonColor: '#857f75',
                            confirmButtonText: 'Log out'
                        }, function () {
                             $.ajax({
                                type: 'POST',
                                url: '{{ route('auth.logout') }}',
                                data: {
                                    _token: '{{ csrf_token() }}'
                                },complete: function () {
                                    window.location.href = '{{route('auth.login')}}';
                                }
                        });
                    });
                });
                </script>
            @endif

            <script>
                $(function () {
                    $('[data-toggle="tooltip"]').tooltip();
                })
            </script>
        @show
        @fragsScripts
        @fragsAdminBodyEnd
        @fragsBodyEnd
    </body>
</html>
