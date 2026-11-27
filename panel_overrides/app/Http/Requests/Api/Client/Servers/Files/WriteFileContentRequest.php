<?php

namespace Pterodactyl\Http\Requests\Api\Client\Servers\Files;

use Pterodactyl\Models\Permission;
use Pterodactyl\Contracts\Http\ClientPermissionsRequest;
use Pterodactyl\Http\Requests\Api\Client\ClientApiRequest;

class WriteFileContentRequest extends ClientApiRequest implements ClientPermissionsRequest
{
    /**
     * Saving file contents replaces existing bytes, so it is modeled as a
     * file update rather than a create. Upstream uses ACTION_FILE_CREATE,
     * which lets a subuser denied file.update overwrite existing files
     * (configs, plugins, server.properties) over the API.
     */
    public function permission(): string
    {
        return Permission::ACTION_FILE_UPDATE;
    }

    /**
     * There is no rule here for the file contents since we just use the body content
     * on the request to set the file contents. If nothing is passed that is fine since
     * it just means we want to set the file to be empty.
     */
    public function rules(): array
    {
        return [
            'file' => 'required|string',
        ];
    }
}
