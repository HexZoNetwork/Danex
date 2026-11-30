@extends('layouts.admin')

@section('title')
    Application API
@endsection

@section('content-header')
    <h1>Application API<small>Control access credentials for managing this Panel via the API.</small></h1>
    <ol class="breadcrumb">
        <li><a href="{{ route('admin.index') }}">Admin</a></li>
        <li class="active">Application API</li>
    </ol>
@endsection

@section('content')
    <style>
        .danex-api-card {
            background: #12110f;
            border: 1px solid rgba(242, 238, 230, 0.26);
            border-radius: 10px;
            box-shadow: 0 18px 48px rgba(0, 0, 0, 0.46);
            overflow: hidden;
        }
        .danex-api-card .box-header {
            background: #181613;
            border-bottom: 1px solid rgba(242, 238, 230, 0.2);
        }
        .danex-api-table {
            border-collapse: separate;
            border-spacing: 0 8px;
            padding: 8px 10px 14px;
        }
        .danex-api-table thead th {
            color: #857f75;
            border: 0 !important;
            font-size: 11px;
            letter-spacing: .08em;
            text-transform: uppercase;
        }
        .danex-api-table tbody tr {
            background: #181613;
            transition: transform .18s ease, box-shadow .18s ease, background .18s ease;
        }
        .danex-api-table tbody tr:hover {
            transform: translateY(-1px);
            background: #1e1c18;
            box-shadow: inset 3px 0 0 #e8e2d6, 0 12px 28px rgba(0,0,0,.34);
        }
        .danex-api-table tbody td {
            border-top: 1px solid rgba(242, 238, 230, .16) !important;
            border-bottom: 1px solid rgba(242, 238, 230, .16);
            color: #d8d2c7;
            vertical-align: middle !important;
        }
        .danex-api-table tbody td:first-child {
            border-left: 1px solid rgba(242, 238, 230, .16);
            border-radius: 8px 0 0 8px;
        }
        .danex-api-table tbody td:last-child {
            border-right: 1px solid rgba(242, 238, 230, .16);
            border-radius: 0 8px 8px 0;
        }
        .danex-api-table code {
            background: #0a0908;
            border: 1px solid rgba(242, 238, 230, .24);
            color: #d8d2c7;
            border-radius: 6px;
            padding: 5px 7px;
            display: block;
            max-width: min(42rem, 72vw);
            white-space: normal;
            overflow-wrap: anywhere;
            word-break: break-word;
            line-height: 1.45;
        }
        .danex-api-danger {
            display: inline-flex;
            width: 32px;
            height: 32px;
            align-items: center;
            justify-content: center;
            border-radius: 8px;
            background: #160f12;
            border: 1px solid rgba(216, 195, 184, .28);
            color: #d8d2c7;
            transition: box-shadow .18s ease, border-color .18s ease, color .18s ease;
        }
        .danex-api-danger:hover {
            color: #f2eee6;
            border-color: rgba(216, 195, 184, .72);
            box-shadow: none;
        }
        .danex-api-key-cell {
            display: flex;
            align-items: center;
            gap: 8px;
        }
        .danex-api-key-cell code {
            flex: 1;
        }
        .danex-api-reveal {
            display: inline-flex;
            width: 32px;
            height: 32px;
            align-items: center;
            justify-content: center;
            border-radius: 8px;
            background: #10111b;
            border: 1px solid rgba(242, 238, 230, .28);
            color: #b0aaa0;
            transition: box-shadow .18s ease, border-color .18s ease, color .18s ease;
        }
        .danex-api-reveal:hover {
            color: #f2eee6;
            border-color: rgba(242, 238, 230, .7);
            box-shadow: none;
        }
        .danex-api-reveal:disabled {
            opacity: .55;
            cursor: wait;
        }
        .danex-api-modal {
            background: #12110f;
            border: 1px solid rgba(242, 238, 230, .42);
            border-radius: 10px;
            box-shadow: 0 24px 70px rgba(0, 0, 0, .68);
            color: #d8d2c7;
        }
        .danex-api-modal .modal-header,
        .danex-api-modal .modal-footer {
            border-color: rgba(242, 238, 230, .18);
        }
        .danex-api-modal .modal-header .close {
            color: #d8d2c7;
            opacity: .8;
        }
        .danex-api-modal .form-control {
            background: #0a0908;
            border-color: rgba(242, 238, 230, .28);
            color: #f2eee6;
        }
        .danex-api-modal .form-control:focus {
            border-color: rgba(242, 238, 230, .72);
            box-shadow: 0 0 0 1px rgba(242, 238, 230, .34);
        }
        .danex-api-modal pre {
            margin: 12px 0;
            padding: 10px;
            background: #0a0908;
            border: 1px solid rgba(242, 238, 230, .26);
            border-radius: 8px;
            color: #d8d2c7;
            white-space: pre-wrap;
            overflow-wrap: anywhere;
            word-break: break-word;
        }
        @media (max-width: 767px) {
            .danex-api-table {
                min-width: 720px;
            }
            .danex-api-card .box-tools {
                float: none;
                margin-top: 8px;
            }
            .danex-api-card .box-tools .btn {
                width: 100%;
            }
        }
    </style>
    <div class="row">
        <div class="col-xs-12">
            <div class="box box-primary danex-api-card">
                <div class="box-header with-border">
                    <h3 class="box-title">Credentials List</h3>
                    <div class="box-tools">
                        <a href="{{ route('admin.api.new') }}" class="btn btn-sm btn-primary">Create New</a>
                    </div>
                </div>
                <div class="box-body table-responsive no-padding">
                    <table class="table danex-api-table">
                        <thead>
                            <tr>
                                <th>Key</th>
                                <th>Memo</th>
                                <th>Last Used</th>
                                <th>Created</th>
                                <th>Created by</th>
                                <th></th>
                            </tr>
                        </thead>
                        <tbody>
                        @foreach($keys as $key)
                            <tr>
                                <td>
                                    <div class="danex-api-key-cell">
                                        <code>{{ $key->identifier }}****</code>
                                        @if((int) $key->user_id === (int) auth()->id())
                                            <button type="button" class="danex-api-reveal" data-action="reveal-key" data-attr="{{ $key->identifier }}" title="Reveal full token" aria-label="Reveal full API key">
                                                <i class="fa fa-eye"></i>
                                            </button>
                                        @endif
                                    </div>
                                </td>
                                <td>{{ $key->memo }}</td>
                                <td>
                                    @if(!is_null($key->last_used_at))
                                        @datetimeHuman($key->last_used_at)
                                    @else
                                        &mdash;
                                    @endif
                                </td>
                                <td>@datetimeHuman($key->created_at)</td>
                                <td>
                                    <a href="{{ route('admin.users.view', $key->user->id) }}">{{ $key->user->username }}</a>
                                </td>
                                <td>
                                    <a href="#" class="danex-api-danger" data-action="revoke-key" data-attr="{{ $key->identifier }}">
                                        <i class="fa fa-trash-o"></i>
                                    </a>
                                </td>
                            </tr>
                        @endforeach
                        </tbody>
                    </table>
                </div>
            </div>
        </div>
    </div>

    <div class="modal fade" id="danexApiRevealModal" tabindex="-1" role="dialog" aria-hidden="true">
        <div class="modal-dialog" role="document">
            <div class="modal-content danex-api-modal">
                <div class="modal-header">
                    <button type="button" class="close" data-dismiss="modal" aria-label="Close"><span aria-hidden="true">&times;</span></button>
                    <h4 class="modal-title">Reveal Application API Key</h4>
                </div>
                <form id="danexApiRevealForm">
                    <div class="modal-body">
                        <p>Confirm your account password before revealing this token. Only the owner of this key can reveal it.</p>
                        <input type="password" id="danexApiRevealPassword" class="form-control" autocomplete="current-password" placeholder="Account password" required>
                        <p id="danexApiRevealError" class="text-danger" style="display: none; margin-top: 10px;"></p>
                        <div id="danexApiRevealResult" style="display: none;">
                            <pre><code id="danexApiRevealToken"></code></pre>
                            <button type="button" id="danexApiRevealCopy" class="btn btn-sm btn-primary">Copy full token</button>
                        </div>
                    </div>
                    <div class="modal-footer">
                        <button type="button" class="btn btn-default" data-dismiss="modal">Close</button>
                        <button type="submit" id="danexApiRevealSubmit" class="btn btn-primary">Reveal token</button>
                    </div>
                </form>
            </div>
        </div>
    </div>
