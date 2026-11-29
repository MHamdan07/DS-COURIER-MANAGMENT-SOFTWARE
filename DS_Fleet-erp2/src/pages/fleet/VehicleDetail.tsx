import { useEffect, useMemo, useState } from 'react';
import { useNavigate, useParams, Link } from 'react-router-dom';
import {
  Truck,
  Gauge,
  Calendar,
  UserRound,
  Link as LinkIcon,
  Unlink,
  Edit2,
  Clock,
  ArrowLeft,
} from 'lucide-react';
import { MapContainer, TileLayer, Marker, Polyline } from 'react-leaflet';
import { PageHeader } from '@/components/layout/PageHeader';
import { Card, CardBody } from '@/components/ui/Card';
import { Button } from '@/components/ui/Button';
import { StatusBadge, Badge } from '@/components/ui/Badge';
import { Tabs } from '@/components/ui/Tabs';
import { EmptyState } from '@/components/ui/EmptyState';
import { Modal } from '@/components/ui/Modal';
import { Field, Input, Select } from '@/components/ui/Field';
import { useToast } from '@/components/ui/Toast';
import { useAuth } from '@/lib/auth';
import { formatDate, formatDateTime, formatPeriodLabel, getCompanyToday } from '@/lib/format';
import {
  masterdataApi,
  extractResults,
  type Vehicle,
  type VehicleAttachment,
  type DriverAssignment,
} from '@/lib/masterdataApi';
import { VehicleModal } from './components/NewVehicleModal';
import { extractFieldErrors } from '@/lib/errorUtils';
import { formatCurrency } from '@/lib/utils';
import {
  maintenanceApi,
  type MaintenanceJob,
  type MaintenanceSchedule,
  type Tyre,
  type TyreFitment,
  type VehicleAssetBook,
  type DepreciationEntry,
  type PaginatedResponse,
} from '@/lib/maintenanceApi';
import {
  trackingApi,
  type TelemetryPoint,
  type DeviceStatus,
} from '@/lib/trackingApi';
import { opsApi, type Trip } from '@/lib/opsApi';
import { costsApi, type FuelTransaction, type Expense } from '@/lib/costsApi';
import { analyticsApi, type VehiclePnLRow } from '@/lib/analyticsApi';

