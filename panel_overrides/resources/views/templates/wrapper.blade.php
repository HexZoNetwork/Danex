<!DOCTYPE html>
<html style="color-scheme: dark; background: #0a0908;">
    <head>
        <title>Danex</title>

        @section('meta')
            <meta charset="utf-8">
            <meta http-equiv="X-UA-Compatible" content="IE=edge">
            <meta content="width=device-width, initial-scale=1" name="viewport">
            <meta name="csrf-token" content="{{ csrf_token() }}">
            <meta name="robots" content="noindex">
            <link rel="apple-touch-icon" sizes="180x180" href="/favicons/apple-touch-icon.png">
            <link rel="icon" type="image/png" href="/favicons/favicon-32x32.png" sizes="32x32">
            <link rel="icon" type="image/png" href="/favicons/favicon-16x16.png" sizes="16x16">
            <link rel="manifest" href="/favicons/manifest.json">
            <link rel="mask-icon" href="/favicons/safari-pinned-tab.svg" color="#e8e2d6">
            <link rel="shortcut icon" href="/favicons/favicon.ico">
            <meta name="msapplication-config" content="/favicons/browserconfig.xml">
            <meta name="theme-color" content="#0a0908">
        @show

        @section('user-data')
            @if(!is_null(Auth::user()))
                <script>
                    window.PterodactylUser = {{ Illuminate\Support\Js::from(Auth::user()->toVueObject()) }};
                </script>
            @endif
            @if(!empty($siteConfiguration))
                <script>
                    window.SiteConfiguration = {{ Illuminate\Support\Js::from($siteConfiguration) }};
                </script>
            @endif
        @show

        @yield('assets')
        @include('layouts.scripts')
        @fragsStyles
        @fragsHead
        @if(request()->routeIs('auth.*'))
            @fragsLoginHead
        @endif
    </head>
    <body class="{{ $css['body'] ?? 'bg-neutral-900' }} el7-document-shell" style="background:#0a0908;color:#f2eee6;">
        @fragsBodyStart
        @if(request()->routeIs('auth.*'))
            @fragsLoginBodyStart
        @endif
        @section('content')
            @yield('above-container')
            @yield('container')
            @yield('below-container')
        @show
        <div id="modal-portal"></div>
        @section('scripts')
            {!! $asset->js('main.js') !!}
        @show
        @fragsScripts
        @if(request()->routeIs('auth.*'))
            @fragsLoginBodyEnd
        @endif
        @fragsBodyEnd
        @include('layouts.client-ip-guard')
    </body>
</html>
