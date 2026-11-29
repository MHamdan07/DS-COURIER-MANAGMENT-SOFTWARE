import { useCallback, useEffect, useState } from 'react';
import { useNavigate, useParams, Link } from 'react-router-dom';
import {
  Plus, Trash2, Send, XCircle, Clock, ArrowRight, Edit2, ShieldAlert
} from 'lucide-react';
import { PageHeader } from '@/components/layout/PageHeader';
import { Card, CardHeader, CardBody } from '@/components/ui/Card';
import { Button } from '@/components/ui/Button';
import { StatusBadge, PriorityBadge } from '@/components/ui/Badge';
import { Tabs } from '@/components/ui/Tabs';
import { DataTable, type Column } from '@/components/ui/DataTable';
import { Modal } from '@/components/ui/Modal';
import { Field, Input, Select, Textarea } from '@/components/ui/Field';
import { useToast } from '@/components/ui/Toast';
import { useAuth } from '@/lib/auth';
import { EmptyState } from '@/components/ui/EmptyState';
import { formatDate, formatDateTime, formatCurrency } from '@/lib/utils';
import { getErrorMessage, isPermissionError } from '@/lib/errorUtils';
import {
  opsApi,
  extractResults,
  type RRR,
  type Job,
  type ApprovalRequest,
} from '@/lib/opsApi';
import { masterdataApi, type VehicleType, type Contract } from '@/lib/masterdataApi';

const RRR_STAGES = ['draft', 'submitted', 'approved', 'in_progress', 'completed'];

