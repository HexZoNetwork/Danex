import React from 'react';
import tw from 'twin.macro';
import styled from 'styled-components/macro';

const Wrapper = styled.div`
    ${tw`w-full overflow-x-auto px-2 sm:px-4 py-2`};
    position: relative;
    background: rgba(10, 9, 8, 0.92);
    border-top: 1px solid rgba(242, 238, 230, 0.06);
    border-bottom: 1px solid rgba(242, 238, 230, 0.12);
    backdrop-filter: blur(12px);
    -webkit-overflow-scrolling: touch;
    scrollbar-width: none;

    &::-webkit-scrollbar {
        display: none;
    }
`;

const Inner = styled.div`
    ${tw`mx-auto w-full max-w-[1200px]`};

    > div {
        ${tw`inline-flex min-w-full items-center gap-2`};
    }

    a {
        ${tw`text-[12px] sm:text-[13px] text-neutral-400 no-underline px-3 sm:px-4 py-2 whitespace-nowrap border rounded-md`};
        position: relative;
        background: transparent;
        border-color: transparent;
        transition: color 160ms var(--el7-ease), border-color 160ms var(--el7-ease), background 160ms var(--el7-ease);
    }

    a:hover {
        color: #f2eee6;
        background: var(--el7-surface-strong);
        border-color: var(--el7-border-soft);
    }

    a.active {
        color: #f2eee6;
        background: rgba(242, 238, 230, 0.08);
        border-color: transparent;
        box-shadow: inset 0 -2px 0 var(--el7-accent);
    }

    @media (max-width: 960px) {
        > div {
            gap: 0.35rem;
        }

        a {
            padding-left: 0.6rem;
            padding-right: 0.6rem;
            font-size: 12px;
        }
    }

    @media (max-width: 640px) {
        ${tw`px-2 py-2`}

        > div {
            ${tw`gap-1`}
        }

        a {
            ${tw`px-2 py-2 text-[11px]`};
            min-height: 2.5rem;
            display: inline-flex;
            align-items: center;
            border-radius: 7px;
        }
    }

    @media (max-width: 400px) {
        > div {
            gap: 0.18rem;
        }

        a {
            padding-left: 0.38rem;
            padding-right: 0.38rem;
        }
    }
`;

type Props = {
    children: React.ReactNode;
};

export default ({ children }: Props) => (
    <Wrapper>
        <Inner>{children}</Inner>
    </Wrapper>
);
