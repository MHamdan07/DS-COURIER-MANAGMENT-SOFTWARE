import { api } from './apiClient';

export interface KPIDefinition {
  id: string;
  code: string;
  name: string;
  unit: string;
  description?: string;
  created_at: string;
  updated_at: string;
}

export interface Target {
  id: string;
  company: string;
  kpi_definition: string;
  kpi_code?: string;
  kpi_name?: string;
  scope_type: 'company' | 'branch' | 'vehicle' | 'route' | 'driver' | 'customer';
  scope_id: string;
  financial_period: string;
  target_value: number | string;
  created_at?: string;
  updated_at?: string;
}

export interface VehiclePnLRow {
  vehicle_id: string;
  unit_no: string;
  registration_no: string;
  home_branch_id: string | null;
  km_driven: number | string;
  trip_count: number;
  active_days: number;
  trip_revenue: number | string;
  contract_revenue: number | string;
  rental_revenue: number | string;
  additional_charges: number | string;
  total_revenue: number | string;
  fuel_cost: number | string;
  fuel_litres: number | string;
  driver_cost: number | string;
  maintenance_cost: number | string;
  parts_cost: number | string;
  tyre_cost: number | string;
  repair_cost: number | string;
  toll_cost: number | string;
  other_operating_cost: number | string;
  allocated_overheads: number | string;
  total_cost: number | string;
  gross_margin: number | string;
  gross_margin_pct: number | string | null;
  revenue_per_km: number | string | null;
  cost_per_km: number | string | null;
  fuel_cost_per_km: number | string | null;
  maintenance_cost_per_km: number | string | null;
  utilization_pct: number | string | null;
  vehicle_category?: string;
}

export interface KPISummary {
  company_id: string;
  financial_period_id: string;
  branch_id: string | null;
  km_driven: number | string;
  trip_count: number;
  vehicle_count?: number;
  prime_mover_count?: number;
  trailer_count?: number;
  fuel_litres: number | string;
  km_per_litre: number | string | null;
  trip_revenue: number | string;
  contract_revenue: number | string;
  rental_revenue: number | string;
  additional_charges: number | string;
  total_revenue: number | string;
  fuel_cost: number | string;
  driver_cost: number | string;
  maintenance_cost: number | string;
  parts_cost: number | string;
  tyre_cost: number | string;
  repair_cost: number | string;
  toll_cost: number | string;
  other_operating_cost: number | string;
  allocated_overheads: number | string;
  total_cost: number | string;
  gross_margin: number | string;
  gross_margin_pct: number | string | null;
  revenue_per_km: number | string | null;
  cost_per_km: number | string | null;
  fuel_cost_per_km: number | string | null;
  maintenance_cost_per_km: number | string | null;
  utilization_pct: number | string | null;
  prime_utilization_pct?: number | string | null;
  trailer_utilization_pct?: number | string | null;
  profit_per_trip: number | string | null;
  on_time_delivery_pct: number | string | null;
}

export interface ExecutiveDashboard {
  company_id: string;
  financial_period_id: string;
  period_name: string;
  revenue: number | string;
  trips: number;
  active_vehicles: number;
  active_trailers?: number;
  prime_mover_count?: number;
  trailer_count?: number;
  vehicle_utilization_pct: number | string | null;
  trailer_utilization_pct?: number | string | null;
  dispatch_performance_pct: number | string | null;
  on_time_delivery_pct: number | string | null;
  fuel_consumption: Record<string, unknown>;
  maintenance_cost: number | string;
  vehicle_pnl_totals: Record<string, unknown>;
  rrr_pipeline: Record<string, unknown>;
  open_exceptions: Record<string, unknown>;
  top_5_customers_by_profit: Array<Record<string, unknown>>;
  bottom_5_customers_by_profit: Array<Record<string, unknown>>;
}

export interface ComparePeriodsResponse {
  company_id: string;
  kpi_code: string;
  scope_type: string;
  scope_id: string | null;
  period_a_id: string;
  value_a: number | string | null;
  period_b_id: string;
  value_b: number | string | null;
  change: number | string | null;
  change_pct: number | string | null;
}

