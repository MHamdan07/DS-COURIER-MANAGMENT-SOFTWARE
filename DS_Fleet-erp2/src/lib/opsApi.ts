import { api } from './apiClient';
import type { components } from './api-types';

export type RRR = components['schemas']['RRR'];
export type RRRRequest = components['schemas']['RRRRequest'];
export type RRRLine = components['schemas']['RRRLine'];
export type RRRLineRequest = components['schemas']['RRRLineRequest'];
export type Job = components['schemas']['Job'];
export type JobRequest = components['schemas']['JobRequest'];
export type JobCharge = components['schemas']['JobCharge'];
export type JobChargeRequest = components['schemas']['JobChargeRequest'];
export type Dispatch = components['schemas']['Dispatch'];
export type DispatchRequest = components['schemas']['DispatchRequest'];
export type Trip = components['schemas']['Trip'] & {
  planned_departure_at?: string | null;
  planned_delivery_at?: string | null;
  scheduled_pickup_at?: string | null;
  scheduled_delivery_at?: string | null;
};
export type TripRequest = components['schemas']['TripRequest'];
export type TripEvent = components['schemas']['TripEvent'];
export type TripEventRequest = components['schemas']['TripEventRequest'];
export type TripReading = components['schemas']['TripReading'];
export type TripReadingRequest = components['schemas']['TripReadingRequest'];
export type OperationException = components['schemas']['OperationException'] & {
  source_entity_type?: string | null;
  source_entity_id?: string | null;
};
export type ApprovalRequest = components['schemas']['ApprovalRequest'] & {
  can_act?: boolean;
  document_number?: string;
  requested_by_name?: string;
  last_action_by_name?: string;
  last_action_at?: string;
  last_action?: string;
  awaiting_role_name?: string | null;
  no_other_approver?: boolean;
};

export type ApprovalStep = components['schemas']['ApprovalStep'];
export type ApprovalRule = components['schemas']['ApprovalRule'];

export interface PaginatedResponse<T> {
  count: number;
  next?: string | null;
  previous?: string | null;
  results: T[];
}

export function extractResults<T>(res: PaginatedResponse<T> | T[] | undefined | null): T[] {
  if (!res) return [];
  if (Array.isArray(res)) return res;
  return res.results || [];
}

export function extractCount<T>(res: PaginatedResponse<T> | T[] | undefined | null): number {
  if (!res) return 0;
  if (Array.isArray(res)) return res.length;
  return res.count ?? res.results?.length ?? 0;
}

export interface JobCommunication {
  id: string;
  job: string;
  channel: 'call' | 'sms' | 'whatsapp' | 'email' | 'in_person' | 'note';
  party: 'customer' | 'driver' | 'internal' | 'vendor' | 'authorities';
  summary: string;
  occurred_at: string;
  recorded_by?: string;
  created_at: string;
  updated_at: string;
}

export interface CreateRRRPayload {
  company_id: string;
  branch_id: string;
  customer_id: string;
  pickup_location_id: string;
  destination_location_id: string;
  required_at: string;
  required_delivery_at?: string | null;
  route_id?: string | null;
  priority?: 'urgent' | 'high' | 'normal' | 'low';
  special_instructions?: string | null;
  contract_id?: string | null;
  customer_reference?: string | null;
  requesting_department?: string | null;
  loading_information?: string | null;
  unloading_information?: string | null;
  lines?: Array<{
    vehicle_type_id: string;
    quantity?: number;
    driver_required?: boolean;
  }>;
}

export interface UpdateJobDetailsPayload {
  route_id?: string | null;
  pickup_location_id?: string | null;
  delivery_location_id?: string | null;
  scheduled_pickup_at?: string | null;
  scheduled_delivery_at?: string | null;
}

export interface AddJobChargePayload {
  charge_type: 'freight' | 'fuel_surcharge' | 'detention' | 'loading' | 'unloading' | 'toll' | 'customs' | 'other';
  quantity: number | string;
  rate: number | string;
  description?: string | null;
}

export interface RecordJobCommunicationPayload {
  channel: 'call' | 'sms' | 'whatsapp' | 'email' | 'in_person' | 'note';
  party: 'customer' | 'driver' | 'internal' | 'vendor' | 'authorities';
  summary: string;
}

export interface PlanDispatchPayload {
  job_id: string;
  vehicle_id: string;
  planned_departure_at: string;
  trailer_id?: string | null;
  driver_id?: string | null;
  eta_at?: string | null;
}