@endsection

@section('footer-scripts')
    @parent
    <script>
        $(document).ready(function() {
            $('[data-action="revoke-key"]').click(function (event) {
                var self = $(this);
                event.preventDefault();
                swal({
                    type: 'error',
                    title: 'Revoke API Key',
                    text: 'Once this API key is revoked any applications currently using it will stop working.',
                    showCancelButton: true,
                    allowOutsideClick: true,
                    closeOnConfirm: false,
                    confirmButtonText: 'Revoke',
                    confirmButtonColor: '#d8c3b8',
                    showLoaderOnConfirm: true
                }, function () {
                    $.ajax({
                        method: 'DELETE',
                        url: '/admin/api/revoke/' + self.data('attr'),
                        headers: {
                            'X-CSRF-TOKEN': '{{ csrf_token() }}'
                        }
                    }).done(function () {
                        swal({
                            type: 'success',
                            title: '',
                            text: 'API Key has been revoked.'
                        });
                        self.parent().parent().slideUp();
                    }).fail(function (jqXHR) {
                        console.error(jqXHR);
                        swal({
                            type: 'error',
                            title: 'Whoops!',
                            text: 'An error occurred while attempting to revoke this key.'
                        });
                    });
                });
            });
        });
    </script>
    <script>
        $(document).ready(function() {
            var revealIdentifier = '';
            var modal = $('#danexApiRevealModal');
            var form = $('#danexApiRevealForm');
            var passwordInput = $('#danexApiRevealPassword');
            var errorBox = $('#danexApiRevealError');
            var resultBox = $('#danexApiRevealResult');
            var tokenBox = $('#danexApiRevealToken');
            var submitButton = $('#danexApiRevealSubmit');

            function resetReveal() {
                passwordInput.val('');
                errorBox.text('').hide();
                resultBox.hide();
                tokenBox.text('');
                submitButton.prop('disabled', false).text('Reveal token');
                $('#danexApiRevealCopy').text('Copy full token');
            }

            $('[data-action="reveal-key"]').click(function(event) {
                event.preventDefault();
                revealIdentifier = $(this).data('attr');
                resetReveal();
                modal.modal('show');
            });

            modal.on('hidden.bs.modal', function() {
                revealIdentifier = '';
                resetReveal();
            });

            form.on('submit', function(event) {
                event.preventDefault();
                if (!revealIdentifier) {
                    return;
                }

                errorBox.text('').hide();
                resultBox.hide();
                submitButton.prop('disabled', true).text('Loading...');

                $.ajax({
                    method: 'POST',
                    url: '/admin/api/reveal/' + encodeURIComponent(revealIdentifier),
                    data: { password: passwordInput.val() },
                    headers: {
                        'X-CSRF-TOKEN': '{{ csrf_token() }}',
                        'Accept': 'application/json'
                    }
                }).done(function(response) {
                    if (!response || !response.token) {
                        errorBox.text('The full token could not be loaded.').show();
                        return;
                    }

                    tokenBox.text(response.token);
                    resultBox.show();
                }).fail(function(xhr) {
                    var payload = xhr.responseJSON || {};
                    var message = (payload.errors && payload.errors.password && payload.errors.password[0]) || payload.message || 'The token could not be revealed.';
                    errorBox.text(message).show();
                }).always(function() {
                    submitButton.prop('disabled', false).text('Reveal token');
                });
            });

            $('#danexApiRevealCopy').click(function() {
                var token = tokenBox.text();
                if (!token) {
                    return;
                }

                var done = function(copied) {
                    $('#danexApiRevealCopy').text(copied ? 'Copied' : 'Select and copy manually');
                };

                if (navigator.clipboard && navigator.clipboard.writeText) {
                    navigator.clipboard.writeText(token).then(function() { done(true); }, function() {
                        var element = document.createElement('textarea');
                        element.value = token;
                        element.setAttribute('readonly', 'true');
                        element.style.position = 'fixed';
                        element.style.opacity = '0';
                        document.body.appendChild(element);
                        element.select();
                        done(document.execCommand('copy'));
                        document.body.removeChild(element);
                    });
                } else {
                    var element = document.createElement('textarea');
                    element.value = token;
                    element.setAttribute('readonly', 'true');
                    element.style.position = 'fixed';
                    element.style.opacity = '0';
                    document.body.appendChild(element);
                    element.select();
                    done(document.execCommand('copy'));
                    document.body.removeChild(element);
                }
            });
        });
    </script>
@endsection
