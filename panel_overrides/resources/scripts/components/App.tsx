import React, { lazy, useEffect } from 'react';
import '@/plugins/reactUseId';
import { Route, Router, Switch } from 'react-router-dom';
import { StoreProvider } from 'easy-peasy';
import { store } from '@/state';
import { SiteSettings } from '@/state/settings';
import ProgressBar from '@/components/elements/ProgressBar';
import { NotFound } from '@/components/elements/ScreenBlock';
import tw from 'twin.macro';
import GlobalStylesheet from '@/assets/css/GlobalStylesheet';
import { history } from '@/components/history';
import { setupInterceptors } from '@/api/interceptors';
import AuthenticatedRoute from '@/components/elements/AuthenticatedRoute';
import { ServerContext } from '@/state/server';
import '@/assets/tailwind.css';
import Spinner from '@/components/elements/Spinner';
import AiChatDock from '@/components/ai/AiChatDock';

const DashboardRouter = lazy(() => import(/* webpackChunkName: "dashboard-panel" */ '@/routers/DashboardRouter'));
const ServerRouter = lazy(() => import(/* webpackChunkName: "server" */ '@/routers/ServerRouter'));
const AuthenticationRouter = lazy(() => import(/* webpackChunkName: "auth" */ '@/routers/AuthenticationRouter'));

interface ExtendedWindow extends Window {
    SiteConfiguration?: SiteSettings;
    PterodactylUser?: {
        uuid: string;
        username: string;
        email: string;
        /* eslint-disable camelcase */
        name_first?: string;
        name_last?: string;
        avatar_url?: string;
        birthday?: string;
        madeinweb_panel_created_at?: string | null;
        role?: string;
        can_create_panel?: boolean;
        can_access_admin?: boolean;
        root_admin: boolean;
        use_totp: boolean;
        language: string;
        updated_at: string;
        created_at: string;
        /* eslint-enable camelcase */
    };
}

setupInterceptors(history);

const App = () => {
    const { PterodactylUser, SiteConfiguration } = window as ExtendedWindow;
    if (PterodactylUser && !store.getState().user.data) {
        store.getActions().user.setUserData({
            uuid: PterodactylUser.uuid,
            username: PterodactylUser.username,
            email: PterodactylUser.email,
            language: PterodactylUser.language,
            rootAdmin: PterodactylUser.root_admin,
            role: PterodactylUser.role || 'user',
            useTotp: PterodactylUser.use_totp,
            createdAt: new Date(PterodactylUser.created_at),
            updatedAt: new Date(PterodactylUser.updated_at),
            firstName: PterodactylUser.name_first || '',
            lastName: PterodactylUser.name_last || '',
            avatarUrl: PterodactylUser.avatar_url || '',
            birthday: PterodactylUser.birthday || '',
            madeinwebPanelCreatedAt: PterodactylUser.madeinweb_panel_created_at || undefined,
            canCreatePanel: PterodactylUser.can_create_panel === true,
            canAccessAdmin: PterodactylUser.can_access_admin === true,
        });
    }

    if (!store.getState().settings.data) {
        store.getActions().settings.setSettings(SiteConfiguration!);
    }

    useEffect(() => {
        const loadRum = () => {
            window.setTimeout(() => {
                void import('@/plugins/rum').then((m) => m.initRum());
            }, 2500);
        };
        if ('requestIdleCallback' in window) {
            (window as any).requestIdleCallback(loadRum, { timeout: 4000 });
            return;
        }
        loadRum();
    }, []);

    useEffect(() => {
        window.__HEX_AI_NAVIGATE__ = (path: string) => history.push(path);

        return () => {
            delete window.__HEX_AI_NAVIGATE__;
        };
    }, []);

    return (
        <>
            <GlobalStylesheet />
            <StoreProvider store={store}>
                <ProgressBar />
                <div css={tw`mx-auto w-auto`}>
                    <Router history={history}>
                        <Switch>
                            <Route path={'/auth'}>
                                <Spinner.Suspense>
                                    <AuthenticationRouter />
                                </Spinner.Suspense>
                            </Route>
                            <AuthenticatedRoute path={'/server/:id'}>
                                <Spinner.Suspense>
                                    <ServerContext.Provider>
                                        <ServerRouter />
                                    </ServerContext.Provider>
                                </Spinner.Suspense>
                            </AuthenticatedRoute>
                            <AuthenticatedRoute path={'/'}>
                                <Spinner.Suspense>
                                    <DashboardRouter />
                                </Spinner.Suspense>
                            </AuthenticatedRoute>
                            <Route path={'*'}>
                                <NotFound />
                            </Route>
                        </Switch>
                    </Router>
                </div>
                {PterodactylUser && <AiChatDock />}
            </StoreProvider>
        </>
    );
};

export default App;
