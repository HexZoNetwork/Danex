import React, { forwardRef } from 'react';
import { Form } from 'formik';
import styled from 'styled-components/macro';
import FlashMessageRender from '@/components/FlashMessageRender';
import tw from 'twin.macro';

type Props = React.DetailedHTMLProps<React.FormHTMLAttributes<HTMLFormElement>, HTMLFormElement> & {
    title?: string;
    compact?: boolean;
    hideLogo?: boolean;
    className?: string;
};

const Container = styled.div<{ compact?: boolean }>`
    ${tw`w-full mx-auto px-4 py-6 md:py-10`};
    max-width: ${({ compact }) => (compact ? '590px' : '420px')};
`;

const AuthShell = styled.div`
    ${tw`relative w-full border overflow-hidden`};
    border-radius: 10px;
    background: var(--el7-surface);
    border-color: var(--el7-border-soft);
`;

const Header = styled.div`
    ${tw`relative px-5 pt-5 pb-4 border-b`};
    border-color: var(--el7-border-soft);
`;

const LogoPlate = styled.div`
    ${tw`flex items-center justify-center border`};
    width: 42px;
    height: 42px;
    border-radius: 9px;
    background: var(--el7-surface);
    border-color: var(--el7-border-soft);

    img {
        width: 26px;
        height: 26px;
        object-fit: contain;
        filter: none;
    }
`;

const Product = styled.div`
    ${tw`mt-3 text-xs text-neutral-500`};
`;

const FormTitle = styled.h1`
    ${tw`m-0 mt-1 text-neutral-100 font-medium`};
    font-size: 24px;
    letter-spacing: 0;
`;

const FormPanel = styled.div<{ compact?: boolean }>`
    ${tw`relative`};
    padding: ${({ compact }) => (compact ? '1.15rem' : '1.35rem')};

    @media (min-width: 768px) {
        padding: ${({ compact }) => (compact ? '1.25rem' : '1.5rem')};
    }
`;

const Footer = styled.p`
    ${tw`text-center text-xs mt-4`};
    color: var(--el7-text-dim);
`;

export default forwardRef<HTMLFormElement, Props>(({ title, compact, hideLogo, className, ...props }, ref) => (
    <Container className={className} compact={compact}>
        <FlashMessageRender css={tw`mb-2 px-1`} />
        <Form {...props} ref={ref}>
            <AuthShell>
                {!hideLogo && (
                    <Header>
                        <LogoPlate>
                            <img src={'/assets/svgs/danex.svg'} alt={'Danex'} />
                        </LogoPlate>
                        <Product>Danex</Product>
                        {title && <FormTitle>{title}</FormTitle>}
                    </Header>
                )}
                <FormPanel compact={compact}>{props.children}</FormPanel>
            </AuthShell>
        </Form>
        <Footer>Danex · {new Date().getFullYear()}</Footer>
    </Container>
));
