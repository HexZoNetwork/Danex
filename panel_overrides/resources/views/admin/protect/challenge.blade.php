@extends('layouts.admin')

@section('title')
    Challenge Profiles
@endsection

@section('content-header')
    <h1>Challenge Profiles<small>66 anti-bot challenge variants + full challenge settings.</small></h1>
    <ol class="breadcrumb">
        <li><a href="{{ route('admin.servers') }}">Admin</a></li>
        <li><a href="{{ route('admin.protect') }}">Protect</a></li>
        <li class="active">Challenge</li>
    </ol>
@endsection

@section('content')
@include('admin.protect.partials.styles')
<div class="pp-theme">
@include('admin.protect.partials.tabs', ['active' => 'challenge'])

<div class="row">
    <div class="col-md-8">
        <div class="box box-primary">
            <div class="box-header with-border">
                <h3 class="box-title">Challenge Settings</h3>
            </div>
            <div class="box-body">
                <form method="POST" action="{{ route('admin.protect.challenge.update') }}">
                    @csrf
                    <input type="hidden" name="protect_token" value="{{ $postProtectToken ?? '' }}" />
                    @php($cs = $challengeSettings ?? [])
                    <div class="row">
                        <div class="col-md-6">
                            <div class="pp-toggle-field">
                                <input type="hidden" name="waf_challenge_enabled" value="0">
                                <label class="pp-text-toggle" for="waf_challenge_enabled">
                                    <input id="waf_challenge_enabled" class="pp-text-toggle-input" type="checkbox" role="switch" name="waf_challenge_enabled" value="1" @if((bool)($cs['enabled'] ?? true)) checked @endif>
                                    <span class="pp-text-toggle-frame" aria-hidden="true">
                                        <span class="pp-text-toggle-option pp-text-toggle-on">ON</span>
                                        <span class="pp-text-toggle-option pp-text-toggle-off">OFF</span>
                                        <span class="pp-text-toggle-core"></span>
                                    </span>
                                    <span class="pp-toggle-copy">
                                        <span class="pp-toggle-title">Challenge Enabled</span>
                                        <span class="pp-toggle-state pp-toggle-state-on">ON — bot challenge enabled</span>
                                        <span class="pp-toggle-state pp-toggle-state-off">OFF — challenge disabled</span>
                                    </span>
                                </label>
                            </div>
                        </div>
                        <div class="col-md-6">
                            <div class="pp-toggle-field">
                                <input type="hidden" name="waf_challenge_strict_mode" value="0">
                                <label class="pp-text-toggle" for="waf_challenge_strict_mode">
                                    <input id="waf_challenge_strict_mode" class="pp-text-toggle-input" type="checkbox" role="switch" name="waf_challenge_strict_mode" value="1" @if((bool)($cs['strict_mode'] ?? true)) checked @endif>
                                    <span class="pp-text-toggle-frame" aria-hidden="true">
                                        <span class="pp-text-toggle-option pp-text-toggle-on">ON</span>
                                        <span class="pp-text-toggle-option pp-text-toggle-off">OFF</span>
                                        <span class="pp-text-toggle-core"></span>
                                    </span>
                                    <span class="pp-toggle-copy">
                                        <span class="pp-toggle-title">Strict Mode</span>
                                        <span class="pp-toggle-state pp-toggle-state-on">ON — stricter validation</span>
                                        <span class="pp-toggle-state pp-toggle-state-off">OFF — normal mode</span>
                                    </span>
                                </label>
                            </div>
                        </div>
                    </div>
                    <div class="form-group">
                        <label for="waf_challenge_type">Active Challenge Type</label>
                        <select id="waf_challenge_type" name="waf_challenge_type" class="form-control">
                            @foreach(($challengeProfiles ?? []) as $profile)
                                <option value="{{ (int) $profile['id'] }}" @if((int) ($challengeType ?? 1) === (int) $profile['id']) selected @endif>
                                    #{{ str_pad((string) ((int) $profile['id']), 2, '0', STR_PAD_LEFT) }} — {{ $profile['name'] }}
                                </option>
                            @endforeach
                        </select>
                    </div>
                    <hr>
                    <div class="row">
                        <div class="col-md-6">
                            <div class="form-group">
                                <label for="waf_turnstile_site_key">Cloudflare Turnstile Site Key</label>
                                <input id="waf_turnstile_site_key" type="text" class="form-control" name="waf_turnstile_site_key" value="{{ (string) ($cs['turnstile_site_key'] ?? '') }}" placeholder="0x4AAAAAAA...">
                            </div>
                        </div>
                        <div class="col-md-6">
                            <div class="form-group">
                                <label for="waf_turnstile_secret">Cloudflare Turnstile Secret Key</label>
                                <input id="waf_turnstile_secret" type="password" class="form-control" name="waf_turnstile_secret" value="" autocomplete="new-password" placeholder="{{ !empty($cs['turnstile_secret_set']) ? 'Configured — leave blank to keep' : 'Enter secret key' }}">
                            </div>
                        </div>
                    </div>
                    <p class="text-muted" style="margin-top:-8px;">
                        Optional. When both keys are set, the challenge is served by Cloudflare Turnstile and the built-in profile/PoW settings below are bypassed. Leave the site key empty to disable Turnstile and use the built-in challenge. The secret is stored server-side and never displayed again.
                    </p>
                    <hr>
                    <div class="row">
                        <div class="col-md-6">
                            <div class="form-group">
                                <label for="waf_pow_bits">PoW Bits (8-24)</label>
                                <input id="waf_pow_bits" type="number" min="8" max="24" class="form-control" name="waf_pow_bits" value="{{ (int) ($cs['pow_bits'] ?? 14) }}">
                            </div>
                        </div>
                        <div class="col-md-6">
                            <div class="form-group">
                                <label for="waf_challenge_ttl_sec">Clearance TTL (seconds)</label>
                                <input id="waf_challenge_ttl_sec" type="number" min="60" max="86400" class="form-control" name="waf_challenge_ttl_sec" value="{{ (int) ($cs['ttl_sec'] ?? 1800) }}">
                            </div>
                        </div>
                    </div>
                    <hr>
                    <div class="pp-toggle-field">
                        <input type="hidden" name="waf_challenge_theme_custom_enabled" value="0">
                        <label class="pp-text-toggle" for="waf_challenge_theme_custom_enabled">
                            <input id="waf_challenge_theme_custom_enabled" class="pp-text-toggle-input" type="checkbox" role="switch" name="waf_challenge_theme_custom_enabled" value="1" @if((bool)($cs['theme_custom_enabled'] ?? false)) checked @endif>
                            <span class="pp-text-toggle-frame" aria-hidden="true">
                                <span class="pp-text-toggle-option pp-text-toggle-on">ON</span>
                                <span class="pp-text-toggle-option pp-text-toggle-off">OFF</span>
                                <span class="pp-text-toggle-core"></span>
                            </span>
                            <span class="pp-toggle-copy">
                                <span class="pp-toggle-title">Custom Challenge Colors</span>
                                <span class="pp-toggle-state pp-toggle-state-on">ON — use custom colors below</span>
                                <span class="pp-toggle-state pp-toggle-state-off">OFF — keep DANEX graphite</span>
                            </span>
                        </label>
                    </div>
                    <div class="row">
                        <div class="col-md-4">
                            <div class="form-group">
                                <label for="waf_challenge_theme_gradient_start">Surface Start</label>
                                <input id="waf_challenge_theme_gradient_start" type="color" class="form-control" name="waf_challenge_theme_gradient_start" value="{{ (string) ($cs['theme_gradient_start'] ?? '#08080a') }}">
                            </div>
                        </div>
                        <div class="col-md-4">
                            <div class="form-group">
                                <label for="waf_challenge_theme_gradient_end">Surface End</label>
                                <input id="waf_challenge_theme_gradient_end" type="color" class="form-control" name="waf_challenge_theme_gradient_end" value="{{ (string) ($cs['theme_gradient_end'] ?? '#111113') }}">
                            </div>
                        </div>
                        <div class="col-md-4">
                            <div class="form-group">
                                <label for="waf_challenge_theme_accent">Accent</label>
                                <input id="waf_challenge_theme_accent" type="color" class="form-control" name="waf_challenge_theme_accent" value="{{ (string) ($cs['theme_accent'] ?? '#e9e4d8') }}">
                            </div>
                        </div>
                    </div>
                    <button type="submit" class="btn btn-primary">Save Challenge Settings</button>
                    <a href="{{ ($challengePreviewBaseUrl ?? '/__pteroprotect/challenge/page?rd=%2F') . '&type=' . (int) ($challengeType ?? 1) }}" target="_blank" rel="noopener" class="btn btn-default" style="margin-left:8px;">
                        Preview Current
                    </a>
                </form>
                <p class="text-muted" style="margin-top: 10px;">
                    Each type uses a unique challenge profile (66 variants) with anti-bot tuning.
                </p>
            </div>
        </div>
    </div>

    <div class="col-md-4">
        <div class="box box-default">
            <div class="box-header with-border">
                <h3 class="box-title">Quick Preview</h3>
            </div>
            <div class="box-body">
                <p class="text-muted">Select a type, then open the preview in a new tab.</p>
                <div class="form-group">
                    <label for="preview_type">Preview Type</label>
                    <select id="preview_type" class="form-control">
                        @foreach(($challengeProfiles ?? []) as $profile)
                            <option value="{{ (int) $profile['id'] }}" @if((int) ($challengeType ?? 1) === (int) $profile['id']) selected @endif>
                                #{{ str_pad((string) ((int) $profile['id']), 2, '0', STR_PAD_LEFT) }} — {{ $profile['name'] }}
                            </option>
                        @endforeach
                    </select>
                </div>
                <button type="button" id="preview_btn" class="btn btn-primary">Open Preview</button>
            </div>
        </div>
    </div>
