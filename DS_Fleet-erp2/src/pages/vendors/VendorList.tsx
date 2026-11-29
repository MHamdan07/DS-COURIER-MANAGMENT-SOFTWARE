import { useEffect, useMemo, useState } from 'react';
import { Plus, Store, ChevronLeft, ChevronRight, Edit2 } from 'lucide-react';
import { PageHeader } from '@/components/layout/PageHeader';
import { Toolbar } from '@/components/ui/Toolbar';
import { SearchInput } from '@/components/ui/SearchInput';
import { Select, Field, Input } from '@/components/ui/Field';
import { Button } from '@/components/ui/Button';
import { Card } from '@/components/ui/Card';
import { StatusBadge, Badge } from '@/components/ui/Badge';
import { DataTable, type Column } from '@/components/ui/DataTable';
import { Modal } from '@/components/ui/Modal';
import { useToast } from '@/components/ui/Toast';
import { useAuth } from '@/lib/auth';
import {
  masterdataApi,
  extractResults,
  extractCount,
  type Vendor,
} from '@/lib/masterdataApi';
import { extractFieldErrors } from '@/lib/errorUtils';

const VENDOR_TYPES = [
  { label: 'Workshop / Maintenance', value: 'workshop' },
  { label: 'Fuel Station / Provider', value: 'fuel' },
  { label: 'Parts Supplier', value: 'parts' },
  { label: 'Rental / Lease Partner', value: 'rental' },
  { label: 'Other', value: 'other' },
];

