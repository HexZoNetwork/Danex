<?php

namespace Pterodactyl\Transformers\Api\Client;

use Illuminate\Support\Str;
use Pterodactyl\Models\User;
use Pterodactyl\Support\Security\CreatePanelEntitlement;

class UserTransformer extends BaseClientTransformer
{
    /**
     * Return the resource name for the JSONAPI output.
     */
    public function getResourceName(): string
    {
        return User::RESOURCE_NAME;
    }

    /**
     * Transforms a User model into a representation that can be shown to regular
     * users of the API.
     */
    public function transform(User $model): array
    {
        $avatar = !empty($model->avatar_url)
            ? (string) $model->avatar_url
            : ('https://gravatar.com/avatar/' . md5(Str::lower($model->email)));

        return [
            'uuid' => $model->uuid,
            'identifier' => $model->identifier,
            'username' => $model->username,
            'email' => $model->email,
            'image' => $avatar,
            'avatar_url' => $avatar,
            '2fa_enabled' => $model->use_totp,
            'can_create_panel' => CreatePanelEntitlement::isEntitled($model),
            'created_at' => $model->created_at->toAtomString(),
        ];
    }
}
