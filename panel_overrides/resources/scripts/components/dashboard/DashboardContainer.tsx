import React, { useEffect, useState } from 'react';
import { Server } from '@/api/server/getServer';
import getServers from '@/api/getServers';
import ServerRow from '@/components/dashboard/ServerRow';
import Spinner from '@/components/elements/Spinner';
import PageContentBlock from '@/components/elements/PageContentBlock';
import useFlash from '@/plugins/useFlash';
import { useStoreState } from 'easy-peasy';
import { usePersistedState } from '@/plugins/usePersistedState';
import tw from 'twin.macro';
import useSWR from 'swr';
import { PaginatedResult } from '@/api/http';
import Pagination from '@/components/elements/Pagination';
import { useLocation } from 'react-router-dom';
import { FontAwesomeIcon } from '@fortawesome/react-fontawesome';
import { faBorderAll, faList } from '@fortawesome/free-solid-svg-icons';

const SERVERS_PER_PAGE = 6;

export default () => {
    const { pathname, search } = useLocation();
    const defaultPage = Number(new URLSearchParams(search).get('page') || '1');

    const [page, setPage] = useState(!isNaN(defaultPage) && defaultPage > 0 ? defaultPage : 1);
    const { clearFlashes, clearAndAddHttpError } = useFlash();
    const uuid = useStoreState((state) => state.user.data!.uuid);
    const rootAdmin = useStoreState((state) => state.user.data!.rootAdmin);
    const [showOnlyAdmin, setShowOnlyAdmin] = usePersistedState(`${uuid}:show_all_servers`, false);
    const [denseMode, setDenseMode] = usePersistedState(`${uuid}:server_grid_dense`, false);

    const { data: servers, error } = useSWR<PaginatedResult<Server>>(
        ['/api/client/servers', showOnlyAdmin && rootAdmin, page, SERVERS_PER_PAGE],
        () => getServers({ page, perPage: SERVERS_PER_PAGE, type: showOnlyAdmin && rootAdmin ? 'admin' : undefined })
    );

    useEffect(() => {
        setPage(1);
    }, [showOnlyAdmin]);

    useEffect(() => {
        if (!servers) return;
        if (servers.pagination.currentPage > 1 && !servers.items.length) {
            setPage(1);
        }
    }, [servers?.pagination.currentPage]);

    useEffect(() => {
        // Don't use react-router to handle changing this part of the URL, otherwise it
        // triggers a needless re-render. We just want to track this in the URL incase the
        // user refreshes the page.
        window.history.replaceState(null, document.title, page <= 1 ? pathname : `${pathname}?page=${page}`);
    }, [page, pathname]);

    useEffect(() => {
        if (error) clearAndAddHttpError({ key: 'dashboard', error });
        if (!error) clearFlashes('dashboard');
    }, [error]);

    const serverList = servers?.items ?? [];
    const totalCount = serverList.length;
    const readyCount = serverList.filter((server) => server.status === null).length;
    const allReady = totalCount > 0 && readyCount === totalCount;
    const heroHeadline = !servers ? 'Loading fleet.' : allReady ? 'Fleet ready.' : 'Attention needed.';
    const heroDetail = !servers
        ? 'Reading server telemetry.'
        : totalCount === 0
        ? 'No servers on this account.'
        : allReady
        ? 'Every server is responding.'
        : `${readyCount} of ${totalCount} servers responding.`;

    return (
        <PageContentBlock title={'Dashboard'} showFlashKey={'dashboard'} className={'danex-page-home'}>
            <section className={'danex-hero'}>
                <div>
                    <p className={'danex-eyebrow'}>Fleet / Overview</p>
                    <h1>
                        {heroHeadline}
                        <br />
                        <span>{heroDetail}</span>
                    </h1>
                    <p className={'danex-hero-lede'}>Live resource telemetry from every server on this account.</p>
                </div>
                <div className={'danex-hero-meta'} aria-label={'Fleet summary'}>
                    <div>
                        <span>Fleet</span>
                        <strong>{servers ? String(totalCount).padStart(2, '0') : '—'}</strong>
                    </div>
                    <div>
                        <span>Ready</span>
                        <strong>{servers ? String(readyCount).padStart(2, '0') : '—'}</strong>
                    </div>
                    <div>
                        <span>Scope</span>
                        <strong>{rootAdmin && showOnlyAdmin ? 'ADMIN' : 'PERSONAL'}</strong>
                    </div>
                </div>
            </section>
            <div css={tw`my-3 flex items-center justify-between gap-2 rounded-lg border px-2 py-2 sm:my-4 sm:flex-wrap sm:px-3`} style={{ background: 'var(--el7-surface)', borderColor: 'var(--el7-border-soft)' }}>
                <div>
                    {rootAdmin && (
                        <button
                            type={'button'}
                            css={tw`min-h-[2.4rem] max-w-[10.5rem] rounded-md border px-2.5 text-[10px] tracking-wide transition sm:h-9 sm:max-w-none sm:px-3 sm:text-xs`}
                            style={{
                                background: showOnlyAdmin ? 'var(--el7-accent)' : 'transparent',
                                color: showOnlyAdmin ? 'var(--el7-bg-1)' : 'var(--el7-text-muted)',
                                borderColor: showOnlyAdmin ? 'var(--el7-accent)' : 'var(--el7-border-soft)',
                                boxShadow: 'none',
                            }}
                            aria-pressed={showOnlyAdmin}
                            aria-label={showOnlyAdmin ? 'Show only your servers' : 'Show all admin servers'}
                            onClick={() => setShowOnlyAdmin((s) => !s)}
                        >
                            <span className={'hidden sm:inline'}>{showOnlyAdmin ? 'Showing all admin servers' : 'Showing your servers'}</span>
                            <span className={'sm:hidden'}>{showOnlyAdmin ? 'All servers' : 'My servers'}</span>
                        </button>
                    )}
                </div>
                <div css={tw`flex flex-wrap items-center justify-end gap-2`}>
                    <div css={tw`flex items-center gap-1 rounded-md border p-1`} style={{ background: 'var(--el7-bg-1)', borderColor: 'var(--el7-border-soft)' }}>
                        <button
                            type={'button'}
                            aria-label={'Comfort box view'}
                            aria-pressed={!denseMode}
                            data-active={!denseMode}
                            className={'danex-view-toggle h-10 w-10 sm:h-9 sm:w-9 rounded flex items-center justify-center transition'}
                            onClick={() => setDenseMode(false)}
                        >
                            <FontAwesomeIcon icon={faBorderAll} />
                        </button>
                        <button
                            type={'button'}
                            aria-label={'Dense row view'}
                            aria-pressed={denseMode}
                            data-active={denseMode}
                            className={'danex-view-toggle h-10 w-10 sm:h-9 sm:w-9 rounded flex items-center justify-center transition'}
                            onClick={() => setDenseMode(true)}
                        >
                            <FontAwesomeIcon icon={faList} />
                        </button>
                    </div>
                </div>
            </div>
            {!servers ? (
                <Spinner centered size={'large'} />
            ) : (
                <Pagination data={servers} onPageSelect={setPage}>
                    {({ items }) =>
                        items.length > 0 ? (
                            <div css={denseMode ? tw`space-y-2` : tw`grid grid-cols-1 lg:grid-cols-2 2xl:grid-cols-3 gap-3`}>
                                {items.map((server, index) => (
                                    <ServerRow
                                        key={server.uuid}
                                        server={server}
                                        compact={denseMode}
                                        eager={index < 3}
                                    />
                                ))}
                            </div>
                        ) : (
                            <p css={tw`text-center text-sm text-neutral-400`}>
                                {showOnlyAdmin
                                    ? 'There are no other servers to display.'
                                    : 'There are no servers associated with your account.'}
                            </p>
                        )
                    }
                </Pagination>
            )}
        </PageContentBlock>
    );
};
