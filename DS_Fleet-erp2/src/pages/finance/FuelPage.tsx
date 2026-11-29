import { useCallback, useEffect, useMemo, useState } from 'react';
import { Plus, Send, Edit, Trash2, AlertTriangle } from 'lucide-react';
import { PageHeader } from '@/components/layout/PageHeader';
import { Toolbar } from '@/components/ui/Toolbar';
import { SearchInput } from '@/components/ui/SearchInput';
import { Select } from '@/components/ui/Field';
import { Button } from '@/components/ui/Button';
import { StatusBadge, Badge } from '@/components/ui/Badge';
import { DataTable, type Column } from '@/components/ui/DataTable';
import { useToast } from '@/components/ui/Toast';
import { useAuth } from '@/lib/auth';
import { formatCurrency, formatDateTime } from '@/lib/format';
import { getErrorMessage } from '@/lib/errorUtils';
import { getExceptionBadgeProps, isExceptionCoveredByControlFlags } from '@/lib/exceptionUtils';
import {
  costsApi,
  extractResults,
  type FuelTransaction,
} from '@/lib/costsApi';
import {
  masterdataApi,
  extractResults as extractMdResults,
  type Vehicle,
  type Driver,
  type Location,
  type VendorLookupItem,
} from '@/lib/masterdataApi';
import {
  opsApi,
  extractResults as extractOpsResults,
  type Trip,
  type OperationException,
} from '@/lib/opsApi';
import { FuelModal } from '@/components/costs/FuelModal';

