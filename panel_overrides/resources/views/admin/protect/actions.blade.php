@extends('layouts.admin')

@section('title')
    Action Ledger
@endsection

@section('content-header')
    <h1>Action Ledger<small>Every quarantine, restore, suspension, and ban in one append-only trail.</small></h1>
    <ol class="breadcrumb">
        <li><a href="{{ route('admin.servers') }}">Admin</a></li>
        <li><a href="{{ route('admin.protect') }}">Protect</a></li>
        <li class="active">Actions</li>
    </ol>
@endsection

@section('content')
@include('admin.protect.partials.styles')
<div class="pp-theme">
@include('admin.protect.partials.tabs', ['active' => 'actions'])

    @if(!$hasLedgerTable)
        <div class="alert alert-warning">Action ledger table is missing. Run <code>php artisan migrate --force</code> in the panel directory.</div>
    @else
        <div class="row">
            <div class="col-md-4">
                <div class="box box-default">
                    <div class="box-header with-border"><h3 class="box-title">Chain Check</h3></div>
                    <div class="box-body">
                        <p>
                            <span class="label {{ $chain['ok'] ? 'label-success' : 'label-danger' }}">
                                {{ $chain['ok'] ? 'INTACT' : 'BROKEN' }}
                            </span>
                            <span class="text-muted">{{ (int) $chain['checked'] }} entries checked</span>
                        </p>
                        @if(!$chain['ok'])
                            <p class="text-danger">First broken action: <code>{{ $chain['broken_at'] }}</code></p>
                        @endif
                        <p class="text-muted">The chain links each entry to the one before it. A broken link means the table was edited outside Danex.</p>
                    </div>
                </div>
            </div>
            <div class="col-md-8">
                <div class="box box-default">
                    <div class="box-header with-border"><h3 class="box-title">Filter</h3></div>
                    <div class="box-body">
                        <form method="GET" action="{{ route('admin.protect.actions') }}" class="form-inline">
                            <div class="form-group">
                                <label for="action-q">Search</label>
                                <input id="action-q" class="form-control" type="text" name="q" value="{{ request('q') }}" placeholder="file, UUID, action ID, reason" />
                            </div>
                            <div class="form-group" style="margin-left:10px;">
                                <label for="action-type">Type</label>
                                <select id="action-type" class="form-control" name="type">
                                    <option value="">all</option>
                                    @foreach(['quarantine', 'restore', 'suspend', 'ban', 'firewall'] as $type)
                                        <option value="{{ $type }}" @if(request('type') === $type) selected @endif>{{ $type }}</option>
                                    @endforeach
                                </select>
                            </div>
                            <div class="form-group" style="margin-left:10px;">
                                <label for="action-status">Status</label>
                                <select id="action-status" class="form-control" name="status">
                                    <option value="">all</option>
                                    @foreach(['applied', 'reversed', 'expired', 'failed'] as $status)
                                        <option value="{{ $status }}" @if(request('status') === $status) selected @endif>{{ $status }}</option>
                                    @endforeach
                                </select>
                            </div>
                            <button type="submit" class="btn btn-primary" style="margin-left:10px;">Apply</button>
                        </form>
                    </div>
                </div>
            </div>
        </div>

        <div class="box box-default">
            <div class="box-header with-border"><h3 class="box-title">Recent Actions</h3></div>
            <div class="box-body table-responsive">
                <table class="table table-bordered table-hover pp-table">
                    <thead>
                    <tr>
                        <th>Action</th>
                        <th>Type</th>
                        <th>Status</th>
                        <th>Server</th>
                        <th>File</th>
                        <th>Reason</th>
                        <th>When</th>
                        <th>Restore</th>
                    </tr>
                    </thead>
                    <tbody>
                    @forelse($entries as $entry)
                        @php $isReversed = isset($reversedActionIds[$entry->action_id]); @endphp
                        <tr>
                            <td><code>{{ $entry->action_id }}</code></td>
                            <td>{{ $entry->action_type }}@if($entry->reverses_action_id)<br /><small class="text-muted">reverses {{ $entry->reverses_action_id }}</small>@endif</td>
                            <td><span class="label {{ $isReversed || $entry->status === 'reversed' ? 'label-success' : ($entry->status === 'applied' ? 'label-warning' : 'label-danger') }}">{{ $isReversed ? 'reversed' : $entry->status }}</span></td>
                            <td>
                                {{ $entry->server_uuid ?: '-' }}
                                @if($entry->server_id)<br /><small class="text-muted">id {{ $entry->server_id }}</small>@endif
                            </td>
                            <td>
                                <span class="pp-event-detail">{{ $entry->file_name ?: '-' }}</span>
                                @if($entry->source_path)<br /><small class="text-muted">{{ $entry->source_path }}</small>@endif
                            </td>
                            <td><span class="pp-event-detail">{{ $entry->reason ?: '-' }}</span></td>
                            <td>{{ optional($entry->created_at)->toDateTimeString() ?: '-' }}</td>
                            <td>
                                @if(in_array($entry->action_type, ['quarantine', 'suspend'], true) && $entry->status === 'applied' && !$entry->reverses_action_id && !$isReversed)
                                    <form method="POST" action="{{ route('admin.protect.actions.restore') }}">
                                        @csrf
                                        <input type="hidden" name="protect_token" value="{{ $postProtectToken }}" />
                                        <input type="hidden" name="action_id" value="{{ $entry->action_id }}" />
                                        <input class="form-control" type="text" name="reason" placeholder="Why reverse this?" minlength="10" maxlength="500" required />
                                        <input class="form-control" type="text" name="confirm" placeholder="Type {{ $entry->action_id }}" style="margin-top:6px;" required />
                                        <button type="submit" class="btn btn-warning" style="margin-top:6px;">{{ $entry->action_type === 'suspend' ? 'Unsuspend Server' : 'Restore File' }}</button>
                                    </form>
                                @else
                                    <span class="text-muted">-</span>
                                @endif
                            </td>
                        </tr>
                    @empty
                        <tr><td colspan="8" class="text-muted">No ledger entries yet. The guard writes them as it quarantines files.</td></tr>
                    @endforelse
                    </tbody>
                </table>
            </div>
        </div>
    @endif
</div>
@endsection
