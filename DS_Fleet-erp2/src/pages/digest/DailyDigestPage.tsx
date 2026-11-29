import { useEffect, useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  ChevronLeft,
  ChevronRight,
  ChevronDown,
  ChevronUp,
  Clock,
  Building2,
  ExternalLink,
  CheckCircle2,
  AlertTriangle,
  AlertOctagon,
  AlertCircle,
  Truck,
  Info,
  Calendar,
  Layers,
  Settings as SettingsIcon,
} from 'lucide-react';
import { Card } from '@/components/ui/Card';
import { Badge } from '@/components/ui/Badge';
import { Button } from '@/components/ui/Button';
import { TableSkeleton } from '@/components/ui/Skeleton';
import { useAuth } from '@/lib/auth';
import {
  digestApi,
  type DailyDigest,
  type DailyDigestDetail,
  type DigestItem,
  type DigestItemLink,
} from '@/lib/digestApi';
import { DigestSettingsTab } from './DigestSettingsTab';

function formatKarachiTime(dateStr: string | null | undefined): string {
  if (!dateStr) return '—';
  const d = new Date(dateStr);
  if (isNaN(d.getTime())) return '—';
  try {
    return new Intl.DateTimeFormat('en-GB', {
      timeZone: 'Asia/Karachi',
      day: '2-digit',
      month: 'short',
      year: 'numeric',
      hour: '2-digit',
      minute: '2-digit',
      hour12: true,
    }).format(d);
  } catch {
    return d.toLocaleString();
  }
}

/**
 * Route builder mapping table for source entities that have dedicated detail pages in src/App.tsx.
 *
 * NOTE: As of Step 0 discovery, NO single-record detail route exists for OperationException in src/App.tsx
 * (/app/exceptions is a list only). Therefore priority #1 falls through to #2.
 * Similarly, Job, Expense, Fuel, and Maintenance do not have single-record detail pages in App.tsx,
 * so they are not in this map and fall through to priority #3 (trip/vehicle) or #4 (exceptions list).
 */
const SOURCE_TYPE_DETAIL_ROUTES: Record<string, (id: string) => string> = {
  trip: (id) => `/app/trips/${id}`,
  vehicle: (id) => `/app/fleet/vehicles/${id}`,
  invoice: (id) => `/app/finance/invoices/${id}`,
  rrr: (id) => `/app/rrr/${id}`,
  customer: (id) => `/app/customers/${id}`,
  driver: (id) => `/app/fleet/drivers/${id}`,
  lead: (id) => `/app/crm/leads/${id}`,
  // Same routes as the Exceptions page for other source types:
  fuel: () => `/app/finance/fuel`,
  fuel_txn: () => `/app/finance/fuel`,
  fuel_transaction: () => `/app/finance/fuel`,
  expense: () => `/app/finance/expenses`,
  job_card: () => `/app/maintenance`,
  maintenance: () => `/app/maintenance`,
  maintenance_job: () => `/app/maintenance`,
  credit_note: () => `/app/finance/billing`,
  debit_note: () => `/app/finance/billing`,
  notes: () => `/app/finance/billing`,
  note: () => `/app/finance/billing`,
};

export function resolveDigestItemRoute(
  item: DigestItem,
  links?: Record<string, DigestItemLink>
): { url: string; isExact: boolean } {
  const link = links?.[item.exception_id];

  // 1. Exception detail route:
  // Step 0 discovery confirmed NO exception detail route exists in src/App.tsx (/app/exceptions is list only).
  // Falling through to #2.

  // 2. Source record detail route: match source_type to the mapping table
  if (link?.source_type && link.source_id) {
    const builder = SOURCE_TYPE_DETAIL_ROUTES[link.source_type.toLowerCase()];
    if (builder) {
      return { url: builder(link.source_id), isExact: true };
    }
  }

  // 3. Trip detail if trip_id exists, else Vehicle detail if vehicle_id exists
  if (link?.trip_id) {
    return { url: `/app/trips/${link.trip_id}`, isExact: true };
  }
  if (link?.vehicle_id) {
    return { url: `/app/fleet/vehicles/${link.vehicle_id}`, isExact: true };
  }

  // 4. Fallback: Exceptions list
  return { url: '/app/exceptions', isExact: false };
}

