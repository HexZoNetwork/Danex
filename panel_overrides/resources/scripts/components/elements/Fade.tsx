import React from 'react';
import tw from 'twin.macro';
import styled from 'styled-components/macro';
import CSSTransition, { CSSTransitionProps } from 'react-transition-group/CSSTransition';

export type FadeVariant = 'default' | 'dashboard' | 'server' | 'auth' | 'none';

interface Props extends Omit<CSSTransitionProps, 'timeout' | 'classNames'> {
    timeout: number;
    variant?: FadeVariant;
}

const variantShift = (variant: FadeVariant) => {
    switch (variant) {
        case 'server':
            return { enter: 'translateY(8px)', exit: 'translateY(-4px)' };
        case 'dashboard':
            return { enter: 'translateY(6px)', exit: 'translateY(-4px)' };
        case 'auth':
            return { enter: 'translateY(6px)', exit: 'translateY(-2px)' };
        case 'none':
            return { enter: 'none', exit: 'none' };
        default:
            return { enter: 'translateY(6px)', exit: 'translateY(-4px)' };
    }
};

const Container = styled.div<{ timeout: number; variant: FadeVariant }>`
    .fade-enter,
    .fade-exit,
    .fade-appear {
        will-change: opacity, transform;
    }

    .fade-enter,
    .fade-appear {
        opacity: 0;
        transform: ${({ variant }) => variantShift(variant).enter};

        &.fade-enter-active,
        &.fade-appear-active {
            opacity: 1;
            transform: translateY(0);
            transition: opacity ${(props) => props.timeout}ms var(--el7-ease-out), transform ${(props) => props.timeout}ms var(--el7-ease-out);
        }
    }

    .fade-exit {
        ${tw`opacity-100`};
        transform: translateY(0);

        &.fade-exit-active {
            opacity: 0;
            transform: ${({ variant }) => variantShift(variant).exit};
            transition: opacity ${(props) => Math.max(120, props.timeout - 90)}ms var(--el7-ease), transform ${(props) => Math.max(120, props.timeout - 90)}ms var(--el7-ease);
        }
    }

    @media (prefers-reduced-motion: reduce) {
        .fade-enter,
        .fade-appear,
        .fade-exit,
        .fade-enter-active,
        .fade-appear-active,
        .fade-exit-active {
            transform: none !important;
            transition-property: opacity !important;
            transition-duration: 80ms !important;
        }
    }
`;

const Fade: React.FC<Props> = ({ timeout, variant = 'default', children, ...props }) => (
    <Container timeout={timeout} variant={variant}>
        <CSSTransition timeout={timeout} classNames={'fade'} {...props}>
            {children}
        </CSSTransition>
    </Container>
);
Fade.displayName = 'Fade';

export default Fade;
