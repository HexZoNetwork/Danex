@extends('layouts.admin')

@section('title')
    Roles: {{ $role->name }}
@endsection

@section('content-header')
    <h1>{{ $role->name }}<small>#{{ $role->id }} &middot; {{ $role->alias }} &middot; rank {{ $role->rank }} &middot; {{ $role->users_count }} {{ \Illuminate\Support\Str::plural('member', $role->users_count) }}</small></h1>
    <ol class="breadcrumb">
        <li><a href="{{ route('admin.index') }}">Admin</a></li>
        <li><a href="{{ route('admin.roles') }}">Roles</a></li>
        <li class="active">{{ $role->name }}</li>
    </ol>
@endsection

@section('content')
<form action="{{ route('admin.roles.update', $role->id) }}" method="POST" id="roleForm">
    {!! csrf_field() !!}
    {!! method_field('PATCH') !!}
    <div class="box box-primary">
        <div class="box-body">
            <div class="row">
                <div class="col-sm-4 form-group">
                    <label for="roleName" class="control-label">Name</label>
                    <input type="text" id="roleName" name="name" class="form-control" maxlength="64" value="{{ old('name', $role->name) }}" @disabled(!$canEdit) required>
                </div>
                <div class="col-sm-4 form-group">
                    <label class="control-label">ID and alias</label>
                    <p class="form-control-static"><code>#{{ $role->id }}</code> <code>{{ $role->alias }}</code></p>
                    <p class="help-block">The id and alias never change. Roles reference each other and their API keys by them.</p>
                </div>
                <div class="col-sm-4 form-group">
                    <label class="control-label">Rank and parent</label>
                    <p class="form-control-static">
                        {{ $role->rank }}
                        @if ($role->parent)
                            &middot; below
                            @if (\Pterodactyl\Roles\Staff::canViewRole(auth()->user(), $role->parent))
                                <a href="{{ route('admin.roles.view', $role->parent_id) }}">{{ $role->parent->name }}</a>
                            @else
                                {{ $role->parent->name }}
                            @endif
                        @else
                            &middot; no parent
                        @endif
                    </p>
                    <p class="help-block">A role only manages subroles ranked strictly below it. {{ $role->children_count }} {{ \Illuminate\Support\Str::plural('subrole', $role->children_count) }}.</p>
                </div>
            </div>
        </div>
    </div>

    @include('admin.roles._permissions', [
        'checked' => $role->permissions,
        'grantable' => $grantable,
        'disabled' => !$canEdit || $role->isProtected(),
        'protected' => $role->isProtected(),
    ])

    <div class="box roles-save">
        <div class="box-footer">
            <a href="{{ route('admin.roles') }}" class="btn btn-default">Back to roles</a>
            @if ($canEdit)
                <button type="submit" class="btn btn-primary pull-right">Save role</button>
            @endif
        </div>
    </div>
</form>

@if ($canDelete)
    <form action="{{ route('admin.roles.destroy', $role->id) }}" method="POST" onsubmit="return confirm('Delete {{ $role->name }}? This cannot be undone.');">
        {!! csrf_field() !!}
        {!! method_field('DELETE') !!}
        <button type="submit" class="btn btn-danger btn-sm"><i class="fa fa-trash"></i> Delete role</button>
    </form>
@endif
@endsection

@section('footer-scripts')
    @parent
    <script>
        (function () {
            var form = $('#roleForm');
            var boxes = form.find('input[name="permissions[]"]');

            function refresh() {
                form.find('.roles-group').each(function () {
                    var own = $(this).find('input[name="permissions[]"]');
                    var on = own.filter(':checked').length;
                    var toggle = $(this).find('.roles-group-toggle')[0];
                    toggle.checked = on === own.length;
                    toggle.indeterminate = on > 0 && on < own.length;
                    $(this).find('.roles-group-count').text(on + '/' + own.length);
                });
                $('#permCount').text('(' + boxes.filter(':checked').length + ' of ' + boxes.length + ')');
            }

            form.on('change', 'input[name="permissions[]"]', refresh);
            form.on('change', '.roles-group-toggle', function () {
                $(this).closest('.roles-group').find('input[name="permissions[]"]:visible').prop('checked', this.checked);
                refresh();
            });
            form.find('[data-all]').on('click', function () {
                boxes.filter(':visible').prop('checked', $(this).data('all') === 1);
                refresh();
            });
            $('#permFilter').on('input', function () {
                var q = this.value.trim().toLowerCase();
                form.find('.roles-group').each(function () {
                    var hits = $(this).find('.roles-perm[data-search]').each(function () {
                        $(this).toggle(!q || $(this).data('search').indexOf(q) !== -1);
                    }).filter(':visible').length;
                    $(this).toggle(hits > 0);
                });
            });
            refresh();
        })();
    </script>
@endsection
