import { useEffect, useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  CheckCircle2,
  XCircle,
  RotateCcw,
  Clock,
  FileText,
  AlertCircle,
  ExternalLink,
  History,
  ShieldAlert,
} from 'lucide-react';
import { PageHeader } from '@/components/layout/PageHeader';
import { Toolbar } from '@/components/ui/Toolbar';
import { SearchInput } from '@/components/ui/SearchInput';
import { Field, Select, Textarea } from '@/components/ui/Field';
import { Button } from '@/components/ui/Button';
import { Card } from '@/components/ui/Card';
import { StatusBadge } from '@/components/ui/Badge';
import { DataTable, type Column } from '@/components/ui/DataTable';
import { Modal } from '@/components/ui/Modal';
import { useAuth } from '@/lib/auth';
import { useAutoRefresh } from '@/lib/useAutoRefresh';
import {
  opsApi,
  extractResults,
  extractCount,
  type ApprovalRequest,
  type ApprovalStep,
} from '@/lib/opsApi';
import { formatCurrency, formatDateTime } from '@/lib/utils';

type TabMode = 'pending_my_action' | 'my_requests' | 'all';

const DOC_TYPES = [
  { label: 'All Document Types', value: '' },
  { label: 'RRR', value: 'rrr' },
  { label: 'Job', value: 'job' },
  { label: 'Dispatch', value: 'dispatch' },
  { label: 'Invoice', value: 'invoice' },
  { label: 'Expense', value: 'expense' },
  { label: 'Fuel Log', value: 'fuel_log' },
];

const STATUS_OPTIONS = [
  { label: 'All Statuses', value: '' },
  { label: 'Pending', value: 'pending' },
  { label: 'Approved', value: 'approved' },
  { label: 'Rejected', value: 'rejected' },
];

