import * as React from 'react';
import { lazy, useEffect, useRef, useState } from 'react';
import { Link, NavLink } from 'react-router-dom';
import { FontAwesomeIcon } from '@fortawesome/react-fontawesome';
import { faBell, faCogs, faSignOutAlt } from '@fortawesome/free-solid-svg-icons';
import { useStoreState } from 'easy-peasy';
import { ApplicationStore } from '@/state';
import tw from 'twin.macro';
import styled from 'styled-components/macro';
import http from '@/api/http';
import { getChatNotifications } from '@/api/chat/publicChat';
import SpinnerOverlay from '@/components/elements/SpinnerOverlay';
import Tooltip from '@/components/elements/tooltip/Tooltip';
import Avatar from '@/components/Avatar';

const SearchContainer = lazy(() => import('@/components/dashboard/search/SearchContainer'));

const RightNavigation = styled.div`
    & > a,
    & > button,
    & > .navigation-link {
        ${tw`relative flex items-center justify-center h-full no-underline text-neutral-300 px-3 sm:px-4 cursor-pointer transition-all duration-150`};
        border-left: 1px solid rgba(242, 238, 230, 0.07);
        min-width: 3rem;
        min-height: 3rem;

        &:active,
        &:hover {
            ${tw`text-neutral-100`};
            background: rgba(242, 238, 230, 0.055);
        }

        &.active {
            box-shadow: inset 0 -1px #e8e2d6;
        }
    }

    @media (max-width: 520px) {
        & > a,
        & > button,
        & > .navigation-link {
            min-width: 2.45rem;
            min-height: 2.45rem;
            padding-left: 0.58rem;
            padding-right: 0.58rem;
        }
    }

    @media (max-width: 360px) {
        & > a,
        & > button,
        & > .navigation-link {
            min-width: 2.25rem;
            padding-left: 0.48rem;
            padding-right: 0.48rem;
        }
    }
`;

const Shell = styled.div`
    ${tw`w-full overflow-hidden`};
    position: sticky;
    top: 0;
    z-index: 40;
    background: rgba(10, 9, 8, 0.92);
    border-bottom: 1px solid rgba(242, 238, 230, 0.12);
    backdrop-filter: blur(16px);
    animation: danex-fade-up 300ms var(--el7-ease) both;

    @media (prefers-reduced-motion: reduce) {
        animation: none;
    }
`;

const Brand = styled(Link)`
    ${tw`block truncate text-base sm:text-xl font-header font-semibold px-3 sm:px-4 no-underline transition-colors duration-150`};
    color: #f2eee6;
    letter-spacing: 0.08em;

    &:hover {
        color: #f2eee6;
    }

    img {
        display: inline-block;
        width: 1.02em;
        height: 1.02em;
        margin-right: 0.42rem;
        object-fit: contain;
        vertical-align: -0.1em;
    }

    span {
        margin-left: 0.55rem;
        color: #857f75;
        font-family: ui-monospace, 'SFMono-Regular', 'Cascadia Mono', monospace;
        font-size: 0.58em;
        font-weight: 400;
        letter-spacing: 0.14em;
        text-transform: uppercase;
        vertical-align: 0.12em;
    }

    @media (max-width: 420px) {
        font-size: 0.92rem;
        padding-left: 0.28rem;
        padding-right: 0.2rem;
        letter-spacing: 0.04em;

        span {
            display: none;
        }
    }

    @media (max-width: 360px) {
        font-size: 0.86rem;
    }
`;

const NotificationBadge = styled.span`
    ${tw`absolute flex items-center justify-center text-[10px] font-bold rounded-full`};
    top: 0.68rem;
    right: 0.46rem;
    min-width: 1.1rem;
    height: 1.1rem;
    padding: 0 0.28rem;
    background: #e8e2d6;
    border: 1px solid rgba(10, 9, 8, 0.45);
    color: #0a0908;
    pointer-events: none;
`;

export default () => {
    const name = useStoreState((state: ApplicationStore) => state.settings.data!.name);
    const rootAdmin = useStoreState((state: ApplicationStore) => state.user.data!.rootAdmin);
    const [isLoggingOut, setIsLoggingOut] = useState(false);
    const [unreadNotifications, setUnreadNotifications] = useState(0);
    const isMounted = useRef(true);

    const onTriggerLogout = () => {
        setIsLoggingOut(true);
        http.post('/auth/logout').finally(() => {
            // @ts-expect-error this is valid
            window.location = '/';
        });
    };

    useEffect(() => {
        isMounted.current = true;

        const refreshNotifications = () => {
            getChatNotifications(undefined, 1)
                .then((result) => {
                    if (isMounted.current) {
                        setUnreadNotifications(Math.max(0, result.unreadCount || 0));
                    }
                })
                .catch(() => {
                    // Keep the nav usable if notifications fail.
                });
        };

        refreshNotifications();
        const timer = window.setInterval(refreshNotifications, 30000);
        const onFocus = () => refreshNotifications();
        window.addEventListener('focus', onFocus);

        return () => {
            isMounted.current = false;
            window.clearInterval(timer);
            window.removeEventListener('focus', onFocus);
        };
    }, []);

    return (
        <Shell>
            <SpinnerOverlay visible={isLoggingOut} />
            <div className={'mx-auto w-full grid grid-cols-[2.3rem_minmax(6rem,auto)_minmax(8rem,1fr)] sm:grid-cols-[1fr_auto_1fr] items-center min-h-[3.35rem] sm:h-[3.75rem] max-w-[1220px] min-w-0 px-1 sm:px-0'}>
                <div className={'min-w-0 flex items-center'}>
                    <React.Suspense fallback={null}>
                        <SearchContainer />
                    </React.Suspense>
                </div>
                <div id={'logo'} className={'min-w-0 text-center'}>
                    <Brand to={'/'}>
                        <img src={'/assets/svgs/danex.svg'} alt={''} aria-hidden={'true'} />
                        DANEX <span>Fleet control</span>
                        <span className={'sr-only'}>{name}</span>
                    </Brand>
                </div>
                <RightNavigation className={'flex h-full items-center justify-end'}>
                    {rootAdmin && (
                        <Tooltip placement={'bottom'} content={'Admin'}>
                            <a href={'/admin'} rel={'noreferrer'} aria-label={'Admin'}>
                                <FontAwesomeIcon icon={faCogs} />
                            </a>
                        </Tooltip>
                    )}
                    <Tooltip placement={'bottom'} content={'Notifications'}>
                        <NavLink to={'/notifications'} exact className={'relative'} aria-label={'Notifications'}>
                            <FontAwesomeIcon icon={faBell} />
                            {unreadNotifications > 0 && (
                                <NotificationBadge aria-live={'polite'} aria-label={`${unreadNotifications} unread notifications`}>
                                    {unreadNotifications > 99 ? '99+' : unreadNotifications}
                                </NotificationBadge>
                            )}
                        </NavLink>
                    </Tooltip>
                    <Tooltip placement={'bottom'} content={'Account Settings'}>
                        <NavLink to={'/account'} aria-label={'Account Settings'}>
                            <span className={'flex items-center w-5 h-5'}>
                                <Avatar.User />
                            </span>
                        </NavLink>
                    </Tooltip>
                    <Tooltip placement={'bottom'} content={'Sign Out'}>
                        <button onClick={onTriggerLogout} aria-label={'Sign Out'}>
                            <FontAwesomeIcon icon={faSignOutAlt} />
                        </button>
                    </Tooltip>
                </RightNavigation>
            </div>
        </Shell>
    );
};
