import React from 'react';
import { Route } from 'react-router';
import { SwitchTransition } from 'react-transition-group';
import Fade, { FadeVariant } from '@/components/elements/Fade';
import styled from 'styled-components/macro';
import tw from 'twin.macro';

const StyledSwitchTransition = styled(SwitchTransition)<{ $variant: FadeVariant }>`
    ${tw`relative`};
`;

type Props = {
    variant?: FadeVariant;
    includeSearch?: boolean;
};

const TransitionRouter: React.FC<Props> = ({ children, variant = 'default', includeSearch = true }) => {
    return (
        <Route
            render={({ location }) => (
                <StyledSwitchTransition $variant={variant}>
                    <Fade timeout={340} key={location.pathname + (includeSearch ? location.search : '')} variant={variant} in appear unmountOnExit>
                        <section>{children}</section>
                    </Fade>
                </StyledSwitchTransition>
            )}
        />
    );
};

export default TransitionRouter;
