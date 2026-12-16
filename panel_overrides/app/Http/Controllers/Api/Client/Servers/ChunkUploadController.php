<?php

namespace Pterodactyl\Http\Controllers\Api\Client\Servers;

use GuzzleHttp\Client;
use GuzzleHttp\Exception\TransferException;
use Illuminate\Http\JsonResponse;
use Pterodactyl\Http\Requests\Api\Client\Servers\Files\UploadFileRequest;
use Pterodactyl\Models\Server;
use Pterodactyl\Repositories\Wings\DaemonFileRepository;

final class ChunkUploadController extends FileUploadController
{
    public function __invoke(UploadFileRequest $request, Server $server): JsonResponse
    {
        $data = $request->validate([
            'upload_id' => 'required|uuid',
            'path' => 'required|string|max:4096',
            'size' => 'required|integer|min:0|max:1073741824',
            'action' => 'required|in:chunk,status,finish,cancel',
            'offset' => 'required|integer|min:0|max:1073741824',
            'replace' => 'required|boolean',
            'chunk' => 'required_if:action,chunk|file|max:4096',
        ]);
        $size = (int) $data['size'];
        if ($size > $server->node->upload_size * 1048576 || ($server->disk > 0 && $size > $server->disk * 1048576)) {
            return new JsonResponse(['message' => 'Upload exceeds node or server limit.'], 413);
        }
        $user = $request->user();
        $path = $data['path'];
        $send = function ($stream) use ($server, $path, $data, $user) {
            $directory = dirname($path);
            $name = substr($path, strrpos($path, '/') + 1);
            $files = app(DaemonFileRepository::class)->setServer($server)->getDirectory($directory);
            foreach ($files as $file) {
                if ($file['name'] !== $name) continue;
                if (!$data['replace']) throw new \DomainException('File already exists.', 412);
                if (!$user->can('file.update', $server)) throw new \DomainException('Cannot replace this file.', 403);
            }
            $url = $this->getUploadUrl($server, $user).'&'.http_build_query(['directory' => $directory]);
            $response = (new Client([
                'allow_redirects' => false, 'http_errors' => false, 'timeout' => 300, 'connect_timeout' => 10,
                'verify' => (bool) config('pteroprotect.files.verify_node_tls', true),
            ]))->post($url, ['multipart' => [['name' => 'files', 'filename' => $name, 'contents' => $stream]]]);
            $status = $response->getStatusCode();
            if ($status < 200 || $status >= 300) {
                throw new \DomainException('Wings rejected the upload.', $status >= 400 && $status < 600 ? $status : 502);
            }
        };
        try {
            $offset = (new UploadStage(storage_path('app/private/upload-chunks')))->process(
                (string) $user->id, $server->uuid, $data['upload_id'], $path, $size, $data['action'],
                (int) $data['offset'], $request->file('chunk')?->get() ?? '', $send
            );
            return new JsonResponse(['offset' => $offset]);
        } catch (\DomainException $error) {
            return new JsonResponse(['message' => $error->getMessage()], $error->getCode());
        } catch (TransferException) {
            return new JsonResponse(['message' => 'Wings upload unavailable.'], 502);
        }
    }
}
