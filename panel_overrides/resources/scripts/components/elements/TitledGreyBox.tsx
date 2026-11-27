import React, { memo } from 'react';
import { FontAwesomeIcon } from '@fortawesome/react-fontawesome';
import { IconProp } from '@fortawesome/fontawesome-svg-core';
import tw from 'twin.macro';
import isEqual from 'react-fast-compare';

interface Props {
    icon?: IconProp;
    title: string | React.ReactNode;
    className?: string;
    children: React.ReactNode;
}

const TitledGreyBox = ({ icon, title, children, className }: Props) => (
    <div
        css={tw`rounded-lg shadow-md border overflow-hidden`}
        className={className}
        style={{ background: '#12110f', borderColor: 'rgba(242, 238, 230, 0.24)' }}
    >
        <div css={tw`rounded-t p-3 border-b`} style={{ background: '#181613', borderColor: 'rgba(242, 238, 230, 0.18)' }}>
            {typeof title === 'string' ? (
                <p css={tw`text-sm tracking-wide text-neutral-200`}>
                    {icon && <FontAwesomeIcon icon={icon} css={tw`mr-2 text-neutral-300`} />}
                    {title}
                </p>
            ) : (
                title
            )}
        </div>
        <div css={tw`p-3`}>{children}</div>
    </div>
);

export default memo(TitledGreyBox, isEqual);
