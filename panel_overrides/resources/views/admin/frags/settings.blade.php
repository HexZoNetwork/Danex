@extends('layouts.admin')

@section('title', 'Frag Settings')

@section('content-header')
    <h1>{{ $frag->name() }}<small>Settings</small></h1>
    <ol class="breadcrumb">
        <li><a href="{{ route('admin.index') }}">Admin</a></li>
        <li><a href="{{ route('admin.frags.index') }}">Frags</a></li>
        <li class="active">{{ $frag->name() }}</li>
    </ol>
@endsection

@section('content')
    <div class="row">
        <div class="col-md-8">
            <div class="box box-primary">
                <form action="{{ route('admin.frags.settings', $frag->id) }}" method="POST">
                    @csrf
                    <div class="box-body">
                        <div class="form-group">
                            <label for="settings">Settings JSON</label>
                            <textarea id="settings" name="settings" class="form-control" rows="14" spellcheck="false">{{ old('settings', $settings) }}</textarea>
                            <p class="help-block">The Frag reads this object through <code>$frag-&gt;setting('key')</code>.</p>
                        </div>
                    </div>
                    <div class="box-footer">
                        <a href="{{ route('admin.frags.index') }}" class="btn btn-default">Back</a>
                        <button type="submit" class="btn btn-primary">Save Settings</button>
                    </div>
                </form>
            </div>
        </div>
    </div>
@endsection
