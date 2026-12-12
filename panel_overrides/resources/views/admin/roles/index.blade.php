@extends('layouts.admin')

@section('title')
    Roles
@endsection

@section('content-header')
    <h1>Roles<small>Who on your team may do what in the admin area.</small></h1>
    <ol class="breadcrumb">
        <li><a href="{{ route('admin.index') }}">Admin</a></li>
        <li class="active">Roles</li>
    </ol>
@endsection

@section('content')
<div class="row">
    <div class="col-xs-12">
        @if ($canCreate)
            <p><a href="{{ route('admin.roles.create') }}" class="btn btn-sm btn-primary"><i class="fa fa-plus"></i> New role</a></p>
        @endif
        <div class="nav-tabs-custom nav-tabs-floating" id="rolesTabs">
            <ul class="nav nav-tabs">
                <li class="active"><a href="#roles" data-toggle="tab"><i class="fa fa-id-badge"></i> Roles <span class="badge">{{ $roles->count() }}</span></a></li>
                <li><a href="#members" data-toggle="tab"><i class="fa fa-users"></i> Members <span class="badge">{{ $members->count() }}</span></a></li>
            </ul>
        </div>
        <div class="tab-content">
            <div class="tab-pane active" id="roles">
                <div class="box">
                    <div class="box-body">
                        <p class="text-muted">
                            Highest rank first. Staff can only edit or delete users ranked below them.
                            Root admins sit above every role and always have every permission.
                        </p>
                        <div class="table-responsive no-padding">
                            <table class="table table-hover">
                                <thead>
                                    <tr>
                                        <th style="width: 60px;">ID</th>
                                        <th>Alias</th>
                                        <th>Name</th>
                                        <th style="width: 60px;">Rank</th>
                                        <th style="width: 110px;">Members</th>
                                        <th style="width: 260px;">Permissions</th>
                                        <th style="width: 80px;"></th>
                                    </tr>
                                </thead>
                                <tbody>
                                    @forelse ($roles as $role)
                                        @php($pct = $total ? round(count($role->permissions) / $total * 100) : 0)
                                        <tr>
                                            <td><code>#{{ $role->id }}</code></td>
                                            <td><code>{{ $role->alias }}</code></td>
                                            <td>
                                                <a href="{{ route('admin.roles.view', $role->id) }}"><strong>{{ $role->name }}</strong></a>
                                                @if ($role->isProtected())
                                                    <span class="label label-default">Built in</span>
                                                @endif
                                            </td>
                                            <td>{{ $role->rank }}</td>
                                            <td>{{ $role->users_count }}</td>
                                            <td>
                                                <div class="progress progress-xs" style="margin: 6px 0 2px; background: #515f6c;">
                                                    <div class="progress-bar progress-bar-primary" style="width: {{ $pct }}%"></div>
                                                </div>
                                                <small class="text-muted">{{ count($role->permissions) }} of {{ $total }}</small>
                                            </td>
                                            <td class="text-right">
                                                <a href="{{ route('admin.roles.view', $role->id) }}" class="btn btn-xs btn-primary">View</a>
                                            </td>
                                        </tr>
                                    @empty
                                        <tr><td colspan="7" class="text-muted text-center">There are no roles you can view.</td></tr>
                                    @endforelse
                                </tbody>
                            </table>
                        </div>
                    </div>
                </div>
            </div>

            <div class="tab-pane" id="members">
                <div class="box">
                    <div class="box-body">
                        @if ($canAssign)
                            <form action="{{ route('admin.roles.assign') }}" method="POST" class="row" style="margin-bottom: 10px;">
                                {!! csrf_field() !!}
                                <div class="col-sm-5 form-group">
                                    <label for="assignUser" class="control-label">User</label>
                                    <input type="text" id="assignUser" name="user" class="form-control" placeholder="Email or username" required>
                                </div>
                                <div class="col-sm-4 form-group">
                                    <label for="assignRole" class="control-label">Role</label>
                                    <select id="assignRole" name="role" class="form-control">
                                        @foreach ($assignable as $assignableRole)
                                            <option value="{{ $assignableRole->id }}">{{ $assignableRole->name }} ({{ $assignableRole->alias }})</option>
                                        @endforeach
                                        <option value="">No role (remove from staff)</option>
                                    </select>
                                </div>
                                <div class="col-sm-3 form-group">
                                    <label class="control-label hidden-xs">&nbsp;</label>
                                    <button type="submit" class="btn btn-success btn-block">Give role</button>
                                </div>
                            </form>
                        @else
                            <p class="text-muted">Your role cannot hand out roles.</p>
                        @endif
                        <div class="table-responsive no-padding">
                            <table class="table table-hover">
                                <thead>
                                    <tr>
                                        <th>User</th>
                                        <th>Email</th>
                                        <th>Role</th>
                                        <th style="width: 90px;">2FA</th>
                                    </tr>
                                </thead>
                                <tbody>
                                    @forelse ($members as $member)
                                        <tr>
                                            <td><a href="{{ route('admin.users.view', $member->id) }}">{{ $member->username }}</a></td>
                                            <td><code>{{ $member->email }}</code></td>
                                            <td>
                                                @if (\Pterodactyl\Roles\Staff::isOwner($member))
                                                    <span class="label label-danger">Owner</span>
                                                @elseif ($member->root_admin)
                                                    <span class="label label-danger">Root admin</span>
                                                @elseif ($member->staffRole)
                                                    <a href="{{ route('admin.roles.view', $member->staff_role_id) }}" class="label label-primary">{{ $member->staffRole->name }}</a>
                                                    <code>{{ $member->staffRole->alias }}</code>
                                                @else
                                                    <span class="text-muted">No role</span>
                                                @endif
                                            </td>
                                            <td>
                                                @if ($member->use_totp)
                                                    <span class="label label-success">On</span>
                                                @else
                                                    <span class="label label-warning">Off</span>
                                                @endif
                                            </td>
                                        </tr>
                                    @empty
                                        <tr><td colspan="4" class="text-muted text-center">Nobody has a role yet.</td></tr>
                                    @endforelse
                                </tbody>
                            </table>
                        </div>
                    </div>
                </div>
            </div>
        </div>
    </div>
</div>
@endsection

@section('footer-scripts')
    @parent
    <script>
        // Keep the open tab in the address bar, so reloads and links land on it.
        (function () {
            var tabs = $('#rolesTabs a[data-toggle="tab"]');
            if (location.hash) tabs.filter('[href="' + location.hash + '"]').tab('show');
            tabs.on('shown.bs.tab', function (e) { history.replaceState(null, '', e.target.hash); });
        })();
    </script>
@endsection
