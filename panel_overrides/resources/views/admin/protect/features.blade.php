@extends('layouts.admin')

@section('title')
    Feature Pack
@endsection

@section('content-header')
    <h1>Feature Pack<small>64 small tools with one safe command surface.</small></h1>
    <ol class="breadcrumb">
        <li><a href="{{ route('admin.servers') }}">Admin</a></li>
        <li><a href="{{ route('admin.protect') }}">Protect</a></li>
        <li class="active">Feature Pack</li>
    </ol>
@endsection

@section('content')
@include('admin.protect.partials.styles')
<div class="pp-theme">
@include('admin.protect.partials.tabs', ['active' => 'features'])

    <div class="row">
        <div class="col-md-12">
            <div class="box box-default">
                <div class="box-header with-border">
                    <h3 class="box-title">Command surface</h3>
                    <span class="label label-default">{{ $pack['count'] }} commands</span>
                </div>
                <div class="box-body">
                    <p class="text-muted">Every command is plan-first. Mutating commands do nothing until <code>--apply</code> is passed.</p>
                    <pre>python3 scripts/danex_features.py list
python3 scripts/danex_features.py freeze --action status
python3 scripts/danex_features.py snapshot --input /path/to/server --output /path/to/snapshot.tar.gz</pre>
                    <p class="text-muted">Manifest: <code>{{ $pack['source'] ?: 'feature-pack.json not found' }}</code></p>
                </div>
            </div>
        </div>
    </div>

    @forelse($pack['categories'] as $category => $features)
        <div class="row">
            <div class="col-md-12">
                <div class="box box-default">
                    <div class="box-header with-border"><h3 class="box-title">{{ $category }}</h3></div>
                    <div class="box-body table-responsive">
                        <table class="table table-condensed pp-table">
                            <thead><tr><th>Command</th><th>Name</th><th>What it does</th><th>Mode</th></tr></thead>
                            <tbody>
                            @foreach($features as $feature)
                                <tr>
                                    <td><code>{{ $feature['id'] ?? '' }}</code></td>
                                    <td>{{ $feature['name'] ?? '' }}</td>
                                    <td>{{ $feature['description'] ?? '' }}</td>
                                    <td><span class="label label-default">{{ $feature['mode'] ?? 'cli' }}</span></td>
                                </tr>
                            @endforeach
                            </tbody>
                        </table>
                    </div>
                </div>
            </div>
        </div>
    @empty
        <div class="alert alert-warning">The feature manifest is missing. Re-run setup or restore <code>feature-pack.json</code>.</div>
    @endforelse
</div>
@endsection
