import { useEffect, useMemo, useState, useCallback } from 'react';
import { History, Eye, ShieldCheck, ShieldAlert, LogIn, ArrowRight } from 'lucide-react';
import { PageHeader } from '@/components/layout/PageHeader';
import { Toolbar } from '@/components/ui/Toolbar';
import { SearchInput } from '@/components/ui/SearchInput';
import { Card } from '@/components/ui/Card';
import { Badge } from '@/components/ui/Badge';
import { Tabs } from '@/components/ui/Tabs';
import { Button } from '@/components/ui/Button';
import { Modal } from '@/components/ui/Modal';
import { DataTable, type Column } from '@/components/ui/DataTable';
import { TableSkeleton } from '@/components/ui/Skeleton';
import { Select } from '@/components/ui/Field';
import { formatDateTime } from '@/lib/utils';
import { ApiError } from '@/lib/apiClient';
import {
  adminApi,
  extractResults,
  type AuditLog,
  type LoginHistory,
  type IntegrationEvent,
  type PlatformRole,
  type Department,
  type PlatformUser,
} from '@/lib/adminApi';

const ACTION_OPTIONS = [
  { label: 'All Actions', value: 'all' },
  { label: 'CREATE', value: 'CREATE' },
  { label: 'UPDATE', value: 'UPDATE' },
  { label: 'DELETE', value: 'DELETE' },
];