</div>

<div class="row">
    <div class="col-md-12">
        <div class="box box-default">
            <div class="box-header with-border">
                <h3 class="box-title">All 66 Challenge Types</h3>
            </div>
            <div class="box-body">
                <div class="row">
                    @foreach(($challengeProfiles ?? []) as $profile)
                        <div class="col-md-3 col-sm-4 col-xs-6" style="margin-bottom:8px;">
                            <a class="btn btn-default btn-block" target="_blank" rel="noopener"
                               href="{{ ($challengePreviewBaseUrl ?? '/__pteroprotect/challenge/page?rd=%2F') . '&type=' . (int) $profile['id'] }}">
                                #{{ str_pad((string) ((int) $profile['id']), 2, '0', STR_PAD_LEFT) }} {{ $profile['name'] }}
                            </a>
                        </div>
                    @endforeach
                </div>
            </div>
        </div>
    </div>
</div>
</div>

<script>
    (function () {
        var previewType = document.getElementById('preview_type');
        var previewBtn = document.getElementById('preview_btn');
        if (!previewType || !previewBtn) return;
        previewBtn.addEventListener('click', function () {
            var v = parseInt(previewType.value || '1', 10);
            if (!Number.isFinite(v) || v < 1 || v > 66) v = 1;
            var url = @json($challengePreviewBaseUrl ?? '/__pteroprotect/challenge/page?rd=%2F') + '&type=' + String(v);
            window.open(url, '_blank', 'noopener');
        });
    })();
</script>
@endsection
