import { useEffect, useMemo, useState, useCallback } from 'react';
import {
  AlertCircle,
  CheckCircle2,
  Plus,
  RefreshCw,
} from 'lucide-react';
import { Link } from 'react-router-dom';
import { PageHeader } from '@/components/layout/PageHeader';
import { Toolbar } from '@/components/ui/Toolbar';
import { SearchInput } from '@/components/ui/SearchInput';
import { Select, Field, Input, Textarea } from '@/components/ui/Field';
import { Button } from '@/components/ui/Button';
import { Card } from '@/components/ui/Card';
import { Badge, StatusBadge } from '@/components/ui/Badge';
import { DataTable, type Column } from '@/components/ui/DataTable';
import { Modal } from '@/components/ui/Modal';
import { useToast } from '@/components/ui/Toast';
import { useAuth } from '@/lib/auth';
import { formatCurrency, formatDate, formatDateTime } from '@/lib/utils';
import { getAppSettings } from '@/lib/settings';
import { getErrorMessage } from '@/lib/errorUtils';
import {
  maintenanceApi,
  type MaintenanceJob,
  type MaintenanceSchedule,
  type Workshop,
  type ServiceCategory,
  type Part,
  type StockLocation,
  type StockBalance,
  type StockMovement,
} from '@/lib/maintenanceApi';
import { masterdataApi, type Vehicle, type VendorLookupItem } from '@/lib/masterdataApi';

const TYPE_OPTIONS = [
  { label: 'All Types', value: '' },
  { label: 'Preventive', value: 'preventive' },
  { label: 'Corrective', value: 'corrective' },
  { label: 'Accident Repair', value: 'accident_repair' },
  { label: 'Breakdown Repair', value: 'breakdown_repair' },
];

const STATUS_OPTIONS = [
  { label: 'All Statuses', value: '' },
  { label: 'Requested', value: 'requested' },
  { label: 'Approved', value: 'approved' },
  { label: 'In Progress', value: 'in_progress' },
  { label: 'Completed', value: 'completed' },
  { label: 'Cancelled', value: 'cancelled' },
];

