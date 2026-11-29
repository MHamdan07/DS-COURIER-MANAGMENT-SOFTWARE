import { useCallback, useEffect, useMemo, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  AlertTriangle, Calendar, CheckCircle2, MapPin, Send, Truck,
  UserRound, XCircle, RotateCcw
} from 'lucide-react';
import { PageHeader } from '@/components/layout/PageHeader';
import { Card } from '@/components/ui/Card';
import { Button } from '@/components/ui/Button';
import { StatusBadge } from '@/components/ui/Badge';
import { Modal } from '@/components/ui/Modal';
import { Field, Input, Select } from '@/components/ui/Field';
import { EmptyState } from '@/components/ui/EmptyState';
import { useToast } from '@/components/ui/Toast';
import { useAuth } from '@/lib/auth';
import {
  formatCurrency,
  formatDateTime,
  formatDate,
  toUTCFromCompanyTime,
  toCompanyDateTimeLocal,
  getCompanyDateTimeNow,
  getAvailableDispatchResources,
} from '@/lib/utils';
import { useAutoRefresh } from '@/lib/useAutoRefresh';
import { getErrorMessage, isPermissionError } from '@/lib/errorUtils';
import {
  opsApi,
  extractResults,
  type Job,
  type Dispatch,
  type Trip,
} from '@/lib/opsApi';
import {
  masterdataApi,
  type Vehicle,
  type Driver,
  type DriverLookupItem,
} from '@/lib/masterdataApi';

