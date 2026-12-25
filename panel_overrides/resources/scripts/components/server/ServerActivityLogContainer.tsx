import React, { useEffect, useState } from 'react';
import { useActivityLogs } from '@/api/server/activity';
import ServerContentBlock from '@/components/elements/ServerContentBlock';
import { useFlashKey } from '@/plugins/useFlash';
import FlashMessageRender from '@/components/FlashMessageRender';
import Spinner from '@/components/elements/Spinner';
import ActivityLogEntry from '@/components/elements/activity/ActivityLogEntry';
import PaginationFooter from '@/components/elements/table/PaginationFooter';
import { ActivityLogFilters } from '@/api/account/activity';
import { Link } from 'react-router-dom';
import classNames from 'classnames';
import { styles as btnStyles } from '@/components/elements/button/index';
import { XCircleIcon } from '@heroicons/react/solid';
import useLocationHash from '@/plugins/useLocationHash';
import FileEditsContainer from '@/components/server/activity/FileEditsContainer';

type ActivityTab = 'activity' | 'edits';

export default () => {
    const { hash } = useLocationHash();
    const { clearAndAddHttpError } = useFlashKey('server:activity');
    const [tab, setTab] = useState<ActivityTab>('activity');
    const [filters, setFilters] = useState<ActivityLogFilters>({ page: 1, sorts: { timestamp: -1 } });

    const { data, isValidating, error } = useActivityLogs(filters, {
        revalidateOnMount: true,
        revalidateOnFocus: false,
    });

    useEffect(() => {
        setFilters((value) => ({ ...value, filters: { ip: hash.ip, event: hash.event } }));
    }, [hash]);

    useEffect(() => {
        clearAndAddHttpError(error);
    }, [error]);

    return (
        <ServerContentBlock title={'Activity'} className={'danex-page-activity'}>
            <FlashMessageRender byKey={'server:activity'} />
            <div className={'mb-4 flex flex-wrap items-center gap-1 border-b'} style={{ borderColor: 'rgba(242, 238, 230, 0.14)' }}>
                {([['activity', 'Activity log'], ['edits', 'File edits']] as [ActivityTab, string][]).map(([value, label]) => (
                    <button
                        key={value}
                        type={'button'}
                        onClick={() => setTab(value)}
                        className={'relative px-3 py-2 text-sm transition-colors'}
                        style={{ color: tab === value ? '#f2eee6' : '#8d877d' }}
                    >
                        {label}
                        {tab === value && (
                            <span
                                className={'absolute inset-x-2 -bottom-px h-0.5 rounded-full'}
                                style={{ background: '#c4a87a' }}
                            />
                        )}
                    </button>
                ))}
                <span className={'ml-auto hidden text-xs text-neutral-400 sm:block'}>
                    {tab === 'activity' ? 'Panel, API and file activity for this server' : 'Editor and AI saves from the last 7 days'}
                </span>
            </div>
            {tab === 'edits' ? (
                <FileEditsContainer />
            ) : (
                <>
                    {(filters.filters?.event || filters.filters?.ip) && (
                        <div className={'flex justify-end mb-2'}>
                            <Link
                                to={'#'}
                                className={classNames(btnStyles.button, btnStyles.text, 'w-full sm:w-auto')}
                                onClick={() => setFilters((value) => ({ ...value, filters: {} }))}
                            >
                                Clear Filters <XCircleIcon className={'w-4 h-4 ml-2'} />
                            </Link>
                        </div>
                    )}
                    {!data && isValidating ? (
                        <Spinner centered />
                    ) : !data?.items.length ? (
                        <p className={'text-sm text-center text-neutral-400'}>No activity logs available for this server.</p>
                    ) : (
                        <div
                            className={'rounded-lg border overflow-hidden'}
                            style={{ background: '#12110f', borderColor: 'rgba(242, 238, 230, 0.22)', boxShadow: 'none' }}
                        >
                            {data?.items.map((activity) => (
                                <ActivityLogEntry key={activity.id} activity={activity}>
                                    <span />
                                </ActivityLogEntry>
                            ))}
                        </div>
                    )}
                    {data && (
                        <PaginationFooter
                            pagination={data.pagination}
                            onPageSelect={(page) => setFilters((value) => ({ ...value, page }))}
                        />
                    )}
                </>
            )}
        </ServerContentBlock>
    );
};
