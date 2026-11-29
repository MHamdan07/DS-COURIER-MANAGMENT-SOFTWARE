import { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { CheckCircle2, Calendar, Plus, AlertTriangle, Users } from 'lucide-react';
import { PageHeader } from '@/components/layout/PageHeader';
import { Card } from '@/components/ui/Card';
import { Tabs } from '@/components/ui/Tabs';
import { Button } from '@/components/ui/Button';
import { Select } from '@/components/ui/Field';
import { TableSkeleton } from '@/components/ui/Skeleton';
import { EmptyState } from '@/components/ui/EmptyState';
import { useToast } from '@/components/ui/Toast';
import { formatDateTime, toCompanyDateTimeLocal, getCompanyToday } from '@/lib/format';
import { useAuth } from '@/lib/auth';
import { ApiError } from '@/lib/apiClient';
import { crmApi } from './crmApi';
import { ScheduleFollowupModal } from './components/ScheduleFollowupModal';
import { useAutoRefresh } from '@/lib/useAutoRefresh';
import type { ActivityItem } from './types';

const TABS = [
  { id: 'overdue', label: 'Overdue' },
  { id: 'today', label: 'Today' },
  { id: 'upcoming', label: 'Upcoming' },
  { id: 'all_open', label: 'All Open' },
  { id: 'completed', label: 'Completed' },
];

export function FollowupsPage() {
  const toast = useToast();
  const { can } = useAuth();
  const canManageAll = can('crm:manage_all');
  const [tab, setTab] = useState('today');
  const [activities, setActivities] = useState<ActivityItem[]>([]);
  const [users, setUsers] = useState<Array<{ id: string; name: string }>>([]);
  const [assigneeFilter, setAssigneeFilter] = useState('');
  const [loading, setLoading] = useState(true);
  const [showLogModal, setShowLogModal] = useState(false);

  const loadActivities = useCallback(() => {
    setLoading(true);
    crmApi
      .listActivities(assigneeFilter ? { assigned_to: assigneeFilter } : undefined)
      .then((items) => {
        setActivities(items || []);
      })
      .catch((err) => {
        toast({
          type: 'error',
          title: 'Failed to load follow-ups',
          description: err instanceof Error ? err.message : undefined,
        });
      })
      .finally(() => setLoading(false));
  }, [assigneeFilter, toast]);

  useEffect(() => {
    loadActivities();
  }, [loadActivities]);

  // Auto-refresh: 45s background polling, pause if schedule followup modal is open, trigger on window focus
  useAutoRefresh({
    onRefresh: () => loadActivities(),
    intervalMs: 45000,
    isPaused: showLogModal,
  });

  useEffect(() => {
    if (canManageAll) {
      crmApi
        .getUsers()
        .then((u) => setUsers(u))
        .catch(() => {});
    }
  }, [canManageAll]);

  const handleToggle = async (id: string) => {
    try {
      await crmApi.toggleActivityStatus(id);
      loadActivities();
    } catch (err) {
      toast({
        type: 'error',
        title: 'Could not update status',
        description: err instanceof ApiError ? err.message : undefined,
      });
    }
  };

  // Filter activities based on active tab and assignee
  const todayStr = getCompanyToday();
  const filteredActivities = activities.filter((act) => {
    if (tab === 'completed') {
      return act.status === 'done';
    }

    if (act.status !== 'open') return false;

    if (tab === 'all_open') return true;

    const actDateStr = act.due_at ? toCompanyDateTimeLocal(act.due_at).slice(0, 10) : '';

    if (tab === 'overdue') {
      return Boolean(act.is_overdue);
    }
    if (tab === 'today') {
      return actDateStr === todayStr;
    }
    if (tab === 'upcoming') {
      return actDateStr > todayStr || (!act.due_at && !act.is_overdue);
    }

    return true;
  });

  return (
    <div>
      <PageHeader
        title="Follow-ups & Activities"
        description="Scheduled client calls, meetings, site visits, and commercial milestones."
        breadcrumbs={[{ label: 'CRM' }, { label: 'Follow-ups' }]}
        actions={
          can('crm:write') ? (
            <Button variant="primary" size="sm" icon={Plus} onClick={() => setShowLogModal(true)}>
              Log Activity
            </Button>
          ) : undefined
        }
      />

      <Card className="mb-6">
        <div className="flex flex-col justify-between gap-3 border-b border-slate-100 px-4 pt-2 sm:flex-row sm:items-center">
          <Tabs
            value={tab}
            onChange={setTab}
            tabs={TABS}
            className="border-none"
          />

          {canManageAll && (
            <div className="flex items-center gap-2 pb-2 sm:pb-0">
              <Users size={14} className="text-slate-400" />
              <div className="w-48">
                <Select
                  value={assigneeFilter}
                  onChange={(e) => setAssigneeFilter(e.target.value)}
                  options={[
                    { label: 'All Assignees', value: '' },
                    ...users.map((u) => ({ label: u.name, value: u.id })),
                  ]}
                />
              </div>
            </div>
          )}
        </div>

        {loading ? (
          <TableSkeleton rows={5} columns={6} />
        ) : filteredActivities.length === 0 ? (
          <EmptyState
            icon={Calendar}
            title="No activities in this view"
            description="All clear for this timeframe. Schedule new follow-ups to keep client momentum."
            action={
              can('crm:write') ? (
                <Button variant="outline" size="sm" icon={Plus} onClick={() => setShowLogModal(true)}>
                  Schedule Follow-up
                </Button>
              ) : undefined
            }
          />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-slate-100 bg-slate-50/75 text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                <tr>
                  <th className="w-10 px-4 py-3 text-center">Done</th>
                  <th className="px-4 py-3">Subject & Notes</th>
                  <th className="px-4 py-3">Type</th>
                  <th className="px-4 py-3">Lead / Customer</th>
                  <th className="px-4 py-3">Due Date / Time</th>
                  <th className="px-4 py-3">Assigned To</th>
                  <th className="px-4 py-3">Status</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {filteredActivities.map((act) => (
                  <tr
                    key={act.id}
                    className={`transition-colors hover:bg-slate-50 ${
                      act.is_overdue && act.status === 'open' ? 'bg-rose-50/20' : ''
                    }`}
                  >
                    <td className="px-4 py-3.5 text-center">
                      <button
                        type="button"
                        onClick={() => handleToggle(act.id)}
                        className={`flex h-5 w-5 items-center justify-center rounded border transition-colors ${
                          act.status === 'done'
                            ? 'border-emerald-600 bg-emerald-600 text-white'
                            : 'border-slate-300 bg-white text-transparent hover:border-brand-500'
                        }`}
                        title={act.status === 'done' ? 'Mark undone' : 'Mark done'}
                      >
                        <CheckCircle2 size={13} />
                      </button>
                    </td>

                    <td className="px-4 py-3.5">
                      <div className="font-semibold text-slate-900">{act.subject}</div>
                      {act.notes && (
                        <div className="mt-0.5 text-slate-500 text-[11px] line-clamp-1">{act.notes}</div>
                      )}
                    </td>

                    <td className="px-4 py-3.5">
                      <span className="rounded bg-slate-100 px-2 py-0.5 text-[11px] font-semibold text-slate-700">
                        {act.activity_type}
                      </span>
                    </td>

                    <td className="px-4 py-3.5">
                      {act.lead ? (
                        <Link
                          to={`/app/crm/leads/${act.lead}`}
                          className="font-medium text-brand-700 hover:underline"
                        >
                          {act.lead_name} ({act.lead_no})
                        </Link>
                      ) : act.customer ? (
                        <Link
                          to={`/app/customers/${act.customer}`}
                          className="font-medium text-emerald-700 hover:underline"
                        >
                          {act.customer_name} ({act.customer_code})
                        </Link>
                      ) : (
                        <span className="text-slate-400">General</span>
                      )}
                    </td>

                    <td className="px-4 py-3.5">
                      {act.due_at ? (
                        <div className="flex items-center gap-1.5">
                          <span
                            className={
                              act.is_overdue && act.status === 'open'
                                ? 'font-semibold text-rose-600 flex items-center gap-1'
                                : 'text-slate-600'
                            }
                          >
                            {act.is_overdue && act.status === 'open' && (
                              <span className="inline-flex items-center gap-0.5 rounded bg-rose-100 px-1.5 py-0.5 text-[10px] font-bold text-rose-700">
                                <AlertTriangle size={10} /> Overdue
                              </span>
                            )}
                            {formatDateTime(act.due_at)}
                          </span>
                        </div>
                      ) : (
                        <span className="text-slate-400">No deadline</span>
                      )}
                    </td>

                    <td className="px-4 py-3.5 text-slate-600">{act.assigned_to_name || 'Self'}</td>

                    <td className="px-4 py-3.5">
                      {act.status === 'done' ? (
                        <span className="inline-flex rounded-full bg-emerald-100 px-2 py-0.5 text-[10px] font-semibold text-emerald-800">
                          Completed
                        </span>
                      ) : (
                        <span className="inline-flex rounded-full bg-amber-100 px-2 py-0.5 text-[10px] font-semibold text-amber-800">
                          Open
                        </span>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>

      <ScheduleFollowupModal
        open={showLogModal}
        onClose={() => setShowLogModal(false)}
        onScheduled={loadActivities}
      />
    </div>
  );
}
