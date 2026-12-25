<?php

namespace Pterodactyl\Jobs\Nodes;

use Illuminate\Bus\Queueable;
use Illuminate\Contracts\Queue\ShouldQueue;
use Illuminate\Foundation\Bus\Dispatchable;
use Illuminate\Queue\InteractsWithQueue;
use Illuminate\Queue\SerializesModels;
use Illuminate\Support\Facades\Cache;
use Illuminate\Support\Facades\Crypt;
use Illuminate\Support\Facades\Http;
use Pterodactyl\Models\Node;
use Pterodactyl\Models\NodeAutoConfigRun;
use Pterodactyl\Services\Nodes\AutoConfigure\RemoteProvisioner;
use Pterodactyl\Services\Nodes\AutoConfigure\RemoteScriptBuilder;
use Pterodactyl\Services\Nodes\AutoConfigure\RunLogger;
use Throwable;

class ExecuteNodeAutoConfigureJob implements ShouldQueue
{
    use Dispatchable;
    use InteractsWithQueue;
    use Queueable;
    use SerializesModels;

    public int $tries = 1;

    public int $timeout = 300;

    public function __construct(private int $runId)
    {
    }

    public function handle(RemoteProvisioner $provisioner, RemoteScriptBuilder $builder, RunLogger $logger): void
    {
        $run = NodeAutoConfigRun::query()->find($this->runId);
        if (!$run || $run->status === NodeAutoConfigRun::STATUS_CANCELED) {
            return;
        }

        $run->status = NodeAutoConfigRun::STATUS_RUNNING;
        $run->started_at = now();
        $run->save();

        $logger->log($run, 'info', 'preflight', 'Starting auto-configure run.', ['target' => $run->target_host], 'run_started');

        $publicKey = (string) ($run->requested_payload['ephemeral_public_key'] ?? '');
        $password = '';
        $privateKey = '';
        $keyInstalled = false;
        $expectedFingerprint = (string) ($run->requested_payload['expected_host_fingerprint'] ?? '');
        $node = Node::query()->find((int) $run->node_id);
        $nodeYamlB64 = $node ? base64_encode($node->getYamlConfiguration()) : '';

        try {
            $password = Crypt::decryptString((string) $run->encrypted_password);
            $privateKey = Crypt::decryptString((string) $run->encrypted_private_key);
            $bootstrap = $provisioner->bootstrapWithPassword(
                (string) $run->target_host,
                (int) $run->target_port,
                (string) $run->target_username,
                $password,
                $publicKey,
                (int) $run->max_ssh_timeout_sec,
                $expectedFingerprint
            );
            $run->host_fingerprint = (string) ($bootstrap['host_fingerprint'] ?? '');
            $run->save();
            $keyInstalled = true;

            $hostKeyPolicy = (string) $run->host_key_policy;
            if ($hostKeyPolicy === 'strict_pinned') {
                $logger->log($run, 'info', 'bootstrap', 'Pinned host fingerprint validated.', [], 'bootstrap_fingerprint_ok');
            }

            $logger->log($run, 'info', 'bootstrap', 'Password bootstrap completed, ephemeral key installed.', [], 'bootstrap_ok');

            $script = $builder->render(
                (int) $run->wings_port,
                (string) $run->fallback_port_range,
                (string) ($run->requested_payload['firewall_mode'] ?? 'auto'),
                $nodeYamlB64,
                (bool) ($run->requested_payload['protected_mode'] ?? false),
                (string) ($node?->fqdn ?? '')
            );

            $exec = $provisioner->runWithPrivateKey(
                (string) $run->target_host,
                (int) $run->target_port,
                (string) $run->target_username,
                $privateKey,
                $script,
                (int) $run->max_ssh_timeout_sec,
                $expectedFingerprint
            );

            $logger->log($run, 'info', 'remote_install', 'Remote installer executed.', [
                'exit_code' => $exec['exit_code'] ?? null,
                'output' => mb_substr((string) ($exec['output'] ?? ''), 0, 6000),
            ], 'remote_exec_done');

            if ((int) ($exec['exit_code'] ?? -1) !== 0) {
                throw new \RuntimeException('remote_installer_failed');
            }

            $output = (string) ($exec['output'] ?? '');
            if (preg_match('/SELECTED_WINGS_PORT=(\d{1,5})/', $output, $matches) !== 1) {
                throw new \RuntimeException('selected_wings_port_missing');
            }
            $selectedPort = (int) $matches[1];
            if ($selectedPort < 1 || $selectedPort > 65535) {
                throw new \RuntimeException('selected_wings_port_invalid');
            }
            $run->wings_port = $selectedPort;
            $run->save();

            $node = Node::query()->find((int) $run->node_id);
            if (!$node) {
                throw new \RuntimeException('node_missing_after_configure');
            }
            $protectedMode = (bool) ($run->requested_payload['protected_mode'] ?? false);
            $node->daemonListen = $selectedPort;
            $node->scheme = 'https';
            $node->behind_proxy = $protectedMode;
            $node->save();
            Cache::forget('pteroprotect:csp-node-connect-sources');
            $logger->log($run, 'info', 'panel_sync', 'Synchronized panel node connection settings.', [
                'daemonListen' => $selectedPort,
                'scheme' => 'https',
                'behind_proxy' => $protectedMode,
            ], 'panel_node_synced');

            $this->verifyPanelCanReachNode($node, $run, $logger);

            $run->status = NodeAutoConfigRun::STATUS_SUCCESS;
            $run->finished_at = now();
            $run->save();
            $logger->log($run, 'info', 'finalize', 'Auto-configure finished successfully.', [], 'run_success');
        } catch (Throwable $e) {
            $run->status = NodeAutoConfigRun::STATUS_FAILED;
            $run->last_error_code = 'auto_config_failed';
            $run->last_error_message = $e->getMessage();
            $run->finished_at = now();
            $run->save();
            $logger->log($run, 'error', 'failed', 'Auto-configure failed.', ['error' => $e->getMessage()], 'run_failed');
            throw $e;
        } finally {
            if ($keyInstalled && $privateKey !== '' && $publicKey !== '') {
                try {
                    $provisioner->revokeEphemeralKey(
                        (string) $run->target_host,
                        (int) $run->target_port,
                        (string) $run->target_username,
                        $privateKey,
                        $publicKey,
                        (int) $run->max_ssh_timeout_sec,
                        $expectedFingerprint
                    );
                } catch (Throwable $revokeError) {
                    $logger->log($run, 'error', 'cleanup', 'Ephemeral key revocation failed.', ['error' => $revokeError->getMessage()], 'revoke_failed');
                }
            }

            $run->encrypted_password = null;
            $run->encrypted_private_key = null;
            $run->save();
        }
    }

