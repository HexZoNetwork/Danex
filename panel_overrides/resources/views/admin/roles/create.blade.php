@extends('layouts.admin')

@section('title')
    New role
@endsection

@section('content-header')
    <h1>New role<small>Create a subrole ranked below your own.</small></h1>
    <ol class="breadcrumb">
        <li><a href="{{ route('admin.index') }}">Admin</a></li>
        <li><a href="{{ route('admin.roles') }}">Roles</a></li>
        <li class="active">New</li>
    </ol>
@endsection

@section('content')
<form action="{{ route('admin.roles.store') }}" method="POST" id="roleForm">
    {!! csrf_field() !!}
    <div class="box box-primary">
        <div class="box-body">
            <div class="row">
                <div class="col-sm-4 form-group">
                    <label for="roleName" class="control-label">Name</label>
                    <input type="text" id="roleName" name="name" class="form-control" maxlength="64" value="{{ old('name') }}" required>
                </div>
                <div class="col-sm-4 form-group">
                    <label for="roleAlias" class="control-label">Alias</label>
                    <input type="text" id="roleAlias" name="alias" class="form-control" maxlength="64" value="{{ old('alias') }}" pattern="[a-z0-9][a-z0-9._-]{1,63}" required>
                    <p class="help-block">Permanent, lowercase handle used by roles and their API keys.</p>
                </div>
                @if ($owner)
                    <div class="col-sm-2 form-group">
                        <label for="roleRank" class="control-label">Rank</label>
                        <input type="number" id="roleRank" name="rank" class="form-control" min="1" max="254" value="{{ old('rank', $rank) }}" required>
                    </div>
                    <div class="col-sm-2 form-group">
                        <label for="roleParent" class="control-label">Parent</label>
                        <select id="roleParent" name="parent_id" class="form-control">
                            <option value="">No parent</option>
                            @foreach ($parents as $parent)
                                <option value="{{ $parent->id }}" @selected((int) old('parent_id') === (int) $parent->id)>{{ $parent->name }} ({{ $parent->alias }})</option>
                            @endforeach
                        </select>
                    </div>
                @else
                    <div class="col-sm-4 form-group">
                        <label class="control-label">Rank and parent</label>
                        <p class="form-control-static">
                            Rank {{ $rank }}
                            @if ($parent)
                                &middot; below {{ $parent->name }} ({{ $parent->alias }})
                            @endif
                        </p>
                        <p class="help-block">You can only create roles ranked below your own, with permissions you already hold.</p>
                    </div>
                @endif
            </div>
        </div>
    </div>

    @include('admin.roles._permissions', [
        'checked' => [],
        'grantable' => $grantable,
        'disabled' => false,
    ])

    <div class="box roles-save">
        <div class="box-footer">
            <a href="{{ route('admin.roles') }}" class="btn btn-default">Cancel</a>
            <button type="submit" class="btn btn-primary pull-right">Create role</button>
        </div>
    </div>
</form>
@endsection

@section('footer-scripts')
    @parent
    <script>
        (function () {
            var form = $('#roleForm');
            var boxes = form.find('input[name="permissions[]"]');
            var alias = $('#roleAlias');
            var aliasEdited = alias.val().length > 0;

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
            alias.on('input', function () { aliasEdited = true; });
            $('#roleName').on('input', function () {
                if (aliasEdited) return;
                alias.val(this.value.toLowerCase().replace(/[^a-z0-9._-]+/g, '-').replace(/^[^a-z0-9]+/, '').slice(0, 64));
            });
            refresh();
        })();
    </script>
@endsection
