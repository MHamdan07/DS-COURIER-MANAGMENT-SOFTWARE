import { useEffect, useMemo, useState, useCallback, useRef } from 'react';
import { Link } from 'react-router-dom';
import {
  MapContainer,
  TileLayer,
  Marker,
  Popup,
  Circle,
  Polygon,
  Polyline,
  useMap,
} from 'react-leaflet';
import L from 'leaflet';
import {
  RefreshCw,
  Search,
  Truck,
  MapPin,
  ExternalLink,
  Plus,
  Radio,
  Gauge,
  Power,
} from 'lucide-react';
import { PageHeader } from '@/components/layout/PageHeader';
import { Select, Field, Input } from '@/components/ui/Field';
import { Button } from '@/components/ui/Button';
import { Card } from '@/components/ui/Card';
import { Badge, StatusBadge } from '@/components/ui/Badge';
import { DataTable, type Column } from '@/components/ui/DataTable';
import { Modal } from '@/components/ui/Modal';
import { Tabs } from '@/components/ui/Tabs';
import { useToast } from '@/components/ui/Toast';
import { useAuth } from '@/lib/auth';
import { formatDate, formatDateTime } from '@/lib/utils';
import {
  trackingApi,
  type DeviceStatus,
  type Geofence,
  type GeofenceEvent,
  type RouteCorridorPoint,
} from '@/lib/trackingApi';
import { masterdataApi, type Location, type Route as MasterRoute } from '@/lib/masterdataApi';

// Helper component to programmatic fly to coordinates
function MapController({ center, zoom }: { center: [number, number] | null; zoom?: number }) {
  const map = useMap();
  useEffect(() => {
    if (center && center[0] && center[1]) {
      map.flyTo(center, zoom ?? 13, { duration: 1.2 });
    }
  }, [center, zoom, map]);
  return null;
}

type VehicleMapStatus = 'moving' | 'idle' | 'parked' | 'offline';

function getVehicleMapStatus(ds: DeviceStatus): VehicleMapStatus {
  if (ds.is_offline || ds.device_health === 'fault' || ds.device_health === 'warning') {
    return 'offline';
  }
  const speed = Number(ds.speed_kmh || 0);
  if (speed > 0 || ds.movement_status === 'moving') {
    return 'moving';
  }
  if (ds.ignition_on) {
    return 'idle';
  }
  return 'parked';
}

function createVehicleIcon(status: VehicleMapStatus) {
  const colors: Record<VehicleMapStatus, { bg: string; border: string }> = {
    moving: { bg: '#16a34a', border: '#ffffff' }, // Green
    idle: { bg: '#eab308', border: '#ffffff' },   // Yellow
    parked: { bg: '#64748b', border: '#ffffff' }, // Slate Gray
    offline: { bg: '#dc2626', border: '#ffffff' }, // Red
  };

  const c = colors[status] || colors.parked;

  const html = `
    <div style="position: relative; width: 34px; height: 34px; display: flex; align-items: center; justify-content: center;">
      ${status === 'moving' ? `<div style="position: absolute; width: 34px; height: 34px; border-radius: 50%; background-color: ${c.bg}; opacity: 0.35; animation: ping 1.5s cubic-bezier(0,0,0.2,1) infinite;"></div>` : ''}
      <div style="position: relative; width: 28px; height: 28px; border-radius: 50%; background-color: ${c.bg}; border: 2px solid ${c.border}; box-shadow: 0 2px 8px rgba(0,0,0,0.35); display: flex; align-items: center; justify-content: center;">
        <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="white" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round">
          <polygon points="12 2 19 21 12 17 5 21 12 2"></polygon>
        </svg>
      </div>
    </div>
  `;

  return L.divIcon({
    html,
    className: 'vehicle-marker-icon',
    iconSize: [34, 34],
    iconAnchor: [17, 17],
    popupAnchor: [0, -17],
  });
}

const DEFAULT_CENTER: [number, number] = [31.4504, 73.1350]; // Faisalabad, Pakistan

