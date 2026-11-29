import { api } from './apiClient';

export interface DeviceStatus {
  id: string;
  tracker_device: string;
  device_id?: string;
  serial_number?: string;
  vehicle: string;
  vehicle_unit_no?: string;
  vehicle_plate?: string;
  latitude?: number | string | null;
  longitude?: number | string | null;
  last_communication_at?: string | null;
  vehicle_status?: string | null;
  movement_status: 'moving' | 'idle' | 'stopped' | 'unknown';
  ignition_on?: boolean | null;
  engine_status?: 'on' | 'off' | 'unknown';
  speed_kmh?: number | string | null;
  device_health?: 'ok' | 'warning' | 'fault' | 'unknown';
  is_offline: boolean;
  idle_since?: string | null;
  updated_at?: string;
}

export interface TelemetryPoint {
  id: string;
  tracker_device: string;
  device_id?: string;
  vehicle: string;
  vehicle_unit_no?: string;
  trip?: string | null;
  recorded_at: string;
  received_at?: string;
  latitude: number | string;
  longitude: number | string;
  speed_kmh?: number | string | null;
  ignition_on?: boolean | null;
  engine_status?: string;
  movement_status?: string;
}

export interface Geofence {
  id: string;
  company: string;
  name: string;
  location?: string | null;
  location_name?: string | null;
  shape_type: 'circle' | 'polygon';
  center_latitude?: number | string | null;
  center_longitude?: number | string | null;
  radius_m?: number | string | null;
  polygon_coordinates?: Array<[number, number]> | Array<{ lat: number; lng: number }> | null;
  status: 'active' | 'inactive';
  created_at?: string;
  updated_at?: string;
}

export interface GeofenceEvent {
  id: string;
  geofence: string;
  geofence_name?: string;
  vehicle: string;
  vehicle_unit_no?: string;
  trip?: string | null;
  trip_no?: string | null;
  event_type: 'enter' | 'exit';
  occurred_at: string;
  latitude?: number | string | null;
  longitude?: number | string | null;
  created_at?: string;
}

export interface RouteCorridorPoint {
  id: string;
  route: string;
  sequence_no: number;
  latitude: number | string;
  longitude: number | string;
  corridor_width_m: number | string;
  created_at?: string;
  updated_at?: string;
}

export interface PaginatedResponse<T> {
  count: number;
  next: string | null;
  previous: string | null;
  results: T[];
}

export const trackingApi = {
  deviceStatus: {
    list: (params?: {
      is_offline?: boolean;
      vehicle_id?: string;
      branch_id?: string;
      page?: number;
      page_size?: number;
    }) =>
      api.get<PaginatedResponse<DeviceStatus>>('/api/v1/tracking/device-status/', params as Record<string, string | number | boolean | undefined>),
    get: (id: string) =>
      api.get<DeviceStatus>(`/api/v1/tracking/device-status/${id}/`),
  },

  telemetry: {
    list: (params: {
      vehicle_id?: string;
      trip_id?: string;
      from_dt?: string;
      to_dt?: string;
      page?: number;
      page_size?: number;
    }) =>
      api.get<PaginatedResponse<TelemetryPoint> | TelemetryPoint[]>('/api/v1/tracking/telemetry/', params as Record<string, string | number | boolean | undefined>),
  },

  routeHistory: {
    get: (params: { vehicle_id: string; from_dt?: string; to_dt?: string }) =>
      api.get<TelemetryPoint[]>('/api/v1/tracking/route-history/', params as Record<string, string | number | boolean | undefined>),
  },

  tripReplay: {
    get: (tripId: string) =>
      api.get<TelemetryPoint[]>(`/api/v1/tracking/trip-replay/${tripId}/`),
  },

  geofences: {
    list: (params?: {
      status?: string;
      location_id?: string;
      company_id?: string;
      page?: number;
      page_size?: number;
    }) =>
      api.get<PaginatedResponse<Geofence>>('/api/v1/tracking/geofences/', params as Record<string, string | number | boolean | undefined>),
    get: (id: string) =>
      api.get<Geofence>(`/api/v1/tracking/geofences/${id}/`),
    create: (body: Partial<Geofence>) =>
      api.post<Geofence>('/api/v1/tracking/geofences/', body),
    update: (id: string, body: Partial<Geofence>) =>
      api.patch<Geofence>(`/api/v1/tracking/geofences/${id}/`, body),
  },

  geofenceEvents: {
    list: (params?: {
      vehicle_id?: string;
      geofence_id?: string;
      trip_id?: string;
      page?: number;
      page_size?: number;
    }) =>
      api.get<PaginatedResponse<GeofenceEvent>>('/api/v1/tracking/geofence-events/', params as Record<string, string | number | boolean | undefined>),
  },

  routeCorridorPoints: {
    list: (params?: { route_id?: string; page?: number; page_size?: number }) =>
      api.get<PaginatedResponse<RouteCorridorPoint>>('/api/v1/tracking/route-corridor-points/', params as Record<string, string | number | boolean | undefined>),
    create: (body: Partial<RouteCorridorPoint>) =>
      api.post<RouteCorridorPoint>('/api/v1/tracking/route-corridor-points/', body),
    update: (id: string, body: Partial<RouteCorridorPoint>) =>
      api.patch<RouteCorridorPoint>(`/api/v1/tracking/route-corridor-points/${id}/`, body),
    delete: (id: string) =>
      api.del<void>(`/api/v1/tracking/route-corridor-points/${id}/`),
  },
};
