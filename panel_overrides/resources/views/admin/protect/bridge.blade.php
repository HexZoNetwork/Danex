@extends('layouts.admin')

@section('title')
    Panel Bridge
@endsection

@section('content-header')
    <h1>Panel Bridge<small>How Danex runs on this Pterodactyl version.</small></h1>
    <ol class="breadcrumb">
        <li><a href="{{ route('admin.servers') }}">Admin</a></li>
        <li><a href="{{ route('admin.protect') }}">Protect</a></li>
        <li class="active">Panel Bridge</li>
    </ol>
@endsection

@section('content')
@include('admin.protect.partials.styles')
<div class="pp-theme">
@include('admin.protect.partials.tabs', ['active' => 'bridge'])

    <div class="row">
        <div class="col-md-5">
            <div class="box box-default">
                <div class="box-header with-border"><h3 class="box-title">Runtime</h3></div>
                <div class="box-body">
                    <table class="table table-condensed pp-table">
                        <tbody>
                        <tr><th>Panel version</th><td><code>{{ $health['panel_version'] }}</code></td></tr>
                        <tr><th>Mode</th><td><span class="label {{ $health['mode'] === 'unsupported' ? 'label-danger' : 'label-success' }}">{{ $health['mode'] }}</span></td></tr>
                        <tr><th>Manifest</th><td>{{ $health['manifest_path'] ?: 'not found' }}</td></tr>
                        <tr><th>Extension ID</th><td>{{ $health['manifest']['id'] ?? '-' }}</td></tr>
                        <tr><th>Extension version</th><td>{{ $health['manifest']['version'] ?? '-' }}</td></tr>
                        </tbody>
                    </table>
                    @if($health['mode'] === 'legacy-overrides')
                        <p class="text-muted">This panel uses the 1.x override layout. Danex copies its files into the panel tree, so the bridge manifest is informational only.</p>
                    @elseif($health['mode'] === 'extension-bridge')
                        <p class="text-muted">This panel is 2.x. Danex should be loaded through the extension manifest instead of file overrides.</p>
                    @else
                        <p class="text-danger">The panel is 2.x but the Danex extension manifest is missing. Re-run setup or restore <code>pterodactyl-extension.json</code>.</p>
                    @endif
                </div>
            </div>
        </div>
        <div class="col-md-7">
            <div class="box box-default">
                <div class="box-header with-border"><h3 class="box-title">Capabilities</h3></div>
                <div class="box-body table-responsive">
                    <table class="table table-bordered pp-table">
                        <thead><tr><th>Capability</th><th>State</th></tr></thead>
                        <tbody>
                        @foreach($health['capabilities'] as $capability => $state)
                            <tr>
                                <td>{{ $capability }}</td>
                                <td><span class="label {{ $state === 'unavailable' ? 'label-danger' : ($state === 'legacy' ? 'label-warning' : 'label-success') }}">{{ $state }}</span></td>
                            </tr>
                        @endforeach
                        </tbody>
                    </table>
                </div>
            </div>
        </div>
    </div>
</div>
@endsection
