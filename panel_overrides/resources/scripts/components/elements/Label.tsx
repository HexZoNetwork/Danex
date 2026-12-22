import styled from 'styled-components/macro';
import tw from 'twin.macro';

const Label = styled.label<{ isLight?: boolean }>`
    ${tw`block text-xs font-medium mb-1 sm:mb-2`};
    color: var(--el7-text-muted, #b0aaa0);
`;

export default Label;