export interface RecordTripReadingPayload {
  reading_type: 'start_odometer' | 'end_odometer' | 'fuel_level';
  value: number | string;
  source?: 'manual' | 'tracker' | 'fuel_system' | 'driver_app';
  override_reason?: string | null;
}

export interface TransitionTripStatusPayload {
  to_status: 'created' | 'dispatched' | 'started' | 'in_transit' | 'arrived' | 'delivered' | 'return_closed' | 'verified' | 'financially_closed';
  occurred_at?: string | null;
  note?: string | null;
}

export interface ActApprovalPayload {
  action: 'approved' | 'rejected' | 'returned' | 'approve' | 'reject' | 'return';
  comment?: string;
  self_override?: boolean;
}

// ====================================================================
// OPERATIONS API CLIENT
// ====================================================================

export const opsApi = {
  rrrs: {
    list: (params?: { page?: number; page_size?: number; search?: string; status?: string; priority?: string }, signal?: AbortSignal) =>
      api.get<PaginatedResponse<RRR>>('/operations/rrrs/', params, signal),
    get: (id: string, signal?: AbortSignal) => api.get<RRR>(`/operations/rrrs/${id}/`, undefined, signal),
    create: (body: CreateRRRPayload, headers?: Record<string, string>) =>
      api.post<RRR>('/operations/rrrs/', body, undefined, headers),
    update: (id: string, body: Partial<RRRRequest>) => api.patch<RRR>(`/operations/rrrs/${id}/`, body),
    submit: (id: string) => api.post<RRR>(`/operations/rrrs/${id}/submit/`),
    cancel: (id: string) => api.post<RRR>(`/operations/rrrs/${id}/cancel/`),
    addLine: (rrrId: string, body: { vehicle_type_id: string; quantity?: number; driver_required?: boolean }) =>
      api.post<RRRLine>(`/operations/rrrs/${rrrId}/add-line/`, body),
  },

  rrrLines: {
    list: (params?: { rrr?: string }, signal?: AbortSignal) =>
      api.get<PaginatedResponse<RRRLine>>('/operations/rrr-lines/', params, signal),
    delete: (id: string) => api.del<void>(`/operations/rrr-lines/${id}/`),
  },

  jobs: {
    list: (params?: { page?: number; page_size?: number; search?: string; status?: string; rrr?: string; customer?: string }, signal?: AbortSignal) =>
      api.get<PaginatedResponse<Job>>('/operations/jobs/', params, signal),
    get: (id: string, signal?: AbortSignal) => api.get<Job>(`/operations/jobs/${id}/`, undefined, signal),
    updateDetails: (id: string, body: UpdateJobDetailsPayload) =>
      api.post<Job>(`/operations/jobs/${id}/update-details/`, body),
    markReady: (id: string) => api.post<Job>(`/operations/jobs/${id}/mark-ready/`),
    addCharge: (id: string, body: AddJobChargePayload) =>
      api.post<JobCharge>(`/operations/jobs/${id}/add-charge/`, body),
    recordCommunication: (id: string, body: RecordJobCommunicationPayload) =>
      api.post<JobCommunication>(`/operations/jobs/${id}/record-communication/`, body),
    reapplyRate: (id: string) =>
      api.post<{ message: string; job: Job }>(`/operations/jobs/${id}/re-apply-rate/`),
  },

  dispatches: {
    list: (params?: { page?: number; page_size?: number; search?: string; status?: string; job?: string; is_active?: boolean }, signal?: AbortSignal) =>
      api.get<PaginatedResponse<Dispatch>>('/operations/dispatches/', params, signal),
    get: (id: string, signal?: AbortSignal) => api.get<Dispatch>(`/operations/dispatches/${id}/`, undefined, signal),
    plan: (body: PlanDispatchPayload) => api.post<Dispatch>('/operations/dispatches/plan/', body),
    confirm: (id: string) => api.post<Trip>(`/operations/dispatches/${id}/confirm/`),
    cancel: (id: string, body?: { reason?: string }) =>
      api.post<Dispatch>(`/operations/dispatches/${id}/cancel/`, body || {}),
  },

  trips: {
    list: (params?: { page?: number; page_size?: number; search?: string; status?: string; vehicle?: string; driver?: string }, signal?: AbortSignal) =>
      api.get<PaginatedResponse<Trip>>('/operations/trips/', params, signal),
    get: (id: string, signal?: AbortSignal) => api.get<Trip>(`/operations/trips/${id}/`, undefined, signal),
    transitionStatus: (id: string, body: TransitionTripStatusPayload) =>
      api.post<Trip>(`/operations/trips/${id}/transition-status/`, body),
    recordReading: (id: string, body: RecordTripReadingPayload) =>
      api.post<TripReading>(`/operations/trips/${id}/record-reading/`, body),
    getEvents: (id: string, signal?: AbortSignal) =>
      api.get<TripEvent[]>(`/operations/trips/${id}/events/`, undefined, signal),
  },

  exceptions: {
    list: (params?: { page?: number; page_size?: number; search?: string; status?: string; exception_type?: string; source_module?: string; job?: string; trip?: string }, signal?: AbortSignal) =>
      api.get<PaginatedResponse<OperationException>>('/operations/exceptions/', params, signal),
    get: (id: string, signal?: AbortSignal) => api.get<OperationException>(`/operations/exceptions/${id}/`, undefined, signal),
    resolve: (id: string, body: { resolution_note: string }) =>
      api.post<OperationException>(`/operations/exceptions/${id}/resolve/`, body),
  },

  approvalRequests: {
    list: (params?: { page?: number; page_size?: number; status?: string; document_type?: string; requested_by?: string }, signal?: AbortSignal) =>
      api.get<PaginatedResponse<ApprovalRequest>>('/platform/approval-requests/', params, signal),
    get: (id: string, signal?: AbortSignal) => api.get<ApprovalRequest>(`/platform/approval-requests/${id}/`, undefined, signal),
    act: (id: string, body: ActApprovalPayload) => {
      const normalizedAction = body.action === 'approve' ? 'approved' : body.action === 'reject' ? 'rejected' : body.action === 'return' ? 'returned' : body.action;
      return api.post<ApprovalRequest>(`/platform/approval-requests/${id}/act/`, { ...body, action: normalizedAction });
    },
  },

  // ====================================================================
  // Legacy / Unmigrated Helpers (for maintenance, finance, alerts)
  // ====================================================================
  workshops: {
    list: async (signal?: AbortSignal): Promise<{ items: any[]; total: number }> => {
      try {
        const r = await api.get<PaginatedResponse<any> | any[]>('/maintenance/workshops/', undefined, signal);
        const items = extractResults(r as any);
        return { items, total: extractCount(r as any) };
      } catch {
        return { items: [], total: 0 };
      }
    },
    create: (body: Record<string, unknown>) => api.post<any>('/maintenance/workshops/', body),
  },
  maintenance: {
    list: async (query?: Record<string, string | number | undefined>, signal?: AbortSignal): Promise<{ items: any[]; page: number; limit: number; total: number; totalPages: number }> => {
      try {
        const r = await api.get<PaginatedResponse<any>>('/maintenance/jobs/', query, signal);
        const items = extractResults(r);
        const total = extractCount(r);
        return { items, page: 1, limit: 100, total, totalPages: 1 };
      } catch {
        return { items: [], page: 1, limit: 100, total: 0, totalPages: 0 };
      }
    },
    get: (id: string, signal?: AbortSignal) => api.get<any>(`/maintenance/jobs/${id}/`, undefined, signal),
    create: (body: Record<string, unknown>) => api.post<any>('/maintenance/jobs/', body),
    update: (id: string, body: Record<string, unknown>) => api.patch<any>(`/maintenance/jobs/${id}/`, body),
  },
  parts: {
    list: async (signal?: AbortSignal): Promise<{ items: any[]; total: number }> => {
      try {
        const r = await api.get<PaginatedResponse<any> | any[]>('/maintenance/parts/', undefined, signal);
        const items = extractResults(r as any);
        return { items, total: extractCount(r as any) };
      } catch {
        return { items: [], total: 0 };
      }
    },
    create: (body: Record<string, unknown>) => api.post<any>('/maintenance/parts/', body),
    update: (id: string, body: Record<string, unknown>) => api.patch<any>(`/maintenance/parts/${id}/`, body),
  },
  tyres: {
    list: async (signal?: AbortSignal): Promise<{ items: any[]; total: number }> => {
      try {
        const r = await api.get<PaginatedResponse<any> | any[]>('/maintenance/tyres/', undefined, signal);
        const items = extractResults(r as any);
        return { items, total: extractCount(r as any) };
      } catch {
        return { items: [], total: 0 };
      }
    },
    create: (body: Record<string, unknown>) => api.post<any>('/maintenance/tyres/', body),
    update: (id: string, body: Record<string, unknown>) => api.patch<any>(`/maintenance/tyres/${id}/`, body),
  },
  expenses: {
    list: async (query?: Record<string, string | number | undefined>, signal?: AbortSignal): Promise<{ items: any[]; page: number; limit: number; total: number; totalPages: number }> => {
      try {
        const r = await api.get<PaginatedResponse<any>>('/costs/expenses/', query, signal);
        const items = extractResults(r);
        const total = extractCount(r);
        return { items, page: 1, limit: 100, total, totalPages: 1 };
      } catch {
        return { items: [], page: 1, limit: 100, total: 0, totalPages: 0 };
      }
    },
    create: (body: Record<string, unknown>) => api.post<any>('/costs/expenses/', body),
    setStatus: (id: string, approvalStatus: string) => api.post<any>(`/costs/expenses/${id}/approve/`, { status: approvalStatus }),
  },
  fuel: {
    list: async (query?: Record<string, string | number | undefined>, signal?: AbortSignal): Promise<{ items: any[]; page: number; limit: number; total: number; totalPages: number }> => {
      try {
        const r = await api.get<PaginatedResponse<any>>('/costs/fuel-logs/', query, signal);
        const items = extractResults(r);
        const total = extractCount(r);
        return { items, page: 1, limit: 100, total, totalPages: 1 };
      } catch {
        return { items: [], page: 1, limit: 100, total: 0, totalPages: 0 };
      }
    },
    create: (body: Record<string, unknown>) => api.post<any>('/costs/fuel-logs/', body),
  },
  invoices: {
    list: async (query?: Record<string, string | number | undefined>, signal?: AbortSignal): Promise<{ items: any[]; page: number; limit: number; total: number; totalPages: number }> => {
      try {
        const r = await api.get<PaginatedResponse<any>>('/billing/invoices/', query, signal);
        const items = extractResults(r);
        const total = extractCount(r);
        return { items, page: 1, limit: 100, total, totalPages: 1 };
      } catch {
        return { items: [], page: 1, limit: 100, total: 0, totalPages: 0 };
      }
    },
    get: (id: string, signal?: AbortSignal) => api.get<any>(`/billing/invoices/${id}/`, undefined, signal),
    create: (body: Record<string, unknown>) => api.post<any>('/billing/invoices/', body),
    setStatus: (id: string, status: string) => api.patch<any>(`/billing/invoices/${id}/`, { status }),
  },
  vehiclePnl: {
    get: async (): Promise<{ items: any[] }> => {
      try {
        const r = await api.get<any[]>('/analytics/vehicle-pnl/');
        return { items: Array.isArray(r) ? r : [] };
      } catch {
        return { items: [] };
      }
    },
  },
  reports: {
    get: async () => ({
      rrr: { total: 0, byStatus: {} },
      jobs: { total: 0, byStatus: {} },
      trips: { total: 0, byStatus: {}, completed: 0 },
      fleet: { totalVehicles: 0, byStatus: {}, totalDrivers: 0, driversByStatus: {} },
      driverActivity: [],
      finance: { revenue: 0, expenses: 0, fuel: 0, maintenance: 0, profitLoss: 0, invoicesByStatus: {}, fuelLitres: 0 },
    }),
  },
  attachments: {
    list: async (_parentType: string, _parentId: string): Promise<{ items: any[] }> => ({ items: [] }),
    upload: async (_parentType: string, _parentId: string, _data: any) => ({}),
    downloadUrl: (id: string) => `/api/v1/attachments/${id}/download/`,
  },
  alerts: {
    list: async (query?: Record<string, string | number | undefined>, signal?: AbortSignal): Promise<{ items: any[]; page: number; limit: number; total: number; totalPages: number; unreadOnPage: number }> => {
      try {
        const res = await api.get<{
          count: number;
          results: Array<{
            id: string;
            title: string;
            message: string;
            entity_type: string | null;
            entity_id: string | null;
            read_at: string | null;
            created_at: string;
          }>;
        }>('/platform/notifications/', query, signal);

        const items = (res.results || []).map((n) => ({
          id: n.id,
          severity: 'Medium' as const,
          module: n.entity_type || 'Platform',
          title: n.title,
          description: n.message,
          entityType: n.entity_type,
          entityRef: n.entity_id,
          read: Boolean(n.read_at),
          createdAt: n.created_at,
        }));

        const unreadCount = items.filter((i) => !i.read).length;
        return { items, page: 1, limit: query?.limit ? Number(query.limit) : 50, total: res.count ?? items.length, totalPages: 1, unreadOnPage: unreadCount };
      } catch {
        return { items: [], page: 1, limit: 50, total: 0, totalPages: 0, unreadOnPage: 0 };
      }
    },
    markRead: async (id: string) => {
      try {
        await api.post(`/platform/notifications/${id}/mark-read/`);
      } catch {
        // ignore
      }
    },
    markAllRead: async () => {
      try {
        return await api.post<{ status: string; marked_read: number; unread_count: number }>('/platform/notifications/mark-all-read/');
      } catch {
        return { status: 'error', marked_read: 0, unread_count: 0 };
      }
    },
  },
  // Legacy aliases
  vehicles: {
    list: async (query?: Record<string, string | number | undefined>, signal?: AbortSignal) => {
      const res = await api.get<PaginatedResponse<any>>('/masterdata/vehicles/', query, signal);
      const items = extractResults(res).map((v) => ({
        id: v.id,
        unitNumber: v.unit_no,
        registration: v.registration_no,
        type: v.vehicle_type_code,
        make: v.manufacturer,
        model: v.model,
        year: v.year,
        homeBranch: v.home_branch_code,
        status: v.current_status,
        odometer: Number(v.current_odometer_km || 0),
        lastServiceDate: null,
        nextServiceDue: null,
        insuranceExpiry: null,
        registrationExpiry: null,
        driverId: null,
        driverName: null,
        notes: null,
        createdAt: v.created_at,
        updatedAt: v.updated_at,
      }));
      return { items, total: extractCount(res), page: 1, limit: 50, totalPages: 1 };
    },
    get: (id: string, signal?: AbortSignal) => api.get<any>(`/masterdata/vehicles/${id}/`, undefined, signal),
  },
  drivers: {
    list: async (query?: Record<string, string | number | undefined>, signal?: AbortSignal) => {
      const res = await api.get<PaginatedResponse<any>>('/masterdata/drivers/', query, signal);
      const items = extractResults(res).map((d) => ({
        id: d.id,
        name: d.full_name,
        phone: d.phone,
        nationality: null,
        licenseNumber: d.license_no,
        licenseExpiry: null,
        homeBranch: null,
        status: d.status,
        assignedVehicleId: null,
        assignedVehicleRef: null,
        joinDate: null,
        notes: null,
        createdAt: d.created_at,
        updatedAt: d.updated_at,
      }));
      return { items, total: extractCount(res), page: 1, limit: 50, totalPages: 1 };
    },
    get: (id: string, signal?: AbortSignal) => api.get<any>(`/masterdata/drivers/${id}/`, undefined, signal),
  },
};