export function TrackingPage() {
  const { can, currentCompany, user } = useAuth();
  const toast = useToast();

  const [activeTab, setActiveTab] = useState<'map' | 'geofences' | 'corridors'>('map');
  const [deviceStatuses, setDeviceStatuses] = useState<DeviceStatus[]>([]);
  const [loading, setLoading] = useState(false);
  const [autoRefresh, setAutoRefresh] = useState(true);
  const [selectedVehicleId, setSelectedVehicleId] = useState<string | null>(null);
  const [flyToCoords, setFlyToCoords] = useState<[number, number] | null>(null);

  // Filters for map sidebar
  const [searchQuery, setSearchQuery] = useState('');
  const [statusFilter, setStatusFilter] = useState<'all' | VehicleMapStatus>('all');

  // Geofences State
  const [geofences, setGeofences] = useState<Geofence[]>([]);
  const [geofenceEvents, setGeofenceEvents] = useState<GeofenceEvent[]>([]);
  const [locations, setLocations] = useState<Location[]>([]);
  const [showNewGeofenceModal, setShowNewGeofenceModal] = useState(false);
  const [savingGeofence, setSavingGeofence] = useState(false);

  // New Geofence Form
  const [gfForm, setGfForm] = useState<{
    name: string;
    location: string;
    shape_type: 'circle' | 'polygon';
    center_latitude: string;
    center_longitude: string;
    radius_m: string;
    polygon_coordinates_text: string;
    status: 'active' | 'inactive';
  }>({
    name: '',
    location: '',
    shape_type: 'circle',
    center_latitude: '25.2048',
    center_longitude: '55.2708',
    radius_m: '500',
    polygon_coordinates_text: '[[25.20, 55.27], [25.21, 55.27], [25.21, 55.28], [25.20, 55.28]]',
    status: 'active',
  });

  // Corridors State
  const [routes, setRoutes] = useState<MasterRoute[]>([]);
  const [selectedRouteId, setSelectedRouteId] = useState<string>('');
  const [corridorPoints, setCorridorPoints] = useState<RouteCorridorPoint[]>([]);
  const [showNewCorridorModal, setShowNewCorridorModal] = useState(false);
  const [corridorForm, setCorridorForm] = useState({
    sequence_no: 1,
    latitude: '25.2048',
    longitude: '55.2708',
    corridor_width_m: '200',
  });
  const [savingCorridor, setSavingCorridor] = useState(false);

  const companyId = currentCompany?.id || user?.companies[0]?.id || '';

  // 1. Load Device Statuses
  const loadDeviceStatuses = useCallback(async () => {
    try {
      const res = await trackingApi.deviceStatus.list({ page_size: 250 });
      setDeviceStatuses(res.results || []);
    } catch {
      // Graceful error handle
    }
  }, []);

  // 2. Load Geofences and Events
  const loadGeofenceData = useCallback(async () => {
    try {
      const [gRes, eRes, lRes] = await Promise.all([
        trackingApi.geofences.list({ page_size: 150 }),
        trackingApi.geofenceEvents.list({ page_size: 100 }),
        masterdataApi.locations.list({ page_size: 100 }),
      ]);
      setGeofences(gRes.results || []);
      setGeofenceEvents(eRes.results || []);
      setLocations(lRes.results || []);
    } catch {
      toast({ type: 'error', title: 'Failed to load geofences data' });
    }
  }, [toast]);

  // 3. Load Routes for corridors
  const loadCorridorData = useCallback(async () => {
    try {
      const rRes = await masterdataApi.routes.list({ page_size: 100 });
      const rList = rRes.results || [];
      setRoutes(rList);
      if (rList.length > 0 && !selectedRouteId) {
        setSelectedRouteId(rList[0].id);
      }
    } catch {
      // Graceful fallback
    }
  }, [selectedRouteId]);

  // Initial load
  useEffect(() => {
    setLoading(true);
    void loadDeviceStatuses().finally(() => setLoading(false));
    void loadGeofenceData();
    void loadCorridorData();
  }, [loadDeviceStatuses, loadGeofenceData, loadCorridorData]);

  // Load points when selectedRouteId changes
  useEffect(() => {
    if (!selectedRouteId) return;
    trackingApi.routeCorridorPoints
      .list({ route_id: selectedRouteId, page_size: 100 })
      .then((res) => setCorridorPoints(res.results || []))
      .catch(() => setCorridorPoints([]));
  }, [selectedRouteId]);

  // 30s auto-refresh interval for telemetry / device status
  const refreshTimerRef = useRef<ReturnType<typeof setInterval> | null>(null);
  useEffect(() => {
    if (!autoRefresh) {
      if (refreshTimerRef.current) clearInterval(refreshTimerRef.current);
      return;
    }
    refreshTimerRef.current = setInterval(() => {
      void loadDeviceStatuses();
    }, 30000);
    return () => {
      if (refreshTimerRef.current) clearInterval(refreshTimerRef.current);
    };
  }, [autoRefresh, loadDeviceStatuses]);

  // Metrics computation strictly from current list (Rule 8)
  const metrics = useMemo(() => {
    let moving = 0;
    let idle = 0;
    let parked = 0;
    let offline = 0;

    deviceStatuses.forEach((ds) => {
      const st = getVehicleMapStatus(ds);
      if (st === 'moving') moving++;
      else if (st === 'idle') idle++;
      else if (st === 'offline') offline++;
      else parked++;
    });

    return {
      total: deviceStatuses.length,
      moving,
      idle,
      parked,
      offline,
    };
  }, [deviceStatuses]);

  // Filtered devices for sidebar and map
  const filteredDevices = useMemo(() => {
    return deviceStatuses.filter((ds) => {
      const status = getVehicleMapStatus(ds);
      if (statusFilter !== 'all' && status !== statusFilter) return false;
      if (searchQuery.trim()) {
        const q = searchQuery.toLowerCase();
        const plate = ds.vehicle_plate?.toLowerCase() || '';
        const unit = ds.vehicle_unit_no?.toLowerCase() || '';
        const dev = ds.device_id?.toLowerCase() || '';
        if (!plate.includes(q) && !unit.includes(q) && !dev.includes(q)) {
          return false;
        }
      }
      return true;
    });
  }, [deviceStatuses, statusFilter, searchQuery]);

  // Handle clicking vehicle in list
  const handleSelectVehicle = (ds: DeviceStatus) => {
    setSelectedVehicleId(ds.id);
    const lat = Number(ds.latitude);
    const lng = Number(ds.longitude);
    if (!isNaN(lat) && !isNaN(lng) && (lat !== 0 || lng !== 0)) {
      setFlyToCoords([lat, lng]);
    } else {
      toast({
        type: 'info',
        title: 'No coordinates',
        description: `${ds.vehicle_plate || ds.vehicle_unit_no || 'Vehicle'} has not reported GPS coordinates yet.`,
      });
    }
  };

  // Create Geofence Handler
  const handleCreateGeofence = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!gfForm.name.trim()) {
      toast({ type: 'error', title: 'Geofence name is required' });
      return;
    }
    setSavingGeofence(true);
    try {
      const payload: Partial<Geofence> = {
        company: companyId,
        name: gfForm.name.trim(),
        location: gfForm.location || null,
        shape_type: gfForm.shape_type,
        status: gfForm.status,
      };

      if (gfForm.shape_type === 'circle') {
        const lat = parseFloat(gfForm.center_latitude);
        const lon = parseFloat(gfForm.center_longitude);
        const rad = parseFloat(gfForm.radius_m);
        if (isNaN(lat) || isNaN(lon) || isNaN(rad) || rad <= 0) {
          toast({ type: 'error', title: 'Valid center coordinates and positive radius are required.' });
          setSavingGeofence(false);
          return;
        }
        payload.center_latitude = lat;
        payload.center_longitude = lon;
        payload.radius_m = rad;
      } else {
        try {
          const parsed = JSON.parse(gfForm.polygon_coordinates_text);
          if (!Array.isArray(parsed) || parsed.length < 3) {
            throw new Error('Polygon must contain at least 3 coordinates.');
          }
          payload.polygon_coordinates = parsed;
        } catch {
          toast({ type: 'error', title: 'Invalid JSON format for polygon coordinates. Expected array of [lat, lng].' });
          setSavingGeofence(false);
          return;
        }
      }

      await trackingApi.geofences.create(payload);
      toast({ type: 'success', title: 'Geofence created successfully' });
      setShowNewGeofenceModal(false);
      void loadGeofenceData();
    } catch {
      toast({ type: 'error', title: 'Failed to create geofence' });
    } finally {
      setSavingGeofence(false);
    }
  };

  // Create Corridor Point Handler
  const handleCreateCorridorPoint = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedRouteId) {
      toast({ type: 'error', title: 'Please select a route' });
      return;
    }
    setSavingCorridor(true);
    try {
      await trackingApi.routeCorridorPoints.create({
        route: selectedRouteId,
        sequence_no: Number(corridorForm.sequence_no),
        latitude: parseFloat(corridorForm.latitude),
        longitude: parseFloat(corridorForm.longitude),
        corridor_width_m: parseFloat(corridorForm.corridor_width_m),
      });
      toast({ type: 'success', title: 'Corridor waypoint added' });
      setShowNewCorridorModal(false);
      const res = await trackingApi.routeCorridorPoints.list({ route_id: selectedRouteId, page_size: 100 });
      setCorridorPoints(res.results || []);
    } catch {
      toast({ type: 'error', title: 'Failed to add corridor waypoint' });
    } finally {
      setSavingCorridor(false);
    }
  };

  // Delete Corridor Point
  const handleDeleteCorridorPoint = async (id: string) => {
    try {
      await trackingApi.routeCorridorPoints.delete(id);
      setCorridorPoints((prev) => prev.filter((p) => p.id !== id));
      toast({ type: 'success', title: 'Waypoint removed' });
    } catch {
      toast({ type: 'error', title: 'Failed to delete waypoint' });
    }
  };

  // Geofence table columns
  const geofenceColumns: Column<Geofence>[] = [
    {
      key: 'name',
      header: 'Geofence Name',
      render: (g) => (
        <div>
          <span className="font-semibold text-slate-900">{g.name}</span>
          {g.location_name && (
            <div className="text-xs text-slate-500 flex items-center gap-1 mt-0.5">
              <MapPin className="w-3 h-3 text-brand-600" />
              <span>{g.location_name}</span>
            </div>
          )}
        </div>
      ),
    },
    {
      key: 'shape_type',
      header: 'Shape & Geometry',
      render: (g) => (
        <div className="text-xs text-slate-700">
          <Badge tone="neutral" className="capitalize mb-1">
            {g.shape_type}
          </Badge>
          {g.shape_type === 'circle' ? (
            <div className="text-slate-500 font-mono">
              Radius: {g.radius_m}m | Lat: {Number(g.center_latitude).toFixed(4)}, Lon: {Number(g.center_longitude).toFixed(4)}
            </div>
          ) : (
            <div className="text-slate-500 font-mono">
              Polygon ({Array.isArray(g.polygon_coordinates) ? g.polygon_coordinates.length : 0} vertices)
            </div>
          )}
        </div>
      ),
    },
    {
      key: 'status',
      header: 'Status',
      render: (g) => (
        <StatusBadge
          status={g.status}
          tone={g.status === 'active' ? 'success' : 'neutral'}
        />
      ),
    },
    {
      key: 'created_at',
      header: 'Created',
      render: (g) => <span className="text-xs text-slate-500">{formatDate(g.created_at || '')}</span>,
    },
  ];

  // Geofence Events columns
  const geofenceEventColumns: Column<GeofenceEvent>[] = [
    {
      key: 'occurred_at',
      header: 'Event Time',
      render: (e) => <span className="font-mono text-xs text-slate-700">{formatDateTime(e.occurred_at)}</span>,
    },
    {
      key: 'event_type',
      header: 'Type',
      render: (e) => (
        <Badge tone={e.event_type === 'enter' ? 'success' : 'warning'}>
          {e.event_type === 'enter' ? 'ENTERED' : 'EXITED'}
        </Badge>
      ),
    },
    {
      key: 'geofence',
      header: 'Geofence',
      render: (e) => <span className="font-medium text-slate-900">{e.geofence_name || e.geofence}</span>,
    },
    {
      key: 'vehicle',
      header: 'Vehicle',
      render: (e) => (
        <Link
          to={`/app/fleet/vehicles/${e.vehicle}`}
          className="font-medium text-brand-600 hover:text-brand-800 hover:underline flex items-center gap-1"
        >
          <Truck className="w-3.5 h-3.5" />
          <span>{e.vehicle_unit_no || e.vehicle}</span>
        </Link>
      ),
    },
    {
      key: 'trip',
      header: 'Trip',
      render: (e) =>
        e.trip ? (
          <Link
            to={`/app/trips/${e.trip}`}
            className="text-xs text-brand-600 hover:underline"
          >
            {e.trip_no || 'Trip Details'}
          </Link>
        ) : (
          <span className="text-xs text-slate-400">—</span>
        ),
    },
  ];

  return (
    <div className="space-y-4">
      <PageHeader
        title="Live Fleet Tracking & Telemetry"
        description="Real-time IoT device telemetry, vehicle GPS tracking, geofences, and corridor routes."
        breadcrumbs={[{ label: 'Fleet', to: '/app/fleet/vehicles' }, { label: 'Live Tracking' }]}
        actions={
          <div className="flex items-center gap-2">
            <button
              onClick={() => setAutoRefresh(!autoRefresh)}
              className={`flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium border transition-colors ${
                autoRefresh
                  ? 'bg-emerald-50 border-emerald-300 text-emerald-700'
                  : 'bg-slate-50 border-slate-300 text-slate-600'
              }`}
            >
              <Radio className={`w-3.5 h-3.5 ${autoRefresh ? 'animate-pulse text-emerald-600' : ''}`} />
              <span>30s Auto-Refresh {autoRefresh ? 'ON' : 'OFF'}</span>
            </button>
            <Button
              variant="outline"
              size="sm"
              icon={RefreshCw}
              loading={loading}
              onClick={() => {
                void loadDeviceStatuses();
                void loadGeofenceData();
              }}
            >
              Refresh Now
            </Button>
          </div>
        }
      />

      {/* KPI Summary Cards */}
      <div className="grid grid-cols-2 md:grid-cols-5 gap-3">
        <Card className="p-3 bg-white">
          <div className="text-xs text-slate-500 font-medium">Total Tracked</div>
          <div className="text-xl font-bold text-slate-900 mt-0.5">{metrics.total}</div>
        </Card>
        <Card className="p-3 bg-emerald-50/60 border-emerald-200">
          <div className="text-xs text-emerald-800 font-medium flex items-center gap-1">
            <span className="w-2 h-2 rounded-full bg-emerald-600 inline-block animate-ping" />
            Moving (&gt;0 km/h)
          </div>
          <div className="text-xl font-bold text-emerald-700 mt-0.5">{metrics.moving}</div>
        </Card>
        <Card className="p-3 bg-amber-50/60 border-amber-200">
          <div className="text-xs text-amber-800 font-medium flex items-center gap-1">
            <span className="w-2 h-2 rounded-full bg-amber-500 inline-block" />
            Idling (Ignition ON)
          </div>
          <div className="text-xl font-bold text-amber-700 mt-0.5">{metrics.idle}</div>
        </Card>
        <Card className="p-3 bg-slate-50/60 border-slate-200">
          <div className="text-xs text-slate-600 font-medium flex items-center gap-1">
            <span className="w-2 h-2 rounded-full bg-slate-400 inline-block" />
            Parked / Engine Off
          </div>
          <div className="text-xl font-bold text-slate-700 mt-0.5">{metrics.parked}</div>
        </Card>
        <Card className="p-3 bg-rose-50/60 border-rose-200">
          <div className="text-xs text-rose-800 font-medium flex items-center gap-1">
            <span className="w-2 h-2 rounded-full bg-rose-500 inline-block" />
            Alert / Offline
          </div>
          <div className="text-xl font-bold text-rose-700 mt-0.5">{metrics.offline}</div>
        </Card>
      </div>

      <Tabs
        value={activeTab}
        onChange={(k) => setActiveTab(k as 'map' | 'geofences' | 'corridors')}
        tabs={[
          { id: 'map', label: 'Live Fleet Map' },
          { id: 'geofences', label: `Geofences & Events (${geofences.length})` },
          { id: 'corridors', label: 'Route Corridors' },
        ]}
      />

      {/* TAB 1: LIVE FLEET MAP */}
      {activeTab === 'map' && (
        <div className="grid grid-cols-1 lg:grid-cols-4 gap-4 h-[720px]">
          {/* Sidebar Vehicle List */}
          <div className="lg:col-span-1 flex flex-col h-full bg-white rounded-xl border border-slate-200 overflow-hidden shadow-xs">
            <div className="p-3 border-b border-slate-100 space-y-2 bg-slate-50/50">
              <div className="relative">
                <Search className="w-4 h-4 text-slate-400 absolute left-3 top-2.5" />
                <input
                  type="text"
                  placeholder="Search plate or unit..."
                  value={searchQuery}
                  onChange={(e) => setSearchQuery(e.target.value)}
                  className="w-full pl-9 pr-3 py-1.5 text-xs bg-white border border-slate-200 rounded-lg focus:outline-hidden focus:ring-2 focus:ring-brand-500/20 focus:border-brand-500"
                />
              </div>

              {/* Status filter chips */}
              <div className="flex flex-wrap gap-1">
                {(['all', 'moving', 'idle', 'parked', 'offline'] as const).map((s) => (
                  <button
                    key={s}
                    onClick={() => setStatusFilter(s)}
                    className={`px-2 py-0.5 text-[11px] rounded-md capitalize font-medium transition-colors ${
                      statusFilter === s
                        ? 'bg-brand-900 text-white shadow-xs'
                        : 'bg-white border border-slate-200 text-slate-600 hover:bg-slate-100'
                    }`}
                  >
                    {s}
                  </button>
                ))}
              </div>
            </div>

            {/* List */}
            <div className="flex-1 overflow-y-auto divide-y divide-slate-100 p-1">
              {filteredDevices.length === 0 ? (
                <div className="p-6 text-center text-xs text-slate-400">
                  No vehicles match current filter.
                </div>
              ) : (
                filteredDevices.map((ds) => {
                  const status = getVehicleMapStatus(ds);
                  const isSelected = selectedVehicleId === ds.id;
                  const hasCoords = ds.latitude && ds.longitude && (Number(ds.latitude) !== 0 || Number(ds.longitude) !== 0);

                  return (
                    <div
                      key={ds.id}
                      onClick={() => handleSelectVehicle(ds)}
                      className={`p-2.5 rounded-lg cursor-pointer transition-all ${
                        isSelected
                          ? 'bg-brand-50/80 border border-brand-200 shadow-xs'
                          : 'hover:bg-slate-50'
                      }`}
                    >
                      <div className="flex items-center justify-between">
                        <div className="flex items-center gap-2">
                          <span
                            className={`w-2.5 h-2.5 rounded-full ${
                              status === 'moving'
                                ? 'bg-emerald-500'
                                : status === 'idle'
                                ? 'bg-amber-500'
                                : status === 'offline'
                                ? 'bg-rose-500'
                                : 'bg-slate-400'
                            }`}
                          />
                          <span className="font-bold text-xs text-slate-900">
                            {ds.vehicle_unit_no || 'Unit'} - {ds.vehicle_plate || 'No Plate'}
                          </span>
                        </div>
                        <Badge
                          tone={
                            status === 'moving'
                              ? 'success'
                              : status === 'idle'
                              ? 'warning'
                              : status === 'offline'
                              ? 'danger'
                              : 'neutral'
                          }
                          className="text-[10px] uppercase font-semibold tracking-wide py-0"
                        >
                          {status}
                        </Badge>
                      </div>

                      <div className="grid grid-cols-2 gap-1 text-[11px] text-slate-500 mt-2 font-mono">
                        <div className="flex items-center gap-1">
                          <Gauge className="w-3 h-3 text-slate-400" />
                          <span>{Number(ds.speed_kmh || 0).toFixed(0)} km/h</span>
                        </div>
                        <div className="flex items-center gap-1">
                          <Power className="w-3 h-3 text-slate-400" />
                          <span>Ignition: {ds.ignition_on ? 'ON' : 'OFF'}</span>
                        </div>
                      </div>

                      <div className="flex items-center justify-between mt-1 text-[10px] text-slate-400">
                        <span>Ping: {ds.last_communication_at ? formatDateTime(ds.last_communication_at) : 'Never'}</span>
                        {!hasCoords && <span className="text-amber-600 font-sans font-medium">No GPS</span>}
                      </div>
                    </div>
                  );
                })
              )}
            </div>
          </div>

          {/* Leaflet Map Display */}
          <div className="lg:col-span-3 h-full rounded-xl overflow-hidden border border-slate-200 relative shadow-sm">
            <MapContainer
              center={DEFAULT_CENTER}
              zoom={9}
              scrollWheelZoom={true}
              style={{ width: '100%', height: '100%', zIndex: 1 }}
            >
              <TileLayer
                attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
                url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
              />

              <MapController center={flyToCoords} />

              {/* Render Geofences overlay on map */}
              {geofences.map((gf) => {
                if (gf.shape_type === 'circle' && gf.center_latitude && gf.center_longitude) {
                  return (
                    <Circle
                      key={`gf-${gf.id}`}
                      center={[Number(gf.center_latitude), Number(gf.center_longitude)]}
                      radius={Number(gf.radius_m) || 500}
                      pathOptions={{
                        color: gf.status === 'active' ? '#007080' : '#94a3b8',
                        fillColor: gf.status === 'active' ? '#007080' : '#94a3b8',
                        fillOpacity: 0.15,
                        weight: 2,
                        dashArray: '4, 4',
                      }}
                    >
                      <Popup>
                        <div className="p-1 text-xs">
                          <div className="font-bold text-slate-900">{gf.name}</div>
                          <div className="text-slate-500">Radius: {gf.radius_m}m</div>
                        </div>
                      </Popup>
                    </Circle>
                  );
                }
                if (gf.shape_type === 'polygon' && Array.isArray(gf.polygon_coordinates)) {
                  return (
                    <Polygon
                      key={`gf-poly-${gf.id}`}
                      positions={gf.polygon_coordinates as [number, number][]}
                      pathOptions={{
                        color: gf.status === 'active' ? '#003848' : '#94a3b8',
                        fillColor: gf.status === 'active' ? '#003848' : '#94a3b8',
                        fillOpacity: 0.12,
                        weight: 2,
                      }}
                    >
                      <Popup>
                        <div className="p-1 text-xs">
                          <div className="font-bold text-slate-900">{gf.name}</div>
                          <div className="text-slate-500">Polygon Geofence</div>
                        </div>
                      </Popup>
                    </Polygon>
                  );
                }
                return null;
              })}

              {/* Render Vehicle Markers */}
              {filteredDevices.map((ds) => {
                const lat = Number(ds.latitude);
                const lng = Number(ds.longitude);
                if (isNaN(lat) || isNaN(lng) || (lat === 0 && lng === 0)) return null;

                const status = getVehicleMapStatus(ds);
                const icon = createVehicleIcon(status);

                return (
                  <Marker
                    key={ds.id}
                    position={[lat, lng]}
                    icon={icon}
                    eventHandlers={{
                      click: () => setSelectedVehicleId(ds.id),
                    }}
                  >
                    <Popup minWidth={260} className="custom-popup">
                      <div className="p-1 space-y-2">
                        <div className="flex items-center justify-between border-b border-slate-100 pb-1.5">
                          <div>
                            <span className="font-bold text-slate-900 text-sm">
                              {ds.vehicle_unit_no || 'Vehicle'}
                            </span>
                            <div className="text-xs text-slate-500 font-mono">
                              Plate: {ds.vehicle_plate || '—'}
                            </div>
                          </div>
                          <Badge
                            tone={
                              status === 'moving'
                                ? 'success'
                                : status === 'idle'
                                ? 'warning'
                                : status === 'offline'
                                ? 'danger'
                                : 'neutral'
                            }
                            className="uppercase text-[10px]"
                          >
                            {status}
                          </Badge>
                        </div>

                        <div className="grid grid-cols-2 gap-2 text-xs py-1">
                          <div className="bg-slate-50 p-1.5 rounded-sm">
                            <span className="text-[10px] text-slate-400 block">Speed</span>
                            <span className="font-bold text-slate-800 font-mono">
                              {Number(ds.speed_kmh || 0).toFixed(0)} km/h
                            </span>
                          </div>
                          <div className="bg-slate-50 p-1.5 rounded-sm">
                            <span className="text-[10px] text-slate-400 block">Ignition</span>
                            <span className="font-bold text-slate-800 font-mono">
                              {ds.ignition_on ? 'Active (ON)' : 'Off'}
                            </span>
                          </div>
                          <div className="bg-slate-50 p-1.5 rounded-sm col-span-2">
                            <span className="text-[10px] text-slate-400 block">Last Communication</span>
                            <span className="text-slate-700 font-mono text-[11px]">
                              {ds.last_communication_at ? formatDateTime(ds.last_communication_at) : 'Never'}
                            </span>
                          </div>
                        </div>

                        <div className="pt-1 border-t border-slate-100 flex items-center justify-between text-xs">
                          {ds.vehicle && (
                            <Link
                              to={`/app/fleet/vehicles/${ds.vehicle}`}
                              className="font-medium text-brand-600 hover:text-brand-800 flex items-center gap-1"
                            >
                              <span>Vehicle Profile</span>
                              <ExternalLink className="w-3 h-3" />
                            </Link>
                          )}
                          <button
                            type="button"
                            onClick={() => {
                              toast({
                                type: 'info',
                                title: 'GPS Coordinates',
                                description: `Lat: ${lat.toFixed(6)}, Lon: ${lng.toFixed(6)}`,
                              });
                            }}
                            className="text-slate-500 hover:text-slate-800 text-[11px]"
                          >
                            Coords
                          </button>
                        </div>
                      </div>
                    </Popup>
                  </Marker>
                );
              })}
            </MapContainer>
          </div>
        </div>
      )}

      {/* TAB 2: GEOFENCES & GEOFENCE EVENTS */}
      {activeTab === 'geofences' && (
        <div className="space-y-6">
          <div className="flex items-center justify-between">
            <div>
              <h3 className="text-base font-semibold text-slate-900">Configured Geofences</h3>
              <p className="text-xs text-slate-500">
                Monitored geographical boundaries triggering enter/exit notifications and trip checks.
              </p>
            </div>
            {can('tracking:write') && (
              <Button
                variant="primary"
                size="sm"
                icon={Plus}
                onClick={() => setShowNewGeofenceModal(true)}
              >
                Create Geofence
              </Button>
            )}
          </div>

          <DataTable
            data={geofences}
            columns={geofenceColumns}
            keyField={(g) => g.id}
            emptyTitle="No geofences defined"
            emptyDescription="Create circle or polygon geofences for customer sites, branches, and depots."
          />

          <div className="pt-4 border-t border-slate-200">
            <h3 className="text-base font-semibold text-slate-900 mb-1">Recent Geofence Activity Log</h3>
            <p className="text-xs text-slate-500 mb-3">
              Automated enter and exit events captured by IoT telematics.
            </p>
            <DataTable
              data={geofenceEvents}
              columns={geofenceEventColumns}
              keyField={(e) => e.id}
              emptyTitle="No geofence events"
              emptyDescription="No automated enter or exit events detected yet."
            />
          </div>
        </div>
      )}

      {/* TAB 3: ROUTE CORRIDORS */}
      {activeTab === 'corridors' && (
        <div className="space-y-6">
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 bg-white p-4 rounded-xl border border-slate-200">
            <div className="flex-1 max-w-md">
              <label className="text-xs font-semibold text-slate-700 block mb-1">
                Select Master Route
              </label>
              <select
                value={selectedRouteId}
                onChange={(e) => setSelectedRouteId(e.target.value)}
                className="w-full text-xs border border-slate-300 rounded-lg p-2 focus:ring-2 focus:ring-brand-500"
              >
                {routes.map((r) => (
                  <option key={r.id} value={r.id}>
                    {r.route_code} — {r.name} ({r.origin_name || 'Origin'} → {r.destination_name || 'Dest'})
                  </option>
                ))}
              </select>
            </div>

            {can('tracking:write') && (
              <Button
                variant="primary"
                size="sm"
                icon={Plus}
                onClick={() => setShowNewCorridorModal(true)}
              >
                Add Corridor Waypoint
              </Button>
            )}
          </div>

          {/* Corridor Waypoints Table & Polyline Preview */}
          <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
            <div className="lg:col-span-2">
              <div className="bg-white rounded-xl border border-slate-200 overflow-hidden">
                <div className="p-3 border-b border-slate-100 font-semibold text-xs text-slate-800 flex items-center justify-between">
                  <span>Waypoints Sequence</span>
                  <Badge tone="neutral">{corridorPoints.length} Points</Badge>
                </div>
                {corridorPoints.length === 0 ? (
                  <div className="p-8 text-center text-xs text-slate-400">
                    No corridor waypoints defined for this route. Add sequence points with allowed buffer width.
                  </div>
                ) : (
                  <div className="overflow-x-auto">
                    <table className="w-full text-xs">
                    <thead className="bg-slate-50 border-b border-slate-100 text-slate-500 text-left">
                      <tr>
                        <th className="p-2.5">Seq #</th>
                        <th className="p-2.5">Latitude</th>
                        <th className="p-2.5">Longitude</th>
                        <th className="p-2.5">Corridor Buffer (m)</th>
                        <th className="p-2.5 text-right">Actions</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100">
                      {corridorPoints.map((pt) => (
                        <tr key={pt.id} className="hover:bg-slate-50/50">
                          <td className="p-2.5 font-bold font-mono">{pt.sequence_no}</td>
                          <td className="p-2.5 font-mono">{Number(pt.latitude).toFixed(6)}</td>
                          <td className="p-2.5 font-mono">{Number(pt.longitude).toFixed(6)}</td>
                          <td className="p-2.5 font-mono">{pt.corridor_width_m} m</td>
                          <td className="p-2.5 text-right">
                            {can('tracking:write') && (
                              <button
                                onClick={() => handleDeleteCorridorPoint(pt.id)}
                                className="text-rose-600 hover:text-rose-800 text-xs font-medium"
                              >
                                Delete
                              </button>
                            )}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                  </div>
                )}
              </div>
            </div>

            {/* Mini Map Preview */}
            <div className="lg:col-span-1 h-[400px] rounded-xl overflow-hidden border border-slate-200">
              <MapContainer
                center={
                  corridorPoints.length > 0
                    ? [Number(corridorPoints[0].latitude), Number(corridorPoints[0].longitude)]
                    : DEFAULT_CENTER
                }
                zoom={10}
                style={{ width: '100%', height: '100%' }}
              >
                <TileLayer
                  url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
                />
                {corridorPoints.length > 1 && (
                  <Polyline
                    positions={corridorPoints.map((p) => [Number(p.latitude), Number(p.longitude)])}
                    pathOptions={{ color: '#007080', weight: 4 }}
                  />
                )}
                {corridorPoints.map((p) => (
                  <Circle
                    key={p.id}
                    center={[Number(p.latitude), Number(p.longitude)]}
                    radius={Number(p.corridor_width_m) || 200}
                    pathOptions={{ color: '#35bfd4', fillColor: '#35bfd4', fillOpacity: 0.2 }}
                  />
                ))}
              </MapContainer>
            </div>
          </div>
        </div>
      )}

      {/* CREATE GEOFENCE MODAL */}
      <Modal
        open={showNewGeofenceModal}
        onClose={() => setShowNewGeofenceModal(false)}
        title="Create New Geofence"
      >
        <form onSubmit={handleCreateGeofence} className="space-y-4">
          <Field label="Geofence Name" required>
            <Input
              value={gfForm.name}
              onChange={(e) => setGfForm({ ...gfForm, name: e.target.value })}
              placeholder="e.g. JAFZA Central Gate Depot"
              required
            />
          </Field>

          <div className="grid grid-cols-2 gap-3">
            <Field label="Shape Type">
              <Select
                value={gfForm.shape_type}
                onChange={(e) => setGfForm({ ...gfForm, shape_type: e.target.value as 'circle' | 'polygon' })}
                options={[
                  { label: 'Circle (Center + Radius)', value: 'circle' },
                  { label: 'Polygon (Coordinates List)', value: 'polygon' },
                ]}
              />
            </Field>

            <Field label="Link Location (Optional)">
              <Select
                value={gfForm.location}
                onChange={(e) => setGfForm({ ...gfForm, location: e.target.value })}
                options={[
                  { label: 'None / Standalone', value: '' },
                  ...locations.map((loc) => ({
                    label: `${loc.name} (${loc.city || 'Pakistan'})`,
                    value: loc.id,
                  })),
                ]}
              />
            </Field>
          </div>

          {gfForm.shape_type === 'circle' ? (
            <div className="grid grid-cols-3 gap-3">
              <Field label="Center Lat" required>
                <Input
                  value={gfForm.center_latitude}
                  onChange={(e) => setGfForm({ ...gfForm, center_latitude: e.target.value })}
                  placeholder="25.2048"
                  required
                />
              </Field>
              <Field label="Center Lon" required>
                <Input
                  value={gfForm.center_longitude}
                  onChange={(e) => setGfForm({ ...gfForm, center_longitude: e.target.value })}
                  placeholder="55.2708"
                  required
                />
              </Field>
              <Field label="Radius (Meters)" required>
                <Input
                  type="number"
                  value={gfForm.radius_m}
                  onChange={(e) => setGfForm({ ...gfForm, radius_m: e.target.value })}
                  placeholder="500"
                  required
                />
              </Field>
            </div>
          ) : (
            <Field label="Polygon Coordinates (JSON array of [lat, lng])" required>
              <textarea
                value={gfForm.polygon_coordinates_text}
                onChange={(e) => setGfForm({ ...gfForm, polygon_coordinates_text: e.target.value })}
                rows={3}
                className="w-full text-xs font-mono border border-slate-300 rounded-lg p-2 focus:ring-2 focus:ring-brand-500"
                required
              />
            </Field>
          )}

          <div className="flex justify-end gap-2 pt-2 border-t border-slate-100">
            <Button
              variant="outline"
              type="button"
              onClick={() => setShowNewGeofenceModal(false)}
            >
              Cancel
            </Button>
            <Button
              variant="primary"
              type="submit"
              loading={savingGeofence}
            >
              Save Geofence
            </Button>
          </div>
        </form>
      </Modal>

      {/* CREATE CORRIDOR WAYPOINT MODAL */}
      <Modal
        open={showNewCorridorModal}
        onClose={() => setShowNewCorridorModal(false)}
        title="Add Corridor Waypoint"
      >
        <form onSubmit={handleCreateCorridorPoint} className="space-y-4">
          <div className="grid grid-cols-2 gap-3">
            <Field label="Sequence #" required>
              <Input
                type="number"
                min={1}
                value={corridorForm.sequence_no}
                onChange={(e) => setCorridorForm({ ...corridorForm, sequence_no: Number(e.target.value) })}
                required
              />
            </Field>
            <Field label="Buffer Width (Meters)" required>
              <Input
                type="number"
                min={10}
                value={corridorForm.corridor_width_m}
                onChange={(e) => setCorridorForm({ ...corridorForm, corridor_width_m: e.target.value })}
                required
              />
            </Field>
          </div>

          <div className="grid grid-cols-2 gap-3">
            <Field label="Latitude" required>
              <Input
                value={corridorForm.latitude}
                onChange={(e) => setCorridorForm({ ...corridorForm, latitude: e.target.value })}
                required
              />
            </Field>
            <Field label="Longitude" required>
              <Input
                value={corridorForm.longitude}
                onChange={(e) => setCorridorForm({ ...corridorForm, longitude: e.target.value })}
                required
              />
            </Field>
          </div>

          <div className="flex justify-end gap-2 pt-2 border-t border-slate-100">
            <Button
              variant="outline"
              type="button"
              onClick={() => setShowNewCorridorModal(false)}
            >
              Cancel
            </Button>
            <Button
              variant="primary"
              type="submit"
              loading={savingCorridor}
            >
              Add Waypoint
            </Button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
