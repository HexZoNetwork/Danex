<?php

namespace Pterodactyl\Http\Controllers\Admin;

use Illuminate\View\View;
use Illuminate\Http\Request;
use Illuminate\Http\Response;
use Pterodactyl\Models\ApiKey;
use Pterodactyl\Roles\Permissions;
use Pterodactyl\Roles\Staff;
use Illuminate\Http\JsonResponse;
use Illuminate\Support\Facades\Hash;
use Illuminate\Http\RedirectResponse;
use Prologue\Alerts\AlertsMessageBag;
use Pterodactyl\Services\Acl\Api\AdminAcl;
use Pterodactyl\Http\Controllers\Controller;
use Pterodactyl\Services\Api\KeyCreationService;
use Illuminate\Validation\ValidationException;
use Pterodactyl\Http\Requests\Admin\Api\StoreApplicationApiKeyRequest;

class ApiController extends Controller
{
    /**
     * ApiController constructor.
     */
    public function __construct(
        private AlertsMessageBag $alert,
        private KeyCreationService $keyCreationService,
    ) {
    }

    /**
     * Render view showing all of a user's application API keys.
     */
    public function index(Request $request): View
    {
        $query = ApiKey::query()->where('key_type', ApiKey::TYPE_APPLICATION);
        if (!$request->user()->root_admin && !Staff::can($request->user(), 'api.view')) {
            $query->where('user_id', (int) $request->user()->id);
        }

        return view('admin.api.index', [
            'keys' => $query->get(),
        ]);
    }

    /**
     * Render view allowing an admin to create a new application API key.
     *
     * @throws \ReflectionException
     */
    public function create(Request $request): View
    {
        $user = $request->user();
        $administrator = Staff::isAdministrator($user);
        $allowed = $administrator ? Permissions::apiAllResources() : Permissions::apiResources($user);

        $resources = [];
        foreach (AdminAcl::getResourceList() as $resource) {
            if (($allowed[$resource] ?? AdminAcl::NONE) !== AdminAcl::NONE) {
                $resources[$resource] = $allowed[$resource];
            }
        }
        ksort($resources);

        return view('admin.api.new', [
            'resources' => $resources,
            'administrator' => $administrator,
            'role' => Staff::role($user),
            'permissions' => [
                'r' => AdminAcl::READ,
                'rw' => AdminAcl::READ | AdminAcl::WRITE,
                'n' => AdminAcl::NONE,
            ],
        ]);
    }

    /**
     * Store the new key and redirect the user back to the application key listing.
     *
     * @throws \Pterodactyl\Exceptions\Model\DataValidationException
     */
    public function store(StoreApplicationApiKeyRequest $request): RedirectResponse
    {
        $user = $request->user();
        $administrator = $request->boolean('administrator');
        if ($administrator && !Staff::isAdministrator($user)) {
            throw ValidationException::withMessages([
                'administrator' => 'Your staff role cannot create administrator API keys.',
            ]);
        }

        $allowed = $administrator ? Permissions::apiAllResources() : Permissions::apiResources($user);
        foreach ($request->getKeyPermissions() as $column => $value) {
            $resource = substr((string) $column, strlen(AdminAcl::COLUMN_IDENTIFIER));
            $max = $allowed[$resource] ?? AdminAcl::NONE;
            if (((int) $value & ~$max) !== 0) {
                throw ValidationException::withMessages([
                    $column => 'Your staff role cannot grant that application API permission.',
                ]);
            }
        }

        $permissions = $request->getKeyPermissions();
        if ($administrator) {
            $permissions = [];
            foreach (Permissions::apiAllResources() as $resource => $flags) {
                $permissions[AdminAcl::COLUMN_IDENTIFIER . $resource] = $flags;
            }
        }

        $this->keyCreationService->setKeyType(ApiKey::TYPE_APPLICATION)->handle([
            'memo' => $request->input('memo'),
            'user_id' => $user->id,
        ], $permissions);

        $this->alert->success('A new application API key has been generated for your account.')->flash();

        return redirect()->route('admin.api.index');
    }

    /**
     * Reveal the full token for an application API key owned by the current user.
     */
    public function reveal(Request $request, string $identifier): JsonResponse
    {
        $validated = $request->validate([
            'password' => ['required', 'string'],
        ]);

        if (!Hash::check($validated['password'], (string) $request->user()->password)) {
            throw ValidationException::withMessages(['password' => 'The provided password is invalid.']);
        }

        $key = ApiKey::query()
            ->where('key_type', ApiKey::TYPE_APPLICATION)
            ->where('identifier', $identifier)
            ->where('user_id', $request->user()->id)
            ->first();

        if (!$key) {
            abort(404);
        }

        try {
            $secret = decrypt($key->token);
        } catch (\Throwable) {
            abort(422, 'This API key cannot be revealed. Revoke it and create a new key.');
        }

        return new JsonResponse([
            'token' => $key->identifier . $secret,
        ]);
    }

    /**
     * Delete an application API key from the database.
     */
    public function delete(Request $request, string $identifier): Response
    {
        $query = ApiKey::query()
            ->where('key_type', ApiKey::TYPE_APPLICATION)
            ->where('identifier', $identifier);

        if (!$request->user()->root_admin && !Staff::can($request->user(), 'api.delete')) {
            $query->where('user_id', (int) $request->user()->id);
        }

        $query->delete();

        return response('', 204);
    }
}
