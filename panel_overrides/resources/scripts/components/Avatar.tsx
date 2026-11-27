import React from 'react';
import BoringAvatar, { AvatarProps } from 'boring-avatars';
import { useStoreState } from '@/state/hooks';
import tw from 'twin.macro';

const palette = ['#b7b2a9', '#d8d2c7', '#a29e96', '#76736d', '#716e69'];

type Props = Omit<AvatarProps, 'colors'>;

const _Avatar = ({ variant = 'beam', ...props }: AvatarProps) => (
    <BoringAvatar colors={palette} variant={variant} {...props} />
);

const _UserAvatar = ({ variant = 'beam', ...props }: Omit<Props, 'name'>) => {
    const uuid = useStoreState((state) => state.user.data?.uuid);
    const avatarUrl = useStoreState((state) => state.user.data?.avatarUrl);

    if (avatarUrl) {
        return (
            <img
                src={avatarUrl}
                alt={'avatar'}
                css={tw`w-full h-full rounded-full object-cover`}
                referrerPolicy={'no-referrer'}
                {...(props as React.ImgHTMLAttributes<HTMLImageElement>)}
            />
        );
    }

    return <BoringAvatar colors={palette} name={uuid || 'system'} variant={variant} {...props} />;
};

_Avatar.displayName = 'Avatar';
_UserAvatar.displayName = 'Avatar.User';

const Avatar = Object.assign(_Avatar, {
    User: _UserAvatar,
});

export default Avatar;