export interface CompareEntitiesRow {
  entity_id: string;
  entity_name: string;
  entity_code: string;
  metric_value: number | string | null;
  rank: number;
}

export interface ActualVsTargetRow {
  scope_type: string;
  scope_id: string;
  scope_name: string;
  kpi_code: string;
  target_value: number | string;
  actual_value: number | string;
  variance: number | string;
  variance_pct: number | string | null;
}

export interface Notification {
  id: string;
  user: string;
  alert_type?: string | null;
  alert_type_name?: string | null;
  title: string;
  message: string;
  entity_type?: string | null;
  entity_id?: string | null;
  channel?: string | null;
  read_at?: string | null;
  created_at: string;
}

export interface PaginatedResponse<T> {
  count: number;
  next: string | null;
  previous: string | null;
  results: T[];
}

export const analyticsApi = {
  executiveDashboard: {
    get: (params: { financial_period_id: string; company_id?: string }) =>
      api.get<ExecutiveDashboard>('/api/v1/analytics/executive-dashboard/', params),
  },

  kpiSummary: {
    get: (params: { financial_period_id: string; branch_id?: string; company_id?: string }) =>
      api.get<KPISummary>('/api/v1/analytics/kpi-summary/', params),
  },

  vehiclePnL: {
    get: (params?: {
      financial_period_id?: string;
      vehicle_id?: string;
      branch_id?: string;
      vehicle?: string;
      branch?: string;
      company_id?: string;
    }) => api.get<VehiclePnLRow[]>('/api/v1/analytics/vehicle-pnl/', params),
  },

  comparePeriods: {
    get: (params: {
      kpi_code: string;
      period_a_id: string;
      period_b_id: string;
      scope_type?: string;
      scope_id?: string;
      company_id?: string;
    }) => api.get<ComparePeriodsResponse>('/api/v1/analytics/compare-periods/', params),
  },

  compareEntities: {
    get: (params: {
      financial_period_id: string;
      entity_type: 'vehicle' | 'route' | 'driver' | 'customer';
      kpi_code: string;
      company_id?: string;
    }) => api.get<CompareEntitiesRow[]>('/api/v1/analytics/compare-entities/', params),
  },

  actualVsTarget: {
    get: (params: {
      financial_period_id: string;
      kpi_code?: string;
      company_id?: string;
    }) => api.get<ActualVsTargetRow[]>('/api/v1/analytics/actual-vs-target/', params),
  },

  kpiDefinitions: {
    list: (params?: { code?: string; unit?: string }) =>
      api.get<PaginatedResponse<KPIDefinition> | KPIDefinition[]>('/api/v1/analytics/kpi-definitions/', params),
  },

  targets: {
    list: (params?: {
      financial_period_id?: string;
      kpi_code?: string;
      scope_type?: string;
      page?: number;
      page_size?: number;
    }) =>
      api.get<PaginatedResponse<Target>>('/api/v1/analytics/targets/', params as Record<string, string | number | undefined>),
    get: (id: string) =>
      api.get<Target>(`/api/v1/analytics/targets/${id}/`),
    create: (body: Partial<Target>) =>
      api.post<Target>('/api/v1/analytics/targets/', body),
    update: (id: string, body: Partial<Target>) =>
      api.patch<Target>(`/api/v1/analytics/targets/${id}/`, body),
    delete: (id: string) =>
      api.del<void>(`/api/v1/analytics/targets/${id}/`),
  },

  refresh: (body: { financial_period_id: string; company_id?: string }) =>
    api.post<{ status: string; refreshed_at: string }>('/api/v1/analytics/refresh/', body),

  notifications: {
    list: (params?: { page?: number; page_size?: number }) =>
      api.get<PaginatedResponse<Notification>>('/api/v1/platform/notifications/', params as Record<string, string | number | undefined>),
    markRead: (id: string) =>
      api.post<{ status: string; read_at: string }>(`/api/v1/platform/notifications/${id}/read/`),
    markAllRead: () =>
      api.post<{ status: string; marked_read: number; unread_count: number }>('/api/v1/platform/notifications/mark-all-read/'),
  },
};
