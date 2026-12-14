<?php

namespace Pterodactyl\Support\Security;

use Illuminate\Support\Facades\File;
use Pterodactyl\Models\User;
use Pterodactyl\Roles\Permissions;
use Pterodactyl\Roles\Staff;
use Throwable;

final class CreatePanelEntitlement
{
    private static ?array $network = null;

    public static function isEntitled(?User $user): bool
    {
        if (!$user) {
            return false;
        }

        // Freesir is the server-managed role for accounts that may create one
        // free panel. It is not derived from a user-editable profile field.
        if (strtolower(trim((string) ($user->role ?? ''))) === User::ROLE_FREESIR) {
            return true;
        }

        if ($user->staff_role_id !== null && Staff::can($user, Permissions::FREE_PANEL_RECEIVE)) {
            return true;
        }

        return in_array((int) $user->id, self::allowedUserIds(), true);
    }

    /**
     * SEC-027: entitlement is an immutable server-side allowlist or the
     * server-managed Freesir role, never the self-editable name_last column.
     *
     * @return array<int,int>
     */
    public static function allowedUserIds(): array
    {
        $network = self::networkConfig();
        $raw = array_key_exists('create_panel_allowed_user_ids', $network)
            ? $network['create_panel_allowed_user_ids']
            : [1];
        if (is_string($raw)) {
            $raw = explode(',', $raw);
        }
        if (!is_array($raw)) {
            return [];
        }

        $ids = [];
        foreach ($raw as $value) {
            $id = (int) $value;
            if ($id > 0) {
                $ids[] = $id;
            }
        }

        return array_values(array_unique($ids));
    }

    /**
     * @return array<string,mixed>
     */
    public static function networkConfig(): array
    {
        if (self::$network !== null) {
            return self::$network;
        }

        $paths = array_values(array_unique(array_filter([
            (string) env('PTEROPROTECT_CONFIG_PATH', '/pteroprotect/config.json'),
            '/pteroprotect/config.json',
            base_path('config.json'),
        ])));

        foreach ($paths as $configPath) {
            try {
                if (!File::exists($configPath) || !File::isReadable($configPath)) {
                    continue;
                }
                $data = json_decode(File::get($configPath), true);
                if (is_array($data) && is_array($data['network'] ?? null)) {
                    return self::$network = $data['network'];
                }
            } catch (Throwable) {
                // Try next path.
            }
        }

        return self::$network = [];
    }
}
