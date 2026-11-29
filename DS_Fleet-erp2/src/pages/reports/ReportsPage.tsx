import { useEffect, useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  FileBarChart,
  Printer,
  Download,
  Filter,
  Play,
  Route,
  Fuel,
  Wrench,
  Receipt,
  UserCheck,
} from 'lucide-react';
import { PageHeader } from '@/components/layout/PageHeader';
import { Card } from '@/components/ui/Card';
import { Button } from '@/components/ui/Button';
import { Input, Select } from '@/components/ui/Field';
import { KpiCard } from '@/components/ui/KpiCard';
import { StatusBadge } from '@/components/ui/Badge';
import { DataTable, type Column } from '@/components/ui/DataTable';
import { opsApi, type Trip } from '@/lib/opsApi';
import { costsApi, type FuelTransaction, type DriverAdvance, type Incentive } from '@/lib/costsApi';
import { maintenanceApi, type MaintenanceJob } from '@/lib/maintenanceApi';
import { billingApi, type Invoice } from '@/lib/billingApi';
import { masterdataApi, extractResults, type Vehicle } from '@/lib/masterdataApi';
import { useBranches } from '@/lib/useBranches';
import { formatCurrency, formatDate, formatNumber, getCompanyToday } from '@/lib/utils';
import { downloadCSV } from '@/lib/csvExport';
import { getAppSettings } from '@/lib/settings';

type ReportCategoryKey = 'trips' | 'fuel' | 'maintenance' | 'billing' | 'driver_perf';

interface CombinedDriverItem {
  id: string;
  type: 'Incentive' | 'Advance';
  driver: string;
  driver_name?: string;
  amount: number | string;
  status: string;
  date: string;
  reference?: string;
}

