import { useEffect, useMemo, useState } from 'react';
import { useNavigate, useParams } from 'react-router-dom';
import { Plus, Trash2, Save, Send, AlertCircle, MapPin } from 'lucide-react';
import { PageHeader } from '@/components/layout/PageHeader';
import { Card, CardHeader, CardBody } from '@/components/ui/Card';
import { Button } from '@/components/ui/Button';
import { Field, Input, Select, Textarea } from '@/components/ui/Field';
import { Modal } from '@/components/ui/Modal';
import { useToast } from '@/components/ui/Toast';
import { useAuth } from '@/lib/auth';
import { useBranches } from '@/lib/useBranches';
import { extractFieldErrors, getErrorMessage } from '@/lib/errorUtils';
import {
  masterdataApi,
  extractResults,
  type Customer,
  type Contract,
  type Location,
  type Route,
  type VehicleType,
  type City,
  type RateCardLine,
} from '@/lib/masterdataApi';
import {
  opsApi,
  type CreateRRRPayload,
} from '@/lib/opsApi';
import {
  toUTCFromCompanyTime,
  toCompanyDateTimeLocal,
  getCompanyToday,
} from '@/lib/format';
import { NewCustomerModal } from './components/NewCustomerModal';
import { NewRouteModal } from './components/NewRouteModal';

interface FormLineItem {
  id: string;
  vehicle_type_id: string;
  quantity: number;
  driver_required: boolean;
}

/* ─────────────── "+ New location" inline create modal ─────────────── */
interface NewLocationModalProps {
  open: boolean;
  cities: City[];
  companyId: string;
  onClose: () => void;
  onCreated: (loc: Location) => void;
}

function NewLocationModal({ open, cities, companyId, onClose, onCreated }: NewLocationModalProps) {
  const toast = useToast();
  const [name, setName] = useState('');
  const [locType, setLocType] = useState('depot');
  const [cityId, setCityId] = useState('');
  const [address, setAddress] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const [errors, setErrors] = useState<Record<string, string>>({});

  useEffect(() => {
    if (open) {
      setName(''); setLocType('depot'); setCityId(cities[0]?.id || ''); setAddress(''); setErrors({});
    }
  }, [open, cities]);

  const isDirty = name !== '' || address !== '';

  async function handleSave(e: React.FormEvent) {
    e.preventDefault();
    if (!name.trim()) { setErrors({ name: 'Name is required' }); return; }
    setSubmitting(true);
    try {
      const loc = await masterdataApi.locations.create({
        company: companyId,
        name: name.trim(),
        location_type: locType as any,
        city: cityId || null,
        address: address.trim() || null,
      });
      toast({ type: 'success', title: 'Location created' });
      onCreated(loc);
    } catch (err) {
      const fe = extractFieldErrors(err);
      if (Object.keys(fe).length) setErrors(fe);
      else toast({ type: 'error', title: 'Failed to create location', description: getErrorMessage(err) });
    } finally {
      setSubmitting(false);
    }
  }

  function handleClose() {
    if (isDirty && !window.confirm('Discard new location?')) return;
    onClose();
  }

  return (
    <Modal
      open={open}
      onClose={handleClose}
      title="New Location"
      size="sm"
      footer={
        <div className="flex justify-end gap-2">
          <Button variant="secondary" onClick={handleClose} disabled={submitting}>Cancel</Button>
          <Button variant="primary" icon={MapPin} onClick={handleSave as any} disabled={submitting}>
            {submitting ? 'Saving...' : 'Create Location'}
          </Button>
        </div>
      }
    >
      <form onSubmit={handleSave} className="space-y-4 py-1">
        <Field label="Name" required error={errors.name}>
          <Input value={name} onChange={(e) => setName(e.target.value)} placeholder="e.g. Nairobi Depot" autoFocus />
        </Field>
        <Field label="Type" required>
          <Select
            value={locType}
            onChange={(e) => setLocType(e.target.value)}
            options={[
              { label: 'Company Depot', value: 'depot' },
              { label: 'Warehouse', value: 'warehouse' },
              { label: 'Customer Site', value: 'customer_site' },
              { label: 'Customer Address', value: 'customer_address' },
              { label: 'Pickup Location', value: 'pickup' },
              { label: 'Delivery Location', value: 'delivery' },
              { label: 'Workshop', value: 'workshop' },
              { label: 'Fuel Station', value: 'fuel_station' },
            ]}
          />
        </Field>
        <Field label="City">
          <Select
            value={cityId}
            onChange={(e) => setCityId(e.target.value)}
            options={[
              { label: 'Select city...', value: '' },
              ...cities.map((c) => ({ label: c.name, value: c.id })),
            ]}
          />
        </Field>
        <Field label="Address" error={errors.address}>
          <Input value={address} onChange={(e) => setAddress(e.target.value)} placeholder="Street / landmark" />
        </Field>
      </form>
    </Modal>
  );
}