export function VehicleDetail() {
  const { id = '' } = useParams();
  const navigate = useNavigate();
  const { can, currentCompany } = useAuth();

  const toast = useToast();

  const [tab, setTab] = useState<
    | 'overview'
    | 'trips'
    | 'fuel'
    | 'expenses'
    | 'pnl'
    | 'maintenance_jobs'
    | 'pm_schedules'
    | 'tyres'
    | 'asset_book'
    | 'tracking'
    | 'attachments'
    | 'odometer_history'
  >('overview');
  const [vehicle, setVehicle] = useState<Vehicle | null>(null);
  const [activeDriver, setActiveDriver] = useState<DriverAssignment | null>(null);
  const [attachments, setAttachments] = useState<VehicleAttachment[]>([]);
  const [trips, setTrips] = useState<Trip[]>([]);
  const [fuelTransactions, setFuelTransactions] = useState<FuelTransaction[]>([]);
  const [expenses, setExpenses] = useState<Expense[]>([]);
  const [pnlRows, setPnlRows] = useState<VehiclePnLRow[]>([]);
  const [maintenanceJobs, setMaintenanceJobs] = useState<MaintenanceJob[]>([]);
  const [schedules, setSchedules] = useState<MaintenanceSchedule[]>([]);
  const [fittedTyres, setFittedTyres] = useState<TyreFitment[]>([]);
  const [allTyres, setAllTyres] = useState<Tyre[]>([]);
  const [assetBook, setAssetBook] = useState<VehicleAssetBook | null>(null);
  const [deprecEntries, setDeprecEntries] = useState<DepreciationEntry[]>([]);
  const [telemetryPoints, setTelemetryPoints] = useState<TelemetryPoint[]>([]);
  const [deviceStatus, setDeviceStatus] = useState<DeviceStatus | null>(null);
  const [loadingTelemetry, setLoadingTelemetry] = useState(false);
  const [loading, setLoading] = useState(true);
  const [odometerHistory, setOdometerHistory] = useState<
    Array<{
      date: string;
      odometer_km: number;
      source: string;
      user?: string;
      notes?: string;
    }>
  >([]);

  // Modals state
  const [showEdit, setShowEdit] = useState(false);
  const [showOdometerModal, setShowOdometerModal] = useState(false);
  const [newOdometer, setNewOdometer] = useState('');
  const [updatingOdometer, setUpdatingOdometer] = useState(false);
  const [odometerError, setOdometerError] = useState('');
  const [odometerReason, setOdometerReason] = useState('');

  const [showAttachModal, setShowAttachModal] = useState(false);
  const [availableTrailers, setAvailableTrailers] = useState<Vehicle[]>([]);
  const [selectedTrailerId, setSelectedTrailerId] = useState('');
  const [attachReason, setAttachReason] = useState('');
  const [attaching, setAttaching] = useState(false);
  const [attachError, setAttachError] = useState('');

  const [showStatusModal, setShowStatusModal] = useState(false);
  const [newStatus, setNewStatus] = useState('');
  const [updatingStatus, setUpdatingStatus] = useState(false);

  const [showRunDeprecModal, setShowRunDeprecModal] = useState(false);
  const [financialPeriods, setFinancialPeriods] = useState<{ id: string; period_no?: string; name?: string; status?: string }[]>([]);
  const [selectedPeriodId, setSelectedPeriodId] = useState('');
  const [runningDeprec, setRunningDeprec] = useState(false);
  const [deprecError, setDeprecError] = useState('');

  const handleOpenRunDeprec = async () => {
    setShowRunDeprecModal(true);
    setDeprecError('');
    if (financialPeriods.length === 0) {
      try {
        const pRes = await costsApi.financialPeriods.list({ page_size: 50 });
        const periods = (pRes as any).results || [];
        setFinancialPeriods(periods);
        if (periods.length > 0) setSelectedPeriodId(periods[0].id);
      } catch {
        // ignore
      }
    }
  };

  const fetchDepreciationEntries = async (bookId: string) => {
    try {
      const depRes = await maintenanceApi.depreciationEntries.list({ asset_book: bookId, page_size: 50 });
      setDeprecEntries(depRes.results || []);
    } catch {
      setDeprecEntries([]);
    }
  };

  const handleExecuteDepreciation = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!vehicle?.company || !selectedPeriodId) {
      setDeprecError('Company and Financial Period are required.');
      return;
    }
    setRunningDeprec(true);
    setDeprecError('');
    try {
      const res = await maintenanceApi.assetBooks.runDepreciation(vehicle.company, selectedPeriodId);
      toast({
        type: 'success',
        title: 'Depreciation run complete',
        description:
          res.depreciation_entries_created > 0
            ? `Created ${res.depreciation_entries_created} depreciation entry/entries`
            : 'Depreciation run completed successfully.',
      });
      if (assetBook) {
        await fetchDepreciationEntries(assetBook.id);
      }
      setShowRunDeprecModal(false);
    } catch (err: any) {
      setDeprecError(err?.message || 'Failed to execute depreciation run.');
    } finally {
      setRunningDeprec(false);
    }
  };

  // Register Asset Modal state
  const [showRegisterAssetModal, setShowRegisterAssetModal] = useState(false);
  const [assetAcquisitionCost, setAssetAcquisitionCost] = useState('');
  const [assetAcquisitionDate, setAssetAcquisitionDate] = useState(() => getCompanyToday());
  const [assetUsefulLifeMonths, setAssetUsefulLifeMonths] = useState('60');
  const [assetResidualValue, setAssetResidualValue] = useState('0');
  const [assetDeprecMethod, setAssetDeprecMethod] = useState<'straight_line'>('straight_line');
  const [registeringAsset, setRegisteringAsset] = useState(false);
  const [registerAssetError, setRegisterAssetError] = useState('');

  // Dispose Modal state
  const [showDisposeModal, setShowDisposeModal] = useState(false);
  const [disposalDate, setDisposalDate] = useState(() => getCompanyToday());
  const [disposalValue, setDisposalValue] = useState('0');
  const [disposalReason, setDisposalReason] = useState('');
  const [disposing, setDisposing] = useState(false);
  const [disposeError, setDisposeError] = useState('');

  const accumulatedDepreciation = useMemo(() => {
    return deprecEntries.reduce((sum, d) => sum + parseFloat(d.amount || '0'), 0);
  }, [deprecEntries]);

  const currentNbv = useMemo(() => {
    if (!assetBook) return 0;
    if (deprecEntries.length > 0) {
      return parseFloat(deprecEntries[deprecEntries.length - 1].book_value || '0');
    }
    return Math.max(0, parseFloat(assetBook.acquisition_cost || '0') - accumulatedDepreciation);
  }, [assetBook, deprecEntries, accumulatedDepreciation]);

  const handleOpenRegisterAsset = () => {
    setAssetAcquisitionCost('');
    setAssetAcquisitionDate(getCompanyToday());
    setAssetUsefulLifeMonths('60');
    setAssetResidualValue('0');
    setAssetDeprecMethod('straight_line');
    setRegisterAssetError('');
    setShowRegisterAssetModal(true);
  };

  const handleRegisterAsset = async (e: React.FormEvent) => {
    e.preventDefault();
    const cost = parseFloat(assetAcquisitionCost);
    if (isNaN(cost) || cost < 0) {
      setRegisterAssetError('Enter a valid capitalized acquisition cost (>= 0).');
      return;
    }
    const usefulLife = parseInt(assetUsefulLifeMonths, 10);
    if (isNaN(usefulLife) || usefulLife <= 0) {
      setRegisterAssetError('Useful life must be a positive number of months.');
      return;
    }
    const residual = parseFloat(assetResidualValue || '0');
    if (isNaN(residual) || residual < 0 || residual > cost) {
      setRegisterAssetError('Salvage/residual value must be between 0 and acquisition cost.');
      return;
    }
    if (!assetAcquisitionDate) {
      setRegisterAssetError('Acquisition date is required.');
      return;
    }

    setRegisteringAsset(true);
    setRegisterAssetError('');
    try {
      const created = await maintenanceApi.assetBooks.create({
        vehicle: id,
        acquisition_cost: String(cost),
        acquisition_date: assetAcquisitionDate,
        useful_life_months: usefulLife,
        residual_value: String(residual),
        depreciation_method: assetDeprecMethod,
      });
      setAssetBook(created);
      toast({
        type: 'success',
        title: 'Asset Registered',
        description: `Asset book registered for vehicle ${vehicle?.unit_no || ''}.`,
      });
      setShowRegisterAssetModal(false);
      void loadData();
    } catch (err: any) {
      const fieldErrors = extractFieldErrors(err);
      setRegisterAssetError(
        fieldErrors.acquisition_cost ||
        fieldErrors.useful_life_months ||
        fieldErrors.residual_value ||
        fieldErrors.acquisition_date ||
        err?.message ||
        'Failed to register asset.'
      );
    } finally {
      setRegisteringAsset(false);
    }
  };

  const handleOpenDispose = () => {
    setDisposalDate(getCompanyToday());
    setDisposalValue('0');
    setDisposalReason('');
    setDisposeError('');
    setShowDisposeModal(true);
  };

  const handleExecuteDisposal = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!assetBook) return;
    if (!disposalDate) {
      setDisposeError('Disposal date is required.');
      return;
    }
    const val = parseFloat(disposalValue || '0');
    if (isNaN(val) || val < 0) {
      setDisposeError('Enter a valid disposal value (>= 0).');
      return;
    }
    if (!disposalReason.trim()) {
      setDisposeError('Disposal reason is required.');
      return;
    }

    setDisposing(true);
    setDisposeError('');
    try {
      const updated = await maintenanceApi.assetBooks.dispose(assetBook.id, {
        disposal_date: disposalDate,
        disposal_value: val,
        disposal_reason: disposalReason.trim(),
      });
      setAssetBook(updated);
      toast({
        type: 'success',
        title: 'Vehicle Disposed',
        description: `Vehicle asset disposed with value ${formatCurrency(val)}.`,
      });
      setShowDisposeModal(false);
      void loadData();
    } catch (err: any) {
      setDisposeError(err?.message || 'Failed to dispose vehicle.');
    } finally {
      setDisposing(false);
    }
  };


  const loadData = async (_signal?: AbortSignal) => {
    setLoading(true);
    try {
      const v = await masterdataApi.vehicles.get(id);
      setVehicle(v);
      setNewOdometer(v.current_odometer_km || '0');
      setNewStatus(v.current_status || 'available');
    } catch {
      setVehicle(null);
      setLoading(false);
      return;
    }

    // Secondary data fetches must never fail the vehicle profile page
    try {
      // 1. Fetch active driver assignment if user has drivers:read
      if (can('drivers:read')) {
        try {
          const driverRes = await masterdataApi.driverAssignments.list({ vehicle: id });
          const assignments = extractResults(driverRes).filter((a) => a.vehicle === id || (a as any).vehicle_id === id);
          const active = assignments.find((a) => !a.assigned_to) || null;
          setActiveDriver(active);
        } catch {
          setActiveDriver(null);
        }
      } else {
        setActiveDriver(null);
      }

      // 2. Fetch attachment history
      try {
        const attachRes = await masterdataApi.vehicleAttachments.list({ prime_mover_id: id });
        setAttachments(
          extractResults(attachRes).filter(
            (a: any) => a.prime_mover === id || a.prime_mover_id === id || a.trailer === id || a.trailer_id === id,
          ),
        );
      } catch {
        setAttachments([]);
      }

      const emptyPaginated = <T,>(): PaginatedResponse<T> => ({ count: 0, next: null, previous: null, results: [] });

      // 3. Fetch operational 360 data (permission-gated)
      const [tripsRes, fuelRes, expRes, pnlRes] = await Promise.allSettled([
        can('trips:read') ? opsApi.trips.list({ vehicle: id, page_size: 100 }) : Promise.resolve(emptyPaginated<Trip>()),
        can('fuel:read') ? costsApi.fuel.list({ vehicle: id, page_size: 100 }) : Promise.resolve(emptyPaginated<FuelTransaction>()),
        can('expenses:read') ? costsApi.expenses.list({ vehicle: id, page_size: 100 }) : Promise.resolve(emptyPaginated<Expense>()),
        can('finance:read') ? analyticsApi.vehiclePnL.get({ vehicle_id: id }) : Promise.resolve([]),
      ]);
      if (tripsRes.status === 'fulfilled') {
        setTrips(extractResults<Trip>(tripsRes.value as any).filter((t: any) => t.vehicle === id || t.vehicle_id === id));
      }
      if (fuelRes.status === 'fulfilled') {
        const items = extractResults<FuelTransaction>(fuelRes.value as any);
        setFuelTransactions(items.filter((f: any) => f.vehicle === id || f.vehicle_id === id));
      }
      if (expRes.status === 'fulfilled') {
        const items = extractResults<Expense>(expRes.value as any);
        setExpenses(items.filter((e: any) => e.vehicle === id || e.vehicle_id === id));
      }
      if (pnlRes.status === 'fulfilled') {
        const rows = Array.isArray(pnlRes.value) ? pnlRes.value : [];
        setPnlRows(rows.filter((r) => r.vehicle_id === id || !r.vehicle_id || rows.length === 1));
      }

      // 4. Fetch maintenance & fixed asset data (permission-gated)
      const [jobRes, schedRes, fitRes, tyreRes, bookRes] = await Promise.allSettled([
        can('maintenance:read') ? maintenanceApi.jobs.list({ vehicle: id, page_size: 100 }) : Promise.resolve(emptyPaginated<MaintenanceJob>()),
        can('maintenance:read') ? maintenanceApi.schedules.list({ vehicle: id, page_size: 100 }) : Promise.resolve(emptyPaginated<MaintenanceSchedule>()),
        can('tyres:read') ? maintenanceApi.tyreFitments.list({ vehicle: id, page_size: 100 }) : Promise.resolve(emptyPaginated<TyreFitment>()),
        can('tyres:read') ? maintenanceApi.tyres.list({ page_size: 500 }) : Promise.resolve(emptyPaginated<Tyre>()),
        can('assets:read') ? maintenanceApi.assetBooks.list({ vehicle: id, page_size: 1 }) : Promise.resolve(emptyPaginated<VehicleAssetBook>()),
      ]);
      if (jobRes.status === 'fulfilled') {
        setMaintenanceJobs(((jobRes.value as any).results || []).filter((j: any) => j.vehicle === id || j.vehicle_id === id));
      }
      if (schedRes.status === 'fulfilled') {
        setSchedules(((schedRes.value as any).results || []).filter((s: any) => s.vehicle === id || s.vehicle_id === id));
      }
      if (fitRes.status === 'fulfilled') {
        setFittedTyres(((fitRes.value as any).results || []).filter((f: any) => f.vehicle === id || f.vehicle_id === id));
      }
      if (tyreRes.status === 'fulfilled') setAllTyres((tyreRes.value as any).results || []);
      if (can('assets:read') && bookRes.status === 'fulfilled' && (bookRes.value as any)?.results?.length) {
        const ab = (bookRes.value as any).results[0];
        setAssetBook(ab);
        await fetchDepreciationEntries(ab.id);
      } else {
        setAssetBook(null);
        setDeprecEntries([]);
      }

      try {
        const odoRes = await masterdataApi.vehicles.odometerHistory(id);
        setOdometerHistory(Array.isArray(odoRes) ? odoRes : []);
      } catch {
        setOdometerHistory([]);
      }
    } catch {
      // Non-fatal secondary fetch failure
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    if (id) {
      trackingApi.deviceStatus.list({ vehicle_id: id }).then((res) => {
        if (res.results && res.results.length > 0) setDeviceStatus(res.results[0]);
      }).catch(() => {});
    }
  }, [id]);

  useEffect(() => {
    const validTabIds = [
      'overview',
      'odometer_history',
      ...(can('trips:read') ? ['trips'] : []),
      ...(can('fuel:read') ? ['fuel'] : []),
      ...(can('expenses:read') ? ['expenses'] : []),
      ...(can('finance:read') ? ['pnl'] : []),
      ...(can('maintenance:read') ? ['maintenance_jobs', 'pm_schedules'] : []),
      ...(can('tyres:read') ? ['tyres'] : []),
      ...(can('assets:read') ? ['asset_book'] : []),
      ...(can('tracking:read') ? ['tracking'] : []),
      ...(can('fleet:read') ? ['attachments'] : []),
    ];
    if (!validTabIds.includes(tab)) {
      setTab('overview');
    }
  }, [tab, can]);

  useEffect(() => {
    if (tab === 'tracking' && id) {
      setLoadingTelemetry(true);
      trackingApi.routeHistory
        .get({ vehicle_id: id })
        .then((pts) => setTelemetryPoints(Array.isArray(pts) ? pts : []))
        .catch(() => setTelemetryPoints([]))
        .finally(() => setLoadingTelemetry(false));
    }
  }, [tab, id]);

  useEffect(() => {
    const ctrl = new AbortController();
    void loadData(ctrl.signal);
    return () => ctrl.abort();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [id]);

  const activeAttachment = attachments.find((a) => !a.detached_at);

  const handleUpdateOdometer = async (e: React.FormEvent) => {
    e.preventDefault();
    const km = parseFloat(newOdometer);
    if (isNaN(km) || km < 0) {
      setOdometerError('Enter a valid non-negative number');
      return;
    }
    const currentKm = vehicle?.current_odometer_km ? parseFloat(vehicle.current_odometer_km) : 0;
    if (km < currentKm) {
      setOdometerError(`New odometer must be >= current reading (${currentKm.toLocaleString()} km)`);
      return;
    }
    if (!odometerReason.trim()) {
      setOdometerError('A reason for the odometer update is required.');
      return;
    }

    setUpdatingOdometer(true);
    setOdometerError('');
    try {
      const updated = await masterdataApi.vehicles.updateOdometer(id, {
        new_odometer_km: km,
        reason: odometerReason.trim(),
      });
      setVehicle(updated);
      masterdataApi.vehicles.odometerHistory(id)
        .then((res) => setOdometerHistory(Array.isArray(res) ? res : []))
        .catch(() => {});
      toast({ type: 'success', title: 'Odometer updated', description: `${km.toLocaleString()} km` });
      setShowOdometerModal(false);
      setOdometerReason('');
    } catch (err) {
      const errors = extractFieldErrors(err);
      setOdometerError(errors.new_odometer_km || errors.reason || (err instanceof Error ? err.message : 'Update failed'));
    } finally {
      setUpdatingOdometer(false);
    }
  };

  const openAttachModal = async () => {
    setAttachError('');
    setSelectedTrailerId('');
    setAttachReason('');
    try {
      const [vehRes, attachRes, typesRes] = await Promise.all([
        masterdataApi.vehicles.list({ page_size: 500 }),
        masterdataApi.vehicleAttachments.list(),
        masterdataApi.vehicleTypes.list(),
      ]);

      const allVehicles = extractResults(vehRes);
      const allAttachments = extractResults(attachRes);
      const allTypes = extractResults(typesRes);

      const typeCategoryMap = new Map<string, string>();
      for (const t of allTypes) {
        typeCategoryMap.set(t.id, t.category);
      }

      // Active attachments: where detached_at is null
      const activeAttachedTrailerIds = new Set(
        allAttachments.filter((a) => !a.detached_at).map((a) => a.trailer),
      );

      // Criteria:
      // 1. Not this prime mover itself
      // 2. Same company: v.company === vehicle.company
      // 3. Category is trailer or container
      // 4. Not deleted
      // 5. Not currently attached to another prime mover
      const trailers = allVehicles.filter((v) => {
        if (v.id === id) return false;
        if (vehicle && v.company !== vehicle.company) return false;
        const cat = v.vehicle_type_category || typeCategoryMap.get(v.vehicle_type);
        if (cat !== 'trailer' && cat !== 'container') return false;
        if ((v as any).is_deleted || (v as any).deleted_at) return false;
        if (activeAttachedTrailerIds.has(v.id)) return false;
        return true;
      });

      setAvailableTrailers(trailers);
      if (trailers.length > 0) {
        setSelectedTrailerId(trailers[0].id);
      }
      setShowAttachModal(true);
    } catch (err) {
      toast({ type: 'error', title: 'Could not load trailers', description: err instanceof Error ? err.message : '' });
    }
  };

  const isAttachDirty = Boolean(attachReason.trim());
  const handleCloseAttachModal = () => {
    if (isAttachDirty && !window.confirm('Discard changes?')) return;
    setShowAttachModal(false);
  };

  const isOdometerDirty = newOdometer !== (vehicle?.current_odometer_km || '0');
  const handleCloseOdometerModal = () => {
    if (isOdometerDirty && !window.confirm('Discard changes?')) return;
    setShowOdometerModal(false);
  };

  const isStatusDirty = newStatus !== (vehicle?.current_status || 'available');
  const handleCloseStatusModal = () => {
    if (isStatusDirty && !window.confirm('Discard changes?')) return;
    setShowStatusModal(false);
  };

  const handleAttachTrailer = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedTrailerId) {
      setAttachError('Select a trailer to attach');
      return;
    }
    setAttaching(true);
    setAttachError('');
    try {
      await masterdataApi.vehicles.attachTrailer(id, {
        trailer_id: selectedTrailerId,
        change_type: 'attach',
        reason: attachReason.trim() || undefined,
      });
      toast({ type: 'success', title: 'Trailer attached successfully' });
      setShowAttachModal(false);
      void loadData();
    } catch (err) {
      const errors = extractFieldErrors(err);
      setAttachError(errors.trailer_id || errors.reason || (err instanceof Error ? err.message : 'Attach failed'));
    } finally {
      setAttaching(false);
    }
  };

  const handleDetachTrailer = async () => {
    if (!window.confirm('Are you sure you want to detach the current trailer?')) return;
    try {
      await masterdataApi.vehicles.detachTrailer(id);
      toast({ type: 'success', title: 'Trailer detached' });
      void loadData();
    } catch (err) {
      toast({ type: 'error', title: 'Could not detach trailer', description: err instanceof Error ? err.message : '' });
    }
  };

  const handleUpdateStatus = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newStatus) return;
    setUpdatingStatus(true);
    try {
      const updated = await masterdataApi.vehicles.updateStatus(id, { new_status: newStatus });
      setVehicle(updated);
      toast({ type: 'success', title: 'Vehicle status updated', description: newStatus });
      setShowStatusModal(false);
    } catch (err) {
      toast({ type: 'error', title: 'Could not update status', description: err instanceof Error ? err.message : '' });
    } finally {
      setUpdatingStatus(false);
    }
  };

  if (loading) {
    return <div className="p-10 text-center text-sm text-slate-400">Loading vehicle details...</div>;
  }

  if (!vehicle) {
    return (
      <div>
        <PageHeader
          title="Vehicle Not Found"
          breadcrumbs={[{ label: 'Fleet' }, { label: 'Vehicles', to: '/app/fleet/vehicles' }]}
        />
        <Card>
          <EmptyState
            title="Vehicle not found"
            description="The requested vehicle does not exist or you do not have permission to view it."
            action={
              <Button variant="outline" size="sm" icon={ArrowLeft} onClick={() => navigate('/app/fleet/vehicles')}>
                Back to Vehicles
              </Button>
            }
          />
        </Card>
      </div>
    );
  }

  return (
    <div>
      <PageHeader
        title={`${vehicle.unit_no} — ${vehicle.registration_no}`}
        description={`${[vehicle.manufacturer, vehicle.model].filter(Boolean).join(' ') || vehicle.vehicle_type_code}${
          vehicle.year ? ` (${vehicle.year})` : ''
        } · Branch: ${vehicle.home_branch_code || '—'}`}
        breadcrumbs={[
          { label: 'Fleet' },
          { label: 'Vehicles', to: '/app/fleet/vehicles' },
          { label: vehicle.unit_no },
        ]}
        actions={
          <div className="flex flex-wrap items-center gap-2">
            <StatusBadge status={vehicle.current_status || 'available'} />
            {can('fleet:write') && (
              <>
                <Button
                  variant="outline"
                  size="sm"
                  onClick={() => setShowStatusModal(true)}
                >
                  Change Status
                </Button>
                <Button
                  variant="outline"
                  size="sm"
                  icon={Gauge}
                  onClick={() => setShowOdometerModal(true)}
                >
                  Update Odometer
                </Button>
                <Button
                  variant="outline"
                  size="sm"
                  icon={Edit2}
                  onClick={() => setShowEdit(true)}
                >
                  Edit Vehicle
                </Button>
              </>
            )}
          </div>
        }
      />

      {/* KPI Cards */}
      <div className="mb-5 grid grid-cols-2 gap-4 lg:grid-cols-4">
        <Card className="px-4 py-3.5">
          <p className="text-xs font-medium text-slate-500">Current Odometer</p>
          <p className="mt-1 font-display text-xl font-bold text-brand-950">
            {vehicle.current_odometer_km
              ? `${Number(vehicle.current_odometer_km).toLocaleString()} km`
              : '0 km'}
          </p>
        </Card>
        <Card className="px-4 py-3.5">
          <p className="text-xs font-medium text-slate-500">Current Driver</p>
          <p className="mt-1 font-display text-base font-bold text-slate-800 truncate">
            {activeDriver?.driver_name ? activeDriver.driver_name : 'Unassigned'}
          </p>
          {activeDriver?.assigned_from && (
            <p className="text-[11px] text-slate-400">Since {formatDate(activeDriver.assigned_from, 'short')}</p>
          )}
        </Card>
        <Card className="px-4 py-3.5">
          <p className="text-xs font-medium text-slate-500">Attached Trailer</p>
          <p className="mt-1 font-display text-base font-bold text-brand-700 truncate">
            {activeAttachment?.trailer_unit_no ? activeAttachment.trailer_unit_no : 'None'}
          </p>
          {activeAttachment && (
            <p className="text-[11px] text-slate-400">Attached {formatDate(activeAttachment.attached_at, 'short')}</p>
          )}
        </Card>
        <Card className="px-4 py-3.5">
          <p className="text-xs font-medium text-slate-500">Ownership Status</p>
          <p className="mt-1 font-display text-xl font-bold capitalize text-slate-800">
            {vehicle.ownership_status || 'owned'}
          </p>
        </Card>
      </div>

      {/* Tabs navigation */}
      <Card className="mb-5 overflow-hidden">
        <div className="overflow-x-auto">
          <Tabs
            className="px-5 pt-3 w-max min-w-full"
            value={tab}
            onChange={(t) => setTab(t as any)}
            tabs={[
              { id: 'overview', label: 'Overview & Specs' },
              { id: 'odometer_history', label: 'Odometer History', count: odometerHistory.length },
              ...(can('trips:read') ? [{ id: 'trips', label: 'Trips', count: trips.length }] : []),
              ...(can('fuel:read') ? [{ id: 'fuel', label: 'Fuel Log', count: fuelTransactions.length }] : []),
              ...(can('expenses:read') ? [{ id: 'expenses', label: 'Expenses', count: expenses.length }] : []),
              ...(can('finance:read') ? [{ id: 'pnl', label: 'Vehicle P&L' }] : []),
              ...(can('maintenance:read') ? [{ id: 'maintenance_jobs', label: 'Maintenance Jobs', count: maintenanceJobs.length }] : []),
              ...(can('maintenance:read') ? [{ id: 'pm_schedules', label: 'PM Schedules', count: schedules.length }] : []),
              ...(can('tyres:read') ? [{ id: 'tyres', label: 'Fitted Tyres', count: fittedTyres.filter((f) => !f.removed_at).length }] : []),
              ...(can('assets:read') ? [{ id: 'asset_book', label: 'Asset Book' }] : []),
              ...(can('tracking:read') ? [{ id: 'tracking', label: 'Telemetry & GPS Trail' }] : []),
              ...(can('fleet:read') ? [{ id: 'attachments', label: 'Trailer Attachments', count: attachments.length }] : []),
            ]}
          />
        </div>

        {tab === 'overview' && (
          <div className="p-4 space-y-6">
            <div className="grid grid-cols-1 gap-x-6 gap-y-4 sm:grid-cols-2 lg:grid-cols-3">
              <InfoItem
                icon={Truck}
                label="Vehicle Type"
                value={
                  vehicle.vehicle_type_name
                    ? `${vehicle.vehicle_type_name}${vehicle.vehicle_type_category ? ` (${vehicle.vehicle_type_category})` : ''}`
                    : vehicle.vehicle_type_code
                }
              />
              <InfoItem icon={Gauge} label="Home Branch" value={vehicle.home_branch_code || '—'} />
              <InfoItem icon={Calendar} label="Year / Model" value={`${vehicle.year || '—'} · ${vehicle.model || '—'}`} />
              <InfoItem icon={Truck} label="Capacity" value={vehicle.capacity || 'Not specified'} />
              <InfoItem icon={Truck} label="Fuel Type" value={vehicle.fuel_type ? String(vehicle.fuel_type).toUpperCase() : 'Diesel'} />
              <InfoItem icon={UserRound} label="Assigned Driver" value={activeDriver?.driver_name || 'No driver assigned'} />
              <InfoItem
                icon={LinkIcon}
                label="Active Trailer"
                value={
                  activeAttachment?.trailer_unit_no
                    ? `${activeAttachment.trailer_unit_no}${activeAttachment.trailer_type_name ? ` (${activeAttachment.trailer_type_name})` : ''}`
                    : 'None'
                }
              />
              <InfoItem
                icon={Clock}
                label="Last Position Recorded"
                value={
                  vehicle.last_latitude && vehicle.last_longitude
                    ? `${vehicle.last_latitude}, ${vehicle.last_longitude}`
                    : 'No GPS fix'
                }
              />
            </div>

            {/* Odometer History (#13) */}
            <div className="border-t border-slate-100 pt-5">
              <div className="mb-3 flex items-center justify-between">
                <div>
                  <h4 className="text-sm font-semibold text-brand-950">Odometer Reading History</h4>
                  <p className="text-xs text-slate-500">
                    Audit trail of odometer readings from trip dispatch/returns, manual adjustments, and tyre fitments.
                  </p>
                </div>
                {can('fleet:write') && (
                  <Button size="xs" variant="outline" onClick={() => setShowOdometerModal(true)}>
                    Update Odometer
                  </Button>
                )}
              </div>
              <div className="overflow-x-auto rounded-lg border border-slate-200">
                <table className="w-full text-left text-xs">
                  <thead className="bg-slate-50 border-b border-slate-200 text-slate-600 font-semibold">
                    <tr>
                      <th className="p-2.5">Date & Time</th>
                      <th className="p-2.5 text-right">Odometer Reading</th>
                      <th className="p-2.5">Source</th>
                      <th className="p-2.5">Recorded By</th>
                      <th className="p-2.5">Notes / Reason</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100 font-mono">
                    {odometerHistory.map((item, idx) => (
                      <tr key={idx} className="hover:bg-slate-50/50">
                        <td className="p-2.5 text-slate-700">{formatDateTime(item.date)}</td>
                        <td className="p-2.5 text-right font-bold text-brand-900">
                          {Number(item.odometer_km ?? (item as any).reading_km ?? 0).toLocaleString()} km
                        </td>
                        <td className="p-2.5 font-sans">
                          <Badge tone="neutral" className="capitalize text-[11px]">
                            {item.source?.replace('_', ' ') || 'Manual'}
                          </Badge>
                        </td>
                        <td className="p-2.5 font-sans text-slate-600">{item.user || 'System'}</td>
                        <td className="p-2.5 font-sans text-slate-500 italic">{item.notes || '—'}</td>
                      </tr>
                    ))}
                    {odometerHistory.length === 0 && (
                      <tr>
                        <td colSpan={5} className="p-6 text-center text-slate-400 font-sans italic">
                          No historical odometer logs recorded for this vehicle.
                        </td>
                      </tr>
                    )}
                  </tbody>
                </table>
              </div>
            </div>
          </div>
        )}

        {tab === 'odometer_history' && (
          <div className="p-5 space-y-4">
            <div className="flex items-center justify-between">
              <div>
                <h4 className="text-sm font-semibold text-brand-950">Odometer Reading History</h4>
                <p className="text-xs text-slate-500">
                  Comprehensive audit trail of odometer readings from trip dispatch/returns, manual adjustments, and tyre fitments.
                </p>
              </div>
              {can('fleet:write') && (
                <Button size="xs" variant="outline" onClick={() => setShowOdometerModal(true)}>
                  Update Odometer
                </Button>
              )}
            </div>
            <div className="overflow-x-auto rounded-lg border border-slate-200">
              <table className="w-full text-left text-xs">
                <thead className="bg-slate-50 border-b border-slate-200 text-slate-600 font-semibold">
                  <tr>
                    <th className="p-2.5">Date & Time</th>
                    <th className="p-2.5 text-right">Odometer Reading</th>
                    <th className="p-2.5">Source</th>
                    <th className="p-2.5">Recorded By</th>
                    <th className="p-2.5">Notes / Reason</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100 font-mono">
                  {odometerHistory.map((item, idx) => (
                    <tr key={idx} className="hover:bg-slate-50/50">
                      <td className="p-2.5 text-slate-700">{formatDateTime(item.date)}</td>
                      <td className="p-2.5 text-right font-bold text-brand-900">
                        {Number(item.odometer_km ?? (item as any).reading_km ?? 0).toLocaleString()} km
                      </td>
                      <td className="p-2.5 font-sans">
                        <Badge tone="neutral" className="capitalize text-[11px]">
                          {item.source?.replace('_', ' ') || 'Manual'}
                        </Badge>
                      </td>
                      <td className="p-2.5 font-sans text-slate-600">{item.user || 'System'}</td>
                      <td className="p-2.5 font-sans text-slate-500 italic">{item.notes || '—'}</td>
                    </tr>
                  ))}
                  {odometerHistory.length === 0 && (
                    <tr>
                      <td colSpan={5} className="p-6 text-center text-slate-400 font-sans italic">
                        No historical odometer logs recorded for this vehicle.
                      </td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>
          </div>
        )}

        {tab === 'attachments' && (
          <CardBody className="p-0">
            <div className="flex items-center justify-between border-b border-slate-100 p-4">
              <div>
                <h3 className="text-sm font-semibold text-brand-950">Trailer Coupling History</h3>
                <p className="text-xs text-slate-500">Record of prime mover trailer attachment and detachment changes.</p>
              </div>
              {can('fleet:write') && (
                <div className="flex items-center gap-2">
                  {activeAttachment ? (
                    <Button variant="outline" size="sm" icon={Unlink} onClick={handleDetachTrailer}>
                      Detach Trailer ({activeAttachment.trailer_unit_no})
                    </Button>
                  ) : (
                    <Button variant="primary" size="sm" icon={LinkIcon} onClick={openAttachModal}>
                      Attach Trailer
                    </Button>
                  )}
                </div>
              )}
            </div>

            {attachments.length === 0 ? (
              <div className="p-8 text-center text-xs text-slate-400">
                No trailer attachments recorded for this vehicle.
              </div>
            ) : (
              <div className="divide-y divide-slate-100">
                {attachments.map((att) => (
                  <div key={att.id} className="flex flex-col gap-2 p-4 sm:flex-row sm:items-center sm:justify-between">
                    <div>
                      <div className="flex items-center gap-2">
                        <span className="font-semibold text-brand-950">Trailer {att.trailer_unit_no}</span>
                        {!att.detached_at ? (
                          <Badge tone="brand">Currently Attached</Badge>
                        ) : (
                          <Badge tone="neutral">Detached</Badge>
                        )}
                      </div>
                      <p className="mt-1 text-xs text-slate-400">
                        Attached: {formatDate(att.attached_at, 'short')}
                        {att.detached_at && ` · Detached: ${formatDate(att.detached_at, 'short')}`}
                        {att.reason && ` · Reason: ${att.reason}`}
                      </p>
                    </div>
                    {can('fleet:write') && !att.detached_at && (
                      <Button variant="outline" size="xs" icon={Unlink} onClick={handleDetachTrailer}>
                        Detach
                      </Button>
                    )}
                  </div>
                ))}
              </div>
            )}
          </CardBody>
        )}

        {tab === 'maintenance_jobs' && (
          <div className="p-4">
            <div className="mb-3 flex items-center justify-between">
              <div>
                <h3 className="text-sm font-semibold text-slate-900">Work Orders & Repair History</h3>
                <p className="text-xs text-slate-500">All maintenance job cards logged for {vehicle.unit_no}.</p>
              </div>
              <Link to="/app/maintenance">
                <Button variant="outline" size="xs">
                  View Maintenance Desk
                </Button>
              </Link>
            </div>
            <div className="overflow-x-auto rounded-lg border border-slate-200">
              <table className="w-full text-left text-xs">
                <thead className="bg-slate-50 border-b border-slate-200 text-slate-600 font-semibold">
                  <tr>
                    <th className="p-3">Job Card #</th>
                    <th className="p-3">Type</th>
                    <th className="p-3">Problem Description</th>
                    <th className="p-3">Date</th>
                    <th className="p-3 text-right">Total Cost</th>
                    <th className="p-3">Status</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {maintenanceJobs.map((j) => (
                    <tr key={j.id} className="hover:bg-slate-50/50">
                      <td className="p-3 font-mono font-medium text-brand-700">{j.job_card_no}</td>
                      <td className="p-3">
                        <Badge tone={j.maintenance_type === 'preventive' ? 'brand' : 'neutral'}>
                          {j.maintenance_type.replace('_', ' ')}
                        </Badge>
                      </td>
                      <td className="p-3 text-slate-700 max-w-[250px] truncate">{j.problem}</td>
                      <td className="p-3 text-slate-500">
                        {j.start_at ? formatDate(j.start_at, 'short') : formatDate(j.created_at, 'short')}
                      </td>
                      <td className="p-3 text-right font-semibold text-slate-900">
                        {formatCurrency(parseFloat(j.total_cost || '0'))}
                      </td>
                      <td className="p-3">
                        <StatusBadge status={j.status} />
                      </td>
                    </tr>
                  ))}
                  {maintenanceJobs.length === 0 && (
                    <tr>
                      <td colSpan={6} className="p-6 text-center text-slate-400 italic">
                        No maintenance jobs recorded for this vehicle.
                      </td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>
          </div>
        )}

        {tab === 'pm_schedules' && (
          <div className="p-4">
            <div className="mb-3 flex items-center justify-between">
              <div>
                <h3 className="text-sm font-semibold text-slate-900">Preventive Maintenance Schedules</h3>
                <p className="text-xs text-slate-500">Periodic service intervals and mileage countdowns.</p>
              </div>
              <Link to="/app/maintenance">
                <Button variant="outline" size="xs">
                  Manage PM Schedules
                </Button>
              </Link>
            </div>
            <div className="overflow-x-auto rounded-lg border border-slate-200">
              <table className="w-full text-left text-xs">
                <thead className="bg-slate-50 border-b border-slate-200 text-slate-600 font-semibold">
                  <tr>
                    <th className="p-3">Status</th>
                    <th className="p-3">Last Done Date</th>
                    <th className="p-3">Last Done KM</th>
                    <th className="p-3">Next Due Date</th>
                    <th className="p-3">Next Due KM</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {schedules.map((s) => (
                    <tr key={s.id} className="hover:bg-slate-50/50">
                      <td className="p-3">
                        <StatusBadge status={s.status} />
                      </td>
                      <td className="p-3 text-slate-600">{s.last_done_date ? formatDate(s.last_done_date, 'short') : '—'}</td>
                      <td className="p-3 text-slate-600">
                        {s.last_done_km ? `${Number(s.last_done_km).toLocaleString()} km` : '—'}
                      </td>
                      <td className="p-3 font-semibold text-slate-900">{s.next_due_date ? formatDate(s.next_due_date, 'short') : '—'}</td>
                      <td className="p-3 font-semibold text-slate-900">
                        {s.next_due_km ? `${Number(s.next_due_km).toLocaleString()} km` : '—'}
                      </td>
                    </tr>
                  ))}
                  {schedules.length === 0 && (
                    <tr>
                      <td colSpan={5} className="p-6 text-center text-slate-400 italic">
                        No preventive maintenance schedules assigned to this vehicle.
                      </td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>
          </div>
        )}

        {tab === 'tyres' && (
          <div className="p-4">
            <div className="mb-3 flex items-center justify-between">
              <div>
                <h3 className="text-sm font-semibold text-slate-900">Fitted Tyres</h3>
                <p className="text-xs text-slate-500">Active wheel positions and casing conditions on {vehicle.unit_no}.</p>
              </div>
              <Link to="/app/maintenance/tyres">
                <Button variant="outline" size="xs">
                  Open Tyre Desk
                </Button>
              </Link>
            </div>
            <div className="overflow-x-auto rounded-lg border border-slate-200">
              <table className="w-full text-left text-xs">
                <thead className="bg-slate-50 border-b border-slate-200 text-slate-600 font-semibold">
                  <tr>
                    <th className="p-3">Position</th>
                    <th className="p-3">Serial #</th>
                    <th className="p-3">Brand / Size</th>
                    <th className="p-3">Installed KM</th>
                    <th className="p-3">Installed Date</th>
                    <th className="p-3">Tread Depth</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {fittedTyres
                    .filter((f) => !f.removed_at)
                    .map((f) => {
                      const t = allTyres.find((tyre) => tyre.id === f.tyre);
                      return (
                        <tr key={f.id} className="hover:bg-slate-50/50">
                          <td className="p-3 font-bold text-brand-800">{f.position}</td>
                          <td className="p-3 font-mono font-medium text-slate-900">{t?.serial_no || f.tyre}</td>
                          <td className="p-3 text-slate-600">{t ? `${t.brand} · ${t.size}` : '—'}</td>
                          <td className="p-3 text-slate-600">{Number(f.installed_km).toLocaleString()} km</td>
                          <td className="p-3 text-slate-500">{formatDate(f.installed_at, 'short')}</td>
                          <td className="p-3 font-semibold text-emerald-600">{f.tread_depth_install_mm ? `${f.tread_depth_install_mm} mm` : '—'}</td>
                        </tr>
                      );
                    })}
                  {fittedTyres.filter((f) => !f.removed_at).length === 0 && (
                    <tr>
                      <td colSpan={6} className="p-6 text-center text-slate-400 italic">
                        No active tyre fitments recorded for this vehicle.
                      </td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>

            {fittedTyres.filter((f) => !!f.removed_at).length > 0 && (
              <div className="mt-6">
                <div className="mb-2">
                  <h4 className="text-xs font-bold uppercase tracking-wider text-slate-600">
                    Removal & Fitment History ({fittedTyres.filter((f) => !!f.removed_at).length})
                  </h4>
                </div>
                <div className="overflow-x-auto rounded-lg border border-slate-200">
                  <table className="w-full text-left text-xs">
                    <thead className="bg-slate-50 border-b border-slate-200 text-slate-600 font-semibold">
                      <tr>
                        <th className="p-2.5">Position</th>
                        <th className="p-2.5">Serial #</th>
                        <th className="p-2.5">Installed</th>
                        <th className="p-2.5">Removed</th>
                        <th className="p-2.5">Removal Reason</th>
                        <th className="p-2.5">Next Status</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100">
                      {fittedTyres
                        .filter((f) => !!f.removed_at)
                        .map((f) => {
                          const t = allTyres.find((tyre) => tyre.id === f.tyre);
                          return (
                            <tr key={f.id} className="hover:bg-slate-50/50">
                              <td className="p-2.5 font-bold text-slate-800">{f.position}</td>
                              <td className="p-2.5 font-mono text-slate-700">{t?.serial_no || f.tyre}</td>
                              <td className="p-2.5 text-slate-600">
                                {formatDate(f.installed_at, 'short')} ({Number(f.installed_km).toLocaleString()} km)
                              </td>
                              <td className="p-2.5 text-slate-600">
                                {f.removed_at ? formatDate(f.removed_at, 'short') : '—'} ({Number(f.removed_km || 0).toLocaleString()} km)
                              </td>
                              <td className="p-2.5 text-slate-700">{f.removal_reason || '—'}</td>
                              <td className="p-2.5 capitalize">
                                <Badge tone="neutral">{(f as any).next_status?.replace('_', ' ') || 'removed'}</Badge>
                              </td>
                            </tr>
                          );
                        })}
                    </tbody>
                  </table>
                </div>
              </div>
            )}
          </div>
        )}

        {tab === 'asset_book' && (
          <div className="p-4 space-y-5">
            <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 border-b border-slate-100 pb-3">
              <div>
                <div className="flex items-center gap-2">
                  <h3 className="text-sm font-semibold text-slate-900">Fixed Asset Registry</h3>
                  {assetBook && (
                    <Badge tone={assetBook.status === 'active' ? 'success' : assetBook.status === 'disposed' ? 'danger' : 'warning'}>
                      {assetBook.status.toUpperCase()}
                    </Badge>
                  )}
                </div>
                <p className="text-xs text-slate-500">Capitalization, depreciation schedule, Net Book Value (NBV), and disposal.</p>
              </div>
              <div className="flex items-center gap-2">
                {assetBook ? (
                  assetBook.status === 'active' && can('assets:write') && (
                    <>
                      <Button size="sm" variant="outline" onClick={handleOpenRunDeprec}>
                        Run Depreciation
                      </Button>
                      <Button size="sm" variant="danger" onClick={handleOpenDispose}>
                        Dispose
                      </Button>
                    </>
                  )
                ) : (
                  can('assets:write') && (
                    <Button size="sm" onClick={handleOpenRegisterAsset}>
                      Register Asset
                    </Button>
                  )
                )}
              </div>
            </div>

            {assetBook ? (
              <>
                {assetBook.status === 'disposed' && (
                  <div className="rounded-xl border border-rose-200 bg-rose-50/60 p-4 text-xs text-rose-900 space-y-2">
                    <div className="flex items-center justify-between">
                      <span className="font-bold text-sm text-rose-800">Vehicle Asset Disposed</span>
                      <span className="text-slate-500 font-medium">Disposal Date: {formatDate(assetBook.disposal_date, 'short')}</span>
                    </div>
                    <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 pt-1 text-xs">
                      <div>
                        <span className="text-slate-500">Disposal Price</span>
                        <p className="font-semibold text-rose-950 mt-0.5">{formatCurrency(parseFloat(assetBook.disposal_value || '0'))}</p>
                      </div>
                      <div>
                        <span className="text-slate-500">Net Book Value at Disposal</span>
                        <p className="font-semibold text-rose-950 mt-0.5">{formatCurrency(currentNbv)}</p>
                      </div>
                      <div>
                        <span className="text-slate-500">Gain / Loss on Disposal</span>
                        <p className={`font-bold mt-0.5 ${(parseFloat(assetBook.disposal_value || '0') - currentNbv) >= 0 ? 'text-emerald-700' : 'text-rose-700'}`}>
                          {formatCurrency(parseFloat(assetBook.disposal_value || '0') - currentNbv)}
                        </p>
                      </div>
                      <div>
                        <span className="text-slate-500">Disposal Reason</span>
                        <p className="font-medium text-slate-700 mt-0.5 truncate" title={assetBook.disposal_reason || '—'}>{assetBook.disposal_reason || '—'}</p>
                      </div>
                    </div>
                  </div>
                )}

                <div className="grid grid-cols-2 gap-4 sm:grid-cols-3 lg:grid-cols-6 rounded-xl bg-slate-50 p-4 border border-slate-200 text-xs">
                  <div>
                    <span className="text-slate-400">Acquisition Date</span>
                    <p className="font-semibold text-slate-900 mt-1">{formatDate(assetBook.acquisition_date, 'short')}</p>
                  </div>
                  <div>
                    <span className="text-slate-400">Capitalized Cost</span>
                    <p className="font-bold text-brand-900 text-sm mt-1">
                      {formatCurrency(parseFloat(assetBook.acquisition_cost))}
                    </p>
                  </div>
                  <div>
                    <span className="text-slate-400">Method</span>
                    <p className="font-medium text-slate-900 mt-1 capitalize">
                      {assetBook.depreciation_method?.replace('_', ' ') || 'Straight Line'}
                    </p>
                  </div>
                  <div>
                    <span className="text-slate-400">Useful Life / Salvage</span>
                    <p className="font-medium text-slate-900 mt-1">
                      {assetBook.useful_life_months} mos · {formatCurrency(parseFloat(assetBook.residual_value || '0'))}
                    </p>
                  </div>
                  <div>
                    <span className="text-slate-400">Accumulated Deprec.</span>
                    <p className="font-bold text-rose-600 mt-1">
                      {formatCurrency(accumulatedDepreciation)}
                    </p>
                  </div>
                  <div>
                    <span className="text-slate-400">Net Book Value (NBV)</span>
                    <p className="font-bold text-emerald-700 text-sm mt-1">
                      {formatCurrency(currentNbv)}
                    </p>
                  </div>
                </div>

                <div>
                  <h4 className="text-xs font-bold text-slate-700 uppercase tracking-wider mb-2">
                    Depreciation Schedule Entries ({deprecEntries.length})
                  </h4>
                  <div className="overflow-x-auto rounded-lg border border-slate-200">
                    <table className="w-full text-left text-xs">
                      <thead className="bg-slate-50 border-b border-slate-200 text-slate-600 font-semibold">
                        <tr>
                          <th className="p-3">Period</th>
                          <th className="p-3 text-right">Depreciation Amount</th>
                          <th className="p-3 text-right">Accumulated Depreciation</th>
                          <th className="p-3 text-right">Net Book Value</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-slate-100">
                        {deprecEntries.map((d) => (
                          <tr key={d.id} className="hover:bg-slate-50/50">
                            <td className="p-3 font-medium text-slate-800">
                              {d.financial_period_name || formatDate(d.created_at, 'short')}
                            </td>
                            <td className="p-3 text-right text-rose-600 font-semibold">
                              {formatCurrency(parseFloat(d.amount))}
                            </td>
                            <td className="p-3 text-right text-slate-700">
                              {formatCurrency(parseFloat(d.accumulated_amount))}
                            </td>
                            <td className="p-3 text-right font-bold text-slate-900">
                              {formatCurrency(parseFloat(d.book_value))}
                            </td>
                          </tr>
                        ))}
                        {deprecEntries.length === 0 && (
                          <tr>
                            <td colSpan={4} className="p-4 text-center text-slate-400 italic">
                              No depreciation entries run yet.
                            </td>
                          </tr>
                        )}
                      </tbody>
                    </table>
                  </div>
                </div>
              </>
            ) : (
              <div className="rounded-xl border border-dashed border-slate-300 p-8 text-center text-xs text-slate-500 space-y-3">
                <p className="text-sm font-semibold text-slate-700">No Asset Book Registered</p>
                <p className="text-slate-500 max-w-md mx-auto">
                  No asset book is registered for vehicle {vehicle.unit_no}. Capital asset profile tracks capitalized cost, depreciation schedule, accumulated depreciation, NBV, and disposal.
                </p>
                {can('assets:write') && (
                  <div className="pt-2">
                    <Button size="sm" onClick={handleOpenRegisterAsset}>
                      Register Asset
                    </Button>
                  </div>
                )}
              </div>
            )}
          </div>
        )}

        {tab === 'tracking' && (
          <div className="p-4 space-y-4">
            <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2 border-b border-slate-100 pb-3">
              <div>
                <h3 className="text-sm font-semibold text-slate-900">GPS Telematics & Trail</h3>
                <p className="text-xs text-slate-500">Recent telemetry pings reported by onboard tracker device.</p>
              </div>
              {deviceStatus && (
                <div className="flex items-center gap-2">
                  <Badge tone={deviceStatus.is_offline ? 'danger' : 'success'}>
                    {deviceStatus.is_offline ? 'Device Offline' : 'Device Online'}
                  </Badge>
                  <span className="text-xs text-slate-400 font-mono">
                    ID: {deviceStatus.device_id || deviceStatus.serial_number || 'Tracker'}
                  </span>
                </div>
              )}
            </div>

            {loadingTelemetry ? (
              <div className="p-10 text-center text-xs text-slate-400">Loading telemetry history...</div>
            ) : telemetryPoints.length > 0 ? (
              <div className="space-y-4">
                <div className="h-[360px] rounded-xl overflow-hidden border border-slate-200">
                  <MapContainer
                    center={[Number(telemetryPoints[0].latitude), Number(telemetryPoints[0].longitude)]}
                    zoom={12}
                    style={{ width: '100%', height: '100%' }}
                  >
                    <TileLayer url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png" />
                    <Polyline
                      positions={telemetryPoints.map((p) => [Number(p.latitude), Number(p.longitude)] as [number, number])}
                      pathOptions={{ color: '#007080', weight: 4 }}
                    />
                    <Marker
                      position={[Number(telemetryPoints[telemetryPoints.length - 1].latitude), Number(telemetryPoints[telemetryPoints.length - 1].longitude)]}
                    />
                  </MapContainer>
                </div>

                <div className="overflow-x-auto rounded-lg border border-slate-200 max-h-60">
                  <table className="w-full text-left text-xs">
                    <thead className="bg-slate-50 border-b border-slate-200 text-slate-600 font-semibold sticky top-0">
                      <tr>
                        <th className="p-2.5">Recorded At</th>
                        <th className="p-2.5">Latitude</th>
                        <th className="p-2.5">Longitude</th>
                        <th className="p-2.5">Speed</th>
                        <th className="p-2.5">Ignition</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100">
                      {telemetryPoints.slice(0, 50).map((p) => (
                        <tr key={p.id} className="hover:bg-slate-50/50 font-mono">
                          <td className="p-2.5 text-slate-700">{formatDate(p.recorded_at, 'short')}</td>
                          <td className="p-2.5 text-slate-600">{Number(p.latitude).toFixed(5)}</td>
                          <td className="p-2.5 text-slate-600">{Number(p.longitude).toFixed(5)}</td>
                          <td className="p-2.5 text-slate-800 font-semibold">{Number(p.speed_kmh || 0).toFixed(0)} km/h</td>
                          <td className="p-2.5">
                            <Badge tone={p.ignition_on ? 'success' : 'neutral'} className="text-[10px]">
                              {p.ignition_on ? 'ON' : 'OFF'}
                            </Badge>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            ) : (
              <div className="p-8 text-center text-xs text-slate-400">
                No recent GPS telemetry breadcrumbs available for this vehicle.
              </div>
            )}
          </div>
        )}
        {tab === 'trips' && (
          <div className="p-4 space-y-4">
            <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2 border-b border-slate-100 pb-3">
              <div>
                <h3 className="text-sm font-semibold text-slate-900">Trip Operations</h3>
                <p className="text-xs text-slate-500">Live and completed hauling dispatches for Unit {vehicle.unit_no}.</p>
              </div>
              <Link to="/app/trips">
                <Button variant="outline" size="xs">
                  View All Trips
                </Button>
              </Link>
            </div>

            {/* KPI Summary */}
            <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
              <div className="rounded-lg border border-slate-200 bg-slate-50 p-3">
                <p className="text-[11px] font-medium text-slate-500">Total Trips</p>
                <p className="mt-0.5 text-lg font-bold text-slate-900">{trips.length}</p>
              </div>
              <div className="rounded-lg border border-slate-200 bg-slate-50 p-3">
                <p className="text-[11px] font-medium text-slate-500">Completed Trips</p>
                <p className="mt-0.5 text-lg font-bold text-emerald-600">
                  {trips.filter((t) => t.status === 'delivered' || t.status === 'verified' || t.status === 'financially_closed').length}
                </p>
              </div>
              <div className="rounded-lg border border-slate-200 bg-slate-50 p-3">
                <p className="text-[11px] font-medium text-slate-500">In Transit</p>
                <p className="mt-0.5 text-lg font-bold text-brand-600">
                  {trips.filter((t) => t.status === 'in_transit' || t.status === 'dispatched' || t.status === 'started').length}
                </p>
              </div>
              <div className="rounded-lg border border-slate-200 bg-slate-50 p-3">
                <p className="text-[11px] font-medium text-slate-500">Total KM Logged</p>
                <p className="mt-0.5 text-lg font-bold text-slate-900">
                  {trips
                    .reduce((acc, t) => acc + (Number(t.distance_km) || 0), 0)
                    .toLocaleString()} km
                </p>
              </div>
            </div>

            <div className="overflow-x-auto rounded-lg border border-slate-200">
              <table className="w-full text-left text-xs">
                <thead className="bg-slate-50 border-b border-slate-200 text-slate-600 font-semibold">
                  <tr>
                    <th className="p-3">Trip #</th>
                    <th className="p-3">Status</th>
                    <th className="p-3">Route (Origin → Destination)</th>
                    <th className="p-3">Driver</th>
                    <th className="p-3">Dates</th>
                    <th className="p-3 text-right">Distance</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {trips.map((t) => (
                    <tr key={t.id} className="hover:bg-slate-50/50">
                      <td className="p-3 font-mono font-semibold">
                        <Link to={`/app/trips/${t.id}`} className="text-brand-800 hover:underline">
                          {t.trip_no || t.id.slice(0, 8)}
                        </Link>
                      </td>
                      <td className="p-3">
                        <StatusBadge status={t.status} />
                      </td>
                      <td className="p-3 text-slate-700">
                        {(t as any).origin_city || (t as any).origin || '—'} → {(t as any).destination_city || (t as any).destination || '—'}
                      </td>
                      <td className="p-3 text-slate-600">
                        {t.driver ? (
                          <Link to={`/app/fleet/drivers/${t.driver}`} className="text-slate-800 hover:text-brand-800 hover:underline">
                            {t.driver_name || 'Driver'}
                          </Link>
                        ) : (
                          '—'
                        )}
                      </td>
                      <td className="p-3 text-slate-500">
                        {t.start_at ? formatDate(t.start_at, 'short') : '—'}
                        {(t as any).completed_at && ` → ${formatDate((t as any).completed_at, 'short')}`}
                      </td>
                      <td className="p-3 text-right font-medium text-slate-800">
                        {t.distance_km ? `${Number(t.distance_km).toLocaleString()} km` : '—'}
                      </td>
                    </tr>
                  ))}
                  {trips.length === 0 && (
                    <tr>
                      <td colSpan={6} className="p-6 text-center text-slate-400 italic">
                        No trips recorded for this vehicle yet.
                      </td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>
          </div>
        )}

        {tab === 'fuel' && (
          <div className="p-4 space-y-4">
            <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2 border-b border-slate-100 pb-3">
              <div>
                <h3 className="text-sm font-semibold text-slate-900">Fuel Refuelling Logs</h3>
                <p className="text-xs text-slate-500">Fuel transactions, vouchers, and station receipts for Unit {vehicle.unit_no}.</p>
              </div>
              <Link to="/app/finance/fuel">
                <Button variant="outline" size="xs">
                  Fuel Desk
                </Button>
              </Link>
            </div>

            {/* KPI Summary */}
            <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
              <div className="rounded-lg border border-slate-200 bg-slate-50 p-3">
                <p className="text-[11px] font-medium text-slate-500">Refuels Recorded</p>
                <p className="mt-0.5 text-lg font-bold text-slate-900">{fuelTransactions.length}</p>
              </div>
              <div className="rounded-lg border border-slate-200 bg-slate-50 p-3">
                <p className="text-[11px] font-medium text-slate-500">Total Litres Dispensed</p>
                <p className="mt-0.5 text-lg font-bold text-brand-700">
                  {fuelTransactions.reduce((acc, f) => acc + (Number(f.litres) || 0), 0).toFixed(1)} L
                </p>
              </div>
              <div className="rounded-lg border border-slate-200 bg-slate-50 p-3">
                <p className="text-[11px] font-medium text-slate-500">Total Fuel Spend</p>
                <p className="mt-0.5 text-lg font-bold text-slate-900">
                  {formatCurrency(fuelTransactions.reduce((acc, f) => acc + (Number(f.total_cost) || 0), 0))}
                </p>
              </div>
              <div className="rounded-lg border border-slate-200 bg-slate-50 p-3">
                <p className="text-[11px] font-medium text-slate-500">Avg Cost / Litre</p>
                <p className="mt-0.5 text-lg font-bold text-slate-900">
                  {(() => {
                    const l = fuelTransactions.reduce((acc, f) => acc + (Number(f.litres) || 0), 0);
                    const c = fuelTransactions.reduce((acc, f) => acc + (Number(f.total_cost) || 0), 0);
                    return l > 0 ? `${(c / l).toFixed(2)} ${currentCompany?.currency_code || 'PKR'}/L` : '—';

                  })()}
                </p>
              </div>
            </div>

            <div className="overflow-x-auto rounded-lg border border-slate-200">
              <table className="w-full text-left text-xs">
                <thead className="bg-slate-50 border-b border-slate-200 text-slate-600 font-semibold">
                  <tr>
                    <th className="p-3">Fuel #</th>
                    <th className="p-3">Date</th>
                    <th className="p-3">Station / Vendor</th>
                    <th className="p-3">Fuel Type</th>
                    <th className="p-3 text-right">Litres</th>
                    <th className="p-3 text-right">Unit Price</th>
                    <th className="p-3 text-right">Total Cost</th>
                    <th className="p-3">Odometer</th>
                    <th className="p-3">Status</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {fuelTransactions.map((f) => (
                    <tr key={f.id} className="hover:bg-slate-50/50">
                      <td className="p-3 font-mono font-semibold whitespace-nowrap">
                        <Link to="/app/finance/fuel" className="text-brand-800 hover:underline">
                          {f.fuel_no || f.id.slice(0, 8)}
                        </Link>
                      </td>
                      <td className="p-3 font-medium text-slate-800 whitespace-nowrap">{formatDateTime(f.transacted_at)}</td>
                      <td className="p-3 text-slate-700 font-medium">
                        {(f as any).station_name || (f as any).vendor_name || f.vendor || '—'}
                      </td>
                      <td className="p-3 text-slate-600 capitalize">{f.fuel_type || 'Diesel'}</td>
                      <td className="p-3 text-right font-mono text-slate-800 whitespace-nowrap tabular-nums">{Number(f.litres || 0).toFixed(1)} L</td>
                      <td className="p-3 text-right font-mono text-slate-600 whitespace-nowrap tabular-nums">
                        {(f as any).rate_per_litre ? Number((f as any).rate_per_litre).toFixed(3) : (f as any).unit_price ? Number((f as any).unit_price).toFixed(2) : '—'}
                      </td>
                      <td className="p-3 text-right font-mono font-bold text-slate-900 whitespace-nowrap tabular-nums">
                        {formatCurrency(Number(f.total_cost || 0))}
                      </td>
                      <td className="p-3 font-mono text-slate-600 whitespace-nowrap tabular-nums">
                        {(f as any).odometer_km || (f as any).odometer_reading || (f as any).odometer
                          ? `${Number((f as any).odometer_km || (f as any).odometer_reading || (f as any).odometer).toLocaleString()} km`
                          : '—'}
                      </td>
                      <td className="p-3">
                        <StatusBadge status={f.status || 'approved'} />
                      </td>
                    </tr>
                  ))}
                  {fuelTransactions.length === 0 && (
                    <tr>
                      <td colSpan={9} className="p-6 text-center text-slate-400 italic">
                        No fuel transactions logged for this vehicle yet.
                      </td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>
          </div>
        )}

        {tab === 'expenses' && (
          <div className="p-4 space-y-4">
            <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2 border-b border-slate-100 pb-3">
              <div>
                <h3 className="text-sm font-semibold text-slate-900">Direct Vehicle Expenses</h3>
                <p className="text-xs text-slate-500">Tolls, fines, permits, and miscellaneous direct costs for Unit {vehicle.unit_no}.</p>
              </div>
              <Link to="/app/finance/expenses">
                <Button variant="outline" size="xs">
                  Expenses Desk
                </Button>
              </Link>
            </div>

            {/* KPI Summary */}
            <div className="grid grid-cols-2 gap-3 sm:grid-cols-3">
              <div className="rounded-lg border border-slate-200 bg-slate-50 p-3">
                <p className="text-[11px] font-medium text-slate-500">Expense Records</p>
                <p className="mt-0.5 text-lg font-bold text-slate-900">{expenses.length}</p>
              </div>
              <div className="rounded-lg border border-slate-200 bg-slate-50 p-3">
                <p className="text-[11px] font-medium text-slate-500">Total Amount</p>
                <p className="mt-0.5 text-lg font-bold text-rose-600">
                  {formatCurrency(expenses.reduce((acc, e) => acc + (Number(e.amount) || 0), 0))}
                </p>
              </div>
              <div className="rounded-lg border border-slate-200 bg-slate-50 p-3">
                <p className="text-[11px] font-medium text-slate-500">Reconciled / Settled</p>
                <p className="mt-0.5 text-lg font-bold text-emerald-600">
                  {expenses.filter((e) => e.status === 'reconciled' || e.status === 'approved').length}
                </p>
              </div>
            </div>

            <div className="overflow-x-auto rounded-lg border border-slate-200">
              <table className="w-full text-left text-xs">
                <thead className="bg-slate-50 border-b border-slate-200 text-slate-600 font-semibold">
                  <tr>
                    <th className="p-3">Expense #</th>
                    <th className="p-3">Date</th>
                    <th className="p-3">Category</th>
                    <th className="p-3">Description</th>
                    <th className="p-3">Trip</th>
                    <th className="p-3 text-right">Amount</th>
                    <th className="p-3">Status</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {expenses.map((e) => (
                    <tr key={e.id} className="hover:bg-slate-50/50">
                      <td className="p-3 font-mono font-medium text-slate-900">{e.expense_no || e.id.slice(0, 8)}</td>
                      <td className="p-3 text-slate-700">{formatDate(e.expense_date, 'short')}</td>
                      <td className="p-3 font-semibold text-brand-900 capitalize">{(e as any).category_name || (e as any).expense_category || 'General'}</td>
                      <td className="p-3 text-slate-600 max-w-xs truncate">{e.description || '—'}</td>
                      <td className="p-3 text-slate-600">
                        {e.trip ? (
                          <Link to={`/app/trips/${e.trip}`} className="text-brand-800 hover:underline font-mono">
                            {(e as any).trip_no || 'Trip'}
                          </Link>
                        ) : (
                          '—'
                        )}
                      </td>
                      <td className="p-3 text-right font-mono font-bold text-slate-900 whitespace-nowrap tabular-nums">
                        {formatCurrency(Number(e.amount || 0))}
                      </td>
                      <td className="p-3">
                        <StatusBadge status={e.status || 'submitted'} />
                      </td>
                    </tr>
                  ))}
                  {expenses.length === 0 && (
                    <tr>
                      <td colSpan={7} className="p-6 text-center text-slate-400 italic">
                        No expenses logged for this vehicle yet.
                      </td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>
          </div>
        )}

        {tab === 'pnl' && (
          <div className="p-4 space-y-4">
            <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2 border-b border-slate-100 pb-3">
              <div>
                <h3 className="text-sm font-semibold text-slate-900">Vehicle Profit & Loss (P&L)</h3>
                <p className="text-xs text-slate-500">Live operational financial analytics, revenue yield, and direct cost attribution for Unit {vehicle.unit_no}.</p>
              </div>
              <Link to="/app/finance/vehicle-pnl">
                <Button variant="outline" size="xs">
                  Full Fleet P&L Matrix
                </Button>
              </Link>
            </div>

            {pnlRows.length > 0 ? (
              pnlRows.map((row, idx) => (
                <div key={idx} className="space-y-4">
                  <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
                    <div className="rounded-lg border border-slate-200 bg-emerald-50/50 p-3.5">
                      <p className="text-xs font-medium text-emerald-800">Total Revenue</p>
                      <p className="mt-1 text-xl font-bold text-emerald-700">
                        {formatCurrency(Number(row.total_revenue || 0))}
                      </p>
                      <p className="text-[11px] text-slate-500 mt-1">{row.trip_count || 0} revenue trips</p>
                    </div>
                    <div className="rounded-lg border border-slate-200 bg-rose-50/50 p-3.5">
                      <p className="text-xs font-medium text-rose-800">Total Operating Costs</p>
                      <p className="mt-1 text-xl font-bold text-rose-700">
                        {formatCurrency(Number(row.total_cost || 0))}
                      </p>
                      <p className="text-[11px] text-slate-500 mt-1">Direct & allocated cost</p>
                    </div>
                    <div className="rounded-lg border border-slate-200 bg-brand-50/50 p-3.5">
                      <p className="text-xs font-medium text-brand-800">Gross Margin</p>
                      <p className="mt-1 text-xl font-bold text-brand-900">
                        {formatCurrency(Number(row.gross_margin || 0))}
                      </p>
                      <p className="text-[11px] font-semibold text-brand-700 mt-1">
                        {row.gross_margin_pct ? `${Number(row.gross_margin_pct).toFixed(1)}%` : '—'}
                      </p>
                    </div>
                    <div className="rounded-lg border border-slate-200 bg-slate-50 p-3.5">
                      <p className="text-xs font-medium text-slate-600">Unit Distance & Yield</p>
                      <p className="mt-1 text-xl font-bold text-slate-900">
                        {Number(row.km_driven || 0).toLocaleString()} km
                      </p>
                      <p className="text-[11px] text-slate-500 mt-1">
                        Rev/KM: {row.revenue_per_km ? `${formatCurrency(row.revenue_per_km)}/km` : '—'}
                      </p>
                    </div>
                  </div>

                  <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                    <div className="rounded-lg border border-slate-200 p-4">
                      <h4 className="text-xs font-semibold uppercase tracking-wider text-slate-500 mb-3">Cost Breakdown</h4>
                      <div className="space-y-2 text-xs">
                        <div className="flex justify-between py-1 border-b border-slate-100">
                          <span className="text-slate-600">Fuel Cost</span>
                          <span className="font-semibold text-slate-900">{formatCurrency(Number(row.fuel_cost || 0))}</span>
                        </div>
                        <div className="flex justify-between py-1 border-b border-slate-100">
                          <span className="text-slate-600">Driver Cost</span>
                          <span className="font-semibold text-slate-900">{formatCurrency(Number(row.driver_cost || 0))}</span>
                        </div>
                        <div className="flex justify-between py-1 border-b border-slate-100">
                          <span className="text-slate-600">Maintenance & Repair</span>
                          <span className="font-semibold text-slate-900">{formatCurrency(Number(row.maintenance_cost || row.repair_cost || 0))}</span>
                        </div>
                        <div className="flex justify-between py-1 border-b border-slate-100">
                          <span className="text-slate-600">Tyre Cost</span>
                          <span className="font-semibold text-slate-900">{formatCurrency(Number(row.tyre_cost || 0))}</span>
                        </div>
                        <div className="flex justify-between py-1 border-b border-slate-100">
                          <span className="text-slate-600">Tolls & Direct Costs</span>
                          <span className="font-semibold text-slate-900">{formatCurrency(Number(row.toll_cost || row.other_operating_cost || 0))}</span>
                        </div>
                        <div className="flex justify-between py-1">
                          <span className="text-slate-600">Allocated Overheads</span>
                          <span className="font-semibold text-slate-900">{formatCurrency(Number(row.allocated_overheads || 0))}</span>
                        </div>
                      </div>
                    </div>

                    <div className="rounded-lg border border-slate-200 p-4">
                      <h4 className="text-xs font-semibold uppercase tracking-wider text-slate-500 mb-3">Efficiency Metrics</h4>
                      <div className="space-y-2 text-xs">
                        <div className="flex justify-between py-1 border-b border-slate-100">
                          <span className="text-slate-600">Cost Per KM</span>
                          <span className="font-semibold text-slate-900">{row.cost_per_km ? `${formatCurrency(row.cost_per_km)}/km` : '—'}</span>
                        </div>
                        <div className="flex justify-between py-1 border-b border-slate-100">
                          <span className="text-slate-600">Fuel Cost Per KM</span>
                          <span className="font-semibold text-slate-900">{row.fuel_cost_per_km ? `${formatCurrency(row.fuel_cost_per_km)}/km` : '—'}</span>
                        </div>
                        <div className="flex justify-between py-1 border-b border-slate-100">
                          <span className="text-slate-600">Maintenance Per KM</span>
                          <span className="font-semibold text-slate-900">{row.maintenance_cost_per_km ? `${formatCurrency(row.maintenance_cost_per_km)}/km` : '—'}</span>
                        </div>

                        <div className="flex justify-between py-1">
                          <span className="text-slate-600">Fleet Utilization</span>
                          <span className="font-semibold text-slate-900">{row.utilization_pct ? `${Number(row.utilization_pct).toFixed(1)}%` : '—'}</span>
                        </div>
                      </div>
                    </div>
                  </div>
                </div>
              ))
            ) : (
              <div className="space-y-4">
                <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
                  <div className="rounded-lg border border-slate-200 bg-slate-50 p-3.5">
                    <p className="text-xs font-medium text-slate-500">Direct Fuel Logged</p>
                    <p className="mt-1 text-lg font-bold text-rose-600">
                      {formatCurrency(fuelTransactions.reduce((acc, f) => acc + (Number(f.total_cost) || 0), 0))}
                    </p>
                  </div>
                  <div className="rounded-lg border border-slate-200 bg-slate-50 p-3.5">
                    <p className="text-xs font-medium text-slate-500">Expenses Logged</p>
                    <p className="mt-1 text-lg font-bold text-rose-600">
                      {formatCurrency(expenses.reduce((acc, e) => acc + (Number(e.amount) || 0), 0))}
                    </p>
                  </div>
                  <div className="rounded-lg border border-slate-200 bg-slate-50 p-3.5">
                    <p className="text-xs font-medium text-slate-500">Total Work Orders</p>
                    <p className="mt-1 text-lg font-bold text-slate-800">{maintenanceJobs.length}</p>
                  </div>
                  <div className="rounded-lg border border-slate-200 bg-slate-50 p-3.5">
                    <p className="text-xs font-medium text-slate-500">Total Dispatched Trips</p>
                    <p className="mt-1 text-lg font-bold text-brand-700">{trips.length}</p>
                  </div>
                </div>
                <div className="rounded-xl border border-slate-200 p-6 text-center text-xs text-slate-400">
                  Detailed P&L period statement for this vehicle is computed during monthly close. Direct operating logs above reflect real-time costs recorded to date.
                </div>
              </div>
            )}
          </div>
        )}
      </Card>

      {/* Edit Vehicle Modal */}
      <VehicleModal
        open={showEdit}
        onClose={() => setShowEdit(false)}
        vehicle={vehicle}
        onSaved={(updated) => setVehicle(updated)}
      />

      {/* Update Odometer Modal */}
      <Modal
        open={showOdometerModal}
        onClose={handleCloseOdometerModal}
        dirty={isOdometerDirty}
        title="Update Odometer"
        subtitle={`Current reading: ${Number(vehicle.current_odometer_km || 0).toLocaleString()} km`}
        size="sm"
      >
        <form onSubmit={handleUpdateOdometer} className="space-y-4">
          <Field label="New Odometer (km)" required error={odometerError}>
            <Input
              type="number"
              step="any"
              value={newOdometer}
              onChange={(e) => setNewOdometer(e.target.value)}
              placeholder="e.g. 154200"
              autoFocus
            />
          </Field>
          <Field label="Reason for Update" required>
            <Input
              type="text"
              value={odometerReason}
              onChange={(e) => setOdometerReason(e.target.value)}
              placeholder="e.g. Workshop routine calibration / physical check"
              required
            />
          </Field>
          <div className="flex justify-end gap-2 pt-2 border-t border-slate-100">
            <Button variant="secondary" type="button" onClick={handleCloseOdometerModal}>
              Cancel
            </Button>
            <Button type="submit" loading={updatingOdometer}>
              Save Reading
            </Button>
          </div>
        </form>
      </Modal>

      {/* Attach Trailer Modal */}
      <Modal
        open={showAttachModal}
        onClose={handleCloseAttachModal}
        dirty={isAttachDirty}
        title="Attach Trailer / Container"
        subtitle={`Coupling prime mover ${vehicle.unit_no} to an unattached trailer or container.`}
        size="md"
      >
        <form onSubmit={handleAttachTrailer} className="space-y-4">
          {availableTrailers.length === 0 ? (
            <div className="rounded-xl border border-amber-200 bg-amber-50 p-4 text-xs text-amber-800">
              <p className="font-semibold text-amber-900">No attachable trailers or containers available.</p>
              <p className="mt-1">
                There are no unattached trailers or containers belonging to this company.
                All units may already be attached to prime movers or none exist in the fleet.
              </p>
            </div>
          ) : (
            <Field label="Select Trailer / Container" required error={attachError}>
              <Select
                value={selectedTrailerId}
                onChange={(e) => setSelectedTrailerId(e.target.value)}
                options={availableTrailers.map((t) => ({
                  label: `${t.unit_no} — ${t.registration_no} (${t.vehicle_type_code || t.vehicle_type_category})`,
                  value: t.id,
                }))}
                placeholder="Select trailer or container"
              />
            </Field>
          )}
          <Field label="Reason / Notes">
            <Input
              value={attachReason}
              onChange={(e) => setAttachReason(e.target.value)}
              placeholder="e.g. Assigned to Karachi-Lahore lane"
            />
          </Field>
          <div className="flex justify-end gap-2 pt-2 border-t border-slate-100">
            <Button variant="secondary" type="button" onClick={handleCloseAttachModal}>
              Cancel
            </Button>
            <Button type="submit" loading={attaching} disabled={availableTrailers.length === 0}>
              Confirm Attachment
            </Button>
          </div>
        </form>
      </Modal>

      {/* Change Status Modal */}
      <Modal
        open={showStatusModal}
        onClose={handleCloseStatusModal}
        dirty={isStatusDirty}
        title="Update Operational Status"
        subtitle={`Current status: ${vehicle.current_status || 'available'}`}
        size="sm"
      >
        <form onSubmit={handleUpdateStatus} className="space-y-4">
          <Field label="New Status" required>
            <Select
              value={newStatus}
              onChange={(e) => setNewStatus(e.target.value)}
              options={[
                { label: 'Available', value: 'available' },
                { label: 'Assigned', value: 'assigned' },
                { label: 'On Trip', value: 'on_trip' },
                { label: 'In Workshop', value: 'in_workshop' },
                { label: 'Out of Service', value: 'out_of_service' },
                { label: 'Disposed', value: 'disposed' },
              ]}
            />
          </Field>
          <div className="flex justify-end gap-2 pt-2 border-t border-slate-100">
            <Button variant="secondary" type="button" onClick={handleCloseStatusModal}>
              Cancel
            </Button>
            <Button type="submit" loading={updatingStatus}>
              Update Status
            </Button>
          </div>
        </form>
      </Modal>

      {/* Run Depreciation Modal */}
      <Modal
        open={showRunDeprecModal}
        onClose={() => setShowRunDeprecModal(false)}
        title="Execute Asset Depreciation Run"
        subtitle={`Vehicle ${vehicle.unit_no} — Method: ${assetBook?.depreciation_method?.replace('_', ' ') || 'Straight Line'}`}
        size="sm"
      >
        <form onSubmit={handleExecuteDepreciation} className="space-y-4">
          {deprecError && (
            <div className="p-3 text-xs bg-rose-50 text-rose-700 border border-rose-200 rounded-lg">
              {deprecError}
            </div>
          )}
          <Field label="Financial Period" required>
            <Select
              value={selectedPeriodId}
              onChange={(e) => setSelectedPeriodId(e.target.value)}
              options={financialPeriods.map((p) => ({
                label: `${formatPeriodLabel(p)} (${p.status || 'open'})`,
                value: p.id,
              }))}
              placeholder="Select active financial period"
            />
          </Field>
          <p className="text-xs text-slate-500">
            Running depreciation will calculate the period amount based on vehicle book value and useful life, posting an entry to this asset book.
          </p>
          <div className="flex justify-end gap-2 pt-2 border-t border-slate-100">
            <Button variant="secondary" type="button" onClick={() => setShowRunDeprecModal(false)}>
              Cancel
            </Button>
            <Button type="submit" loading={runningDeprec} disabled={!selectedPeriodId}>
              Run Depreciation
            </Button>
          </div>
        </form>
      </Modal>

      {/* Register Asset Modal */}
      <Modal
        open={showRegisterAssetModal}
        onClose={() => setShowRegisterAssetModal(false)}
        title={`Register Fixed Asset — ${vehicle.unit_no}`}
        subtitle="Capitalize vehicle and initialize depreciation parameters"
        size="md"
      >
        <form onSubmit={handleRegisterAsset} className="space-y-4">
          {registerAssetError && (
            <div className="p-3 text-xs bg-rose-50 text-rose-700 border border-rose-200 rounded-lg">
              {registerAssetError}
            </div>
          )}
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <Field label="Capitalized Acquisition Cost" required>
              <Input
                type="number"
                step="0.01"
                min="0"
                placeholder="e.g. 250000.00"
                value={assetAcquisitionCost}
                onChange={(e) => setAssetAcquisitionCost(e.target.value)}
                required
              />
            </Field>
            <Field label="Acquisition Date" required>
              <Input
                type="date"
                value={assetAcquisitionDate}
                onChange={(e) => setAssetAcquisitionDate(e.target.value)}
                required
              />
            </Field>
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <Field label="Useful Life (Months)" required>
              <Input
                type="number"
                min="1"
                step="1"
                placeholder="60"
                value={assetUsefulLifeMonths}
                onChange={(e) => setAssetUsefulLifeMonths(e.target.value)}
                required
              />
            </Field>
            <Field label="Salvage / Residual Value" required>
              <Input
                type="number"
                step="0.01"
                min="0"
                placeholder="0.00"
                value={assetResidualValue}
                onChange={(e) => setAssetResidualValue(e.target.value)}
                required
              />
            </Field>
          </div>
          <Field label="Depreciation Method" required>
            <Select
              value={assetDeprecMethod}
              onChange={(e) => setAssetDeprecMethod(e.target.value as any)}
              options={[{ label: 'Straight Line', value: 'straight_line' }]}
            />
          </Field>
          <div className="flex justify-end gap-2 pt-2 border-t border-slate-100">
            <Button variant="secondary" type="button" onClick={() => setShowRegisterAssetModal(false)}>
              Cancel
            </Button>
            <Button type="submit" loading={registeringAsset}>
              Register Asset
            </Button>
          </div>
        </form>
      </Modal>

      {/* Dispose Vehicle Modal */}
      <Modal
        open={showDisposeModal}
        onClose={() => setShowDisposeModal(false)}
        title={`Dispose Vehicle Asset — ${vehicle.unit_no}`}
        subtitle={`Current Net Book Value: ${formatCurrency(currentNbv)}`}
        size="md"
      >
        <form onSubmit={handleExecuteDisposal} className="space-y-4">
          {disposeError && (
            <div className="p-3 text-xs bg-rose-50 text-rose-700 border border-rose-200 rounded-lg">
              {disposeError}
            </div>
          )}
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <Field label="Disposal Date" required>
              <Input
                type="date"
                value={disposalDate}
                onChange={(e) => setDisposalDate(e.target.value)}
                required
              />
            </Field>
            <Field label="Disposal / Sale Price" required>
              <Input
                type="number"
                step="0.01"
                min="0"
                placeholder="0.00"
                value={disposalValue}
                onChange={(e) => setDisposalValue(e.target.value)}
                required
              />
            </Field>
          </div>
          <div className="p-3 rounded-lg bg-slate-50 border border-slate-200 flex justify-between items-center text-xs">
            <span className="text-slate-600">Calculated Gain / Loss:</span>
            <span className={`font-bold text-sm ${(parseFloat(disposalValue || '0') - currentNbv) >= 0 ? 'text-emerald-700' : 'text-rose-700'}`}>
              {formatCurrency(parseFloat(disposalValue || '0') - currentNbv)}
            </span>
          </div>
          <Field label="Disposal Reason" required>
            <Input
              placeholder="e.g. Sold to secondary fleet operator / End of economic life"
              value={disposalReason}
              onChange={(e) => setDisposalReason(e.target.value)}
              required
            />
          </Field>
          <div className="flex justify-end gap-2 pt-2 border-t border-slate-100">
            <Button variant="secondary" type="button" onClick={() => setShowDisposeModal(false)}>
              Cancel
            </Button>
            <Button variant="danger" type="submit" loading={disposing}>
              Confirm Disposal
            </Button>
          </div>
        </form>
      </Modal>
    </div>

  );
}

function InfoItem({ icon: Icon, label, value }: { icon: any; label: string; value: string }) {
  return (
    <div className="flex items-start gap-3 rounded-xl border border-slate-100 bg-slate-50/50 p-3.5">
      <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-white text-brand-700 shadow-xs">
        <Icon size={17} />
      </span>
      <div>
        <p className="text-xs font-medium text-slate-500">{label}</p>
        <p className="mt-0.5 text-sm font-semibold text-brand-950">{value}</p>
      </div>
    </div>
  );
}
