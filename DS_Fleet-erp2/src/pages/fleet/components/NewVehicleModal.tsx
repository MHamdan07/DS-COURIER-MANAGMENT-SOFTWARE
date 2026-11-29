import { useEffect, useMemo, useState, type FormEvent } from 'react';
import { Modal } from '@/components/ui/Modal';
import { Button } from '@/components/ui/Button';
import { Field, Input, Select } from '@/components/ui/Field';
import { useToast } from '@/components/ui/Toast';
import { useAuth } from '@/lib/auth';
import { useBranches } from '@/lib/useBranches';
import {
  masterdataApi,
  extractResults,
  type Vehicle,
  type VehicleType,
  type TrackerDevice,
  type VendorLookupItem,
} from '@/lib/masterdataApi';
import { extractFieldErrors } from '@/lib/errorUtils';

interface VehicleModalProps {
  open: boolean;
  onClose: () => void;
  onSaved: (v: Vehicle) => void;
  vehicle?: Vehicle | null;
}

export function VehicleModal({ open, onClose, onSaved, vehicle }: VehicleModalProps) {
  const { user } = useAuth();
  const toast = useToast();
  const [submitting, setSubmitting] = useState(false);
  const [errors, setErrors] = useState<Record<string, string>>({});

  const [vehicleTypes, setVehicleTypes] = useState<VehicleType[]>([]);
  const [trackerDevices, setTrackerDevices] = useState<TrackerDevice[]>([]);
  const [otherVehicles, setOtherVehicles] = useState<Vehicle[]>([]);
  const [rentalVendors, setRentalVendors] = useState<VendorLookupItem[]>([]);

  const derivedCompanyId = vehicle?.company || user?.companies?.[0]?.id || '';
  const { branches, defaultBranchId } = useBranches(derivedCompanyId || undefined);

  // Form values
  const [unitNo, setUnitNo] = useState('');
  const [regNo, setRegNo] = useState('');
  const [vehicleTypeId, setVehicleTypeId] = useState('');
  const [branchId, setBranchId] = useState('');
  const [companyId, setCompanyId] = useState('');
  const [manufacturer, setManufacturer] = useState('');
  const [model, setModel] = useState('');
  const [year, setYear] = useState<string>('');
  const [capacity, setCapacity] = useState('');
  const [engineNo, setEngineNo] = useState('');
  const [fuelType, setFuelType] = useState('diesel');
  const [ownershipStatus, setOwnershipStatus] = useState<'owned' | 'leased' | 'rented'>('owned');
  const [ownerVendorId, setOwnerVendorId] = useState('');
  const [monthlyRent, setMonthlyRent] = useState('');
  const [trackerDeviceId, setTrackerDeviceId] = useState('');
  const [odometer, setOdometer] = useState('0');

  // Baseline for dirty tracking
  const [initialSnapshot, setInitialSnapshot] = useState<string>('');

  useEffect(() => {
    if (!open) return;

    // Load vehicle types
    void masterdataApi.vehicleTypes.list().then((res) => {
      const types = extractResults(res);
      setVehicleTypes(types);
      if (!vehicle && types.length > 0 && !vehicleTypeId) {
        setVehicleTypeId(types[0].id);
      }
    });

    // Load branches — now handled by useBranches hook above

    // Load tracker devices
    void masterdataApi.trackerDevices.list().then((res) => {
      setTrackerDevices(extractResults(res));
    }).catch(() => {});

    // Load other vehicles to find assigned tracker devices
    void masterdataApi.vehicles.list({ page_size: 500 }).then((res) => {
      setOtherVehicles(extractResults(res));
    }).catch(() => {});

    // Load rental vendors
    void masterdataApi.vendors.lookup({ vendor_type: 'rental' }).then((res) => {
      const allVendors = extractResults(res);
      const filtered = allVendors.filter((v) => !v.vendor_type || v.vendor_type === 'rental');
      setRentalVendors(filtered.length > 0 ? filtered : allVendors);
    }).catch(() => {});

    const initUnitNo = vehicle?.unit_no || '';
    const initRegNo = vehicle?.registration_no || '';
    const initVehicleTypeId = vehicle?.vehicle_type || '';
    const initBranchId = vehicle?.home_branch || user?.branches[0]?.id || '';
    const initCompanyId = vehicle?.company || user?.companies[0]?.id || '';
    const initManufacturer = vehicle?.manufacturer || '';
    const initModel = vehicle?.model || '';
    const initYear = vehicle?.year ? String(vehicle.year) : '';
    const initCapacity = vehicle?.capacity ? String(vehicle.capacity) : '';
    const initEngineNo = vehicle?.engine_no || '';
    const initFuelType = (vehicle?.fuel_type as string) || 'diesel';
    const initOwnership = (vehicle?.ownership_status as 'owned' | 'leased' | 'rented') || 'owned';
    const initOwnerVendor = vehicle?.owner_vendor || '';
    const initMonthlyRent = vehicle?.monthly_rent ? String(vehicle.monthly_rent) : '';
    const initTrackerDevice = vehicle?.tracker_device || '';
    const initOdometer = vehicle?.current_odometer_km || '0';

    setUnitNo(initUnitNo);
    setRegNo(initRegNo);
    setVehicleTypeId(initVehicleTypeId);
    setBranchId(initBranchId || defaultBranchId);
    setCompanyId(initCompanyId);
    setManufacturer(initManufacturer);
    setModel(initModel);
    setYear(initYear);
    setCapacity(initCapacity);
    setEngineNo(initEngineNo);
    setFuelType(initFuelType);
    setOwnershipStatus(initOwnership);
    setOwnerVendorId(initOwnerVendor);
    setMonthlyRent(initMonthlyRent);
    setTrackerDeviceId(initTrackerDevice);
    setOdometer(initOdometer);
    setErrors({});

    setInitialSnapshot(
      JSON.stringify({
        unitNo: initUnitNo,
        regNo: initRegNo,
        vehicleTypeId: initVehicleTypeId,
        branchId: initBranchId,
        manufacturer: initManufacturer,
        model: initModel,
        year: initYear,
        capacity: initCapacity,
        engineNo: initEngineNo,
        fuelType: initFuelType,
        ownershipStatus: initOwnership,
        ownerVendorId: initOwnerVendor,
        monthlyRent: initMonthlyRent,
        trackerDeviceId: initTrackerDevice,
        odometer: initOdometer,
      })
    );
  }, [open, vehicle, user]);

  // Selected vehicle type category check (trailer or container)
  const selectedType = vehicleTypes.find((t) => t.id === vehicleTypeId);
  const isTrailerOrContainer = selectedType?.category === 'trailer' || selectedType?.category === 'container';

  // Available tracker devices: unassigned devices (plus current vehicle's device if editing)
  const availableTrackerDevices = useMemo(() => {
    const assignedIds = new Set(
      otherVehicles
        .filter((v) => v.tracker_device && v.id !== vehicle?.id)
        .map((v) => v.tracker_device),
    );
    return trackerDevices.filter((d) => !assignedIds.has(d.id));
  }, [trackerDevices, otherVehicles, vehicle]);

  // Dirty check
  const isDirty = useMemo(() => {
    if (!initialSnapshot) return false;
    const current = JSON.stringify({
      unitNo,
      regNo,
      vehicleTypeId,
      branchId,
      manufacturer,
      model,
      year,
      capacity,
      engineNo,
      fuelType,
      ownershipStatus,
      ownerVendorId,
      monthlyRent,
      trackerDeviceId,
      odometer,
    });
    return current !== initialSnapshot;
  }, [
    unitNo,
    regNo,
    vehicleTypeId,
    branchId,
    manufacturer,
    model,
    year,
    capacity,
    engineNo,
    fuelType,
    ownershipStatus,
    ownerVendorId,
    monthlyRent,
    trackerDeviceId,
    odometer,
    initialSnapshot,
  ]);

  const handleCancel = () => {
    if (isDirty && !window.confirm('Discard changes?')) {
      return;
    }
    onClose();
  };

  async function onSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const newErrors: Record<string, string> = {};

    if (!unitNo.trim()) newErrors.unit_no = 'Unit number is required';
    if (!regNo.trim()) newErrors.registration_no = 'Registration is required';
    if (!vehicleTypeId) newErrors.vehicle_type = 'Select vehicle type';
    const effectiveBranch = branchId || branches[0]?.id;
    if (!effectiveBranch) newErrors.home_branch = 'Select home branch';
    const effectiveCompany = companyId || user?.companies[0]?.id;
    if (!effectiveCompany) newErrors.company = 'Company is required';

    if (ownershipStatus === 'leased' || ownershipStatus === 'rented') {
      if (!ownerVendorId) {
        newErrors.owner_vendor = 'Rental vendor is required for leased or rented vehicles';
      }
      if (!monthlyRent.trim() || isNaN(parseFloat(monthlyRent)) || parseFloat(monthlyRent) < 0) {
        newErrors.monthly_rent = 'Valid monthly rent is required';
      }
    }

    if (Object.keys(newErrors).length > 0) {
      setErrors(newErrors);
      return;
    }

    setSubmitting(true);
    setErrors({});

    const payload: Record<string, any> = {
      company: effectiveCompany,
      home_branch: effectiveBranch,
      vehicle_type: vehicleTypeId,
      unit_no: unitNo.trim(),
      registration_no: regNo.trim(),
      manufacturer: manufacturer.trim() || null,
      model: model.trim() || null,
      year: year ? parseInt(year, 10) : null,
      capacity: capacity.trim() ? parseFloat(capacity.trim()).toFixed(2) : null,
      fuel_type: isTrailerOrContainer ? null : (fuelType || null),
      engine_no: isTrailerOrContainer ? null : (engineNo.trim() || null),
      ownership_status: ownershipStatus,
      owner_vendor: ownershipStatus === 'owned' ? null : (ownerVendorId || null),
      monthly_rent: ownershipStatus === 'owned' ? null : (monthlyRent ? parseFloat(monthlyRent).toFixed(2) : null),
      tracker_device: trackerDeviceId || null,
      current_odometer_km: odometer || '0',
    };

    try {
      let saved: Vehicle;
      if (vehicle) {
        saved = await masterdataApi.vehicles.update(vehicle.id, payload);
        toast({ type: 'success', title: 'Vehicle updated', description: saved.unit_no });
      } else {
        saved = await masterdataApi.vehicles.create(payload);
        toast({ type: 'success', title: 'Vehicle added', description: saved.unit_no });
      }
      onSaved(saved);
      onClose();
    } catch (err) {
      const fieldErrors = extractFieldErrors(err);
      if (Object.keys(fieldErrors).length > 0) {
        setErrors(fieldErrors);
      } else {
        toast({
          type: 'error',
          title: vehicle ? 'Could not update vehicle' : 'Could not add vehicle',
          description: err instanceof Error ? err.message : 'Please check your inputs.',
        });
      }
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <Modal
      open={open}
      onClose={handleCancel}
      dirty={isDirty}
      title={vehicle ? `Edit Vehicle — ${vehicle.unit_no}` : 'New Vehicle'}
      subtitle={vehicle ? 'Update fleet specifications and home branch.' : 'Add a vehicle to the active fleet roster.'}
      size="lg"
    >
      <form id="vehicle-form" onSubmit={onSubmit} className="space-y-4" noValidate>
        {/* Unit & Plate */}
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
          <Field label="Unit Number" required error={errors.unit_no}>
            <Input
              value={unitNo}
              onChange={(e) => setUnitNo(e.target.value)}
              placeholder="e.g. TRK-101"
              error={!!errors.unit_no}
            />
          </Field>
          <Field label="Registration / Plate" required error={errors.registration_no}>
            <Input
              value={regNo}
              onChange={(e) => setRegNo(e.target.value)}
              placeholder="e.g. DXB A 44219"
              error={!!errors.registration_no}
            />
          </Field>
        </div>

        {/* Type & Branch */}
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
          <Field label="Vehicle Type" required error={errors.vehicle_type}>
            <Select
              value={vehicleTypeId}
              onChange={(e) => setVehicleTypeId(e.target.value)}
              options={vehicleTypes.map((t) => ({
                label: `${t.name} (${t.code}) — ${t.category.toUpperCase()}`,
                value: t.id,
              }))}
              placeholder="Select vehicle type"
            />
          </Field>
          <Field label="Home Branch" required error={errors.home_branch}>
            <Select
              value={branchId || branches[0]?.id || ''}
              onChange={(e) => setBranchId(e.target.value)}
              options={branches.map((b) => ({ label: `${b.name} (${b.code})`, value: b.id }))}
              placeholder="Select branch"
            />
          </Field>
        </div>

        {/* Specs: Make, Model, Year, Capacity */}
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-4">
          <Field label="Make / Manufacturer" error={errors.manufacturer}>
            <Input
              value={manufacturer}
              onChange={(e) => setManufacturer(e.target.value)}
              placeholder="e.g. Mercedes"
            />
          </Field>
          <Field label="Model" error={errors.model}>
            <Input
              value={model}
              onChange={(e) => setModel(e.target.value)}
              placeholder="e.g. Actros 3340"
            />
          </Field>
          <Field label="Year" error={errors.year}>
            <Input
              type="number"
              value={year}
              onChange={(e) => setYear(e.target.value)}
              placeholder="2024"
            />
          </Field>
          <Field label="Capacity (Tons)" error={errors.capacity}>
            <Input
              type="number"
              step="0.01"
              value={capacity}
              onChange={(e) => setCapacity(e.target.value)}
              placeholder="e.g. 30.00"
            />
          </Field>
        </div>

        {/* Powertrain: Fuel Type & Engine Number (Hidden for trailers & containers) */}
        {!isTrailerOrContainer && (
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            <Field label="Fuel Type" error={errors.fuel_type}>
              <Select
                value={fuelType}
                onChange={(e) => setFuelType(e.target.value)}
                options={[
                  { label: 'Diesel', value: 'diesel' },
                  { label: 'Petrol', value: 'petrol' },
                  { label: 'Electric', value: 'electric' },
                  { label: 'CNG', value: 'cng' },
                  { label: 'Other', value: 'other' },
                ]}
              />
            </Field>
            <Field label="Engine Number" error={errors.engine_no}>
              <Input
                value={engineNo}
                onChange={(e) => setEngineNo(e.target.value)}
                placeholder="e.g. ENG-882390"
              />
            </Field>
          </div>
        )}

        {/* Ownership & Odometer */}
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
          <Field label="Ownership Status" required error={errors.ownership_status}>
            <Select
              value={ownershipStatus}
              onChange={(e) => setOwnershipStatus(e.target.value as any)}
              options={[
                { label: 'Company Owned', value: 'owned' },
                { label: 'Leased', value: 'leased' },
                { label: 'Rented', value: 'rented' },
              ]}
            />
          </Field>
          <Field
            label="Odometer (km)"
            hint={vehicle ? 'Read-only during edit. Use "Update Odometer" to record readings with reason.' : undefined}
            error={errors.current_odometer_km}
          >
            <Input
              type="number"
              value={odometer}
              readOnly={Boolean(vehicle)}
              className={vehicle ? 'bg-slate-100 text-slate-500 cursor-not-allowed' : undefined}
              onChange={(e) => !vehicle && setOdometer(e.target.value)}
            />
          </Field>
        </div>

        {/* Rental Vendor & Monthly Rent (Only for Leased or Rented) */}
        {ownershipStatus !== 'owned' && (
          <div className="grid grid-cols-1 gap-4 rounded-xl border border-amber-200 bg-amber-50/40 p-4 sm:grid-cols-2">
            <Field label="Rental Vendor / Owner" required error={errors.owner_vendor}>
              <Select
                value={ownerVendorId}
                onChange={(e) => setOwnerVendorId(e.target.value)}
                options={[
                  { label: 'Select rental vendor', value: '' },
                  ...rentalVendors.map((v) => ({
                    label: `${v.name} (${v.vendor_code})`,
                    value: v.id,
                  })),
                ]}
                placeholder="Select rental vendor"
              />
            </Field>
            <Field label="Monthly Rent" required error={errors.monthly_rent}>
              <Input
                type="number"
                step="0.01"
                value={monthlyRent}
                onChange={(e) => setMonthlyRent(e.target.value)}
                placeholder="e.g. 4500.00"
              />
            </Field>
          </div>
        )}

        {/* Tracker Device */}
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
          <Field label="Tracker Device (GPS/Telematics)" error={errors.tracker_device}>
            <Select
              value={trackerDeviceId}
              onChange={(e) => setTrackerDeviceId(e.target.value)}
              options={[
                { label: 'No Tracker Assigned', value: '' },
                ...availableTrackerDevices.map((d) => ({
                  label: `${d.device_id}${d.provider ? ` (${d.provider})` : ''}`,
                  value: d.id,
                })),
              ]}
            />
          </Field>
        </div>

        <div className="mt-6 flex justify-end gap-2 border-t border-slate-100 pt-3">
          <Button variant="secondary" type="button" onClick={handleCancel}>
            Cancel
          </Button>
          <Button form="vehicle-form" type="submit" loading={submitting}>
            {vehicle ? 'Save Changes' : 'Add Vehicle'}
          </Button>
        </div>
      </form>
    </Modal>
  );
}

export { VehicleModal as NewVehicleModal };