// Legacy types and constants for unmigrated pages (maintenance, tracking, reports, finance)
export type Vehicle = any;
export type Driver = any;
export type Workshop = any;
export type MaintenanceOrder = any;
export type Part = any;
export type Tyre = any;
export type Invoice = any;
export type Expense = any;
export type FuelVoucher = any;
export type VehiclePnlRow = any;
export type Attachment = any;
export type AttachmentParentType = any;
export type AlertItem = any;
export type OpsReports = any;

export const MAINTENANCE_CATEGORIES = ['Preventive', 'Corrective', 'Tyre', 'Inspection', 'Emergency', 'Other'] as const;
export const MAINTENANCE_STATUSES = ['Open', 'In Progress', 'Completed', 'Cancelled'] as const;
export const TYRE_STATUSES = ['In Service', 'In Stock', 'Scrapped', 'Retread'] as const;
export const INVOICE_STATUSES = ['Draft', 'Pending Approval', 'Approved', 'Posted', 'Cancelled', 'Paid'] as const;
export const EXPENSE_CATEGORIES = ['Fuel', 'Toll', 'Maintenance', 'Driver Allowance', 'Fine', 'Other'] as const;
export const EXPENSE_STATUSES = ['Pending', 'Approved', 'Rejected', 'Reimbursed'] as const;
export const FUEL_TYPES = ['Diesel', 'Petrol', 'CNG'] as const;

