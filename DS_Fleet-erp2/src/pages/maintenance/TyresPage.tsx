import { useEffect, useMemo, useState, useCallback } from 'react';
import {
  Disc,
  Plus,
  Trash2,
} from 'lucide-react';
import { Link } from 'react-router-dom';
import { PageHeader } from '@/components/layout/PageHeader';
import { Toolbar } from '@/components/ui/Toolbar';
import { SearchInput } from '@/components/ui/SearchInput';
import { Select, Field, Input } from '@/components/ui/Field';
import { Button } from '@/components/ui/Button';
import { Card } from '@/components/ui/Card';
import { Badge, StatusBadge } from '@/components/ui/Badge';
import { DataTable, type Column } from '@/components/ui/DataTable';
import { Modal } from '@/components/ui/Modal';
import { useToast } from '@/components/ui/Toast';
import { useAuth } from '@/lib/auth';
import { formatCurrency, formatDate, formatDateTime, getCompanyToday } from '@/lib/utils';
import { getAppSettings } from '@/lib/settings';
import {
  maintenanceApi,
  type Tyre,
  type TyreFitment,
} from '@/lib/maintenanceApi';
import { masterdataApi, type Vehicle, type VendorLookupItem } from '@/lib/masterdataApi';

const STATUS_OPTIONS = [
  { label: 'All Statuses', value: '' },
  { label: 'Fitted (In Service)', value: 'fitted' },
  { label: 'In Stock', value: 'in_stock' },
  { label: 'Retreading', value: 'retreading' },
  { label: 'Scrapped', value: 'scrapped' },
];

