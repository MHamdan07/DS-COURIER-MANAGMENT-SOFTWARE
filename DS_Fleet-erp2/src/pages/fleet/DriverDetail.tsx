import { useEffect, useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';
import {
  CreditCard,
  UserRound,
  Truck,
  FileCheck,
  AlertOctagon,
  Phone,
  MapPin,
  Plus,
  Unlink,
  Edit2,
  ArrowLeft,
  CheckCircle,
} from 'lucide-react';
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
import { formatCurrency, formatDate, formatDateTime } from '@/lib/format';
import {
  masterdataApi,
  extractResults,
  type Driver,
  type DriverLicense,
  type DriverAssignment,
  type Incident,
  type Vehicle,
} from '@/lib/masterdataApi';
import { opsApi, type Trip } from '@/lib/opsApi';
import {
  costsApi,
  type FuelTransaction,
  type DriverAdvance,
  type Incentive,
  type Expense,
} from '@/lib/costsApi';
import { DocumentsPanel } from '@/components/masterdata/DocumentsPanel';
import { DriverModal } from './components/NewDriverModal';
import { extractFieldErrors } from '@/lib/errorUtils';

export function DriverDetail() {
  const { id = '' } = useParams();
  const navigate = useNavigate();
  const { can } = useAuth();
  const toast = useToast();

  const [tab, setTab] = useState<
    | 'overview'
    | 'trips'
    | 'fuel'
    | 'advances'
    | 'incentives'
    | 'expenses'
    | 'licenses'
    | 'assignments'
    | 'incidents'
    | 'documents'
  >('overview');
  const [driver, setDriver] = useState<Driver | null>(null);
  const [licenses, setLicenses] = useState<DriverLicense[]>([]);
  const [assignments, setAssignments] = useState<DriverAssignment[]>([]);
  const [incidents, setIncidents] = useState<Incident[]>([]);
  const [trips, setTrips] = useState<Trip[]>([]);
  const [fuelTransactions, setFuelTransactions] = useState<FuelTransaction[]>([]);
  const [advances, setAdvances] = useState<DriverAdvance[]>([]);
  const [incentives, setIncentives] = useState<Incentive[]>([]);
  const [expenses, setExpenses] = useState<Expense[]>([]);
  const [loading, setLoading] = useState(true);

  // Modals state
  const [showEdit, setShowEdit] = useState(false);

  // License renewal/add modal
  const [showLicenseModal, setShowLicenseModal] = useState(false);
  const [licenseNo, setLicenseNo] = useState('');
  const [licenseClass, setLicenseClass] = useState('Heavy Truck (Category 6)');
  const [licenseIssue, setLicenseIssue] = useState('');
  const [licenseExpiry, setLicenseExpiry] = useState('');
  const [savingLicense, setSavingLicense] = useState(false);
  const [licenseErrors, setLicenseErrors] = useState<Record<string, string>>({});

  // Vehicle assignment modal
  const [showAssignModal, setShowAssignModal] = useState(false);
  const [availableVehicles, setAvailableVehicles] = useState<Vehicle[]>([]);
  const [selectedVehicleId, setSelectedVehicleId] = useState('');
  const [assigning, setAssigning] = useState(false);
  const [assignError, setAssignError] = useState('');

  const loadData = async (_signal?: AbortSignal) => {
    setLoading(true);
    try {
      const d = await masterdataApi.drivers.get(id);
      setDriver(d);

      const [licRes, assignRes, incRes, tripRes, fuelRes, advRes, incenRes, expRes] = await Promise.allSettled([
        masterdataApi.driverLicenses.list({ driver_id: id }),
        masterdataApi.driverAssignments.list({ driver: id }),
        masterdataApi.incidents.list({ driver: id }),
        opsApi.trips.list({ driver: id, page_size: 100 }),
        costsApi.fuel.list({ driver: id, page_size: 100 }),
        costsApi.cashAdvances.list({ driver: id, page_size: 100 }),
        costsApi.incentives.list({ driver: id, page_size: 100 }),
        costsApi.expenses.list({ driver: id, page_size: 100 }),
      ]);

      if (licRes.status === 'fulfilled') {
        setLicenses(extractResults(licRes.value).filter((l: any) => l.driver === id || l.driver_id === id));
      }
      if (assignRes.status === 'fulfilled') {
        setAssignments(extractResults(assignRes.value).filter((a: any) => a.driver === id || a.driver_id === id));
      }
      if (incRes.status === 'fulfilled') {
        setIncidents(extractResults(incRes.value).filter((i: any) => i.driver === id || i.driver_id === id));
      }
      if (tripRes.status === 'fulfilled') {
        setTrips(extractResults(tripRes.value).filter((t: any) => t.driver === id || t.driver_id === id));
      }
      if (fuelRes.status === 'fulfilled') {
        const items = extractResults<FuelTransaction>(fuelRes.value as any);
        setFuelTransactions(items.filter((f: any) => f.driver === id || f.driver_id === id));
      }
      if (advRes.status === 'fulfilled') {
        const items = extractResults<DriverAdvance>(advRes.value as any);
        setAdvances(items.filter((a: any) => a.driver === id || a.driver_id === id));
      }
      if (incenRes.status === 'fulfilled') {
        const items = extractResults<Incentive>(incenRes.value as any);
        setIncentives(items.filter((i: any) => i.driver === id || i.driver_id === id));
      }
      if (expRes.status === 'fulfilled') {
        const items = extractResults<Expense>(expRes.value as any);
        setExpenses(items.filter((e: any) => e.driver === id || e.driver_id === id));
      }
    } catch {
      setDriver(null);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    const ctrl = new AbortController();
    void loadData(ctrl.signal);
    return () => ctrl.abort();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [id]);

  const activeAssignment = assignments.find((a) => !a.assigned_to);
  const currentLicense = licenses.find((l) => l.is_current) || licenses[0];

  const handleAddLicense = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!licenseNo.trim()) {
      setLicenseErrors({ license_no: 'License number is required' });
      return;
    }
    if (!licenseExpiry) {
      setLicenseErrors({ expiry_date: 'Expiry date is required' });
      return;
    }

    setSavingLicense(true);
    setLicenseErrors({});
    try {
      await masterdataApi.drivers.addLicense(id, {
        license_no: licenseNo.trim(),
        license_class: licenseClass || undefined,
        issue_date: licenseIssue || undefined,
        expiry_date: licenseExpiry,
        is_current: true,
      });
      toast({ type: 'success', title: 'License registered / renewed' });
      setShowLicenseModal(false);
      void loadData();
    } catch (err) {
      const fieldErrors = extractFieldErrors(err);
      if (Object.keys(fieldErrors).length > 0) {
        setLicenseErrors(fieldErrors);
      } else {
        toast({ type: 'error', title: 'Could not record license', description: err instanceof Error ? err.message : '' });
      }
    } finally {
      setSavingLicense(false);
    }
  };

  const isLicenseDirty = Boolean(licenseNo.trim() || licenseClass.trim() || licenseIssue || licenseExpiry);
  const handleCloseLicenseModal = () => {
    if (isLicenseDirty && !window.confirm('Discard changes?')) return;
    setShowLicenseModal(false);
  };

  const openAssignModal = async () => {
    setAssignError('');
    setSelectedVehicleId('');
    try {
      const res = await masterdataApi.vehicles.list({ page_size: 100 });
      const vehs = extractResults(res);
      setAvailableVehicles(vehs);
      if (vehs.length > 0) setSelectedVehicleId(vehs[0].id);
      setShowAssignModal(true);
    } catch (err) {
      toast({ type: 'error', title: 'Could not load vehicles', description: err instanceof Error ? err.message : '' });
    }
  };

  const isAssignDirty = Boolean(selectedVehicleId);
  const handleCloseAssignModal = () => {
    if (isAssignDirty && !window.confirm('Discard changes?')) return;
    setShowAssignModal(false);
  };

  const handleAssignVehicle = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedVehicleId) {
      setAssignError('Select a vehicle');
      return;
    }
    setAssigning(true);
    setAssignError('');
    try {
      await masterdataApi.drivers.assign(id, {
        vehicle_id: selectedVehicleId,
      });
      toast({ type: 'success', title: 'Vehicle assigned to driver' });
      setShowAssignModal(false);
      void loadData();
    } catch (err) {
      const fieldErrors = extractFieldErrors(err);
      setAssignError(fieldErrors.vehicle_id || (err instanceof Error ? err.message : 'Assignment failed'));
    } finally {
      setAssigning(false);
    }
  };

  const handleUnassignVehicle = async () => {
    if (!window.confirm('Unassign driver from current vehicle?')) return;
    try {
      await masterdataApi.drivers.unassign(id);
      toast({ type: 'success', title: 'Driver unassigned from vehicle' });
      void loadData();
    } catch (err) {
      toast({ type: 'error', title: 'Could not unassign vehicle', description: err instanceof Error ? err.message : '' });
    }
  };

  if (loading) {
    return <div className="p-10 text-center text-sm text-slate-400">Loading driver profile...</div>;
  }

  if (!driver) {
    return (
      <div>
        <PageHeader
          title="Driver Not Found"
          breadcrumbs={[{ label: 'Fleet' }, { label: 'Drivers', to: '/app/fleet/drivers' }]}
        />
        <Card>
          <EmptyState
            title="Driver not found"
            description="The requested driver record does not exist or you do not have permission to view it."
            action={
              <Button variant="outline" size="sm" icon={ArrowLeft} onClick={() => navigate('/app/fleet/drivers')}>
                Back to Drivers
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
        title={driver.full_name}
        description={`Employee Code: ${driver.employee_code} · Branch: ${driver.home_branch_code || '—'}`}
        breadcrumbs={[
          { label: 'Fleet' },
          { label: 'Drivers', to: '/app/fleet/drivers' },
          { label: driver.full_name },
        ]}
        actions={
          <div className="flex flex-wrap items-center gap-2">
            <StatusBadge status={driver.status || 'active'} />
            {can('drivers:write') && (
              <>
                <Button
                  variant="outline"
                  size="sm"
                  icon={FileCheck}
                  onClick={() => {
                    setLicenseNo(currentLicense?.license_no || '');
                    setLicenseClass(currentLicense?.license_class || 'Heavy Truck (Category 6)');
                    setLicenseIssue('');
                    setLicenseExpiry('');
                    setLicenseErrors({});
                    setShowLicenseModal(true);
                  }}
                >
                  Renew / Add License
                </Button>
                {activeAssignment ? (
                  <Button variant="outline" size="sm" icon={Unlink} onClick={handleUnassignVehicle}>
                    Unassign ({activeAssignment.vehicle_unit_no})
                  </Button>
                ) : (
                  <Button variant="outline" size="sm" icon={Truck} onClick={openAssignModal}>
                    Assign Vehicle
                  </Button>
                )}
                <Button variant="outline" size="sm" icon={Edit2} onClick={() => setShowEdit(true)}>
                  Edit Driver
                </Button>
              </>
            )}
          </div>
        }
      />

      {/* KPI Overview */}
      <div className="mb-5 grid grid-cols-2 gap-4 lg:grid-cols-4">
        <Card className="px-4 py-3.5">
          <p className="text-xs font-medium text-slate-500">Assigned Vehicle</p>
          <p className="mt-1 font-display text-lg font-bold text-brand-900 truncate">
            {activeAssignment ? `Unit ${activeAssignment.vehicle_unit_no}` : 'None (Available)'}
          </p>
          {activeAssignment && (
            <p className="text-[11px] text-slate-400">Since {formatDate(activeAssignment.assigned_from, 'short')}</p>
          )}
        </Card>
        <Card className="px-4 py-3.5">
          <p className="text-xs font-medium text-slate-500">Primary License</p>
          <p className="mt-1 font-display text-base font-bold text-slate-800 truncate">
            {currentLicense?.license_no || 'No license on file'}
          </p>
          {currentLicense?.expiry_date && (
            <p className="text-[11px] text-slate-400">Expires {formatDate(currentLicense.expiry_date, 'short')}</p>
          )}
        </Card>
        <Card className="px-4 py-3.5">
          <p className="text-xs font-medium text-slate-500">Total Safety Incidents</p>
          <p className="mt-1 font-display text-2xl font-bold text-rose-600">{incidents.length}</p>
        </Card>
        <Card className="px-4 py-3.5">
          <p className="text-xs font-medium text-slate-500">Contact Number</p>
          <p className="mt-1 font-display text-base font-bold text-slate-800 truncate">
            {driver.phone || 'No phone recorded'}
          </p>
        </Card>
      </div>

      {/* Detail Tabs */}
      <Card className="mb-5">
        <Tabs
          className="px-5 pt-3"
          value={tab}
          onChange={(t) => setTab(t as any)}
          tabs={[
            { id: 'overview', label: 'Overview' },
            { id: 'trips', label: 'Trips', count: trips.length },
            { id: 'fuel', label: 'Fuel Vouchers', count: fuelTransactions.length },
            { id: 'advances', label: 'Cash Advances', count: advances.length },
            { id: 'incentives', label: 'Incentives', count: incentives.length },
            { id: 'expenses', label: 'Expenses', count: expenses.length },
            { id: 'licenses', label: 'Licenses & Endorsements', count: licenses.length },
            { id: 'assignments', label: 'Vehicle Assignment History', count: assignments.length },
            { id: 'incidents', label: 'Incidents & Violations', count: incidents.length },
            { id: 'documents', label: 'Documents & Compliance' },
          ]}
        />

        {tab === 'overview' && (
          <CardBody className="grid grid-cols-1 gap-x-6 gap-y-4 sm:grid-cols-2 lg:grid-cols-3">
            <InfoItem icon={UserRound} label="Full Name" value={driver.full_name} />
            <InfoItem icon={UserRound} label="Employee Code" value={driver.employee_code} />
            <InfoItem icon={CreditCard} label="CNIC / National ID" value={driver.cnic || '—'} />
            <InfoItem icon={Phone} label="Contact Phone" value={driver.phone || '—'} />
            <InfoItem icon={MapPin} label="Home Branch" value={driver.home_branch_code || '—'} />
            <InfoItem icon={MapPin} label="Residential Address" value={driver.address || '—'} />
            <InfoItem
              icon={Truck}
              label="Current Vehicle"
              value={activeAssignment ? `Unit ${activeAssignment.vehicle_unit_no}` : 'Unassigned'}
            />
          </CardBody>
        )}

        {tab === 'licenses' && (
          <CardBody className="p-0">
            <div className="flex items-center justify-between border-b border-slate-100 p-4">
              <div>
                <h3 className="text-sm font-semibold text-brand-950">Driving Licenses</h3>
                <p className="text-xs text-slate-500">Official commercial driver licenses (HTV/LTV) and fitness verifications.</p>
              </div>
              {can('drivers:write') && (
                <Button variant="primary" size="sm" icon={Plus} onClick={() => setShowLicenseModal(true)}>
                  Add / Renew License
                </Button>
              )}
            </div>

            {licenses.length === 0 ? (
              <div className="p-8 text-center text-xs text-slate-400">No licenses recorded.</div>
            ) : (
              <div className="divide-y divide-slate-100">
                {licenses.map((lic) => (
                  <div key={lic.id} className="flex flex-col gap-2 p-4 sm:flex-row sm:items-center sm:justify-between">
                    <div>
                      <div className="flex items-center gap-2">
                        <span className="font-semibold text-brand-950 font-mono">{lic.license_no}</span>
                        {lic.license_class && <Badge tone="brand">{lic.license_class}</Badge>}
                        {lic.is_current ? (
                          <Badge tone="success" className="gap-1">
                            <CheckCircle size={11} /> Current
                          </Badge>
                        ) : (
                          <Badge tone="neutral">Archived / Superseded</Badge>
                        )}
                      </div>
                      <p className="mt-1 text-xs text-slate-400">
                        {lic.issue_date && `Issued: ${formatDate(lic.issue_date, 'short')} · `}
                        Expires: <span className="font-medium text-slate-700">{formatDate(lic.expiry_date, 'short')}</span>
                      </p>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </CardBody>
        )}

        {tab === 'assignments' && (
          <CardBody className="p-0">
            <div className="flex items-center justify-between border-b border-slate-100 p-4">
              <div>
                <h3 className="text-sm font-semibold text-brand-950">Vehicle Assignments</h3>
                <p className="text-xs text-slate-500">Roster tracking vehicle usage and driver tenure.</p>
              </div>
              {can('drivers:write') && !activeAssignment && (
                <Button variant="primary" size="sm" icon={Plus} onClick={openAssignModal}>
                  Assign Vehicle
                </Button>
              )}
            </div>

            {assignments.length === 0 ? (
              <div className="p-8 text-center text-xs text-slate-400">No vehicle assignments recorded.</div>
            ) : (
              <div className="divide-y divide-slate-100">
                {assignments.map((ass) => (
                  <div key={ass.id} className="flex flex-col gap-2 p-4 sm:flex-row sm:items-center sm:justify-between">
                    <div>
                      <div className="flex items-center gap-2">
                        <span className="font-semibold text-brand-950">Vehicle Unit {ass.vehicle_unit_no}</span>
                        {!ass.assigned_to ? (
                          <Badge tone="brand">Currently Assigned</Badge>
                        ) : (
                          <Badge tone="neutral">Completed</Badge>
                        )}
                      </div>
                      <p className="mt-1 text-xs text-slate-400">
                        From: {formatDate(ass.assigned_from, 'short')}
                        {ass.assigned_to && ` · To: ${formatDate(ass.assigned_to, 'short')}`}
                      </p>
                    </div>
                    {can('drivers:write') && !ass.assigned_to && (
                      <Button variant="outline" size="xs" icon={Unlink} onClick={handleUnassignVehicle}>
                        Unassign
                      </Button>
                    )}
                  </div>
                ))}
              </div>
            )}
          </CardBody>
        )}

        {tab === 'incidents' && (
          <CardBody className="p-0">
            <div className="border-b border-slate-100 p-4">
              <h3 className="text-sm font-semibold text-brand-950">Safety Incidents & Traffic Violations</h3>
              <p className="text-xs text-slate-500">Logged incidents, accident reports, and infractions.</p>
            </div>

            {incidents.length === 0 ? (
              <div className="p-8 text-center text-xs text-slate-400">Clean safety record — no incidents logged.</div>
            ) : (
              <div className="divide-y divide-slate-100">
                {incidents.map((inc) => (
                  <div key={inc.id} className="flex items-start gap-3 p-4">
                    <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-rose-50 text-rose-600">
                      <AlertOctagon size={17} />
                    </span>
                    <div>
                      <div className="flex items-center gap-2">
                        <span className="font-semibold text-brand-950 capitalize">{inc.incident_type.replace(/_/g, ' ')}</span>
                        {inc.vehicle_unit_no && <Badge tone="neutral">Vehicle {inc.vehicle_unit_no}</Badge>}
                      </div>
                      <p className="mt-0.5 text-xs text-slate-400">
                        Date: {formatDate(inc.occurred_at, 'short')}
                      </p>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </CardBody>
        )}

        {tab === 'documents' && (
          <div className="p-4">
            <DocumentsPanel
              entityType="driver"
              entityId={driver.id}
              companyId={driver.company}
            />
          </div>
        )}
        {tab === 'trips' && (
          <div className="p-4 space-y-4">
            <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2 border-b border-slate-100 pb-3">
              <div>
                <h3 className="text-sm font-semibold text-slate-900">Assigned Trips & Deliveries</h3>
                <p className="text-xs text-slate-500">Dispatch assignments and hauling logs driven by {driver.full_name}.</p>
              </div>
              <Link to="/app/trips">
                <Button variant="outline" size="xs">
                  Trips Desk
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
                <p className="text-[11px] font-medium text-slate-500">In Progress</p>
                <p className="mt-0.5 text-lg font-bold text-brand-600">
                  {trips.filter((t) => t.status === 'in_transit' || t.status === 'dispatched' || t.status === 'started').length}
                </p>
              </div>
              <div className="rounded-lg border border-slate-200 bg-slate-50 p-3">
                <p className="text-[11px] font-medium text-slate-500">Total KM Driven</p>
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
                    <th className="p-3">Vehicle</th>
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
                        {t.vehicle ? (
                          <Link to={`/app/fleet/vehicles/${t.vehicle}`} className="text-slate-800 hover:text-brand-800 hover:underline font-semibold font-mono">
                            {t.vehicle_unit_no || 'Vehicle'}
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
                        No trips recorded for this driver yet.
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
                <h3 className="text-sm font-semibold text-slate-900">Fuel Receipts & Vouchers</h3>
                <p className="text-xs text-slate-500">Fuel logs submitted or signed by {driver.full_name}.</p>
              </div>
              <Link to="/app/finance/fuel">
                <Button variant="outline" size="xs">
                  Fuel Desk
                </Button>
              </Link>
            </div>

            {/* KPI Summary */}
            <div className="grid grid-cols-2 gap-3 sm:grid-cols-3">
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
            </div>

            <div className="overflow-x-auto rounded-lg border border-slate-200">
              <table className="w-full text-left text-xs">
                <thead className="bg-slate-50 border-b border-slate-200 text-slate-600 font-semibold">
                  <tr>
                    <th className="p-3">Fuel #</th>
                    <th className="p-3">Date</th>
                    <th className="p-3">Vehicle</th>
                    <th className="p-3">Station / Vendor</th>
                    <th className="p-3 text-right">Litres</th>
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
                      <td className="p-3 font-semibold text-brand-900 font-mono whitespace-nowrap">
                        {f.vehicle ? (
                          <Link to={`/app/fleet/vehicles/${f.vehicle}`} className="hover:underline">
                            {(f as any).vehicle_unit_no || (f as any).unit_no || (f as any).vehicle_plate || 'Vehicle'}
                          </Link>
                        ) : (
                          '—'
                        )}
                      </td>
                      <td className="p-3 text-slate-700 font-medium">
                        {(f as any).station_name || (f as any).vendor_name || f.vendor || '—'}
                      </td>
                      <td className="p-3 text-right font-mono text-slate-800 whitespace-nowrap tabular-nums">{Number(f.litres || 0).toFixed(1)} L</td>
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
                      <td colSpan={8} className="p-6 text-center text-slate-400 italic">
                        No fuel transactions logged by this driver yet.
                      </td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>
          </div>
        )}

        {tab === 'advances' && (
          <div className="p-4 space-y-4">
            <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2 border-b border-slate-100 pb-3">
              <div>
                <h3 className="text-sm font-semibold text-slate-900">Driver Cash Advances</h3>
                <p className="text-xs text-slate-500">Trip per-diems and operational petty cash issued to {driver.full_name}.</p>
              </div>
              <Link to="/app/finance/expenses">
                <Button variant="outline" size="xs">
                  Advances Desk
                </Button>
              </Link>
            </div>

            {/* KPI Summary */}
            <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
              <div className="rounded-lg border border-slate-200 bg-slate-50 p-3">
                <p className="text-[11px] font-medium text-slate-500">Total Advances</p>
                <p className="mt-0.5 text-lg font-bold text-slate-900">{advances.length}</p>
              </div>
              <div className="rounded-lg border border-slate-200 bg-slate-50 p-3">
                <p className="text-[11px] font-medium text-slate-500">Total Issued</p>
                <p className="mt-0.5 text-lg font-bold text-brand-900">
                  {formatCurrency(advances.reduce((acc, a) => acc + (Number(a.amount) || 0), 0))}
                </p>
              </div>
              <div className="rounded-lg border border-slate-200 bg-slate-50 p-3">
                <p className="text-[11px] font-medium text-slate-500">Total Settled</p>
                <p className="mt-0.5 text-lg font-bold text-emerald-600">
                  {formatCurrency(advances.reduce((acc, a) => acc + (Number(a.settled_amount) || 0), 0))}
                </p>
              </div>
              <div className="rounded-lg border border-slate-200 bg-slate-50 p-3">
                <p className="text-[11px] font-medium text-slate-500">Outstanding Balance</p>
                <p className="mt-0.5 text-lg font-bold text-rose-600">
                  {formatCurrency(
                    advances.reduce((acc, a) => acc + (Number(a.remaining_balance || a.balance || 0)), 0),
                  )}
                </p>
              </div>
            </div>

            <div className="overflow-x-auto rounded-lg border border-slate-200">
              <table className="w-full text-left text-xs">
                <thead className="bg-slate-50 border-b border-slate-200 text-slate-600 font-semibold">
                  <tr>
                    <th className="p-3">Advance #</th>
                    <th className="p-3">Issued Date</th>
                    <th className="p-3">Trip</th>
                    <th className="p-3 text-right">Issued Amount</th>
                    <th className="p-3 text-right">Settled Amount</th>
                    <th className="p-3 text-right">Balance</th>
                    <th className="p-3">Status</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {advances.map((a) => (
                    <tr key={a.id} className="hover:bg-slate-50/50">
                      <td className="p-3 font-mono font-semibold text-slate-900">{a.advance_no || a.id.slice(0, 8)}</td>
                      <td className="p-3 text-slate-700">{formatDate(a.issued_at || a.created_at, 'short')}</td>
                      <td className="p-3 text-slate-600">
                        {a.trip ? (
                          <Link to={`/app/trips/${a.trip}`} className="text-brand-800 hover:underline font-mono">
                            Trip
                          </Link>
                        ) : (
                          '—'
                        )}
                      </td>
                      <td className="p-3 text-right font-mono font-semibold text-slate-900">
                        {formatCurrency(Number(a.amount || 0))}
                      </td>
                      <td className="p-3 text-right font-mono text-emerald-600">
                        {formatCurrency(Number(a.settled_amount || 0))}
                      </td>
                      <td className="p-3 text-right font-mono font-bold text-rose-600">
                        {formatCurrency(Number(a.remaining_balance || a.balance || 0))}
                      </td>
                      <td className="p-3">
                        <Badge tone={a.status === 'settled' ? 'success' : 'warning'}>
                          {a.status === 'settled' ? 'Settled' : 'Open'}
                        </Badge>
                      </td>
                    </tr>
                  ))}
                  {advances.length === 0 && (
                    <tr>
                      <td colSpan={7} className="p-6 text-center text-slate-400 italic">
                        No cash advances recorded for this driver.
                      </td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>
          </div>
        )}

        {tab === 'incentives' && (
          <div className="p-4 space-y-4">
            <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2 border-b border-slate-100 pb-3">
              <div>
                <h3 className="text-sm font-semibold text-slate-900">Performance Incentives & Bonuses</h3>
                <p className="text-xs text-slate-500">Trip completion bonuses, safety awards, and mileage rewards for {driver.full_name}.</p>
              </div>
              <Link to="/app/finance/expenses">
                <Button variant="outline" size="xs">
                  Incentives Desk
                </Button>
              </Link>
            </div>

            {/* KPI Summary */}
            <div className="grid grid-cols-2 gap-3 sm:grid-cols-3">
              <div className="rounded-lg border border-slate-200 bg-slate-50 p-3">
                <p className="text-[11px] font-medium text-slate-500">Incentive Claims</p>
                <p className="mt-0.5 text-lg font-bold text-slate-900">{incentives.length}</p>
              </div>
              <div className="rounded-lg border border-slate-200 bg-slate-50 p-3">
                <p className="text-[11px] font-medium text-slate-500">Total Incentive Value</p>
                <p className="mt-0.5 text-lg font-bold text-emerald-600">
                  {formatCurrency(incentives.reduce((acc, i) => acc + (Number(i.amount) || 0), 0))}
                </p>
              </div>
              <div className="rounded-lg border border-slate-200 bg-slate-50 p-3">
                <p className="text-[11px] font-medium text-slate-500">Approved & Payable</p>
                <p className="mt-0.5 text-lg font-bold text-brand-700">
                  {formatCurrency(
                    incentives
                      .filter((i) => i.status === 'approved')
                      .reduce((acc, i) => acc + (Number(i.amount) || 0), 0),
                  )}
                </p>
              </div>
            </div>

            <div className="overflow-x-auto rounded-lg border border-slate-200">
              <table className="w-full text-left text-xs">
                <thead className="bg-slate-50 border-b border-slate-200 text-slate-600 font-semibold">
                  <tr>
                    <th className="p-3">Date</th>
                    <th className="p-3">Incentive Type</th>
                    <th className="p-3">Trip</th>
                    <th className="p-3 text-right">Amount</th>
                    <th className="p-3">Status</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {incentives.map((i) => (
                    <tr key={i.id} className="hover:bg-slate-50/50">
                      <td className="p-3 font-medium text-slate-800">{formatDate(i.incentive_date, 'short')}</td>
                      <td className="p-3 font-semibold text-brand-950 capitalize">{i.incentive_type.replace(/_/g, ' ')}</td>
                      <td className="p-3 text-slate-600">
                        {i.trip ? (
                          <Link to={`/app/trips/${i.trip}`} className="text-brand-800 hover:underline font-mono">
                            Trip
                          </Link>
                        ) : (
                          '—'
                        )}
                      </td>
                      <td className="p-3 text-right font-mono font-bold text-emerald-700">
                        {formatCurrency(Number(i.amount || 0))}
                      </td>
                      <td className="p-3">
                        <StatusBadge status={i.status} />
                      </td>
                    </tr>
                  ))}
                  {incentives.length === 0 && (
                    <tr>
                      <td colSpan={5} className="p-6 text-center text-slate-400 italic">
                        No performance incentives recorded for this driver.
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
                <h3 className="text-sm font-semibold text-slate-900">Driver Incurred Expenses</h3>
                <p className="text-xs text-slate-500">Tolls, parking, allowances, and out-of-pocket reimbursements for {driver.full_name}.</p>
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
                <p className="text-[11px] font-medium text-slate-500">Total Claims</p>
                <p className="mt-0.5 text-lg font-bold text-slate-900">{expenses.length}</p>
              </div>
              <div className="rounded-lg border border-slate-200 bg-slate-50 p-3">
                <p className="text-[11px] font-medium text-slate-500">Total Spend</p>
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
                        No expenses logged for this driver yet.
                      </td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>
          </div>
        )}
      </Card>

      {/* Edit Driver Modal */}
      <DriverModal
        open={showEdit}
        onClose={() => setShowEdit(false)}
        driver={driver}
        onSaved={(updated) => setDriver(updated)}
      />

      {/* Renew / Add License Modal */}
      <Modal
        open={showLicenseModal}
        onClose={handleCloseLicenseModal}
        dirty={isLicenseDirty}
        title="Add or Renew Driver License"
        subtitle={`Register official license details for ${driver.full_name}`}
        size="md"
      >
        <form onSubmit={handleAddLicense} className="space-y-4">
          <Field label="License Number" required error={licenseErrors.license_no}>
            <Input
              value={licenseNo}
              onChange={(e) => setLicenseNo(e.target.value)}
              placeholder="e.g. LIC-DXB-98213"
              error={!!licenseErrors.license_no}
            />
          </Field>

          <Field label="License Class / Category" error={licenseErrors.license_class}>
            <Input
              value={licenseClass}
              onChange={(e) => setLicenseClass(e.target.value)}
              placeholder="e.g. Category 6 (Heavy Truck) or Category 3"
            />
          </Field>

          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            <Field label="Issue Date" error={licenseErrors.issue_date}>
              <Input
                type="date"
                value={licenseIssue}
                onChange={(e) => setLicenseIssue(e.target.value)}
              />
            </Field>

            <Field label="Expiry Date" required error={licenseErrors.expiry_date}>
              <Input
                type="date"
                value={licenseExpiry}
                onChange={(e) => setLicenseExpiry(e.target.value)}
                error={!!licenseErrors.expiry_date}
              />
            </Field>
          </div>

          <div className="flex justify-end gap-2 pt-3 border-t border-slate-100">
            <Button variant="secondary" type="button" onClick={handleCloseLicenseModal}>
              Cancel
            </Button>
            <Button type="submit" loading={savingLicense}>
              Record License
            </Button>
          </div>
        </form>
      </Modal>

      {/* Assign Vehicle Modal */}
      <Modal
        open={showAssignModal}
        onClose={handleCloseAssignModal}
        dirty={isAssignDirty}
        title="Assign Vehicle to Driver"
        subtitle={`Select a vehicle to assign to ${driver.full_name}`}
        size="md"
      >
        <form onSubmit={handleAssignVehicle} className="space-y-4">
          <Field label="Vehicle Unit" required error={assignError}>
            <Select
              value={selectedVehicleId}
              onChange={(e) => setSelectedVehicleId(e.target.value)}
              options={availableVehicles.map((v) => ({
                label: `Unit ${v.unit_no} — ${v.registration_no} (${v.vehicle_type_code})`,
                value: v.id,
              }))}
              placeholder="Select vehicle"
            />
          </Field>
          <div className="flex justify-end gap-2 pt-3 border-t border-slate-100">
            <Button variant="secondary" type="button" onClick={handleCloseAssignModal}>
              Cancel
            </Button>
            <Button type="submit" loading={assigning}>
              Confirm Assignment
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
