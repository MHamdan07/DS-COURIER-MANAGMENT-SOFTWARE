import { useEffect, useState, useMemo, useCallback } from 'react';
import { motion } from 'framer-motion';
import { Building2, Plus, Wrench, Shield, DollarSign } from 'lucide-react';
import { Link } from 'react-router-dom';
import { PageHeader } from '@/components/layout/PageHeader';
import { Button } from '@/components/ui/Button';
import { Card } from '@/components/ui/Card';
import { Badge, StatusBadge } from '@/components/ui/Badge';
import { Modal } from '@/components/ui/Modal';
import { Field, Input, Select } from '@/components/ui/Field';
import { EmptyState } from '@/components/ui/EmptyState';
import { useToast } from '@/components/ui/Toast';
import { useAuth } from '@/lib/auth';
import { formatCurrency } from '@/lib/utils';
import { getAppSettings } from '@/lib/settings';
import {
  maintenanceApi,
  type Workshop,
  type WorkshopCapability,
  type ServiceCategory,
} from '@/lib/maintenanceApi';
import { masterdataApi, type VendorLookupItem } from '@/lib/masterdataApi';
import { useBranches } from '@/lib/useBranches';

export function WorkshopsPage() {
  const { can, currentCompany, user } = useAuth();
  const { branches } = useBranches();
  const { currencyCode } = getAppSettings();
  const toast = useToast();

  const [workshops, setWorkshops] = useState<Workshop[]>([]);
  const [capabilities, setCapabilities] = useState<WorkshopCapability[]>([]);
  const [categories, setCategories] = useState<ServiceCategory[]>([]);
  const [vendors, setVendors] = useState<VendorLookupItem[]>([]);
  const [loading, setLoading] = useState(true);

  // Filter state
  const [typeFilter, setTypeFilter] = useState('');
  const [branchFilter, setBranchFilter] = useState('');

  // Modals
  const [showNew, setShowNew] = useState(false);
  const [submitting, setSubmitting] = useState(false);

  // New workshop form fields
  const [code, setCode] = useState('');
  const [name, setName] = useState('');
  const [workshopType, setWorkshopType] = useState<'in_house' | 'outsourced'>('in_house');
  const [branchId, setBranchId] = useState('');
  const [vendorId, setVendorId] = useState('');
  const [labourRate, setLabourRate] = useState('');

  // Capability modal
  const [selectedWorkshop, setSelectedWorkshop] = useState<Workshop | null>(null);
  const [selectedCategoryToAdd, setSelectedCategoryToAdd] = useState('');
  const [capabilitySubmitting, setCapabilitySubmitting] = useState(false);

  const loadData = useCallback(async () => {
    setLoading(true);
    try {
      const [wRes, cRes, catRes, vRes] = await Promise.all([
        maintenanceApi.workshops.list({ page_size: 200 }),
        maintenanceApi.capabilities.list({ page_size: 500 }),
        maintenanceApi.serviceCategories.list({ page_size: 100 }),
        masterdataApi.vendors.lookup(),
      ]);
      setWorkshops(wRes.results || []);
      setCapabilities(cRes.results || []);
      setCategories(catRes.results || []);
      setVendors(Array.isArray(vRes) ? vRes : []);
    } catch {
      toast({ type: 'error', title: 'Failed to load workshops data' });
    } finally {
      setLoading(false);
    }
  }, [toast]);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  // Filtered workshops
  const filteredWorkshops = useMemo(() => {
    return workshops.filter((w) => {
      if (typeFilter && w.workshop_type !== typeFilter) return false;
      if (branchFilter && w.branch !== branchFilter) return false;
      return true;
    });
  }, [workshops, typeFilter, branchFilter]);

  // Strict KPI metrics calculated solely from current filtered workshops
  const summary = useMemo(() => {
    const internalCount = filteredWorkshops.filter((w) => w.workshop_type === 'in_house').length;
    const externalCount = filteredWorkshops.filter((w) => w.workshop_type === 'outsourced').length;
    const activeCount = filteredWorkshops.filter((w) => w.status === 'active').length;
    return {
      total: filteredWorkshops.length,
      internal: internalCount,
      external: externalCount,
      active: activeCount,
    };
  }, [filteredWorkshops]);

  const handleCreateWorkshop = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!code.trim() || !name.trim()) {
      toast({ type: 'error', title: 'Code and Name are required' });
      return;
    }
    setSubmitting(true);
    try {
      await maintenanceApi.workshops.create({
        code: code.trim().toUpperCase(),
        name: name.trim(),
        workshop_type: workshopType,
        company: currentCompany?.id || user?.companies[0]?.id || '',
        branch: branchId || null,
        vendor: workshopType === 'outsourced' ? vendorId || null : null,
        labour_rate_per_hour: labourRate ? Number(labourRate) : null,
      });
      toast({ type: 'success', title: 'Workshop created successfully' });
      setShowNew(false);
      setCode('');
      setName('');
      setBranchId('');
      setVendorId('');
      setLabourRate('');
      void loadData();
    } catch (err) {
      toast({
        type: 'error',
        title: 'Could not create workshop',
        description: err instanceof Error ? err.message : 'Please check required fields.',
      });
    } finally {
      setSubmitting(false);
    }
  };

  const handleAddCapability = async () => {
    if (!selectedWorkshop || !selectedCategoryToAdd) return;
    setCapabilitySubmitting(true);
    try {
      await maintenanceApi.workshops.addCapability(selectedWorkshop.id, selectedCategoryToAdd);
      toast({ type: 'success', title: 'Capability added' });
      setSelectedCategoryToAdd('');
      void loadData();
    } catch (err) {
      toast({
        type: 'error',
        title: 'Failed to add capability',
        description: err instanceof Error ? err.message : undefined,
      });
    } finally {
      setCapabilitySubmitting(false);
    }
  };

  const handleRemoveCapability = async (categoryId: string) => {
    if (!selectedWorkshop) return;
    try {
      await maintenanceApi.workshops.removeCapability(selectedWorkshop.id, categoryId);
      toast({ type: 'success', title: 'Capability removed' });
      void loadData();
    } catch (err) {
      toast({
        type: 'error',
        title: 'Failed to remove capability',
        description: err instanceof Error ? err.message : undefined,
      });
    }
  };

  return (
    <div>
      <PageHeader
        title="Workshops"
        description="Internal and external workshop network for fleet maintenance and inspections."
        breadcrumbs={[{ label: 'Maintenance' }, { label: 'Workshops' }]}
        actions={
          can('maintenance:write') ? (
            <Button variant="primary" size="sm" icon={Plus} onClick={() => setShowNew(true)}>
              Add Workshop
            </Button>
          ) : undefined
        }
      />

      {/* Summary KPI Cards */}
      <div className="mb-5 grid grid-cols-2 gap-4 lg:grid-cols-4">
        <Card className="px-4 py-3.5">
          <p className="text-xs font-medium text-slate-500">Total Workshops</p>
          <p className="mt-1 font-display text-2xl font-bold text-slate-900">{summary.total}</p>
        </Card>
        <Card className="px-4 py-3.5">
          <p className="text-xs font-medium text-slate-500">Internal Facilities</p>
          <p className="mt-1 font-display text-2xl font-bold text-brand-800">{summary.internal}</p>
        </Card>
        <Card className="px-4 py-3.5">
          <p className="text-xs font-medium text-slate-500">External Vendors</p>
          <p className="mt-1 font-display text-2xl font-bold text-amber-600">{summary.external}</p>
        </Card>
        <Card className="px-4 py-3.5">
          <p className="text-xs font-medium text-slate-500">Active Workshops</p>
          <p className="mt-1 font-display text-2xl font-bold text-emerald-600">{summary.active}</p>
        </Card>
      </div>

      {/* Filters */}
      <div className="mb-5 flex flex-wrap items-center gap-3">
        <div className="w-48">
          <Select
            value={typeFilter}
            onChange={(e) => setTypeFilter(e.target.value)}
            options={[
              { label: 'All Workshop Types', value: '' },
              { label: 'Internal (In-House)', value: 'in_house' },
              { label: 'External (Outsourced)', value: 'outsourced' },
            ]}
          />
        </div>
        <div className="w-48">
          <Select
            value={branchFilter}
            onChange={(e) => setBranchFilter(e.target.value)}
            options={[
              { label: 'All Branches', value: '' },
              ...branches.map((b) => ({ label: `${b.code} - ${b.name}`, value: b.id })),
            ]}
          />
        </div>
      </div>

      {!loading && filteredWorkshops.length === 0 && (
        <Card>
          <EmptyState
            title="No workshops found"
            description="Add your first workshop or adjust your filters."
          />
        </Card>
      )}

      {/* Grid of Workshops */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
        {filteredWorkshops.map((w, i) => {
          const wCaps = capabilities.filter((c) => c.workshop === w.id);
          const branchObj = branches.find((b) => b.id === w.branch);
          const vendorObj = vendors.find((v) => v.id === w.vendor);

          return (
            <motion.div
              key={w.id}
              initial={{ opacity: 0, y: 10 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ delay: i * 0.04, duration: 0.25 }}
            >
              <Card hoverable className="flex h-full flex-col justify-between p-5">
                <div>
                  <div className="mb-3 flex items-start justify-between">
                    <span className="flex h-11 w-11 items-center justify-center rounded-xl bg-brand-50 text-brand-700">
                      <Wrench size={20} />
                    </span>
                    <div className="flex items-center gap-1.5">
                      <Badge tone={w.workshop_type === 'in_house' ? 'brand' : 'warning'}>
                        {w.workshop_type}
                      </Badge>
                      <StatusBadge status={w.status || 'active'} />
                    </div>
                  </div>

                  <h3 className="font-display text-[15px] font-semibold text-brand-950">
                    {w.name}
                  </h3>
                  <p className="text-xs font-mono text-slate-500">{w.code}</p>

                  <div className="mt-3 space-y-1.5 text-xs text-slate-600">
                    {branchObj && (
                      <p className="flex items-center gap-1.5">
                        <Building2 size={13} className="text-slate-400" />
                        Branch:{' '}
                        <span className="font-medium text-slate-800">
                          {branchObj.code} - {branchObj.name}
                        </span>
                      </p>
                    )}
                    {vendorObj && (
                      <p className="flex items-center gap-1.5">
                        <Building2 size={13} className="text-slate-400" />
                        Vendor:{' '}
                        <Link
                          to={`/app/master-data/vendors`}
                          className="font-medium text-brand-700 hover:underline"
                        >
                          {vendorObj.name}
                        </Link>
                      </p>
                    )}
                    {w.labour_rate_per_hour && (
                      <p className="flex items-center gap-1.5">
                        <DollarSign size={13} className="text-slate-400" />
                        Labour Rate:{' '}
                        <span className="font-semibold text-slate-800">
                          {formatCurrency(w.labour_rate_per_hour)}/hr
                        </span>
                      </p>
                    )}
                  </div>

                  {/* Capabilities tags */}
                  <div className="mt-4">
                    <p className="text-[11px] font-medium text-slate-400 uppercase tracking-wider">
                      Capabilities ({wCaps.length})
                    </p>
                    <div className="mt-1.5 flex flex-wrap gap-1.5">
                      {wCaps.length === 0 ? (
                        <span className="text-xs text-slate-400 italic">No capabilities assigned</span>
                      ) : (
                        wCaps.map((c) => {
                          const cat = categories.find((catItem) => catItem.id === c.service_category);
                          return (
                            <span
                              key={c.id}
                              className="rounded-md bg-slate-100 px-2 py-0.5 text-[11px] font-medium text-slate-700"
                            >
                              {cat?.name || c.service_category}
                            </span>
                          );
                        })
                      )}
                    </div>
                  </div>
                </div>

                <div className="mt-5 border-t border-slate-100 pt-3">
                  <Button
                    variant="ghost"
                    size="xs"
                    icon={Shield}
                    className="w-full text-slate-600 hover:text-brand-800"
                    onClick={() => setSelectedWorkshop(w)}
                  >
                    Manage Capabilities
                  </Button>
                </div>
              </Card>
            </motion.div>
          );
        })}
      </div>

      {/* Add Workshop Modal */}
      <Modal
        open={showNew}
        onClose={() => setShowNew(false)}
        title="Add Workshop"
        subtitle="Register an internal garage or contracted vendor workshop."
        footer={
          <div className="flex justify-end gap-2">
            <Button variant="secondary" onClick={() => setShowNew(false)}>
              Cancel
            </Button>
            <Button
              variant="primary"
              onClick={handleCreateWorkshop}
              loading={submitting}
            >
              Create Workshop
            </Button>
          </div>
        }
      >
        <form onSubmit={handleCreateWorkshop} className="space-y-4">
          <div className="grid grid-cols-2 gap-4">
            <Field label="Code" required>
              <Input
                value={code}
                onChange={(e) => setCode(e.target.value)}
                placeholder="e.g. WS-DXB-01"
                required
              />
            </Field>
            <Field label="Type" required>
              <Select
                value={workshopType}
                onChange={(e) => setWorkshopType(e.target.value as 'in_house' | 'outsourced')}
                options={[
                  { label: 'Internal Fleet Workshop', value: 'in_house' },
                  { label: 'External Vendor Workshop', value: 'outsourced' },
                ]}
              />
            </Field>
          </div>

          <Field label="Workshop Name" required>
            <Input
              value={name}
              onChange={(e) => setName(e.target.value)}
              placeholder="e.g. Karachi Central Fleet Maintenance"
              required
            />
          </Field>

          <Field label="Home Branch">
            <Select
              value={branchId}
              onChange={(e) => setBranchId(e.target.value)}
              options={[
                { label: 'Select Branch (Optional)', value: '' },
                ...branches.map((b) => ({ label: `${b.code} - ${b.name}`, value: b.id })),
              ]}
            />
          </Field>

          {workshopType === 'outsourced' && (
            <Field label="Linked Vendor">
              <Select
                value={vendorId}
                onChange={(e) => setVendorId(e.target.value)}
                options={[
                  { label: 'Select Vendor', value: '' },
                  ...vendors.map((v) => ({ label: `${v.vendor_code} - ${v.name}`, value: v.id })),
                ]}
              />
            </Field>
          )}

          <Field label={`Default Labour Rate (${currencyCode} / hr)`}>
            <Input
              type="number"
              step="0.01"
              value={labourRate}
              onChange={(e) => setLabourRate(e.target.value)}
              placeholder="120.00"
            />
          </Field>
        </form>
      </Modal>

      {/* Manage Capabilities Modal */}
      {selectedWorkshop && (
        <Modal
          open={Boolean(selectedWorkshop)}
          onClose={() => setSelectedWorkshop(null)}
          title={`Capabilities: ${selectedWorkshop.name}`}
          subtitle="Configure eligible repair services this workshop can perform."
        >
          <div className="space-y-4">
            {can('maintenance:write') && (
              <div className="flex gap-2">
                <div className="flex-1">
                  <Select
                    value={selectedCategoryToAdd}
                    onChange={(e) => setSelectedCategoryToAdd(e.target.value)}
                    options={[
                      { label: 'Select Service Category to Add', value: '' },
                      ...categories
                        .filter(
                          (cat) =>
                            !capabilities.some(
                              (c) => c.workshop === selectedWorkshop.id && c.service_category === cat.id
                            )
                        )
                        .map((cat) => ({ label: `${cat.code} - ${cat.name}`, value: cat.id })),
                    ]}
                  />
                </div>
                <Button
                  variant="primary"
                  size="sm"
                  onClick={handleAddCapability}
                  loading={capabilitySubmitting}
                  disabled={!selectedCategoryToAdd}
                >
                  Add
                </Button>
              </div>
            )}

            <div className="divide-y divide-slate-100 rounded-lg border border-slate-200">
              {capabilities
                .filter((c) => c.workshop === selectedWorkshop.id)
                .map((c) => {
                  const cat = categories.find((catItem) => catItem.id === c.service_category);
                  return (
                    <div key={c.id} className="flex items-center justify-between p-3">
                      <div>
                        <p className="text-sm font-medium text-slate-800">
                          {cat?.name || c.service_category}
                        </p>
                        {cat?.code && (
                          <p className="text-xs font-mono text-slate-400">{cat.code}</p>
                        )}
                      </div>
                      {can('maintenance:write') && (
                        <Button
                          variant="ghost"
                          size="xs"
                          className="text-rose-600 hover:bg-rose-50"
                          onClick={() => handleRemoveCapability(c.service_category)}
                        >
                          Remove
                        </Button>
                      )}
                    </div>
                  );
                })}
              {capabilities.filter((c) => c.workshop === selectedWorkshop.id).length === 0 && (
                <p className="p-4 text-center text-xs text-slate-400">No capabilities assigned.</p>
              )}
            </div>
          </div>
        </Modal>
      )}
    </div>
  );
}
