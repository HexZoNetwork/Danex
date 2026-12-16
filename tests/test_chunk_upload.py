from pathlib import Path
import subprocess

panel = Path(__file__).resolve().parents[1] / 'panel_overrides'
routes = (panel / 'routes/api-client.php').read_text()
assert r"Route::get('/history', [Client\Servers\FileController::class, 'history']);" in routes
assert r"Route::post('/upload-chunk', Client\Servers\ChunkUploadController::class)" in routes
controller = (panel / 'app/Http/Controllers/Api/Client/Servers/ChunkUploadController.php').read_text()
for text in ['UploadFileRequest $request', '$request->user()', '$server->uuid', 'getUploadUrl(', 'getDirectory(', 'file.update', 'allow_redirects', 'storage_path(']:
    assert text in controller, text
files = panel / 'resources/scripts/components/server/files'
button = (files / 'UploadButton.tsx').read_text()
progress = (files / 'FileUploadProgress.tsx').read_text()
for text in ['ChunkUpload', '/files/upload-chunk', 'webkitdirectory', 'createDirectories', 'UPLOAD_CONCURRENCY']:
    assert text in button, text
for text in ['Pause', 'Resume', 'Retry', 'Replace', 'Skip', 'cancel()']:
    assert text in progress, text
subprocess.run(['php', str(Path(__file__).with_name('chunk_upload.php'))], check=True)