export function DispatchCenter() {
  const navigate = useNavigate();
  const { can } = useAuth();
  const toast = useToast();

  const [readyJobs, setReadyJobs] = useState<Job[]>([]);
  const [activeDispatches, setActiveDispatches] = useState<Dispatch[]>([]);
  const [trips, setTrips] = useState<Trip[]>([]);
  const [vehicles, setVehicles] = useState<Vehicle[]>([]);
  const [drivers, setDrivers] = useState<Array<Driver | DriverLookupItem>>([]);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [isForbidden, setIsForbidden] = useState(false);

  // Plan Dispatch Modal State
  const [selectedJob, setSelectedJob] = useState<Job | null>(null);
  const [vehicleId, setVehicleId] = useState('');
  const [trailerId, setTrailerId] = useState('');
  const [driverId, setDriverId] = useState('');
  const [departureAt, setDepartureAt] = useState('');
  const [etaAt, setEtaAt] = useState('');
  const [modalDirty, setModalDirty] = useState(false);
  const [planError, setPlanError] = useState<string | null>(null);
  const [fieldErrors, setFieldErrors] = useState<Record<string, string>>({});

  const isDepartureInPast = useMemo(() => {
    if (!departureAt) return false;
    const depTime = new Date(departureAt).getTime();
    return !isNaN(depTime) && depTime < Date.now();
  }, [departureAt]);

  const load = useCallback(async (signal?: AbortSignal) => {
    setLoading(true);
    setIsForbidden(false);
    try {
      const [readyRes, dispRes, tripRes, vehRes, drvRes] = await Promise.all([
        opsApi.jobs.list({ status: 'ready', page_size: 100 }, signal),
        opsApi.dispatches.list({ is_active: true, page_size: 100 }, signal),
        opsApi.trips.list({ page_size: 200 }, signal).catch(() => ({ count: 0, results: [] })),
        masterdataApi.vehicles.list({ page_size: 200 }).catch(() => ({ count: 0, results: [] })),
        masterdataApi.drivers.lookup(),
      ]);

      const rJobs = extractResults(readyRes).filter((j) => j.status === 'ready');
      const uniqueJobs = Array.from(new Map(rJobs.map((j) => [j.id, j])).values());
      setReadyJobs(uniqueJobs);
      setActiveDispatches(extractResults(dispRes));
      setTrips(extractResults(tripRes));
      setVehicles(extractResults(vehRes));
      setDrivers(Array.isArray(drvRes) ? drvRes : extractResults(drvRes));
      setError(null);
    } catch (err) {
      if ((err as Error)?.name !== 'AbortError') {
        if (isPermissionError(err)) {
          setIsForbidden(true);
          setError("You don't have access to this area");
        } else {
          setError(getErrorMessage(err, 'Failed to load dispatch data.'));
        }
      }
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    const ctrl = new AbortController();
    load(ctrl.signal);
    return () => ctrl.abort();
  }, [load]);

  // Auto-refresh: 45s interval, pause if plan dispatch modal is open, trigger on window focus
  useAutoRefresh({
    onRefresh: () => load(),
    intervalMs: 45000,
    isPaused: Boolean(selectedJob),
  });

  const tripByDispatchId = useMemo(() => {
    const map = new Map<string, Trip>();
    for (const t of trips) {
      if (t.dispatch) {
        map.set(t.dispatch, t);
      }
    }
    return map;
  }, [trips]);

  const filteredActiveDispatches = useMemo(() => {
    return activeDispatches.filter((d) => {
      if ((d as any).is_active === false) return false;
      if (['planned', 'authorized'].includes(d.status)) return true;
      if (d.status === 'confirmed') {
        const trip = tripByDispatchId.get(d.id);
        // Include confirmed dispatches in active queue until trip has started
        return !trip || ['created', 'dispatched'].includes(trip.status);
      }
      return false;
    });
  }, [activeDispatches, tripByDispatchId]);

  // Unified resource availability using shared helper rule:
  // - Open trips (created, dispatched, started, in_transit, arrived, delivered) block vehicle/trailer/driver
  // - Planned or authorized dispatches block vehicle/trailer/driver
  // - Confirmed dispatches never block on their own (trip status decides)
  // - Prime mover / trailer must have current_status 'available' and not be deleted; driver must be active
  const {
    availablePrimeMovers,
    availableTrailers,
    availableDrivers,
  } = useMemo(() => {
    return getAvailableDispatchResources({
      vehicles,
      drivers,
      trips,
      dispatches: activeDispatches,
    });
  }, [vehicles, drivers, trips, activeDispatches]);

  function openPlanModal(job: Job) {
    setSelectedJob(job);
    setVehicleId('');
    setTrailerId('');
    setDriverId('');

    // Pre-populate departure time in company timezone
    if (job.scheduled_pickup_at) {
      setDepartureAt(toCompanyDateTimeLocal(job.scheduled_pickup_at));
    } else {
      setDepartureAt(getCompanyDateTimeNow(1));
    }

    if (job.scheduled_delivery_at) {
      setEtaAt(toCompanyDateTimeLocal(job.scheduled_delivery_at));
    } else {
      setEtaAt(getCompanyDateTimeNow(7));
    }

    setModalDirty(false);
    setPlanError(null);
    setFieldErrors({});
  }

  const handleSelectVehicle = async (vId: string) => {
    setVehicleId(vId);
    setModalDirty(true);
    setFieldErrors((prev) => {
      const copy = { ...prev };
      delete copy.vehicleId;
      return copy;
    });

    if (!vId) {
      setTrailerId('');
      return;
    }

    try {
      const attRes = await masterdataApi.vehicleAttachments.list({ prime_mover_id: vId });
      const atts = extractResults(attRes);
      const activeAtt = atts.find(
        (a) => !a.detached_at && (a.prime_mover === vId || (a as any).prime_mover_id === vId)
      );
      if (activeAtt?.trailer) {
        setTrailerId(activeAtt.trailer);
      }
      // Note (#2): Driver stays strictly manual (no auto-selection)
    } catch {
      // Graceful fallback if attachment lookup fails
    }
  };

  async function handlePlanDispatch() {
    if (!selectedJob) return;

    const newErrors: Record<string, string> = {};
    if (!vehicleId) {
      newErrors.vehicleId =
        availablePrimeMovers.length === 0
          ? 'No available prime movers'
          : 'Please select a prime mover vehicle.';
    }
    if (!departureAt) {
      newErrors.departureAt = 'Planned departure date & time is required.';
    }

    if (Object.keys(newErrors).length > 0) {
      setFieldErrors(newErrors);
      setPlanError('Please fill in all required fields highlighted in red (#4).');
      return;
    }

    setBusy(true);
    setPlanError(null);
    try {
      await opsApi.dispatches.plan({
        job_id: selectedJob.id,
        vehicle_id: vehicleId,
        planned_departure_at: toUTCFromCompanyTime(departureAt),
        trailer_id: trailerId || null,
        driver_id: driverId || null,
        eta_at: etaAt ? toUTCFromCompanyTime(etaAt) : null,
      });

      toast({
        type: 'success',
        title: 'Dispatch planned',
        description: `Resources allocated for job ${selectedJob.job_no}.`,
      });

      setSelectedJob(null);
      setModalDirty(false);
      await load();
    } catch (err) {
      setPlanError(getErrorMessage(err, 'Failed to plan dispatch.'));
    } finally {
      setBusy(false);
    }
  }

  async function handleConfirmDispatch(disp: Dispatch) {
    if (!can('dispatch:write')) return;
    setBusy(true);
    try {
      const trip = await opsApi.dispatches.confirm(disp.id);
      toast({
        type: 'success',
        title: 'Dispatch confirmed!',
        description: `Trip ${trip.trip_no} generated and resources set to on-trip.`,
      });
      await load();
      navigate(`/app/trips/${trip.id}`);
    } catch (err) {
      toast({
        type: 'error',
        title: 'Could not confirm dispatch',
        description: getErrorMessage(err),
      });
    } finally {
      setBusy(false);
    }
  }

  async function handleCancelDispatch(disp: Dispatch) {
    if (!can('dispatch:write')) return;
    const reason = window.prompt('Reason for cancelling this dispatch:');
    if (reason === null) return;

    setBusy(true);
    try {
      await opsApi.dispatches.cancel(disp.id, { reason: reason || 'Cancelled by dispatcher' });
      toast({
        type: 'success',
        title: 'Dispatch cancelled',
        description: `Dispatch for ${disp.job_no} has been cancelled.`,
      });
      await load();
    } catch (err) {
      toast({
        type: 'error',
        title: 'Could not cancel dispatch',
        description: getErrorMessage(err),
      });
    } finally {
      setBusy(false);
    }
  }

  if (isForbidden) {
    return (
      <div className="space-y-6">
        <PageHeader
          title="Dispatch Center"
          description="Allocate prime movers, trailers, and drivers to verified freight jobs and confirm departures."
          breadcrumbs={[{ label: 'Operations' }, { label: 'Dispatch' }, { label: 'Access Denied' }]}
        />
        <div className="p-10">
          <EmptyState
            title="You don't have access to this area"
            description="You do not have permission to view dispatch center. Ask an administrator to grant the required permission."
          />
        </div>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <PageHeader
        title="Dispatch Center"
        description="Allocate prime movers, trailers, and drivers to verified freight jobs and confirm departures."
        breadcrumbs={[{ label: 'Operations' }, { label: 'Dispatch' }]}
        actions={
          <Button variant="secondary" size="sm" icon={RotateCcw} onClick={() => load()}>
            Refresh
          </Button>
        }
      />

      {error && <Card className="p-4 text-sm text-rose-700 bg-rose-50 border-rose-200">{error}</Card>}

      {/* Stats bar */}
      <div className="grid grid-cols-2 gap-4 sm:grid-cols-3 lg:grid-cols-5">
        <Card className="px-4 py-3.5">
          <p className="text-xs font-medium text-slate-500">Jobs Ready for Assignment</p>
          <p className="mt-1 font-display text-2xl font-bold text-amber-600">
            {readyJobs.length}
          </p>
        </Card>
        <Card className="px-4 py-3.5">
          <p className="text-xs font-medium text-slate-500">Active Dispatches</p>
          <p className="mt-1 font-display text-2xl font-bold text-brand-800">
            {filteredActiveDispatches.length}
          </p>
        </Card>
        <Card className="px-4 py-3.5">
          <p className="text-xs font-medium text-slate-500">Available Prime Movers</p>
          <p className="mt-1 font-display text-2xl font-bold text-emerald-600">
            {availablePrimeMovers.length}
          </p>
        </Card>
        <Card className="px-4 py-3.5">
          <p className="text-xs font-medium text-slate-500">Available Trailers</p>
          <p className="mt-1 font-display text-2xl font-bold text-teal-600">
            {availableTrailers.length}
          </p>
        </Card>
        <Card className="px-4 py-3.5">
          <p className="text-xs font-medium text-slate-500">Available Drivers</p>
          <p className="mt-1 font-display text-2xl font-bold text-sky-600">
            {availableDrivers.length}
          </p>
        </Card>
      </div>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
        {/* Left: Ready Jobs Queue */}
        <div className="lg:col-span-6 space-y-4">
          <div className="flex items-center justify-between">
            <div>
              <h2 className="font-display text-base font-semibold text-brand-950">
                Jobs Ready for Assignment ({readyJobs.length})
              </h2>
              <p className="text-xs text-slate-500">Jobs awaiting vehicle, trailer, and driver planning.</p>
            </div>
          </div>

          <div className="space-y-3">
            {readyJobs.map((job) => (
              <Card
                key={job.id}
                className="p-4 transition-all hover:border-brand-200 hover:shadow-card"
              >
                <div className="flex items-start justify-between">
                  <div>
                    <div className="flex items-center gap-2">
                      <span className="font-bold text-brand-900 text-sm">{job.job_no}</span>
                      <StatusBadge status={job.status} />
                    </div>
                    <p className="mt-1 font-medium text-slate-800 text-xs">{job.customer_name}</p>
                  </div>
                  <span className="font-mono font-bold text-brand-900 text-xs">
                    {formatCurrency(Number(job.total_charges || 0))}
                  </span>
                </div>

                <div className="mt-3 flex items-center gap-1.5 text-xs text-slate-600">
                  <MapPin size={12} className="shrink-0 text-slate-400" />
                  <span className="truncate">
                    {job.pickup_location_name} → {job.delivery_location_name}
                  </span>
                </div>

                <div className="mt-3 flex items-center justify-between border-t border-slate-100 pt-3 text-xs">
                  <div className="text-slate-400 text-[11px] flex items-center gap-1">
                    <Calendar size={12} />
                    {job.scheduled_pickup_at ? formatDate(job.scheduled_pickup_at, 'short') : 'No pickup date'}
                  </div>

                  {can('dispatch:write') && (
                    <Button
                      variant="primary"
                      size="xs"
                      icon={Send}
                      onClick={() => openPlanModal(job)}
                    >
                      Plan Dispatch
                    </Button>
                  )}
                </div>
              </Card>
            ))}

            {readyJobs.length === 0 && !loading && (
              <Card className="p-8">
                <EmptyState
                  title="No ready jobs"
                  description="When an RRR is approved, mark the job as ready to assign fleet resources."
                />
              </Card>
            )}
          </div>
        </div>

        {/* Right: Active Dispatches Queue */}
        <div className="lg:col-span-6 space-y-4">
          <div className="flex items-center justify-between">
            <div>
              <h2 className="font-display text-base font-semibold text-brand-950">
                Active Dispatches ({filteredActiveDispatches.length})
              </h2>
              <p className="text-xs text-slate-500">Planned and authorized resource dispatches ready for departure.</p>
            </div>
          </div>

          <div className="space-y-3">
            {filteredActiveDispatches.map((disp) => (
              <Card
                key={disp.id}
                className="p-4 border-l-4 border-l-brand-600 space-y-3"
              >
                <div className="flex items-start justify-between">
                  <div>
                    <div className="flex items-center gap-2">
                      <span className="font-bold text-brand-900 text-sm">Job {disp.job_no}</span>
                      <StatusBadge status={disp.status} />
                    </div>
                    <p className="mt-0.5 text-xs text-slate-500">
                      Planned Departure: {formatDateTime(disp.planned_departure_at)}
                    </p>
                  </div>
                </div>

                {/* Resource chips */}
                <div className="grid grid-cols-3 gap-2 rounded-lg bg-slate-50 p-2.5 text-xs">
                  <div>
                    <span className="text-[10.5px] text-slate-400 block font-medium">Prime Mover</span>
                    <span className="font-semibold text-brand-950 flex items-center gap-1 mt-0.5">
                      <Truck size={12} className="text-brand-700" /> {disp.vehicle_unit_no}
                    </span>
                  </div>
                  <div>
                    <span className="text-[10.5px] text-slate-400 block font-medium">Trailer</span>
                    <span className="font-semibold text-slate-700 mt-0.5 block truncate">
                      {disp.trailer_unit_no || 'None'}
                    </span>
                  </div>
                  <div>
                    <span className="text-[10.5px] text-slate-400 block font-medium">Driver</span>
                    <span className="font-semibold text-slate-800 flex items-center gap-1 mt-0.5 truncate">
                      <UserRound size={12} className="text-slate-500 shrink-0" />{' '}
                      {disp.driver_name || 'None'}
                    </span>
                  </div>
                </div>

                {/* Actions */}
                <div className="flex items-center justify-between border-t border-slate-100 pt-3">
                  <div className="text-[11px] text-slate-400">
                    ETA: {disp.eta_at ? formatDateTime(disp.eta_at) : 'Not specified'}
                  </div>

                  {disp.status === 'confirmed' ? (
                    (() => {
                      const trip = tripByDispatchId.get(disp.id);
                      return trip ? (
                        <Button
                          variant="outline"
                          size="xs"
                          onClick={() => navigate(`/app/trips/${trip.id}`)}
                        >
                          View trip {trip.trip_no}
                        </Button>
                      ) : (
                        <span className="text-xs text-slate-500 font-medium">Trip confirmed</span>
                      );
                    })()
                  ) : (
                    can('dispatch:write') && (
                      <div className="flex items-center gap-2">
                        <Button
                          variant="outline"
                          size="xs"
                          icon={XCircle}
                          disabled={busy}
                          onClick={() => handleCancelDispatch(disp)}
                        >
                          Cancel
                        </Button>
                        <Button
                          variant="primary"
                          size="xs"
                          icon={CheckCircle2}
                          disabled={busy}
                          onClick={() => handleConfirmDispatch(disp)}
                        >
                          Confirm Dispatch
                        </Button>
                      </div>
                    )
                  )}
                </div>
              </Card>
            ))}

            {filteredActiveDispatches.length === 0 && !loading && (
              <Card className="p-8">
                <EmptyState
                  title="No active dispatches"
                  description="Plan dispatch on ready jobs from the queue on the left to allocate fleet resources."
                />
              </Card>
            )}
          </div>
        </div>
      </div>

      {/* Plan Dispatch Modal */}
      <Modal
        open={Boolean(selectedJob)}
        onClose={() => setSelectedJob(null)}
        title={
          <div className="flex items-center gap-2">
            <span>Plan Dispatch for Job {selectedJob?.job_no}</span>
          </div>
        }
        subtitle={`${selectedJob?.customer_name} • ${selectedJob?.pickup_location_name} → ${selectedJob?.delivery_location_name}`}
        dirty={modalDirty}
        footer={
          <div className="flex items-center gap-2">
            <Button variant="secondary" size="sm" onClick={() => setSelectedJob(null)}>
              Cancel
            </Button>
            <Button
              variant="primary"
              size="sm"
              icon={Send}
              disabled={busy || availablePrimeMovers.length === 0}
              onClick={handlePlanDispatch}
            >
              Allocate & Plan
            </Button>
          </div>
        }
      >
        {planError && (
          <div className="mb-4 rounded-lg bg-rose-50 p-3 text-xs font-medium text-rose-700 border border-rose-200 flex items-start gap-2">
            <AlertTriangle size={15} className="shrink-0 text-rose-600 mt-0.5" />
            <span>{planError}</span>
          </div>
        )}

        {isDepartureInPast && (
          <div className="mb-4 rounded-lg border border-amber-200 bg-amber-50 p-2.5 text-xs text-amber-900 flex items-center gap-2">
            <AlertTriangle size={15} className="shrink-0 text-amber-600" />
            <span>Planned departure is in the past.</span>
          </div>
        )}

        <div className="space-y-4 text-xs">
          <Field
            label="Prime Mover Vehicle"
            required
            hint={
              availablePrimeMovers.length === 0
                ? undefined
                : 'Only available prime mover trucks with no open trip and no active dispatch are eligible.'
            }
            error={fieldErrors.vehicleId || (availablePrimeMovers.length === 0 ? 'No available prime movers' : undefined)}
          >
            <Select
              value={vehicleId}
              disabled={availablePrimeMovers.length === 0}
              emptyHint={{ entityName: 'Prime Movers', createHref: '/app/fleet/vehicles', hasPermission: can('fleet:write') }}
              onChange={(e) => {
                void handleSelectVehicle(e.target.value);
              }}
              options={
                availablePrimeMovers.length === 0
                  ? [{ label: 'No available prime movers', value: '' }]
                  : [
                      { label: 'Select available prime mover...', value: '' },
                      ...availablePrimeMovers.map((v) => ({
                        label: `${v.unit_no} (${v.registration_no}) • ${v.manufacturer || ''} ${v.model || ''}`,
                        value: v.id,
                      })),
                    ]
              }
            />
          </Field>

          <Field
            label="Trailer / Container (Optional)"
            hint={
              availableTrailers.length === 0 && !trailerId
                ? 'No available trailers'
                : 'Auto-selected from attached trailer (editable).'
            }
          >
            <Select
              value={trailerId}
              disabled={availableTrailers.length === 0 && !trailerId}
              emptyHint={{ entityName: 'Trailers', createHref: '/app/fleet/vehicles', hasPermission: can('fleet:write') }}
              onChange={(e) => {
                setTrailerId(e.target.value);
                setModalDirty(true);
              }}
              options={[
                { label: 'None / Not applicable', value: '' },
                ...Array.from(
                  new Map([
                    ...availableTrailers.map((t) => [t.id, t] as const),
                    ...(trailerId && vehicles.find((v) => v.id === trailerId)
                      ? ([[trailerId, vehicles.find((v) => v.id === trailerId)!]] as const)
                      : []),
                  ]).values()
                ).map((t) => ({
                  label: `${t.unit_no} (${t.registration_no || (t as any).vehicle_type_name || t.vehicle_type_code || 'Trailer'})`,
                  value: t.id,
                })),
              ]}
            />
          </Field>

          <Field
            label="Driver"
            hint={
              availableDrivers.length === 0
                ? 'No available drivers'
                : 'Active drivers with no open trip and no active dispatch (manual selection).'
            }
          >
            <Select
              value={driverId}
              disabled={availableDrivers.length === 0}
              emptyHint={{ entityName: 'Drivers', createHref: '/app/fleet/drivers', hasPermission: can('drivers:write') }}
              onChange={(e) => {
                setDriverId(e.target.value);
                setModalDirty(true);
              }}
              options={
                availableDrivers.length === 0
                  ? [{ label: 'No available drivers', value: '' }]
                  : [
                      { label: 'Select active driver...', value: '' },
                      ...availableDrivers.map((d) => ({
                        label: `${d.full_name} (${(d as unknown as Record<string, unknown>).license_no || d.employee_code})`,
                        value: d.id,
                      })),
                    ]
              }
            />
          </Field>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 pt-1">
            <Field label="Planned Departure Date & Time" required error={fieldErrors.departureAt}>
              <Input
                type="datetime-local"
                value={departureAt}
                onChange={(e) => {
                  setDepartureAt(e.target.value);
                  setModalDirty(true);
                  setFieldErrors((prev) => {
                    const copy = { ...prev };
                    delete copy.departureAt;
                    return copy;
                  });
                }}
              />
            </Field>

            <Field label="Estimated Time of Arrival (ETA)">
              <Input
                type="datetime-local"
                value={etaAt}
                onChange={(e) => {
                  setEtaAt(e.target.value);
                  setModalDirty(true);
                }}
              />
            </Field>
          </div>
        </div>
      </Modal>
    </div>
  );
}
