import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import ProjectSearch from './ProjectSearch';
jest.mock('@/api/http', () => ({}), { virtual: true });
jest.mock(
    '@/state/server',
    () => ({
        ServerContext: {
            useStoreState: (select: any) =>
                select({ server: { data: { id: 'demo', uuid: 'demo' } }, socket: { connected: false } }),
        },
    }),
    { virtual: true }
);
jest.mock('@/components/server/events', () => ({ SocketEvent: {}, SocketRequest: {} }), { virtual: true });
jest.mock('@/plugins/usePermissions', () => ({ usePermissions: () => [true, true] }), { virtual: true });
jest.mock('react-router', () => ({ useHistory: () => ({}), useLocation: () => ({ pathname: '/server/demo/files' }) }));
it('renders the search launcher without props', () => {
    expect(renderToStaticMarkup(<ProjectSearch />)).toContain('Search');
});