function LiveStatusBadge({ status }: { status?: 'open' | 'resolved' | 'missing' }) {
  if (status === 'resolved') {
    return (
      <span className="inline-flex items-center gap-1 rounded bg-emerald-50 border border-emerald-200 px-1.5 py-0.5 text-[10.5px] font-medium text-emerald-700">
        <CheckCircle2 size={11} />
        Resolved since
      </span>
    );
  }
  if (status === 'missing') {
    return (
      <span className="inline-flex items-center gap-1 rounded bg-slate-100 border border-slate-200 px-1.5 py-0.5 text-[10.5px] font-medium text-slate-600">
        Removed
      </span>
    );
  }
  return null;
}

export default function DailyDigestPage() {
  const { user, can } = useAuth();
  const isAdminUser = Boolean(user?.roles?.includes('super_admin') || can('platform:write'));

  // Tab state
  const [activeTab, setActiveTab] = useState<'digest' | 'settings'>('digest');
  const [canAccessSettings, setCanAccessSettings] = useState(isAdminUser);

  // Digest state
  const [availableDates, setAvailableDates] = useState<string[]>([]);
  const [selectedDate, setSelectedDate] = useState<string>('');
  const [digestsForDate, setDigestsForDate] = useState<DailyDigest[]>([]);
  const [selectedBranchKey, setSelectedBranchKey] = useState<string>('all');
  const [digestDetail, setDigestDetail] = useState<DailyDigestDetail | null>(null);

  // Collapsible section state
  const [resolvedOpen, setResolvedOpen] = useState(false);
  const [openGroupsCollapsed, setOpenGroupsCollapsed] = useState<Record<string, boolean>>({});

  // Loading & error state
  const [loadingDates, setLoadingDates] = useState(true);
  const [loadingDigest, setLoadingDigest] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // 1. Load available dates on mount
  useEffect(() => {
    let mounted = true;
    const ctrl = new AbortController();

    async function fetchDates() {
      setLoadingDates(true);
      try {
        const dates = await digestApi.getAvailableDates(undefined, ctrl.signal);
        if (!mounted) return;
        setAvailableDates(dates || []);
        if (dates && dates.length > 0) {
          setSelectedDate(dates[0]);
        }
      } catch (err: any) {
        if (!mounted || err?.name === 'AbortError') return;
        setError(err?.message || 'Failed to fetch available digest dates.');
      } finally {
        if (mounted) setLoadingDates(false);
      }
    }

    void fetchDates();
    return () => {
      mounted = false;
      ctrl.abort();
    };
  }, []);

  // 2. Load digests for selectedDate
  useEffect(() => {
    if (!selectedDate) return;
    let mounted = true;
    const ctrl = new AbortController();

    async function fetchDigests() {
      setLoadingDigest(true);
      setError(null);
      try {
        const list = await digestApi.list({ date: selectedDate }, ctrl.signal);
        if (!mounted) return;
        setDigestsForDate(list || []);

        if (list && list.length > 0) {
          // If previous selection is valid in new list, keep it; otherwise pick default
          const hasSelectedBranch = list.some(
            (d) => (d.branch?.code || 'all') === selectedBranchKey
          );
          let target = list[0];
          if (hasSelectedBranch) {
            target = list.find((d) => (d.branch?.code || 'all') === selectedBranchKey) || list[0];
          } else {
            // Default: "all" if present, else user branch or first
            const allDigest = list.find((d) => d.branch === null);
            target = allDigest || list[0];
            setSelectedBranchKey(target.branch ? target.branch.code : 'all');
          }

          // Fetch detail with live_status
          const detail = await digestApi.getDetail(target.id, ctrl.signal);
          if (mounted) {
            setDigestDetail(detail);
          }
        } else {
          setDigestDetail(null);
        }
      } catch (err: any) {
        if (!mounted || err?.name === 'AbortError') return;
        setError(err?.message || 'Failed to load digest data.');
      } finally {
        if (mounted) setLoadingDigest(false);
      }
    }

    void fetchDigests();
    return () => {
      mounted = false;
      ctrl.abort();
    };
  }, [selectedDate]);

  // 3. Handle branch switch
  const handleSelectBranch = async (branchKey: string) => {
    setSelectedBranchKey(branchKey);
    const target = digestsForDate.find((d) => (d.branch ? d.branch.code : 'all') === branchKey);
    if (!target) return;

    setLoadingDigest(true);
    try {
      const detail = await digestApi.getDetail(target.id);
      setDigestDetail(detail);
    } catch (err: any) {
      setError(err?.message || 'Failed to load digest detail.');
    } finally {
      setLoadingDigest(false);
    }
  };

  // Date Navigation
  const currentDateIndex = useMemo(
    () => availableDates.indexOf(selectedDate),
    [availableDates, selectedDate]
  );
  const canGoNewer = currentDateIndex > 0;
  const canGoOlder = currentDateIndex >= 0 && currentDateIndex < availableDates.length - 1;

  const handlePrevDate = () => {
    if (canGoOlder) {
      setSelectedDate(availableDates[currentDateIndex + 1]);
    }
  };

  const handleNextDate = () => {
    if (canGoNewer) {
      setSelectedDate(availableDates[currentDateIndex - 1]);
    }
  };

  const facts = digestDetail?.facts;
  const summary = facts?.summary;
  const isDayEmpty = summary && summary.raised === 0 && summary.old_pending === 0;

  const scrollToSection = (id: string) => {
    const el = document.getElementById(id);
    if (el) {
      el.scrollIntoView({ behavior: 'smooth' });
    }
  };

  const toggleGroupCollapse = (type: string) => {
    setOpenGroupsCollapsed((prev) => ({ ...prev, [type]: !prev[type] }));
  };

  return (
    <div className="min-h-full space-y-6 px-4 py-6 sm:px-6 lg:px-8">
      {/* Top Header & Tabs Bar */}
      <div className="flex flex-col gap-4 border-b border-slate-200 pb-4 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <div className="flex items-center gap-2.5">
            <h1 className="text-2xl font-bold tracking-tight text-slate-900">Daily Digest</h1>
            <Badge tone="neutral" className="hidden sm:inline-flex text-xs font-medium">
              Asia/Karachi
            </Badge>
          </div>
          <p className="mt-1 text-xs text-slate-500">
            Daily operational health, exception tracking, and branch-level summary.
          </p>
        </div>

        {/* Tab switch (only if settings admin) */}
        {canAccessSettings && (
          <div className="inline-flex rounded-lg border border-slate-200 bg-slate-100/70 p-1">
            <button
              type="button"
              onClick={() => setActiveTab('digest')}
              className={`inline-flex items-center gap-1.5 rounded-md px-3 py-1.5 text-xs font-semibold transition-all ${
                activeTab === 'digest'
                  ? 'bg-white text-slate-900 shadow-sm'
                  : 'text-slate-600 hover:text-slate-900'
              }`}
            >
              <Layers size={14} />
              <span>Digest</span>
            </button>
            <button
              type="button"
              onClick={() => setActiveTab('settings')}
              className={`inline-flex items-center gap-1.5 rounded-md px-3 py-1.5 text-xs font-semibold transition-all ${
                activeTab === 'settings'
                  ? 'bg-white text-slate-900 shadow-sm'
                  : 'text-slate-600 hover:text-slate-900'
              }`}
            >
              <SettingsIcon size={14} />
              <span>Settings</span>
            </button>
          </div>
        )}
      </div>

      {/* Main Tab Content */}
      {activeTab === 'settings' ? (
        <DigestSettingsTab onForbidden={() => setCanAccessSettings(false)} />
      ) : (
        <div className="space-y-6">
          {/* If dates are loading, show initial skeleton */}
          {loadingDates ? (
            <div className="space-y-4">
              <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
                {[1, 2, 3, 4].map((i) => (
                  <div key={i} className="h-24 animate-pulse rounded-xl bg-slate-100" />
                ))}
              </div>
              <TableSkeleton rows={5} />
            </div>
          ) : availableDates.length === 0 ? (
            /* When dates API returns no dates: hide navigator and generated at, show only empty state */
            <div className="flex flex-col items-center justify-center rounded-2xl border border-dashed border-slate-200 bg-slate-50/50 py-16 text-center">
              <Calendar size={36} className="text-slate-400" />
              <p className="mt-3 text-base font-semibold text-slate-800">No digest available yet.</p>
              <p className="mt-1 text-xs text-slate-500">
                There are no generated digests found for the selected date and branch scope.
              </p>
            </div>
          ) : (
            <>
              {/* Controls Bar: Date navigation & Branch selector */}
              <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-slate-200 bg-white p-3.5 shadow-sm">
                {/* Date Navigator */}
                <div className="flex items-center gap-2">
                  <Button
                    variant="outline"
                    size="sm"
                    onClick={handlePrevDate}
                    disabled={!canGoOlder || loadingDigest}
                    title="Previous available date (older)"
                    className="h-8 w-8 p-0"
                  >
                    <ChevronLeft size={16} />
                  </Button>

                  <div className="flex items-center gap-2 px-2">
                    <Calendar size={15} className="text-slate-500" />
                    <span className="text-sm font-semibold text-slate-900">
                      {selectedDate || 'No date'}
                    </span>
                  </div>

                  <Button
                    variant="outline"
                    size="sm"
                    onClick={handleNextDate}
                    disabled={!canGoNewer || loadingDigest}
                    title="Next available date (newer)"
                    className="h-8 w-8 p-0"
                  >
                    <ChevronRight size={16} />
                  </Button>
                </div>

                {/* Generated at & Branch Filter */}
                <div className="flex flex-wrap items-center gap-4">
                  {digestDetail?.generated_at && (
                    <div className="flex items-center gap-1.5 text-xs text-slate-500">
                      <Clock size={13} className="text-slate-400" />
                      <span>Generated: {formatKarachiTime(digestDetail.generated_at)}</span>
                    </div>
                  )}

                  {/* Show Branch selector only if user has access to more than one branch digest */}
                  {digestsForDate.length > 1 && (
                    <div className="flex items-center gap-1.5">
                      <Building2 size={14} className="text-slate-400" />
                      <select
                        value={selectedBranchKey}
                        onChange={(e) => handleSelectBranch(e.target.value)}
                        disabled={loadingDigest}
                        className="rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-800 shadow-sm focus:border-brand-500 focus:outline-none focus:ring-1 focus:ring-brand-500"
                      >
                        {digestsForDate.map((d) => {
                          const key = d.branch ? d.branch.code : 'all';
                          const label = d.branch ? `${d.branch.name} (${d.branch.code})` : 'All branches';
                          return (
                            <option key={key} value={key}>
                              {label}
                            </option>
                          );
                        })}
                      </select>
                    </div>
                  )}
                </div>
              </div>

              {/* Loading Skeleton */}
              {loadingDigest ? (
                <div className="space-y-4">
                  <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
                    {[1, 2, 3, 4].map((i) => (
                      <div key={i} className="h-24 animate-pulse rounded-xl bg-slate-100" />
                    ))}
                  </div>
                  <TableSkeleton rows={5} />
                </div>
              ) : error ? (
                <div className="flex items-center gap-3 rounded-xl border border-rose-200 bg-rose-50 p-4 text-sm text-rose-800">
                  <AlertCircle size={18} className="shrink-0 text-rose-600" />
                  <span>{error}</span>
                </div>
              ) : !digestDetail || !facts ? (
                <div className="flex flex-col items-center justify-center rounded-2xl border border-dashed border-slate-200 bg-slate-50/50 py-16 text-center">
                  <Calendar size={36} className="text-slate-400" />
                  <p className="mt-3 text-base font-semibold text-slate-800">No digest available yet.</p>
                  <p className="mt-1 text-xs text-slate-500">
                    There are no generated digests found for the selected date and branch scope.
                  </p>
                </div>
              ) : (
                <div className="space-y-6">
              {/* Summary Cards (2x2 on mobile, 4 in row on desktop) */}
              <div className="grid grid-cols-2 gap-3.5 sm:gap-4 lg:grid-cols-4">
                {/* Raised */}
                <Card
                  onClick={() => scrollToSection('sec-open')}
                  className="cursor-pointer border-slate-200/80 p-4 transition-all hover:border-brand-400 hover:shadow-md"
                >
                  <p className="text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                    Raised
                  </p>
                  <p className="mt-1.5 text-2xl font-bold tracking-tight text-slate-900">
                    {summary?.raised ?? 0}
                  </p>
                  <p className="mt-1 text-[11px] text-slate-400">Created yesterday</p>
                </Card>

                {/* Resolved */}
                <Card
                  onClick={() => {
                    setResolvedOpen(true);
                    scrollToSection('sec-resolved');
                  }}
                  className="cursor-pointer border-slate-200/80 p-4 transition-all hover:border-emerald-400 hover:shadow-md"
                >
                  <p className="text-[11px] font-semibold uppercase tracking-wider text-emerald-600">
                    Resolved
                  </p>
                  <p className="mt-1.5 text-2xl font-bold tracking-tight text-emerald-700">
                    {summary?.resolved ?? 0}
                  </p>
                  <p className="mt-1 text-[11px] text-slate-400">Fixed yesterday</p>
                </Card>

                {/* Still Open */}
                <Card
                  onClick={() => scrollToSection('sec-open')}
                  className="cursor-pointer border-slate-200/80 p-4 transition-all hover:border-amber-400 hover:shadow-md"
                >
                  <p className="text-[11px] font-semibold uppercase tracking-wider text-amber-600">
                    Still Open
                  </p>
                  <p className="mt-1.5 text-2xl font-bold tracking-tight text-amber-700">
                    {summary?.open ?? 0}
                  </p>
                  <p className="mt-1 text-[11px] text-slate-400">Need action</p>
                </Card>

                {/* Old Pending */}
                <Card
                  onClick={() => scrollToSection('sec-old-pending')}
                  className="cursor-pointer border-slate-200/80 p-4 transition-all hover:border-rose-400 hover:shadow-md"
                >
                  <p className="text-[11px] font-semibold uppercase tracking-wider text-rose-600">
                    Old Pending
                  </p>
                  <p className="mt-1.5 text-2xl font-bold tracking-tight text-rose-700">
                    {summary?.old_pending ?? 0}
                  </p>
                  <p className="mt-1 text-[11px] text-slate-400">Open for more than 3 days</p>
                </Card>
              </div>

              {/* Empty day notice */}
              {isDayEmpty && (
                <div className="flex flex-col items-center justify-center rounded-xl border border-emerald-200 bg-emerald-50/70 py-10 text-center">
                  <CheckCircle2 size={40} className="text-emerald-600" />
                  <p className="mt-2 text-xl font-bold text-emerald-900">
                    No exceptions yesterday ✅
                  </p>
                  <p className="mt-1 text-xs text-emerald-700">
                    Operations proceeded with zero raised or aging operational exceptions.
                  </p>
                </div>
              )}

              {/* SECTIONS IN EXACT REQUIRED ORDER */}

              {/* 1. 🔴 Old pending — oldest first */}
              {facts.old_pending && facts.old_pending.count > 0 && (
                <Card id="sec-old-pending" className="overflow-hidden border-rose-200 p-0 shadow-sm">
                  <div className="flex items-center justify-between border-b border-rose-100 bg-rose-50/80 px-4 py-3">
                    <h3 className="flex items-center gap-2 text-sm font-bold text-rose-900">
                      <AlertOctagon size={16} className="text-rose-600" />
                      Old Pending Exceptions ({facts.old_pending.count})
                    </h3>
                    <Badge tone="danger" className="text-[11px]">
                      &gt; 3 days
                    </Badge>
                  </div>

                  <div className="divide-y divide-slate-100">
                    {facts.old_pending.items.map((item) => {
                      const { url } = resolveDigestItemRoute(item, digestDetail.links);
                      const live = digestDetail.live_status?.[item.exception_id];
                      const link = digestDetail.links?.[item.exception_id];
                      const displayRef = link?.display_ref || item.ref;
                      const sourceLabel = link?.source_label || item.source_label;
                      return (
                        <div
                          key={item.exception_id}
                          className="flex flex-col gap-2 p-3.5 transition-colors hover:bg-slate-50/60 sm:flex-row sm:items-center sm:justify-between"
                        >
                          <div className="flex flex-wrap items-center gap-2 text-xs">
                            <Link
                              to={url}
                              className="group inline-flex items-center gap-1 font-semibold text-brand-700 hover:text-brand-900 hover:underline cursor-pointer"
                            >
                              {sourceLabel && (
                                <span className="font-normal text-slate-500 mr-0.5">{sourceLabel}:</span>
                              )}
                              <span>{displayRef}</span>
                              <ExternalLink size={11} className="transition-transform group-hover:translate-x-0.5" />
                            </Link>
                            {item.vehicle_code && (
                              <span className="rounded bg-slate-100 px-1.5 py-0.5 text-[11px] font-medium text-slate-700">
                                {item.vehicle_code}
                              </span>
                            )}
                            <span className="text-slate-700">{item.reason}</span>
                            <LiveStatusBadge status={live} />
                          </div>

                          <div className="text-right text-xs font-semibold text-rose-700">
                            {item.age_days}d old
                          </div>
                        </div>
                      );
                    })}
                  </div>

                  {facts.old_pending.count > facts.old_pending.items.length && (
                    <div className="border-t border-slate-100 bg-slate-50/50 p-2 text-center text-xs text-slate-500">
                      ...and {facts.old_pending.count - facts.old_pending.items.length} more
                    </div>
                  )}
                </Card>
              )}

              {/* 2. 🟠 Open from yesterday — collapsible groups per exception type */}
              {facts.open_by_type && Object.keys(facts.open_by_type).length > 0 && (
                <div id="sec-open" className="space-y-3">
                  <div className="flex items-center gap-2">
                    <AlertTriangle size={17} className="text-amber-600" />
                    <h3 className="text-sm font-bold text-slate-900">
                      Open Exceptions from Yesterday
                    </h3>
                  </div>

                  {Object.entries(facts.open_by_type).map(([typeKey, typeData]) => {
                    const isCollapsed = Boolean(openGroupsCollapsed[typeKey]);
                    const humanTypeName = typeKey.replace(/_/g, ' ').replace(/\b\w/g, (c) => c.toUpperCase());
                    return (
                      <Card key={typeKey} className="overflow-hidden border-slate-200 p-0 shadow-sm">
                        <button
                          type="button"
                          onClick={() => toggleGroupCollapse(typeKey)}
                          className="flex w-full items-center justify-between border-b border-slate-100 bg-slate-50/80 px-4 py-2.5 text-left transition-colors hover:bg-slate-100/70"
                        >
                          <div className="flex items-center gap-2">
                            <span className="text-xs font-semibold text-slate-800">
                              {humanTypeName}
                            </span>
                            <span className="rounded-full bg-slate-200 px-2 py-0.5 text-[10.5px] font-semibold text-slate-700">
                              {typeData.count} {typeData.count === 1 ? 'exception' : 'exceptions'}
                            </span>
                          </div>
                          {isCollapsed ? (
                            <ChevronDown size={15} className="text-slate-500" />
                          ) : (
                            <ChevronUp size={15} className="text-slate-500" />
                          )}
                        </button>

                        {!isCollapsed && (
                          <div className="divide-y divide-slate-100">
                            {typeData.items.map((item) => {
                              const { url } = resolveDigestItemRoute(item, digestDetail.links);
                              const live = digestDetail.live_status?.[item.exception_id];
                              const link = digestDetail.links?.[item.exception_id];
                              const displayRef = link?.display_ref || item.ref;
                              const sourceLabel = link?.source_label || item.source_label;
                              return (
                                <div
                                  key={item.exception_id}
                                  className="flex flex-col gap-1.5 p-3 text-xs transition-colors hover:bg-slate-50/60 sm:flex-row sm:items-center sm:justify-between"
                                >
                                  <div className="flex flex-wrap items-center gap-2">
                                    <Link
                                      to={url}
                                      className="group inline-flex items-center gap-1 font-semibold text-brand-700 hover:text-brand-900 hover:underline cursor-pointer"
                                    >
                                      {sourceLabel && (
                                        <span className="font-normal text-slate-500 mr-0.5">{sourceLabel}:</span>
                                      )}
                                      <span>{displayRef}</span>
                                      <ExternalLink size={11} className="transition-transform group-hover:translate-x-0.5" />
                                    </Link>
                                    {item.vehicle_code && (
                                      <span className="rounded bg-slate-100 px-1.5 py-0.5 text-[11px] font-medium text-slate-700">
                                        {item.vehicle_code}
                                      </span>
                                    )}
                                    <span className="text-slate-600">{item.reason}</span>
                                    <LiveStatusBadge status={live} />
                                  </div>
                                </div>
                              );
                            })}

                            {typeData.count > typeData.items.length && (
                              <div className="p-2 text-center text-xs text-slate-500">
                                ...and {typeData.count - typeData.items.length} more
                              </div>
                            )}
                          </div>
                        )}
                      </Card>
                    );
                  })}
                </div>
              )}

              {/* 3. 🚚 Top vehicles — vehicle code + count */}
              {facts.top_vehicles && facts.top_vehicles.length > 0 && (
                <Card className="p-4 shadow-sm">
                  <div className="flex items-center gap-2 border-b border-slate-100 pb-2.5">
                    <Truck size={17} className="text-brand-600" />
                    <h3 className="text-sm font-bold text-slate-900">
                      Top Vehicles with Exceptions
                    </h3>
                  </div>

                  <div className="mt-3 grid grid-cols-1 gap-2.5 sm:grid-cols-2 md:grid-cols-3">
                    {facts.top_vehicles.map((v) => {
                      const vehicleUrl = v.vehicle_id
                        ? `/app/fleet/vehicles/${v.vehicle_id}`
                        : '/app/fleet/vehicles';
                      return (
                        <Link
                          key={v.vehicle_code}
                          to={vehicleUrl}
                          className="group flex items-center justify-between rounded-lg border border-slate-200/80 bg-slate-50/70 p-2.5 text-xs transition-colors hover:border-brand-300 hover:bg-brand-50/60 cursor-pointer shadow-sm"
                        >
                          <div className="flex items-center gap-2 font-semibold text-slate-800 group-hover:text-brand-900">
                            <Truck size={14} className="text-slate-500 group-hover:text-brand-600 transition-colors" />
                            <span>{v.vehicle_code}</span>
                            <ExternalLink size={11} className="opacity-0 group-hover:opacity-100 text-brand-600 transition-opacity" />
                          </div>
                          <Badge tone="neutral">
                            {v.count} {v.count === 1 ? 'exception' : 'exceptions'}
                          </Badge>
                        </Link>
                      );
                    })}
                  </div>
                </Card>
              )}

              {/* 4. ℹ️ Feature not available — one line per entry */}
              {facts.unavailable_features && facts.unavailable_features.length > 0 && (
                <Card className="border-slate-200 bg-slate-50/70 p-4 shadow-sm">
                  <div className="flex items-center gap-2 border-b border-slate-200/80 pb-2">
                    <Info size={16} className="text-slate-500" />
                    <h3 className="text-xs font-bold uppercase tracking-wider text-slate-700">
                      System & Feature Informational Notices
                    </h3>
                  </div>
                  <div className="mt-2.5 space-y-1.5 text-xs text-slate-600">
                    {facts.unavailable_features.map((u, i) => {
                      const humanName = u.type
                        .replace(/_/g, ' ')
                        .replace(/\b\w/g, (c) => c.toUpperCase());
                      return (
                        <p key={i} className="flex items-center gap-1.5 font-medium">
                          <span className="h-1.5 w-1.5 rounded-full bg-slate-400" />
                          <span>
                            {humanName}: {u.new_count}{' '}
                            {u.new_count === 1 ? 'new yesterday' : 'new yesterday'} ({u.label})
                          </span>
                        </p>
                      );
                    })}
                  </div>
                </Card>
              )}

              {/* 5. ✅ Resolved — collapsed by default, shows count; expands to list */}
              {facts.resolved && (
                <Card id="sec-resolved" className="overflow-hidden border-emerald-200 p-0 shadow-sm">
                  <button
                    type="button"
                    onClick={() => setResolvedOpen((prev) => !prev)}
                    className="flex w-full items-center justify-between border-b border-emerald-100 bg-emerald-50/70 px-4 py-3 text-left transition-colors hover:bg-emerald-100/50"
                  >
                    <div className="flex items-center gap-2">
                      <CheckCircle2 size={16} className="text-emerald-600" />
                      <span className="text-sm font-bold text-emerald-900">
                        Resolved Yesterday ({facts.resolved.count})
                      </span>
                    </div>
                    <div className="flex items-center gap-2">
                      <span className="text-xs text-emerald-700">
                        {resolvedOpen ? 'Collapse' : 'Expand list'}
                      </span>
                      {resolvedOpen ? (
                        <ChevronUp size={16} className="text-emerald-700" />
                      ) : (
                        <ChevronDown size={16} className="text-emerald-700" />
                      )}
                    </div>
                  </button>

                  {resolvedOpen && (
                    <div className="divide-y divide-slate-100">
                      {facts.resolved.items.length === 0 ? (
                        <p className="p-4 text-center text-xs text-slate-500">
                          No exceptions were resolved yesterday.
                        </p>
                      ) : (
                        facts.resolved.items.map((item) => {
                          const { url } = resolveDigestItemRoute(item, digestDetail.links);
                          const link = digestDetail.links?.[item.exception_id];
                          const displayRef = link?.display_ref || item.ref;
                          const sourceLabel = link?.source_label || item.source_label;
                          return (
                            <div
                              key={item.exception_id}
                              className="flex flex-col gap-1.5 p-3 text-xs transition-colors hover:bg-slate-50/60 sm:flex-row sm:items-center sm:justify-between"
                            >
                              <div className="flex flex-wrap items-center gap-2">
                                <Link
                                  to={url}
                                  className="group inline-flex items-center gap-1 font-semibold text-brand-700 hover:text-brand-900 hover:underline cursor-pointer"
                                >
                                  {sourceLabel && (
                                    <span className="font-normal text-slate-500 mr-0.5">{sourceLabel}:</span>
                                  )}
                                  <span>{displayRef}</span>
                                  <ExternalLink size={11} className="transition-transform group-hover:translate-x-0.5" />
                                </Link>
                                {item.vehicle_code && (
                                  <span className="rounded bg-slate-100 px-1.5 py-0.5 text-[11px] font-medium text-slate-700">
                                    {item.vehicle_code}
                                  </span>
                                )}
                                <span className="text-slate-600">{item.reason}</span>
                              </div>
                              <span className="text-[11px] font-medium text-emerald-600">
                                Resolved
                              </span>
                            </div>
                          );
                        })
                      )}

                      {facts.resolved.count > facts.resolved.items.length && (
                        <div className="p-2 text-center text-xs text-slate-500">
                          ...and {facts.resolved.count - facts.resolved.items.length} more
                        </div>
                      )}
                    </div>
                  )}
                </Card>
              )}
            </div>
          )}
        </>
      )}
    </div>
  )}
</div>
);
}
