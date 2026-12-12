import React from 'react';

const react = React as unknown as { useId?: () => string };

if (typeof react.useId !== 'function') {
    let nextId = 0;
    react.useId = () => `danex-${++nextId}`;
}

export {};