    private function verifyPanelCanReachNode(Node $node, NodeAutoConfigRun $run, RunLogger $logger): void
    {
        $host = trim((string) $node->fqdn);
        $port = (int) $node->daemonListen;
        if ($host === '' || $port < 1 || $port > 65535) {
            throw new \RuntimeException('panel_to_node_target_invalid');
        }

        $url = sprintf('https://%s:%d/api/system', $host, $port);
        $lastError = '';
        for ($attempt = 1; $attempt <= 3; $attempt++) {
            try {
                $response = Http::connectTimeout(5)->timeout(10)
                    ->withHeaders(['User-Agent' => 'GuzzleHttp/7 pteroprotect-panel-reach'])
                    ->get($url);
                $status = $response->status();
                if (in_array($status, [200, 401, 403], true)) {
                    $logger->log($run, 'info', 'panel_reach', 'Panel reached the node Wings API.', [
                        'url' => $url,
                        'status' => $status,
                    ], 'panel_reach_ok');
                    return;
                }
                $lastError = 'http_' . $status;
            } catch (Throwable $e) {
                $lastError = $e->getMessage();
            }
            if ($attempt < 3) {
                sleep(2);
            }
        }

        $logger->log($run, 'error', 'panel_reach', 'Panel could not reach the node Wings API after configure.', [
            'url' => $url,
            'error' => mb_substr($lastError, 0, 500),
        ], 'panel_reach_failed');
        throw new \RuntimeException('panel_to_node_unreachable');
    }
}