export function ApprovalsPage() {
  const { user, can } = useAuth();

  const [activeTab, setActiveTab] = useState<TabMode>('pending_my_action');
  const [requests, setRequests] = useState<ApprovalRequest[]>([]);
  const [totalCount, setTotalCount] = useState(0);
  const [page, setPage] = useState(1);
  const pageSize = 15;
  const [search, setSearch] = useState('');
  const [docType, setDocType] = useState('');
  const [statusFilter, setStatusFilter] = useState('');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  // Action modal state
  const [actionModalOpen, setActionModalOpen] = useState(false);
  const [selectedReq, setSelectedReq] = useState<ApprovalRequest | null>(null);
  const [pendingAction, setPendingAction] = useState<'approved' | 'rejected' | 'returned'>('approved');
  const [isSelfOverride, setIsSelfOverride] = useState(false);
  const [actionComment, setActionComment] = useState('');
  const [submittingAction, setSubmittingAction] = useState(false);
  const [actionError, setActionError] = useState<string | null>(null);
  const [actionSuccess, setActionSuccess] = useState<string | null>(null);

  // Steps history modal state
  const [stepsModalOpen, setStepsModalOpen] = useState(false);
  const [historyReq, setHistoryReq] = useState<ApprovalRequest | null>(null);

  function loadRequests(signal?: AbortSignal) {
    setLoading(true);

    const params: {
      page: number;
      page_size: number;
      status?: string;
      document_type?: string;
      requested_by?: string;
    } = {
      page,
      page_size: pageSize,
      document_type: docType || undefined,
    };

    if (activeTab === 'pending_my_action') {
      params.status = 'pending';
    } else if (activeTab === 'my_requests') {
      if (user?.id) {
        params.requested_by = user.id;
      }
      if (statusFilter) {
        params.status = statusFilter;
      }
    } else {
      if (statusFilter) {
        params.status = statusFilter;
      }
    }

    opsApi.approvalRequests
      .list(params, signal)
      .then((res) => {
        setRequests(extractResults(res));
        setTotalCount(extractCount(res));
        setError(null);
      })
      .catch((err) => {
        if (err.name === 'AbortError') return;
        setError(err.message || 'Failed to load approval requests');
      })
      .finally(() => setLoading(false));
  }

  useEffect(() => {
    const ctrl = new AbortController();
    loadRequests(ctrl.signal);
    return () => ctrl.abort();
  }, [page, activeTab, docType, statusFilter, user?.id]);

  // Auto-refresh: 45s interval, pause if modal is open, trigger on window focus
  useAutoRefresh({
    onRefresh: () => loadRequests(),
    intervalMs: 45000,
    isPaused: actionModalOpen || stepsModalOpen,
  });

  const isSuperAdmin = user?.role === 'super_admin' || user?.roles?.includes('super_admin');
  const hasSelfOverridePerm = Boolean((can && can('approvals:self_override')) || isSuperAdmin);

  function canUserAct(req: ApprovalRequest): boolean {
    if (!user || req.status !== 'pending') return false;
    // Maker-checker applies to everyone: requester cannot approve own request without self-override
    if (req.requested_by === user.id) return false;
    if (isSuperAdmin) return true;
    return Boolean(req.can_act);
  }

  function canUserSelfOverride(req: ApprovalRequest): boolean {
    if (!user || req.status !== 'pending') return false;
    return Boolean(hasSelfOverridePerm && req.requested_by === user.id);
  }

  const filteredRequests = useMemo(() => {
    let list = requests;
    if (activeTab === 'pending_my_action') {
      list = list.filter((r) => canUserAct(r) || canUserSelfOverride(r));
    }
    if (!search.trim()) return list;
    const q = search.toLowerCase();
    return list.filter(
      (r) =>
        r.document_type?.toLowerCase().includes(q) ||
        r.document_number?.toLowerCase().includes(q) ||
        (r as any).requested_by_name?.toLowerCase().includes(q) ||
        r.status?.toLowerCase().includes(q)
    );
  }, [requests, search, activeTab, user?.id, isSuperAdmin, hasSelfOverridePerm]);

  function handleOpenAction(
    req: ApprovalRequest,
    action: 'approved' | 'rejected' | 'returned',
    isOverride = false,
  ) {
    setSelectedReq(req);
    setPendingAction(action);
    setIsSelfOverride(isOverride);
    setActionComment('');
    setActionError(null);
    setActionSuccess(null);
    setActionModalOpen(true);
  }

  async function handleConfirmAction() {
    if (!selectedReq) return;

    if (isSelfOverride && !actionComment.trim()) {
      setActionError('Self-approval override requires a mandatory override reason (#17).');
      return;
    }

    if ((pendingAction === 'rejected' || pendingAction === 'returned') && !actionComment.trim()) {
      setActionError(`A comment is required when ${pendingAction === 'rejected' ? 'rejecting' : 'returning'} a request.`);
      return;
    }

    setSubmittingAction(true);
    setActionError(null);

    try {
      await opsApi.approvalRequests.act(selectedReq.id, {
        action: pendingAction,
        comment: actionComment.trim() || undefined,
        self_override: isSelfOverride,
      });

      setActionSuccess(`Request successfully ${isSelfOverride ? 'self-approved' : pendingAction}.`);
      setTimeout(() => {
        setActionModalOpen(false);
        loadRequests();
      }, 700);
    } catch (err: any) {
      const msg = err.details?.detail || err.message || 'Failed to apply approval action.';
      setActionError(msg);
    } finally {
      setSubmittingAction(false);
    }
  }

  function handleViewSteps(req: ApprovalRequest) {
    setHistoryReq(req);
    setStepsModalOpen(true);
  }

  function getDocLink(req: ApprovalRequest) {
    const docType = (req.document_type || '').toLowerCase().trim();
    if (docType === 'rrr') return `/app/rrr/${req.document_id}`;
    if (docType === 'job') return `/app/jobs`;
    if (docType === 'dispatch') return `/app/dispatch`;
    if (docType === 'trip') return `/app/trips/${req.document_id}`;
    if (
      docType === 'job_card' ||
      docType === 'maintenance' ||
      docType === 'maintenance_job_card' ||
      docType === 'work_order'
    )
      return `/app/maintenance`;
    if (
      docType === 'expense' ||
      docType === 'expenses' ||
      docType === 'advance' ||
      docType === 'driver_advance'
    )
      return `/app/finance/expenses`;
    if (docType === 'fuel' || docType === 'fuel_log') return `/app/finance/fuel`;
    if (docType === 'invoice') return `/app/finance/invoices/${req.document_id}`;
    if (docType === 'requisition' || docType === 'purchase')
      return `/app/maintenance/parts`;
    return null;
  }

  const columns: Column<ApprovalRequest>[] = [
    {
      key: 'document',
      header: 'Document',
      render: (r) => {
        const link = getDocLink(r);
        const docLabel = r.document_number || `${r.document_type.toUpperCase()} Document`;
        return (
          <div className="flex flex-col gap-0.5">
            <div className="flex items-center gap-1.5">
              <span className="inline-flex items-center rounded bg-slate-100 px-2 py-0.5 font-mono text-[11px] font-bold uppercase tracking-wider text-slate-700">
                {r.document_type}
              </span>
              {link ? (
                <Link
                  to={link}
                  className="flex items-center gap-1 text-xs font-semibold text-brand-600 hover:text-brand-700 hover:underline"
                >
                  <span className="font-mono text-slate-800">
                    {docLabel}
                  </span>
                  <ExternalLink size={12} />
                </Link>
              ) : (
                <span className="font-mono text-xs text-slate-600">
                  {docLabel}
                </span>
              )}
            </div>
          </div>
        );
      },
    },
    {
      key: 'amount',
      header: 'Amount',
      align: 'right',
      render: (r) => {
        if (r.document_type?.toLowerCase() === 'rrr') {
          return <span className="text-slate-400 text-xs">—</span>;
        }
        return (
          <span className="font-mono text-[13px] font-semibold text-brand-950">
            {formatCurrency(Number(r.amount || 0))}
          </span>
        );
      },
    },
    {
      key: 'level',
      header: 'Approval Level',
      render: (r) => (
        <div className="flex flex-col text-xs">
          <span className="font-medium text-slate-800">
            Level {r.current_level} of {r.required_levels}
          </span>
          <div className="mt-1 h-1.5 w-24 overflow-hidden rounded-full bg-slate-100">
            <div
              className="h-full bg-brand-600 transition-all"
              style={{
                width: `${Math.min(100, Math.round((r.current_level / (r.required_levels || 1)) * 100))}%`,
              }}
            />
          </div>
        </div>
      ),
    },
    {
      key: 'requested_by',
      header: 'Requested By',
      render: (r) => (
        <span className="text-xs font-medium text-slate-800">
          {r.requested_by_name || 'Requester'}
        </span>
      ),
    },
    {
      key: 'status',
      header: 'Status',
      render: (r) => {
        const tone = r.status === 'approved' ? 'success' : r.status === 'rejected' ? 'danger' : 'warning';
        return (
          <div className="flex flex-col gap-0.5">
            <StatusBadge status={r.status} tone={tone} />
            {r.status === 'pending' && (
              <div className="flex flex-col gap-0.5 mt-1">
                {r.awaiting_role_name && (
                  <span className="text-[11px] font-medium text-slate-600">
                    Awaiting: {r.awaiting_role_name}
                  </span>
                )}
                {r.no_other_approver && (
                  <span className="inline-flex items-center gap-1 rounded bg-amber-50 px-1.5 py-0.5 text-[10px] font-medium text-amber-800 border border-amber-200">
                    <AlertCircle size={11} className="shrink-0 text-amber-600" />
                    No other approver available – Super Admin can act
                  </span>
                )}
              </div>
            )}
            {(r.status === 'approved' || r.status === 'rejected') && r.last_action_by_name && (
              <span className="text-[11px] text-slate-500">
                {r.status === 'approved' ? 'Approved' : 'Rejected'} by {r.last_action_by_name}
                {r.last_action_at && ` • ${formatDateTime(r.last_action_at)}`}
              </span>
            )}
          </div>
        );
      },
    },
    {
      key: 'created_at',
      header: 'Submitted',
      render: (r) => (
        <span className="text-xs text-slate-500">{formatDateTime(r.created_at)}</span>
      ),
    },

    {
      key: 'actions',
      header: 'Actions',
      align: 'right',
      render: (r) => {
        const canAct = canUserAct(r);
        const canSelfOverride = canUserSelfOverride(r);

        return (
          <div className="flex items-center justify-end gap-1.5" onClick={(e) => e.stopPropagation()}>
            {canSelfOverride && (
              <Button
                size="sm"
                variant="primary"
                className="bg-amber-600 hover:bg-amber-700 text-white h-7 px-2.5 text-xs font-semibold shadow-xs"
                onClick={() => handleOpenAction(r, 'approved', true)}
              >
                <ShieldAlert size={13} className="mr-1" />
                Approve (Self-override)
              </Button>
            )}

            {canAct && (
              <>
                <Button
                  size="sm"
                  variant="primary"
                  className="bg-emerald-600 hover:bg-emerald-700 text-white h-7 px-2.5 text-xs font-medium"
                  onClick={() => handleOpenAction(r, 'approved', false)}
                >
                  <CheckCircle2 size={13} className="mr-1" />
                  Approve
                </Button>
                <Button
                  size="sm"
                  variant="secondary"
                  className="h-7 px-2 text-xs font-medium text-amber-700 bg-amber-50 hover:bg-amber-100 border-amber-200"
                  onClick={() => handleOpenAction(r, 'returned', false)}
                >
                  <RotateCcw size={13} className="mr-1" />
                  Return
                </Button>
                <Button
                  size="sm"
                  variant="danger"
                  className="h-7 px-2 text-xs font-medium"
                  onClick={() => handleOpenAction(r, 'rejected', false)}
                >
                  <XCircle size={13} className="mr-1" />
                  Reject
                </Button>
              </>
            )}

            {r.steps && r.steps.length > 0 && (
              <Button
                size="sm"
                variant="ghost"
                className="h-7 w-7 p-0 text-slate-500 hover:text-slate-700"
                title="View Approval History"
                onClick={() => handleViewSteps(r)}
              >
                <History size={14} />
              </Button>
            )}
          </div>
        );
      },
    },
  ];

  return (
    <div className="p-6 space-y-6 max-w-7xl mx-auto">
      <PageHeader
        title="Approvals"
        description="Review, approve, return, or reject operational and financial requests across governance levels."
        breadcrumbs={[
          { label: 'Operations', to: '/app/rrr' },
          { label: 'Approvals' },
        ]}
      />

      {/* Tabs */}
      <div className="flex items-center gap-2 border-b border-slate-200">
        <button
          onClick={() => {
            setActiveTab('pending_my_action');
            setPage(1);
          }}
          className={`px-4 py-2.5 text-xs font-semibold transition-colors border-b-2 flex items-center gap-1.5 ${
            activeTab === 'pending_my_action'
              ? 'border-brand-600 text-brand-600'
              : 'border-transparent text-slate-500 hover:text-slate-800'
          }`}
        >
          <Clock size={14} />
          Pending My Action
        </button>
        <button
          onClick={() => {
            setActiveTab('my_requests');
            setPage(1);
          }}
          className={`px-4 py-2.5 text-xs font-semibold transition-colors border-b-2 flex items-center gap-1.5 ${
            activeTab === 'my_requests'
              ? 'border-brand-600 text-brand-600'
              : 'border-transparent text-slate-500 hover:text-slate-800'
          }`}
        >
          <FileText size={14} />
          My Submitted Requests
        </button>
        <button
          onClick={() => {
            setActiveTab('all');
            setPage(1);
          }}
          className={`px-4 py-2.5 text-xs font-semibold transition-colors border-b-2 flex items-center gap-1.5 ${
            activeTab === 'all'
              ? 'border-brand-600 text-brand-600'
              : 'border-transparent text-slate-500 hover:text-slate-800'
          }`}
        >
          All Requests
        </button>
      </div>

      <Toolbar>
        <div className="flex flex-1 items-center gap-3">
          <SearchInput
            placeholder="Search approvals by ID, type, requester..."
            value={search}
            onChange={setSearch}
            className="w-72"
          />
          <div className="w-48">
            <Select
              options={DOC_TYPES}
              value={docType}
              onChange={(e) => {
                setDocType(e.target.value);
                setPage(1);
              }}
            />
          </div>
          {activeTab !== 'pending_my_action' && (
            <div className="w-40">
              <Select
                options={STATUS_OPTIONS}
                value={statusFilter}
                onChange={(e) => {
                  setStatusFilter(e.target.value);
                  setPage(1);
                }}
              />
            </div>
          )}
        </div>
        <Button variant="secondary" onClick={() => loadRequests()} disabled={loading}>
          Refresh
        </Button>
      </Toolbar>

      {error && (
        <div className="rounded-xl border border-rose-200 bg-rose-50 p-4 text-xs text-rose-800 flex items-center gap-2">
          <AlertCircle size={16} className="shrink-0" />
          <span>{error}</span>
        </div>
      )}

      <Card>
        <DataTable
          columns={columns}
          data={filteredRequests}
          keyField={(r) => r.id}
          loading={loading}
          emptyTitle={
            activeTab === 'pending_my_action'
              ? 'No pending approval requests requiring your action.'
              : 'No approval requests found.'
          }
        />
        {totalCount > pageSize && (
          <div className="flex items-center justify-between border-t border-slate-100 px-4 py-3 text-xs text-slate-500">
            <span>
              Showing {filteredRequests.length} of {totalCount} requests
            </span>
            <div className="flex gap-1">
              <Button
                variant="secondary"
                size="sm"
                disabled={page <= 1}
                onClick={() => setPage((p) => Math.max(1, p - 1))}
              >
                Previous
              </Button>
              <Button
                variant="secondary"
                size="sm"
                disabled={page * pageSize >= totalCount}
                onClick={() => setPage((p) => p + 1)}
              >
                Next
              </Button>
            </div>
          </div>
        )}
      </Card>

      {/* Action Confirmation Modal */}
      <Modal
        open={actionModalOpen}
        onClose={() => setActionModalOpen(false)}
        title={
          isSelfOverride
            ? 'Approve (Self-Approval Override)'
            : pendingAction === 'approved'
            ? 'Approve Request'
            : pendingAction === 'rejected'
            ? 'Reject Request'
            : 'Return Request'
        }
        subtitle={
          selectedReq
            ? `${selectedReq.document_type.toUpperCase()}${selectedReq.document_number ? ` • ${selectedReq.document_number}` : ''} • Level ${selectedReq.current_level} of ${selectedReq.required_levels}${selectedReq.document_type.toLowerCase() === 'rrr' ? '' : ` • ${formatCurrency(Number(selectedReq.amount || 0))}`}`
            : undefined
        }

        footer={
          <div className="flex justify-end gap-2">
            <Button
              variant="secondary"
              onClick={() => setActionModalOpen(false)}
              disabled={submittingAction}
            >
              Cancel
            </Button>
            <Button
              variant={
                isSelfOverride
                  ? 'primary'
                  : pendingAction === 'approved'
                  ? 'primary'
                  : pendingAction === 'rejected'
                  ? 'danger'
                  : 'secondary'
              }
              className={
                isSelfOverride
                  ? 'bg-amber-600 hover:bg-amber-700 text-white'
                  : pendingAction === 'approved'
                  ? 'bg-emerald-600 hover:bg-emerald-700 text-white'
                  : pendingAction === 'returned'
                  ? 'bg-amber-600 hover:bg-amber-700 text-white'
                  : ''
              }
              onClick={handleConfirmAction}
              disabled={submittingAction}
            >
              {submittingAction
                ? 'Submitting...'
                : isSelfOverride
                ? 'Confirm Self-Override'
                : pendingAction === 'approved'
                ? 'Confirm Approval'
                : pendingAction === 'rejected'
                ? 'Confirm Rejection'
                : 'Confirm Return'}
            </Button>
          </div>
        }
      >
        <div className="space-y-4 py-2">
          {actionError && (
            <div className="rounded-lg border border-rose-200 bg-rose-50 p-3 text-xs text-rose-800 flex items-start gap-2">
              <AlertCircle size={15} className="shrink-0 mt-0.5" />
              <div>
                <p className="font-semibold">Unable to process action</p>
                <p className="mt-0.5">{actionError}</p>
              </div>
            </div>
          )}

          {actionSuccess && (
            <div className="rounded-lg border border-emerald-200 bg-emerald-50 p-3 text-xs text-emerald-800 flex items-center gap-2">
              <CheckCircle2 size={15} className="shrink-0" />
              <span>{actionSuccess}</span>
            </div>
          )}

          {isSelfOverride && (
            <div className="rounded-lg border border-amber-200 bg-amber-50 p-3 text-xs text-amber-900 flex items-start gap-2">
              <ShieldAlert size={16} className="shrink-0 text-amber-600 mt-0.5" />
              <div>
                <p className="font-semibold">Maker-Checker Self-Approval Override</p>
                <p className="mt-0.5">
                  You submitted this document. Approving it will execute a self-approval override. A mandatory reason is required and will be permanently recorded in the audit trail.
                </p>
              </div>
            </div>
          )}

          {selectedReq?.status === 'pending' && !isSelfOverride && (
            <div className="rounded-lg border border-slate-200 bg-slate-50 p-2.5 text-xs text-slate-700 flex flex-col gap-1">
              {selectedReq.awaiting_role_name && (
                <div className="font-medium text-slate-800">
                  Awaiting: {selectedReq.awaiting_role_name}
                </div>
              )}
              {selectedReq.no_other_approver && (
                <div className="text-amber-800 font-medium flex items-center gap-1">
                  <AlertCircle size={13} className="shrink-0 text-amber-600" />
                  No other approver available – Super Admin can act
                </div>
              )}
            </div>
          )}

          <p className="text-xs text-slate-600">
            {isSelfOverride
              ? 'Self-override will advance or complete the approval workflow on your own submission.'
              : pendingAction === 'approved'
              ? 'Are you sure you want to approve this request? If additional approval levels are required, the request will advance to the next level.'
              : pendingAction === 'rejected'
              ? 'Are you sure you want to reject this request? This will terminate the workflow and reject the underlying document.'
              : 'Return this request to the requester for review or amendments.'}
          </p>

          <Field
            label={
              isSelfOverride
                ? 'Mandatory Override Reason (Required)'
                : pendingAction === 'approved'
                ? 'Comment (Optional)'
                : 'Reason / Comment (Required)'
            }
            required={isSelfOverride || pendingAction !== 'approved'}
          >
            <Textarea
              placeholder={
                isSelfOverride
                  ? 'Explain why this document is being self-approved (mandatory)...'
                  : pendingAction === 'approved'
                  ? 'Add an optional approval note...'
                  : 'Explain the reason for rejecting or returning this request...'
              }
              value={actionComment}
              onChange={(e) => setActionComment(e.target.value)}
              rows={3}
            />
          </Field>
        </div>
      </Modal>

      {/* History Steps Modal */}
      <Modal
        open={stepsModalOpen}
        onClose={() => setStepsModalOpen(false)}
        title="Approval Workflow History"
        subtitle={
          historyReq
            ? `${historyReq.document_type.toUpperCase()}${historyReq.document_number ? ` • ${historyReq.document_number}` : ''}`
            : undefined
        }
        footer={
          <div className="flex justify-end">
            <Button variant="secondary" onClick={() => setStepsModalOpen(false)}>
              Close
            </Button>
          </div>
        }
      >
        <div className="space-y-4 py-2">
          {historyReq?.steps && historyReq.steps.length > 0 ? (
            <div className="divide-y divide-slate-100 rounded-lg border border-slate-200">
              {historyReq.steps.map((step: ApprovalStep, idx: number) => (
                <div key={step.id || idx} className="p-3.5 space-y-1 text-xs">
                  <div className="flex items-center justify-between">
                    <span className="font-semibold text-slate-900">
                      Level {step.level}: {step.action.toUpperCase()}
                    </span>
                    <span className="text-[11px] text-slate-400">
                      {formatDateTime(step.acted_at)}
                    </span>
                  </div>
                  <div className="text-slate-600">
                    Acted by: <span className="font-semibold text-slate-800">{(step as any).acted_by_name || 'Approver'}</span>
                  </div>
                  {step.comment && (
                    <div className="rounded bg-slate-50 p-2 text-slate-700 italic border border-slate-100">
                      "{step.comment}"
                    </div>
                  )}
                </div>
              ))}
            </div>
          ) : (
            <p className="text-xs text-slate-500 text-center py-4">No approval steps recorded yet.</p>
          )}
        </div>
      </Modal>
    </div>
  );
}