export function AuditTrailPage() {
  const [tab, setTab] = useState<'audit' | 'login' | 'integration'>('audit');
  const [search, setSearch] = useState('');
  const [actionFilter, setActionFilter] = useState('all');
  const [entityFilter, setEntityFilter] = useState('all');
  const [dateFrom, setDateFrom] = useState('');
  const [dateTo, setDateTo] = useState('');

  const [auditLogs, setAuditLogs] = useState<AuditLog[]>([]);
  const [loginLogs, setLoginLogs] = useState<LoginHistory[]>([]);
  const [integrationLogs, setIntegrationLogs] = useState<IntegrationEvent[]>([]);
  const [roles, setRoles] = useState<PlatformRole[]>([]);
  const [departments, setDepartments] = useState<Department[]>([]);
  const [users, setUsers] = useState<PlatformUser[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  // Diff Modal state
  const [selectedEntry, setSelectedEntry] = useState<AuditLog | null>(null);

  const loadData = useCallback(() => {
    setLoading(true);
    Promise.all([
      adminApi.auditLogs.list().then(extractResults),
      adminApi.loginHistory.list().then(extractResults),
      adminApi.integrationEvents.list().then(extractResults).catch(() => []),
      adminApi.roles.list().then(extractResults).catch(() => []),
      adminApi.departments.list().then(extractResults).catch(() => []),
      adminApi.users.list({ page_size: 200 }).then(extractResults).catch(() => []),
    ])
      .then(([aLogs, lLogs, iLogs, rList, dList, uList]) => {
        setAuditLogs(aLogs);
        setLoginLogs(lLogs);
        setIntegrationLogs(iLogs);
        setRoles(rList);
        setDepartments(dList);
        setUsers(uList);
        setError(null);
      })
      .catch((err) => {
        setError(err instanceof ApiError ? err.message : 'Failed to load audit history');
      })
      .finally(() => setLoading(false));
  }, []);

  useEffect(() => {
    loadData();
  }, [loadData]);

  // Unique entity types present in the audit log
  const entityTypeOptions = useMemo(() => {
    const set = new Set<string>();
    for (const a of auditLogs) {
      if (a.entity_type) set.add(a.entity_type);
    }
    return [
      { label: 'All Entities', value: 'all' },
      ...Array.from(set).map((e) => ({ label: e, value: e })),
    ];
  }, [auditLogs]);

  // Filtered Audit Logs
  const filteredAudit = useMemo(() => {
    return auditLogs.filter((a) => {
      if (actionFilter !== 'all' && a.action.toUpperCase() !== actionFilter) return false;
      if (entityFilter !== 'all' && a.entity_type !== entityFilter) return false;

      if (dateFrom) {
        const itemDate = new Date(a.created_at);
        const from = new Date(dateFrom);
        if (itemDate < from) return false;
      }
      if (dateTo) {
        const itemDate = new Date(a.created_at);
        const to = new Date(dateTo);
        to.setHours(23, 59, 59, 999);
        if (itemDate > to) return false;
      }

      if (!search) return true;
      const q = search.toLowerCase();
      return (
        (a.user_email && a.user_email.toLowerCase().includes(q)) ||
        a.action.toLowerCase().includes(q) ||
        a.entity_type.toLowerCase().includes(q) ||
        (a.entity_id && a.entity_id.toLowerCase().includes(q)) ||
        (a.ip_address && a.ip_address.toLowerCase().includes(q))
      );
    });
  }, [auditLogs, actionFilter, entityFilter, dateFrom, dateTo, search]);

  // Filtered Login History
  const filteredLogins = useMemo(() => {
    return loginLogs.filter((l) => {
      if (!search) return true;
      const q = search.toLowerCase();
      return (
        (l.user_email && l.user_email.toLowerCase().includes(q)) ||
        (l.ip_address && l.ip_address.toLowerCase().includes(q)) ||
        (l.user_agent && l.user_agent.toLowerCase().includes(q))
      );
    });
  }, [loginLogs, search]);

  // Filtered Integration Events
  const filteredIntegrations = useMemo(() => {
    return integrationLogs.filter((i) => {
      if (!search) return true;
      const q = search.toLowerCase();
      return (
        i.integration.toLowerCase().includes(q) ||
        i.event_type.toLowerCase().includes(q) ||
        (i.error_message && i.error_message.toLowerCase().includes(q)) ||
        (i.entity_type && i.entity_type.toLowerCase().includes(q))
      );
    });
  }, [integrationLogs, search]);

  // Action badge variant
  function getActionBadge(action: string) {
    const act = action.toUpperCase();
    if (act.includes('CREATE') || act.includes('INSERT')) {
      return <Badge tone="success">{action}</Badge>;
    }
    if (act.includes('DELETE') || act.includes('REMOVE')) {
      return <Badge tone="danger">{action}</Badge>;
    }
    return <Badge tone="warning">{action}</Badge>;
  }

  // Audit columns
  const auditColumns: Column<AuditLog>[] = [
    {
      key: 'created_at',
      header: 'Timestamp',
      sortable: true,
      accessor: (a) => a.created_at,
      render: (a) => (
        <span className="font-mono text-xs text-slate-500">
          {formatDateTime(a.created_at)}
        </span>
      ),
    },
    {
      key: 'user',
      header: 'Actor',
      render: (a) => (
        <div>
          <span className="font-semibold text-brand-950">
            {a.user_name || a.user_email || 'System Process'}
          </span>
          {a.user_name && a.user_email && (
            <p className="text-[11px] text-slate-500">{a.user_email}</p>
          )}
          {a.ip_address && (
            <p className="font-mono text-[11px] text-slate-400">IP: {a.ip_address}</p>
          )}
        </div>
      ),
    },
    {
      key: 'action',
      header: 'Action',
      render: (a) => getActionBadge(a.action),
    },
    {
      key: 'entity',
      header: 'Target Entity',
      render: (a) => {
        const entityLabel = a.readable_entity_type || a.entity_type.replace(/_/g, ' ');
        const docOrId = a.document_number || (a.entity_id ? a.entity_id.slice(0, 13) + '…' : '—');
        return (
          <div>
            <span className="font-semibold text-brand-900">{entityLabel}</span>
            <p className="font-mono text-[11px] text-slate-500">
              {a.document_number ? docOrId : `ID: ${docOrId}`}
            </p>
          </div>
        );
      },
    },

    {
      key: 'summary',
      header: 'Change Summary',
      render: (a) => {
        const hasOld = a.old_values && Object.keys(a.old_values).length > 0;
        const hasNew = a.new_values && Object.keys(a.new_values).length > 0;
        if (!hasOld && !hasNew) return <span className="text-xs text-slate-400">—</span>;

        const count = Math.max(
          Object.keys(a.old_values || {}).length,
          Object.keys(a.new_values || {}).length,
        );
        return (
          <span className="text-xs text-slate-600">
            {count} {count === 1 ? 'field modified' : 'fields modified'}
          </span>
        );
      },
    },
    {
      key: 'actions',
      header: 'Details',
      align: 'right',
      render: (a) => (
        <Button
          variant="secondary"
          size="xs"
          icon={Eye}
          onClick={() => setSelectedEntry(a)}
        >
          View Diff
        </Button>
      ),
    },
  ];

  // Login columns
  const loginColumns: Column<LoginHistory>[] = [
    {
      key: 'created_at',
      header: 'Timestamp',
      sortable: true,
      accessor: (l) => l.created_at,
      render: (l) => (
        <span className="font-mono text-xs text-slate-500">
          {formatDateTime(l.created_at)}
        </span>
      ),
    },
    {
      key: 'user',
      header: 'User Email',
      render: (l) => (
        <span className="font-semibold text-brand-950">
          {l.user_email || 'Unknown User'}
        </span>
      ),
    },
    {
      key: 'status',
      header: 'Authentication Result',
      render: (l) =>
        l.success ? (
          <span className="inline-flex items-center gap-1.5 rounded-full bg-emerald-50 px-2.5 py-0.5 text-xs font-semibold text-emerald-700">
            <ShieldCheck size={13} /> Success
          </span>
        ) : (
          <span className="inline-flex items-center gap-1.5 rounded-full bg-rose-50 px-2.5 py-0.5 text-xs font-semibold text-rose-700">
            <ShieldAlert size={13} /> Failed Login
          </span>
        ),
    },
    {
      key: 'ip_address',
      header: 'IP Address',
      render: (l) => (
        <span className="font-mono text-xs text-slate-600">{l.ip_address || '—'}</span>
      ),
    },
    {
      key: 'user_agent',
      header: 'Client / User Agent',
      render: (l) => (
        <span
          className="block max-w-xs truncate text-xs text-slate-500"
          title={l.user_agent || ''}
        >
          {l.user_agent || '—'}
        </span>
      ),
    },
  ];

  // Integration Event Columns
  const integrationColumns: Column<IntegrationEvent>[] = [
    {
      key: 'occurred_at',
      header: 'Occurred At',
      sortable: true,
      accessor: (i) => i.occurred_at,
      render: (i) => (
        <span className="font-mono text-xs text-slate-600">{formatDateTime(i.occurred_at)}</span>
      ),
    },
    {
      key: 'integration',
      header: 'Integration',
      render: (i) => (
        <Badge tone={i.integration === 'tracker' ? 'info' : i.integration === 'oracle' ? 'brand' : 'warning'}>
          {i.integration.toUpperCase()}
        </Badge>
      ),
    },
    {
      key: 'direction',
      header: 'Direction',
      render: (i) => (
        <Badge tone="neutral">
          {i.direction.toUpperCase()}
        </Badge>
      ),
    },
    {
      key: 'event_type',
      header: 'Event Type',
      render: (i) => (
        <span className="font-mono text-xs font-semibold text-slate-900">{i.event_type}</span>
      ),
    },
    {
      key: 'entity',
      header: 'Related Entity',
      render: (i) => (
        <span className="text-xs text-slate-600">
          {i.entity_type ? `${i.entity_type}: ${i.entity_id ? String(i.entity_id).slice(0, 8) + '...' : '—'}` : '—'}
        </span>
      ),
    },
    {
      key: 'status',
      header: 'Status',
      render: (i) => (
        <Badge tone={i.status === 'success' ? 'success' : 'danger'}>
          {i.status.toUpperCase()}
        </Badge>
      ),
    },
    {
      key: 'error_message',
      header: 'Error / Diagnostics',
      render: (i) => (
        <span className="text-xs text-rose-600 font-mono truncate max-w-xs block" title={i.error_message || ''}>
          {i.error_message || '—'}
        </span>
      ),
    },
  ];

  // Prepare diff rows for modal
  const diffRows = useMemo(() => {
    if (!selectedEntry) return [];
    const oldVals = selectedEntry.old_values || {};
    const newVals = selectedEntry.new_values || {};
    const allKeys = Array.from(new Set([...Object.keys(oldVals), ...Object.keys(newVals)]));

    return allKeys.map((key) => {
      const from = oldVals[key];
      const to = newVals[key];
      const changed = JSON.stringify(from) !== JSON.stringify(to);
      return { key, from, to, changed };
    });
  }, [selectedEntry]);

  return (
    <div>
      <PageHeader
        title="Audit Trail & Security Logs"
        description="Comprehensive audit logging of entity modifications and authentication attempts for regulatory compliance."
        breadcrumbs={[{ label: 'Administration' }, { label: 'Audit Trail' }]}
      />

      {error && <Card className="mb-4 p-4 text-sm text-rose-700">{error}</Card>}

      <Tabs
        className="mb-5"
        value={tab}
        onChange={(v) => setTab(v as 'audit' | 'login' | 'integration')}
        tabs={[
          { id: 'audit', label: 'Activity & Changes', count: auditLogs.length },
          { id: 'login', label: 'Login History', count: loginLogs.length },
          { id: 'integration', label: 'Integration Events', count: integrationLogs.length },
        ]}
      />

      {tab === 'audit' && (
        <>
          <Toolbar className="flex-wrap gap-3">
            <SearchInput
              value={search}
              onChange={setSearch}
              placeholder="Search user, action, entity..."
              className="sm:max-w-xs"
            />

            <div className="flex items-center gap-2">
              <Select
                value={actionFilter}
                onChange={(e) => setActionFilter(e.target.value)}
                options={ACTION_OPTIONS}
                className="w-36 text-xs"
              />

              <Select
                value={entityFilter}
                onChange={(e) => setEntityFilter(e.target.value)}
                options={entityTypeOptions}
                className="w-36 text-xs"
              />
            </div>

            <div className="flex items-center gap-2 text-xs">
              <span className="text-slate-400">From:</span>
              <input
                type="date"
                value={dateFrom}
                onChange={(e) => setDateFrom(e.target.value)}
                className="rounded-md border border-slate-200 px-2 py-1 text-xs text-slate-700 focus:outline-none focus:ring-1 focus:ring-brand-500"
              />
              <span className="text-slate-400">To:</span>
              <input
                type="date"
                value={dateTo}
                onChange={(e) => setDateTo(e.target.value)}
                className="rounded-md border border-slate-200 px-2 py-1 text-xs text-slate-700 focus:outline-none focus:ring-1 focus:ring-brand-500"
              />
              {(dateFrom || dateTo) && (
                <button
                  type="button"
                  onClick={() => {
                    setDateFrom('');
                    setDateTo('');
                  }}
                  className="text-xs text-brand-600 hover:underline"
                >
                  Clear dates
                </button>
              )}
            </div>

            <span className="flex items-center gap-1.5 text-xs text-slate-400 sm:ml-auto">
              <History size={13} /> {filteredAudit.length} entries
            </span>
          </Toolbar>

          <Card>
            {loading ? (
              <div className="p-5">
                <TableSkeleton columns={6} />
              </div>
            ) : (
              <DataTable
                columns={auditColumns}
                data={filteredAudit}
                keyField={(a) => a.id}
                pageSize={10}
              />
            )}
          </Card>
        </>
      )}

      {tab === 'login' && (
        <>
          <Toolbar>
            <SearchInput
              value={search}
              onChange={setSearch}
              placeholder="Search user email, IP address..."
              className="sm:max-w-xs"
            />
            <span className="flex items-center gap-1.5 text-xs text-slate-400 sm:ml-auto">
              <LogIn size={13} /> {filteredLogins.length} login attempts recorded
            </span>
          </Toolbar>

          <Card>
            {loading ? (
              <div className="p-5">
                <TableSkeleton columns={5} />
              </div>
            ) : (
              <DataTable
                columns={loginColumns}
                data={filteredLogins}
                keyField={(l) => l.id}
                pageSize={10}
              />
            )}
          </Card>
        </>
      )}

      {tab === 'integration' && (
        <>
          <Toolbar>
            <SearchInput
              value={search}
              onChange={setSearch}
              placeholder="Search integration, event type, error..."
              className="sm:max-w-xs"
            />
            <span className="flex items-center gap-1.5 text-xs text-slate-400 sm:ml-auto">
              <History size={13} /> {filteredIntegrations.length} integration events recorded
            </span>
          </Toolbar>

          <Card>
            {loading ? (
              <div className="p-5">
                <TableSkeleton columns={7} />
              </div>
            ) : (
              <DataTable
                columns={integrationColumns}
                data={filteredIntegrations}
                keyField={(i) => i.id}
                pageSize={10}
                emptyTitle="No integration events recorded."
                emptyDescription="Outbound and inbound telemetry, telematics batches, and ERP sync events will appear here."
              />
            )}
          </Card>
        </>
      )}

      {/* Diff Viewer Modal */}
      <Modal
        open={!!selectedEntry}
        onClose={() => setSelectedEntry(null)}
        title="Audit Log Change Diff"
        subtitle={`Action: ${selectedEntry?.action} on ${selectedEntry?.entity_type} (${selectedEntry?.entity_id})`}
      >
        {selectedEntry && (
          <div className="space-y-4">
            <div className="grid grid-cols-2 gap-3 rounded-lg border border-slate-200 bg-slate-50/70 p-3 text-xs">
              <div>
                <span className="text-slate-400">Actor:</span>{' '}
                <span className="font-semibold text-brand-950">
                  {selectedEntry.user_email || 'System'}
                </span>
              </div>
              <div>
                <span className="text-slate-400">IP Address:</span>{' '}
                <span className="font-mono text-slate-700">
                  {selectedEntry.ip_address || '—'}
                </span>
              </div>
              <div>
                <span className="text-slate-400">Timestamp:</span>{' '}
                <span className="font-mono text-slate-700">
                  {formatDateTime(selectedEntry.created_at)}
                </span>
              </div>
              <div>
                <span className="text-slate-400">Action:</span>{' '}
                {getActionBadge(selectedEntry.action)}
              </div>
            </div>

            <div>
              <h4 className="text-xs font-semibold uppercase tracking-wider text-slate-500">
                Detailed Field Comparison
              </h4>

              {diffRows.length === 0 ? (
                <p className="mt-2 rounded-lg border border-slate-200 p-6 text-center text-xs text-slate-400">
                  No field changes recorded for this action.
                </p>
              ) : (
                <div className="mt-2 max-h-96 overflow-auto rounded-lg border border-slate-200">
                  <table className="w-full text-left text-xs">
                    <thead>
                      <tr className="border-b border-slate-200 bg-slate-50">
                        <th className="px-3 py-2 font-semibold text-slate-600">Field</th>
                        <th className="px-3 py-2 font-semibold text-slate-600">Previous Value</th>
                        <th className="w-8 px-1 py-2 text-center text-slate-400"></th>
                        <th className="px-3 py-2 font-semibold text-slate-600">New Value</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100">
                      {diffRows.map((row) => {
                        const resolveName = (field: string, val: any) => {
                          if (val === null || val === undefined) return null;
                          const strVal = String(val).trim();
                          if (!strVal || strVal === 'null') return null;
                          const lowerField = field.toLowerCase();
                          if (lowerField.includes('role')) {
                            const r = roles.find((role) => role.id === strVal || role.code === strVal);
                            if (r) return r.name;
                          }
                          if (lowerField.includes('department') || lowerField.includes('dept')) {
                            const d = departments.find((dept) => dept.id === strVal || dept.code === strVal);
                            if (d) return d.name;
                          }
                          if (lowerField.includes('user')) {
                            const u = users.find((usr) => usr.id === strVal || usr.email === strVal);
                            if (u) return u.full_name;
                          }
                          return null;
                        };

                        const fromName = resolveName(row.key, row.from);
                        const toName = resolveName(row.key, row.to);

                        return (
                          <tr
                            key={row.key}
                            className={row.changed ? 'bg-amber-50/30' : 'bg-white'}
                          >
                            <td className="px-3 py-2.5 font-mono font-medium text-slate-800">
                              {row.key}
                            </td>
                            <td className="px-3 py-2.5 font-mono text-slate-500">
                              {row.from !== undefined ? (
                                <span className="line-through decoration-slate-300">
                                  {fromName ? (
                                    <>
                                      <span className="font-sans font-semibold text-slate-700">{fromName}</span>{' '}
                                      <span className="text-[10px] text-slate-400">({String(row.from)})</span>
                                    </>
                                  ) : typeof row.from === 'object' ? (
                                    JSON.stringify(row.from)
                                  ) : (
                                    String(row.from)
                                  )}
                                </span>
                              ) : (
                                <span className="italic text-slate-400">null</span>
                              )}
                            </td>
                            <td className="px-1 py-2.5 text-center text-slate-400">
                              <ArrowRight size={12} />
                            </td>
                            <td className="px-3 py-2.5 font-mono font-medium text-emerald-700">
                              {row.to !== undefined ? (
                                toName ? (
                                  <>
                                    <span className="font-sans font-semibold text-emerald-900">{toName}</span>{' '}
                                    <span className="text-[10px] text-emerald-600">({String(row.to)})</span>
                                  </>
                                ) : typeof row.to === 'object' ? (
                                  JSON.stringify(row.to)
                                ) : (
                                  String(row.to)
                                )
                              ) : (
                                <span className="italic text-slate-400">null</span>
                              )}
                            </td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>
              )}
            </div>

            <div className="flex justify-end border-t border-slate-100 pt-3">
              <Button variant="secondary" onClick={() => setSelectedEntry(null)}>
                Close
              </Button>
            </div>
          </div>
        )}
      </Modal>
    </div>
  );
}