/* ─────────────────────── Main RRR Form ─────────────────────── */

export function RrrForm() {
  const { id } = useParams();
  const navigate = useNavigate();
  const toast = useToast();
  const { user, can } = useAuth();

  const companyId = user?.companies?.[0]?.id || '';
  const { branches, defaultBranchId } = useBranches(companyId);

  const [idempotencyKey, setIdempotencyKey] = useState<string>(() => crypto.randomUUID());

  useEffect(() => {
    setIdempotencyKey(crypto.randomUUID());
  }, [id]);

  const [existingRrrNo, setExistingRrrNo] = useState('');
  const [customers, setCustomers] = useState<Customer[]>([]);
  const [contracts, setContracts] = useState<Contract[]>([]);
  const [locations, setLocations] = useState<Location[]>([]);
  const [routes, setRoutes] = useState<Route[]>([]);
  const [vehicleTypes, setVehicleTypes] = useState<VehicleType[]>([]);
  const [cities, setCities] = useState<City[]>([]);

  const [branchId, setBranchId] = useState('');
  const [customerId, setCustomerId] = useState('');
  const [contractId, setContractId] = useState('');
  const [pickupId, setPickupId] = useState('');
  const [destinationId, setDestinationId] = useState('');
  const [routeId, setRouteId] = useState('');
  const [requiredAt, setRequiredAt] = useState('');
  const [requiredDeliveryAt, setRequiredDeliveryAt] = useState('');
  const [priority, setPriority] = useState<'normal' | 'low' | 'high' | 'urgent'>('normal');
  const [customerReference, setCustomerReference] = useState('');
  const [requestingDepartment, setRequestingDepartment] = useState('');
  const [loadingInfo, setLoadingInfo] = useState('');
  const [unloadingInfo, setUnloadingInfo] = useState('');
  const [specialInstructions, setSpecialInstructions] = useState('');

  const [lines, setLines] = useState<FormLineItem[]>([
    { id: '1', vehicle_type_id: '', quantity: 1, driver_required: true },
  ]);

  const [isDirty, setIsDirty] = useState(false);
  const [busy, setBusy] = useState(false);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [generalError, setGeneralError] = useState<string | null>(null);

  // Inline create modals
  const [showNewCustomer, setShowNewCustomer] = useState(false);
  const [showNewLocation, setShowNewLocation] = useState(false);
  const [newLocationTarget, setNewLocationTarget] = useState<'pickup' | 'destination'>('pickup');
  const [showNewRoute, setShowNewRoute] = useState(false);

  // Set default datetime to tomorrow 09:00 and 18:00 in company timezone (new only)
  useEffect(() => {
    if (id) return;
    const today = getCompanyToday();
    const [y, m, d] = today.split('-').map(Number);
    const tmrw = new Date(Date.UTC(y, m - 1, d + 1, 9, 0, 0));
    const tmrwStr = toCompanyDateTimeLocal(tmrw);
    const del = new Date(Date.UTC(y, m - 1, d + 1, 18, 0, 0));
    const delStr = toCompanyDateTimeLocal(del);
    setRequiredAt((prev) => prev || tmrwStr);
    setRequiredDeliveryAt((prev) => prev || delStr);
  }, [id]);

  // If editing an existing RRR, load its data
  useEffect(() => {
    if (!id) return;
    opsApi.rrrs.get(id)
      .then((existing) => {
        setExistingRrrNo(existing.rrr_no);
        if (existing.branch) setBranchId(existing.branch);
        if (existing.customer) setCustomerId(existing.customer);
        if (existing.contract) setContractId(existing.contract);
        if (existing.pickup_location) setPickupId(existing.pickup_location);
        if (existing.destination_location) setDestinationId(existing.destination_location);
        if (existing.route) setRouteId(existing.route);
        if (existing.required_at) setRequiredAt(toCompanyDateTimeLocal(existing.required_at));
        if (existing.required_delivery_at) setRequiredDeliveryAt(toCompanyDateTimeLocal(existing.required_delivery_at));
        if (existing.priority) setPriority(existing.priority as any);
        if (existing.customer_reference) setCustomerReference(existing.customer_reference);
        if (existing.requesting_department) setRequestingDepartment(existing.requesting_department);
        if (existing.loading_information) setLoadingInfo(existing.loading_information);
        if (existing.unloading_information) setUnloadingInfo(existing.unloading_information);
        if (existing.special_instructions) setSpecialInstructions(existing.special_instructions);
        if (existing.lines && existing.lines.length > 0) {
          setLines(
            existing.lines.map((l: any) => ({
              id: l.id || String(Date.now()),
              vehicle_type_id: l.vehicle_type,
              quantity: l.quantity,
              driver_required: l.driver_required,
            }))
          );
        }
      })
      .catch((err) => {
        setGeneralError(getErrorMessage(err, 'Failed to load requisition for editing.'));
      });
  }, [id]);

  // Apply defaultBranchId once it resolves (only for new RRR)
  useEffect(() => {
    if (!id && defaultBranchId && !branchId) setBranchId(defaultBranchId);
  }, [id, defaultBranchId, branchId]);

  // Load master data
  useEffect(() => {
    Promise.all([
      masterdataApi.customers.list({ page_size: 200 }),
      masterdataApi.locations.list({ page_size: 200 }),
      masterdataApi.routes.list({ page_size: 200 }),
      masterdataApi.vehicleTypes.list(),
      masterdataApi.cities.list(),
    ])
      .then(([custRes, locRes, routeRes, vtRes, cityRes]) => {
        setCustomers(extractResults(custRes));
        setLocations(extractResults(locRes));
        setRoutes(extractResults(routeRes));
        const vts = extractResults(vtRes);
        setVehicleTypes(vts);
        setCities(extractResults(cityRes));
        if (vts.length > 0) {
          setLines((prev) =>
            prev.map((l, i) => (i === 0 && !l.vehicle_type_id ? { ...l, vehicle_type_id: vts[0].id } : l))
          );
        }
      })
      .catch(() => setGeneralError('Failed to load master data. Please refresh.'));
  }, []);

  // Load contracts when customer changes
  useEffect(() => {
    if (!customerId) { setContracts([]); setContractId(''); return; }
    masterdataApi.contracts
      .list({ customer: customerId, page_size: 50 })
      .then((res) => {
        const list = extractResults(res);
        setContracts(list);
        if (list.length === 1 && !contractId) setContractId(list[0].id);
      })
      .catch(() => setContracts([]));
  }, [customerId]);

  // Load active rate card lines for the contract to check agreed rates (#20)
  const [activeRateCardLines, setActiveRateCardLines] = useState<RateCardLine[]>([]);
  const [loadingRates, setLoadingRates] = useState(false);

  useEffect(() => {
    if (!contractId) {
      setActiveRateCardLines([]);
      return;
    }
    setLoadingRates(true);
    masterdataApi.rateCards
      .list({ contract: contractId })
      .then(async (res) => {
        const cards = extractResults(res);
        const activeCard = cards.find((c) => c.status === 'active');
        if (!activeCard) {
          setActiveRateCardLines([]);
          return;
        }
        const linesRes = await masterdataApi.rateCardLines.list({ rate_card: activeCard.id });
        setActiveRateCardLines(extractResults(linesRes));
      })
      .catch(() => setActiveRateCardLines([]))
      .finally(() => setLoadingRates(false));
  }, [contractId]);

  // Filter routes strictly by selected pickup + destination (direction matters)
  const matchingRoutes = useMemo(() => {
    if (!pickupId || !destinationId) return [];
    return routes.filter(
      (r) =>
        (r.origin_location === pickupId || (r as any).origin_location_id === pickupId) &&
        (r.destination_location === destinationId || (r as any).destination_location_id === destinationId)
    );
  }, [pickupId, destinationId, routes]);

  // Auto-select route if exactly one match; clear if currently selected route is invalid for this lane
  useEffect(() => {
    if (pickupId && destinationId && routes.length > 0) {
      if (matchingRoutes.length === 1) {
        setRouteId(matchingRoutes[0].id);
      } else if (matchingRoutes.length === 0) {
        setRouteId((prev) => {
          const valid = routes.find(
            (r) =>
              r.id === prev &&
              (r.origin_location === pickupId || (r as any).origin_location_id === pickupId) &&
              (r.destination_location === destinationId || (r as any).destination_location_id === destinationId)
          );
          return valid ? prev : '';
        });
      }
    }
  }, [pickupId, destinationId, matchingRoutes, routes]);

  // Compute lines missing agreed rate (#20, #58)
  const missingRateLines = useMemo(() => {
    const hasRouteOrLane = Boolean(routeId || (pickupId && destinationId));
    if (!contractId || !hasRouteOrLane || lines.length === 0) return [];
    const validRouteIds = new Set<string>();
    if (routeId) validRouteIds.add(routeId);
    matchingRoutes.forEach((r) => validRouteIds.add(r.id));

    return lines.filter((line) => {
      if (!line.vehicle_type_id) return false;
      const hasMatch = activeRateCardLines.some((rl) => {
        const vtMatches =
          rl.vehicle_type === line.vehicle_type_id || (rl as any).vehicle_type_id === line.vehicle_type_id;
        if (!vtMatches) return false;
        if (Number(rl.rate) <= 0) return false;

        const rlRoute = rl.route || (rl as any).route_id;
        // Flat rate with no specific route matches any lane
        if (!rlRoute) return true;
        // Specific route line matches if it belongs to selected/matching routes
        if (validRouteIds.has(rlRoute)) return true;

        return false;
      });
      return !hasMatch;
    });
  }, [contractId, pickupId, destinationId, routeId, matchingRoutes, lines, activeRateCardLines]);

  function handleCancel() {
    if (isDirty && !window.confirm('Discard changes?')) return;
    if (id) {
      navigate(`/app/rrr/${id}`);
    } else {
      navigate('/app/rrr');
    }
  }

  function addLine() {
    setIsDirty(true);
    setLines((prev) => [
      ...prev,
      { id: String(Date.now()), vehicle_type_id: vehicleTypes[0]?.id || '', quantity: 1, driver_required: true },
    ]);
  }

  function removeLine(idx: number) {
    if (lines.length <= 1) return;
    setIsDirty(true);
    setLines((prev) => prev.filter((_, i) => i !== idx));
  }

  function updateLine(idx: number, patch: Partial<FormLineItem>) {
    setIsDirty(true);
    setLines((prev) => prev.map((l, i) => (i === idx ? { ...l, ...patch } : l)));
  }

  /** Draft validation — only DB-required fields */
  const draftErrors = useMemo(() => {
    const errs: Record<string, string> = {};
    if (!companyId) errs.company_id = 'Company is required';
    if (!branchId) errs.branch_id = 'Branch is required';
    if (!customerId) errs.customer_id = 'Customer is required';
    if (!pickupId) errs.pickup_location_id = 'Pickup location is required';
    if (!destinationId) errs.destination_location_id = 'Destination location is required';
    if (pickupId && destinationId && pickupId === destinationId)
      errs.destination_location_id = 'Pickup and destination must be distinct';
    if (!requiredAt) errs.required_at = 'Required pickup date/time is required';
    if (routeId && pickupId && destinationId) {
      const selectedRoute = routes.find((r) => r.id === routeId);
      if (
        selectedRoute &&
        ((selectedRoute.origin_location !== pickupId && (selectedRoute as any).origin_location_id !== pickupId) ||
         (selectedRoute.destination_location !== destinationId && (selectedRoute as any).destination_location_id !== destinationId))
      ) {
        errs.route_id = 'Selected route does not match pickup and destination locations (direction matters).';
      }
    }
    return errs;
  }, [companyId, branchId, customerId, pickupId, destinationId, requiredAt, routeId, routes]);

  /** Full submission validation */
  const submitErrors = useMemo(() => {
    const errs = { ...draftErrors };
    if (lines.some((l) => !l.vehicle_type_id))
      errs.lines = 'Every line must specify a vehicle type';
    if (lines.some((l) => !l.quantity || l.quantity < 1))
      errs.lines = 'Every line must have quantity ≥ 1';
    if (requiredAt && requiredDeliveryAt && new Date(requiredDeliveryAt) < new Date(requiredAt))
      errs.required_delivery_at = 'Delivery time cannot be before pickup time';
    return errs;
  }, [draftErrors, lines, requiredAt, requiredDeliveryAt]);

  function buildPayload(): CreateRRRPayload {
    return {
      company_id: companyId,
      branch_id: branchId,
      customer_id: customerId,
      pickup_location_id: pickupId,
      destination_location_id: destinationId,
      route_id: routeId || null,
      required_at: toUTCFromCompanyTime(requiredAt),
      required_delivery_at: requiredDeliveryAt ? toUTCFromCompanyTime(requiredDeliveryAt) : null,
      priority,
      special_instructions: specialInstructions ? specialInstructions.trim() : '',
      contract_id: contractId || null,
      customer_reference: customerReference ? customerReference.trim() : '',
      requesting_department: requestingDepartment ? requestingDepartment.trim() : '',
      loading_information: loadingInfo ? loadingInfo.trim() : '',
      unloading_information: unloadingInfo ? unloadingInfo.trim() : '',
      lines: lines.map((l) => ({
        vehicle_type_id: l.vehicle_type_id,
        quantity: Number(l.quantity) || 1,
        driver_required: Boolean(l.driver_required),
      })),
    };
  }

  async function handleSaveDraft() {
    setErrors({});
    setGeneralError(null);
    if (Object.keys(draftErrors).length > 0) {
      setErrors(draftErrors);
      setGeneralError('Please fill in all required fields before saving.');
      return;
    }
    setBusy(true);
    try {
      const payload = buildPayload();
      let targetId = id;
      if (id) {
        await opsApi.rrrs.update(id, {
          branch: payload.branch_id,
          customer: payload.customer_id,
          pickup_location: payload.pickup_location_id,
          destination_location: payload.destination_location_id,
          route: payload.route_id,
          required_at: payload.required_at,
          required_delivery_at: payload.required_delivery_at,
          priority: payload.priority,
          special_instructions: payload.special_instructions,
          contract: payload.contract_id,
          customer_reference: payload.customer_reference,
          requesting_department: payload.requesting_department,
          loading_information: payload.loading_information,
          unloading_information: payload.unloading_information,
        } as any);
        toast({ type: 'success', title: 'Draft updated', description: `RRR ${existingRrrNo || ''} updated.` });
      } else {
        const created = await opsApi.rrrs.create(payload);
        targetId = created.id;
        toast({ type: 'success', title: 'Draft saved', description: `RRR ${created.rrr_no} saved.` });
      }
      navigate(`/app/rrr/${targetId}`);
    } catch (err) {
      const fe = extractFieldErrors(err);
      if (Object.keys(fe).length) { setErrors(fe); setGeneralError('Backend validation errors — see highlighted fields.'); }
      else setGeneralError(getErrorMessage(err, 'Failed to save draft.'));
    } finally {
      setBusy(false);
    }
  }

  async function handleSubmit() {
    setErrors({});
    setGeneralError(null);
    if (Object.keys(submitErrors).length > 0) {
      setErrors(submitErrors);
      setGeneralError('Please resolve all validation errors before submitting.');
      return;
    }
    setBusy(true);
    try {
      const payload = buildPayload();
      let targetId = id;
      if (id) {
        await opsApi.rrrs.update(id, {
          branch: payload.branch_id,
          customer: payload.customer_id,
          pickup_location: payload.pickup_location_id,
          destination_location: payload.destination_location_id,
          route: payload.route_id,
          required_at: payload.required_at,
          required_delivery_at: payload.required_delivery_at,
          priority: payload.priority,
          special_instructions: payload.special_instructions,
          contract: payload.contract_id,
          customer_reference: payload.customer_reference,
          requesting_department: payload.requesting_department,
          loading_information: payload.loading_information,
          unloading_information: payload.unloading_information,
        } as any);
      } else {
        const created = await opsApi.rrrs.create(payload, { 'Idempotency-Key': idempotencyKey });
        targetId = created.id;
        setIdempotencyKey(crypto.randomUUID());
      }
      if (targetId) {
        try {
          const submitted = await opsApi.rrrs.submit(targetId);
          toast({ type: 'success', title: 'Requisition submitted', description: `RRR ${submitted.rrr_no} submitted.` });
          navigate(`/app/rrr/${submitted.id}`);
        } catch (subErr) {
          toast({ type: 'warning', title: 'Draft saved — submission failed', description: getErrorMessage(subErr) });
          navigate(`/app/rrr/${targetId}`);
        }
      }
    } catch (err) {
      const fe = extractFieldErrors(err);
      if (Object.keys(fe).length) { setErrors(fe); setGeneralError('Backend validation errors — see highlighted fields.'); }
      else setGeneralError(getErrorMessage(err, 'Failed to save requisition.'));
    } finally {
      setBusy(false);
    }
  }

  /* ── Location/Route create callbacks ── */
  function handleLocationCreated(loc: Location) {
    setLocations((prev) => [loc, ...prev]);
    if (newLocationTarget === 'pickup') setPickupId(loc.id);
    else setDestinationId(loc.id);
    setIsDirty(true);
    setShowNewLocation(false);
  }

  function handleRouteCreated(route: Route) {
    setRoutes((prev) => [route, ...prev]);
    setRouteId(route.id);
    setIsDirty(true);
    setShowNewRoute(false);
  }

  return (
    <div className="max-w-5xl mx-auto pb-12">
      <PageHeader
        title={id ? `Edit Requisition — ${existingRrrNo || 'Loading…'}` : 'New Transport Requisition (RRR)'}
        breadcrumbs={[
          { label: 'Operations' },
          { label: 'RRR', to: '/app/rrr' },
          { label: id ? (existingRrrNo || 'Edit') : 'New' },
        ]}
        description={id ? 'Update requisition details before submission.' : 'Specify freight requirements, vehicle capacities, route, and schedule.'}
        actions={
          <div className="flex items-center gap-2">
            <Button variant="secondary" size="sm" onClick={handleCancel} disabled={busy}>
              Cancel
            </Button>
            <Button variant="outline" size="sm" icon={Save} disabled={busy} loading={busy} onClick={handleSaveDraft}>
              Save as Draft
            </Button>
            <Button variant="primary" size="sm" icon={Send} disabled={busy} loading={busy} onClick={handleSubmit}>
              Submit Requisition
            </Button>
          </div>
        }
      />

      {generalError && (
        <Card className="mb-5 border-rose-200 bg-rose-50 p-4 text-sm text-rose-800 flex items-start gap-2.5">
          <AlertCircle size={18} className="shrink-0 text-rose-600 mt-0.5" />
          <div className="flex-1 font-medium">{generalError}</div>
        </Card>
      )}

      <div className="space-y-6">
        {/* Customer & Branch */}
        <Card>
          <CardHeader title="Customer & Branch Assignment" subtitle="Select the customer and commercial contract." />
          <CardBody className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <Field label="Company" required error={errors.company_id}>
              <Select
                value={companyId}
                onChange={() => {}}
                options={(user?.companies || []).map((c) => ({ label: `${c.name} (${c.code})`, value: c.id }))}
              />
            </Field>

            <Field label="Branch" required error={errors.branch_id}>
              <Select
                value={branchId}
                onChange={(e) => { setBranchId(e.target.value); setIsDirty(true); }}
                options={[
                  { label: branches.length === 0 ? 'Loading branches...' : 'Select branch...', value: '' },
                  ...branches.map((b) => ({ label: `${b.name} (${b.code})`, value: b.id })),
                ]}
              />
            </Field>

            <Field label="Customer" required error={errors.customer_id}>
              <div className="space-y-1">
                <Select
                  value={customerId}
                  onChange={(e) => { setCustomerId(e.target.value); setIsDirty(true); }}
                  options={[
                    { label: 'Select customer...', value: '' },
                    ...customers.map((c) => ({ label: c.name, value: c.id })),
                  ]}
                  emptyHint={{ entityName: 'Customers', createHref: '/app/customers', hasPermission: can('customers:create') || can('customers:write') }}
                />
                {(can('customers:create') || can('customers:write')) && (
                  <button
                    type="button"
                    className="flex items-center gap-1 text-[11px] font-medium text-brand-700 hover:text-brand-900"
                    onClick={() => setShowNewCustomer(true)}
                  >
                    <Plus size={11} /> New customer
                  </button>
                )}
              </div>
            </Field>

            <Field label="Contract" error={errors.contract_id}>
              <Select
                value={contractId}
                onChange={(e) => { setContractId(e.target.value); setIsDirty(true); }}
                options={[
                  { label: contracts.length === 0 ? 'No contracts / spot rate' : 'Select contract...', value: '' },
                  ...contracts.map((c) => ({
                    label: `${c.contract_no}${c.status ? ` (${c.status})` : ''}`,
                    value: c.id,
                  })),
                ]}
              />
            </Field>
          </CardBody>
        </Card>

        {/* Locations & Schedule */}
        <Card>
          <CardHeader title="Locations & Schedule" subtitle="Required pickup/delivery times and journey points." />
          <CardBody className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
            {/* Pickup location */}
            <Field label="Pickup Location" required error={errors.pickup_location_id}>
              <div className="space-y-1">
                <Select
                  value={pickupId}
                  onChange={(e) => { setPickupId(e.target.value); setIsDirty(true); }}
                  options={[
                    { label: 'Select pickup location...', value: '' },
                    ...locations.map((l) => ({ label: l.name, value: l.id })),
                  ]}
                  emptyHint={{ entityName: 'Pickup Locations', createHref: '/app/locations', hasPermission: can('locations:write') || can('trips:write') }}
                />
                {can('locations:write') && (
                  <button
                    type="button"
                    className="flex items-center gap-1 text-[11px] font-medium text-brand-700 hover:text-brand-900"
                    onClick={() => { setNewLocationTarget('pickup'); setShowNewLocation(true); }}
                  >
                    <Plus size={11} /> New location
                  </button>
                )}
              </div>
            </Field>

            {/* Destination location */}
            <Field label="Destination Location" required error={errors.destination_location_id}>
              <div className="space-y-1">
                <Select
                  value={destinationId}
                  onChange={(e) => { setDestinationId(e.target.value); setIsDirty(true); }}
                  options={[
                    { label: 'Select destination location...', value: '' },
                    ...locations.map((l) => ({ label: l.name, value: l.id })),
                  ]}
                  emptyHint={{ entityName: 'Destination Locations', createHref: '/app/locations', hasPermission: can('locations:write') || can('trips:write') }}
                />
                {can('locations:write') && (
                  <button
                    type="button"
                    className="flex items-center gap-1 text-[11px] font-medium text-brand-700 hover:text-brand-900"
                    onClick={() => { setNewLocationTarget('destination'); setShowNewLocation(true); }}
                  >
                    <Plus size={11} /> New location
                  </button>
                )}
              </div>
            </Field>

            {/* Route */}
            <Field label="Route (Optional)" error={errors.route_id}>
              <div className="space-y-1">
                <Select
                  value={routeId}
                  onChange={(e) => { setRouteId(e.target.value); setIsDirty(true); }}
                  options={[
                    {
                      label: !pickupId || !destinationId
                        ? 'Select pickup & destination to filter routes...'
                        : matchingRoutes.length === 0
                        ? 'No pre-configured routes for this lane'
                        : 'Select route (direction matters)...',
                      value: '',
                    },
                    ...matchingRoutes.map((r) => ({ label: `${r.name} (${r.route_code})`, value: r.id })),
                  ]}
                />
                {can('locations:write') && (
                  <button
                    type="button"
                    className="flex items-center gap-1 text-[11px] font-medium text-brand-700 hover:text-brand-900"
                    onClick={() => setShowNewRoute(true)}
                  >
                    <Plus size={11} /> New route
                  </button>
                )}
              </div>
            </Field>

            <Field label="Required Pickup Date & Time" required error={errors.required_at}>
              <Input
                type="datetime-local"
                value={requiredAt}
                onChange={(e) => { setRequiredAt(e.target.value); setIsDirty(true); }}
              />
            </Field>

            <Field label="Required Delivery Date & Time" error={errors.required_delivery_at}>
              <Input
                type="datetime-local"
                value={requiredDeliveryAt}
                onChange={(e) => { setRequiredDeliveryAt(e.target.value); setIsDirty(true); }}
              />
            </Field>

            <Field label="Priority" required error={errors.priority}>
              <Select
                value={priority}
                onChange={(e) => { setPriority(e.target.value as any); setIsDirty(true); }}
                options={[
                  { label: 'Normal', value: 'normal' },
                  { label: 'High', value: 'high' },
                  { label: 'Urgent', value: 'urgent' },
                  { label: 'Low', value: 'low' },
                ]}
              />
            </Field>
          </CardBody>
        </Card>

        {/* Warning if no agreed rate exists (#20, #58) */}
        {Boolean(contractId && (routeId || (pickupId && destinationId)) && missingRateLines.length > 0 && !loadingRates) && (
          <div className="rounded-xl border border-amber-200 bg-amber-50/90 p-4 text-xs text-amber-900 flex items-start gap-3">
            <AlertCircle size={18} className="shrink-0 text-amber-600 mt-0.5" />
            <div>
              <p className="font-semibold text-sm text-amber-950">No agreed rate for this route/vehicle type</p>
              <p className="mt-1 text-amber-800">
                The active rate card for this contract has no agreed tariff line for the selected lane/route and vehicle type{' '}
                <span className="font-semibold">
                  ({missingRateLines.map((l) => vehicleTypes.find((v) => v.id === l.vehicle_type_id)?.name || 'vehicle').join(', ')})
                </span>
                . You may still save or submit this requisition; a rate can be configured or re-applied later.
              </p>
            </div>
          </div>
        )}

        {/* Line Items */}
        <Card>
          <div className="flex items-center justify-between border-b border-slate-100 px-6 py-4">
            <div>
              <h2 className="font-display text-base font-semibold text-brand-950">Vehicle Requisition Lines</h2>
              <p className="mt-0.5 text-xs text-slate-500">Specify vehicle types and quantities required.</p>
            </div>
            <Button variant="secondary" size="xs" icon={Plus} onClick={addLine}>Add Line</Button>
          </div>

          <CardBody className="p-0">
            {errors.lines && <p className="px-6 pt-3 text-xs font-medium text-rose-600">{errors.lines}</p>}
            <div className="divide-y divide-slate-100">
              {lines.map((line, idx) => (
                <div key={line.id} className="grid grid-cols-1 gap-3 lg:grid-cols-12 px-6 py-3.5 items-end border-b border-slate-100 last:border-b-0">
                  <div className="w-full lg:col-span-5">
                    <Field label={`Line ${idx + 1}: Vehicle Type`} required>
                      <Select
                        value={line.vehicle_type_id}
                        onChange={(e) => updateLine(idx, { vehicle_type_id: e.target.value })}
                        options={[
                          { label: 'Select vehicle type...', value: '' },
                          ...vehicleTypes.map((v) => ({ label: `${v.name} (${v.code})`, value: v.id })),
                        ]}
                        emptyHint={{ entityName: 'Vehicle Types', createHref: '/app/admin/settings?tab=vehicle-types', hasPermission: can('fleet:write') }}
                      />
                    </Field>
                  </div>

                  <div className="grid grid-cols-2 gap-3 lg:col-span-6 items-end">
                    <div>
                      <Field label="Quantity" required>
                        <Input
                          type="number"
                          min="1"
                          max="100"
                          value={line.quantity}
                          onChange={(e) => updateLine(idx, { quantity: parseInt(e.target.value) || 1 })}
                        />
                      </Field>
                    </div>

                    <div className="flex items-center h-10 pb-1">
                      <label className="flex items-center gap-2 cursor-pointer select-none text-xs text-slate-700">
                        <input
                          type="checkbox"
                          checked={line.driver_required}
                          onChange={(e) => updateLine(idx, { driver_required: e.target.checked })}
                          className="rounded border-slate-300 text-brand-700 focus:ring-brand-500"
                        />
                        Driver Required
                      </label>
                    </div>
                  </div>

                  <div className="flex justify-end pb-2 lg:col-span-1">
                    <button
                      type="button"
                      disabled={lines.length <= 1}
                      onClick={() => removeLine(idx)}
                      className="text-slate-400 hover:text-rose-600 disabled:opacity-30 p-1"
                    >
                      <Trash2 size={16} />
                    </button>
                  </div>
                </div>
              ))}
            </div>
          </CardBody>
        </Card>

        {/* References & Instructions */}
        <Card>
          <CardHeader title="References & Operational Instructions" subtitle="Customer PO/reference, cargo details, and handling notes." />
          <CardBody className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            <Field label="Customer Reference / PO #" error={errors.customer_reference}>
              <Input
                placeholder="e.g. PO-84920"
                value={customerReference}
                onChange={(e) => { setCustomerReference(e.target.value); setIsDirty(true); }}
              />
            </Field>

            <Field label="Requesting Department" error={errors.requesting_department}>
              <Input
                placeholder="e.g. Logistics Ops"
                value={requestingDepartment}
                onChange={(e) => { setRequestingDepartment(e.target.value); setIsDirty(true); }}
              />
            </Field>

            <Field label="Loading Information" error={errors.loading_information}>
              <Textarea
                rows={2}
                placeholder="Gate #, contact at origin, loading bay requirements..."
                value={loadingInfo}
                onChange={(e) => { setLoadingInfo(e.target.value); setIsDirty(true); }}
              />
            </Field>

            <Field label="Unloading Information" error={errors.unloading_information}>
              <Textarea
                rows={2}
                placeholder="Delivery window, receiver phone, warehouse bay..."
                value={unloadingInfo}
                onChange={(e) => { setUnloadingInfo(e.target.value); setIsDirty(true); }}
              />
            </Field>

            <div className="sm:col-span-2">
              <Field label="Special Instructions" error={errors.special_instructions}>
                <Textarea
                  rows={2}
                  placeholder="Temperature constraints, lashings, PPE requirements, etc."
                  value={specialInstructions}
                  onChange={(e) => { setSpecialInstructions(e.target.value); setIsDirty(true); }}
                />
              </Field>
            </div>
          </CardBody>
        </Card>
      </div>

      {/* Inline Create Modals */}
      <NewCustomerModal
        open={showNewCustomer}
        onClose={() => setShowNewCustomer(false)}
        onCreated={(cust) => {
          setCustomers((prev) => [...prev, cust as any]);
          setCustomerId(cust.id);
          setIsDirty(true);
        }}
      />

      <NewLocationModal
        open={showNewLocation}
        cities={cities}
        companyId={companyId}
        onClose={() => setShowNewLocation(false)}
        onCreated={handleLocationCreated}
      />

      <NewRouteModal
        open={showNewRoute}
        locations={locations}
        companyId={companyId}
        onClose={() => setShowNewRoute(false)}
        onCreated={handleRouteCreated}
      />
    </div>
  );
}
