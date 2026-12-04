<?php

namespace Pterodactyl\Console\Commands\User;

use Illuminate\Console\Command;
use Illuminate\Support\Facades\DB;
use Illuminate\Support\Facades\Hash;
use Pterodactyl\Models\User;

class RotatePasswordCommand extends Command
{
    protected $signature = 'p:user:rotate-password
                            {user : The numeric user ID whose password should be rotated.}';

    protected $description = 'Rotate a panel user password from stdin without printing the secret.';

    public function handle(): int
    {
        if (!function_exists('posix_geteuid') || posix_geteuid() !== 0) {
            $this->error('This command must run as root.');
            return self::FAILURE;
        }

        $userId = (int) $this->argument('user');
        if ($userId <= 0) {
            $this->error('A valid numeric user ID is required.');
            return self::FAILURE;
        }

        $stdin = fopen('php://stdin', 'r');
        $password = $stdin ? trim((string) stream_get_contents($stdin)) : '';
        if ($stdin) {
            fclose($stdin);
        }

        if (strlen($password) < 16 || strlen($password) > 128) {
            $this->error('Password must be between 16 and 128 characters.');
            return self::FAILURE;
        }

        $user = User::query()->find($userId);
        if (!$user) {
            $this->error('User not found.');
            return self::FAILURE;
        }

        $user->forceFill([
            'password' => Hash::make($password),
            'remember_token' => null,
        ])->save();

        try {
            DB::table('sessions')->where('user_id', $user->id)->delete();
        } catch (\Throwable) {
        }

        $this->line(json_encode([
            'ok' => true,
            'id' => $user->id,
            'username' => $user->username,
        ], JSON_UNESCAPED_SLASHES));

        return self::SUCCESS;
    }
}
