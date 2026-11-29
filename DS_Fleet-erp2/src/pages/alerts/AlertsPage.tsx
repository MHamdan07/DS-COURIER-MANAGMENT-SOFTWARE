import { useEffect, useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import { motion } from 'framer-motion';
import {
  AlertTriangle,
  Check,
  CheckCheck,
  Bell,
  ExternalLink,
  ShieldAlert,
  Clock,
  Filter,
} from 'lucide-react';
import { PageHeader } from '@/components/layout/PageHeader';
import { Toolbar } from '@/components/ui/Toolbar';
import { Select } from '@/components/ui/Field';
import { Button } from '@/components/ui/Button';
import { Card } from '@/components/ui/Card';
import { StatusBadge, Badge } from '@/components/ui/Badge';
import { EmptyState } from '@/components/ui/EmptyState';
import { Tabs } from '@/components/ui/Tabs';
import { analyticsApi, type Notification } from '@/lib/analyticsApi';
import { opsApi, type OperationException } from '@/lib/opsApi';
import { formatSourceModule } from '@/lib/exceptionUtils';
import { cn, timeAgo, formatDateTime } from '@/lib/utils';
import { useToast } from '@/components/ui/Toast';

export function AlertsPage() {
  const toast = useToast();

  const [activeTab, setActiveTab] = useState<'notifications' | 'exceptions'>('notifications');
  const [notifications, setNotifications] = useState<Notification[]>([]);
  const [exceptions, setExceptions] = useState<OperationException[]>([]);
  const [loading, setLoading] = useState(true);

  // Filters
  const [readFilter, setReadFilter] = useState<string>('all'); // all | unread | read
  const [severityFilter, setSeverityFilter] = useState<string>(''); // for exceptions

  async function loadData() {
    setLoading(true);
    try {
      const [notifsRes, exRes] = await Promise.all([
        analyticsApi.notifications.list({ page_size: 100 }).catch(() => ({ count: 0, results: [] })),
        opsApi.exceptions.list({ page_size: 100 }).catch(() => ({ count: 0, results: [] })),
      ]);

      const nList = notifsRes.results || [];
      const eList = exRes.results || [];

      setNotifications(nList);
      setExceptions(eList);
    } catch (err) {
      console.error('Failed to load alerts and exceptions:', err);
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    loadData();
  }, []);

  // Mark single notification read
  async function markNotificationRead(id: string) {
    setNotifications((prev) =>
      prev.map((n) => (n.id === id ? { ...n, read_at: new Date().toISOString() } : n))
    );
    try {
      await analyticsApi.notifications.markRead(id);
      window.dispatchEvent(new Event('notifications-updated'));
      toast({ type: 'success', title: 'Marked as read' });
    } catch {
      loadData();
    }
  }

  // Mark all unread notifications read
  async function markAllNotificationsRead() {
    setNotifications((prev) =>
      prev.map((n) => ({ ...n, read_at: n.read_at || new Date().toISOString() }))
    );
    try {
      await analyticsApi.notifications.markAllRead();
      window.dispatchEvent(new Event('notifications-updated'));
      toast({ type: 'success', title: 'All notifications marked as read' });
      await loadData();
    } catch {
      loadData();
    }
  }

  function getExceptionSeverity(type: string): 'critical' | 'high' | 'medium' | 'low' {
    if (['breakdown', 'accident', 'unauthorized_stop', 'route_deviation', 'theft'].some((k) => type.includes(k))) {
      return 'critical';
    }
    if (['delay', 'idling', 'offline', 'speeding', 'fuel_anomaly', 'limit'].some((k) => type.includes(k))) {
      return 'high';
    }
    return 'medium';
  }

  // Counts
  const unreadNotifsCount = useMemo(
    () => notifications.filter((n) => !n.read_at).length,
    [notifications]
  );
  const criticalExceptionsCount = useMemo(
    () => exceptions.filter((e) => getExceptionSeverity(e.exception_type) === 'critical' && e.status !== 'resolved').length,
    [exceptions]
  );
  const highExceptionsCount = useMemo(
    () => exceptions.filter((e) => getExceptionSeverity(e.exception_type) === 'high' && e.status !== 'resolved').length,
    [exceptions]
  );

  // Filtered Notifications
  const filteredNotifications = useMemo(() => {
    return notifications.filter((n) => {
      if (readFilter === 'unread' && n.read_at) return false;
      if (readFilter === 'read' && !n.read_at) return false;
      return true;
    });
  }, [notifications, readFilter]);

  // Filtered Exceptions
  const filteredExceptions = useMemo(() => {
    return exceptions.filter((e) => {
      if (severityFilter && getExceptionSeverity(e.exception_type) !== severityFilter) return false;
      return true;
    });
  }, [exceptions, severityFilter]);

  function getEntityLink(entityType?: string | null, entityId?: string | null) {
    if (!entityType) return null;
    const type = entityType.toLowerCase();
    if (type.includes('approval_rule')) {
      return '/app/admin/settings?tab=approval-rules';
    }
    if (!entityId) return null;
    if (type.includes('trip')) return `/app/trips/${entityId}`;
    if (type.includes('vehicle')) return `/app/fleet/vehicles/${entityId}`;
    if (type.includes('driver')) return `/app/fleet/drivers/${entityId}`;
    if (type.includes('invoice')) return `/app/finance/invoices/${entityId}`;
    if (type.includes('expense')) return `/app/finance/expenses`;
    if (type.includes('approval')) return `/app/approvals`;
    if (type.includes('job')) return `/app/jobs`;
    if (type.includes('rrr')) return `/app/rrr/${entityId}`;
    return null;
  }

  return (
    <div className="space-y-6">
      <PageHeader
        title="Alerts & Incident Center"
        description="Real-time platform notifications, security signals, and active operational exceptions requiring escalation."
        breadcrumbs={[{ label: 'Platform' }, { label: 'Alerts' }]}
        actions={
          activeTab === 'notifications' && unreadNotifsCount > 0 ? (
            <Button
              variant="secondary"
              size="sm"
              icon={CheckCheck}
              onClick={markAllNotificationsRead}
            >
              Mark all as read
            </Button>
          ) : undefined
        }
      />

      {/* KPI Cards */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
        <Card className="px-4 py-3.5">
          <p className="text-xs font-medium text-slate-500">Unread Notifications</p>
          <p className="mt-1 font-display text-2xl font-bold text-brand-800">{unreadNotifsCount}</p>
        </Card>
        <Card className="px-4 py-3.5">
          <p className="text-xs font-medium text-slate-500">Critical Open Exceptions</p>
          <p className="mt-1 font-display text-2xl font-bold text-rose-600">{criticalExceptionsCount}</p>
        </Card>
        <Card className="px-4 py-3.5">
          <p className="text-xs font-medium text-slate-500">High Open Exceptions</p>
          <p className="mt-1 font-display text-2xl font-bold text-amber-600">{highExceptionsCount}</p>
        </Card>
      </div>

      <Tabs
        value={activeTab}
        onChange={(val) => setActiveTab(val as 'notifications' | 'exceptions')}
        tabs={[
          {
            id: 'notifications',
            label: `System Notifications (${unreadNotifsCount} Unread)`,
          },
          {
            id: 'exceptions',
            label: `Operational Exceptions (${exceptions.length})`,
          },
        ]}
      />

      {/* TAB 1: NOTIFICATIONS */}
      {activeTab === 'notifications' && (
        <div className="space-y-4">
          <Toolbar>
            <div className="flex items-center gap-2">
              <Filter size={14} className="text-slate-400" />
              <Select
                value={readFilter}
                onChange={(e) => setReadFilter(e.target.value)}
                options={[
                  { label: 'All Notifications', value: 'all' },
                  { label: 'Unread Only', value: 'unread' },
                  { label: 'Read Only', value: 'read' },
                ]}
                className="w-44"
              />
            </div>
          </Toolbar>

          <Card>
            {!loading && filteredNotifications.length === 0 ? (
              <EmptyState
                title="No notifications"
                description={
                  readFilter === 'unread'
                    ? "You're all caught up! No unread notifications."
                    : 'No platform notifications recorded yet.'
                }
              />
            ) : (
              <div className="divide-y divide-slate-100">
                {filteredNotifications.map((n, i) => {
                  const link = getEntityLink(n.entity_type, n.entity_id);
                  const isUnread = !n.read_at;

                  return (
                    <motion.div
                      key={n.id}
                      initial={{ opacity: 0 }}
                      animate={{ opacity: 1 }}
                      transition={{ delay: Math.min(i * 0.02, 0.3), duration: 0.2 }}
                      className={cn(
                        'flex items-start gap-3.5 px-5 py-4 transition-colors',
                        isUnread ? 'bg-brand-50/25 hover:bg-brand-50/40' : 'hover:bg-slate-50/60'
                      )}
                    >
                      <span
                        className={cn(
                          'mt-0.5 flex h-9 w-9 shrink-0 items-center justify-center rounded-lg',
                          isUnread ? 'bg-brand-100 text-brand-700' : 'bg-slate-100 text-slate-500'
                        )}
                      >
                        <Bell size={16} />
                      </span>

                      <div className="min-w-0 flex-1">
                        <div className="flex flex-wrap items-center gap-2">
                          <p className="text-[13.5px] font-semibold text-brand-950">{n.title}</p>
                          {n.alert_type_name && (
                            <span className="rounded-md bg-slate-100 px-2 py-0.5 text-[11px] font-medium text-slate-600">
                              {n.alert_type_name}
                            </span>
                          )}
                          {isUnread && <span className="h-2 w-2 rounded-full bg-brand-600" />}
                        </div>

                        <p className="mt-1 text-[13px] text-slate-600 leading-relaxed">{n.message}</p>

                        <div className="mt-2 flex flex-wrap items-center gap-3 text-[11px] text-slate-400">
                          <span className="flex items-center gap-1">
                            <Clock size={12} />
                            {timeAgo(n.created_at)}
                          </span>

                          {link && (
                            <Link
                              to={link}
                              className="flex items-center gap-1 font-semibold text-brand-700 hover:text-brand-900 hover:underline"
                            >
                              <ExternalLink size={12} />
                              {n.entity_type?.toLowerCase().includes('approval_rule')
                                ? 'Configure approval rules'
                                : `View Related ${(n as any).entity_label || (n.entity_type ? n.entity_type.replace(/_/g, " ") : "Item")}`}
                            </Link>
                          )}
                        </div>
                      </div>

                      {isUnread && (
                        <button
                          onClick={() => markNotificationRead(n.id)}
                          className="flex shrink-0 items-center gap-1 rounded-md px-2.5 py-1 text-xs font-medium text-brand-700 transition-colors hover:bg-brand-50"
                        >
                          <Check size={13} /> Mark read
                        </button>
                      )}
                    </motion.div>
                  );
                })}
              </div>
            )}
          </Card>
        </div>
      )}

      {/* TAB 2: OPERATIONAL EXCEPTIONS */}
      {activeTab === 'exceptions' && (
        <div className="space-y-4">
          <Toolbar>
            <div className="flex items-center gap-2">
              <Filter size={14} className="text-slate-400" />
              <Select
                value={severityFilter}
                onChange={(e) => setSeverityFilter(e.target.value)}
                options={[
                  { label: 'All Severities', value: '' },
                  { label: 'Critical', value: 'critical' },
                  { label: 'High', value: 'high' },
                  { label: 'Medium', value: 'medium' },
                  { label: 'Low', value: 'low' },
                ]}
                className="w-44"
              />
            </div>
            <Link to="/app/exceptions" className="text-xs font-semibold text-brand-700 hover:underline ml-auto">
              Manage in Exceptions Center →
            </Link>
          </Toolbar>

          <Card>
            {!loading && filteredExceptions.length === 0 ? (
              <EmptyState
                title="No operational exceptions"
                description="Zero active exceptions matching your filters."
              />
            ) : (
              <div className="divide-y divide-slate-100">
                {filteredExceptions.map((ex, i) => {
                  const sev = getExceptionSeverity(ex.exception_type);
                  return (
                    <motion.div
                      key={ex.id}
                      initial={{ opacity: 0 }}
                      animate={{ opacity: 1 }}
                      transition={{ delay: Math.min(i * 0.02, 0.3), duration: 0.2 }}
                      className="flex items-start gap-3.5 px-5 py-4 hover:bg-slate-50/60 transition-colors"
                    >
                        <span
                          className={cn(
                            'mt-0.5 flex h-9 w-9 shrink-0 items-center justify-center rounded-lg',
                            sev === 'critical'
                              ? 'bg-rose-50 text-rose-600'
                              : sev === 'high'
                              ? 'bg-amber-50 text-amber-600'
                              : 'bg-sky-50 text-sky-600'
                          )}
                        >
                          {sev === 'critical' || sev === 'high' ? (
                            <ShieldAlert size={16} />
                          ) : (
                            <AlertTriangle size={16} />
                          )}
                        </span>

                        <div className="min-w-0 flex-1">
                          <div className="flex flex-wrap items-center gap-2">
                            <p className="text-[13.5px] font-semibold text-brand-950 capitalize">
                              {ex.exception_type.replace(/_/g, ' ')}
                            </p>
                            <Badge
                              tone={
                                sev === 'critical'
                                  ? 'danger'
                                  : sev === 'high'
                                  ? 'warning'
                                  : 'info'
                              }
                            >
                              {sev.toUpperCase()}
                            </Badge>
                            <StatusBadge status={ex.status} />
                            <span className="rounded bg-slate-100 px-1.5 py-0.5 text-[10.5px] font-medium text-slate-700">
                              {formatSourceModule(ex.source_module)}
                            </span>
                          </div>

                          <p className="mt-1 text-[13px] text-slate-600 leading-relaxed">
                            {ex.resolution_note || `Exception detected in ${formatSourceModule(ex.source_module)} by ${ex.detected_by || 'system'}.`}
                          </p>

                          <div className="mt-2 flex flex-wrap items-center gap-3 text-[11px] text-slate-400">
                            <span>Detected {formatDateTime(ex.detected_at)}</span>
                        {ex.trip && (
                          <Link
                            to={`/app/trips/${ex.trip}`}
                            className="font-semibold text-brand-700 hover:underline"
                          >
                            Trip Sheet ({(ex as any).trip_no || ex.trip.slice(0, 8)}) →
                          </Link>
                        )}
                        {ex.vehicle && (
                          <Link
                            to={`/app/fleet/vehicles/${ex.vehicle}`}
                            className="font-semibold text-brand-700 hover:underline"
                          >
                            Vehicle 360 ({(ex as any).vehicle_unit_no || (ex as any).vehicle_plate || ex.vehicle.slice(0, 8)}) →
                          </Link>
                        )}
                      </div>
                    </div>
                  </motion.div>
                );
              })}
            </div>
            )}
          </Card>
        </div>
      )}
    </div>
  );
}
