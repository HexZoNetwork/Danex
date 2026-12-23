<?php

namespace Pterodactyl\Frags;

use Illuminate\Contracts\View\View;
use Illuminate\Http\RedirectResponse;
use Illuminate\Http\Request;
use Illuminate\Http\Response;
use Illuminate\Http\UploadedFile;
use Symfony\Component\HttpFoundation\BinaryFileResponse;
use Illuminate\Support\Facades\File;
use Illuminate\Support\Facades\Auth;
use Pterodactyl\Http\Controllers\Controller;
use Pterodactyl\Roles\Staff;
use Prologue\Alerts\AlertsMessageBag;
use Throwable;

class FragController extends Controller
{
    public function __construct(
        private FragManager $manager,
        private FragAssets $assets,
        private Hooks $hooks,
        private AlertsMessageBag $alert,
    ) {
    }

    public function index(): View
    {
        $frags = $this->manager->all();
        $signatures = [];
        $backups = [];
        foreach ($frags as $frag) {
            $signatures[$frag->id] = $this->manager->signatureStatus($frag);
            $backups[$frag->id] = $this->manager->listBackups($frag->id);
        }

        return view('admin.frags.index', [
            'frags' => $frags,
            'errors' => $this->manager->errors(),
            'runtimeErrors' => $this->manager->runtimeErrors(),
            'warnings' => $this->manager->lastWarnings(),
            'signatures' => $signatures,
            'backups' => $backups,
            'updates' => $this->manager->updates(),
            'registry' => $this->manager->registryIndex(),
            'safeMode' => $this->manager->safeMode(),
        ]);
    }

    public function toggle(Request $request, string $id): RedirectResponse
    {
        $frag = $this->manager->find($id);
        if (!$frag) {
            abort(404);
        }

        try {
            $this->manager->setEnabled($id, !$frag->enabled);
            $this->alert->success($frag->enabled ? 'Frag disabled.' : 'Frag enabled.')->flash();
        } catch (Throwable $exception) {
            $this->alert->danger($exception->getMessage())->flash();
        }

        return redirect()->route('admin.frags.index');
    }

    public function upload(Request $request): RedirectResponse
    {
        $request->validate([
            'frag' => ['required', 'file', 'mimes:zip', 'max:20480'],
        ]);

        /** @var UploadedFile $file */
        $file = $request->file('frag');
        try {
            $frag = $this->manager->installFromZip($file->getRealPath());
            $this->flashWarnings();
            $this->alert->success('Frag "' . $frag->name() . '" installed. Enable it when you are ready.')->flash();
        } catch (Throwable $exception) {
            $this->alert->danger($exception->getMessage())->flash();
        }

        return redirect()->route('admin.frags.index');
    }

    public function update(Request $request, string $id): RedirectResponse
    {
        $request->validate([
            'frag' => ['required', 'file', 'mimes:zip', 'max:20480'],
        ]);

        $frag = $this->manager->find($id);
        if (!$frag) {
            abort(404);
        }

        /** @var UploadedFile $file */
        $file = $request->file('frag');
        try {
            $updated = $this->manager->installFromZip($file->getRealPath(), [
                'force' => true,
                'expected_id' => $id,
                'source' => 'upload',
            ]);
            $this->flashWarnings();
            $this->alert->success('Frag "' . $updated->name() . '" updated to v' . $updated->version() . '.')->flash();
        } catch (Throwable $exception) {
            $this->alert->danger($exception->getMessage())->flash();
        }

        return redirect()->route('admin.frags.index');
    }

    public function rollback(string $id): RedirectResponse
    {
        try {
            $frag = $this->manager->rollback($id);
            $this->alert->success('Rolled back ' . $frag->name() . ' to v' . $frag->version() . '.')->flash();
        } catch (Throwable $exception) {
            $this->alert->danger($exception->getMessage())->flash();
        }

        return redirect()->route('admin.frags.index');
    }

    public function export(string $id): BinaryFileResponse
    {
        try {
            $path = $this->manager->exportZip($id);

            return response()->download($path, $id . '.zip')->deleteFileAfterSend(true);
        } catch (Throwable $exception) {
            abort(404, $exception->getMessage());
        }
    }

    public function refreshRegistry(): RedirectResponse
    {
        try {
            $registry = $this->manager->registry();
            if ($registry === null) {
                throw new \RuntimeException('No Frag registry is configured.');
            }
            $index = $registry->refresh();
            $this->alert->success('Frag registry refreshed (' . count($index['frags']) . ' entries).')->flash();
        } catch (Throwable $exception) {
            $this->alert->danger($exception->getMessage())->flash();
        }

        return redirect()->route('admin.frags.index');
    }

    public function installRegistry(string $id): RedirectResponse
    {
        try {
            $frag = $this->manager->installFromRegistry($id);
            $this->flashWarnings();
            $this->alert->success('Frag "' . $frag->name() . '" installed from the registry.')->flash();
        } catch (Throwable $exception) {
            $this->alert->danger($exception->getMessage())->flash();
        }

        return redirect()->route('admin.frags.index');
    }

