<?php

$assets->addStyle($manager->assetUrl($frag, 'announce.css'));

$hooks->addAction('frags.booted', static function () use ($frag): void {
    logger()->debug('Frag booted', ['frag' => $frag->id]);
});
