import { useEffect, useMemo, useState } from 'react';
import { Plus, MapPin, Navigation, Edit2, ChevronLeft, ChevronRight } from 'lucide-react';
import { PageHeader } from '@/components/layout/PageHeader';
import { Toolbar } from '@/components/ui/Toolbar';
import { SearchInput } from '@/components/ui/SearchInput';
import { Select, Field, Input } from '@/components/ui/Field';
import { Button } from '@/components/ui/Button';
import { Card, CardBody } from '@/components/ui/Card';
import { Badge } from '@/components/ui/Badge';
import { Tabs } from '@/components/ui/Tabs';
import { DataTable, type Column } from '@/components/ui/DataTable';
import { Modal } from '@/components/ui/Modal';
import { useToast } from '@/components/ui/Toast';
import { useAuth } from '@/lib/auth';
import {
  masterdataApi,
  extractResults,
  extractCount,
  type Location,
  type Route,
  type City,
} from '@/lib/masterdataApi';
import { extractFieldErrors } from '@/lib/errorUtils';

function formatLocationCategory(locationType?: string, otherLocationType?: string | null): string {
  if (locationType === 'other') {
    return otherLocationType ? `Other – ${otherLocationType}` : 'Other';
  }
  return locationType ? locationType.replace(/_/g, ' ') : '';
}

