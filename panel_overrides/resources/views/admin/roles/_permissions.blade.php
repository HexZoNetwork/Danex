@php
    $selected = old('permissions', $checked ?? []);
    $grantable = array_values($grantable ?? []);
    $locked = (bool) ($disabled ?? false);
    $visibleGroups = [];
    foreach ($groups as $group => $permissions) {
        $available = array_filter($permissions, fn ($label, $key) => in_array($key, $grantable, true), ARRAY_FILTER_USE_BOTH);
        if ($available) {
            $visibleGroups[$group] = $available;
        }
    }
@endphp

<style>
    .roles-groups { column-count: 2; column-gap: 15px; }
    .roles-groups .box { break-inside: avoid; display: inline-block; width: 100%; }
    @media (max-width: 991px) { .roles-groups { column-count: 1; } }
    .roles-perm { display: block; font-weight: normal; padding: 4px 0; margin: 0; cursor: pointer; }
    .roles-perm input { margin-right: 8px; }
    .roles-perm code { font-size: 11px; margin-left: 4px; }
    .roles-toolbar .form-control { max-width: 320px; display: inline-block; }
    .roles-save { position: sticky; bottom: 0; z-index: 5; }
</style>

<div class="box box-primary">
    <div class="box-body roles-toolbar">
        <label for="permFilter" class="control-label">Permissions <span class="text-muted" id="permCount"></span></label>
        <div>
            <input type="search" id="permFilter" class="form-control" placeholder="Filter, e.g. delete or nodes" @disabled($locked)>
            <button type="button" class="btn btn-default" data-all="1" @disabled($locked)>Select all</button>
            <button type="button" class="btn btn-default" data-all="0" @disabled($locked)>Clear</button>
        </div>
    @php
        $isProtected = (bool) ($protected ?? false);
        $lockedMessage = $isProtected
            ? 'Built-in roles keep every permission and cannot be edited.'
            : 'You can view this role but not edit it.';
    @endphp
        @if ($locked)
            <p class="help-block">{{ $lockedMessage }}</p>
        @endif
    </div>
</div>

<div class="roles-groups">
    @foreach ($visibleGroups as $group => $permissions)
        <div class="box box-default roles-group">
            <div class="box-header with-border">
                <label class="roles-perm" style="padding: 0;">
                    <input type="checkbox" class="roles-group-toggle" @disabled($locked)>
                    <strong>{{ $group }}</strong>
                    <span class="badge pull-right roles-group-count"></span>
                </label>
            </div>
            <div class="box-body">
                @foreach ($permissions as $key => $label)
                    <label class="roles-perm" data-search="{{ strtolower($group . ' ' . $key . ' ' . $label) }}">
                        <input type="checkbox" name="permissions[]" value="{{ $key }}" @checked(in_array($key, $selected, true)) @disabled($locked)>
                        {{ $label }}<code>{{ $key }}</code>
                    </label>
                @endforeach
            </div>
        </div>
    @endforeach
</div>