export function TyresPage() {
  const { can, currentCompany, user } = useAuth();
  const { currencyCode } = getAppSettings();
  const toast = useToast();

  const [tyres, setTyres] = useState<Tyre[]>([]);
  const [fitments, setFitments] = useState<TyreFitment[]>([]);
  const [vehicles, setVehicles] = useState<Vehicle[]>([]);
  const [vendors, setVendors] = useState<VendorLookupItem[]>([]);
  const [loading, setLoading] = useState(true);

  // Filters
  const [search, setSearch] = useState('');
  const [statusFilter, setStatusFilter] = useState('');
  const [vehicleFilter, setVehicleFilter] = useState('');

  // Modals
  const [showNewTyre, setShowNewTyre] = useState(false);
  const [showFitModal, setShowFitModal] = useState(false);
  const [showRemoveModal, setShowRemoveModal] = useState(false);
  const [showScrapModal, setShowScrapModal] = useState(false);
  const [showCostModal, setShowCostModal] = useState(false);
  const [showReceiveRetreadModal, setShowReceiveRetreadModal] = useState(false);
  const [activeRetreadId, setActiveRetreadId] = useState<string | null>(null);
  const [retreadReturnedAt, setRetreadReturnedAt] = useState(() => getCompanyToday());
  const [retreadCost, setRetreadCost] = useState('350.00');
  const [retreadAccepted, setRetreadAccepted] = useState(true);
  const [loadingRetread, setLoadingRetread] = useState(false);
  const [submitting, setSubmitting] = useState(false);

  // Target tyre for actions
  const [selectedTyre, setSelectedTyre] = useState<Tyre | null>(null);
  const [costPerKmData, setCostPerKmData] = useState<{ tyre_id: string; cost_per_km: string | number } | null>(null);

  // History Modal (#10)
  const [showHistoryModal, setShowHistoryModal] = useState(false);
  const [tyreHistory, setTyreHistory] = useState<TyreFitment[]>([]);
  const [loadingHistory, setLoadingHistory] = useState(false);

  // Correct Odometer Modal (#11)
  const [showCorrectOdoModal, setShowCorrectOdoModal] = useState(false);
  const [fitmentToCorrect, setFitmentToCorrect] = useState<TyreFitment | null>(null);
  const [correctedKm, setCorrectedKm] = useState('');
  const [correctReason, setCorrectReason] = useState('');
  const [correctingOdo, setCorrectingOdo] = useState(false);

  // New Tyre Form
  const [newSerial, setNewSerial] = useState('');
  const [newBrand, setNewBrand] = useState('');
  const [newSize, setNewSize] = useState('315/80R22.5');
  const [newCost, setNewCost] = useState('1250.00');
  const [newPurchaseDate, setNewPurchaseDate] = useState(() => getCompanyToday());

  // Fit Tyre Form
  const [fitDate, setFitDate] = useState(() => getCompanyToday());
  const [fitVehicleId, setFitVehicleId] = useState('');
  const [fitPosition, setFitPosition] = useState('FL');
  const [fitKm, setFitKm] = useState('');
  const [fitTread, setFitTread] = useState('14');

  // Remove Tyre Form
  const [removeDate, setRemoveDate] = useState(() => getCompanyToday());
  const [removeKm, setRemoveKm] = useState('');
  const [removeTread, setRemoveTread] = useState('4');
  const [removeReason, setRemoveReason] = useState('Wear / Maintenance Inspection');
  const [removeNextStatus, setRemoveNextStatus] = useState<'in_stock' | 'retread' | 'scrap'>('in_stock');
  const [removeVendorId, setRemoveVendorId] = useState('');

  // Scrap Tyre Form
  const [scrapDate, setScrapDate] = useState(() => getCompanyToday());
  const [scrapValue, setScrapValue] = useState('0.00');

  const loadData = useCallback(async () => {
    setLoading(true);
    try {
      const [tRes, fRes, vRes, venRes] = await Promise.all([
        maintenanceApi.tyres.list({ page_size: 250 }),
        maintenanceApi.tyreFitments.list({ page_size: 500 }),
        masterdataApi.vehicles.list({ page_size: 250 }),
        masterdataApi.vendors.lookup(),
      ]);
      setTyres(tRes.results || []);
      setFitments(fRes.results || []);
      setVehicles(Array.isArray(vRes) ? vRes : (vRes as { results?: Vehicle[] }).results || []);
      setVendors(Array.isArray(venRes) ? venRes : []);
    } catch {
      toast({ type: 'error', title: 'Failed to load tyres data' });
    } finally {
      setLoading(false);
    }
  }, [toast]);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  // Filtered Tyres
  const filteredTyres = useMemo(() => {
    return tyres.filter((t) => {
      if (statusFilter && t.status !== statusFilter) return false;
      if (vehicleFilter) {
        const activeFitment = fitments.find((f) => f.tyre === t.id && !f.removed_at);
        if (activeFitment?.vehicle !== vehicleFilter) return false;
      }
      if (search) {
        const q = search.toLowerCase();
        if (!t.serial_no.toLowerCase().includes(q) && !t.brand.toLowerCase().includes(q)) return false;
      }
      return true;
    });
  }, [tyres, statusFilter, vehicleFilter, search, fitments]);

  // KPI Metrics calculated strictly from filtered tyres
  const summary = useMemo(() => {
    const inService = filteredTyres.filter((t) => t.status === 'fitted').length;
    const inStock = filteredTyres.filter((t) => t.status === 'in_stock').length;
    const retread = filteredTyres.filter((t) => t.status === 'retreading').length;
    const totalCost = filteredTyres.reduce((acc, t) => acc + (parseFloat(t.purchase_cost || '0') || 0), 0);
    return { inService, inStock, retread, totalCost };
  }, [filteredTyres]);

  // Create Tyre
  const handleCreateTyre = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newSerial.trim() || !newBrand.trim() || !newSize.trim()) {
      toast({ type: 'error', title: 'Serial, Brand, and Size are required' });
      return;
    }
    setSubmitting(true);
    try {
      await maintenanceApi.tyres.create({
        company: currentCompany?.id || user?.companies[0]?.id || '',
        serial_no: newSerial.trim().toUpperCase(),
        brand: newBrand.trim(),
        size: newSize.trim(),
        purchase_cost: newCost || undefined,
        purchase_date: newPurchaseDate || undefined,
      });
      toast({ type: 'success', title: 'Tyre logged into inventory' });
      setShowNewTyre(false);
      setNewSerial('');
      setNewBrand('');
      void loadData();
    } catch (err) {
      toast({
        type: 'error',
        title: 'Could not register tyre',
        description: err instanceof Error ? err.message : undefined,
      });
    } finally {
      setSubmitting(false);
    }
  };

  // Fit Tyre
  const handleFitTyre = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedTyre || !fitVehicleId || !fitKm) {
      toast({ type: 'error', title: 'Vehicle and Installed Odometer are required' });
      return;
    }
    setSubmitting(true);
    try {
      await maintenanceApi.tyres.fit(selectedTyre.id, {
        tyre_id: selectedTyre.id,
        vehicle_id: fitVehicleId,
        position: fitPosition,
        installed_at: fitDate ? fitDate.slice(0, 10) : getCompanyToday(),
        installed_km: Number(fitKm),
        tread_mm: fitTread ? Number(fitTread) : undefined,
      });
      toast({ type: 'success', title: 'Tyre fitted to vehicle' });
      setShowFitModal(false);
      setSelectedTyre(null);
      void loadData();
    } catch (err) {
      toast({
        type: 'error',
        title: 'Could not fit tyre',
        description: err instanceof Error ? err.message : undefined,
      });
    } finally {
      setSubmitting(false);
    }
  };

  // Remove Tyre
  const handleRemoveTyre = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedTyre || !removeKm || !removeReason.trim()) {
      toast({ type: 'error', title: 'Removal KM and Reason are required' });
      return;
    }
    setSubmitting(true);
    try {
      await maintenanceApi.tyres.remove(selectedTyre.id, {
        tyre_id: selectedTyre.id,
        removed_at: removeDate ? removeDate.slice(0, 10) : getCompanyToday(),
        removed_km: Number(removeKm),
        tread_mm: removeTread ? Number(removeTread) : undefined,
        reason: removeReason.trim(),
        next_status: removeNextStatus,
        vendor_id: removeNextStatus === 'retread' ? removeVendorId || undefined : undefined,
      });
      toast({ type: 'success', title: `Tyre removed (Status: ${removeNextStatus})` });
      setShowRemoveModal(false);
      setSelectedTyre(null);
      void loadData();
    } catch (err) {
      toast({
        type: 'error',
        title: 'Could not remove tyre',
        description: err instanceof Error ? err.message : undefined,
      });
    } finally {
      setSubmitting(false);
    }
  };

  // Scrap Tyre
  const handleScrapTyre = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedTyre) return;
    setSubmitting(true);
    try {
      await maintenanceApi.tyres.scrap(selectedTyre.id, {
        disposed_at: scrapDate,
        disposal_value: scrapValue ? Number(scrapValue) : undefined,
      });
      toast({ type: 'success', title: 'Tyre scrapped and decommissioned' });
      setShowScrapModal(false);
      setSelectedTyre(null);
      void loadData();
    } catch (err) {
      toast({
        type: 'error',
        title: 'Could not scrap tyre',
        description: err instanceof Error ? err.message : undefined,
      });
    } finally {
      setSubmitting(false);
    }
  };

  // View Cost Per KM
  const handleViewCostPerKm = async (tyre: Tyre) => {
    setSelectedTyre(tyre);
    setCostPerKmData(null);
    setShowCostModal(true);
    try {
      const res = await maintenanceApi.tyres.costPerKm(tyre.id);
      setCostPerKmData(res);
    } catch {
      toast({ type: 'error', title: 'Failed to compute cost per KM' });
    }
  };

  // Open Receive Retread
  const handleOpenReceiveRetread = async (tyre: Tyre) => {
    setSelectedTyre(tyre);
    setLoadingRetread(true);
    try {
      const res = await maintenanceApi.tyreRetreads.list({ tyre: tyre.id, page_size: 10 });
      const pending = res.results?.find((r) => !r.returned_at) || res.results?.[0];
      if (!pending) {
        toast({ type: 'warning', title: 'No retread order record found for this tyre.' });
        return;
      }
      setActiveRetreadId(pending.id);
      setRetreadReturnedAt(getCompanyToday());
      setRetreadCost(pending.cost ? String(pending.cost) : '350.00');
      setRetreadAccepted(true);
      setShowReceiveRetreadModal(true);
    } catch {
      toast({ type: 'error', title: 'Failed to look up retread record' });
    } finally {
      setLoadingRetread(false);
    }
  };

  // Receive Retread
  const handleReceiveRetread = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!activeRetreadId) return;
    setSubmitting(true);
    try {
      await maintenanceApi.tyreRetreads.receive(activeRetreadId, {
        returned_at: retreadReturnedAt,
        cost: retreadCost ? parseFloat(retreadCost) : undefined,
        accepted: retreadAccepted,
      });
      toast({
        type: 'success',
        title: retreadAccepted ? 'Tyre received back into stock' : 'Retread rejected & tyre scrapped',
      });
      setShowReceiveRetreadModal(false);
      setActiveRetreadId(null);
      void loadData();
    } catch (err) {
      toast({
        type: 'error',
        title: 'Failed to receive retread',
        description: err instanceof Error ? err.message : undefined,
      });
    } finally {
      setSubmitting(false);
    }
  };

  // View Tyre Fitment History (#10)
  const handleViewHistory = async (tyre: Tyre) => {
    setSelectedTyre(tyre);
    setShowHistoryModal(true);
    setLoadingHistory(true);
    try {
      const res = await maintenanceApi.tyres.history(tyre.id);
      setTyreHistory(Array.isArray(res) ? res : []);
    } catch {
      toast({ type: 'error', title: 'Failed to load tyre fitment history' });
    } finally {
      setLoadingHistory(false);
    }
  };

  // Correct Odometer Modal (#11)
  const handleOpenCorrectOdo = (fitment: TyreFitment) => {
    setFitmentToCorrect(fitment);
    setCorrectedKm(String(fitment.installed_km || ''));
    setCorrectReason('');
    setShowCorrectOdoModal(true);
  };

  const handleCorrectOdometer = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!fitmentToCorrect || !correctedKm || !correctReason.trim()) {
      toast({ type: 'error', title: 'Corrected KM and Reason are required.' });
      return;
    }
    setCorrectingOdo(true);
    try {
      await maintenanceApi.tyreFitments.correctOdometer(fitmentToCorrect.id, {
        corrected_km: Number(correctedKm),
        reason: correctReason.trim(),
      });
      toast({ type: 'success', title: 'Fitment odometer corrected and CPK recalculated' });
      setShowCorrectOdoModal(false);
      setFitmentToCorrect(null);
      void loadData();
      if (selectedTyre) {
        const res = await maintenanceApi.tyres.history(selectedTyre.id);
        setTyreHistory(Array.isArray(res) ? res : []);
      }
    } catch (err) {
      toast({
        type: 'error',
        title: 'Could not correct odometer',
        description: err instanceof Error ? err.message : undefined,
      });
    } finally {
      setCorrectingOdo(false);
    }
  };

  const columns: Column<Tyre>[] = [
    {
      key: 'serial',
      header: 'Serial / Brand',
      render: (t) => (
        <div className="flex items-center gap-2.5">
          <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-slate-100 text-slate-600">
            <Disc size={15} />
          </span>
          <div>
            <p className="font-mono text-xs font-semibold text-brand-800">{t.serial_no}</p>
            <p className="text-xs text-slate-600 font-medium">
              {t.brand} · {t.size}
            </p>
          </div>
        </div>
      ),
    },
    {
      key: 'status',
      header: 'Status',
      render: (t) => <StatusBadge status={t.status} />,
    },
    {
      key: 'vehicle',
      header: 'Assigned Vehicle',
      render: (t) => {
        const activeFit = fitments.find((f) => f.tyre === t.id && !f.removed_at);
        if (!activeFit) {
          return <span className="text-xs text-slate-400 italic">Warehouse / Depot</span>;
        }
        const v = vehicles.find((veh) => veh.id === activeFit.vehicle);
        return v ? (
          <Link
            to={`/app/fleet/vehicles/${v.id}`}
            className="flex items-center gap-1 text-xs font-medium text-brand-700 hover:underline"
          >
            <span>{v.unit_no}</span>
            <Badge tone="neutral" className="text-[10px]">
              Pos: {activeFit.position || '—'}
            </Badge>
          </Link>
        ) : (
          <span className="text-xs text-slate-600">Pos: {activeFit.position}</span>
        );
      },
    },
    {
      key: 'retreads',
      header: 'Retreads',
      align: 'center',
      render: (t) => (
        <span className="text-xs font-semibold text-slate-700">
          {t.retread_count || 0}
        </span>
      ),
    },
    {
      key: 'cost',
      header: 'Purchase Cost',
      align: 'right',
      render: (t) => (
        <span className="font-semibold text-slate-900">
          {t.purchase_cost ? formatCurrency(parseFloat(t.purchase_cost)) : '—'}
        </span>
      ),
    },
    {
      key: 'actions',
      header: 'Actions',
      align: 'right',
      render: (t) => (
        <div className="flex items-center justify-end gap-1.5">
          <Button
            variant="ghost"
            size="xs"
            onClick={() => handleViewHistory(t)}
            title="Fitment & Removal History"
          >
            History
          </Button>
          <Button
            variant="ghost"
            size="xs"
            onClick={() => handleViewCostPerKm(t)}
            title="Cost per KM Analysis"
          >
            CPK
          </Button>

          {can('tyres:write') && t.status === 'in_stock' && (
            <Button
              variant="outline"
              size="xs"
              onClick={() => {
                setSelectedTyre(t);
                setFitVehicleId('');
                setFitKm('');
                setFitDate(getCompanyToday());
                setFitPosition('FL');
                setShowFitModal(true);
              }}
            >
              Fit
            </Button>
          )}

          {can('tyres:write') && t.status === 'fitted' && (
            <Button
              variant="outline"
              size="xs"
              onClick={() => {
                setSelectedTyre(t);
                setShowRemoveModal(true);
              }}
            >
              Remove
            </Button>
          )}

          {can('tyres:write') && t.status === 'retreading' && (
            <Button
              variant="outline"
              size="xs"
              loading={loadingRetread && selectedTyre?.id === t.id}
              onClick={() => handleOpenReceiveRetread(t)}
            >
              Receive Retread
            </Button>
          )}


          {can('tyres:write') && t.status !== 'scrapped' && (
            <Button
              variant="ghost"
              size="xs"
              className="text-rose-600 hover:bg-rose-50"
              onClick={() => {
                setSelectedTyre(t);
                setShowScrapModal(true);
              }}
              title="Scrap Tyre"
            >
              <Trash2 size={13} />
            </Button>
          )}
        </div>
      ),
    },
  ];

  return (
    <div>
      <PageHeader
        title="Tyre Management"
        description="Wheel lifecycle tracking, vehicle fitment positions, tread depth analysis, and cost-per-km efficiency."
        breadcrumbs={[{ label: 'Maintenance' }, { label: 'Tyres' }]}
        actions={
          can('tyres:write') ? (
            <Button variant="primary" size="sm" icon={Plus} onClick={() => setShowNewTyre(true)}>
              Register Tyre
            </Button>
          ) : undefined
        }
      />

      {/* KPI Cards */}
      <div className="mb-5 grid grid-cols-2 gap-4 lg:grid-cols-4">
        <Card className="px-4 py-3.5">
          <p className="text-xs font-medium text-slate-500">In Service</p>
          <p className="mt-1 font-display text-2xl font-bold text-sky-600">{summary.inService}</p>
        </Card>
        <Card className="px-4 py-3.5">
          <p className="text-xs font-medium text-slate-500">In Warehouse Stock</p>
          <p className="mt-1 font-display text-2xl font-bold text-emerald-600">{summary.inStock}</p>
        </Card>
        <Card className="px-4 py-3.5">
          <p className="text-xs font-medium text-slate-500">In Retreading</p>
          <p className="mt-1 font-display text-2xl font-bold text-amber-600">{summary.retread}</p>
        </Card>
        <Card className="px-4 py-3.5">
          <p className="text-xs font-medium text-slate-500">Total Tyre Investment</p>
          <p className="mt-1 font-display text-2xl font-bold text-brand-900">
            {formatCurrency(summary.totalCost)}
          </p>
        </Card>
      </div>

      <Card>
        <Toolbar className="p-4">
          <SearchInput
            value={search}
            onChange={setSearch}
            placeholder="Search by serial number or brand..."
            className="w-72"
          />
          <div className="w-44">
            <Select
              value={statusFilter}
              onChange={(e) => setStatusFilter(e.target.value)}
              options={STATUS_OPTIONS}
            />
          </div>
          <div className="w-56">
            <Select
              value={vehicleFilter}
              onChange={(e) => setVehicleFilter(e.target.value)}
              options={[
                { label: 'All Vehicles', value: '' },
                ...vehicles.map((v) => ({ label: `${v.unit_no} (${v.registration_no})`, value: v.id })),
              ]}
            />
          </div>
        </Toolbar>

        <DataTable
          columns={columns}
          data={filteredTyres}
          keyField={(t) => t.id}
          loading={loading}
          emptyTitle="No tyres found matching the selected filters."
        />
      </Card>

      {/* New Tyre Modal */}
      <Modal
        open={showNewTyre}
        onClose={() => setShowNewTyre(false)}
        title="Register New Tyre"
        subtitle="Add a new tyre casing into regional stock."
        footer={
          <div className="flex justify-end gap-2">
            <Button variant="secondary" onClick={() => setShowNewTyre(false)}>
              Cancel
            </Button>
            <Button variant="primary" onClick={handleCreateTyre} loading={submitting}>
              Register Tyre
            </Button>
          </div>
        }
      >
        <form onSubmit={handleCreateTyre} className="space-y-4">
          <div className="grid grid-cols-2 gap-4">
            <Field label="Serial Number" required>
              <Input
                value={newSerial}
                onChange={(e) => setNewSerial(e.target.value)}
                placeholder="e.g. BR-9884210"
                required
              />
            </Field>
            <Field label="Brand / Manufacturer" required>
              <Input
                value={newBrand}
                onChange={(e) => setNewBrand(e.target.value)}
                placeholder="e.g. Bridgestone, Michelin"
                required
              />
            </Field>
          </div>

          <div className="grid grid-cols-2 gap-4">
            <Field label="Tyre Size" required>
              <Input
                value={newSize}
                onChange={(e) => setNewSize(e.target.value)}
                placeholder="315/80R22.5"
                required
              />
            </Field>
            <Field label={`Purchase Cost (${currencyCode})`}>
              <Input
                type="number"
                step="0.01"
                value={newCost}
                onChange={(e) => setNewCost(e.target.value)}
                placeholder="1250.00"
              />
            </Field>
          </div>

          <Field label="Purchase Date">
            <Input
              type="date"
              value={newPurchaseDate}
              onChange={(e) => setNewPurchaseDate(e.target.value)}
            />
          </Field>
        </form>
      </Modal>

      {/* Fit Tyre Modal */}
      {selectedTyre && (
        <Modal
          open={showFitModal}
          onClose={() => setShowFitModal(false)}
          title={`Fit Tyre: ${selectedTyre.serial_no}`}
          subtitle={`Brand: ${selectedTyre.brand} · ${selectedTyre.size}`}
          footer={
            <div className="flex justify-end gap-2">
              <Button variant="secondary" onClick={() => setShowFitModal(false)}>
                Cancel
              </Button>
              <Button variant="primary" onClick={handleFitTyre} loading={submitting}>
                Fit Tyre
              </Button>
            </div>
          }
        >
          <form onSubmit={handleFitTyre} className="space-y-4">
            <Field label="Target Vehicle" required>
              <Select
                value={fitVehicleId}
                onChange={(e) => {
                  const vId = e.target.value;
                  setFitVehicleId(vId);
                  const veh = vehicles.find((v) => v.id === vId);
                  if (veh && veh.current_odometer_km != null) {
                    setFitKm(String(veh.current_odometer_km));
                  }
                }}
                options={[
                  { label: 'Select Vehicle', value: '' },
                  ...vehicles.map((v) => ({
                    label: `${v.unit_no} (${v.registration_no || v.vehicle_type_name || ''}) - Current: ${v.current_odometer_km ? `${Number(v.current_odometer_km).toLocaleString()} km` : '0 km'}`,
                    value: v.id,
                  })),
                ]}
                required
              />
            </Field>

            <div className="grid grid-cols-2 gap-4">
              <Field label="Fitment Date" required>
                <Input
                  type="date"
                  value={fitDate}
                  onChange={(e) => setFitDate(e.target.value)}
                  required
                />
              </Field>

              <Field label="Wheel Position" required>
                <Select
                  value={fitPosition}
                  onChange={(e) => setFitPosition(e.target.value)}
                  options={[
                    { label: 'Front Left (FL)', value: 'FL' },
                    { label: 'Front Right (FR)', value: 'FR' },
                    { label: 'Drive Axle 1 Left Outer (D1-LO)', value: 'D1-LO' },
                    { label: 'Drive Axle 1 Left Inner (D1-LI)', value: 'D1-LI' },
                    { label: 'Drive Axle 1 Right Inner (D1-RI)', value: 'D1-RI' },
                    { label: 'Drive Axle 1 Right Outer (D1-RO)', value: 'D1-RO' },
                    { label: 'Spare Carrier (SPARE)', value: 'SPARE' },
                  ]}
                  required
                />
              </Field>
            </div>

            <div className="grid grid-cols-2 gap-4">
              <Field label="Odometer at Fitment (KM)" required>
                <Input
                  type="number"
                  value={fitKm}
                  onChange={(e) => setFitKm(e.target.value)}
                  placeholder="e.g. 120500"
                  required
                />
              </Field>

              <Field label="Tread Depth at Fitment (mm)">
                <Input
                  type="number"
                  step="0.1"
                  value={fitTread}
                  onChange={(e) => setFitTread(e.target.value)}
                  placeholder="14.0"
                />
              </Field>
            </div>
          </form>
        </Modal>
      )}

      {/* Remove Tyre Modal */}
      {selectedTyre && (
        <Modal
          open={showRemoveModal}
          onClose={() => setShowRemoveModal(false)}
          title={`Remove Tyre: ${selectedTyre.serial_no}`}
          subtitle="Record removal odometer and destination status."
          footer={
            <div className="flex justify-end gap-2">
              <Button variant="secondary" onClick={() => setShowRemoveModal(false)}>
                Cancel
              </Button>
              <Button variant="primary" onClick={handleRemoveTyre} loading={submitting}>
                Confirm Removal
              </Button>
            </div>
          }
        >
          <form onSubmit={handleRemoveTyre} className="space-y-4">
            <div className="grid grid-cols-3 gap-3">
              <Field label="Removal Date" required>
                <Input
                  type="date"
                  value={removeDate}
                  onChange={(e) => setRemoveDate(e.target.value)}
                  required
                />
              </Field>
              <Field label="Removal Odometer (KM)" required>
                <Input
                  type="number"
                  value={removeKm}
                  onChange={(e) => setRemoveKm(e.target.value)}
                  placeholder="e.g. 175000"
                  required
                />
              </Field>
              <Field label="Remaining Tread Depth (mm)">
                <Input
                  type="number"
                  step="0.1"
                  value={removeTread}
                  onChange={(e) => setRemoveTread(e.target.value)}
                  placeholder="3.5"
                />
              </Field>
            </div>

            <Field label="Destination Status" required>
              <Select
                value={removeNextStatus}
                onChange={(e) => setRemoveNextStatus(e.target.value as any)}
                options={[
                  { label: 'Return to Warehouse Stock', value: 'in_stock' },
                  { label: 'Send for Retreading', value: 'retread' },
                  { label: 'Scrap Immediately', value: 'scrap' },
                ]}
              />
            </Field>

            {removeNextStatus === 'retread' && (
              <Field label="Retread Vendor">
                <Select
                  value={removeVendorId}
                  onChange={(e) => setRemoveVendorId(e.target.value)}
                  options={[
                    { label: 'Select Vendor (Optional)', value: '' },
                    ...vendors.map((v) => ({ label: `${v.vendor_code} - ${v.name}`, value: v.id })),
                  ]}
                />
              </Field>
            )}

            <Field label="Removal Reason" required>
              <Input
                value={removeReason}
                onChange={(e) => setRemoveReason(e.target.value)}
                placeholder="e.g. Puncture, Low Tread, Scheduled Rotation"
                required
              />
            </Field>
          </form>
        </Modal>
      )}

      {/* Scrap Tyre Modal */}
      {selectedTyre && (
        <Modal
          open={showScrapModal}
          onClose={() => setShowScrapModal(false)}
          title={`Scrap Tyre: ${selectedTyre.serial_no}`}
          subtitle="Decommission worn or unrepairable tyre casing."
          footer={
            <div className="flex justify-end gap-2">
              <Button variant="secondary" onClick={() => setShowScrapModal(false)}>
                Cancel
              </Button>
              <Button
                variant="primary"
                className="bg-rose-600 hover:bg-rose-700"
                onClick={handleScrapTyre}
                loading={submitting}
              >
                Confirm Scrap
              </Button>
            </div>
          }
        >
          <form onSubmit={handleScrapTyre} className="space-y-4">
            <div className="grid grid-cols-2 gap-4">
              <Field label="Disposal Date" required>
                <Input
                  type="date"
                  value={scrapDate}
                  onChange={(e) => setScrapDate(e.target.value)}
                  required
                />
              </Field>
              <Field label={`Disposal Scrap Value (${currencyCode})`}>
                <Input
                  type="number"
                  step="0.01"
                  value={scrapValue}
                  onChange={(e) => setScrapValue(e.target.value)}
                  placeholder="0.00"
                />
              </Field>
            </div>
          </form>
        </Modal>
      )}

      {/* Cost Per KM Analysis Modal */}
      {selectedTyre && showCostModal && (
        <Modal
          open={showCostModal}
          onClose={() => setShowCostModal(false)}
          title={`Cost Per KM: ${selectedTyre.serial_no}`}
          subtitle={`${selectedTyre.brand} · ${selectedTyre.size}`}
        >
          <div className="p-4 space-y-4">
            <div className="rounded-xl bg-brand-50 p-6 text-center border border-brand-100">
              <p className="text-xs font-semibold text-brand-700 uppercase tracking-wider">
                Total Cost Per KM
              </p>
              <p className="mt-2 text-3xl font-extrabold text-brand-950 font-display">
                {costPerKmData !== null
                  ? (costPerKmData.cost_per_km !== null
                      ? `${Number(costPerKmData.cost_per_km).toFixed(4)} ${currentCompany?.currency_code || currencyCode || 'PKR'} / km`
                      : '—')
                  : 'Calculating...'}
              </p>
            </div>

            <div className="grid grid-cols-2 gap-4 text-xs">
              <div className="p-3 bg-slate-50 rounded-lg">
                <span className="text-slate-500">Initial Purchase Cost:</span>
                <p className="font-bold text-slate-900 mt-1">
                  {formatCurrency(parseFloat(selectedTyre.purchase_cost || '0'))}
                </p>
              </div>
              <div className="p-3 bg-slate-50 rounded-lg">
                <span className="text-slate-500">Retread Cycles:</span>
                <p className="font-bold text-slate-900 mt-1">{selectedTyre.retread_count || 0}</p>
              </div>
            </div>
          </div>
        </Modal>
      )}

      {/* Receive From Retread Modal */}
      {selectedTyre && showReceiveRetreadModal && (
        <Modal
          open={showReceiveRetreadModal}
          onClose={() => setShowReceiveRetreadModal(false)}
          title={`Receive Retread: ${selectedTyre.serial_no}`}
          subtitle={`${selectedTyre.brand} · ${selectedTyre.size}`}
        >
          <form onSubmit={handleReceiveRetread} className="space-y-4">
            <Field label="Return / Completion Date" required>
              <Input
                type="date"
                value={retreadReturnedAt}
                onChange={(e) => setRetreadReturnedAt(e.target.value)}
                required
              />
            </Field>

            <Field label="Retread Service Cost" required>
              <Input
                type="number"
                step="0.01"
                min="0"
                value={retreadCost}
                onChange={(e) => setRetreadCost(e.target.value)}
                required
              />
            </Field>

            <div className="rounded-lg border border-slate-200 p-3 bg-slate-50">
              <label className="flex items-center gap-2 text-xs font-medium text-slate-800 cursor-pointer">
                <input
                  type="checkbox"
                  checked={retreadAccepted}
                  onChange={(e) => setRetreadAccepted(e.target.checked)}
                  className="rounded border-slate-300 text-brand-600 focus:ring-brand-500"
                />
                Passed Quality Inspection (Accept into Stock)
              </label>
              <p className="text-[11px] text-slate-500 mt-1 ml-5">
                If unchecked, the tyre will be rejected from retread and marked as scrapped.
              </p>
            </div>

            <div className="flex justify-end gap-2 pt-2 border-t border-slate-100">
              <Button variant="secondary" type="button" onClick={() => setShowReceiveRetreadModal(false)}>
                Cancel
              </Button>
              <Button type="submit" loading={submitting}>
                Confirm Receive
              </Button>
            </div>
          </form>
        </Modal>
      )}

      {/* Tyre Fitment History Modal (#10) */}
      {selectedTyre && showHistoryModal && (
        <Modal
          open={showHistoryModal}
          onClose={() => setShowHistoryModal(false)}
          title={`Tyre History: ${selectedTyre.serial_no}`}
          subtitle={`${selectedTyre.brand} · ${selectedTyre.size} · Lifecycle Fitment Log`}
          size="lg"
        >
          <div className="space-y-4">
            {loadingHistory ? (
              <div className="p-8 text-center text-xs text-slate-400">Loading fitment history...</div>
            ) : tyreHistory.length === 0 ? (
              <div className="p-8 text-center text-xs text-slate-400 italic">
                No vehicle fitment or removal events recorded for this tyre casing.
              </div>
            ) : (
              <div className="overflow-x-auto rounded-lg border border-slate-200">
                <table className="w-full text-left text-xs">
                  <thead className="bg-slate-50 border-b border-slate-200 text-slate-600 font-semibold">
                    <tr>
                      <th className="p-2.5">Event</th>
                      <th className="p-2.5">Vehicle</th>
                      <th className="p-2.5">Position</th>
                      <th className="p-2.5">Installed / KM</th>
                      <th className="p-2.5">Removed</th>
                      <th className="p-2.5">Distance (KM)</th>
                      <th className="p-2.5">User</th>
                      <th className="p-2.5">Reason / Next</th>
                      {can('tyres:write') && <th className="p-2.5 text-right">Action</th>}
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {tyreHistory.map((f: any) => {
                      const v = vehicles.find((veh) => veh.id === f.vehicle || veh.id === f.vehicle_id);
                      const vehicleName = f.vehicle_unit_no
                        ? `${f.vehicle_unit_no}${f.vehicle_registration_no ? ` (${f.vehicle_registration_no})` : ''}`
                        : v
                          ? `${v.unit_no} (${v.registration_no || ''})`
                          : f.vehicle || '—';

                      if (f.type === 'odometer_correction' || f.type === 'correction') {
                        return (
                          <tr key={f.id} className="hover:bg-slate-50/50 bg-amber-50/30">
                            <td className="p-2.5 font-semibold">
                              <Badge tone="warning">Correction</Badge>
                            </td>
                            <td className="p-2.5 font-semibold text-brand-900">{vehicleName}</td>
                            <td className="p-2.5 font-bold text-slate-800">{f.position || '—'}</td>
                            <td className="p-2.5">
                              <span className="block font-medium text-amber-900">
                                {Number(f.old_km || 0).toLocaleString()} → {Number(f.new_km || 0).toLocaleString()} km
                              </span>
                              <span className="text-[11px] text-slate-400">
                                {formatDateTime(f.event_time || f.created_at)}
                              </span>
                            </td>
                            <td className="p-2.5 text-slate-400">—</td>
                            <td className="p-2.5 text-slate-400">—</td>
                            <td className="p-2.5 font-sans text-slate-700">{f.user_name || f.user || 'System'}</td>
                            <td className="p-2.5 font-sans text-slate-600 italic">{f.reason || 'Odometer correction'}</td>
                            {can('tyres:write') && <td className="p-2.5 text-right text-slate-400">—</td>}
                          </tr>
                        );
                      }

                      const effectiveInstalled = f.effective_km != null ? f.effective_km : f.installed_km;
                      const distance =
                        f.removed_km != null && effectiveInstalled != null
                          ? Math.max(0, Number(f.removed_km) - Number(effectiveInstalled))
                          : null;
                      const isCorrected = Boolean(f.is_corrected || (f.effective_km != null && f.effective_km !== f.installed_km));
                      return (
                        <tr key={f.id} className="hover:bg-slate-50/50">
                          <td className="p-2.5 font-semibold">
                            <Badge tone="neutral">Fitment</Badge>
                          </td>
                          <td className="p-2.5 font-semibold text-brand-900">{vehicleName}</td>
                          <td className="p-2.5 font-bold text-slate-800">{f.position}</td>
                          <td className="p-2.5">
                            {isCorrected ? (
                              <span className="block font-medium text-slate-800">
                                {Number(f.installed_km).toLocaleString()} → {Number(f.effective_km).toLocaleString()} (corrected)
                              </span>
                            ) : (
                              <span className="block font-medium text-slate-800">
                                {Number(f.installed_km).toLocaleString()} km
                              </span>
                            )}
                            <span className="text-[11px] text-slate-400">
                              {formatDate(f.installed_at, 'short')}
                            </span>
                          </td>
                          <td className="p-2.5">
                            {f.removed_at ? (
                              <>
                                <span className="block font-medium text-slate-800">
                                  {Number(f.removed_km || 0).toLocaleString()} km
                                </span>
                                <span className="text-[11px] text-slate-400">
                                  {formatDate(f.removed_at, 'short')}
                                </span>
                              </>
                            ) : (
                              <Badge tone="success">Currently Fitted</Badge>
                            )}
                          </td>
                          <td className="p-2.5 font-mono text-slate-700">
                            {distance !== null ? `${distance.toLocaleString()} km` : 'In service'}
                          </td>
                          <td className="p-2.5 font-sans text-slate-700">{f.user_name || f.user || 'System'}</td>
                          <td className="p-2.5">
                            <span className="text-slate-600 block">{f.removal_reason || '—'}</span>
                            {f.next_status && (
                              <span className="text-[10px] text-slate-400 capitalize block">
                                Status: {f.next_status.replace('_', ' ')}
                              </span>
                            )}
                          </td>
                          {can('tyres:write') && (
                            <td className="p-2.5 text-right">
                              <Button
                                size="xs"
                                variant="outline"
                                onClick={() => handleOpenCorrectOdo(f)}
                                title="Correct fitment odometer reading (#11)"
                              >
                                Correct KM
                              </Button>
                            </td>
                          )}
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            )}
            <div className="flex justify-end pt-2">
              <Button variant="secondary" onClick={() => setShowHistoryModal(false)}>
                Close
              </Button>
            </div>
          </div>
        </Modal>
      )}

      {/* Correct Fitment Odometer Modal (#11) */}
      {fitmentToCorrect && showCorrectOdoModal && (
        <Modal
          open={showCorrectOdoModal}
          onClose={() => setShowCorrectOdoModal(false)}
          title="Correct Fitment Odometer"
          subtitle={`Position: ${fitmentToCorrect.position} · Recorded: ${fitmentToCorrect.installed_km} km`}
        >
          <form onSubmit={handleCorrectOdometer} className="space-y-4">
            <Field label="Corrected Installed Odometer (KM)" required>
              <Input
                type="number"
                value={correctedKm}
                onChange={(e) => setCorrectedKm(e.target.value)}
                placeholder="e.g. 98600"
                required
              />
            </Field>

            <Field label="Reason for Correction (Mandatory for audit trail)" required>
              <Input
                value={correctReason}
                onChange={(e) => setCorrectReason(e.target.value)}
                placeholder="e.g. Data entry typo corrected to match actual vehicle odometer reading"
                required
              />
            </Field>

            <div className="flex justify-end gap-2 pt-2 border-t border-slate-100">
              <Button
                variant="secondary"
                type="button"
                onClick={() => setShowCorrectOdoModal(false)}
              >
                Cancel
              </Button>
              <Button type="submit" loading={correctingOdo}>
                Save Correction
              </Button>
            </div>
          </form>
        </Modal>
      )}
    </div>
  );
}