export function LocationsRoutesPage() {
  const { can, user } = useAuth();
  const toast = useToast();

  const [activeTab, setActiveTab] = useState<'locations' | 'routes'>('locations');
  const [visitedTabs, setVisitedTabs] = useState<Set<string>>(() => new Set(['locations']));
  useEffect(() => {
    setVisitedTabs((prev) => (prev.has(activeTab) ? prev : new Set(prev).add(activeTab)));
  }, [activeTab]);

  // Locations state
  const [locations, setLocations] = useState<Location[]>([]);
  const [locTotal, setLocTotal] = useState(0);
  const [locPage, setLocPage] = useState(1);
  const [locSearch, setLocSearch] = useState('');
  const [locType, setLocType] = useState('');
  const [locLoading, setLocLoading] = useState(true);

  // Routes state
  const [routes, setRoutes] = useState<Route[]>([]);
  const [routeTotal, setRouteTotal] = useState(0);
  const [routePage, setRoutePage] = useState(1);
  const [routeSearch, setRouteSearch] = useState('');
  const [routeLoading, setRouteLoading] = useState(true);

  // Cities for dropdown
  const [cities, setCities] = useState<City[]>([]);

  // Location Modal
  const [showLocModal, setShowLocModal] = useState(false);
  const [editingLoc, setEditingLoc] = useState<Location | null>(null);
  const [locName, setLocName] = useState('');
  const [locCode, setLocCode] = useState('');
  const [locTypeChoice, setLocTypeChoice] = useState('depot');
  const [locOtherType, setLocOtherType] = useState('');
  const [locCityId, setLocCityId] = useState('');
  const [locAddress, setLocAddress] = useState('');
  const [locSubmitting, setLocSubmitting] = useState(false);
  const [locErrors, setLocErrors] = useState<Record<string, string>>({});
  const [locSnapshot, setLocSnapshot] = useState('');

  // Route Modal
  const [showRouteModal, setShowRouteModal] = useState(false);
  const [editingRoute, setEditingRoute] = useState<Route | null>(null);
  const [routeCode, setRouteCode] = useState('');
  const [routeName, setRouteName] = useState('');
  const [originId, setOriginId] = useState('');
  const [destId, setDestId] = useState('');
  const [stdKm, setStdKm] = useState('');
  const [stdHours, setStdHours] = useState('');
  const [routeSubmitting, setRouteSubmitting] = useState(false);
  const [routeErrors, setRouteErrors] = useState<Record<string, string>>({});
  const [routeSnapshot, setRouteSnapshot] = useState('');

  const pageSize = 15;
  const companyId = user?.companies[0]?.id || '';

  const loadLocations = (_signal?: AbortSignal) => {
    setLocLoading(true);
    masterdataApi.locations
      .list({
        page: locPage,
        page_size: pageSize,
        search: locSearch || undefined,
        location_type: locType || undefined,
      })
      .then((res) => {
        setLocations(extractResults(res));
        setLocTotal(extractCount(res));
      })
      .catch(() => {})
      .finally(() => setLocLoading(false));
  };

  const loadRoutes = (_signal?: AbortSignal) => {
    setRouteLoading(true);
    masterdataApi.routes
      .list({
        page: routePage,
        page_size: pageSize,
        search: routeSearch || undefined,
      })
      .then((res) => {
        setRoutes(extractResults(res));
        setRouteTotal(extractCount(res));
      })
      .catch(() => {})
      .finally(() => setRouteLoading(false));
  };

  useEffect(() => {
    masterdataApi.cities.list().then((res) => setCities(extractResults(res))).catch(() => {});
  }, []);

  useEffect(() => {
    const ctrl = new AbortController();
    if (activeTab === 'locations') {
      loadLocations(ctrl.signal);
    } else {
      loadRoutes(ctrl.signal);
    }
    return () => ctrl.abort();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [activeTab, locPage, locSearch, locType, routePage, routeSearch]);

  const openNewLocation = () => {
    setEditingLoc(null);
    setLocName('');
    setLocCode('');
    setLocTypeChoice('depot');
    setLocOtherType('');
    const initCity = cities[0]?.id || '';
    setLocCityId(initCity);
    setLocAddress('');
    setLocErrors({});
    setLocSnapshot(JSON.stringify({ code: '', name: '', type: 'depot', city: initCity, address: '' }));
    setShowLocModal(true);
  };

  const openEditLocation = (loc: Location) => {
    setEditingLoc(loc);
    setLocName(loc.name);
    setLocCode(loc.code || '');
    const initType = (loc.location_type as string) || 'depot';
    setLocOtherType(loc.other_location_type || '');
    setLocTypeChoice(initType);
    const initCity = loc.city || '';
    setLocCityId(initCity);
    const initAddress = loc.address || '';
    setLocAddress(initAddress);
    setLocErrors({});
    setLocSnapshot(JSON.stringify({ code: loc.code || '', name: loc.name, type: initType, city: initCity, address: initAddress }));
    setShowLocModal(true);
  };

  const isLocDirty = useMemo(() => {
    if (!locSnapshot) return false;
    const current = JSON.stringify({ code: locCode, name: locName, type: locTypeChoice, city: locCityId, address: locAddress });
    return current !== locSnapshot;
  }, [locCode, locName, locTypeChoice, locCityId, locAddress, locSnapshot]);

  const handleCloseLocModal = () => {
    if (isLocDirty && !window.confirm('Discard changes?')) return;
    setShowLocModal(false);
  };

  const handleSaveLocation = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!locName.trim()) {
      setLocErrors({ name: 'Location name is required' });
      return;
    }

    setLocSubmitting(true);
    setLocErrors({});

    const payload = {
      company: companyId,
      name: locName.trim(),
      code: locCode.trim() || null,
      location_type: locTypeChoice as any,
      other_location_type: locTypeChoice === 'other' ? locOtherType.trim() : null,
      city: locCityId || null,
      address: locAddress.trim() || null,
    };

    try {
      if (editingLoc) {
        await masterdataApi.locations.update(editingLoc.id, payload);
        toast({ type: 'success', title: 'Location updated' });
      } else {
        await masterdataApi.locations.create(payload);
        toast({ type: 'success', title: 'Location added' });
      }
      setShowLocModal(false);
      loadLocations();
    } catch (err) {
      const fieldErrors = extractFieldErrors(err);
      if (Object.keys(fieldErrors).length > 0) {
        setLocErrors(fieldErrors);
      } else {
        toast({ type: 'error', title: 'Action failed', description: err instanceof Error ? err.message : '' });
      }
    } finally {
      setLocSubmitting(false);
    }
  };

  const openNewRoute = () => {
    setEditingRoute(null);
    const initCode = `RT-${Math.floor(100 + Math.random() * 900)}`;
    const initOrigin = locations[0]?.id || '';
    const initDest = locations[1]?.id || locations[0]?.id || '';
    setRouteCode(initCode);
    setRouteName('');
    setOriginId(initOrigin);
    setDestId(initDest);
    setStdKm('');
    setStdHours('');
    setRouteErrors({});
    setRouteSnapshot(JSON.stringify({ code: initCode, name: '', origin: initOrigin, dest: initDest, km: '', hours: '' }));
    setShowRouteModal(true);
  };

  const openEditRoute = (r: Route) => {
    setEditingRoute(r);
    setRouteCode(r.route_code);
    setRouteName(r.name);
    setOriginId(r.origin_location);
    setDestId(r.destination_location);
    const initKm = r.standard_distance_km ? String(r.standard_distance_km) : '';
    const initHours = r.standard_duration_hours ? String(r.standard_duration_hours) : '';
    setStdKm(initKm);
    setStdHours(initHours);
    setRouteErrors({});
    setRouteSnapshot(JSON.stringify({ code: r.route_code, name: r.name, origin: r.origin_location, dest: r.destination_location, km: initKm, hours: initHours }));
    setShowRouteModal(true);
  };

  const isRouteDirty = useMemo(() => {
    if (!routeSnapshot) return false;
    const current = JSON.stringify({ code: routeCode, name: routeName, origin: originId, dest: destId, km: stdKm, hours: stdHours });
    return current !== routeSnapshot;
  }, [routeCode, routeName, originId, destId, stdKm, stdHours, routeSnapshot]);

  const handleCloseRouteModal = () => {
    if (isRouteDirty && !window.confirm('Discard changes?')) return;
    setShowRouteModal(false);
  };

  const handleSaveRoute = async (e: React.FormEvent) => {
    e.preventDefault();
    const newErrors: Record<string, string> = {};
    if (!routeCode.trim()) newErrors.route_code = 'Route code is required';
    if (!routeName.trim()) newErrors.name = 'Route name is required';
    if (!originId) newErrors.origin_location = 'Origin location is required';
    if (!destId) newErrors.destination_location = 'Destination location is required';
    if (originId && destId && originId === destId) {
      newErrors.destination_location = 'Destination must be different from origin';
    }

    if (Object.keys(newErrors).length > 0) {
      setRouteErrors(newErrors);
      return;
    }

    setRouteSubmitting(true);
    setRouteErrors({});

    const payload = {
      company: companyId,
      route_code: routeCode.trim(),
      name: routeName.trim(),
      origin_location: originId,
      destination_location: destId,
      standard_distance_km: stdKm ? stdKm.trim() : null,
      standard_duration_hours: stdHours ? stdHours.trim() : null,
    };

    try {
      if (editingRoute) {
        await masterdataApi.routes.update(editingRoute.id, payload);
        toast({ type: 'success', title: 'Route updated' });
      } else {
        await masterdataApi.routes.create(payload);
        toast({ type: 'success', title: 'Route established' });
      }
      setShowRouteModal(false);
      loadRoutes();
    } catch (err) {
      const fieldErrors = extractFieldErrors(err);
      if (Object.keys(fieldErrors).length > 0) {
        setRouteErrors(fieldErrors);
      } else {
        toast({ type: 'error', title: 'Action failed', description: err instanceof Error ? err.message : '' });
      }
    } finally {
      setRouteSubmitting(false);
    }
  };

  const locationColumns: Column<Location>[] = [
    {
      key: 'name',
      header: 'Location',
      render: (l) => (
        <div className="flex items-center gap-2.5">
          <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-teal-50 text-teal-700">
            <MapPin size={16} />
          </span>
          <div>
            <div className="flex items-center gap-2">
              <p className="font-semibold text-brand-950">{l.name}</p>
              {l.code && (
                <span className="font-mono text-[11px] px-1.5 py-0.5 rounded bg-slate-100 text-slate-700 font-semibold">
                  {l.code}
                </span>
              )}
            </div>
            <p className="text-xs text-slate-400">{formatLocationCategory(l.location_type, l.other_location_type)}</p>
          </div>
        </div>
      ),
    },
    {
      key: 'type',
      header: 'Category',
      render: (l) => <Badge tone="brand">{formatLocationCategory(l.location_type, l.other_location_type)}</Badge>,
    },
    {
      key: 'address',
      header: 'Address / Area',
      render: (l) => <span className="text-xs text-slate-600 truncate max-w-xs block">{l.address || '—'}</span>,
    },
    {
      key: 'actions',
      header: '',
      align: 'right',
      render: (l) =>
        can('locations:write') ? (
          <Button
            variant="ghost"
            size="xs"
            icon={Edit2}
            onClick={(e) => {
              e.stopPropagation();
              openEditLocation(l);
            }}
          />
        ) : null,
    },
  ];

  const routeColumns: Column<Route>[] = [
    {
      key: 'code',
      header: 'Route Code',
      render: (r) => (
        <div className="flex items-center gap-2">
          <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-sky-50 text-sky-700">
            <Navigation size={16} />
          </span>
          <div>
            <p className="font-mono font-semibold text-brand-950">{r.route_code}</p>
            <p className="text-xs text-slate-500">{r.name}</p>
          </div>
        </div>
      ),
    },
    {
      key: 'origin',
      header: 'Origin',
      render: (r) => <span className="font-medium text-slate-800">{r.origin_name}</span>,
    },
    {
      key: 'destination',
      header: 'Destination',
      render: (r) => <span className="font-medium text-slate-800">{r.destination_name}</span>,
    },
    {
      key: 'km',
      header: 'Standard Distance',
      align: 'right',
      render: (r) => (
        <span className="font-medium text-slate-700">
          {r.standard_distance_km ? `${Number(r.standard_distance_km).toLocaleString()} km` : '—'}
        </span>
      ),
    },
    {
      key: 'hours',
      header: 'Standard Transit',
      align: 'right',
      render: (r) => (
        <span className="text-slate-600">
          {r.standard_duration_hours ? `${r.standard_duration_hours} hrs` : '—'}
        </span>
      ),
    },
    {
      key: 'actions',
      header: '',
      align: 'right',
      render: (r) =>
        can('locations:write') ? (
          <Button
            variant="ghost"
            size="xs"
            icon={Edit2}
            onClick={(e) => {
              e.stopPropagation();
              openEditRoute(r);
            }}
          />
        ) : null,
    },
  ];

  return (
    <div>
      <PageHeader
        title="Locations & Transport Routes"
        description="Geographic nodes, loading terminals, warehouses, and standard distance/transit corridors."
        breadcrumbs={[{ label: 'Master Data' }, { label: 'Locations & Routes' }]}
        actions={
          can('locations:write') ? (
            <div className="flex items-center gap-2">
              {activeTab === 'locations' ? (
                <Button variant="primary" size="sm" icon={Plus} onClick={openNewLocation}>
                  Add Location
                </Button>
              ) : (
                <Button variant="primary" size="sm" icon={Plus} onClick={openNewRoute}>
                  Create Route
                </Button>
              )}
            </div>
          ) : undefined
        }
      />

      <Card className="mb-5">
        <Tabs
          className="px-5 pt-3"
          value={activeTab}
          onChange={(t) => setActiveTab(t as any)}
          tabs={[
            { id: 'locations', label: 'Locations & Terminals', count: locTotal, loading: locLoading },
            { id: 'routes', label: 'Freight Lanes & Routes', count: routeTotal, loading: routeLoading },
          ]}
        />

        {visitedTabs.has('locations') && (
        <div className={activeTab === 'locations' ? undefined : 'hidden'}>
          <CardBody className="p-0">
            <Toolbar className="border-b border-slate-100">
              <SearchInput
                value={locSearch}
                onChange={(v) => {
                  setLocSearch(v);
                  setLocPage(1);
                }}
                placeholder="Search location name..."
                className="sm:max-w-xs"
              />
              <Select
                value={locType}
                onChange={(e) => {
                  setLocType(e.target.value);
                  setLocPage(1);
                }}
                options={[
                  { label: 'Company Depot', value: 'depot' },
                  { label: 'Warehouse', value: 'warehouse' },
                  { label: 'Customer Site', value: 'customer_site' },
                  { label: 'Customer Address', value: 'customer_address' },
                  { label: 'Pickup Location', value: 'pickup' },
                  { label: 'Delivery Location', value: 'delivery' },
                  { label: 'Workshop', value: 'workshop' },
                  { label: 'Fuel Station', value: 'fuel_station' },
                  { label: 'Seaport', value: 'seaport' },
                  { label: 'Dry Port', value: 'dry_port' },
                  { label: 'Other', value: 'other' },
                ]}
                placeholder="All Types"
                className="sm:w-44"
              />
            </Toolbar>

            <DataTable
              columns={locationColumns}
              data={locations}
              keyField={(l) => l.id}
              loading={locLoading}
              emptyTitle="No locations registered"
              emptyDescription="Add operational locations, shipping ports, or distribution depots."
            />

            {locTotal > pageSize && (
              <div className="flex items-center justify-between border-t border-slate-100 px-4 py-3 text-xs text-slate-500">
                <span>Total {locTotal} locations</span>
                <div className="flex items-center gap-2">
                  <Button
                    variant="outline"
                    size="xs"
                    icon={ChevronLeft}
                    disabled={locPage <= 1}
                    onClick={() => setLocPage((p) => Math.max(1, p - 1))}
                  >
                    Previous
                  </Button>
                  <span>Page {locPage}</span>
                  <Button
                    variant="outline"
                    size="xs"
                    icon={ChevronRight}
                    disabled={locPage * pageSize >= locTotal}
                    onClick={() => setLocPage((p) => p + 1)}
                  >
                    Next
                  </Button>
                </div>
              </div>
            )}
          </CardBody>
        </div>
        )}
        {visitedTabs.has('routes') && (
        <div className={activeTab === 'routes' ? undefined : 'hidden'}>
          <CardBody className="p-0">
            <Toolbar className="border-b border-slate-100">
              <SearchInput
                value={routeSearch}
                onChange={(v) => {
                  setRouteSearch(v);
                  setRoutePage(1);
                }}
                placeholder="Search route code or name..."
                className="sm:max-w-xs"
              />
            </Toolbar>

            <DataTable
              columns={routeColumns}
              data={routes}
              keyField={(r) => r.id}
              loading={routeLoading}
              emptyTitle="No routes defined"
              emptyDescription="Define origin-destination transit corridors with standard mileage and hours."
            />

            {routeTotal > pageSize && (
              <div className="flex items-center justify-between border-t border-slate-100 px-4 py-3 text-xs text-slate-500">
                <span>Total {routeTotal} routes</span>
                <div className="flex items-center gap-2">
                  <Button
                    variant="outline"
                    size="xs"
                    icon={ChevronLeft}
                    disabled={routePage <= 1}
                    onClick={() => setRoutePage((p) => Math.max(1, p - 1))}
                  >
                    Previous
                  </Button>
                  <span>Page {routePage}</span>
                  <Button
                    variant="outline"
                    size="xs"
                    icon={ChevronRight}
                    disabled={routePage * pageSize >= routeTotal}
                    onClick={() => setRoutePage((p) => p + 1)}
                  >
                    Next
                  </Button>
                </div>
              </div>
            )}
          </CardBody>
        </div>
        )}
      </Card>

      {/* Add / Edit Location Modal */}
      <Modal
        open={showLocModal}
        onClose={handleCloseLocModal}
        dirty={isLocDirty}
        title={editingLoc ? `Edit Location — ${editingLoc.name}` : 'New Location'}
        subtitle={editingLoc ? `Category: ${formatLocationCategory(editingLoc.location_type, editingLoc.other_location_type)}` : 'Specify facility type, name, and address details.'}
        size="md"
      >
        <form onSubmit={handleSaveLocation} className="space-y-4">
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            <Field label="Location Name" required error={locErrors.name}>
              <Input
                value={locName}
                onChange={(e) => setLocName(e.target.value)}
                placeholder="e.g. JAFZA Central Depot"
                error={!!locErrors.name}
              />
            </Field>

            <Field label="Location Code" error={locErrors.code}>
              <Input
                value={locCode}
                onChange={(e) => setLocCode(e.target.value.toUpperCase())}
                placeholder="e.g. LOC-DXB-01"
                error={!!locErrors.code}
              />
            </Field>
          </div>

          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            <Field label="Facility Category" required error={locErrors.location_type}>
              <Select
                value={locTypeChoice}
                onChange={(e) => setLocTypeChoice(e.target.value)}
                options={[
                  { label: 'Company Depot', value: 'depot' },
                  { label: 'Warehouse', value: 'warehouse' },
                  { label: 'Customer Site', value: 'customer_site' },
                  { label: 'Customer Address', value: 'customer_address' },
                  { label: 'Pickup Location', value: 'pickup' },
                  { label: 'Delivery Location', value: 'delivery' },
                  { label: 'Workshop', value: 'workshop' },
                  { label: 'Fuel Station', value: 'fuel_station' },
                  { label: 'Seaport', value: 'seaport' },
                  { label: 'Dry Port', value: 'dry_port' },
                  { label: 'Other', value: 'other' },
                ]}
              />
            </Field>

            {locTypeChoice === 'other' && (
              <Field label="Custom Location Type" required error={locErrors.other_location_type}>
                <Input
                  value={locOtherType}
                  onChange={(e) => setLocOtherType(e.target.value)}
                  placeholder="e.g. Border Terminal, Toll Plaza"
                />
              </Field>
            )}

            <Field label="City / Province" error={locErrors.city}>
              <Select
                value={locCityId}
                onChange={(e) => setLocCityId(e.target.value)}
                options={[
                  { label: 'Select City', value: '' },
                  ...cities.map((c) => ({ label: `${c.name} (${c.province})`, value: c.id })),
                ]}
              />
            </Field>
          </div>

          <Field label="Physical Address" error={locErrors.address}>
            <Input
              value={locAddress}
              onChange={(e) => setLocAddress(e.target.value)}
              placeholder="Street, Gate, Industrial Area..."
            />
          </Field>

          <div className="mt-6 flex justify-end gap-2 border-t border-slate-100 pt-3">
            <Button variant="secondary" type="button" onClick={handleCloseLocModal}>
              Cancel
            </Button>
            <Button type="submit" loading={locSubmitting}>
              {editingLoc ? 'Save Location' : 'Create Location'}
            </Button>
          </div>
        </form>
      </Modal>

      {/* Add / Edit Route Modal */}
      <Modal
        open={showRouteModal}
        onClose={handleCloseRouteModal}
        dirty={isRouteDirty}
        title={editingRoute ? 'Edit Route Corridor' : 'Establish New Route'}
        subtitle="Define origin, destination, and standard distance parameters."
        size="md"
      >
        <form onSubmit={handleSaveRoute} className="space-y-4">
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            <Field label="Route Code" required error={routeErrors.route_code}>
              <Input
                value={routeCode}
                onChange={(e) => setRouteCode(e.target.value)}
                placeholder="e.g. LHR-KHI-01"
                error={!!routeErrors.route_code}
              />
            </Field>
            <Field label="Route Description / Name" required error={routeErrors.name}>
              <Input
                value={routeName}
                onChange={(e) => setRouteName(e.target.value)}
                placeholder="e.g. Lahore to Karachi National Highway (N-5)"
                error={!!routeErrors.name}
              />
            </Field>
          </div>

          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            <Field label="Origin Location" required error={routeErrors.origin_location}>
              <Select
                value={originId}
                onChange={(e) => setOriginId(e.target.value)}
                options={locations.map((l) => ({ label: `${l.name} (${formatLocationCategory(l.location_type, l.other_location_type)})`, value: l.id }))}
                placeholder="Select origin"
              />
            </Field>
            <Field label="Destination Location" required error={routeErrors.destination_location}>
              <Select
                value={destId}
                onChange={(e) => setDestId(e.target.value)}
                options={locations.map((l) => ({ label: `${l.name} (${formatLocationCategory(l.location_type, l.other_location_type)})`, value: l.id }))}
                placeholder="Select destination"
              />
            </Field>
          </div>

          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            <Field label="Standard Distance (km)" error={routeErrors.standard_distance_km}>
              <Input
                type="number"
                step="any"
                value={stdKm}
                onChange={(e) => setStdKm(e.target.value)}
                placeholder="e.g. 140.5"
              />
            </Field>
            <Field label="Standard Transit (Hours)" error={routeErrors.standard_transit_hours}>
              <Input
                type="number"
                step="any"
                value={stdHours}
                onChange={(e) => setStdHours(e.target.value)}
                placeholder="e.g. 2.5"
              />
            </Field>
          </div>

          <div className="mt-6 flex justify-end gap-2 border-t border-slate-100 pt-3">
            <Button variant="secondary" type="button" onClick={handleCloseRouteModal}>
              Cancel
            </Button>
            <Button type="submit" loading={routeSubmitting}>
              {editingRoute ? 'Save Route' : 'Create Route'}
            </Button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