    public function verify(): RedirectResponse
    {
        $results = $this->manager->validateInstalled();
        $failed = [];
        foreach ($results as $id => $result) {
            if (!$result['ok']) {
                $failed[] = $id;
            }
        }
        if ($failed === []) {
            $this->alert->success('All installed Frags passed validation.')->flash();
        } else {
            $this->alert->danger('Frag validation failed for: ' . implode(', ', $failed) . '. Check the Frag details.')->flash();
        }

        return redirect()->route('admin.frags.index');
    }

    public function safeMode(Request $request): RedirectResponse
    {
        $enabled = $request->boolean('enabled');
        try {
            $this->manager->setSafeMode($enabled);
            $this->alert->success('Frag safe mode has been ' . ($enabled ? 'enabled' : 'disabled') . '.')->flash();
        } catch (Throwable $exception) {
            $this->alert->danger($exception->getMessage())->flash();
        }

        return redirect()->route('admin.frags.index');
    }

    public function destroy(string $id): RedirectResponse
    {
        try {
            $this->manager->remove($id);
            $this->alert->success('Frag removed.')->flash();
        } catch (Throwable $exception) {
            $this->alert->danger($exception->getMessage())->flash();
        }

        return redirect()->route('admin.frags.index');
    }

    public function settings(Request $request, string $id): View|RedirectResponse
    {
        $frag = $this->manager->find($id);
        if (!$frag) {
            abort(404);
        }

        if ($request->isMethod('post')) {
            $raw = (string) $request->input('settings', '');
            $object = json_decode($raw);
            if (! $object instanceof \stdClass) {
                $this->alert->danger('Settings must be a JSON object.')->flash();

                return redirect()->route('admin.frags.settings', $id)->withInput();
            }
            $decoded = json_decode($raw, true);
            if (!is_array($decoded)) {
                $this->alert->danger('Settings must be a JSON object.')->flash();

                return redirect()->route('admin.frags.settings', $id)->withInput();
            }
            try {
                $this->manager->saveSettings($id, $decoded);
                $this->alert->success('Frag settings saved.')->flash();
            } catch (Throwable $exception) {
                $this->alert->danger($exception->getMessage())->flash();
            }

            return redirect()->route('admin.frags.settings', $id);
        }

        return view('admin.frags.settings', [
            'frag' => $frag,
            'settings' => json_encode($frag->settings(), JSON_PRETTY_PRINT | JSON_UNESCAPED_SLASHES),
            'schema' => $frag->settingsSchema(),
        ]);
    }

    public function tool(string $id): View|Response
    {
        $frag = $this->manager->find($id);
        if (!$frag || !$frag->enabled) {
            abort(404);
        }
        if ($frag->schemaVersion() >= 2 && !$frag->can('admin')) {
            abort(404);
        }

        $view = $frag->adminView();
        if ($view === null) {
            abort(404);
        }

        $permission = $frag->adminPermission();
        $user = Auth::user();
        if ($permission !== null && ($user === null || !Staff::can($user, $permission))) {
            abort(403);
        }

        ob_start();
        $manager = $this->manager;
        $assets = $this->assets;
        $hooks = $this->hooks;
        try {
            (static function (string $__view) use ($frag, $manager, $assets, $hooks): void {
                $settings = $frag->settings();
                require $__view;
            })($view);
        } catch (Throwable $exception) {
            ob_end_clean();
            throw $exception;
        }

        return response((string) ob_get_clean());
    }

    public function asset(string $id, string $path): Response
    {
        $frag = $this->manager->find($id);
        if (!$frag || !$frag->enabled) {
            abort(404);
        }
        if ($frag->schemaVersion() >= 2 && !$frag->can('assets')) {
            abort(404);
        }

        $file = $frag->safeFile($path);
        if ($file === null || !is_file($file)) {
            abort(404);
        }

        $extension = strtolower((string) pathinfo($file, PATHINFO_EXTENSION));
        $allowed = ['css', 'js', 'png', 'jpg', 'jpeg', 'gif', 'svg', 'webp', 'woff', 'woff2', 'ttf', 'otf', 'map'];
        if (!in_array($extension, $allowed, true) || $extension === 'php') {
            abort(404);
        }

        $mime = File::mimeType($file) ?: 'application/octet-stream';
        if ($extension === 'css') {
            $mime = 'text/css';
        } elseif ($extension === 'js') {
            $mime = 'application/javascript';
        } elseif ($extension === 'svg') {
            $mime = 'image/svg+xml';
        }

        if (filesize($file) > 8 * 1024 * 1024) {
            abort(413);
        }

        return response((string) file_get_contents($file), 200, [
            'Content-Type' => $mime,
            'Cache-Control' => 'public, max-age=3600',
            'X-Content-Type-Options' => 'nosniff',
        ]);
    }

    private function flashWarnings(): void
    {
        foreach ($this->manager->lastWarnings() as $warning) {
            $this->alert->warning($warning)->flash();
        }
    }
}