export function RrrDetail() {
  const { id = '' } = useParams();
  const navigate = useNavigate();
  const toast = useToast();
  const { can, user } = useAuth();

  const [activeTab, setActiveTab] = useState<'overview' | 'lines' | 'jobs'>('overview');
  const [rrr, setRrr] = useState<RRR | null>(null);
  const [contract, setContract] = useState<Contract | null>(null);
  const [jobs, setJobs] = useState<Job[]>([]);
  const [approvalReq, setApprovalReq] = useState<ApprovalRequest | null>(null);
  const [vehicleTypes, setVehicleTypes] = useState<VehicleType[]>([]);

  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [isForbidden, setIsForbidden] = useState(false);

  // Self-override modal state (#17)
  const [selfOverrideOpen, setSelfOverrideOpen] = useState(false);
  const [overrideReason, setOverrideReason] = useState('');
  const [overrideSubmitting, setOverrideSubmitting] = useState(false);
  const [overrideError, setOverrideError] = useState<string | null>(null);

  // Add line modal
  const [showAddLine, setShowAddLine] = useState(false);
  const [newLineVt, setNewLineVt] = useState('');
  const [newLineQty, setNewLineQty] = useState(1);
  const [newLineDriver, setNewLineDriver] = useState(true);
  const [addLineDirty, setAddLineDirty] = useState(false);
  const [addLineError, setAddLineError] = useState<string | null>(null);

  const load = useCallback(
    async (signal?: AbortSignal) => {
      try {
        setLoading(true);
        setIsForbidden(false);
        const rrrData = await opsApi.rrrs.get(id, signal);
        setRrr(rrrData);

        const [jobsRes, apprRes, vtRes] = await Promise.all([
          opsApi.jobs.list({ rrr: id, page_size: 100 }, signal).catch(() => ({ count: 0, results: [] })),
          opsApi.approvalRequests.list({ document_type: 'rrr', page_size: 100 }, signal).catch(() => ({ count: 0, results: [] })),
          masterdataApi.vehicleTypes.list().catch(() => ({ count: 0, results: [] })),
        ]);

        // Filter jobs to only this RRR and 0 if draft
        const allJobs = extractResults(jobsRes);
        const rrrJobs =
          rrrData.status === 'draft'
            ? []
            : allJobs.filter((j) => j.rrr === id || (j as any).rrr_id === id);
        setJobs(rrrJobs);

        if (rrrData.contract) {
          try {
            const c = await masterdataApi.contracts.get(rrrData.contract);
            setContract(c);
          } catch {
            setContract(null);
          }
        } else {
          setContract(null);
        }

        // Find approval request for this RRR
        const apprs = extractResults(apprRes);
        const matched = apprs.find((a) => a.document_id === id);
        setApprovalReq(matched || null);

        const vts = extractResults(vtRes);
        setVehicleTypes(vts);
        if (vts.length > 0 && !newLineVt) {
          setNewLineVt(vts[0].id);
        }

        setError(null);
      } catch (err) {
        if ((err as Error)?.name === 'AbortError') return;
        if (isPermissionError(err)) {
          setIsForbidden(true);
          setError("You don't have access to this area");
        } else {
          setError(getErrorMessage(err, 'Failed to load requisition details.'));
        }
      } finally {
        setLoading(false);
      }
    },
    [id, newLineVt],
  );

  useEffect(() => {
    const ctrl = new AbortController();
    load(ctrl.signal);
    return () => ctrl.abort();
  }, [load]);

  async function handleAction(actionType: 'submit' | 'cancel') {
    if (!rrr) return;
    if (actionType === 'cancel' && !window.confirm('Are you sure you want to cancel this transport requisition?')) {
      return;
    }

    setBusy(true);
    try {
      if (actionType === 'submit') {
        const updated = await opsApi.rrrs.submit(rrr.id);
        setRrr(updated);
        toast({
          type: 'success',
          title: 'Requisition submitted',
          description: `RRR ${updated.rrr_no} is now ${updated.status}.`,
        });
      } else {
        const updated = await opsApi.rrrs.cancel(rrr.id);
        setRrr(updated);
        toast({
          type: 'success',
          title: 'Requisition cancelled',
          description: `RRR ${updated.rrr_no} has been cancelled.`,
        });
      }
      await load();
    } catch (err) {
      toast({
        type: 'error',
        title: `Could not ${actionType} requisition`,
        description: getErrorMessage(err),
      });
    } finally {
      setBusy(false);
    }
  }

  async function handleAddLine() {
    if (!rrr || !newLineVt) return;
    setBusy(true);
    setAddLineError(null);
    try {
      await opsApi.rrrs.addLine(rrr.id, {
        vehicle_type_id: newLineVt,
        quantity: newLineQty,
        driver_required: newLineDriver,
      });
      toast({
        type: 'success',
        title: 'Line added',
        description: 'New vehicle line added to requisition.',
      });
      setShowAddLine(false);
      setAddLineDirty(false);
      await load();
    } catch (err) {
      setAddLineError(getErrorMessage(err, 'Failed to add line item.'));
    } finally {
      setBusy(false);
    }
  }

  async function handleDeleteLine(lineId: string) {
    if (!rrr) return;
    if (rrr.lines.length <= 1) {
      toast({ type: 'error', title: 'Cannot remove line', description: 'At least one line item is required.' });
      return;
    }
    if (!window.confirm('Delete this line item?')) return;

    setBusy(true);
    try {
      await opsApi.rrrLines.delete(lineId);
      toast({ type: 'success', title: 'Line deleted' });
      await load();
    } catch (err) {
      toast({ type: 'error', title: 'Could not delete line', description: getErrorMessage(err) });
    } finally {
      setBusy(false);
    }
  }

  const isSuperAdmin = user?.role === 'super_admin' || user?.roles?.includes('super_admin');
  const canSelfOverride = Boolean(
    ((can && can('approvals:self_override')) || isSuperAdmin) &&
    approvalReq &&
    approvalReq.status === 'pending' &&
    approvalReq.requested_by === user?.id
  );

  async function handleConfirmSelfOverride() {
    if (!approvalReq) return;
    if (!overrideReason.trim()) {
      setOverrideError('Mandatory override reason is required (#17).');
      return;
    }
    setOverrideSubmitting(true);
    setOverrideError(null);
    try {
      await opsApi.approvalRequests.act(approvalReq.id, {
        action: 'approved',
        comment: overrideReason.trim(),
        self_override: true,
      });
      toast({
        type: 'success',
        title: 'RRR Approved (Self-override)',
        description: `RRR ${rrr?.rrr_no} approved via self-approval override.`,
      });
      setSelfOverrideOpen(false);
      setOverrideReason('');
      await load();
    } catch (err) {
      setOverrideError(getErrorMessage(err, 'Failed to process self-approval override.'));
    } finally {
      setOverrideSubmitting(false);
    }
  }

  if (loading) {
    return <div className="p-10 text-center text-sm text-slate-400">Loading transport requisition…</div>;
  }

  if (isForbidden) {
    return (
      <div className="max-w-6xl mx-auto pb-12 space-y-6">
        <PageHeader
          title="Transport Requisition"
          breadcrumbs={[{ label: 'Operations' }, { label: 'RRR', to: '/app/rrr' }, { label: 'Access Denied' }]}
        />
        <div className="p-10">
          <EmptyState
            title="You don't have access to this area"
            description="You do not have permission to view this transport requisition. Ask an administrator to grant the required permission."
          />
        </div>
      </div>
    );
  }

  if (error || !rrr) {
    return (
      <div>
        <PageHeader
          title="Transport Requisition"
          breadcrumbs={[{ label: 'Operations' }, { label: 'RRR', to: '/app/rrr' }, { label: 'Not Found' }]}
        />
        <Card className="p-6 text-center text-rose-700">
          {error || 'Requisition not found.'}
        </Card>
      </div>
    );
  }

  const isDraft = rrr.status === 'draft';
  const isCancelled = rrr.status === 'cancelled';
  const isCompleted = rrr.status === 'completed';
  const isSubmitted = rrr.status === 'submitted';

  const jobColumns: Column<Job>[] = [
    {
      key: 'job_no',
      header: 'Job #',
      render: (j) => (
        <span className="font-semibold text-brand-800">{j.job_no}</span>
      ),
    },
    {
      key: 'locations',
      header: 'Pickup → Delivery',
      render: (j) => (
        <div className="max-w-[200px]">
          <p className="truncate text-xs font-medium text-slate-800">{j.pickup_location_name}</p>
          <p className="truncate text-[11px] text-slate-400">→ {j.delivery_location_name}</p>
        </div>
      ),
    },
    {
      key: 'pickup_time',
      header: 'Scheduled Pickup',
      render: (j) => (
        <span className="text-xs text-slate-600">
          {j.scheduled_pickup_at ? formatDate(j.scheduled_pickup_at, 'short') : '—'}
        </span>
      ),
    },
    {
      key: 'charges',
      header: 'Total Charges',
      align: 'right',
      render: (j) => (
        <span className="text-xs font-semibold text-brand-900">
          {formatCurrency(Number(j.total_charges || 0))}
        </span>
      ),
    },
    {
      key: 'status',
      header: 'Status',
      render: (j) => <StatusBadge status={j.status} />,
    },
  ];

  return (
    <div className="max-w-6xl mx-auto pb-12">
      <PageHeader
        title={rrr.rrr_no}
        breadcrumbs={[
          { label: 'Operations' },
          { label: 'RRR', to: '/app/rrr' },
          { label: rrr.rrr_no },
        ]}
        description={`${rrr.customer_name} • ${rrr.pickup_location_name} → ${rrr.destination_location_name}`}
        actions={
          <div className="flex items-center gap-2">
            {isDraft && can('rrr:write') && (
              <>
                <Link to={`/app/rrr/${rrr.id}/edit`}>
                  <Button
                    variant="outline"
                    size="sm"
                    icon={Edit2}
                    disabled={busy}
                  >
                    Edit RRR
                  </Button>
                </Link>
                <Button
                  variant="outline"
                  size="sm"
                  icon={XCircle}
                  disabled={busy}
                  onClick={() => handleAction('cancel')}
                >
                  Cancel RRR
                </Button>
                <Button
                  variant="primary"
                  size="sm"
                  icon={Send}
                  disabled={busy}
                  onClick={() => handleAction('submit')}
                >
                  Submit RRR
                </Button>
              </>
            )}
            {!isDraft && !isCancelled && !isCompleted && can('rrr:write') && (
              <Button
                variant="outline"
                size="sm"
                icon={XCircle}
                disabled={busy}
                onClick={() => handleAction('cancel')}
              >
                Cancel RRR
              </Button>
            )}
          </div>
        }
      />

      {/* Pending Approval Banner */}
      {isSubmitted && approvalReq && (
        <div className="mb-5 flex items-center justify-between rounded-xl border border-amber-200 bg-amber-50/90 px-5 py-3.5 text-amber-900">
          <div className="flex items-center gap-3">
            <Clock size={20} className="text-amber-600 shrink-0" />
            <div>
              <p className="text-sm font-semibold">
                Approval Required (Level {approvalReq.current_level} of {approvalReq.required_levels})
              </p>
              <p className="text-xs text-amber-700">
                Submitted by {approvalReq.requested_by_name || 'Requester'}.
              </p>
            </div>
          </div>
          <div className="flex items-center gap-2">
            {canSelfOverride && (
              <Button
                variant="primary"
                size="sm"
                className="bg-amber-600 hover:bg-amber-700 text-white font-semibold shadow-xs"
                onClick={() => {
                  setOverrideReason('');
                  setOverrideError(null);
                  setSelfOverrideOpen(true);
                }}
              >
                <ShieldAlert size={14} className="mr-1" />
                Approve (Self-override)
              </Button>
            )}
            <Link
              to="/app/approvals"
              className="flex items-center gap-1.5 rounded-lg bg-amber-600 px-3 py-1.5 text-xs font-semibold text-white shadow-xs hover:bg-amber-700"
            >
              Review in Approvals <ArrowRight size={13} />
            </Link>
          </div>
        </div>
      )}

      {/* Stepper Progression Card */}
      <Card className="mb-6 px-6 py-5">
        <div className="mb-4 flex items-center justify-between">
          <span className="text-xs font-semibold uppercase tracking-wider text-slate-400">
            Requisition Progression
          </span>
          <div className="flex items-center gap-2">
            <PriorityBadge priority={rrr.priority || 'normal'} />
            <StatusBadge status={rrr.status || 'draft'} />
          </div>
        </div>

        <div className="grid grid-cols-5 gap-2 text-center text-xs">
          {RRR_STAGES.map((st, i) => {
            let currentIdx = RRR_STAGES.indexOf(rrr.status);
            if (rrr.status === 'job_created' || rrr.status === 'assigned' || rrr.status === 'dispatched') {
              currentIdx = 3; // 'in_progress', so Draft, Submitted, Approved are shown as done
            }
            const isDone = currentIdx > i || rrr.status === 'completed';
            const isCurrent = currentIdx === i;
            return (
              <div key={st} className="flex flex-col items-center">
                <div
                  className={`flex h-8 w-8 items-center justify-center rounded-full text-xs font-semibold transition-colors ${
                    isCurrent
                      ? 'bg-brand-800 text-white shadow-sm ring-4 ring-brand-100'
                      : isDone
                      ? 'bg-emerald-600 text-white'
                      : 'bg-slate-100 text-slate-400'
                  }`}
                >
                  {isDone ? '✓' : i + 1}
                </div>
                <span className={`mt-1.5 font-medium capitalize ${isCurrent ? 'text-brand-950 font-bold' : isDone ? 'text-slate-700' : 'text-slate-400'}`}>
                  {st.replace(/_/g, ' ')}
                </span>
              </div>
            );
          })}
        </div>
      </Card>

      {/* Tabs */}
      <div className="mb-4">
        <Tabs
          tabs={[
            { id: 'overview', label: 'Requisition Details' },
            { id: 'lines', label: `Vehicle Lines (${rrr.lines?.length || 0})` },
            { id: 'jobs', label: `Generated Jobs (${jobs.length})` },
          ]}
          value={activeTab}
          onChange={(t) => setActiveTab(t as any)}
        />
      </div>

      {activeTab === 'overview' && (
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
          <Card className="lg:col-span-2">
            <CardHeader title="Freight & Schedule Specification" />
            <CardBody className="grid grid-cols-1 gap-x-6 gap-y-4 sm:grid-cols-2 text-xs">
              <div>
                <span className="text-slate-400">Pickup Location</span>
                <p className="mt-0.5 text-sm font-semibold text-slate-800">{rrr.pickup_location_name}</p>
              </div>
              <div>
                <span className="text-slate-400">Destination Location</span>
                <p className="mt-0.5 text-sm font-semibold text-slate-800">{rrr.destination_location_name}</p>
              </div>
              <div>
                <span className="text-slate-400">Required Pickup</span>
                <p className="mt-0.5 text-sm font-medium text-slate-800">
                  {rrr.required_at ? formatDateTime(rrr.required_at) : '—'}
                </p>
              </div>
              <div>
                <span className="text-slate-400">Required Delivery</span>
                <p className="mt-0.5 text-sm font-medium text-slate-800">
                  {rrr.required_delivery_at ? formatDateTime(rrr.required_delivery_at) : 'Not specified'}
                </p>
              </div>
              <div>
                <span className="text-slate-400">Customer Reference / PO</span>
                <p className="mt-0.5 text-sm font-medium text-slate-800">{rrr.customer_reference || '—'}</p>
              </div>
              <div>
                <span className="text-slate-400">Requesting Department</span>
                <p className="mt-0.5 text-sm font-medium text-slate-800">{rrr.requesting_department || '—'}</p>
              </div>
            </CardBody>
          </Card>

          <Card>
            <CardHeader title="Commercial Details" />
            <CardBody className="space-y-4 text-xs">
              <div>
                <span className="text-slate-400">Customer</span>
                <p className="mt-0.5 text-sm font-semibold text-brand-950">{rrr.customer_name}</p>
              </div>
              <div>
                <span className="text-slate-400">Contract Reference</span>
                <p className="mt-0.5 text-sm font-medium text-slate-800">
                  {contract ? (
                    <Link
                      to={`/app/customers/${rrr.customer}?tab=contracts&contract=${contract.id}`}
                      className="font-medium text-brand-700 hover:text-brand-900 hover:underline"
                    >
                      {contract.contract_no}
                    </Link>
                  ) : rrr.contract ? (
                    'Active Contract'
                  ) : (
                    'Spot / Standard'
                  )}
                </p>
              </div>
              <div>
                <span className="text-slate-400">Request Date</span>
                <p className="mt-0.5 text-sm font-medium text-slate-800">{formatDate(rrr.request_date, 'long')}</p>
              </div>
              <div>
                <span className="text-slate-400">Priority Level</span>
                <div className="mt-1">
                  <PriorityBadge priority={rrr.priority || 'normal'} />
                </div>
              </div>
            </CardBody>
          </Card>

          {(rrr.loading_information || rrr.unloading_information || rrr.special_instructions) && (
            <Card className="lg:col-span-3">
              <CardHeader title="Handling & Operational Notes" />
              <CardBody className="grid grid-cols-1 gap-4 sm:grid-cols-3 text-xs">
                {rrr.loading_information && (
                  <div>
                    <span className="font-semibold text-slate-700">Loading Info</span>
                    <p className="mt-1 text-slate-600 whitespace-pre-wrap">{rrr.loading_information}</p>
                  </div>
                )}
                {rrr.unloading_information && (
                  <div>
                    <span className="font-semibold text-slate-700">Unloading Info</span>
                    <p className="mt-1 text-slate-600 whitespace-pre-wrap">{rrr.unloading_information}</p>
                  </div>
                )}
                {rrr.special_instructions && (
                  <div>
                    <span className="font-semibold text-slate-700">Special Instructions</span>
                    <p className="mt-1 text-slate-600 whitespace-pre-wrap">{rrr.special_instructions}</p>
                  </div>
                )}
              </CardBody>
            </Card>
          )}
        </div>
      )}

      {activeTab === 'lines' && (
        <Card>
          <div className="flex items-center justify-between border-b border-slate-100 px-6 py-4">
            <div>
              <h2 className="font-display text-base font-semibold text-brand-950">
                Requisition Lines
              </h2>
              <p className="mt-0.5 text-xs text-slate-500">
                Line items determine the number and types of Jobs created when the RRR is submitted.
              </p>
            </div>
            {isDraft && can('rrr:write') && (
              <Button
                variant="primary"
                size="xs"
                icon={Plus}
                onClick={() => {
                  setAddLineDirty(false);
                  setAddLineError(null);
                  setShowAddLine(true);
                }}
              >
                Add Line
              </Button>
            )}
          </div>

          <div className="overflow-x-auto">
            <table className="w-full border-collapse text-left text-sm">
              <thead>
                <tr className="border-b border-slate-200 bg-slate-50/80 text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                  <th className="px-6 py-3">Vehicle Type</th>
                  <th className="px-6 py-3 text-center">Quantity</th>
                  <th className="px-6 py-3 text-center">Driver Required</th>
                  {isDraft && can('rrr:write') && <th className="px-6 py-3 text-right">Actions</th>}
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {rrr.lines?.map((line) => (
                  <tr key={line.id} className="hover:bg-slate-50">
                    <td className="px-6 py-3.5 font-medium text-slate-800">
                      {line.vehicle_type_name}
                    </td>
                    <td className="px-6 py-3.5 text-center font-semibold text-brand-900">
                      {line.quantity}
                    </td>
                    <td className="px-6 py-3.5 text-center">
                      <span
                        className={`inline-flex rounded-full px-2 py-0.5 text-[11px] font-semibold ${
                          line.driver_required
                            ? 'bg-emerald-50 text-emerald-700'
                            : 'bg-slate-100 text-slate-600'
                        }`}
                      >
                        {line.driver_required ? 'Required' : 'Vehicle Only'}
                      </span>
                    </td>
                    {isDraft && can('rrr:write') && (
                      <td className="px-6 py-3.5 text-right">
                        <button
                          onClick={() => handleDeleteLine(line.id)}
                          className="text-slate-400 hover:text-rose-600 p-1"
                        >
                          <Trash2 size={16} />
                        </button>
                      </td>
                    )}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
      )}

      {activeTab === 'jobs' && (
        <Card>
          <div className="border-b border-slate-100 px-6 py-4">
            <h2 className="font-display text-base font-semibold text-brand-950">
              Generated Jobs ({jobs.length})
            </h2>
            <p className="mt-0.5 text-xs text-slate-500">
              Individual job orders generated from approved line items.
            </p>
          </div>
          <DataTable
            columns={jobColumns}
            data={jobs}
            keyField={(j) => j.id}
            onRowClick={() => navigate(`/app/jobs`)}
            pageSize={10}
            emptyTitle="No jobs generated yet"
            emptyDescription={
              isDraft
                ? 'Submit this requisition to auto-generate and price operational jobs.'
                : 'Jobs will appear once the requisition approval process completes.'
            }
          />
        </Card>
      )}

      {/* Add Line Modal */}
      <Modal
        open={showAddLine}
        onClose={() => setShowAddLine(false)}
        title="Add Vehicle Requisition Line"
        subtitle={`Add vehicle requirement to ${rrr.rrr_no}`}
        dirty={addLineDirty}
        footer={
          <div className="flex items-center gap-2">
            <Button variant="secondary" size="sm" onClick={() => setShowAddLine(false)}>
              Cancel
            </Button>
            <Button variant="primary" size="sm" disabled={busy} onClick={handleAddLine}>
              Add Line Item
            </Button>
          </div>
        }
      >
        {addLineError && (
          <div className="mb-4 rounded-lg bg-rose-50 p-3 text-xs font-medium text-rose-700">
            {addLineError}
          </div>
        )}
        <div className="space-y-4">
          <Field label="Vehicle Type" required>
            <Select
              value={newLineVt}
              onChange={(e) => {
                setNewLineVt(e.target.value);
                setAddLineDirty(true);
              }}
              options={vehicleTypes.map((vt) => ({ label: `${vt.name} (${vt.code})`, value: vt.id }))}
            />
          </Field>
          <Field label="Quantity" required>
            <Input
              type="number"
              min="1"
              max="50"
              value={newLineQty}
              onChange={(e) => {
                setNewLineQty(parseInt(e.target.value) || 1);
                setAddLineDirty(true);
              }}
            />
          </Field>
          <div className="pt-2">
            <label className="flex items-center gap-2 cursor-pointer select-none text-xs text-slate-700">
              <input
                type="checkbox"
                checked={newLineDriver}
                onChange={(e) => {
                  setNewLineDriver(e.target.checked);
                  setAddLineDirty(true);
                }}
                className="rounded border-slate-300 text-brand-700 focus:ring-brand-500"
              />
              Driver Required for this vehicle line
            </label>
          </div>
        </div>
      </Modal>

      {/* Self-Override Modal (#17) */}
      <Modal
        open={selfOverrideOpen}
        onClose={() => setSelfOverrideOpen(false)}
        title="Approve (Self-Approval Override)"
        subtitle={`${rrr?.rrr_no} • Level ${approvalReq?.current_level} of ${approvalReq?.required_levels}`}
        footer={
          <div className="flex justify-end gap-2">
            <Button
              variant="secondary"
              onClick={() => setSelfOverrideOpen(false)}
              disabled={overrideSubmitting}
            >
              Cancel
            </Button>
            <Button
              variant="primary"
              className="bg-amber-600 hover:bg-amber-700 text-white font-semibold"
              onClick={handleConfirmSelfOverride}
              loading={overrideSubmitting}
            >
              Confirm Self-Override
            </Button>
          </div>
        }
      >
        <div className="space-y-4 py-2">
          {overrideError && (
            <div className="rounded-lg border border-rose-200 bg-rose-50 p-3 text-xs text-rose-800">
              {overrideError}
            </div>
          )}
          <div className="rounded-lg border border-amber-200 bg-amber-50 p-3 text-xs text-amber-900 flex items-start gap-2">
            <ShieldAlert size={16} className="shrink-0 text-amber-600 mt-0.5" />
            <div>
              <p className="font-semibold">Maker-Checker Self-Approval Override</p>
              <p className="mt-0.5">
                You submitted this transport requisition. Approving it will execute a self-approval override. A mandatory reason is required and will be permanently recorded in the audit trail.
              </p>
            </div>
          </div>
          <Field label="Mandatory Override Reason" required hint="Explain why self-approval is needed">
            <Textarea
              rows={3}
              placeholder="Provide the reason for self-approving this transport requisition..."
              value={overrideReason}
              onChange={(e) => setOverrideReason(e.target.value)}
              required
            />
          </Field>
        </div>
      </Modal>
    </div>
  );
}
