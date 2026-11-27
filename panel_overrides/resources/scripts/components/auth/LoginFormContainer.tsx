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
    max-width: ${({ compact }) => (compact ? '590px' : '460px')};
`;

const AuthShell = styled.div`
    ${tw`relative w-full border overflow-hidden`};
    border-radius: 14px;
    background: var(--el7-surface);
    border-color: var(--el7-border-soft);
    box-shadow: var(--el7-shadow);
`;

const Header = styled.div`
    ${tw`relative px-5 pt-5 pb-4 border-b`};
    border-color: var(--el7-border-soft);
    background: var(--el7-surface-strong);
`;

const LogoPlate = styled.div`
    ${tw`flex items-center justify-center border`};
    width: 46px;
    height: 46px;
    border-radius: 11px;
    background: var(--el7-surface);
    border-color: var(--el7-border-soft);

    img {
        width: 28px;
        height: 28px;
        object-fit: contain;
        filter: grayscale(1) brightness(1.55) contrast(0.9);
    }
`;

const Product = styled.div`
    ${tw`mt-4 text-[10px] tracking-wide text-neutral-500 font-semibold`};
`;

const FormTitle = styled.h1`
    ${tw`m-0 mt-1 text-neutral-100 font-medium`};
    font-size: 22px;
    letter-spacing: -0.02em;
`;

const FormPanel = styled.div<{ compact?: boolean }>`
    ${tw`relative`};
    padding: ${({ compact }) => (compact ? '1.15rem' : '1.35rem')};

    @media (min-width: 768px) {
        padding: ${({ compact }) => (compact ? '1.25rem' : '1.5rem')};
    }
`;

const Footer = styled.p`
    ${tw`text-center text-[10px] mt-3 uppercase`};
    color: var(--el7-text-dim);
    letter-spacing: 0.14em;
`;

export default forwardRef<HTMLFormElement, Props>(({ title, compact, hideLogo, className, ...props }, ref) => (
    <Container className={className} compact={compact}>
        <FlashMessageRender css={tw`mb-2 px-1`} />
        <Form {...props} ref={ref}>
            <AuthShell>
                {!hideLogo && (
                    <Header>
                        <LogoPlate>
                            <img src={'/assets/svgs/pterodactyl.svg'} alt={'Pterodactyl'} />
                        </LogoPlate>
                        <Product>Pterodactyl Panel</Product>
                        {title && <FormTitle>{title}</FormTitle>}
                    </Header>
                )}
                <FormPanel compact={compact}>{props.children}</FormPanel>
            </AuthShell>
        </Form>
        <Footer>DANEX / {new Date().getFullYear()}</Footer>
    </Container>
));
