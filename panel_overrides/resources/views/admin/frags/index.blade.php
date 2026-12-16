@extends('layouts.admin')

@php($adminCan = fn (...$permissions) => Auth::user()->root_admin || \Pterodactyl\Roles\Staff::can(Auth::user(), ...$permissions))

@section('title', 'Frags')

@section('content-header')
    <h1>Frags<small>Make Danex do more.</small></h1>
    <ol class="breadcrumb">
        <li><a href="{{ route('admin.index') }}">Admin</a></li>
        <li class="active">Frags</li>
    </ol>
@endsection

@section('content')
    <style>
        .frag-toggle { display: inline-flex; align-items: center; gap: 9px; margin: 0; cursor: pointer; vertical-align: middle; }
        .frag-toggle input { position: absolute; width: 1px; height: 1px; opacity: 0; pointer-events: none; }
        .frag-toggle .frag-track { position: relative; display: inline-block; width: 46px; height: 24px; border-radius: 999px; background: #3a3733; border: 1px solid rgba(242, 238, 230, 0.22); transition: background .16s ease, border-color .16s ease; }
        .frag-toggle .frag-thumb { position: absolute; top: 2px; left: 2px; width: 18px; height: 18px; border-radius: 50%; background: #f2eee6; box-shadow: 0 1px 4px rgba(0, 0, 0, .45); transition: transform .16s ease; }
        .frag-toggle input:checked + .frag-track { background: #2f9e63; border-color: #38b674; }
        .frag-toggle input:checked + .frag-track .frag-thumb { transform: translateX(22px); }
        .frag-toggle input:focus-visible + .frag-track { outline: 2px solid #7cd8ff; outline-offset: 2px; }
        .frag-toggle input:disabled + .frag-track { opacity: .5; }
        .frag-toggle .frag-state { font-size: 12px; color: #b0aaa0; min-width: 58px; }
        .frag-toggle:hover .frag-track { border-color: rgba(242, 238, 230, 0.45); }
        .frag-meta { display: flex; flex-wrap: wrap; gap: 6px; align-items: center; margin: 8px 0; }
        .frag-meta .label { font-size: 11px; }
        .frag-actions { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
        .frag-actions form { margin: 0; }
        .frag-actions .btn { display: inline-flex; align-items: center; min-height: 34px; padding: 5px 10px; }
        .frag-file { display: block; margin-top: 10px; }
        .frag-file summary { cursor: pointer; list-style: none; display: inline-flex; align-items: center; gap: 8px; min-height: 36px; padding: 6px 12px; border: 1px solid rgba(242, 238, 230, 0.18); border-radius: 6px; color: #b8b1a6; font-size: 12px; user-select: none; }
        .frag-file summary::-webkit-details-marker { display: none; }
        .frag-file summary::after { content: '+'; margin-left: 4px; color: #857f75; }
        .frag-file[open] summary::after { content: '−'; }
        .frag-file summary:hover { border-color: rgba(242, 238, 230, 0.38); color: #f2eee6; }
        .frag-update { display: flex; flex-wrap: wrap; gap: 8px; align-items: center; margin-top: 8px; max-width: 440px; }
        .frag-update input[type=file] { flex: 1 1 100%; width: 100%; max-width: 100%; min-width: 0; min-height: 42px; padding: 9px 10px; border: 1px solid rgba(242, 238, 230, 0.18); border-radius: 6px; background: #1b1916; color: #e9e4da; }
        .frag-update .btn { width: 100%; min-height: 42px; }
        .frag-error-list { margin: 0; padding-left: 18px; }
        .frag-error-list li { margin-bottom: 4px; overflow-wrap: anywhere; }
        @media (max-width: 767px) {
            .frag-actions { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 8px; align-items: stretch; }
            .frag-actions > form { width: 100%; }
            .frag-actions .btn { width: 100%; justify-content: center; min-height: 42px; padding: 8px 10px; font-size: 12px; }
            .frag-actions .frag-remove { grid-column: 1 / -1; }
            .frag-toggle { width: 100%; justify-content: center; min-height: 42px; padding: 0 4px; }
            .frag-toggle .frag-state { min-width: 0; }
            .frag-file { width: 100%; }
            .frag-file summary { display: flex; width: 100%; justify-content: space-between; min-height: 42px; }
            .box-body { padding: 12px; }
            .box-body input[type=file] { width: 100%; max-width: 100%; min-height: 42px; }
            .box-header .box-tools { position: static; float: none; margin-top: 6px; white-space: normal; }
            .frag-meta { gap: 4px; }
        }
    </style>

    @if($safeMode)
        <div class="alert alert-warning">
            <strong>Frag safe mode is active.</strong> No Frags are loaded, enabled, or executed. Disable safe mode to restore normal Frag behavior.
        </div>
    @endif

    <div class="row">
        <div class="col-md-8">
            @forelse($frags as $frag)
                @php($signature = $signatures[$frag->id] ?? ['status' => 'unknown', 'warnings' => [], 'errors' => []])
                @php($update = $updates[$frag->id] ?? null)
                <div class="box box-primary">
                    <div class="box-header with-border">
                        <h3 class="box-title">
                            {{ $frag->name() }}
                            <small>v{{ $frag->version() }}</small>
                        </h3>
                        <div class="box-tools">
                            <span class="label label-{{ $frag->enabled ? 'success' : 'default' }}">{{ $frag->enabled ? 'Enabled' : 'Disabled' }}</span>
                            <span class="label label-info">{{ ucfirst($frag->type()) }}</span>
                            <span class="label label-{{ $signature['status'] === 'valid' ? 'success' : ($signature['status'] === 'invalid' ? 'danger' : 'warning') }}">{{ ucfirst($signature['status']) }}</span>
                        </div>
                    </div>
                    <div class="box-body">
                        <p>{{ $frag->description() ?: 'No description provided.' }}</p>
                        <p class="text-muted">
                            <code>{{ $frag->id }}</code>
                            @if($frag->author())
                                by {{ $frag->author() }}
                            @endif
                        </p>
                        <div class="frag-meta">
                            <span class="label label-default">schema v{{ $frag->schemaVersion() }}</span>
                            @if($frag->homepage())
                                <a href="{{ $frag->homepage() }}" target="_blank" rel="noopener noreferrer">Homepage</a>
                            @endif
                            @if($frag->requires())
                                <span class="text-muted">requires {{ implode(', ', array_keys($frag->requires())) }}</span>
                            @endif
                            @if($update)
                                <span class="label label-warning">v{{ $update['version'] ?? 'new' }} available</span>
                            @endif
                            @if(count($backups[$frag->id] ?? []) > 0)
                                <span class="label label-default">{{ count($backups[$frag->id]) }} backup(s)</span>
                            @endif
                        </div>

                        @if($signature['status'] === 'invalid')
                            <div class="alert alert-danger">
                                <ul class="frag-error-list">
                                    @foreach($signature['errors'] as $signatureError)
                                        <li>{{ $signatureError }}</li>
                                    @endforeach
                                </ul>
                            </div>
                        @elseif($signature['status'] === 'unknown' && !empty($signature['warnings']))
                            <div class="alert alert-warning">
                                <ul class="frag-error-list">
                                    @foreach($signature['warnings'] as $signatureWarning)
                                        <li>{{ $signatureWarning }}</li>
                                    @endforeach
                                </ul>
                            </div>
                        @endif

                        <div class="frag-actions">
                            @if($adminCan('frags.manage'))
                                <form action="{{ route('admin.frags.toggle', $frag->id) }}" method="POST">
                                    @csrf
                                    <label class="frag-toggle">
                                        <input type="checkbox" onchange="this.form.submit()" @checked($frag->enabled) aria-label="{{ $frag->enabled ? 'Disable' : 'Enable' }} {{ $frag->name() }}">
                                        <span class="frag-track"><span class="frag-thumb"></span></span>
                                        <span class="frag-state">{{ $frag->enabled ? 'On' : 'Off' }}</span>
                                    </label>
                                </form>
                                <a href="{{ route('admin.frags.settings', $frag->id) }}" class="btn btn-xs btn-default">Settings</a>
                            @endif
                            @if($frag->hasAdminPage() && $frag->enabled)
                                <a href="{{ route('admin.frags.tool', $frag->id) }}" class="btn btn-xs btn-primary">Open</a>
                            @endif
                            @if($adminCan('frags.view'))
                                <a href="{{ route('admin.frags.export', $frag->id) }}" class="btn btn-xs btn-default">Export</a>
                            @endif
                            @if($adminCan('frags.manage'))
                                @if($update)
                                    <form action="{{ route('admin.frags.registry.install', $frag->id) }}" method="POST" onsubmit="return confirm('Install registry update for {{ $frag->name() }}?');">
                                        @csrf
                                        <button type="submit" class="btn btn-xs btn-warning">Update from registry</button>
                                    </form>
                                @endif
                                @if(count($backups[$frag->id] ?? []) > 0)
                                    <form action="{{ route('admin.frags.rollback', $frag->id) }}" method="POST" onsubmit="return confirm('Roll back {{ $frag->name() }} to the previous backup?');">
                                        @csrf
                                        <button type="submit" class="btn btn-xs btn-default">Rollback</button>
                                    </form>
                                @endif
                                <form action="{{ route('admin.frags.destroy', $frag->id) }}" method="POST" class="frag-remove" onsubmit="return confirm('Remove this Frag?');">
                                    @csrf
                                    @method('DELETE')
                                    <button type="submit" class="btn btn-xs btn-danger">Remove</button>
                                </form>
                            @endif
                        </div>

                        @if($adminCan('frags.manage'))
                            <details class="frag-file">
                                <summary>Replace ZIP</summary>
                                <form action="{{ route('admin.frags.update', $frag->id) }}" method="POST" enctype="multipart/form-data" class="frag-update">
                                    @csrf
                                    <input type="file" name="frag" accept=".zip" required aria-label="Frag ZIP update">
                                    <button type="submit" class="btn btn-default" onclick="return confirm('Update this Frag from the selected ZIP?');">Upload update</button>
                                </form>
                            </details>
                        @endif
                    </div>
                </div>
            @empty
                <div class="box box-default">
                    <div class="box-body">
                        <p>No Frags installed. Upload a Frag bundle to begin.</p>
                    </div>
                </div>
            @endforelse

            @foreach($errors as $error)
                <div class="alert alert-warning">{{ $error }}</div>
            @endforeach

            @if(!empty($runtimeErrors))
                <div class="box box-danger">
                    <div class="box-header with-border">
                        <h3 class="box-title">Recent runtime errors</h3>
                    </div>
                    <div class="box-body">
                        <ul class="frag-error-list">
                            @foreach(array_slice($runtimeErrors, 0, 8) as $runtimeError)
                                <li>
                                    <code>{{ $runtimeError['frag'] ?? 'unknown' }}</code>
                                    <strong>{{ $runtimeError['area'] ?? 'runtime' }}</strong>:
                                    {{ $runtimeError['error'] ?? 'Unknown error' }}
                                    <small class="text-muted">{{ $runtimeError['at'] ?? '' }}</small>
                                </li>
                            @endforeach
                        </ul>
                    </div>
                </div>
            @endif
        </div>
        <div class="col-md-4">
            @if($adminCan('frags.manage'))
                <div class="box box-success">
                    <div class="box-header with-border">
                        <h3 class="box-title">Install a Frag</h3>
                    </div>
                    <form action="{{ route('admin.frags.upload') }}" method="POST" enctype="multipart/form-data">
                        @csrf
                        <div class="box-body">
                            <p class="text-muted">Upload a ZIP containing a <code>frag.json</code> manifest.</p>
                            <input type="file" name="frag" accept=".zip" required aria-label="Frag ZIP file">
                        </div>
                        <div class="box-footer">
                            <button type="submit" class="btn btn-success">Upload Frag</button>
                        </div>
                    </form>
                </div>

                <div class="box box-default">
                    <div class="box-header with-border">
                        <h3 class="box-title">Maintenance</h3>
                    </div>
                    <div class="box-body">
                        <p>
                            <a href="{{ route('admin.frags.verify') }}" class="btn btn-xs btn-default">Validate installed Frags</a>
                        </p>
                        <form action="{{ route('admin.frags.safe_mode') }}" method="POST" style="margin-bottom: 10px;">
                            @csrf
                            <input type="hidden" name="enabled" value="{{ $safeMode ? '0' : '1' }}">
                            <button type="submit" class="btn btn-xs btn-{{ $safeMode ? 'success' : 'warning' }}">{{ $safeMode ? 'Disable safe mode' : 'Enable safe mode' }}</button>
                        </form>
                        <form action="{{ route('admin.frags.registry.refresh') }}" method="POST">
                            @csrf
                            <button type="submit" class="btn btn-xs btn-default">Refresh Frag registry</button>
                        </form>
                    </div>
                </div>
            @endif

            <div class="box box-default">
                <div class="box-header with-border">
                    <h3 class="box-title">Frag registry</h3>
                </div>
                <div class="box-body">
                    @if(($registry['updatedAt'] ?? null) !== null)
                        <p class="text-muted">Updated {{ $registry['updatedAt'] }}</p>
                    @else
                        <p class="text-muted">No registry index has been downloaded yet.</p>
                    @endif
                    <p class="text-muted">{{ count($registry['frags'] ?? []) }} package(s) indexed.</p>
                    @if(!empty($registry['frags']))
                        <ul style="padding-left: 18px; margin: 0;">
                            @foreach($registry['frags'] as $registryId => $registryEntry)
                                <li>
                                    <code>{{ $registryId }}</code>
                                    @if(is_array($registryEntry) && isset($registryEntry['version']))
                                        <span class="text-muted">v{{ $registryEntry['version'] }}</span>
                                    @endif
                                </li>
                            @endforeach
                        </ul>
                    @endif
                </div>
            </div>

            <div class="box box-default">
                <div class="box-header with-border">
                    <h3 class="box-title">Frag layout</h3>
                </div>
                <div class="box-body">
                    <p>Frags live in <code>{{ base_path('frags') }}</code>. Themes add CSS, security Frags add response headers, and tools or plugins may boot PHP from <code>boot.php</code>.</p>
                    <p class="text-muted">State, backups, audit events, and settings are stored in <code>storage/app/frags</code>.</p>
                    <p class="text-muted">Schema v2 manifests declare explicit capabilities and may ship lifecycle hooks, migrations, client/public routes, and commands.</p>
                </div>
            </div>
        </div>
    </div>
@endsection
