import React, { useState } from 'react';
import { FontAwesomeIcon } from '@fortawesome/react-fontawesome';
import { faSearch } from '@fortawesome/free-solid-svg-icons';
import useEventListener from '@/plugins/useEventListener';
import SearchModal from '@/components/dashboard/search/SearchModal';
import Tooltip from '@/components/elements/tooltip/Tooltip';
import styled from 'styled-components/macro';
import tw from 'twin.macro';

const SearchShell = styled.button`
    ${tw`hidden md:flex items-center h-9 rounded-full border px-3 text-left transition-all duration-200`};
    width: clamp(14rem, 24vw, 24rem);
    background: #0d0c0a;
    border-color: rgba(242, 238, 230, 0.22);
    color: #948e84;
    box-shadow: inset 0 1px 0 rgba(242, 238, 230, 0.04);

    &:hover,
    &:focus {
        border-color: rgba(242, 238, 230, 0.62);
        background: #181613;
        color: #d8d2c7;
        box-shadow: 0 0 0 2px rgba(242, 238, 230, 0.12);
    }
`;

const IconButton = styled.button`
    ${tw`md:hidden flex items-center justify-center leading-none rounded border transition`};
    width: 2.1rem;
    height: 2.1rem;
    background: #0d0c0a;
    border-color: rgba(242, 238, 230, 0.22);
    color: #d8d2c7;

    &:hover {
        background: #181613;
        border-color: rgba(242, 238, 230, 0.58);
        box-shadow: none;
    }
`;

export default () => {
    const [visible, setVisible] = useState(false);
    const shortcutLabel =
        typeof navigator !== 'undefined' && /Mac|iPhone|iPad/.test(navigator.platform) ? '⌘ /' : 'Ctrl /';

    useEventListener('keydown', (e: KeyboardEvent) => {
        if (['input', 'textarea'].indexOf(((e.target as HTMLElement).tagName || 'input').toLowerCase()) < 0) {
            if (!visible && (e.metaKey || e.ctrlKey) && e.key.toLowerCase() === '/') {
                setVisible(true);
            }
        }
    });

    return (
        <>
            {visible && <SearchModal appear visible={visible} onDismissed={() => setVisible(false)} />}
            <SearchShell type={'button'} onClick={() => setVisible(true)} aria-label={'Search servers'}>
                <FontAwesomeIcon icon={faSearch} css={tw`mr-3 text-neutral-300`} />
                <span css={tw`flex-1 text-sm truncate`}>Search servers</span>
                <span css={tw`text-[10px] border rounded px-1.5 py-0.5`} style={{ borderColor: 'rgba(242, 238, 230, 0.24)', color: '#948e84' }}>
                    {shortcutLabel}
                </span>
            </SearchShell>
            <Tooltip placement={'bottom'} content={'Search'}>
                <IconButton type={'button'} onClick={() => setVisible(true)} aria-label={'Search servers'}>
                    <FontAwesomeIcon icon={faSearch} />
                </IconButton>
            </Tooltip>
        </>
    );
};
