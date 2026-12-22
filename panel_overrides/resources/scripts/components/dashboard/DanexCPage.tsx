import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import tw from 'twin.macro';
import styled from 'styled-components/macro';
import PageContentBlock from '@/components/elements/PageContentBlock';
import {
    DanexCFeedItem,
    DanexCOverviewResponse,
    DanexCTargetPath,
    DanexCTimelinePoint,
    getDanexCFeed,
    getDanexCOverview,
    getDanexCTimeline,
} from '@/api/danexc';
import { Line } from 'react-chartjs-2';
import { Chart as ChartJS, Filler, LineElement, LinearScale, PointElement, Tooltip, CategoryScale } from 'chart.js';
import useWafRealtime, { WafRealtimeEvent } from '@/plugins/useWafRealtime';

ChartJS.register(LineElement, LinearScale, PointElement, Tooltip, CategoryScale, Filler);

type WafWindow = 15 | 60 | 360;

const DANGER = '#c9a99b';
const WARNING = '#c8b58f';
const SAFE = '#aab5a3';
const MUTED = '#948e84';

const Panel = styled.section`
    ${tw`rounded-xl border p-5`};
    background: var(--el7-surface);
    border-color: var(--el7-border-soft);
`;

const PanelHeader = styled.div`
    ${tw`mb-4 flex items-start justify-between gap-3`};
`;

const SectionTitle = styled.h2`
    ${tw`text-sm font-medium`};
    color: var(--el7-text);
`;

const Meta = styled.p`
    ${tw`text-xs`};
    color: var(--el7-text-muted);
`;

const Label = styled.p`
    ${tw`text-xs font-medium`};
    color: var(--el7-text-muted);
`;

const MetricValue = styled.p`
    ${tw`text-2xl font-medium leading-none`};
    color: var(--el7-text);
    font-variant-numeric: tabular-nums;
`;

const SummaryPanel = styled(Panel)`
    padding: 0;
    overflow: hidden;
`;

const SummaryGrid = styled.div`
    display: grid;
    grid-template-columns: repeat(4, minmax(0, 1fr));

    @media (max-width: 900px) {
        grid-template-columns: repeat(2, minmax(0, 1fr));
    }
`;

const SummaryItem = styled.div`
    ${tw`p-4 sm:p-5`};
    border-left: 1px solid var(--el7-border-soft);

    &:first-child {
        border-left: 0;
    }

    @media (max-width: 900px) {
        &:nth-child(odd) {
            border-left: 0;
        }

        &:nth-child(n + 3) {
            border-top: 1px solid var(--el7-border-soft);
        }
    }
`;

const PostureGrid = styled.div`
    display: grid;
    grid-template-columns: repeat(3, minmax(0, 1fr));

    @media (max-width: 720px) {
        grid-template-columns: 1fr;
    }
`;

const PostureItem = styled.div`
    padding: 0 20px;
    border-left: 1px solid var(--el7-border-soft);

    &:first-child {
        padding-left: 0;
        border-left: 0;
    }

    &:last-child {
        padding-right: 0;
    }

    @media (max-width: 720px) {
        padding: 16px 0 0;
        border-left: 0;
        border-top: 1px solid var(--el7-border-soft);

        &:first-child {
            padding-top: 0;
            border-top: 0;
        }

        &:last-child {
            padding-bottom: 0;
        }
    }
`;

const StatusDot = styled.span<{ $live: boolean }>`
    display: inline-block;
    width: 6px;
    height: 6px;
    border-radius: 9999px;
    background: ${({ $live }) => ($live ? SAFE : MUTED)};
`;

const WindowGroup = styled.div`
    ${tw`inline-flex items-center gap-0.5 rounded-lg border p-0.5`};
    border-color: var(--el7-border-soft);
    background: var(--el7-surface);
`;

const WindowButton = styled.button<{ $active: boolean }>`
    ${tw`rounded-md px-2.5 py-1.5 text-xs font-medium transition-colors duration-150`};
    color: ${({ $active }) => ($active ? 'var(--el7-text)' : 'var(--el7-text-muted)')};
    background: ${({ $active }) => ($active ? 'var(--el7-surface-raised)' : 'transparent')};

    &:hover {
        color: var(--el7-text);
        background: var(--el7-surface-raised);
    }
`;

