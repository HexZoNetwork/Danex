import React, { useEffect, useState } from 'react';
import { ServerContext } from '@/state/server';
import { Actions, useStoreActions } from 'easy-peasy';
import { ApplicationStore } from '@/state';
import Spinner from '@/components/elements/Spinner';
import AddSubuserButton from '@/components/server/users/AddSubuserButton';
import UserRow from '@/components/server/users/UserRow';
import FlashMessageRender from '@/components/FlashMessageRender';
import getServerSubusers from '@/api/server/users/getServerSubusers';
import { httpErrorToHuman } from '@/api/http';
import Can from '@/components/elements/Can';
import ServerContentBlock from '@/components/elements/ServerContentBlock';
import tw from 'twin.macro';

export default () => {
    const [loading, setLoading] = useState(true);

    const uuid = ServerContext.useStoreState((state) => state.server.data!.uuid);
    const subusers = ServerContext.useStoreState((state) => state.subusers.data);
    const setSubusers = ServerContext.useStoreActions((actions) => actions.subusers.setSubusers);

    const getPermissions = useStoreActions((actions: Actions<ApplicationStore>) => actions.permissions.getPermissions);
    const { addError, clearFlashes } = useStoreActions((actions: Actions<ApplicationStore>) => actions.flashes);

    useEffect(() => {
        clearFlashes('users');
        getServerSubusers(uuid)
            .then((subusers) => setSubusers(subusers))
            .catch((error) => {
                console.error(error);
                addError({ key: 'users', message: httpErrorToHuman(error) });
            })
            .finally(() => setLoading(false));
    }, []);

    useEffect(() => {
        getPermissions().catch((error) => {
            addError({ key: 'users', message: httpErrorToHuman(error) });
            console.error(error);
        });
    }, []);

    return (
        <ServerContentBlock title={'Users'}>
            <FlashMessageRender byKey={'users'} css={tw`mb-4`} />
            <section className={'el7-panel'}>
                <header
                    className={'flex flex-col gap-3 border-b px-5 py-4 sm:flex-row sm:items-center sm:justify-between'}
                    style={{ borderColor: 'var(--el7-border-soft)' }}
                >
                    <div>
                        <h1 className={'text-base font-medium'} style={{ color: 'var(--el7-text)' }}>
                            Subusers
                        </h1>
                        <p className={'mt-0.5 text-xs'} style={{ color: 'var(--el7-text-muted)' }}>
                            {subusers.length} {subusers.length === 1 ? 'account' : 'accounts'}
                        </p>
                    </div>
                    <Can action={'user.create'}>
                        <div>
                            <AddSubuserButton />
                        </div>
                    </Can>
                </header>
                {loading && !subusers.length ? (
                    <div
                        className={'flex items-center gap-3 px-5 py-8 text-sm sm:px-6 sm:py-10'}
                        style={{ color: 'var(--el7-text-muted)' }}
                    >
                        <Spinner size={'small'} />
                        <span>Loading subusers</span>
                    </div>
                ) : !subusers.length ? (
                    <div className={'px-5 py-8 sm:px-6 sm:py-10'}>
                        <p className={'text-sm font-medium'} style={{ color: 'var(--el7-text)' }}>
                            No subusers yet
                        </p>
                        <p className={'mt-1 max-w-xl text-sm'} style={{ color: 'var(--el7-text-muted)' }}>
                            Add a panel account to give it access to this server with the permissions you choose
                        </p>
                    </div>
                ) : (
                    <div className={'p-4 sm:p-5'}>
                        {subusers.map((subuser) => (
                            <UserRow key={subuser.uuid} subuser={subuser} />
                        ))}
                    </div>
                )}
            </section>
        </ServerContentBlock>
    );
};
