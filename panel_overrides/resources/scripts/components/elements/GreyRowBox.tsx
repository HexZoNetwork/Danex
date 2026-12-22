import styled from 'styled-components/macro';
import tw from 'twin.macro';

export default styled.div<{ $hoverable?: boolean }>`
    ${tw`flex rounded-lg no-underline text-neutral-100 items-center p-4 overflow-hidden`};
    background: #12110f;
    border: 1px solid rgba(242, 238, 230, 0.24);
    transition: border-color 150ms cubic-bezier(0.4, 0, 0.2, 1), background 150ms cubic-bezier(0.4, 0, 0.2, 1);

    ${(props) =>
        props.$hoverable !== false &&
        `
        &:hover {
            border-color: rgba(242, 238, 230, 0.42);
            background: #181613;
        }
    `};

    & .icon {
        ${tw`rounded-lg w-14 flex items-center justify-center p-3`};
        background: #181613;
        border: 1px solid rgba(242, 238, 230, 0.36);
        color: #b0aaa0;
    }
`;
