import React from 'react';
import styled, { css } from 'styled-components/macro';
import tw from 'twin.macro';
import Spinner from '@/components/elements/Spinner';

interface Props {
    isLoading?: boolean;
    size?: 'xsmall' | 'small' | 'large' | 'xlarge';
    color?: 'green' | 'red' | 'yellow' | 'primary' | 'grey';
    isSecondary?: boolean;
}

const ButtonStyle = styled.button<Omit<Props, 'isLoading'>>`
    ${tw`relative inline-flex items-center justify-center rounded text-sm font-medium transition-all duration-150 border`};
    gap: 0.45rem;
    min-height: 38px;
    line-height: 1.15;
    text-align: center;
    vertical-align: middle;
    overflow: hidden;
    background: #e8e2d6;
    border-color: rgba(10, 9, 8, 0.28);
    color: #0a0908;
    box-shadow: inset 0 1px 0 rgba(242, 238, 230, 0.28);

    &:hover:not(:disabled) {
        transform: translateY(-1px);
        background: #f2eee6;
        border-color: #f2eee6;
        box-shadow: 0 10px 24px rgba(0, 0, 0, 0.24);
    }

    &:active:not(:disabled) {
        transform: translateY(0) scale(0.99);
    }

    ${(props) =>
        props.color === 'green' &&
        css`
            background: var(--el7-surface-strong);
            border-color: rgba(232, 226, 214, 0.34);
            color: var(--el7-text);
        `};

    ${(props) =>
        props.color === 'red' &&
        css`
            background: var(--el7-surface-strong);
            border-color: rgba(216, 195, 184, 0.42);
            color: var(--el7-text);
        `};

    ${(props) =>
        props.color === 'yellow' &&
        css`
            background: var(--el7-surface-strong);
            border-color: rgba(176, 170, 160, 0.42);
            color: var(--el7-text);
        `};

    ${(props) =>
        props.color === 'grey' &&
        css`
            background: var(--el7-surface-strong);
            border-color: var(--el7-border-soft);
            color: var(--el7-text-muted);
        `};

    ${(props) => props.size === 'xsmall' && tw`px-2 py-1 text-xs`};
    ${(props) =>
        props.size === 'xsmall' &&
        css`
            min-height: 28px;
        `};
    ${(props) => (!props.size || props.size === 'small') && tw`px-4 py-2`};
    ${(props) => props.size === 'large' && tw`px-5 py-3 text-sm`};
    ${(props) =>
        props.size === 'large' &&
        css`
            min-height: 46px;
        `};
    ${(props) => props.size === 'xlarge' && tw`px-5 py-4 w-full`};
    ${(props) =>
        props.size === 'xlarge' &&
        css`
            min-height: 50px;
        `};

    ${(props) =>
        props.isSecondary &&
        css`
            background: var(--el7-surface-strong);
            border-color: var(--el7-border);
            color: var(--el7-text-muted);
            box-shadow: none;

            &:hover:not(:disabled) {
                background: var(--el7-surface-raised);
                border-color: var(--el7-accent);
                color: var(--el7-text);
                box-shadow: none;
            }
        `};

    &:disabled {
        opacity: 0.55;
        cursor: default;
        transform: none;
        box-shadow: none;
    }
`;

type ComponentProps = Omit<JSX.IntrinsicElements['button'], 'ref' | keyof Props> & Props;

const Button: React.FC<ComponentProps> = ({ children, isLoading, ...props }) => (
    <ButtonStyle {...props}>
        {isLoading && (
            <div css={tw`flex absolute justify-center items-center w-full h-full left-0 top-0`}>
                <Spinner size={'small'} />
            </div>
        )}
        <span css={isLoading ? tw`relative z-10 inline-flex items-center justify-center gap-2 text-transparent` : tw`relative z-10 inline-flex items-center justify-center gap-2`}>{children}</span>
    </ButtonStyle>
);

type LinkProps = Omit<JSX.IntrinsicElements['a'], 'ref' | keyof Props> & Props;

const LinkButton: React.FC<LinkProps> = (props) => <ButtonStyle as={'a'} {...props} />;

export { LinkButton, ButtonStyle };
export default Button;
