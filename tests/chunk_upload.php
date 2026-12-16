<?php
use Pterodactyl\Http\Controllers\Api\Client\Servers\UploadStage;
require __DIR__.'/../panel_overrides/app/Http/Controllers/Api/Client/Servers/UploadStage.php';
function check($ok) { if (!$ok) throw new RuntimeException('upload assertion failed'); }
$root = sys_get_temp_dir().'/upload-'.bin2hex(random_bytes(8));
try {
    $stage = new UploadStage($root);
    $send = function ($stream) { check(stream_get_contents($stream) === 'abcdef'); };
    $call = fn($action, $offset=0, $body='', $owner='u') => $stage->process($owner, 'server', 'id', '/foo', 6, $action, $offset, $body, $send);
    check($call('chunk', 0, 'abc') === 3);
    check($call('status') === 3);
    check($call('chunk', 0, 'abc') === 3);
    check($call('status', 0, '', 'other') === 0);
    foreach ([['chunk', 4, 'x'], ['chunk', 0, 'xyz'], ['chunk', 3, 'toolong'], ['finish', 0, '']] as $args) {
        try { $call(...$args); throw new RuntimeException('accepted invalid chunk'); }
        catch (DomainException $e) { check($e->getCode() === 409); }
    }
    check($call('chunk', 3, 'def') === 6);
    try {
        $stage->process('u', 'server', 'id', '/foo', 6, 'finish', 0, '', function () { throw new RuntimeException('offline'); });
        throw new RuntimeException('failed send was ignored');
    } catch (RuntimeException $error) { check($error->getMessage() === 'offline'); }
    check($call('status') === 6);
    check($call('finish') === -1);
    check($call('status') === -1);
    check($call('chunk', 0, 'abc', 'other') === 3);
    check($call('cancel', 0, '', 'other') === 0);
    check($call('status', 0, '', 'other') === 0);
    foreach (['/../foo', '/.dann_quarantine/a', '/foo\\bar', '/foo/', '/a"b'] as $path) {
        try { $stage->process('u', 's', 'i', $path, 1, 'status', 0, '', $send); throw new RuntimeException('bad path'); }
        catch (DomainException $e) { check($e->getCode() === 422); }
    }
    try { $call('chunk', 0, str_repeat('x', 4194305)); throw new RuntimeException('oversized'); }
    catch (DomainException $e) { check($e->getCode() === 413); }
    $tiny = new UploadStage($root, 4);
    $tiny->process('one','s','i','/x',4,'chunk',0,'1234',$send);
    try { $tiny->process('two','s','i','/x',4,'chunk',0,'1',$send); throw new RuntimeException('quota exceeded'); }
    catch (DomainException $e) { check($e->getCode() === 507); }
    foreach (glob($root.'/*.part') as $part) touch($part, time()-90000);
    check($tiny->process('two','s','i','/x',4,'chunk',0,'1',$send) === 1);
    print "chunk upload ok\n";
} finally {
    foreach (glob($root.'/*') as $file) unlink($file);
    if (is_dir($root)) rmdir($root);
}