const RefreshButton = styled.button`
    ${tw`inline-flex min-w-[84px] items-center justify-center rounded-lg border px-3 py-1.5 text-xs font-medium transition-colors duration-150`};
    color: var(--el7-text-muted);
    border-color: var(--el7-border-soft);
    background: transparent;

    &:hover {
        color: var(--el7-text);
        border-color: var(--el7-border);
        background: var(--el7-surface);
    }

    &:disabled {
        cursor: wait;
        opacity: 0.6;
    }
`;

const SortGroup = styled.div`
    ${tw`inline-flex items-center gap-0.5 rounded-lg border p-0.5`};
    border-color: var(--el7-border-soft);
    background: var(--el7-surface);
`;

const SortButton = styled.button<{ $active: boolean }>`
    ${tw`rounded-md px-2.5 py-1.5 text-xs font-medium transition-colors duration-150`};
    color: ${({ $active }) => ($active ? 'var(--el7-text)' : 'var(--el7-text-muted)')};
    background: ${({ $active }) => ($active ? 'var(--el7-surface-raised)' : 'transparent')};

    &:hover {
        color: var(--el7-text);
    }
`;

const BarTrack = styled.div`
    ${tw`h-1.5 overflow-hidden rounded-full`};
    background: #24211c;
`;

const Legend = styled.div`
    ${tw`flex flex-wrap items-center gap-4 text-xs`};
    color: var(--el7-text-muted);
`;

const LegendItem = styled.span`
    ${tw`inline-flex items-center gap-2`};
`;

const LegendLine = styled.span<{ $color: string; $dashed?: boolean }>`
    display: inline-block;
    width: 16px;
    border-top: 1px solid ${({ $color }) => $color};
    border-top-style: ${({ $dashed }) => ($dashed ? 'dashed' : 'solid')};
`;

const ChartEmpty = styled.div`
    ${tw`flex h-full flex-col items-center justify-center text-center`};
`;

const ConfigGrid = styled.div`
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    column-gap: 24px;

    @media (max-width: 720px) {
        grid-template-columns: 1fr;
    }
`;

const ConfigRow = styled.div`
    ${tw`flex items-center justify-between gap-4 border-b py-2 text-xs`};
    border-color: var(--el7-border-soft);

    &:nth-last-child(-n + 2) {
        border-bottom: 0;
    }

    @media (max-width: 720px) {
        &:nth-last-child(-n + 2) {
            border-bottom: 1px solid var(--el7-border-soft);
        }

        &:last-child {
            border-bottom: 0;
        }
    }
`;

const FeedRow = styled.div`
    ${tw`flex items-start gap-3 border-b py-2.5 text-xs`};
    border-color: var(--el7-border-soft);

    &:last-child {
        border-bottom: 0;
    }
`;

const emptyState: DanexCOverviewResponse = {
    metrics: {
        total_requests: 0,
        denied_requests: 0,
        allowed_requests: 0,
        bypassed_requests: 0,
        denied_percentage: 0,
        allowed_percentage: 0,
        bypassed_percentage: 0,
    },
    most_targeted_paths: [],
    system_config: {
        rate_limit: 'n/a',
        active_rules: 0,
        detection_sensitivity: 'n/a',
        auto_ban_duration: 'n/a',
        whitelist_count: 0,
        blacklist_count: 0,
        protection_mode: 'Learning',
        uptime: 'n/a',
    },
    timeline: [],
    threat: { level: 'low', score: 0, reason_codes: [] },
    live_feed: [],
    meta: { window_minutes: 60, generated_at: '' },
};

const normalizeOverview = (data: Partial<DanexCOverviewResponse> | null | undefined): DanexCOverviewResponse => {
    const safeData = data || {};
    const threat: Partial<DanexCOverviewResponse['threat']> = safeData.threat || {};

    return {
        metrics: { ...emptyState.metrics, ...(safeData.metrics || {}) },
        most_targeted_paths: Array.isArray(safeData.most_targeted_paths) ? safeData.most_targeted_paths : [],
        system_config: { ...emptyState.system_config, ...(safeData.system_config || {}) },
        timeline: Array.isArray(safeData.timeline) ? safeData.timeline : [],
        threat: {
            ...emptyState.threat,
            ...threat,
            reason_codes: Array.isArray(threat.reason_codes) ? threat.reason_codes : [],
        },
        live_feed: Array.isArray(safeData.live_feed) ? safeData.live_feed : [],
        meta: { ...emptyState.meta, ...(safeData.meta || {}) },
    };
};

