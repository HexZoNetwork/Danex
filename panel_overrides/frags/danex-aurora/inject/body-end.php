<?php $accent = (string) ($settings['accent'] ?? '#7cd8ff'); ?>
<style>:root { --danex-aurora: <?= e($accent) ?>; }</style>
<div data-frag="<?= e($frag->id) ?>" hidden></div>