export function VendorList() {
  const { can, user } = useAuth();
  const toast = useToast();

  const [vendors, setVendors] = useState<Vendor[]>([]);
  const [totalCount, setTotalCount] = useState(0);
  const [loading, setLoading] = useState(true);
  const [page, setPage] = useState(1);
  const pageSize = 15;
  const [search, setSearch] = useState('');
  const [vendorType, setVendorType] = useState('');
  const [status, setStatus] = useState('');

  // Modal
  const [showModal, setShowModal] = useState(false);
  const [editingVendor, setEditingVendor] = useState<Vendor | null>(null);
  const [name, setName] = useState('');
  const [vendorCode, setVendorCode] = useState('');
  const [typeChoice, setTypeChoice] = useState('fuel');
  const [phone, setPhone] = useState('');
  const [oracleRef, setOracleRef] = useState('');
  const [statusChoice, setStatusChoice] = useState('active');
  const [submitting, setSubmitting] = useState(false);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [vendorSnapshot, setVendorSnapshot] = useState('');

  const companyId = user?.companies[0]?.id || '';

  function load(_signal?: AbortSignal) {
    setLoading(true);
    masterdataApi.vendors
      .list({
        page,
        page_size: pageSize,
        search: search || undefined,
        vendor_type: vendorType || undefined,
        status: status || undefined,
      })
      .then((res) => {
        setVendors(extractResults(res));
        setTotalCount(extractCount(res));
      })
      .catch(() => {})
      .finally(() => setLoading(false));
  }

  useEffect(() => {
    const ctrl = new AbortController();
    load(ctrl.signal);
    return () => ctrl.abort();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [page, search, vendorType, status]);

  const summary = useMemo(() => {
    return {
      total: totalCount,
      active: vendors.filter((v) => v.status === 'active').length,
      maintenance: vendors.filter((v) => v.vendor_type === 'workshop' || v.vendor_type === 'parts').length,
    };
  }, [vendors, totalCount]);

  const totalPages = Math.max(1, Math.ceil(totalCount / pageSize));

  const openNewVendor = () => {
    setEditingVendor(null);
    const initCode = `VND-${Math.floor(1000 + Math.random() * 9000)}`;
    setName('');
    setVendorCode(initCode);
    setTypeChoice('fuel');
    setPhone('');
    setOracleRef('');
    setStatusChoice('active');
    setErrors({});
    setVendorSnapshot(
      JSON.stringify({
        name: '',
        code: initCode,
        type: 'fuel',
        phone: '',
        oracleRef: '',
        status: 'active',
      })
    );
    setShowModal(true);
  };

  const openEditVendor = (v: Vendor) => {
    setEditingVendor(v);
    const initType = (v.vendor_type as string) || 'fuel';
    const initPhone = v.phone || '';
    const initOracle = v.oracle_vendor_ref || '';
    const initStatus = (v.status as string) || 'active';
    setName(v.name);
    setVendorCode(v.vendor_code);
    setTypeChoice(initType);
    setPhone(initPhone);
    setOracleRef(initOracle);
    setStatusChoice(initStatus);
    setErrors({});
    setVendorSnapshot(
      JSON.stringify({
        name: v.name,
        code: v.vendor_code,
        type: initType,
        phone: initPhone,
        oracleRef: initOracle,
        status: initStatus,
      })
    );
    setShowModal(true);
  };

  const isDirty = useMemo(() => {
    if (!vendorSnapshot) return false;
    const current = JSON.stringify({
      name,
      code: vendorCode,
      type: typeChoice,
      phone,
      oracleRef,
      status: statusChoice,
    });
    return current !== vendorSnapshot;
  }, [name, vendorCode, typeChoice, phone, oracleRef, statusChoice, vendorSnapshot]);

  const handleCancel = () => {
    if (isDirty && !window.confirm('Discard changes?')) return;
    setShowModal(false);
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    const newErrors: Record<string, string> = {};
    if (!name.trim()) newErrors.name = 'Vendor name is required';
    if (!vendorCode.trim()) newErrors.vendor_code = 'Vendor code is required';

    if (Object.keys(newErrors).length > 0) {
      setErrors(newErrors);
      return;
    }

    setSubmitting(true);
    setErrors({});

    const payload = {
      company: companyId,
      name: name.trim(),
      vendor_code: vendorCode.trim(),
      vendor_type: typeChoice as any,
      phone: phone.trim() || null,
      oracle_vendor_ref: oracleRef.trim() || null,
      status: statusChoice as any,
    };

    try {
      if (editingVendor) {
        await masterdataApi.vendors.update(editingVendor.id, payload);
        toast({ type: 'success', title: 'Vendor updated' });
      } else {
        await masterdataApi.vendors.create(payload);
        toast({ type: 'success', title: 'Vendor registered' });
      }
      setShowModal(false);
      load();
    } catch (err) {
      const fieldErrors = extractFieldErrors(err);
      if (Object.keys(fieldErrors).length > 0) {
        setErrors(fieldErrors);
      } else {
        toast({ type: 'error', title: 'Action failed', description: err instanceof Error ? err.message : '' });
      }
    } finally {
      setSubmitting(false);
    }
  };

  const columns: Column<Vendor>[] = [
    {
      key: 'name',
      header: 'Vendor / Partner',
      render: (v) => (
        <div className="flex items-center gap-2.5">
          <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-amber-50 text-amber-700">
            <Store size={16} />
          </span>
          <div>
            <p className="font-semibold text-brand-950">{v.name}</p>
            <p className="text-xs font-mono text-slate-400">{v.vendor_code}</p>
          </div>
        </div>
      ),
    },
    {
      key: 'type',
      header: 'Category',
      render: (v) => (
        <Badge tone="brand" className="capitalize">
          {v.vendor_type?.replace(/_/g, ' ')}
        </Badge>
      ),
    },
    {
      key: 'phone',
      header: 'Contact Phone',
      render: (v) => <span className="text-xs text-slate-600">{v.phone || '—'}</span>,
    },
    {
      key: 'oracle',
      header: 'Oracle Ref',
      render: (v) => <span className="font-mono text-xs text-slate-500">{v.oracle_vendor_ref || '—'}</span>,
    },
    {
      key: 'status',
      header: 'Status',
      render: (v) => <StatusBadge status={v.status || 'active'} />,
    },
    {
      key: 'actions',
      header: '',
      align: 'right',
      render: (v) =>
        can('vendors:write') ? (
          <Button
            variant="ghost"
            size="xs"
            icon={Edit2}
            onClick={() => openEditVendor(v)}
          />
        ) : null,
    },
  ];

  return (
    <div>
      <PageHeader
        title="Vendors & Service Partners"
        description="External service providers including fuel stations, maintenance workshops, parts suppliers, and tyre vendors."
        breadcrumbs={[{ label: 'Master Data' }, { label: 'Vendors' }]}
        actions={
          can('vendors:write') ? (
            <Button variant="primary" size="sm" icon={Plus} onClick={openNewVendor}>
              Add Vendor
            </Button>
          ) : undefined
        }
      />

      <div className="mb-5 grid grid-cols-2 gap-4 lg:grid-cols-3">
        <Card className="px-4 py-3.5">
          <p className="text-xs font-medium text-slate-500">Total Registered Vendors</p>
          <p className="mt-1 font-display text-2xl font-bold text-brand-800">{summary.total}</p>
        </Card>
        <Card className="px-4 py-3.5">
          <p className="text-xs font-medium text-slate-500">Active Procurement Partners</p>
          <p className="mt-1 font-display text-2xl font-bold text-emerald-600">{summary.active}</p>
        </Card>
        <Card className="px-4 py-3.5">
          <p className="text-xs font-medium text-slate-500">Maintenance & Repair Vendors</p>
          <p className="mt-1 font-display text-2xl font-bold text-amber-600">{summary.maintenance}</p>
        </Card>
      </div>

      <Toolbar>
        <SearchInput
          value={search}
          onChange={(val) => {
            setSearch(val);
            setPage(1);
          }}
          placeholder="Search vendor name or code..."
          className="sm:max-w-xs"
        />
        <Select
          value={vendorType}
          onChange={(e) => {
            setVendorType(e.target.value);
            setPage(1);
          }}
          options={VENDOR_TYPES}
          placeholder="All Categories"
          className="sm:w-48"
        />
        <Select
          value={status}
          onChange={(e) => {
            setStatus(e.target.value);
            setPage(1);
          }}
          options={[
            { label: 'Active', value: 'active' },
            { label: 'Inactive', value: 'inactive' },
          ]}
          placeholder="All Statuses"
          className="sm:w-40"
        />
      </Toolbar>

      <Card>
        <DataTable
          columns={columns}
          data={vendors}
          keyField={(v) => v.id}
          loading={loading}
          emptyTitle="No vendors registered"
          emptyDescription="Register service partners for maintenance work orders, fuel logging, and spare parts procurement."
        />

        {totalCount > pageSize && (
          <div className="flex items-center justify-between border-t border-slate-100 px-4 py-3 text-xs text-slate-500">
            <div>
              Showing <span className="font-semibold">{(page - 1) * pageSize + 1}</span> to{' '}
              <span className="font-semibold">{Math.min(page * pageSize, totalCount)}</span> of{' '}
              <span className="font-semibold">{totalCount}</span> entries
            </div>
            <div className="flex items-center gap-2">
              <Button
                variant="outline"
                size="xs"
                icon={ChevronLeft}
                disabled={page <= 1}
                onClick={() => setPage((p) => Math.max(1, p - 1))}
              >
                Previous
              </Button>
              <span className="px-2">
                Page {page} of {totalPages}
              </span>
              <Button
                variant="outline"
                size="xs"
                icon={ChevronRight}
                disabled={page >= totalPages}
                onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
              >
                Next
              </Button>
            </div>
          </div>
        )}
      </Card>

      {/* Add / Edit Vendor Modal */}
      <Modal
        open={showModal}
        onClose={handleCancel}
        dirty={isDirty}
        title={editingVendor ? 'Edit Vendor' : 'New Vendor Partner'}
        subtitle="Manage supplier profile, category, and accounting ERP cross-reference."
        size="md"
      >
        <form onSubmit={handleSubmit} className="space-y-4">
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            <Field label="Vendor / Company Name" required error={errors.name}>
              <Input
                value={name}
                onChange={(e) => setName(e.target.value)}
                placeholder="e.g. ADNOC Distribution"
                error={!!errors.name}
              />
            </Field>
            <Field label="Vendor Code" required error={errors.vendor_code}>
              <Input
                value={vendorCode}
                onChange={(e) => setVendorCode(e.target.value)}
                placeholder="e.g. VND-101"
                error={!!errors.vendor_code}
              />
            </Field>
          </div>

          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            <Field label="Service Category" required error={errors.vendor_type}>
              <Select
                value={typeChoice}
                onChange={(e) => setTypeChoice(e.target.value)}
                options={VENDOR_TYPES}
              />
            </Field>

            <Field label="Status" error={errors.status}>
              <Select
                value={statusChoice}
                onChange={(e) => setStatusChoice(e.target.value)}
                options={[
                  { label: 'Active', value: 'active' },
                  { label: 'Inactive', value: 'inactive' },
                ]}
              />
            </Field>
          </div>

          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            <Field label="Contact Phone" error={errors.phone}>
              <Input
                value={phone}
                onChange={(e) => setPhone(e.target.value)}
                placeholder="+92 42 35870000"
              />
            </Field>

            <Field label="Oracle Supplier Reference" error={errors.oracle_vendor_ref}>
              <Input
                value={oracleRef}
                onChange={(e) => setOracleRef(e.target.value)}
                placeholder="e.g. ORCL-VND-882"
              />
            </Field>
          </div>

          <div className="mt-6 flex justify-end gap-2 border-t border-slate-100 pt-3">
            <Button variant="secondary" type="button" onClick={handleCancel}>
              Cancel
            </Button>
            <Button type="submit" loading={submitting}>
              {editingVendor ? 'Save Changes' : 'Register Vendor'}
            </Button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