const threatTone = (level: string): string => {
    if (level === 'high') return DANGER;
    if (level === 'medium') return WARNING;
    return SAFE;
};

const threatLabel = (level: string): string => {
    if (!level) return 'Unknown';
    return level.charAt(0).toUpperCase() + level.slice(1);
};

const formatTime = (date: Date) => date.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });

const formatEventTime = (timestamp: string) => {
    const date = new Date(timestamp);
    if (Number.isNaN(date.getTime())) return '—';
    return date.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', second: '2-digit' });
};

const formatNumber = (value: number) => Number(value || 0).toLocaleString();

const severityTone = (severity: DanexCFeedItem['severity']): string => {
    if (severity === 'danger') return DANGER;
    if (severity === 'warning') return WARNING;
    return MUTED;
};

const severityLabel = (severity: DanexCFeedItem['severity']): string => {
    if (severity === 'danger') return 'Danger';
    if (severity === 'warning') return 'Warning';
    return 'Info';
};

export default () => {
    const [overview, setOverview] = useState<DanexCOverviewResponse>(emptyState);
    const [feed, setFeed] = useState<DanexCFeedItem[]>([]);
    const [timeline, setTimeline] = useState<DanexCTimelinePoint[]>([]);
    const [error, setError] = useState('');
    const [loading, setLoading] = useState(true);
    const [sortBy, setSortBy] = useState<'count' | 'denied_ratio'>('count');
    const [toast, setToast] = useState('');
    const [windowMinutes, setWindowMinutes] = useState<WafWindow>(60);
    const [refreshing, setRefreshing] = useState(false);
    const [lastUpdated, setLastUpdated] = useState<Date | null>(null);
    const [prefersReducedMotion, setPrefersReducedMotion] = useState(false);
    const refreshInFlightRef = useRef(false);
    const refreshTimerRef = useRef<number | null>(null);
    const lastRealtimeRefreshRef = useRef(0);
    const errorBackoffRef = useRef(0);

    const loadOverview = useCallback(async (minutes: number) => {
        const data = await getDanexCOverview(minutes);
        setOverview(normalizeOverview(data));
    }, []);

    const loadTimeline = useCallback(async (minutes: number) => {
        const data = await getDanexCTimeline(minutes);
        setTimeline(Array.isArray(data.timeline) ? data.timeline : []);
    }, []);

    const loadFeed = useCallback(async () => {
        const data = await getDanexCFeed(40);
        setFeed(Array.isArray(data.live_feed) ? data.live_feed : []);
    }, []);

    const refreshAll = useCallback(async () => {
        if (refreshInFlightRef.current) return;
        refreshInFlightRef.current = true;
        setRefreshing(true);
        try {
            await Promise.all([loadOverview(windowMinutes), loadTimeline(windowMinutes), loadFeed()]);
            setLastUpdated(new Date());
            errorBackoffRef.current = 0;
        } catch (e) {
            errorBackoffRef.current = Math.min(60000, Math.max(5000, errorBackoffRef.current * 2 || 5000));
            throw e;
        } finally {
            refreshInFlightRef.current = false;
            setRefreshing(false);
        }
    }, [loadFeed, loadOverview, loadTimeline, windowMinutes]);

    const scheduleRefresh = useCallback(() => {
        if (refreshTimerRef.current !== null) return;
        if (document.visibilityState === 'hidden') return;
        const delay = Math.max(1200, errorBackoffRef.current) + Math.floor(Math.random() * 1500);
        refreshTimerRef.current = window.setTimeout(() => {
            refreshTimerRef.current = null;
            void refreshAll().catch(() => undefined);
        }, delay);
    }, [refreshAll]);

    const onRealtimeEvent = useCallback(
        (event: WafRealtimeEvent) => {
            if (event.type === 'request.new' || event.type === 'threat.change') {
                setToast(event.type === 'request.new' ? 'New request sampled' : 'Threat level updated');
                const now = Date.now();
                if (now - lastRealtimeRefreshRef.current >= 5000) {
                    lastRealtimeRefreshRef.current = now;
                    scheduleRefresh();
                }
            }
        },
        [scheduleRefresh]
    );
    const { isConnected } = useWafRealtime({ enabled: true, onEvent: onRealtimeEvent });

    useEffect(() => {
        const media = window.matchMedia('(prefers-reduced-motion: reduce)');
        const update = () => setPrefersReducedMotion(media.matches);
        update();
        media.addEventListener?.('change', update);
        return () => media.removeEventListener?.('change', update);
    }, []);

    useEffect(() => {
        let mounted = true;
        (async () => {
            try {
                await refreshAll();
                if (mounted) setError('');
            } catch (e: any) {
                if (mounted) setError(String(e?.response?.data?.error || 'Failed to load WAF telemetry.'));
            } finally {
                if (mounted) setLoading(false);
            }
        })();

        const fast = window.setInterval(() => {
            if (isConnected) return;
            scheduleRefresh();
        }, 5000);
        const slow = window.setInterval(() => {
            if (isConnected) return;
            scheduleRefresh();
        }, 10000);

        return () => {
            mounted = false;
            window.clearInterval(fast);
            window.clearInterval(slow);
            if (refreshTimerRef.current !== null) {
                window.clearTimeout(refreshTimerRef.current);
                refreshTimerRef.current = null;
            }
        };
    }, [isConnected, refreshAll, scheduleRefresh, windowMinutes]);

    useEffect(() => {
        if (!toast) return;
        const timer = window.setTimeout(() => setToast(''), 2200);
        return () => window.clearTimeout(timer);
    }, [toast]);

    const sortedPaths = useMemo(() => {
        const rows = [...(overview.most_targeted_paths || [])];
        rows.sort((a, b) => (sortBy === 'denied_ratio' ? Number(b.denied_ratio || 0) - Number(a.denied_ratio || 0) : Number(b.count || 0) - Number(a.count || 0)));
        return rows.slice(0, 15);
    }, [overview.most_targeted_paths, sortBy]);

    const derived = useMemo(() => {
        const total = Math.max(0, Number(overview.metrics.total_requests || 0));
        const denied = Math.max(0, Number(overview.metrics.denied_requests || 0));
        const allowed = Math.max(0, Number(overview.metrics.allowed_requests || 0));
        const bypassed = Math.max(0, Number(overview.metrics.bypassed_requests || 0));
        const sampled = Math.max(1, windowMinutes);
        const denyRate = total > 0 ? Math.round((denied / total) * 1000) / 10 : 0;
        const allowedRate = total > 0 ? Math.round((allowed / total) * 1000) / 10 : 0;
        const bypassRate = total > 0 ? Math.round((bypassed / total) * 1000) / 10 : 0;
        return {
            total,
            denied,
            allowed,
            bypassed,
            denyRate,
            allowedRate,
            bypassRate,
            rpm: Math.round((total / sampled) * 10) / 10,
            protectedPaths: overview.most_targeted_paths?.length || 0,
            hasTraffic: total > 0,
            denyPressure: denied > allowed ? 'Denials lead allowed' : denied > 0 ? 'Filtering active' : 'Quiet',
        };
    }, [overview.metrics, overview.most_targeted_paths, windowMinutes]);

    const chartSource = useMemo(
        () => (timeline.length ? timeline : overview.timeline).filter((point) => point && point.timestamp),
        [overview.timeline, timeline]
    );

    const chartHasData = useMemo(
        () => chartSource.some((point) => Number(point.allowed || 0) + Number(point.denied || 0) > 0),
        [chartSource]
    );

    const chartData = useMemo(
        () => ({
            labels: chartSource.map((point) => new Date(point.timestamp).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })),
            datasets: [
                {
                    label: 'Allowed',
                    data: chartSource.map((point) => Number(point.allowed || 0)),
                    borderColor: '#e8e2d6',
                    backgroundColor: 'rgba(232, 226, 214, 0.06)',
                    fill: true,
                    tension: 0.24,
                    borderWidth: 1.5,
                    pointRadius: 0,
                    pointHoverRadius: 3,
                    pointHoverBackgroundColor: '#e8e2d6',
                },
                {
                    label: 'Denied',
                    data: chartSource.map((point) => Number(point.denied || 0)),
                    borderColor: DANGER,
                    backgroundColor: 'transparent',
                    fill: false,
                    tension: 0.24,
                    borderWidth: 1.5,
                    pointRadius: 0,
                    pointHoverRadius: 3,
                    pointHoverBackgroundColor: DANGER,
                },
            ],
        }),
        [chartSource]
    );

    const chartOptions = useMemo(
        () => ({
            responsive: true,
            maintainAspectRatio: false,
            animation: { duration: prefersReducedMotion ? 0 : 220, easing: 'easeOutQuart' as const },
            interaction: { intersect: false, mode: 'index' as const },
            plugins: {
                legend: { display: false },
                tooltip: {
                    backgroundColor: '#12110f',
                    borderColor: 'rgba(242, 238, 230, 0.28)',
                    borderWidth: 1,
                    titleColor: '#f2eee6',
                    bodyColor: '#d8d2c7',
                    padding: 10,
                    displayColors: true,
                },
            },
            scales: {
                x: {
                    border: { display: false },
                    ticks: { color: MUTED, maxRotation: 0, autoSkip: true, maxTicksLimit: 6, font: { size: 11 } },
                    grid: { display: false },
                },
                y: {
                    beginAtZero: true,
                    suggestedMax: 4,
                    border: { display: false },
                    ticks: { color: MUTED, precision: 0, font: { size: 11 } },
                    grid: { color: 'rgba(242, 238, 230, 0.06)' },
                },
            },
        }),
        [prefersReducedMotion]
    );

    const windowLabel = windowMinutes === 360 ? '6h' : `${windowMinutes}m`;
    const threatColor = threatTone(overview.threat.level);
    const threatScore = Math.min(100, Math.max(0, Number(overview.threat.score || 0)));

    const stats = [
        {
            label: 'Requests',
            value: derived.total,
            sub: derived.hasTraffic ? `Last ${windowLabel}` : '',
            tone: 'var(--el7-text)',
        },
        {
            label: 'Denied',
            value: derived.denied,
            sub: derived.hasTraffic ? `${derived.denyRate}% of requests` : '',
            tone: DANGER,
        },
        {
            label: 'Allowed',
            value: derived.allowed,
            sub: derived.hasTraffic ? `${derived.allowedRate}% of requests` : '',
            tone: 'var(--el7-text)',
        },
        {
            label: 'Bypassed',
            value: derived.bypassed,
            sub: derived.hasTraffic ? `${derived.bypassRate}% of requests` : '',
            tone: 'var(--el7-text-muted)',
        },
    ];

    return (
        <PageContentBlock title={'WAF dashboard'} showFlashKey={'dashboard'}>
            <div css={tw`mx-auto w-full max-w-7xl space-y-6`}>
                {toast && (
                    <div
                        css={tw`fixed right-4 top-20 z-50 rounded-lg border px-3 py-2 text-sm`}
                        style={{ background: 'var(--el7-surface-strong)', borderColor: 'var(--el7-border)', color: 'var(--el7-text)' }}
                        role={'status'}
                    >
                        {toast}
                    </div>
                )}
                {error && (
                    <div
                        css={tw`rounded-lg border px-4 py-3 text-sm`}
                        style={{ background: 'var(--el7-surface)', borderColor: 'rgba(201, 169, 155, 0.4)', color: 'var(--el7-text)' }}
                        role={'alert'}
                    >
                        {error}
                    </div>
                )}

                <header css={tw`flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between`}>
                    <div>
                        <h1 css={tw`text-2xl font-medium`}>WAF dashboard</h1>
                        <div css={tw`mt-2 flex flex-wrap items-center gap-2 text-xs`} style={{ color: 'var(--el7-text-muted)' }}>
                            <StatusDot $live={isConnected} aria-hidden={true} />
                            <span>{isConnected ? 'Live' : 'Polling'}</span>
                            <span aria-hidden={true}>·</span>
                            <span>Updated {lastUpdated ? formatTime(lastUpdated) : '—'}</span>
                            {!derived.hasTraffic && (
                                <>
                                    <span aria-hidden={true}>·</span>
                                    <span>No traffic</span>
                                </>
                            )}
                        </div>
                    </div>
                    <div css={tw`flex flex-wrap items-center gap-2`}>
                        <WindowGroup aria-label={'Time window'}>
                            {[15, 60, 360].map((minutes) => (
                                <WindowButton
                                    key={minutes}
                                    type={'button'}
                                    $active={windowMinutes === minutes}
                                    aria-pressed={windowMinutes === minutes}
                                    onClick={() => setWindowMinutes(minutes as WafWindow)}
                                >
                                    {minutes === 360 ? '6h' : `${minutes}m`}
                                </WindowButton>
                            ))}
                        </WindowGroup>
                        <RefreshButton
                            type={'button'}
                            onClick={() => void refreshAll().catch(() => undefined)}
                            disabled={refreshing}
                            aria-busy={refreshing}
                            aria-label={'Refresh telemetry'}
                        >
                            {refreshing ? 'Refreshing' : 'Refresh'}
                        </RefreshButton>
                    </div>
                </header>

                <SummaryPanel aria-label={'Request summary'}>
                    <SummaryGrid>
                        {stats.map((stat) => (
                            <SummaryItem key={stat.label}>
                                <Label>{stat.label}</Label>
                                <MetricValue css={tw`mt-2`} style={{ color: stat.tone }}>
                                    {formatNumber(stat.value)}
                                </MetricValue>
                                {stat.sub && <Meta css={tw`mt-1`}>{stat.sub}</Meta>}
                            </SummaryItem>
                        ))}
                    </SummaryGrid>
                </SummaryPanel>

                <Panel aria-label={'Protection posture'}>
                    <PostureGrid>
                        <PostureItem>
                            <Label>Protection</Label>
                            <p css={tw`mt-2 text-base font-medium`}>{derived.hasTraffic ? derived.denyPressure : 'Quiet'}</p>
                            <Meta css={tw`mt-1`}>
                                {overview.system_config.protection_mode} mode · {overview.system_config.active_rules} active rules
                            </Meta>
                        </PostureItem>
                        <PostureItem>
                            <Label>Routing</Label>
                            <p css={tw`mt-2 text-base font-medium`}>{derived.hasTraffic ? `${derived.allowedRate}% allowed` : '—'}</p>
                            <Meta css={tw`mt-1`}>{derived.hasTraffic ? `${derived.bypassRate}% bypassed` : 'No requests to route'}</Meta>
                        </PostureItem>
                        <PostureItem>
                            <Label>Targeted paths</Label>
                            <p css={tw`mt-2 text-base font-medium`}>{formatNumber(derived.protectedPaths)} tracked</p>
                            <Meta css={tw`mt-1`}>{sortedPaths.length ? 'In the selected window' : 'None in this window'}</Meta>
                        </PostureItem>
                    </PostureGrid>
                </Panel>

                <div css={tw`grid grid-cols-1 gap-6 xl:grid-cols-3 items-start`}>
                    <Panel css={tw`xl:col-span-2`} aria-label={'Traffic timeline'}>
                        <PanelHeader>
                            <div>
                                <SectionTitle>Traffic</SectionTitle>
                                <Meta css={tw`mt-1`}>Requests over the selected window</Meta>
                            </div>
                            {chartHasData && (
                                <Legend aria-hidden={true}>
                                    <LegendItem>
                                        <LegendLine $color={'#e8e2d6'} />
                                        Allowed
                                    </LegendItem>
                                    <LegendItem>
                                        <LegendLine $color={DANGER} />
                                        Denied
                                    </LegendItem>
                                </Legend>
                            )}
                        </PanelHeader>
                        <div css={tw`h-[240px]`}>
                            {chartHasData ? (
                                <Line data={chartData} options={chartOptions} />
                            ) : (
                                <ChartEmpty>
                                    <p css={tw`text-sm`}>{loading ? 'Loading telemetry' : 'No traffic in this window'}</p>
                                    <Meta css={tw`mt-1`}>{loading ? 'Reading the latest sample' : 'Requests will appear here as they reach the panel'}</Meta>
                                </ChartEmpty>
                            )}
                        </div>
                    </Panel>

                    <Panel css={tw`self-start`} aria-label={'Threat level'}>
                        <PanelHeader>
                            <SectionTitle>Threat</SectionTitle>
                        </PanelHeader>
                        <div css={tw`flex items-end justify-between gap-4`}>
                            <p css={tw`text-2xl font-medium leading-none`} style={{ color: threatColor }}>
                                {threatLabel(overview.threat.level)}
                            </p>
                            <p css={tw`text-sm font-medium`} style={{ color: 'var(--el7-text)', fontVariantNumeric: 'tabular-nums' }}>
                                <span style={{ color: 'var(--el7-text-muted)' }}>Risk score </span>
                                {threatScore}
                                <span style={{ color: 'var(--el7-text-muted)' }}> / 100</span>
                            </p>
                        </div>
                        <BarTrack css={tw`mt-4`} aria-hidden={true}>
                            <div
                                css={tw`h-full rounded-full`}
                                style={{ width: `${threatScore}%`, background: threatColor }}
                            />
                        </BarTrack>
                        <div css={tw`mt-4`}>
                            <Label>Reason codes</Label>
                            {(overview.threat.reason_codes || []).length > 0 ? (
                                <div css={tw`mt-2 space-y-1`}>
                                    {(overview.threat.reason_codes || []).slice(0, 6).map((reason) => (
                                        <div
                                            key={reason}
                                            css={tw`rounded-md border px-2 py-1 font-mono text-xs`}
                                            style={{ borderColor: 'var(--el7-border-soft)', background: 'var(--el7-surface-strong)' }}
                                        >
                                            {reason}
                                        </div>
                                    ))}
                                </div>
                            ) : (
                                <Meta css={tw`mt-2`}>No active reason codes</Meta>
                            )}
                        </div>
                    </Panel>
                </div>

                <div css={tw`grid grid-cols-1 gap-6 xl:grid-cols-3 items-start`}>
                    <Panel css={tw`xl:col-span-2`} aria-label={'Most targeted paths'}>
                        <PanelHeader>
                            <div>
                                <SectionTitle>Targeted paths</SectionTitle>
                                <Meta css={tw`mt-1`}>{sortedPaths.length ? `${sortedPaths.length} paths in this window` : 'No paths in this window'}</Meta>
                            </div>
                            <SortGroup aria-label={'Sort paths'}>
                                <SortButton
                                    type={'button'}
                                    $active={sortBy === 'count'}
                                    aria-pressed={sortBy === 'count'}
                                    onClick={() => setSortBy('count')}
                                >
                                    Requests
                                </SortButton>
                                <SortButton
                                    type={'button'}
                                    $active={sortBy === 'denied_ratio'}
                                    aria-pressed={sortBy === 'denied_ratio'}
                                    onClick={() => setSortBy('denied_ratio')}
                                >
                                    Denied ratio
                                </SortButton>
                            </SortGroup>
                        </PanelHeader>
                        <div css={tw`hidden overflow-auto sm:block`}>
                            <table css={tw`w-full text-sm`}>
                                <thead>
                                    <tr css={tw`border-b text-left`} style={{ borderColor: 'var(--el7-border-soft)' }}>
                                        <th css={tw`pb-2 pr-3 text-xs font-medium`} style={{ color: 'var(--el7-text-muted)' }}>Path</th>
                                        <th css={tw`pb-2 px-3 text-right text-xs font-medium`} style={{ color: 'var(--el7-text-muted)' }}>Requests</th>
                                        <th css={tw`pb-2 px-3 text-right text-xs font-medium`} style={{ color: 'var(--el7-text-muted)' }}>Denied</th>
                                        <th css={tw`pb-2 pl-3 text-xs font-medium`} style={{ color: 'var(--el7-text-muted)' }}>Denied ratio</th>
                                    </tr>
                                </thead>
                                <tbody>
                                    {sortedPaths.map((row: DanexCTargetPath) => (
                                        <tr key={row.path} css={tw`border-b transition-colors duration-150`} style={{ borderColor: 'var(--el7-border-soft)' }}>
                                            <td css={tw`py-2.5 pr-3 font-mono text-xs break-all`} style={{ color: 'var(--el7-text)' }}>{row.path || '/'}</td>
                                            <td css={tw`py-2.5 px-3 text-right`} style={{ color: 'var(--el7-text)', fontVariantNumeric: 'tabular-nums' }}>{formatNumber(Number(row.count || 0))}</td>
                                            <td css={tw`py-2.5 px-3 text-right`} style={{ color: 'var(--el7-text-muted)', fontVariantNumeric: 'tabular-nums' }}>{formatNumber(Number(row.denied || 0))}</td>
                                            <td css={tw`py-2.5 pl-3`}>
                                                <div css={tw`flex items-center gap-2`}>
                                                    <BarTrack css={tw`w-[96px]`}>
                                                        <div
                                                            css={tw`h-full rounded-full`}
                                                            style={{
                                                                width: `${Math.min(100, Number(row.denied_ratio || 0))}%`,
                                                                background: Number(row.denied_ratio || 0) >= 70 ? DANGER : Number(row.denied_ratio || 0) >= 40 ? WARNING : SAFE,
                                                            }}
                                                        />
                                                    </BarTrack>
                                                    <span css={tw`text-xs`} style={{ color: 'var(--el7-text-muted)', fontVariantNumeric: 'tabular-nums' }}>
                                                        {Number(row.denied_ratio || 0)}%
                                                    </span>
                                                </div>
                                            </td>
                                        </tr>
                                    ))}
                                    {sortedPaths.length === 0 && (
                                        <tr>
                                            <td colSpan={4} css={tw`py-6 text-center text-sm`} style={{ color: 'var(--el7-text-muted)' }}>
                                                {loading ? 'Loading paths' : 'No path data in this window'}
                                            </td>
                                        </tr>
                                    )}
                                </tbody>
                            </table>
                        </div>
                        <div css={tw`space-y-0 sm:hidden`}>
                            {sortedPaths.map((row: DanexCTargetPath) => (
                                <div key={row.path} css={tw`border-b py-3`} style={{ borderColor: 'var(--el7-border-soft)' }}>
                                    <p css={tw`font-mono text-xs break-all`} style={{ color: 'var(--el7-text)' }}>{row.path || '/'}</p>
                                    <div css={tw`mt-2 flex items-center justify-between gap-4 text-xs`}>
                                        <span style={{ color: 'var(--el7-text-muted)' }}>{formatNumber(Number(row.count || 0))} requests</span>
                                        <span style={{ color: 'var(--el7-text-muted)' }}>{formatNumber(Number(row.denied || 0))} denied</span>
                                        <span style={{ color: 'var(--el7-text-muted)', fontVariantNumeric: 'tabular-nums' }}>{Number(row.denied_ratio || 0)}%</span>
                                    </div>
                                    <BarTrack css={tw`mt-2`}>
                                        <div
                                            css={tw`h-full rounded-full`}
                                            style={{
                                                width: `${Math.min(100, Number(row.denied_ratio || 0))}%`,
                                                background: Number(row.denied_ratio || 0) >= 70 ? DANGER : Number(row.denied_ratio || 0) >= 40 ? WARNING : SAFE,
                                            }}
                                        />
                                    </BarTrack>
                                </div>
                            ))}
                            {sortedPaths.length === 0 && (
                                <p css={tw`py-4 text-center text-sm`} style={{ color: 'var(--el7-text-muted)' }}>
                                    {loading ? 'Loading paths' : 'No path data in this window'}
                                </p>
                            )}
                        </div>
                    </Panel>

                    <Panel aria-label={'System configuration'}>
                        <PanelHeader>
                            <SectionTitle>Configuration</SectionTitle>
                        </PanelHeader>
                        <ConfigGrid>
                            {[
                                ['Rate limit', overview.system_config.rate_limit],
                                ['Active rules', String(overview.system_config.active_rules)],
                                ['Sensitivity', overview.system_config.detection_sensitivity],
                                ['Auto-ban', overview.system_config.auto_ban_duration],
                                ['Whitelist', String(overview.system_config.whitelist_count)],
                                ['Blacklist', String(overview.system_config.blacklist_count)],
                                ['Mode', overview.system_config.protection_mode],
                                ['Uptime', overview.system_config.uptime],
                            ].map(([key, value]) => (
                                <ConfigRow key={String(key)}>
                                    <span style={{ color: 'var(--el7-text-muted)' }}>{key}</span>
                                    <span css={tw`text-right font-mono`} style={{ color: 'var(--el7-text)' }}>{value}</span>
                                </ConfigRow>
                            ))}
                        </ConfigGrid>
                    </Panel>
                </div>

                <Panel aria-label={'Live request feed'}>
                    <PanelHeader>
                        <SectionTitle>Live feed</SectionTitle>
                        <Meta>{lastUpdated ? `Updated ${formatTime(lastUpdated)}` : 'Waiting for data'}</Meta>
                    </PanelHeader>
                    <div css={tw`max-h-[260px] overflow-auto`}>
                        {feed.slice(0, 40).map((item, index) => (
                            <FeedRow key={`${item.timestamp}-${index}`}>
                                <span css={tw`w-[68px] flex-shrink-0 font-mono`} style={{ color: 'var(--el7-text-muted)', fontVariantNumeric: 'tabular-nums' }}>
                                    {formatEventTime(item.timestamp)}
                                </span>
                                <span css={tw`w-[52px] flex-shrink-0 font-medium`} style={{ color: severityTone(item.severity) }}>
                                    {severityLabel(item.severity)}
                                </span>
                                <span css={tw`break-all font-mono`} style={{ color: 'var(--el7-text)' }}>{item.message}</span>
                            </FeedRow>
                        ))}
                        {feed.length === 0 && (
                            <p css={tw`py-4 text-center text-sm`} style={{ color: 'var(--el7-text-muted)' }}>
                                {loading ? 'Loading feed' : 'No events in this window'}
                            </p>
                        )}
                    </div>
                </Panel>
            </div>
        </PageContentBlock>
    );
};
