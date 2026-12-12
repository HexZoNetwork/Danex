@extends('layouts.admin')

@section('title')
    Application API
@endsection

@section('content-header')
    <h1>Application API<small>Create a new application API key.</small></h1>
    <ol class="breadcrumb">
        <li><a href="{{ route('admin.index') }}">Admin</a></li>
        <li><a href="{{ route('admin.api.index') }}">Application API</a></li>
        <li class="active">New Credentials</li>
    </ol>
@endsection

@section('content')
    <div class="row">
        <form method="POST" action="{{ route('admin.api.new') }}">
            <div class="col-sm-8 col-xs-12">
                <div class="box box-primary">
                    <div class="box-header with-border">
                        <h3 class="box-title">Role permissions</h3>
                        <div class="box-tools">
                            <div class="btn-group">
                                <button type="button" class="btn btn-sm btn-default" id="btn-role">Role default</button>
                                <button type="button" class="btn btn-sm btn-default" id="btn-read">Read All</button>
                                <button type="button" class="btn btn-sm btn-default" id="btn-rw">Read &amp; Write All</button>
                                <button type="button" class="btn btn-sm btn-default" id="btn-none">None All</button>
                            </div>
                        </div>
                    </div>
                    <div class="box-body">
                        @if ($administrator)
                            <div class="checkbox">
                                <label>
                                    <input type="checkbox" name="administrator" value="1" id="administratorToggle">
                                    <strong>Administrator access</strong> &mdash; grant every resource Read &amp; Write.
                                </label>
                            </div>
                            <p class="text-muted">You are {{ $role?->name ?? 'a root admin' }}. Without this box the key is limited to your role; with it the key is an administrator key.</p>
                        @else
                            <p class="text-muted">
                                This key inherits the maximum permissions of your role
                                @if ($role)
                                    <strong>{{ $role->name }}</strong> (<code>{{ $role->alias }}</code>)
                                @endif
                                . You can lower them, not raise them.
                            </p>
                        @endif
                    </div>
                    <div class="box-body table-responsive no-padding">
                        <table class="table table-hover" style="min-width: 650px;">
                            <thead>
                                <tr>
                                    <th style="padding-left: 15px;">Resource</th>
                                    <th class="text-center">Read</th>
                                    <th class="text-center">Read &amp; Write</th>
                                    <th class="text-center">None</th>
                                </tr>
                            </thead>
                            <tbody>
                                @foreach ($resources as $resource => $max)
                                    @php($readable = ($max & $permissions['r']) === $permissions['r'])
                                    @php($writable = ($max & $permissions['rw']) === $permissions['rw'])
                                    <tr>
                                        <td class="strong" style="vertical-align: middle; padding-left: 15px;">
                                            {{ ucwords(str_replace('_', ' ', $resource)) }}
                                        </td>
                                        <td class="text-center" style="vertical-align: middle;">
                                            <div class="radio radio-primary" style="margin: 0;">
                                                <input type="radio" id="r_{{ $resource }}" name="r_{{ $resource }}" value="{{ $permissions['r'] }}" @checked($readable && !$writable) @disabled(!$readable)>
                                                <label for="r_{{ $resource }}">Read</label>
                                            </div>
                                        </td>
                                        <td class="text-center" style="vertical-align: middle;">
                                            <div class="radio radio-primary" style="margin: 0;">
                                                <input type="radio" id="rw_{{ $resource }}" name="r_{{ $resource }}" value="{{ $permissions['rw'] }}" @checked($writable) @disabled(!$writable)>
                                                <label for="rw_{{ $resource }}">Read &amp; Write</label>
                                            </div>
                                        </td>
                                        <td class="text-center" style="vertical-align: middle;">
                                            <div class="radio" style="margin: 0;">
                                                <input type="radio" id="n_{{ $resource }}" name="r_{{ $resource }}" value="{{ $permissions['n'] }}" @checked(!$readable && !$writable)>
                                                <label for="n_{{ $resource }}">None</label>
                                            </div>
                                        </td>
                                    </tr>
                                @endforeach
                            </tbody>
                        </table>
                    </div>
                </div>
            </div>
            <div class="col-sm-4 col-xs-12">
                <div class="box box-primary">
                    <div class="box-body">
                        <div class="form-group">
                            <label class="control-label" for="memoField">Description <span class="field-required"></span></label>
                            <input id="memoField" type="text" name="memo" class="form-control">
                        </div>
                        <p class="text-muted">Once you have created this key you cannot change its permissions. Create a new key if you need different access.</p>
                    </div>
                    <div class="box-footer">
                        {{ csrf_field() }}
                        <button type="submit" class="btn btn-success btn-sm pull-right">Create Credentials</button>
                    </div>
                </div>
            </div>
        </form>
    </div>
@endsection

@section('footer-scripts')
    @parent
    <script>
        $(document).ready(function () {
            var rows = $('table tbody tr');

            function pick(idPrefix) {
                rows.each(function () {
                    $(this).find('input[type="radio"][id^="' + idPrefix + '"]').prop('checked', true);
                });
            }

            $('#btn-role').click(function (e) {
                e.preventDefault();
                $('#administratorToggle').prop('checked', false);
                rows.each(function () {
                    var rw = $(this).find('input[id^="rw_"]');
                    var r = $(this).find('input[id^="r_"]');
                    var none = $(this).find('input[id^="n_"]');
                    if (!rw.prop('disabled')) {
                        rw.prop('checked', true);
                    } else if (!r.prop('disabled')) {
                        r.prop('checked', true);
                    } else {
                        none.prop('checked', true);
                    }
                });
            });

            $('#btn-read').click(function (e) {
                e.preventDefault();
                $('#administratorToggle').prop('checked', false);
                rows.each(function () {
                    var r = $(this).find('input[id^="r_"]');
                    if (r.prop('disabled')) return;
                    r.prop('checked', true);
                });
            });

            $('#btn-rw').click(function (e) {
                e.preventDefault();
                $('#administratorToggle').prop('checked', true);
                rows.each(function () {
                    var rw = $(this).find('input[id^="rw_"]');
                    if (!rw.prop('disabled')) rw.prop('checked', true);
                });
            });

            $('#btn-none').click(function (e) {
                e.preventDefault();
                $('#administratorToggle').prop('checked', false);
                pick('n_');
            });

            $('#administratorToggle').on('change', function () {
                if (this.checked) {
                    rows.each(function () {
                        var rw = $(this).find('input[id^="rw_"]');
                        if (!rw.prop('disabled')) rw.prop('checked', true);
                    });
                }
            });
        });
    </script>
@endsection
