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
    </style>
    <div class="row">
        <div class="col-md-8">
            @forelse($frags as $frag)
                <div class="box box-primary">
                    <div class="box-header with-border">
                        <h3 class="box-title">
                            {{ $frag->name() }}
                            <small>v{{ $frag->version() }}</small>
                        </h3>
                        <div class="box-tools">
                            <span class="label label-{{ $frag->enabled ? 'success' : 'default' }}">{{ $frag->enabled ? 'Enabled' : 'Disabled' }}</span>
                            <span class="label label-info">{{ ucfirst($frag->type()) }}</span>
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
                        <div class="btn-group" style="display: flex; align-items: center; gap: 8px; flex-wrap: wrap;">
                            @if($adminCan('frags.manage'))
                                <form action="{{ route('admin.frags.toggle', $frag->id) }}" method="POST" style="display:inline; margin: 0;">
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
                            @if($adminCan('frags.manage'))
                                <form action="{{ route('admin.frags.destroy', $frag->id) }}" method="POST" style="display:inline" onsubmit="return confirm('Remove this Frag?');">
                                    @csrf
                                    @method('DELETE')
                                    <button type="submit" class="btn btn-xs btn-danger">Remove</button>
                                </form>
                            @endif
                        </div>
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
                            <input type="file" name="frag" accept=".zip" required>
                        </div>
                        <div class="box-footer">
                            <button type="submit" class="btn btn-success">Upload Frag</button>
                        </div>
                    </form>
                </div>
            @endif
            <div class="box box-default">
                <div class="box-header with-border">
                    <h3 class="box-title">Frag layout</h3>
                </div>
                <div class="box-body">
                    <p>Frags live in <code>{{ base_path('frags') }}</code>. Themes add CSS, security Frags add response headers, and tools or plugins may boot PHP from <code>boot.php</code>.</p>
                    <p class="text-muted">State is stored in <code>storage/app/frags</code>.</p>
                </div>
            </div>
        </div>
    </div>
@endsection
