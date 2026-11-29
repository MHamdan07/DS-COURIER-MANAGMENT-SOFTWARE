import { useEffect, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import {
  CheckCircle2, AlertTriangle,
  ExternalLink, Plus, Edit3, ArrowRight, RefreshCw
} from 'lucide-react';
import { Modal } from '@/components/ui/Modal';
import { Button } from '@/components/ui/Button';
import { StatusBadge } from '@/components/ui/Badge';
import { Tabs } from '@/components/ui/Tabs';
import { Field, Input, Select, Textarea } from '@/components/ui/Field';
import { useToast } from '@/components/ui/Toast';
import { useAuth } from '@/lib/auth';
import { EmptyState } from '@/components/ui/EmptyState';
import {
  formatCurrency,
  formatDateTime,
  formatDate,
  toUTCFromCompanyTime,
  toCompanyDateTimeLocal,
} from '@/lib/utils';
import { getAppSettings } from '@/lib/settings';
import { getErrorMessage, isPermissionError } from '@/lib/errorUtils';
import {
  opsApi,
  extractResults,
  type Job,
  type Dispatch,
  type Trip,
  type OperationException,
  type JobCommunication,
} from '@/lib/opsApi';
import { masterdataApi, type Location, type Route } from '@/lib/masterdataApi';

interface JobDetailModalProps {
  jobId: string | null;
  open: boolean;
  onClose: () => void;
  onJobUpdated?: () => void;
}

const CHARGE_TYPES = [
  { label: 'Freight Rate', value: 'freight' },
  { label: 'Fuel Surcharge', value: 'fuel_surcharge' },
  { label: 'Detention / Demurrage', value: 'detention' },
  { label: 'Loading Charge', value: 'loading' },
  { label: 'Unloading Charge', value: 'unloading' },
  { label: 'Toll Fees', value: 'toll' },
  { label: 'Customs Clearance', value: 'customs' },
  { label: 'Other', value: 'other' },
];

const COMM_CHANNELS = [
  { label: 'Phone Call', value: 'call' },
  { label: 'WhatsApp', value: 'whatsapp' },
  { label: 'SMS', value: 'sms' },
  { label: 'Email', value: 'email' },
  { label: 'In Person', value: 'in_person' },
  { label: 'Internal Note', value: 'note' },
];

const COMM_PARTIES = [
  { label: 'Customer', value: 'customer' },
  { label: 'Driver', value: 'driver' },
  { label: 'Internal Staff', value: 'internal' },
  { label: 'Vendor / Partner', value: 'vendor' },
  { label: 'Authorities / Customs', value: 'authorities' },
];

export function JobDetailModal({ jobId, open, onClose, onJobUpdated }: JobDetailModalProps) {
  const navigate = useNavigate();
  const toast = useToast();
  const { can } = useAuth();
  const { currencyCode } = getAppSettings();

  const [job, setJob] = useState<Job | null>(null);
  const [activeDispatch, setActiveDispatch] = useState<Dispatch | null>(null);
  const [activeTrip, setActiveTrip] = useState<Trip | null>(null);
  const [exceptions, setExceptions] = useState<OperationException[]>([]);
  const [activeTab, setActiveTab] = useState<'overview' | 'charges' | 'comms' | 'exceptions'>('overview');
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [isForbidden, setIsForbidden] = useState(false);

  // Sub-dialogs
  const [showAddCharge, setShowAddCharge] = useState(false);
  const [chargeType, setChargeType] = useState('freight');
  const [chargeQty, setChargeQty] = useState('1');
  const [chargeRate, setChargeRate] = useState('');
  const [chargeDesc, setChargeDesc] = useState('');
  const [chargeDirty, setChargeDirty] = useState(false);
  const [chargeError, setChargeError] = useState<string | null>(null);

  const [showAddComm, setShowAddComm] = useState(false);
  const [comms, setComms] = useState<JobCommunication[]>([]);
  const [commChannel, setCommChannel] = useState('call');
  const [commParty, setCommParty] = useState('customer');
  const [commSummary, setCommSummary] = useState('');
  const [commDirty, setCommDirty] = useState(false);
  const [commError, setCommError] = useState<string | null>(null);

  // Exception resolution
  const [showResolveException, setShowResolveException] = useState(false);
  const [resolvingException, setResolvingException] = useState<OperationException | null>(null);
  const [resolutionNote, setResolutionNote] = useState('');
  const [resolveError, setResolveError] = useState<string | null>(null);

  const [showUpdateDetails, setShowUpdateDetails] = useState(false);
  const [editPickupId, setEditPickupId] = useState('');
  const [editDeliveryId, setEditDeliveryId] = useState('');
  const [editRouteId, setEditRouteId] = useState('');
  const [editPickupAt, setEditPickupAt] = useState('');
  const [editDeliveryAt, setEditDeliveryAt] = useState('');
  const [editDirty, setEditDirty] = useState(false);
  const [editError, setEditError] = useState<string | null>(null);
  const [locations, setLocations] = useState<Location[]>([]);
  const [routes, setRoutes] = useState<Route[]>([]);

  function loadJob() {
    if (!jobId) return;
    setLoading(true);
    setIsForbidden(false);
    opsApi.jobs.get(jobId)
      .then(async (j) => {
        setJob(j);
        setComms((j as any).communications || []);

        const [dispRes, tripsRes, exRes, locRes, routeRes] = await Promise.all([
          opsApi.dispatches.list({ job: jobId, is_active: true, page_size: 1 }).catch(() => ({ count: 0, results: [] })),
          opsApi.trips.list({ page_size: 100 }).catch(() => ({ count: 0, results: [] })),
          opsApi.exceptions.list({ job: jobId, page_size: 50 }).catch(() => ({ count: 0, results: [] })),
          masterdataApi.locations.list({ page_size: 200 }).catch(() => ({ count: 0, results: [] })),
          masterdataApi.routes.list({ page_size: 200 }).catch(() => ({ count: 0, results: [] })),
        ]);

        const dispatches = extractResults(dispRes).filter((d) => d.job === jobId || (d as any).job_id === jobId);
        setActiveDispatch(dispatches[0] || null);

        const allTrips = extractResults(tripsRes);
        const matchingTrip = allTrips.find((t) => t.job === jobId || (t as any).job_id === jobId);
        setActiveTrip(matchingTrip || null);

        const jobExceptions = extractResults(exRes).filter((e) => e.job === jobId || (e as any).job_id === jobId);
        setExceptions(jobExceptions);
        setLocations(extractResults(locRes));
        setRoutes(extractResults(routeRes));

        // Prep edit fields
        setEditPickupId(j.pickup_location);
        setEditDeliveryId(j.delivery_location);
        setEditRouteId(j.route || '');
        setEditPickupAt(toCompanyDateTimeLocal(j.scheduled_pickup_at));
        setEditDeliveryAt(toCompanyDateTimeLocal(j.scheduled_delivery_at));
      })
      .catch((err) => {
        if (isPermissionError(err)) {
          setIsForbidden(true);
        } else {
          toast({ type: 'error', title: 'Could not load job', description: getErrorMessage(err) });
        }
      })
      .finally(() => setLoading(false));
  }

  useEffect(() => {
    if (open && jobId) {
      loadJob();
    }
  }, [open, jobId]);

  async function handleMarkReady() {
    if (!job) return;
    setBusy(true);
    try {
      const updated = await opsApi.jobs.markReady(job.id);
      setJob(updated);
      toast({
        type: 'success',
        title: 'Job is Ready',
        description: `Job ${job.job_no} marked ready for dispatch.`,
      });
      onJobUpdated?.();
      loadJob();
    } catch (err) {
      toast({ type: 'error', title: 'Could not mark ready', description: getErrorMessage(err) });
    } finally {
      setBusy(false);
    }
  }

  async function handleAddCharge() {
    if (!job) return;
    setBusy(true);
    setChargeError(null);
    try {
      await opsApi.jobs.addCharge(job.id, {
        charge_type: chargeType as any,
        quantity: parseFloat(chargeQty) || 1,
        rate: parseFloat(chargeRate) || 0,
        description: chargeDesc ? chargeDesc.trim() : '',
      });
      toast({ type: 'success', title: 'Charge added to job' });
      setShowAddCharge(false);
      setChargeDirty(false);
      setChargeRate('');
      setChargeDesc('');
      onJobUpdated?.();
      loadJob();
    } catch (err) {
      setChargeError(getErrorMessage(err, 'Failed to add charge'));
    } finally {
      setBusy(false);
    }
  }

  async function handleAddComm() {
    if (!job) return;
    if (!commSummary.trim()) {
      setCommError('Communication summary is required.');
      return;
    }
    setBusy(true);
    setCommError(null);
    try {
      const newComm = await opsApi.jobs.recordCommunication(job.id, {
        channel: commChannel as any,
        party: commParty as any,
        summary: commSummary.trim(),
      });
      toast({ type: 'success', title: 'Communication logged' });
      setShowAddComm(false);
      setCommDirty(false);
      setCommSummary('');
      setComms((prev) => [newComm, ...prev]);
    } catch (err) {
      setCommError(getErrorMessage(err, 'Failed to log communication'));
    } finally {
      setBusy(false);
    }
  }

  async function handleUpdateDetails() {
    if (!job) return;
    setBusy(true);
    setEditError(null);
    try {
      await opsApi.jobs.updateDetails(job.id, {
        pickup_location_id: editPickupId || null,
        delivery_location_id: editDeliveryId || null,
        route_id: editRouteId || null,
        scheduled_pickup_at: editPickupAt ? toUTCFromCompanyTime(editPickupAt) : null,
        scheduled_delivery_at: editDeliveryAt ? toUTCFromCompanyTime(editDeliveryAt) : null,
      });
      toast({ type: 'success', title: 'Job details updated' });
      setShowUpdateDetails(false);
      setEditDirty(false);
      onJobUpdated?.();
      loadJob();
    } catch (err) {
      setEditError(getErrorMessage(err, 'Failed to update details'));
    } finally {
      setBusy(false);
    }
  }

  async function handleReapplyRate() {
    if (!job) return;
    setBusy(true);
    try {
      const res = await opsApi.jobs.reapplyRate(job.id);
      toast({
        type: 'success',
        title: 'Rate Re-applied',
        description: res.message || 'Rates recalculated from current active rate card.',
      });
      onJobUpdated?.();
      loadJob();
    } catch (err) {
      toast({ type: 'error', title: 'Could not re-apply rate', description: getErrorMessage(err) });
    } finally {
      setBusy(false);
    }
  }

  async function handleResolveException() {
    if (!resolvingException) return;
    if (!resolutionNote.trim()) {
      setResolveError('Resolution note is required.');
      return;
    }
    setBusy(true);
    setResolveError(null);
    try {
      await opsApi.exceptions.resolve(resolvingException.id, { resolution_note: resolutionNote.trim() });
      toast({ type: 'success', title: 'Exception resolved' });
      setShowResolveException(false);
      setResolvingException(null);
      setResolutionNote('');
      onJobUpdated?.();
      loadJob();
    } catch (err) {
      setResolveError(getErrorMessage(err, 'Failed to resolve exception'));
    } finally {
      setBusy(false);
    }
  }

  if (!open) return null;

  const canEditDetails = job && ['new', 'ready', 'assigned'].includes(job.status) && can('jobs:write');
  const canMarkReady = job && job.status === 'new' && can('jobs:write');
  const canAddCharge = job && job.status !== 'invoiced' && job.status !== 'trip_closed' && can('jobs:write');
  const canReapplyRate = job && job.status !== 'invoiced' && can('jobs:write');

  return (
    <>
      <Modal
        open={open}
        onClose={onClose}
        size="xl"
        title={
          <div className="flex items-center gap-3">
            <span className="font-display text-lg font-bold text-brand-950">
              {job?.job_no || 'Job Details'}
            </span>
            {job && <StatusBadge status={job.status} />}
          </div>
        }
        subtitle={
          job ? (
            <div className="flex items-center gap-1.5 text-xs text-slate-500">
              <span>{job.customer_name}</span>
              <span>•</span>
              {job.rrr ? (
                <Link
                  to={`/app/rrr/${job.rrr}`}
                  onClick={onClose}
                  className="font-medium text-brand-700 hover:text-brand-900 underline"
                >
                  {(job as any).rrr_no || `RRR ${job.rrr.slice(0, 8)}`}
                </Link>
              ) : (
                <span>Requisition</span>
              )}
            </div>
          ) : undefined
        }
        footer={
          <div className="flex items-center justify-between w-full">
            <div className="flex items-center gap-2">
              {activeTrip && (
                <Button
                  variant="outline"
                  size="sm"
                  icon={ExternalLink}
                  onClick={() => {
                    onClose();
                    navigate(`/app/trips/${activeTrip.id}`);
                  }}
                >
                  Open Trip {activeTrip.trip_no}
                </Button>
              )}
              {activeDispatch && !activeTrip && (
                <Button
                  variant="outline"
                  size="sm"
                  icon={ArrowRight}
                  onClick={() => {
                    onClose();
                    navigate('/app/dispatch');
                  }}
                >
                  View in Dispatch Center
                </Button>
              )}
            </div>

            <div className="flex items-center gap-2">
              {canEditDetails && (
                <Button
                  variant="secondary"
                  size="sm"
                  icon={Edit3}
                  onClick={() => setShowUpdateDetails(true)}
                >
                  Update Details
                </Button>
              )}
              {canMarkReady && (
                <Button
                  variant="primary"
                  size="sm"
                  icon={CheckCircle2}
                  disabled={busy}
                  onClick={handleMarkReady}
                >
                  Mark Ready
                </Button>
              )}
              <Button variant="secondary" size="sm" onClick={onClose}>
                Close
              </Button>
            </div>
          </div>
        }
      >
        {loading ? (
          <div className="py-12 text-center text-sm text-slate-400">Loading job details…</div>
        ) : isForbidden ? (
          <div className="py-10">
            <EmptyState
              title="You don't have access to this area"
              description="Ask an administrator to grant the required permission."
            />
          </div>
        ) : !job ? (
          <div className="py-12 text-center text-sm text-slate-400">Job not found.</div>
        ) : (
          <div className="space-y-5">
            {/* Quick summary bar */}
            <div className="grid grid-cols-2 gap-3 sm:grid-cols-4 rounded-xl border border-slate-200 bg-slate-50/70 p-3.5 text-xs">
              <div>
                <span className="text-slate-400 font-medium">Pickup Location</span>
                <p className="mt-0.5 font-semibold text-slate-800">{job.pickup_location_name}</p>
              </div>
              <div>
                <span className="text-slate-400 font-medium">Delivery Location</span>
                <p className="mt-0.5 font-semibold text-slate-800">{job.delivery_location_name}</p>
              </div>
              <div>
                <span className="text-slate-400 font-medium">Scheduled Pickup</span>
                <p className="mt-0.5 font-semibold text-slate-800">
                  {job.scheduled_pickup_at ? formatDateTime(job.scheduled_pickup_at) : '—'}
                </p>
              </div>
              <div>
                <span className="text-slate-400 font-medium">Total Charges</span>
                <p className="mt-0.5 font-bold text-brand-900 text-sm">
                  {formatCurrency(Number(job.total_charges || 0))}
                </p>
              </div>
            </div>

            {/* Tabs */}
            <Tabs
              tabs={[
                { id: 'overview', label: 'Overview' },
                { id: 'charges', label: `Charges (${job.charges?.length || 0})` },
                { id: 'comms', label: 'Communications' },
                { id: 'exceptions', label: `Exceptions (${exceptions.length})` },
              ]}
              value={activeTab}
              onChange={(t) => setActiveTab(t as any)}
            />

            {/* Tab: Overview */}
            {activeTab === 'overview' && (
              <div className="space-y-4 text-xs">
                <div className="rounded-lg border border-slate-200 p-4 space-y-3">
                  <div className="flex items-center justify-between border-b border-slate-100 pb-2">
                    <span className="font-semibold text-slate-700">Dispatch & Execution Status</span>
                    <span className="text-slate-400">Created {formatDate(job.created_at, 'long')}</span>
                  </div>

                  <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                    <div>
                      <span className="text-slate-400">Active Dispatch</span>
                      <p className="mt-0.5 text-sm font-medium text-slate-800">
                        {activeDispatch ? `Planned (${activeDispatch.status})` : 'Not yet dispatched'}
                      </p>
                      {activeDispatch && (
                        <p className="text-[11px] text-slate-500 mt-0.5">
                          Vehicle: {activeDispatch.vehicle_unit_no} • Driver: {activeDispatch.driver_name || 'None'}
                        </p>
                      )}
                    </div>

                    <div>
                      <span className="text-slate-400">Active Trip</span>
                      <p className="mt-0.5 text-sm font-medium text-slate-800">
                        {activeTrip ? `Trip ${activeTrip.trip_no} (${activeTrip.status})` : 'No active trip'}
                      </p>
                    </div>
                  </div>
                </div>

                <div className="rounded-lg border border-slate-200 p-4">
                  <span className="font-semibold text-slate-700 block mb-2">Schedule & Location Info</span>
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                    <div>
                      <span className="text-slate-400">Scheduled Delivery</span>
                      <p className="mt-0.5 font-medium text-slate-800">
                        {job.scheduled_delivery_at ? formatDateTime(job.scheduled_delivery_at) : 'Not specified'}
                      </p>
                    </div>
                    <div>
                      <span className="text-slate-400">Origin / Customer Requisition</span>
                      <p className="mt-0.5 font-medium text-slate-800">
                        <Link to={`/app/rrr/${job.rrr}`} className="text-brand-700 hover:underline">
                          View Parent RRR
                        </Link>
                      </p>
                    </div>
                  </div>
                </div>
              </div>
            )}

            {/* Tab: Charges */}
            {activeTab === 'charges' && (
              <div className="space-y-4">
                <div className="flex items-center justify-between">
                  <span className="text-xs text-slate-500 font-medium">
                    Freight and accessorial charges for invoicing.
                  </span>
                  <div className="flex items-center gap-2">
                    {canReapplyRate && (
                      <Button
                        variant="secondary"
                        size="xs"
                        icon={RefreshCw}
                        disabled={busy}
                        onClick={handleReapplyRate}
                      >
                        Re-apply Rate
                      </Button>
                    )}
                    {canAddCharge && (
                      <Button
                        variant="outline"
                        size="xs"
                        icon={Plus}
                        onClick={() => setShowAddCharge(true)}
                      >
                        Add Manual Charge
                      </Button>
                    )}
                  </div>
                </div>

                <div className="overflow-x-auto rounded-xl border border-slate-200">
                  <table className="w-full text-left text-xs border-collapse">
                    <thead>
                      <tr className="border-b border-slate-200 bg-slate-50/80 font-semibold uppercase tracking-wider text-slate-500 text-[10.5px]">
                        <th className="px-4 py-2.5">Charge Type</th>
                        <th className="px-4 py-2.5">Description</th>
                        <th className="px-4 py-2.5 text-right">Quantity</th>
                        <th className="px-4 py-2.5 text-right">Rate</th>
                        <th className="px-4 py-2.5 text-right">Amount</th>
                        <th className="px-4 py-2.5 text-center">Source</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100">
                      {(job.charges || []).map((c) => (
                        <tr key={c.id} className="hover:bg-slate-50">
                          <td className="px-4 py-2.5 font-semibold text-slate-800 capitalize">
                            {(c.charge_type || 'charge').replace(/_/g, ' ')}
                          </td>
                          <td className="px-4 py-2.5 text-slate-600">{c.description || '—'}</td>
                          <td className="px-4 py-2.5 text-right font-mono">{Number(c.quantity).toFixed(2)}</td>
                          <td className="px-4 py-2.5 text-right font-mono">{formatCurrency(Number(c.rate))}</td>
                          <td className="px-4 py-2.5 text-right font-bold text-brand-900 font-mono">
                            {formatCurrency(Number(c.amount))}
                          </td>
                          <td className="px-4 py-2.5 text-center">
                            <span className="rounded-full bg-slate-100 px-2 py-0.5 text-[10px] font-medium capitalize text-slate-600">
                              {c.source}
                            </span>
                          </td>
                        </tr>
                      ))}
                      {(!job.charges || job.charges.length === 0) && (
                        <tr>
                          <td colSpan={6} className="px-4 py-6 text-center text-slate-400">
                            No charges logged yet.
                          </td>
                        </tr>
                      )}
                    </tbody>
                    <tfoot>
                      <tr className="border-t border-slate-200 bg-slate-50/60 font-semibold text-xs">
                        <td colSpan={4} className="px-4 py-2.5 text-right text-slate-700">
                          Total Job Charges:
                        </td>
                        <td className="px-4 py-2.5 text-right font-bold text-brand-900 text-sm font-mono">
                          {formatCurrency(Number(job.total_charges || 0))}
                        </td>
                        <td />
                      </tr>
                    </tfoot>
                  </table>
                </div>
              </div>
            )}

            {/* Tab: Comms */}
            {activeTab === 'comms' && (
              <div className="space-y-4">
                <div className="flex items-center justify-between">
                  <span className="text-xs text-slate-500 font-medium">
                    Operational communications log with customer, driver, or vendors.
                  </span>
                  <Button
                    variant="outline"
                    size="xs"
                    icon={Plus}
                    onClick={() => setShowAddComm(true)}
                  >
                    Log Communication
                  </Button>
                </div>

                <div className="rounded-xl border border-slate-200 bg-white divide-y divide-slate-100 text-xs">
                  {comms.length === 0 ? (
                    <div className="p-4 text-center text-slate-400">
                      Use "Log Communication" to record interactions against this job.
                    </div>
                  ) : (
                    comms.map((c) => (
                      <div key={c.id || Math.random()} className="p-3.5 space-y-1">
                        <div className="flex items-center justify-between">
                          <div className="flex items-center gap-2">
                            <span className="px-2 py-0.5 rounded text-[10px] font-semibold bg-slate-100 text-slate-700 uppercase">
                              {c.channel}
                            </span>
                            <span className="text-slate-500 font-medium capitalize">
                              With: {c.party}
                            </span>
                          </div>
                          {(c.occurred_at || c.created_at) && (
                            <span className="text-slate-400 text-[11px]">
                              {formatDateTime(c.occurred_at || c.created_at)}
                            </span>
                          )}
                        </div>
                        <p className="text-slate-800 text-xs whitespace-pre-wrap">{c.summary}</p>
                      </div>
                    ))
                  )}
                </div>
              </div>
            )}

            {/* Tab: Exceptions */}
            {activeTab === 'exceptions' && (
              <div className="space-y-3">
                {exceptions.map((ex) => (
                  <div
                    key={ex.id}
                    className="flex items-start justify-between rounded-xl border border-amber-200 bg-amber-50/60 p-3.5 text-xs"
                  >
                    <div className="flex items-start gap-2.5">
                      <AlertTriangle size={16} className="text-amber-600 shrink-0 mt-0.5" />
                      <div>
                        <span className="font-semibold text-amber-950 uppercase tracking-wider text-[11px]">
                          {ex.exception_type.replace(/_/g, ' ')}
                        </span>
                        <p className="mt-0.5 text-slate-600">
                          Detected {formatDateTime(ex.detected_at)} via {ex.detected_by}
                        </p>
                        {ex.resolution_note && (
                          <p className="mt-1 text-emerald-800 font-medium">
                            Resolved: {ex.resolution_note}
                          </p>
                        )}
                      </div>
                    </div>
                    <div className="flex items-center gap-2">
                      <StatusBadge status={ex.status} />
                      {ex.status === 'open' && (can('exceptions:write') || can('jobs:write')) && (
                        <Button
                          variant="outline"
                          size="xs"
                          onClick={() => {
                            setResolvingException(ex);
                            setResolutionNote('');
                            setResolveError(null);
                            setShowResolveException(true);
                          }}
                        >
                          Resolve
                        </Button>
                      )}
                    </div>
                  </div>
                ))}
                {exceptions.length === 0 && (
                  <div className="rounded-xl border border-dashed border-slate-200 p-8 text-center text-xs text-slate-400">
                    No exceptions recorded against this job.
                  </div>
                )}
              </div>
            )}
          </div>
        )}
      </Modal>

      {/* Add Charge Modal */}
      <Modal
        open={showAddCharge}
        onClose={() => setShowAddCharge(false)}
        title="Add Manual Job Charge"
        subtitle={`Add charge line to ${job?.job_no}`}
        dirty={chargeDirty}
        footer={
          <div className="flex items-center gap-2">
            <Button variant="secondary" size="sm" onClick={() => setShowAddCharge(false)}>
              Cancel
            </Button>
            <Button variant="primary" size="sm" disabled={busy} onClick={handleAddCharge}>
              Save Charge
            </Button>
          </div>
        }
      >
        {chargeError && (
          <div className="mb-4 rounded-lg bg-rose-50 p-3 text-xs font-medium text-rose-700">
            {chargeError}
          </div>
        )}
        <div className="space-y-4">
          <Field label="Charge Type" required>
            <Select
              value={chargeType}
              onChange={(e) => {
                setChargeType(e.target.value);
                setChargeDirty(true);
              }}
              options={CHARGE_TYPES}
            />
          </Field>
          <div className="grid grid-cols-2 gap-3">
            <Field label="Quantity" required>
              <Input
                type="number"
                step="0.01"
                min="0.01"
                value={chargeQty}
                onChange={(e) => {
                  setChargeQty(e.target.value);
                  setChargeDirty(true);
                }}
              />
            </Field>
            <Field label={`Rate (${currencyCode})`} required>
              <Input
                type="number"
                step="0.01"
                min="0"
                placeholder="0.00"
                value={chargeRate}
                onChange={(e) => {
                  setChargeRate(e.target.value);
                  setChargeDirty(true);
                }}
              />
            </Field>
          </div>
          <Field label="Description">
            <Input
              placeholder="e.g. Waiting time 3 hrs at port gate"
              value={chargeDesc}
              onChange={(e) => {
                setChargeDesc(e.target.value);
                setChargeDirty(true);
              }}
            />
          </Field>
        </div>
      </Modal>

      {/* Log Communication Modal */}
      <Modal
        open={showAddComm}
        onClose={() => setShowAddComm(false)}
        title="Log Communication"
        subtitle={`Record contact regarding ${job?.job_no}`}
        dirty={commDirty}
        footer={
          <div className="flex items-center gap-2">
            <Button variant="secondary" size="sm" onClick={() => setShowAddComm(false)}>
              Cancel
            </Button>
            <Button variant="primary" size="sm" disabled={busy} onClick={handleAddComm}>
              Save Entry
            </Button>
          </div>
        }
      >
        {commError && (
          <div className="mb-4 rounded-lg bg-rose-50 p-3 text-xs font-medium text-rose-700">
            {commError}
          </div>
        )}
        <div className="space-y-4">
          <div className="grid grid-cols-2 gap-3">
            <Field label="Channel" required>
              <Select
                value={commChannel}
                onChange={(e) => {
                  setCommChannel(e.target.value);
                  setCommDirty(true);
                }}
                options={COMM_CHANNELS}
              />
            </Field>
            <Field label="Party" required>
              <Select
                value={commParty}
                onChange={(e) => {
                  setCommParty(e.target.value);
                  setCommDirty(true);
                }}
                options={COMM_PARTIES}
              />
            </Field>
          </div>
          <Field label="Summary / Notes" required error={commError || undefined}>
            <Textarea
              rows={3}
              placeholder="Driver confirmed departure ETA; customer confirmed gate open..."
              value={commSummary}
              onChange={(e) => {
                setCommSummary(e.target.value);
                setCommDirty(true);
                if (commError) setCommError(null);
              }}
            />
          </Field>
        </div>
      </Modal>

      {/* Update Job Details Modal */}
      <Modal
        open={showUpdateDetails}
        onClose={() => setShowUpdateDetails(false)}
        title="Update Job Details"
        subtitle={`Modify locations, route, or schedule for ${job?.job_no}`}
        dirty={editDirty}
        footer={
          <div className="flex items-center gap-2">
            <Button variant="secondary" size="sm" onClick={() => setShowUpdateDetails(false)}>
              Cancel
            </Button>
            <Button variant="primary" size="sm" disabled={busy} onClick={handleUpdateDetails}>
              Update Job
            </Button>
          </div>
        }
      >
        {editError && (
          <div className="mb-4 rounded-lg bg-rose-50 p-3 text-xs font-medium text-rose-700">
            {editError}
          </div>
        )}
        <div className="space-y-4">
          <Field label="Pickup Location">
            <Select
              value={editPickupId}
              onChange={(e) => {
                setEditPickupId(e.target.value);
                setEditDirty(true);
              }}
              options={locations.map((l) => ({ label: l.name, value: l.id }))}
              emptyHint={{ entityName: 'Pickup Locations', createHref: '/app/locations', hasPermission: can('locations:write') || can('jobs:write') }}
            />
          </Field>
          <Field label="Delivery Location">
            <Select
              value={editDeliveryId}
              onChange={(e) => {
                setEditDeliveryId(e.target.value);
                setEditDirty(true);
              }}
              options={locations.map((l) => ({ label: l.name, value: l.id }))}
              emptyHint={{ entityName: 'Delivery Locations', createHref: '/app/locations', hasPermission: can('locations:write') || can('jobs:write') }}
            />
          </Field>
          <Field label="Route">
            <Select
              value={editRouteId}
              onChange={(e) => {
                setEditRouteId(e.target.value);
                setEditDirty(true);
              }}
              options={[
                { label: 'None', value: '' },
                ...routes.map((r) => ({ label: `${r.name} (${r.route_code})`, value: r.id })),
              ]}
              emptyHint={{ entityName: 'Routes', createHref: '/app/locations', hasPermission: can('locations:write') || can('jobs:write') }}
            />
          </Field>
          <div className="grid grid-cols-2 gap-3">
            <Field label="Scheduled Pickup">
              <Input
                type="datetime-local"
                value={editPickupAt}
                onChange={(e) => {
                  setEditPickupAt(e.target.value);
                  setEditDirty(true);
                }}
              />
            </Field>
            <Field label="Scheduled Delivery">
              <Input
                type="datetime-local"
                value={editDeliveryAt}
                onChange={(e) => {
                  setEditDeliveryAt(e.target.value);
                  setEditDirty(true);
                }}
              />
            </Field>
          </div>
        </div>
      </Modal>

      {/* Resolve Exception Modal */}
      <Modal
        open={showResolveException}
        onClose={() => setShowResolveException(false)}
        title="Resolve Operation Exception"
        subtitle={resolvingException ? `Exception: ${resolvingException.exception_type.replace(/_/g, ' ')}` : undefined}
        dirty={Boolean(resolutionNote.trim())}
        footer={
          <div className="flex items-center gap-2">
            <Button variant="secondary" size="sm" onClick={() => setShowResolveException(false)}>
              Cancel
            </Button>
            <Button variant="primary" size="sm" disabled={busy} onClick={handleResolveException}>
              Resolve Exception
            </Button>
          </div>
        }
      >
        {resolveError && (
          <div className="mb-4 rounded-lg bg-rose-50 p-3 text-xs font-medium text-rose-700">
            {resolveError}
          </div>
        )}
        <div className="space-y-4">
          <Field label="Resolution Note" required hint="Explain how this exception was addressed or why it was resolved.">
            <Textarea
              rows={3}
              placeholder="e.g. Rate card updated and tariff applied, rate confirmed with customer..."
              value={resolutionNote}
              onChange={(e) => {
                setResolutionNote(e.target.value);
                setResolveError(null);
              }}
            />
          </Field>
        </div>
      </Modal>
    </>
  );
}
