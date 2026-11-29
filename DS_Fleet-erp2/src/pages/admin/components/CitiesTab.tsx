import { useEffect, useState, useMemo } from 'react';
import { Plus, Edit2, MapPin, Globe } from 'lucide-react';
import { Button } from '@/components/ui/Button';
import { DataTable, type Column } from '@/components/ui/DataTable';
import { Modal } from '@/components/ui/Modal';
import { Field, Input } from '@/components/ui/Field';
import { SearchInput } from '@/components/ui/SearchInput';
import { Toolbar } from '@/components/ui/Toolbar';
import { useToast } from '@/components/ui/Toast';
import { useAuth } from '@/lib/auth';
import {
  masterdataApi,
  extractResults,
  type City,
} from '@/lib/masterdataApi';
import { extractFieldErrors } from '@/lib/errorUtils';

export function CitiesTab() {
  const { can } = useAuth();
  const toast = useToast();
  const [cities, setCities] = useState<City[]>([]);
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState('');

  // Modal
  const [modalOpen, setModalOpen] = useState(false);
  const [editingCity, setEditingCity] = useState<City | null>(null);
  const [name, setName] = useState('');
  const [province, setProvince] = useState('');
  const [country, setCountry] = useState('Pakistan');
  const [submitting, setSubmitting] = useState(false);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [initialSnapshot, setInitialSnapshot] = useState<string>('');

  const canEdit = can('locations:write');

  const loadData = () => {
    setLoading(true);
    masterdataApi.cities
      .list()
      .then((res) => setCities(extractResults(res)))
      .catch(() => {})
      .finally(() => setLoading(false));
  };

  useEffect(() => {
    loadData();
  }, []);

  const openAdd = () => {
    setEditingCity(null);
    setName('');
    setProvince('');
    setCountry('Pakistan');
    setInitialSnapshot(JSON.stringify({ name: '', province: '', country: 'Pakistan' }));
    setErrors({});
    setModalOpen(true);
  };

  const openEdit = (c: City) => {
    setEditingCity(c);
    setName(c.name);
    setProvince(c.province);
    setCountry(c.country);
    setInitialSnapshot(JSON.stringify({ name: c.name, province: c.province, country: c.country }));
    setErrors({});
    setModalOpen(true);
  };

  const isDirty = useMemo(() => {
    if (!initialSnapshot) return false;
    return JSON.stringify({ name, province, country }) !== initialSnapshot;
  }, [name, province, country, initialSnapshot]);

  const handleCancel = () => {
    if (isDirty && !window.confirm('Discard changes?')) return;
    setModalOpen(false);
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    const newErrors: Record<string, string> = {};
    if (!name.trim()) newErrors.name = 'City name is required';
    if (!province.trim()) newErrors.province = 'Province is required';
    if (!country.trim()) newErrors.country = 'Country is required';

    if (Object.keys(newErrors).length > 0) {
      setErrors(newErrors);
      return;
    }

    setSubmitting(true);
    setErrors({});

    const payload = {
      name: name.trim(),
      province: province.trim(),
      country: country.trim(),
    };

    try {
      if (editingCity) {
        await masterdataApi.cities.update(editingCity.id, payload);
        toast({ type: 'success', title: 'City updated' });
      } else {
        await masterdataApi.cities.create(payload);
        toast({ type: 'success', title: 'City added' });
      }
      setModalOpen(false);
      loadData();
    } catch (err) {
      const fieldErrors = extractFieldErrors(err);
      if (Object.keys(fieldErrors).length > 0) {
        setErrors(fieldErrors);
      } else {
        toast({
          type: 'error',
          title: 'Could not save city',
          description: err instanceof Error ? err.message : undefined,
        });
      }
    } finally {
      setSubmitting(false);
    }
  };

  const filtered = cities.filter(
    (c) =>
      c.name.toLowerCase().includes(search.toLowerCase()) ||
      c.province.toLowerCase().includes(search.toLowerCase()) ||
      c.country.toLowerCase().includes(search.toLowerCase()),
  );

  const columns: Column<City>[] = [
    {
      key: 'name',
      header: 'City Name',
      render: (c) => (
        <div className="flex items-center gap-2">
          <MapPin size={14} className="text-brand-600" />
          <span className="font-semibold text-brand-950">{c.name}</span>
        </div>
      ),
    },
    {
      key: 'province',
      header: 'Province',
      render: (c) => <span className="text-slate-700">{c.province}</span>,
    },
    {
      key: 'country',
      header: 'Country',
      render: (c) => (
        <div className="flex items-center gap-1.5 text-xs text-slate-500">
          <Globe size={13} className="text-slate-400" />
          {c.country}
        </div>
      ),
    },
    {
      key: 'actions',
      header: '',
      align: 'right',
      render: (c) =>
        canEdit ? (
          <Button variant="ghost" size="sm" icon={Edit2} onClick={() => openEdit(c)}>
            Edit
          </Button>
        ) : null,
    },
  ];

  return (
    <div className="space-y-4 py-2">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h2 className="text-base font-semibold text-brand-950">Cities & Jurisdictions</h2>
          <p className="text-xs text-slate-500">
            Geographical zones used to categorize locations, depots, and customer delivery points.
          </p>
        </div>
        {canEdit && (
          <Button variant="primary" size="sm" icon={Plus} onClick={openAdd}>
            Add City
          </Button>
        )}
      </div>

      <Toolbar>
        <SearchInput
          value={search}
          onChange={setSearch}
          placeholder="Search by city, province, country..."
          className="sm:max-w-xs"
        />
      </Toolbar>

      <DataTable<City>
        columns={columns}
        data={filtered}
        keyField={(c) => c.id}
        loading={loading}
        emptyTitle="No cities found"
        emptyDescription="Define cities and jurisdictions for the logistics network."
      />

      <Modal
        open={modalOpen}
        onClose={handleCancel}
        dirty={isDirty}
        title={editingCity ? 'Edit City' : 'Add City'}
        subtitle="Manage territorial coverage and dispatch zoning."
        size="sm"
      >
        <form onSubmit={handleSubmit} className="space-y-4">
          <Field label="City Name" required error={errors.name}>
            <Input
              value={name}
              onChange={(e) => setName(e.target.value)}
              placeholder="e.g. Lahore or Karachi"
              error={!!errors.name}
            />
          </Field>

          <Field label="Province" required error={errors.province}>
            <Input
              value={province}
              onChange={(e) => setProvince(e.target.value)}
              placeholder="e.g. Punjab"
              error={!!errors.province}
            />
          </Field>

          <Field label="Country" required error={errors.country}>
            <Input
              value={country}
              onChange={(e) => setCountry(e.target.value)}
              placeholder="e.g. Pakistan"
              error={!!errors.country}
            />
          </Field>

          <div className="mt-5 flex justify-end gap-2 border-t border-slate-100 pt-3">
            <Button variant="secondary" type="button" onClick={handleCancel}>
              Cancel
            </Button>
            <Button type="submit" loading={submitting}>
              {editingCity ? 'Save Changes' : 'Add City'}
            </Button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
