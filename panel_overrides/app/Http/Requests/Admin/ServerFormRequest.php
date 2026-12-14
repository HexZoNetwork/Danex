<?php

namespace Pterodactyl\Http\Requests\Admin;

use Illuminate\Validation\Rule;
use Illuminate\Validation\Validator;
use Pterodactyl\Models\Server;
use Pterodactyl\Services\PteroProtect\AdminOwnershipService;
use Pterodactyl\Roles\Staff;

class ServerFormRequest extends AdminFormRequest
{
    public function rules(): array
    {
        $rules = Server::getRules();
        $rules['description'][] = 'nullable';
        $rules['custom_image'] = 'sometimes|nullable|string';

        return $rules;
    }

    public function withValidator(Validator $validator): void
    {
        $validator->after(function ($validator) {
            $validator->sometimes('node_id', 'required|numeric|bail|exists:nodes,id', function ($input) {
                return !$input->auto_deploy;
            });

            $validator->sometimes('allocation_id', [
                'required',
                'numeric',
                'bail',
                Rule::exists('allocations', 'id')->where(function ($query) {
                    $query->where('node_id', $this->input('node_id'));
                    $query->whereNull('server_id');
                }),
            ], function ($input) {
                return !$input->auto_deploy;
            });

            $validator->sometimes('allocation_additional.*', [
                'sometimes',
                'required',
                'numeric',
                Rule::exists('allocations', 'id')->where(function ($query) {
                    $query->where('node_id', $this->input('node_id'));
                    $query->whereNull('server_id');
                }),
            ], function ($input) {
                return !$input->auto_deploy;
            });

            $user = $this->user();
            if (!$user || Staff::isUnrestrictedAdmin($user)) {
                return;
            }

            $ownerId = (int) $this->input('owner_id', 0);
            $ownership = app(AdminOwnershipService::class);
            if ($ownerId <= 1 || ($ownerId !== (int) $user->id && !$ownership->isOwnedBy('users', $ownerId, (int) $user->id))) {
                $validator->errors()->add('owner_id', 'You may only create servers for yourself or users you own.');
            }
        });
    }
}