export function ReportsPage() {
  const { branches } = useBranches();
  const { currencyCode } = getAppSettings();

  // Active Report Category
  const [activeReport, setActiveReport] = useState<ReportCategoryKey>('trips');

  // Filter Parameters
  const [dateFrom, setDateFrom] = useState('');
  const [dateTo, setDateTo] = useState('');
  const [selectedBranch, setSelectedBranch] = useState('');
  const [selectedVehicle, setSelectedVehicle] = useState('');

  // Master Data Options
  const [vehicles, setVehicles] = useState<Vehicle[]>([]);

  // Report Results State
  const [loading, setLoading] = useState(false);
  const [tripsData, setTripsData] = useState<Trip[]>([]);
  const [fuelData, setFuelData] = useState<FuelTransaction[]>([]);
  const [maintenanceData, setMaintenanceData] = useState<MaintenanceJob[]>([]);
  const [invoicesData, setInvoicesData] = useState<Invoice[]>([]);
  const [driverData, setDriverData] = useState<CombinedDriverItem[]>([]);

  // Load vehicles for filter dropdown
  useEffect(() => {
    masterdataApi.vehicles
      .list({ page_size: 100 })
      .then((res) => setVehicles(extractResults(res)))
      .catch(() => {});
  }, []);

  // Run Report Runner
  async function runReport() {
    setLoading(true);
    try {
      if (activeReport === 'trips') {
        const res = await opsApi.trips.list({ page_size: 100 });
        let list = res.results || [];
        if (selectedVehicle) list = list.filter((t) => t.vehicle === selectedVehicle);
        if (dateFrom) list = list.filter((t) => (t.start_at ? t.start_at >= dateFrom : true));
        if (dateTo) list = list.filter((t) => (t.end_at ? t.end_at <= dateTo : true));
        setTripsData(list);
      } else if (activeReport === 'fuel') {
        const res = await costsApi.fuel.list({
          page_size: 100,
          vehicle: selectedVehicle || undefined,
        });
        let list = Array.isArray(res) ? res : res.results || [];
        if (dateFrom) list = list.filter((f) => (f.transacted_at ? f.transacted_at >= dateFrom : true));
        if (dateTo) list = list.filter((f) => (f.transacted_at ? f.transacted_at <= dateTo : true));
        setFuelData(list);
      } else if (activeReport === 'maintenance') {
        const res = await maintenanceApi.jobs.list({
          page_size: 100,
          vehicle: selectedVehicle || undefined,
        });
        setMaintenanceData(res.results || []);
      } else if (activeReport === 'billing') {
        const res = await billingApi.invoices.list({
          page_size: 100,
          branch: selectedBranch || undefined,
          period_from: dateFrom || undefined,
          period_to: dateTo || undefined,
        });
        const list = Array.isArray(res) ? res : res.results || [];
        setInvoicesData(list);
      } else if (activeReport === 'driver_perf') {
        const [incRes, advRes] = await Promise.all([
          costsApi.incentives.list({ page_size: 100 }),
          costsApi.driverAdvances.list({ page_size: 100 }),
        ]);

        const incList: Incentive[] = Array.isArray(incRes) ? incRes : incRes.results || [];
        const advList: DriverAdvance[] = Array.isArray(advRes) ? advRes : advRes.results || [];

        const combined: CombinedDriverItem[] = [
          ...incList.map((inc) => ({
            id: inc.id,
            type: 'Incentive' as const,
            driver: inc.driver,
            driver_name: inc.driver.slice(0, 8),
            amount: inc.amount,
            status: inc.status,
            date: inc.incentive_date || inc.created_at || '',
            reference: inc.incentive_type || 'Driver Incentive',
          })),
          ...advList.map((adv) => ({
            id: adv.id,
            type: 'Advance' as const,
            driver: adv.driver,
            driver_name: adv.driver.slice(0, 8),
            amount: adv.amount,
            status: adv.status,
            date: adv.issued_at || adv.created_at || '',
            reference: adv.trip ? `Trip advance` : 'Cash advance',
          })),
        ];

        setDriverData(combined);
      }
    } catch (err) {
      console.error('Error generating report:', err);
    } finally {
      setLoading(false);
    }
  }

  // Auto-run on report type switch
  useEffect(() => {
    runReport();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [activeReport]);

  // CSV Export
  function handleExportCSV() {
    const today = getCompanyToday();
    if (activeReport === 'trips') {
      const headers = ['Trip #', 'Job #', 'Vehicle', 'Driver', 'Status', 'Start Date', 'End Date', 'Distance (Km)'];
      const rows = tripsData.map((t) => [
        t.trip_no || t.id,
        t.job_no || '',
        t.vehicle_unit_no || t.vehicle || '',
        t.driver_name || t.driver || '',
        t.status,
        t.start_at ? formatDate(t.start_at, 'short') : '',
        t.end_at ? formatDate(t.end_at, 'short') : '',
        t.distance_km ?? '',
      ]);
      downloadCSV(`trips_report_${today}`, headers, rows);
    } else if (activeReport === 'fuel') {
      const headers = ['Fuel No', 'Transacted At', 'Vehicle', 'Driver', 'Litres', `Total Cost (${currencyCode})`, 'Status'];
      const rows = fuelData.map((f) => [
        f.fuel_no,
        f.transacted_at ? formatDate(f.transacted_at, 'short') : '',
        f.vehicle,
        f.driver || '',
        f.litres,
        f.total_cost,
        f.status,
      ]);
      downloadCSV(`fuel_report_${today}`, headers, rows);
    } else if (activeReport === 'maintenance') {
      const headers = ['Job Card #', 'Vehicle', 'Workshop', 'Type', 'Problem', 'Status', 'Start Date'];
      const rows = maintenanceData.map((m) => [
        m.job_card_no,
        m.vehicle,
        m.workshop,
        m.maintenance_type,
        m.problem,
        m.status,
        m.start_at ? formatDate(m.start_at, 'short') : '',
      ]);
      downloadCSV(`maintenance_report_${today}`, headers, rows);
    } else if (activeReport === 'billing') {
      const headers = ['Invoice #', 'Customer', 'Date', 'Billing Basis', 'Subtotal', 'Tax Amount', `Total (${currencyCode})`, 'Status'];
      const rows = invoicesData.map((inv) => [
        inv.invoice_no,
        inv.customer,
        inv.invoice_date ? formatDate(inv.invoice_date, 'short') : '',
        inv.billing_basis,
        inv.subtotal,
        inv.tax_amount,
        inv.total_amount,
        inv.status,
      ]);
      downloadCSV(`invoices_report_${today}`, headers, rows);
    } else if (activeReport === 'driver_perf') {
      const headers = ['Driver', 'Record Type', `Amount (${currencyCode})`, 'Status', 'Date', 'Reference'];
      const rows = driverData.map((d) => [
        d.driver_name || d.driver,
        d.type,
        Number(d.amount).toFixed(2),
        d.status,
        d.date ? formatDate(d.date, 'short') : '',
        d.reference || '',
      ]);
      downloadCSV(`driver_performance_${today}`, headers, rows);
    }
  }

  // Summary Metrics
  const summary = useMemo(() => {
    if (activeReport === 'trips') {
      const count = tripsData.length;
      const completed = tripsData.filter(
        (t) =>
          t.status === 'delivered' ||
          t.status === 'return_closed' ||
          t.status === 'verified' ||
          t.status === 'financially_closed'
      ).length;
      const totalKm = tripsData.reduce((s, t) => s + Number(t.distance_km ?? 0), 0);
      return [
        { label: 'Total Trips', value: count, format: (n: number) => String(n) },
        { label: 'Completed Trips', value: completed, format: (n: number) => String(n) },
        { label: 'Completion Rate', value: count ? (completed / count) * 100 : 0, format: (n: number) => `${n.toFixed(0)}%` },
        { label: 'Total Distance', value: totalKm, format: (n: number) => `${formatNumber(n)} km` },
      ];
    } else if (activeReport === 'fuel') {
      const count = fuelData.length;
      const totalAmount = fuelData.reduce((s, f) => s + Number(f.total_cost ?? 0), 0);
      const totalLitres = fuelData.reduce((s, f) => s + Number(f.litres ?? 0), 0);
      const avgCostPerLitre = totalLitres > 0 ? totalAmount / totalLitres : 0;
      return [
        { label: 'Transactions', value: count, format: (n: number) => String(n) },
        { label: 'Total Fuel Spend', value: totalAmount, format: (n: number) => formatCurrency(n, { compact: true }) },
        { label: 'Total Fuel Volume', value: totalLitres, format: (n: number) => `${formatNumber(n)} L` },
        { label: 'Avg Cost / Litre', value: avgCostPerLitre, format: (n: number) => formatCurrency(n) },
      ];
    } else if (activeReport === 'maintenance') {
      const count = maintenanceData.length;
      const completed = maintenanceData.filter((m) => m.status === 'completed').length;
      const inProgress = maintenanceData.filter((m) => m.status === 'in_progress').length;
      return [
        { label: 'Work Orders', value: count, format: (n: number) => String(n) },
        { label: 'Completed Jobs', value: completed, format: (n: number) => String(n) },
        { label: 'Active in Workshop', value: inProgress, format: (n: number) => String(n) },
        { label: 'Completion Rate', value: count ? (completed / count) * 100 : 0, format: (n: number) => `${n.toFixed(0)}%` },
      ];
    } else if (activeReport === 'billing') {
      const count = invoicesData.length;
      const totalBilled = invoicesData.reduce((s, i) => s + Number(i.total_amount ?? 0), 0);
      const posted = invoicesData.filter((i) => i.status === 'posted').length;
      const totalTax = invoicesData.reduce((s, i) => s + Number(i.tax_amount ?? 0), 0);
      return [
        { label: 'Invoices Issued', value: count, format: (n: number) => String(n) },
        { label: 'Total Revenue', value: totalBilled, format: (n: number) => formatCurrency(n, { compact: true }) },
        { label: 'Posted Invoices', value: posted, format: (n: number) => String(n) },
        { label: 'Total Sales Tax', value: totalTax, format: (n: number) => formatCurrency(n, { compact: true }) },

      ];
    } else {
      const count = driverData.length;
      const incentives = driverData.filter((d) => d.type === 'Incentive');
      const advances = driverData.filter((d) => d.type === 'Advance');
      const totalInc = incentives.reduce((s, d) => s + Number(d.amount ?? 0), 0);
      const totalAdv = advances.reduce((s, d) => s + Number(d.amount ?? 0), 0);
      return [
        { label: 'Total Records', value: count, format: (n: number) => String(n) },
        { label: 'Total Incentives', value: totalInc, format: (n: number) => formatCurrency(n, { compact: true }) },
        { label: 'Total Advances', value: totalAdv, format: (n: number) => formatCurrency(n, { compact: true }) },
        { label: 'Net Disbursed', value: totalInc + totalAdv, format: (n: number) => formatCurrency(n, { compact: true }) },
      ];
    }
  }, [activeReport, tripsData, fuelData, maintenanceData, invoicesData, driverData]);

  // Table Columns per Report Type
  const tripColumns: Column<Trip>[] = [
    {
      key: 'trip_no',
      header: 'Trip #',
      render: (t) => (
        <Link
          to={`/app/trips/${t.id}`}
          className="font-semibold text-brand-800 hover:text-brand-950 hover:underline"
        >
          {t.trip_no || t.id.slice(0, 8)}
        </Link>
      ),
    },
    { key: 'job_no', header: 'Job #', render: (t) => t.job_no || '—' },
    {
      key: 'vehicle',
      header: 'Vehicle',
      render: (t) => (
        <Link
          to={`/app/fleet/vehicles/${t.vehicle}`}
          className="font-medium text-slate-700 hover:underline"
        >
          {t.vehicle_unit_no || 'Vehicle'}
        </Link>
      ),
    },
    {
      key: 'driver',
      header: 'Driver',
      render: (t) => (
        <Link
          to={`/app/fleet/drivers/${t.driver}`}
          className="text-slate-600 hover:underline"
        >
          {t.driver_name || 'Driver'}
        </Link>
      ),
    },
    { key: 'status', header: 'Status', render: (t) => <StatusBadge status={t.status} /> },
    {
      key: 'start',
      header: 'Start Date',
      render: (t) => (t.start_at ? formatDate(t.start_at, 'short') : '—'),
    },
    {
      key: 'km',
      header: 'Distance',
      align: 'right',
      render: (t) => (t.distance_km != null ? `${formatNumber(Number(t.distance_km))} km` : '—'),
    },
  ];

  const fuelColumns: Column<FuelTransaction>[] = [
    {
      key: 'fuel_no',
      header: 'Fuel No',
      render: (f) => <span className="font-mono font-semibold text-brand-950">{f.fuel_no}</span>,
    },
    {
      key: 'date',
      header: 'Transacted At',
      render: (f) => (f.transacted_at ? formatDate(f.transacted_at, 'short') : '—'),
    },
    {
      key: 'vehicle',
      header: 'Vehicle',
      render: (f) => (
        <Link
          to={`/app/fleet/vehicles/${f.vehicle}`}
          className="font-medium text-brand-800 hover:underline"
        >
          {vehicles.find((v) => v.id === f.vehicle)?.unit_no || f.vehicle.slice(0, 8)}
        </Link>
      ),
    },
    {
      key: 'litres',
      header: 'Litres',
      align: 'right',
      render: (f) => `${formatNumber(Number(f.litres))} L`,
    },
    {
      key: 'amount',
      header: `Total Cost (${currencyCode})`,
      align: 'right',
      render: (f) => (
        <span className="font-semibold text-brand-900">
          {formatCurrency(Number(f.total_cost))}
        </span>
      ),
    },
    { key: 'status', header: 'Status', render: (f) => <StatusBadge status={f.status} /> },
  ];

  const maintColumns: Column<MaintenanceJob>[] = [
    { key: 'job_card_no', header: 'Job Card #', render: (m) => <span className="font-mono font-semibold">{m.job_card_no}</span> },
    {
      key: 'vehicle',
      header: 'Vehicle',
      render: (m) => (
        <Link
          to={`/app/fleet/vehicles/${m.vehicle}`}
          className="font-medium text-brand-800 hover:underline"
        >
          {vehicles.find((v) => v.id === m.vehicle)?.unit_no || m.vehicle.slice(0, 8)}
        </Link>
      ),
    },
    { key: 'type', header: 'Type', render: (m) => <span className="capitalize">{m.maintenance_type.replace(/_/g, ' ')}</span> },
    { key: 'problem', header: 'Problem / Scope', render: (m) => <span className="truncate max-w-xs">{m.problem}</span> },
    { key: 'status', header: 'Status', render: (m) => <StatusBadge status={m.status} /> },
    { key: 'date', header: 'Start Date', render: (m) => (m.start_at ? formatDate(m.start_at, 'short') : '—') },
  ];

  const billingColumns: Column<Invoice>[] = [
    {
      key: 'invoice_no',
      header: 'Invoice #',
      render: (i) => (
        <Link
          to={`/app/finance/invoices/${i.id}`}
          className="font-semibold text-brand-800 hover:underline"
        >
          {i.invoice_no}
        </Link>
      ),
    },
    {
      key: 'customer',
      header: 'Customer',
      render: (i) => (
        <Link
          to={`/app/customers/${i.customer}`}
          className="font-medium text-slate-800 hover:underline"
        >
          Customer
        </Link>
      ),
    },
    { key: 'date', header: 'Date', render: (i) => (i.invoice_date ? formatDate(i.invoice_date, 'short') : '—') },
    { key: 'basis', header: 'Billing Basis', render: (i) => <span className="capitalize">{i.billing_basis}</span> },
    {
      key: 'subtotal',
      header: 'Subtotal',
      align: 'right',
      render: (i) => formatCurrency(Number(i.subtotal)),
    },
    {
      key: 'tax',
      header: 'Sales Tax',
      align: 'right',
      render: (i) => formatCurrency(Number(i.tax_amount)),
    },
    {
      key: 'total',
      header: `Total (${currencyCode})`,
      align: 'right',
      render: (i) => (
        <span className="font-bold text-brand-950">
          {formatCurrency(Number(i.total_amount))}
        </span>
      ),
    },
    { key: 'status', header: 'Status', render: (i) => <StatusBadge status={i.status} /> },
  ];

  const driverColumns: Column<CombinedDriverItem>[] = [
    {
      key: 'driver',
      header: 'Driver',
      render: (d) => (
        <Link
          to={`/app/fleet/drivers/${d.driver}`}
          className="font-semibold text-brand-800 hover:underline"
        >
          {d.driver_name || d.driver.slice(0, 8)}
        </Link>
      ),
    },
    {
      key: 'type',
      header: 'Record Type',
      render: (d) => (
        <span
          className={`inline-flex rounded-md px-2 py-0.5 text-xs font-semibold ${
            d.type === 'Incentive' ? 'bg-emerald-50 text-emerald-700' : 'bg-sky-50 text-sky-700'
          }`}
        >
          {d.type}
        </span>
      ),
    },
    {
      key: 'amount',
      header: `Amount (${currencyCode})`,
      align: 'right',
      render: (d) => (
        <span className="font-mono font-bold text-brand-900">
          {formatCurrency(Number(d.amount))}
        </span>
      ),
    },
    { key: 'status', header: 'Status', render: (d) => <StatusBadge status={d.status} /> },
    { key: 'date', header: 'Effective Date', render: (d) => (d.date ? formatDate(d.date, 'short') : '—') },
    { key: 'ref', header: 'Reference Note', render: (d) => <span className="text-xs text-slate-500">{d.reference}</span> },
  ];

  return (
    <div className="space-y-6">
      <PageHeader
        title="Reports & Compliance"
        description="Comprehensive audit-grade operational, fleet maintenance, fuel consumption, billing, and driver compensation reports."
        breadcrumbs={[{ label: 'Analytics' }, { label: 'Reports' }]}
        actions={
          <div className="flex items-center gap-3">
            <Button
              variant="secondary"
              icon={Download}
              onClick={handleExportCSV}
              title="Download CSV"
            >
              Export CSV
            </Button>
            <Button
              variant="secondary"
              icon={Printer}
              onClick={() => window.print()}
              title="Print Report"
            >
              Print
            </Button>
          </div>
        }
      />

      {/* Report Categories Bar */}
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-5">
        {[
          { id: 'trips' as const, label: 'Trips & Dispatch', icon: Route },
          { id: 'fuel' as const, label: 'Fuel & Oil Log', icon: Fuel },
          { id: 'maintenance' as const, label: 'Maintenance Orders', icon: Wrench },
          { id: 'billing' as const, label: 'Revenue & Invoices', icon: Receipt },
          { id: 'driver_perf' as const, label: 'Driver Advances & Pay', icon: UserCheck },
        ].map((item) => {
          const Icon = item.icon;
          const isActive = activeReport === item.id;
          return (
            <button
              key={item.id}
              onClick={() => setActiveReport(item.id)}
              className={`flex flex-col items-center gap-2 rounded-xl border p-4 text-center transition-all ${
                isActive
                  ? 'border-brand-600 bg-brand-50/50 text-brand-950 shadow-xs'
                  : 'border-slate-200 bg-white text-slate-600 hover:border-brand-300 hover:bg-slate-50'
              }`}
            >
              <span
                className={`flex h-10 w-10 items-center justify-center rounded-lg transition-colors ${
                  isActive ? 'bg-brand-600 text-white' : 'bg-slate-100 text-slate-500'
                }`}
              >
                <Icon size={18} />
              </span>
              <span className="text-xs font-semibold">{item.label}</span>
            </button>
          );
        })}
      </div>

      {/* Filter Parameters */}
      <Card className="p-5">
        <div className="flex items-center gap-2 border-b border-slate-100 pb-3">
          <Filter size={15} className="text-slate-400" />
          <h3 className="font-display text-xs font-bold text-slate-600 uppercase tracking-wider">
            Report Query Parameters
          </h3>
        </div>

        <div className="mt-4 grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-5 items-end">
          <div>
            <label className="text-xs font-medium text-slate-600">Date From</label>
            <Input
              type="date"
              value={dateFrom}
              onChange={(e) => setDateFrom(e.target.value)}
              className="mt-1"
            />
          </div>

          <div>
            <label className="text-xs font-medium text-slate-600">Date To</label>
            <Input
              type="date"
              value={dateTo}
              onChange={(e) => setDateTo(e.target.value)}
              className="mt-1"
            />
          </div>

          <div>
            <label className="text-xs font-medium text-slate-600">Branch</label>
            <Select
              value={selectedBranch}
              onChange={(e) => setSelectedBranch(e.target.value)}
              options={branches.map((b) => ({ label: b.name, value: b.id }))}
              placeholder="All Branches"
              className="mt-1"
            />
          </div>

          <div>
            <label className="text-xs font-medium text-slate-600">Vehicle Filter</label>
            <Select
              value={selectedVehicle}
              onChange={(e) => setSelectedVehicle(e.target.value)}
              options={vehicles.map((v) => ({
                label: `${v.unit_no} (${v.registration_no})`,
                value: v.id,
              }))}
              placeholder="All Fleet"
              className="mt-1"
            />
          </div>

          <Button
            variant="primary"
            icon={Play}
            onClick={runReport}
            loading={loading}
            className="w-full"
          >
            Run Report
          </Button>
        </div>
      </Card>

      {/* Dynamic Summary Cards */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        {summary.map((kpi, idx) => (
          <KpiCard
            key={kpi.label}
            index={idx}
            label={kpi.label}
            value={kpi.value}
            format={kpi.format}
            icon={FileBarChart}
            accent={idx === 0 ? 'brand' : idx === 1 ? 'emerald' : idx === 2 ? 'teal' : 'sky'}
          />
        ))}
      </div>

      {/* Main Report Table */}
      <Card>
        <div className="border-b border-slate-100 p-4">
          <h3 className="font-display text-[15px] font-semibold text-brand-950 capitalize">
            {activeReport.replace(/_/g, ' ')} Statement
          </h3>
          <p className="text-xs text-slate-500">
            Real records sourced from live operations and finance ledgers
          </p>
        </div>

        {activeReport === 'trips' && (
          <DataTable
            columns={tripColumns}
            data={tripsData}
            keyField={(t) => t.id}
            loading={loading}
            pageSize={15}
            emptyTitle="No trips matching criteria"
          />
        )}

        {activeReport === 'fuel' && (
          <DataTable
            columns={fuelColumns}
            data={fuelData}
            keyField={(f) => f.id}
            loading={loading}
            pageSize={15}
            emptyTitle="No fuel transactions recorded"
          />
        )}

        {activeReport === 'maintenance' && (
          <DataTable
            columns={maintColumns}
            data={maintenanceData}
            keyField={(m) => m.id}
            loading={loading}
            pageSize={15}
            emptyTitle="No maintenance work orders found"
          />
        )}

        {activeReport === 'billing' && (
          <DataTable
            columns={billingColumns}
            data={invoicesData}
            keyField={(i) => i.id}
            loading={loading}
            pageSize={15}
            emptyTitle="No billing invoices found"
          />
        )}

        {activeReport === 'driver_perf' && (
          <DataTable
            columns={driverColumns}
            data={driverData}
            keyField={(d) => `${d.type}-${d.id}`}
            loading={loading}
            pageSize={15}
            emptyTitle="No driver advances or incentives recorded"
          />
        )}
      </Card>
    </div>
  );
}