export function FuelPage() {
  const { can } = useAuth();
  const toast = useToast();

  const [fuelRecords, setFuelRecords] = useState<FuelTransaction[]>([]);
  const [vehicles, setVehicles] = useState<Vehicle[]>([]);
  const [drivers, setDrivers] = useState<Driver[]>([]);
  const [trips, setTrips] = useState<Trip[]>([]);
  const [stations, setStations] = useState<Location[]>([]);
  const [vendors, setVendors] = useState<VendorLookupItem[]>([]);
  const [exceptions, setExceptions] = useState<OperationException[]>([]);

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  // Filters
  const [search, setSearch] = useState('');
  const [vehicleFilter, setVehicleFilter] = useState('');
  const [driverFilter, setDriverFilter] = useState('');
  const [tripFilter, setTripFilter] = useState('');
  const [statusFilter, setStatusFilter] = useState('');

  // Modal states
  const [modalOpen, setModalOpen] = useState(false);
  const [fuelToEdit, setFuelToEdit] = useState<FuelTransaction | null>(null);
  const [actionBusyId, setActionBusyId] = useState<string | null>(null);

  // Load data
  const loadData = useCallback(async (signal?: AbortSignal) => {
    setLoading(true);
    try {
      const [fuelRes, vehRes, drvRes, tripRes, locRes, venRes, exRes] = await Promise.all([
        costsApi.fuel.list(
          {
            vehicle: vehicleFilter || undefined,
            driver: driverFilter || undefined,
            trip: tripFilter || undefined,
            status: statusFilter || undefined,
            page_size: 200,
          },
          signal,
        ),
        masterdataApi.vehicles.list({ page_size: 200 }),
        masterdataApi.drivers.list({ page_size: 200 }),
        opsApi.trips.list({ page_size: 200 }),
        masterdataApi.locations.list({ page_size: 200 }),
        masterdataApi.vendors.lookup(),
        opsApi.exceptions.list({ source_module: 'fuel', page_size: 200 }),
      ]);

      setFuelRecords(extractResults(fuelRes));
      setVehicles(extractMdResults(vehRes));
      setDrivers(extractMdResults(drvRes));
      setTrips(extractOpsResults(tripRes));
      setStations(extractMdResults(locRes));
      setVendors(extractMdResults(venRes));
      setExceptions(extractOpsResults(exRes));
      setError(null);
    } catch (err) {
      if ((err as Error)?.name !== 'AbortError' && !signal?.aborted) {
        const msg = getErrorMessage(err, 'Failed to load fuel records.');
        if (msg) setError(msg);
      }
    } finally {
      setLoading(false);
    }
  }, [vehicleFilter, driverFilter, tripFilter, statusFilter]);

  useEffect(() => {
    const ctrl = new AbortController();
    loadData(ctrl.signal);
    return () => ctrl.abort();
  }, [loadData]);

  // Lookup maps
  const vehicleMap = useMemo(() => new Map(vehicles.map((v) => [v.id, v])), [vehicles]);
  const driverMap = useMemo(() => new Map(drivers.map((d) => [d.id, d])), [drivers]);
  const tripMap = useMemo(() => new Map(trips.map((t) => [t.id, t])), [trips]);
  const stationMap = useMemo(() => new Map(stations.map((s) => [s.id, s])), [stations]);
  const vendorMap = useMemo(() => new Map(vendors.map((v) => [v.id, v])), [vendors]);

  // Map exceptions by source_entity_id
  const fuelExceptionsMap = useMemo(() => {
    const map = new Map<string, OperationException[]>();
    for (const ex of exceptions) {
      if (ex.source_entity_id) {
        const list = map.get(ex.source_entity_id) || [];
        list.push(ex);
        map.set(ex.source_entity_id, list);
      }
    }
    return map;
  }, [exceptions]);

  // Client-side filtering
  const filteredData = useMemo(() => {
    return fuelRecords.filter((item) => {
      if (vehicleFilter && item.vehicle !== vehicleFilter) return false;
      if (driverFilter && item.driver !== driverFilter) return false;
      if (tripFilter && item.trip !== tripFilter) return false;
      if (statusFilter && item.status !== statusFilter) return false;

      if (search.trim()) {
        const q = search.toLowerCase();
        const fuelNo = item.fuel_no?.toLowerCase() || '';
        const vUnit = vehicleMap.get(item.vehicle)?.unit_no?.toLowerCase() || '';
        const dName = (item.driver ? driverMap.get(item.driver)?.full_name : '')?.toLowerCase() || '';
        const tNo = (item.trip ? tripMap.get(item.trip)?.trip_no : '')?.toLowerCase() || '';
        const fType = item.fuel_type?.toLowerCase() || '';
        if (
          !fuelNo.includes(q) &&
          !vUnit.includes(q) &&
          !dName.includes(q) &&
          !tNo.includes(q) &&
          !fType.includes(q)
        ) {
          return false;
        }
      }

      return true;
    });
  }, [fuelRecords, vehicleFilter, driverFilter, tripFilter, statusFilter, search, vehicleMap, driverMap, tripMap]);

  // KPI highlights from current filtered list
  const totalCost = useMemo(
    () => filteredData.reduce((sum, f) => sum + (parseFloat(String(f.total_cost || 0)) || 0), 0),
    [filteredData],
  );
  const totalLiters = useMemo(
    () => filteredData.reduce((sum, f) => sum + (parseFloat(String(f.litres || 0)) || 0), 0),
    [filteredData],
  );
  const activeExceptionsCount = useMemo(() => {
    const ids = new Set(filteredData.map((f) => f.id));
    return exceptions.filter(
      (ex) => ex.status === 'open' && ex.source_entity_id && ids.has(ex.source_entity_id)
    ).length;
  }, [filteredData, exceptions]);

  // Submit action
  const handleSubmitAction = async (id: string, fuelNo: string) => {
    if (!can('fuel:write')) return;
    setActionBusyId(id);
    try {
      const updated = await costsApi.fuel.submit(id);
      toast({
        type: 'success',
        title: 'Fuel Submitted',
        description: `Fuel record ${fuelNo} was successfully submitted.`,
      });
      setFuelRecords((prev) => prev.map((f) => (f.id === id ? updated : f)));
      // Refresh exceptions to pick up newly generated anomalies
      opsApi.exceptions.list({ source_module: 'fuel', page_size: 200 }).then((exRes) => {
        setExceptions(extractOpsResults(exRes));
      }).catch(() => {});
    } catch (err) {
      toast({
        type: 'error',
        title: 'Submission Failed',
        description: getErrorMessage(err, 'Failed to submit fuel record.'),
      });
    } finally {
      setActionBusyId(null);
    }
  };

  const handleDeleteAction = async (id: string, fuelNo: string) => {
    if (!window.confirm(`Are you sure you want to delete draft fuel transaction ${fuelNo}?`)) {
      return;
    }
    setActionBusyId(id);
    try {
      await costsApi.fuel.delete(id);
      toast({
        type: 'success',
        title: 'Draft Deleted',
        description: `Fuel transaction ${fuelNo} was deleted.`,
      });
      setFuelRecords((prev) => prev.filter((f) => f.id !== id));
    } catch (err) {
      toast({
        type: 'error',
        title: 'Deletion Failed',
        description: getErrorMessage(err, 'Could not delete fuel entry.'),
      });
    } finally {
      setActionBusyId(null);
    }
  };

  const handleEdit = (record: FuelTransaction) => {
    setFuelToEdit(record);
    setModalOpen(true);
  };

  const handleCreateNew = () => {
    setFuelToEdit(null);
    setModalOpen(true);
  };

  const columns: Column<FuelTransaction>[] = [
    {
      key: 'fuel_no',
      header: 'Fuel No',
      sortable: true,
      accessor: (r) => r.fuel_no,
      render: (r) => (
        <span className="font-semibold text-brand-950 font-mono text-xs">
          {r.fuel_no}
        </span>
      ),
    },
    {
      key: 'transacted_at',
      header: 'Transacted At',
      sortable: true,
      accessor: (r) => r.transacted_at,
      render: (r) => (
        <span className="text-slate-600 text-xs">
          {formatDateTime(r.transacted_at)}
        </span>
      ),
    },
    {
      key: 'vehicle',
      header: 'Vehicle',
      nowrap: true,
      sortable: true,
      accessor: (r) => vehicleMap.get(r.vehicle)?.unit_no || '',
      render: (r) => {
        const v = vehicleMap.get(r.vehicle);
        return (
          <div className="whitespace-nowrap font-mono">
            <span className="font-semibold text-slate-800 block whitespace-nowrap">
              {v?.unit_no || (r as any).vehicle_unit_no || '—'}
            </span>
            {(v?.registration_no || (r as any).registration_no) && (
              <span className="text-[11px] text-slate-400 block whitespace-nowrap">{v?.registration_no || (r as any).registration_no}</span>
            )}
          </div>
        );
      },
    },
    {
      key: 'driver',
      header: 'Driver',
      nowrap: true,
      render: (r) => {
        if (!r.driver) return <span className="text-slate-400">—</span>;
        const d = driverMap.get(r.driver);
        return <span className="text-slate-800 whitespace-nowrap">{d?.full_name || 'Driver'}</span>;
      },
    },
    {
      key: 'trip',
      header: 'Trip',
      render: (r) => {
        if (!r.trip) return <span className="text-slate-400">—</span>;
        const t = tripMap.get(r.trip);
        return (
          <span className="font-mono text-xs text-brand-700 font-medium">
            {t?.trip_no || 'Trip'}
          </span>
        );
      },
    },
    {
      key: 'station_vendor',
      header: 'Station / Vendor',
      render: (r) => {
        const station = r.fuel_station_location ? stationMap.get(r.fuel_station_location) : null;
        const vendor = r.vendor ? vendorMap.get(r.vendor) : null;
        if (!station && !vendor) return <span className="text-slate-400">—</span>;
        return (
          <div className="text-xs">
            {station && <span className="text-slate-800 block font-medium">{station.name}</span>}
            {vendor && <span className="text-slate-500 block text-[11px]">{vendor.name}</span>}
          </div>
        );
      },
    },
    {
      key: 'litres',
      header: 'Litres',
      align: 'right',
      sortable: true,
      accessor: (r) => parseFloat(String(r.litres)) || 0,
      render: (r) => (
        <span className="font-medium text-slate-800 font-mono">
          {Number(r.litres).toFixed(2)} L
        </span>
      ),
    },
    {
      key: 'rate_per_litre',
      header: 'Rate',
      align: 'right',
      render: (r) => (
        <span className="text-slate-600 font-mono text-[11.5px]">
          {Number(r.rate_per_litre).toFixed(3)}
        </span>
      ),
    },
    {
      key: 'total_cost',
      header: 'Total Cost',
      align: 'right',
      sortable: true,
      accessor: (r) => parseFloat(String(r.total_cost)) || 0,
      render: (r) => (
        <span className="font-semibold text-brand-950 font-mono text-xs">
          {formatCurrency(r.total_cost)}
        </span>
      ),
    },
    {
      key: 'status',
      header: 'Status',
      align: 'center',
      render: (r) => <StatusBadge status={r.status} />,
    },
    {
      key: 'anomalies',
      header: 'Anomalies & Exceptions',
      width: '260px',
      render: (r) => {
        const itemExceptions = fuelExceptionsMap.get(r.id) || [];
        const flags = r.control_flags || [];
        const visibleExceptions = itemExceptions.filter(
          (ex) => !isExceptionCoveredByControlFlags(ex.exception_type, flags)
        );
        if (visibleExceptions.length === 0 && flags.length === 0) return <span className="text-slate-400 text-xs">—</span>;

        return (
          <div className="flex flex-wrap gap-1 min-w-[220px]">
            {flags.map((flag) => {
              const isDuplicate = flag.toLowerCase().includes('duplicate of');
              const dupMatch = flag.match(/duplicate of\s+([A-Za-z0-9-]+)/i);
              const refNo = dupMatch ? dupMatch[1] : null;

              if (isDuplicate && refNo) {
                return (
                  <button
                    key={flag}
                    type="button"
                    className="text-left"
                    title={`Click to find ${refNo}`}
                    onClick={(e) => {
                      e.stopPropagation();
                      setSearch(refNo);
                    }}
                  >
                    <Badge tone="warning" className="font-semibold text-[10.5px] cursor-pointer hover:underline bg-amber-100 hover:bg-amber-200">
                      <AlertTriangle size={11} className="shrink-0 mr-0.5 inline" />
                      {flag}
                    </Badge>
                  </button>
                );
              }

              return (
                <Badge
                  key={flag}
                  tone="warning"
                  className="font-semibold text-[10.5px]"
                  title={flag}
                >
                  <AlertTriangle size={11} className="shrink-0 mr-0.5 inline" />
                  {flag}
                </Badge>
              );
            })}
            {visibleExceptions.map((ex) => {
              const badge = getExceptionBadgeProps(ex.exception_type);
              return (
                <Badge
                  key={ex.id}
                  tone={badge.tone}
                  className="font-semibold text-[10.5px]"
                  title={badge.description}
                >
                  <AlertTriangle size={11} className="shrink-0" />
                  {badge.label}
                </Badge>
              );
            })}
          </div>
        );
      },
    },
    {
      key: 'actions',
      header: '',
      align: 'right',
      render: (r) => {
        const isDraft = r.status === 'draft';
        const busy = actionBusyId === r.id;

        return (
          <div className="flex items-center justify-end gap-1.5">
            {isDraft && can('fuel:write') && (
              <>
                <Button
                  variant="ghost"
                  size="sm"
                  onClick={(e) => {
                    e.stopPropagation();
                    handleEdit(r);
                  }}
                  title="Edit Draft"
                  disabled={busy}
                >
                  <Edit size={14} />
                </Button>
                <Button
                  variant="secondary"
                  size="sm"
                  onClick={(e) => {
                    e.stopPropagation();
                    handleSubmitAction(r.id, r.fuel_no);
                  }}
                  disabled={busy}
                  title="Submit Fuel"
                  className="text-brand-700 hover:text-brand-900"
                >
                  <Send size={13} className="mr-1" />
                  Submit
                </Button>
                <Button
                  variant="ghost"
                  size="sm"
                  onClick={(e) => {
                    e.stopPropagation();
                    handleDeleteAction(r.id, r.fuel_no);
                  }}
                  disabled={busy}
                  title="Delete Draft"
                  className="text-rose-600 hover:text-rose-800 hover:bg-rose-50"
                >
                  <Trash2 size={14} />
                </Button>
              </>
            )}
          </div>
        );
      },
    },
  ];

  return (
    <div className="space-y-6">
      <PageHeader
        title="Fuel Management"
        description="Manage fleet fueling entries, rates, fuel stations, and audit fuel anomalies."
        actions={
          (can('fuel:write') || can('fuel:create')) && (
            <Button
              variant="primary"
              size="sm"
              icon={Plus}
              onClick={handleCreateNew}
            >
              Record Fuel Entry
            </Button>
          )
        }
      />

      {error && (
        <div className="rounded-xl border border-rose-200 bg-rose-50 p-4 text-xs font-medium text-rose-800">
          {error}
        </div>
      )}

      {/* KPI Highlights Bar */}
      <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
        <div className="p-4 rounded-xl border border-slate-200 bg-white shadow-xs">
          <span className="text-xs text-slate-400 font-medium block">Total Fuel Cost</span>
          <span className="text-lg font-bold text-slate-900 font-mono mt-0.5 block">
            {formatCurrency(totalCost)}
          </span>
        </div>
        <div className="p-4 rounded-xl border border-slate-200 bg-white shadow-xs">
          <span className="text-xs text-slate-400 font-medium block">Total Volume</span>
          <span className="text-lg font-bold text-slate-900 font-mono mt-0.5 block">
            {totalLiters.toLocaleString('en-US', { minimumFractionDigits: 1, maximumFractionDigits: 2 })} L
          </span>
        </div>
        <div className="p-4 rounded-xl border border-slate-200 bg-white shadow-xs">
          <span className="text-xs text-slate-400 font-medium block">Active Anomalies</span>
          <span className="text-lg font-bold text-amber-700 font-mono mt-0.5 block">
            {activeExceptionsCount} alerts
          </span>
        </div>
      </div>

      {/* Filter toolbar */}
      <Toolbar className="flex-wrap gap-3">
        <SearchInput
          value={search}
          onChange={setSearch}
          placeholder="Search by fuel no, unit, driver, trip..."
          className="w-full sm:w-64"
        />

        <Select
          className="w-44"
          value={vehicleFilter}
          onChange={(e) => setVehicleFilter(e.target.value)}
          options={[
            { label: 'All Vehicles', value: '' },
            ...vehicles.map((v) => ({ label: v.unit_no, value: v.id })),
          ]}
        />

        <Select
          className="w-44"
          value={driverFilter}
          onChange={(e) => setDriverFilter(e.target.value)}
          options={[
            { label: 'All Drivers', value: '' },
            ...drivers.map((d) => ({ label: d.full_name, value: d.id })),
          ]}
        />

        <Select
          className="w-44"
          value={tripFilter}
          onChange={(e) => setTripFilter(e.target.value)}
          options={[
            { label: 'All Trips', value: '' },
            ...trips.map((t) => ({ label: `${t.trip_no} (${t.vehicle_unit_no})`, value: t.id })),
          ]}
        />

        <Select
          className="w-36"
          value={statusFilter}
          onChange={(e) => setStatusFilter(e.target.value)}
          options={[
            { label: 'All Statuses', value: '' },
            { label: 'Draft', value: 'draft' },
            { label: 'Submitted', value: 'submitted' },
            { label: 'Approved', value: 'approved' },
            { label: 'Rejected', value: 'rejected' },
          ]}
        />
      </Toolbar>

      {/* Main Table */}
      <DataTable
        columns={columns}
        data={filteredData}
        keyField={(r) => r.id}
        loading={loading}
        pageSize={15}
        emptyTitle="No Fuel Records Found"
        emptyDescription="No fuel entries match your selected criteria. Click 'Record Fuel Entry' to log a fill-up."
      />

      {/* Fuel Entry / Edit Modal */}
      <FuelModal
        open={modalOpen}
        onClose={() => {
          setModalOpen(false);
          setFuelToEdit(null);
        }}
        onSuccess={(saved) => {
          toast({
            type: 'success',
            title: fuelToEdit ? 'Fuel Updated' : 'Fuel Created',
            description: `Fuel transaction ${saved.fuel_no} recorded successfully.`,
          });
          loadData();
        }}
        fuelToEdit={fuelToEdit}
      />
    </div>
  );
}
export default FuelPage;