export function MaintenancePage() {
  const { can, currentCompany, user } = useAuth();
  const { currencyCode } = getAppSettings();
  const toast = useToast();

  const [jobs, setJobs] = useState<MaintenanceJob[]>([]);
  const [schedules, setSchedules] = useState<MaintenanceSchedule[]>([]);
  const [vehicles, setVehicles] = useState<Vehicle[]>([]);
  const [workshops, setWorkshops] = useState<Workshop[]>([]);
  const [categories, setCategories] = useState<ServiceCategory[]>([]);
  const [vendors, setVendors] = useState<VendorLookupItem[]>([]);
  const [parts, setParts] = useState<Part[]>([]);
  const [stockLocations, setStockLocations] = useState<StockLocation[]>([]);
  const [stockBalances, setStockBalances] = useState<StockBalance[]>([]);
  const [stockMovements, setStockMovements] = useState<StockMovement[]>([]);
  const [loading, setLoading] = useState(true);

  // Filters
  const [search, setSearch] = useState('');
  const [statusFilter, setStatusFilter] = useState('');
  const [typeFilter, setTypeFilter] = useState('');
  const [workshopFilter, setWorkshopFilter] = useState('');

  // Tab view: Jobs vs PM Schedules vs Settings
  const [activeTab, setActiveTab] = useState<'jobs' | 'pm_schedules' | 'settings'>('jobs');

  // New Job Modal
  const [showNewJob, setShowNewJob] = useState(false);
  const [newVehicleId, setNewVehicleId] = useState('');
  const [newWorkshopId, setNewWorkshopId] = useState('');
  const [newType, setNewType] = useState<
    'preventive' | 'corrective' | 'accident_repair' | 'breakdown_repair'
  >('preventive');
  const [newProblem, setNewProblem] = useState('');
  const [newCategoryId, setNewCategoryId] = useState('');
  const [newScheduleId, setNewScheduleId] = useState('');
  const [newOdometer, setNewOdometer] = useState('');
  const [creatingJob, setCreatingJob] = useState(false);

  // Detail Modal
  const [selectedJob, setSelectedJob] = useState<MaintenanceJob | null>(null);

  // Job Actions inside Detail Modal
  const [startOdo, setStartOdo] = useState('');
  const [actionLoading, setActionLoading] = useState(false);

  // Labour modal
  const [showLabourModal, setShowLabourModal] = useState(false);
  const [labourDesc, setLabourDesc] = useState('');
  const [labourHours, setLabourHours] = useState('');
  const [labourRate, setLabourRate] = useState('');

  // External service modal
  const [showExtModal, setShowExtModal] = useState(false);
  const [extVendorId, setExtVendorId] = useState('');
  const [extDesc, setExtDesc] = useState('');
  const [extAmount, setExtAmount] = useState('');
  const [extInvoiceRef, setExtInvoiceRef] = useState('');

  // Complete modal
  const [showCompleteModal, setShowCompleteModal] = useState(false);
  const [completeWorkPerformed, setCompleteWorkPerformed] = useState('');
  const [completeOdo, setCompleteOdo] = useState('');
  const [completeWarranty, setCompleteWarranty] = useState('');

  // Issue Part modal
  const [showIssuePartModal, setShowIssuePartModal] = useState(false);
  const [issuePartId, setIssuePartId] = useState('');
  const [issueLocationId, setIssueLocationId] = useState('');
  const [issueQty, setIssueQty] = useState('');
  const [issueError, setIssueError] = useState<string | null>(null);
  const [issueLoading, setIssueLoading] = useState(false);

  // Service Category modal (Settings)
  const [showCatModal, setShowCatModal] = useState(false);
  const [editCat, setEditCat] = useState<ServiceCategory | null>(null);
  const [catCode, setCatCode] = useState('');
  const [catName, setCatName] = useState('');
  const [savingCat, setSavingCat] = useState(false);

  const loadData = useCallback(async () => {
    setLoading(true);
    try {
      const [jRes, sRes, vRes, wRes, catRes, venRes, pRes, locRes, bRes, mRes] = await Promise.all([
        maintenanceApi.jobs.list({ page_size: 250 }),
        maintenanceApi.schedules.list({ page_size: 250 }),
        masterdataApi.vehicles.list({ page_size: 250 }),
        maintenanceApi.workshops.list({ page_size: 200 }),
        maintenanceApi.serviceCategories.list({ page_size: 100 }),
        masterdataApi.vendors.lookup(),
        maintenanceApi.parts.list({ page_size: 250 }).catch(() => ({ count: 0, results: [] })),
        maintenanceApi.stockLocations.list({ page_size: 100 }).catch(() => ({ count: 0, results: [] })),
        maintenanceApi.stockBalances.list({ page_size: 500 }).catch(() => ({ count: 0, results: [] })),
        maintenanceApi.stockMovements.list({ page_size: 250 }).catch(() => ({ count: 0, results: [] })),
      ]);
      setJobs(jRes.results || []);
      setSchedules(sRes.results || []);
      setVehicles(Array.isArray(vRes) ? vRes : (vRes as { results?: Vehicle[] }).results || []);
      setWorkshops(wRes.results || []);
      setCategories(catRes.results || []);
      setVendors(Array.isArray(venRes) ? venRes : []);
      setParts(pRes.results || []);
      setStockLocations(locRes.results || []);
      setStockBalances(bRes.results || []);
      setStockMovements(mRes.results || []);
    } catch {
      toast({ type: 'error', title: 'Failed to load maintenance data' });
    } finally {
      setLoading(false);
    }
  }, [toast]);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  // Refresh single job in detail view along with movements and balances
  const refreshSelectedJob = async (jobId: string) => {
    try {
      const [updated, mRes, bRes] = await Promise.all([
        maintenanceApi.jobs.get(jobId),
        maintenanceApi.stockMovements.list({ page_size: 250 }).catch(() => ({ count: 0, results: [] })),
        maintenanceApi.stockBalances.list({ page_size: 500 }).catch(() => ({ count: 0, results: [] })),
      ]);
      setSelectedJob(updated);
      if (mRes.results) setStockMovements(mRes.results);
      if (bRes.results) setStockBalances(bRes.results);
      void loadData();
    } catch (err) {
      toast({ type: 'error', title: 'Failed to refresh job card', description: getErrorMessage(err) });
    }
  };

  // Filtered jobs
  const filteredJobs = useMemo(() => {
    return jobs.filter((j) => {
      if (statusFilter && j.status !== statusFilter) return false;
      if (typeFilter && j.maintenance_type !== typeFilter) return false;
      if (workshopFilter && j.workshop !== workshopFilter) return false;
      if (search) {
        const q = search.toLowerCase();
        const v = vehicles.find((veh) => veh.id === j.vehicle);
        const w = workshops.find((wsh) => wsh.id === j.workshop);
        const matchCard = j.job_card_no?.toLowerCase().includes(q);
        const matchProb = j.problem?.toLowerCase().includes(q);
        const matchVeh = v?.unit_no?.toLowerCase().includes(q) || v?.registration_no?.toLowerCase().includes(q);
        const matchWs = w?.name?.toLowerCase().includes(q);
        if (!matchCard && !matchProb && !matchVeh && !matchWs) return false;
      }
      return true;
    });
  }, [jobs, statusFilter, typeFilter, workshopFilter, search, vehicles, workshops]);

  // Summary computed strictly from filtered list
  const summary = useMemo(() => {
    const active = filteredJobs.filter(
      (j) => j.status === 'requested' || j.status === 'approved' || j.status === 'in_progress'
    ).length;
    const completed = filteredJobs.filter((j) => j.status === 'completed').length;
    const totalSpend = filteredJobs.reduce((acc, j) => acc + (parseFloat(j.total_cost || '0') || 0), 0);
    const dueSchedules = schedules.filter((s) => s.status === 'due').length;
    return { active, completed, totalSpend, dueSchedules };
  }, [filteredJobs, schedules]);

  // Set default odometer when vehicle is selected in New Job Modal (#32)
  useEffect(() => {
    if (newVehicleId) {
      const v = vehicles.find((veh) => veh.id === newVehicleId);
      if (v && v.current_odometer_km != null) {
        setNewOdometer(String(v.current_odometer_km));
      } else {
        setNewOdometer('');
      }
    } else {
      setNewOdometer('');
    }
  }, [newVehicleId, vehicles]);

  // Pre-fill odometer when job detail opens (#32)
  useEffect(() => {
    if (!selectedJob) return;
    const defaultOdo = selectedJob.odometer_km ? String(selectedJob.odometer_km) : '';
    if (selectedJob.status === 'approved') {
      setStartOdo(defaultOdo);
    }
    if (selectedJob.status === 'in_progress') {
      setCompleteOdo(defaultOdo);
    }
  }, [selectedJob]);


  // Parts issued for currently selected job
  const selectedJobParts = useMemo(() => {
    if (!selectedJob) return [];
    return stockMovements.filter(
      (m) =>
        (m.maintenance_job === selectedJob.id || (m as any).maintenance_job_id === selectedJob.id) &&
        m.movement_type === 'issue'
    );
  }, [selectedJob, stockMovements]);

  // Create Job
  const handleCreateJob = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newVehicleId || !newWorkshopId || !newProblem.trim()) {
      toast({ type: 'error', title: 'Vehicle, Workshop, and Problem description are required' });
      return;
    }
    setCreatingJob(true);
    try {
      const created = await maintenanceApi.jobs.create({
        vehicle_id: newVehicleId,
        workshop_id: newWorkshopId,
        maintenance_type: newType,
        problem: newProblem.trim(),
        service_category_id: newCategoryId || null,
        maintenance_schedule_id: newScheduleId || null,
        odometer_km: newOdometer ? Number(newOdometer) : undefined,
      });
      toast({ type: 'success', title: `Job card ${created.job_card_no} created` });
      setShowNewJob(false);
      setNewVehicleId('');
      setNewWorkshopId('');
      setNewProblem('');
      setNewCategoryId('');
      setNewScheduleId('');
      setNewOdometer('');
      void loadData();
    } catch (err) {
      toast({
        type: 'error',
        title: 'Failed to create job card',
        description: getErrorMessage(err),
      });
    } finally {
      setCreatingJob(false);
    }
  };

  // Job Actions
  const handleStartJob = async () => {
    if (!selectedJob) return;
    setActionLoading(true);
    try {
      await maintenanceApi.jobs.start(selectedJob.id, startOdo ? Number(startOdo) : undefined);
      toast({ type: 'success', title: 'Maintenance job started — vehicle placed in workshop' });
      setStartOdo('');
      await refreshSelectedJob(selectedJob.id);
    } catch (err) {
      toast({
        type: 'error',
        title: 'Could not start job',
        description: getErrorMessage(err),
      });
    } finally {
      setActionLoading(false);
    }
  };

  // Service Category handlers
  const openNewCatModal = () => {
    setEditCat(null);
    setCatCode('');
    setCatName('');
    setShowCatModal(true);
  };

  const openEditCatModal = (cat: ServiceCategory) => {
    setEditCat(cat);
    setCatCode(cat.code);
    setCatName(cat.name);
    setShowCatModal(true);
  };

  const handleSaveCat = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!catCode.trim() || !catName.trim()) return;
    setSavingCat(true);
    try {
      if (editCat) {
        await maintenanceApi.serviceCategories.update(editCat.id, { code: catCode.trim(), name: catName.trim() });
        toast({ type: 'success', title: 'Service category updated' });
      } else {
        await maintenanceApi.serviceCategories.create({ code: catCode.trim(), name: catName.trim() });
        toast({ type: 'success', title: 'Service category created' });
      }
      setShowCatModal(false);
      void loadData();
    } catch (err) {
      toast({ type: 'error', title: 'Could not save category', description: getErrorMessage(err) });
    } finally {
      setSavingCat(false);
    }
  };

  const handleCancelJob = async () => {
    if (!selectedJob) return;
    setActionLoading(true);
    try {
      await maintenanceApi.jobs.cancel(selectedJob.id);
      toast({ type: 'success', title: 'Job card cancelled' });
      await refreshSelectedJob(selectedJob.id);
    } catch (err) {
      toast({
        type: 'error',
        title: 'Could not cancel job',
        description: getErrorMessage(err),
      });
    } finally {
      setActionLoading(false);
    }
  };

  const openLabourModal = () => {
    if (!selectedJob) return;
    const ws = workshops.find((w) => w.id === selectedJob.workshop);
    const defaultRate = ws?.labour_rate_per_hour ? String(ws.labour_rate_per_hour) : '';
    setLabourDesc('');
    setLabourHours('');
    setLabourRate(defaultRate);
    setShowLabourModal(true);
  };

  const handleAddLabour = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedJob || !labourDesc.trim() || !labourHours) return;
    setActionLoading(true);
    try {
      await maintenanceApi.jobs.addLabour(selectedJob.id, {
        description: labourDesc.trim(),
        hours: Number(labourHours),
        rate: labourRate ? Number(labourRate) : undefined,
      });
      toast({ type: 'success', title: 'Labour line added' });
      setShowLabourModal(false);
      setLabourDesc('');
      setLabourHours('');
      setLabourRate('');
      await refreshSelectedJob(selectedJob.id);
    } catch (err) {
      toast({
        type: 'error',
        title: 'Could not add labour',
        description: getErrorMessage(err),
      });
    } finally {
      setActionLoading(false);
    }
  };

  const handleIssuePart = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedJob || !issuePartId || !issueLocationId || !issueQty) {
      setIssueError('Please select a part, stock location, and enter quantity.');
      return;
    }
    const qty = Number(issueQty);
    if (isNaN(qty) || qty <= 0) {
      setIssueError('Quantity must be greater than zero.');
      return;
    }
    setIssueLoading(true);
    setIssueError(null);
    try {
      await maintenanceApi.stockMovements.create({
        part_id: issuePartId,
        stock_location_id: issueLocationId,
        movement_type: 'issue',
        quantity: qty,
        maintenance_job_id: selectedJob.id,
      });
      toast({ type: 'success', title: 'Part successfully issued to job card' });
      setShowIssuePartModal(false);
      setIssuePartId('');
      setIssueLocationId('');
      setIssueQty('');
      setIssueError(null);
      await refreshSelectedJob(selectedJob.id);
    } catch (err) {
      const msg = getErrorMessage(err, 'Failed to issue part');
      setIssueError(msg);
      toast({
        type: 'error',
        title: 'Could not issue part',
        description: msg,
      });
    } finally {
      setIssueLoading(false);
    }
  };

  const handleAddExtService = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedJob || !extVendorId || !extDesc.trim() || !extAmount) return;
    setActionLoading(true);
    try {
      await maintenanceApi.jobs.addExternalService(selectedJob.id, {
        vendor_id: extVendorId,
        description: extDesc.trim(),
        amount: Number(extAmount),
        vendor_invoice_ref: extInvoiceRef.trim() || undefined,
      });
      toast({ type: 'success', title: 'External service line added' });
      setShowExtModal(false);
      setExtVendorId('');
      setExtDesc('');
      setExtAmount('');
      setExtInvoiceRef('');
      await refreshSelectedJob(selectedJob.id);
    } catch (err) {
      toast({
        type: 'error',
        title: 'Could not add external service',
        description: getErrorMessage(err),
      });
    } finally {
      setActionLoading(false);
    }
  };

  const handleCompleteJob = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedJob || !completeWorkPerformed.trim()) return;
    setActionLoading(true);
    try {
      await maintenanceApi.jobs.complete(selectedJob.id, {
        work_performed: completeWorkPerformed.trim(),
        odometer_km: completeOdo ? Number(completeOdo) : undefined,
        warranty_until: completeWarranty || undefined,
      });
      toast({ type: 'success', title: 'Job completed — vehicle returned to available' });
      setShowCompleteModal(false);
      setCompleteWorkPerformed('');
      setCompleteOdo('');
      setCompleteWarranty('');
      await refreshSelectedJob(selectedJob.id);
    } catch (err) {
      toast({
        type: 'error',
        title: 'Could not complete job',
        description: getErrorMessage(err),
      });
    } finally {
      setActionLoading(false);
    }
  };

  // Refresh schedules trigger
  const handleRefreshSchedules = async () => {
    const compId = currentCompany?.id || user?.companies[0]?.id;
    if (!compId) return;
    try {
      const res = await maintenanceApi.schedules.refresh(compId);
      toast({
        type: 'success',
        title: 'Schedules refreshed',
        description: `${res.schedules_refreshed} schedules evaluated.`,
      });
      void loadData();
    } catch {
      toast({ type: 'error', title: 'Failed to refresh schedules' });
    }
  };

  // Generate schedules trigger
  const [generatingSchedules, setGeneratingSchedules] = useState(false);
  const handleGenerateSchedules = async () => {
    const compId = currentCompany?.id || user?.companies[0]?.id;
    if (!compId) return;
    setGeneratingSchedules(true);
    try {
      const res = await maintenanceApi.plans.generateSchedules(compId);
      toast({
        type: 'success',
        title: 'Schedules generated',
        description: `${res.schedules_generated} schedule(s) generated from PM plans.`,
      });
      void loadData();
    } catch {
      toast({ type: 'error', title: 'Failed to generate schedules from plans' });
    } finally {
      setGeneratingSchedules(false);
    }
  };


  // DataTable columns
  const columns: Column<MaintenanceJob>[] = [
    {
      key: 'job_card_no',
      header: 'Job Card #',
      render: (j) => (
        <button
          onClick={() => setSelectedJob(j)}
          className="font-mono text-sm font-semibold text-brand-700 hover:underline"
        >
          {j.job_card_no}
        </button>
      ),
    },
    {
      key: 'vehicle',
      header: 'Vehicle',
      render: (j) => {
        const v = vehicles.find((veh) => veh.id === j.vehicle);
        return v ? (
          <Link
            to={`/app/fleet/vehicles/${v.id}`}
            className="flex items-center gap-1.5 font-medium text-slate-800 hover:text-brand-700 hover:underline"
          >
            <span>{v.unit_no}</span>
            <span className="text-xs text-slate-400">({v.registration_no})</span>
          </Link>
        ) : (
          <span className="text-slate-400">—</span>
        );
      },
    },
    {
      key: 'type',
      header: 'Type',
      render: (j) => (
        <Badge tone={j.maintenance_type === 'preventive' ? 'brand' : 'neutral'}>
          {j.maintenance_type.replace('_', ' ')}
        </Badge>
      ),
    },
    {
      key: 'problem',
      header: 'Problem / Work',
      render: (j) => (
        <span className="max-w-[200px] truncate block text-slate-600 text-xs" title={j.problem}>
          {j.problem}
        </span>
      ),
    },
    {
      key: 'workshop',
      header: 'Workshop',
      render: (j) => {
        const w = workshops.find((wsh) => wsh.id === j.workshop);
        return w ? (
          <span className="text-xs font-medium text-slate-700">{w.name}</span>
        ) : (
          <span className="text-slate-400">—</span>
        );
      },
    },
    {
      key: 'start_at',
      header: 'Start Date & Time',
      render: (j) => (
        <span className="text-xs text-slate-600">
          {j.start_at ? formatDateTime(j.start_at) : 'Not started'}
        </span>
      ),
    },
    {
      key: 'cost',
      header: 'Total Cost',
      align: 'right',
      render: (j) => (
        <span className="font-semibold text-brand-950">
          {formatCurrency(parseFloat(j.total_cost || '0'))}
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
    <div>
      <PageHeader
        title="Fleet Maintenance"
        description="Preventive maintenance schedules, job cards, workshop repairs, and lifecycle cost tracking."
        breadcrumbs={[{ label: 'Maintenance' }, { label: 'Jobs & Orders' }]}
        actions={
          <div className="flex items-center gap-2">
            {can('maintenance:write') && (
              <>
                <Button
                  variant="outline"
                  size="sm"
                  icon={RefreshCw}
                  onClick={handleRefreshSchedules}
                >
                  Refresh PM Due
                </Button>
                <Button
                  variant="outline"
                  size="sm"
                  loading={generatingSchedules}
                  onClick={handleGenerateSchedules}
                >
                  Generate Schedules
                </Button>
              </>
            )}

            {can('maintenance:write') && (
              <Button
                variant="primary"
                size="sm"
                icon={Plus}
                onClick={() => setShowNewJob(true)}
              >
                New Job Card
              </Button>
            )}
          </div>
        }
      />

      {/* KPI Summary Cards */}
      <div className="mb-5 grid grid-cols-2 gap-4 lg:grid-cols-4">
        <Card className="px-4 py-3.5">
          <p className="text-xs font-medium text-slate-500">Active Work Orders</p>
          <p className="mt-1 font-display text-2xl font-bold text-sky-600">{summary.active}</p>
        </Card>
        <Card className="px-4 py-3.5">
          <p className="text-xs font-medium text-slate-500">Maintenance Spend</p>
          <p className="mt-1 font-display text-2xl font-bold text-brand-900">
            {formatCurrency(summary.totalSpend)}
          </p>
        </Card>
        <Card className="px-4 py-3.5">
          <p className="text-xs font-medium text-slate-500">PM Schedules Due</p>
          <p className="mt-1 font-display text-2xl font-bold text-amber-600">{summary.dueSchedules}</p>
        </Card>
        <Card className="px-4 py-3.5">
          <p className="text-xs font-medium text-slate-500">Completed Orders</p>
          <p className="mt-1 font-display text-2xl font-bold text-emerald-600">{summary.completed}</p>
        </Card>
      </div>

      {/* Tabs */}
      <div className="mb-4 flex border-b border-slate-200">
        <button
          onClick={() => setActiveTab('jobs')}
          className={`border-b-2 px-4 py-2.5 text-sm font-medium ${
            activeTab === 'jobs'
              ? 'border-brand-700 text-brand-800'
              : 'border-transparent text-slate-500 hover:text-slate-700'
          }`}
        >
          Job Cards ({filteredJobs.length})
        </button>
        <button
          onClick={() => setActiveTab('pm_schedules')}
          className={`border-b-2 px-4 py-2.5 text-sm font-medium ${
            activeTab === 'pm_schedules'
              ? 'border-brand-700 text-brand-800'
              : 'border-transparent text-slate-500 hover:text-slate-700'
          }`}
        >
          PM Schedules ({schedules.length})
        </button>
        {can('maintenance:write') && (
          <button
            onClick={() => setActiveTab('settings')}
            className={`border-b-2 px-4 py-2.5 text-sm font-medium ${
              activeTab === 'settings'
                ? 'border-brand-700 text-brand-800'
                : 'border-transparent text-slate-500 hover:text-slate-700'
            }`}
          >
            Settings
          </button>
        )}
      </div>

      {activeTab === 'jobs' && (
        <Card>
          <Toolbar className="p-4">
            <SearchInput
              value={search}
              onChange={setSearch}
              placeholder="Search by job card, vehicle, or problem..."
              className="w-72"
            />
            <div className="w-40">
              <Select
                value={statusFilter}
                onChange={(e) => setStatusFilter(e.target.value)}
                options={STATUS_OPTIONS}
              />
            </div>
            <div className="w-44">
              <Select
                value={typeFilter}
                onChange={(e) => setTypeFilter(e.target.value)}
                options={TYPE_OPTIONS}
              />
            </div>
            <div className="w-48">
              <Select
                value={workshopFilter}
                onChange={(e) => setWorkshopFilter(e.target.value)}
                options={[
                  { label: 'All Workshops', value: '' },
                  ...workshops.map((w) => ({ label: w.name, value: w.id })),
                ]}
              />
            </div>
          </Toolbar>

          <DataTable
            columns={columns}
            data={filteredJobs}
            keyField={(j) => j.id}
            loading={loading}
            emptyTitle="No maintenance job cards matching criteria."
          />
        </Card>
      )}

      {activeTab === 'pm_schedules' && (
        <Card>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="border-b border-slate-200 bg-slate-50 text-xs font-semibold text-slate-600">
                <tr>
                  <th className="p-3">Vehicle</th>
                  <th className="p-3">Status</th>
                  <th className="p-3">Last Done Date</th>
                  <th className="p-3">Last Done KM</th>
                  <th className="p-3">Next Due Date</th>
                  <th className="p-3">Next Due KM</th>
                  <th className="p-3 text-right">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {schedules.map((s) => {
                  const v = vehicles.find((veh) => veh.id === s.vehicle);
                  return (
                    <tr key={s.id} className="hover:bg-slate-50/50">
                      <td className="p-3">
                        {v ? (
                          <Link
                            to={`/app/fleet/vehicles/${v.id}`}
                            className="font-medium text-brand-700 hover:underline"
                          >
                            {v.unit_no} ({v.registration_no})
                          </Link>
                        ) : (
                          <span className="text-slate-400">—</span>
                        )}
                      </td>
                      <td className="p-3">
                        <StatusBadge status={s.status} />
                      </td>
                      <td className="p-3 text-xs text-slate-600">
                        {s.last_done_date ? formatDate(s.last_done_date, 'short') : '—'}
                      </td>
                      <td className="p-3 text-xs text-slate-600">
                        {s.last_done_km ? `${Number(s.last_done_km).toLocaleString()} km` : '—'}
                      </td>
                      <td className="p-3 text-xs font-medium text-slate-800">
                        {s.next_due_date ? formatDate(s.next_due_date, 'short') : '—'}
                      </td>
                      <td className="p-3 text-xs font-medium text-slate-800">
                        {s.next_due_km ? `${Number(s.next_due_km).toLocaleString()} km` : '—'}
                      </td>
                      <td className="p-3 text-right">
                        {can('maintenance:write') && (
                          <Button
                            variant="ghost"
                            size="xs"
                            onClick={() => {
                              setNewVehicleId(s.vehicle);
                              setNewType('preventive');
                              setNewScheduleId(s.id);
                              setShowNewJob(true);
                            }}
                          >
                            Create Job Card
                          </Button>
                        )}
                      </td>
                    </tr>
                  );
                })}
                {schedules.length === 0 && (
                  <tr>
                    <td colSpan={7} className="p-6 text-center text-xs text-slate-400">
                      No PM schedules configured yet.
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        </Card>
      )}

      {activeTab === 'settings' && (
        <Card>
          <div className="flex items-center justify-between px-4 py-3 border-b border-slate-200">
            <h3 className="text-sm font-semibold text-slate-800">Service Categories</h3>
            {can('maintenance:write') && (
              <Button variant="primary" size="sm" icon={Plus} onClick={openNewCatModal}>
                Add Category
              </Button>
            )}
          </div>
          <table className="w-full text-left text-sm">
            <thead className="border-b border-slate-200 bg-slate-50 text-xs font-semibold text-slate-600">
              <tr>
                <th className="p-3">Code</th>
                <th className="p-3">Name</th>
                <th className="p-3 text-right">Action</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {categories.map((cat) => (
                <tr key={cat.id} className="hover:bg-slate-50/60">
                  <td className="p-3 font-mono text-xs font-semibold text-slate-700">{cat.code}</td>
                  <td className="p-3 text-slate-800">{cat.name}</td>
                  <td className="p-3 text-right">
                    {can('maintenance:write') && (
                      <Button variant="ghost" size="xs" onClick={() => openEditCatModal(cat)}>
                        Edit
                      </Button>
                    )}
                  </td>
                </tr>
              ))}
              {categories.length === 0 && (
                <tr>
                  <td colSpan={3} className="p-6 text-center text-xs text-slate-400">
                    No service categories configured. Add one to get started.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </Card>
      )}

      {/* New Maintenance Job Modal */}
      <Modal
        open={showNewJob}
        onClose={() => setShowNewJob(false)}
        title="Create Maintenance Job Card"
        subtitle="Open a maintenance repair or preventive service order."
        footer={
          <div className="flex justify-end gap-2">
            <Button variant="secondary" onClick={() => setShowNewJob(false)}>
              Cancel
            </Button>
            <Button
              variant="primary"
              onClick={handleCreateJob}
              loading={creatingJob}
            >
              Open Job Card
            </Button>
          </div>
        }
      >
        <form onSubmit={handleCreateJob} className="space-y-4">
          <Field label="Vehicle" required>
            <Select
              value={newVehicleId}
              onChange={(e) => setNewVehicleId(e.target.value)}
              options={[
                { label: 'Select Vehicle', value: '' },
                ...vehicles.map((v) => ({
                  label: `${v.unit_no} (${v.registration_no}) - ${v.current_status}`,
                  value: v.id,
                })),
              ]}
              emptyHint={{ entityName: 'Vehicles', createHref: '/app/fleet/vehicles', hasPermission: can('fleet:write') }}
              required
            />
          </Field>

          <div className="grid grid-cols-2 gap-4">
            <Field label="Workshop" required>
              <Select
                value={newWorkshopId}
                onChange={(e) => setNewWorkshopId(e.target.value)}
                options={[
                  { label: 'Select Workshop', value: '' },
                  ...workshops.map((w) => ({ label: `${w.code} - ${w.name}`, value: w.id })),
                ]}
                emptyHint={{ entityName: 'Workshops', createHref: '/app/maintenance/workshops', hasPermission: can('maintenance:write') }}
                required
              />
            </Field>

            <Field label="Maintenance Type" required>
              <Select
                value={newType}
                onChange={(e) => setNewType(e.target.value as any)}
                options={[
                  { label: 'Preventive Service', value: 'preventive' },
                  { label: 'Corrective Repair', value: 'corrective' },
                  { label: 'Accident Repair', value: 'accident_repair' },
                  { label: 'Breakdown Repair', value: 'breakdown_repair' },
                ]}
              />
            </Field>
          </div>

          <Field label="Service Category">
            <Select
              value={newCategoryId}
              onChange={(e) => setNewCategoryId(e.target.value)}
              options={[
                { label: 'Select Service Category (Optional)', value: '' },
                ...categories
                  .filter((c) => c.is_active !== false)
                  .map((c) => ({ label: `${c.code} - ${c.name}`, value: c.id })),
              ]}
              emptyHint={{ entityName: 'Service Categories', createHref: '/app/admin/settings?tab=service-categories', hasPermission: can('platform:write') || can('maintenance:write') }}
            />
          </Field>

          <Field label="Odometer (km)" hint="Defaults to vehicle's current odometer; cannot be lower">
            <Input
              type="number"
              value={newOdometer}
              onChange={(e) => setNewOdometer(e.target.value)}
              placeholder="e.g. 142000"
            />
          </Field>

          <Field label="Problem / Work Required" required>
            <Textarea
              value={newProblem}
              onChange={(e) => setNewProblem(e.target.value)}
              placeholder="Describe driver fault report, PM checklist code, or issues..."
              rows={3}
              required
            />
          </Field>
        </form>
      </Modal>

      {/* Job Detail Modal */}
      {selectedJob && (
        <Modal
          open={Boolean(selectedJob)}
          onClose={() => setSelectedJob(null)}
          title={`Job Card: ${selectedJob.job_card_no}`}
          subtitle={`Type: ${selectedJob.maintenance_type.replace('_', ' ').toUpperCase()}`}
          size="xl"
        >
          <div className="space-y-6">
            {/* Top Info Bar */}
            <div className="flex flex-wrap items-center justify-between gap-3 rounded-lg bg-slate-50 p-3.5 text-xs border border-slate-200">
              <div>
                <span className="text-slate-400">Status: </span>
                <StatusBadge status={selectedJob.status} />
              </div>
              <div>
                <span className="text-slate-400">Total Cost: </span>
                <span className="text-sm font-bold text-brand-900">
                  {formatCurrency(parseFloat(selectedJob.total_cost || '0'))}
                </span>
              </div>
              <div>
                <span className="text-slate-400">Labour: </span>
                <span className="font-semibold text-slate-700">
                  {formatCurrency(parseFloat(selectedJob.labour_cost || '0'))}
                </span>
              </div>
              <div>
                <span className="text-slate-400">Parts: </span>
                <span className="font-semibold text-slate-700">
                  {formatCurrency(parseFloat(selectedJob.parts_cost || '0'))}
                </span>
              </div>
              <div>
                <span className="text-slate-400">External: </span>
                <span className="font-semibold text-slate-700">
                  {formatCurrency(parseFloat(selectedJob.external_services_cost || '0'))}
                </span>
              </div>
            </div>

            {/* Action Bar based on Status & Permission */}
            {can('maintenance:write') && (
              <div className="flex flex-wrap items-center gap-2 border-b border-slate-200 pb-4">
                {selectedJob.status === 'requested' && (
                  <div className="flex items-center justify-between w-full">
                    <span className="text-xs text-amber-700 bg-amber-50 border border-amber-200 rounded-md px-2.5 py-1">
                      Awaiting approval before work can be started.
                    </span>
                    <Button
                      variant="outline"
                      size="sm"
                      className="text-rose-600 hover:bg-rose-50"
                      onClick={handleCancelJob}
                      loading={actionLoading}
                    >
                      Cancel Job
                    </Button>
                  </div>
                )}

                {selectedJob.status === 'approved' && (
                  <div className="flex items-center gap-2">
                    <Input
                      type="number"
                      placeholder="Start Odometer (KM)"
                      value={startOdo}
                      onChange={(e) => setStartOdo(e.target.value)}
                      className="w-48 text-xs"
                    />
                    <Button
                      variant="primary"
                      size="sm"
                      onClick={handleStartJob}
                      loading={actionLoading}
                    >
                      Start Job
                    </Button>
                    <Button
                      variant="outline"
                      size="sm"
                      className="text-rose-600 hover:bg-rose-50"
                      onClick={handleCancelJob}
                      loading={actionLoading}
                    >
                      Cancel Job
                    </Button>
                  </div>
                )}

                {selectedJob.status === 'in_progress' && (
                  <>
                    <Button
                      variant="outline"
                      size="sm"
                      icon={Plus}
                      onClick={openLabourModal}
                    >
                      Add Labour
                    </Button>
                    <Button
                      variant="outline"
                      size="sm"
                      icon={Plus}
                      onClick={() => {
                        setIssuePartId('');
                        setIssueLocationId('');
                        setIssueQty('');
                        setIssueError(null);
                        setShowIssuePartModal(true);
                      }}
                    >
                      Issue Part
                    </Button>
                    <Button
                      variant="outline"
                      size="sm"
                      icon={Plus}
                      onClick={() => setShowExtModal(true)}
                    >
                      Add External Service
                    </Button>
                    <Button
                      variant="primary"
                      size="sm"
                      icon={CheckCircle2}
                      onClick={() => setShowCompleteModal(true)}
                    >
                      Complete Job
                    </Button>
                  </>
                )}
              </div>
            )}

            {/* Overview Details */}
            <div className="grid grid-cols-2 sm:grid-cols-3 gap-4 text-xs">
              <div>
                <p className="font-semibold text-slate-500 uppercase tracking-wider">Service Category</p>
                <p className="mt-1 text-slate-800 font-medium">
                  {(selectedJob as any).service_category_name || categories.find((c) => c.id === selectedJob.service_category)?.name || 'None'}
                </p>
              </div>
              <div>
                <p className="font-semibold text-slate-500 uppercase tracking-wider">Problem Description</p>
                <p className="mt-1 text-slate-800">{selectedJob.problem}</p>
              </div>
              <div>
                <p className="font-semibold text-slate-500 uppercase tracking-wider">Work Performed</p>
                <p className="mt-1 text-slate-800">{selectedJob.work_performed || 'Pending completion.'}</p>
              </div>
              <div>
                <p className="font-semibold text-slate-500 uppercase tracking-wider">Start / End Time</p>
                <p className="mt-1 text-slate-800">
                  {!selectedJob.start_at
                    ? 'Not started'
                    : !selectedJob.end_at
                    ? `${formatDateTime(selectedJob.start_at)} → In progress`
                    : `${formatDateTime(selectedJob.start_at)} → ${formatDateTime(selectedJob.end_at)}`}
                </p>
              </div>
              <div>
                <p className="font-semibold text-slate-500 uppercase tracking-wider">Warranty Expiry</p>
                <p className="mt-1 text-slate-800">
                  {selectedJob.warranty_until ? formatDate(selectedJob.warranty_until, 'short') : 'None'}
                </p>
              </div>
            </div>

            {/* Labour Entries Table */}
            <div>
              <div className="mb-2 flex items-center justify-between">
                <h4 className="text-xs font-bold uppercase tracking-wider text-slate-700">
                  Labour Entries ({selectedJob.labour_entries?.length || 0})
                </h4>
                {can('maintenance:write') && selectedJob.status === 'in_progress' && (
                  <Button
                    variant="ghost"
                    size="xs"
                    icon={Plus}
                    onClick={openLabourModal}
                  >
                    Add Labour
                  </Button>
                )}
              </div>
              <div className="overflow-x-auto">
              <table className="w-full text-left text-xs border border-slate-200 rounded-lg overflow-hidden">
                <thead className="bg-slate-50 text-slate-500 border-b border-slate-200">
                  <tr>
                    <th className="p-2.5">Description</th>
                    <th className="p-2.5">Hours</th>
                    <th className="p-2.5">Rate</th>
                    <th className="p-2.5 text-right">Total</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {(selectedJob.labour_entries || []).map((l) => (
                    <tr key={l.id}>
                      <td className="p-2.5 text-slate-800">{l.description}</td>
                      <td className="p-2.5 text-slate-600">{l.hours} hrs</td>
                      <td className="p-2.5 text-slate-600">{formatCurrency(parseFloat(l.rate || '0'))}</td>
                      <td className="p-2.5 text-right font-medium text-slate-900">
                        {formatCurrency(parseFloat(l.amount || '0'))}
                      </td>
                    </tr>
                  ))}
                  {(!selectedJob.labour_entries || selectedJob.labour_entries.length === 0) && (
                    <tr>
                      <td colSpan={4} className="p-3 text-center text-slate-400 italic">
                        No labour entries recorded.
                      </td>
                    </tr>
                  )}
                </tbody>
              </table>
              </div>
            </div>

            {/* Parts Issued Table */}
            <div>
              <div className="mb-2 flex items-center justify-between">
                <h4 className="text-xs font-bold uppercase tracking-wider text-slate-700">
                  Parts Issued ({selectedJobParts.length})
                </h4>
                {can('maintenance:write') && selectedJob.status === 'in_progress' && (
                  <Button
                    variant="ghost"
                    size="xs"
                    icon={Plus}
                    onClick={() => {
                      setIssuePartId('');
                      setIssueLocationId('');
                      setIssueQty('');
                      setIssueError(null);
                      setShowIssuePartModal(true);
                    }}
                  >
                    Issue Part
                  </Button>
                )}
              </div>
              <div className="overflow-x-auto">
              <table className="w-full text-left text-xs border border-slate-200 rounded-lg overflow-hidden">
                <thead className="bg-slate-50 text-slate-500 border-b border-slate-200">
                  <tr>
                    <th className="p-2.5">Part</th>
                    <th className="p-2.5">Location</th>
                    <th className="p-2.5">Qty</th>
                    <th className="p-2.5">Unit Cost</th>
                    <th className="p-2.5 text-right">Total</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {selectedJobParts.map((m) => {
                    const partObj = parts.find((p) => p.id === m.part);
                    const locObj = stockLocations.find((l) => l.id === m.stock_location);
                    const qty = parseFloat(m.quantity || '0');
                    const unitCost = parseFloat(m.unit_cost || '0');
                    const total = parseFloat(m.total_cost || String(qty * unitCost));
                    return (
                      <tr key={m.id}>
                        <td className="p-2.5 font-medium text-slate-800">
                          {partObj ? `${partObj.name} (${partObj.part_no})` : m.part}
                        </td>
                        <td className="p-2.5 text-slate-600">{locObj?.name || '—'}</td>
                        <td className="p-2.5 text-slate-600">
                          {qty.toLocaleString()} {partObj?.unit_of_measure || ''}
                        </td>
                        <td className="p-2.5 text-slate-600">{formatCurrency(unitCost)}</td>
                        <td className="p-2.5 text-right font-medium text-slate-900">
                          {formatCurrency(total)}
                        </td>
                      </tr>
                    );
                  })}
                  {selectedJobParts.length === 0 && (
                    <tr>
                      <td colSpan={5} className="p-3 text-center text-slate-400 italic">
                        No parts issued to this job card yet.
                      </td>
                    </tr>
                  )}
                </tbody>
              </table>
              </div>
            </div>

            {/* External Services Table */}
            <div>
              <div className="mb-2 flex items-center justify-between">
                <h4 className="text-xs font-bold uppercase tracking-wider text-slate-700">
                  External Vendor Services ({selectedJob.external_services?.length || 0})
                </h4>
                {can('maintenance:write') && selectedJob.status === 'in_progress' && (
                  <Button
                    variant="ghost"
                    size="xs"
                    icon={Plus}
                    onClick={() => setShowExtModal(true)}
                  >
                    Add External Service
                  </Button>
                )}
              </div>
              <div className="overflow-x-auto">
              <table className="w-full text-left text-xs border border-slate-200 rounded-lg overflow-hidden">
                <thead className="bg-slate-50 text-slate-500 border-b border-slate-200">
                  <tr>
                    <th className="p-2.5">Vendor</th>
                    <th className="p-2.5">Description</th>
                    <th className="p-2.5">Invoice Ref</th>
                    <th className="p-2.5 text-right">Amount</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {(selectedJob.external_services || []).map((ext) => {
                    const ven = vendors.find((v) => v.id === ext.vendor);
                    return (
                      <tr key={ext.id}>
                        <td className="p-2.5 font-medium text-slate-800">{ven?.name || ext.vendor}</td>
                        <td className="p-2.5 text-slate-600">{ext.description}</td>
                        <td className="p-2.5 font-mono text-slate-500">{ext.vendor_invoice_ref || '—'}</td>
                        <td className="p-2.5 text-right font-medium text-slate-900">
                          {formatCurrency(parseFloat(ext.amount || '0'))}
                        </td>
                      </tr>
                    );
                  })}
                  {(!selectedJob.external_services || selectedJob.external_services.length === 0) && (
                    <tr>
                      <td colSpan={4} className="p-3 text-center text-slate-400 italic">
                        No external vendor services logged.
                      </td>
                    </tr>
                  )}
                </tbody>
              </table>
              </div>
            </div>
          </div>
        </Modal>
      )}

      {/* Add Labour Modal */}
      <Modal
        open={showLabourModal}
        onClose={() => setShowLabourModal(false)}
        title="Add Labour Line"
        subtitle="Log technician hours and hourly rate."
        footer={
          <div className="flex justify-end gap-2">
            <Button variant="secondary" onClick={() => setShowLabourModal(false)}>
              Cancel
            </Button>
            <Button variant="primary" onClick={handleAddLabour} loading={actionLoading}>
              Save Labour
            </Button>
          </div>
        }
      >
        <form onSubmit={handleAddLabour} className="space-y-4">
          <Field label="Work Performed / Labour Task" required>
            <Input
              value={labourDesc}
              onChange={(e) => setLabourDesc(e.target.value)}
              placeholder="e.g. Brake pad inspection and rotor replacement"
              required
            />
          </Field>
          <div className="grid grid-cols-2 gap-4">
            <Field label="Hours" required>
              <Input
                type="number"
                step="0.25"
                min="0.01"
                value={labourHours}
                onChange={(e) => setLabourHours(e.target.value)}
                placeholder="2.5"
                required
              />
            </Field>
            <Field label={`Hourly Rate (${currencyCode})`}>
              <Input
                type="number"
                step="0.01"
                min="0"
                value={labourRate}
                onChange={(e) => setLabourRate(e.target.value)}
                placeholder="120.00"
              />
            </Field>
          </div>
          <div className="rounded-lg bg-slate-50 p-3 border border-slate-200 text-xs flex justify-between items-center">
            <span className="text-slate-600 font-medium">Live Labour Total:</span>
            <span className="text-sm font-bold text-brand-900">
              {formatCurrency((parseFloat(labourHours) || 0) * (parseFloat(labourRate) || 0))}
            </span>
          </div>
        </form>
      </Modal>

      {/* Issue Part Modal */}
      <Modal
        open={showIssuePartModal}
        onClose={() => {
          setShowIssuePartModal(false);
          setIssueError(null);
        }}
        title="Issue Part to Job Card"
        subtitle="Deduct inventory part from stock location and charge to this maintenance job."
        footer={
          <div className="flex justify-end gap-2">
            <Button
              variant="secondary"
              onClick={() => {
                setShowIssuePartModal(false);
                setIssueError(null);
              }}
            >
              Cancel
            </Button>
            <Button variant="primary" onClick={handleIssuePart} loading={issueLoading}>
              Issue Part
            </Button>
          </div>
        }
      >
        <form onSubmit={handleIssuePart} className="space-y-4">
          {issueError && (
            <div className="rounded-lg bg-rose-50 border border-rose-200 p-3 text-xs text-rose-800 flex items-start gap-2">
              <AlertCircle className="h-4 w-4 shrink-0 text-rose-600 mt-0.5" />
              <div className="flex-1">
                <p className="font-semibold text-rose-900">Stock Issue Error</p>
                <p className="mt-0.5 text-rose-700">{issueError}</p>
              </div>
            </div>
          )}

          <Field label="Part" required>
            <Select
              value={issuePartId}
              onChange={(e) => {
                setIssuePartId(e.target.value);
                setIssueError(null);
              }}
              options={[
                { label: 'Select Part', value: '' },
                ...parts.map((p) => ({
                  label: `${p.name} (${p.part_no})${p.unit_of_measure ? ` • ${p.unit_of_measure}` : ''}`,
                  value: p.id,
                })),
              ]}
              required
            />
          </Field>

          <Field label="Stock Location" required>
            <Select
              value={issueLocationId}
              onChange={(e) => {
                setIssueLocationId(e.target.value);
                setIssueError(null);
              }}
              options={[
                { label: 'Select Stock Location', value: '' },
                ...stockLocations.map((loc) => ({
                  label: loc.name,
                  value: loc.id,
                })),
              ]}
              required
            />
          </Field>

          {issuePartId && issueLocationId && (() => {
            const currentBal = stockBalances.find(
              (b) => b.part === issuePartId && b.stock_location === issueLocationId
            );
            const partObj = parts.find((p) => p.id === issuePartId);
            const availQty = currentBal ? parseFloat(currentBal.quantity_on_hand) : 0;
            const avgCost = currentBal ? parseFloat(currentBal.average_unit_cost) : 0;
            const enteredQty = parseFloat(issueQty) || 0;
            const isInsufficient = enteredQty > availQty;

            return (
              <div className="rounded-lg bg-slate-50 p-3 border border-slate-200 text-xs space-y-1.5">
                <div className="flex justify-between items-center">
                  <span className="text-slate-500 font-medium">Available Quantity:</span>
                  <span
                    className={`font-semibold ${
                      availQty > 0 ? 'text-emerald-700' : 'text-rose-600'
                    }`}
                  >
                    {availQty.toLocaleString()} {partObj?.unit_of_measure || 'units'}
                  </span>
                </div>
                <div className="flex justify-between items-center">
                  <span className="text-slate-500 font-medium">Average Unit Cost:</span>
                  <span className="font-semibold text-slate-800">
                    {formatCurrency(avgCost)}
                  </span>
                </div>
                {enteredQty > 0 && (
                  <div className="flex justify-between items-center border-t border-slate-200 pt-1.5 font-medium">
                    <span className="text-slate-700">Estimated Total:</span>
                    <span className="text-sm font-bold text-brand-900">
                      {formatCurrency(enteredQty * avgCost)}
                    </span>
                  </div>
                )}
                {isInsufficient && (
                  <p className="text-rose-600 font-medium text-[11px] pt-1">
                    Warning: Requested quantity ({enteredQty}) exceeds available stock ({availQty}). The backend will reject this issue.
                  </p>
                )}
              </div>
            );
          })()}

          <Field label="Quantity to Issue" required>
            <Input
              type="number"
              step="0.001"
              min="0.001"
              value={issueQty}
              onChange={(e) => {
                setIssueQty(e.target.value);
                setIssueError(null);
              }}
              placeholder="e.g. 1"
              required
            />
          </Field>
        </form>
      </Modal>

      {/* Add External Service Modal */}
      <Modal
        open={showExtModal}
        onClose={() => setShowExtModal(false)}
        title="Add External Service"
        subtitle="Log subcontracted repair or third-party service."
        footer={
          <div className="flex justify-end gap-2">
            <Button variant="secondary" onClick={() => setShowExtModal(false)}>
              Cancel
            </Button>
            <Button variant="primary" onClick={handleAddExtService} loading={actionLoading}>
              Save Service
            </Button>
          </div>
        }
      >
        <form onSubmit={handleAddExtService} className="space-y-4">
          <Field label="Subcontracted Vendor" required>
            <Select
              value={extVendorId}
              onChange={(e) => setExtVendorId(e.target.value)}
              options={[
                { label: 'Select Vendor', value: '' },
                ...vendors.map((v) => ({ label: `${v.vendor_code} - ${v.name}`, value: v.id })),
              ]}
              required
            />
          </Field>
          <Field label="Service Description" required>
            <Input
              value={extDesc}
              onChange={(e) => setExtDesc(e.target.value)}
              placeholder="e.g. Windshield replacement, ECM diagnostics"
              required
            />
          </Field>
          <div className="grid grid-cols-2 gap-4">
            <Field label={`Amount (${currencyCode})`} required>
              <Input
                type="number"
                step="0.01"
                value={extAmount}
                onChange={(e) => setExtAmount(e.target.value)}
                placeholder="450.00"
                required
              />
            </Field>
            <Field label="Vendor Invoice Reference">
              <Input
                value={extInvoiceRef}
                onChange={(e) => setExtInvoiceRef(e.target.value)}
                placeholder="INV-2026-9901"
              />
            </Field>
          </div>
        </form>
      </Modal>

      {/* Complete Job Modal */}
      <Modal
        open={showCompleteModal}
        onClose={() => setShowCompleteModal(false)}
        title="Complete Maintenance Job"
        subtitle="Sign off on repair work performed and close the job card."
        footer={
          <div className="flex justify-end gap-2">
            <Button variant="secondary" onClick={() => setShowCompleteModal(false)}>
              Cancel
            </Button>
            <Button variant="primary" onClick={handleCompleteJob} loading={actionLoading}>
              Complete & Sign Off
            </Button>
          </div>
        }
      >
        <form onSubmit={handleCompleteJob} className="space-y-4">
          <Field label="Work Performed Summary" required>
            <Textarea
              value={completeWorkPerformed}
              onChange={(e) => setCompleteWorkPerformed(e.target.value)}
              placeholder="Detail all repairs completed, parts replaced, and test drive results..."
              rows={3}
              required
            />
          </Field>
          <div className="grid grid-cols-2 gap-4">
            <Field label="Completion Odometer (KM)">
              <Input
                type="number"
                value={completeOdo}
                onChange={(e) => setCompleteOdo(e.target.value)}
                placeholder="e.g. 142500"
              />
            </Field>
            <Field label="Warranty Valid Until">
              <Input
                type="date"
                value={completeWarranty}
                onChange={(e) => setCompleteWarranty(e.target.value)}
              />
            </Field>
          </div>
        </form>
      </Modal>

      {/* Service Category Modal */}
      <Modal
        open={showCatModal}
        onClose={() => setShowCatModal(false)}
        title={editCat ? 'Edit Service Category' : 'New Service Category'}
        subtitle="Service categories classify maintenance job types."
        footer={
          <div className="flex justify-end gap-2">
            <Button variant="secondary" onClick={() => setShowCatModal(false)}>
              Cancel
            </Button>
            <Button variant="primary" onClick={handleSaveCat} loading={savingCat}>
              {editCat ? 'Save Changes' : 'Create Category'}
            </Button>
          </div>
        }
      >
        <form onSubmit={handleSaveCat} className="space-y-4">
          <Field label="Category Code" required>
            <Input
              value={catCode}
              onChange={(e) => setCatCode(e.target.value)}
              placeholder="e.g. SC-PREV"
              required
            />
          </Field>
          <Field label="Category Name" required>
            <Input
              value={catName}
              onChange={(e) => setCatName(e.target.value)}
              placeholder="e.g. Preventive"
              required
            />
          </Field>
        </form>
      </Modal>
    </div>
  );
}
