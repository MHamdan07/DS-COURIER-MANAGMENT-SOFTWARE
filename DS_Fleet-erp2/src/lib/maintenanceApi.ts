import { api } from './apiClient';
import type { components } from './api-types';

// Export canonical types from OpenAPI spec
export type Workshop = components['schemas']['Workshop'];
export type WorkshopRequest = components['schemas']['WorkshopRequest'];
export type WorkshopCapability = components['schemas']['WorkshopCapability'];
export type ServiceCategory = components['schemas']['ServiceCategory'] & { is_active?: boolean };

export type MaintenancePlan = components['schemas']['MaintenancePlan'];
export type MaintenancePlanRequest = components['schemas']['MaintenancePlanRequest'];
export type MaintenanceSchedule = components['schemas']['MaintenanceSchedule'];

export type MaintenanceJob = components['schemas']['MaintenanceJob'];
export type MaintenanceJobRequest = components['schemas']['MaintenanceJobRequest'];
export type MaintenanceLabour = components['schemas']['MaintenanceLabour'];
export type MaintenanceExternalService = components['schemas']['MaintenanceExternalService'];

export type Part = components['schemas']['Part'];
export type PartRequest = components['schemas']['PartRequest'];
export type PartCategory = components['schemas']['PartCategory'];
export type StockLocation = components['schemas']['StockLocation'];
export type StockLocationRequest = components['schemas']['StockLocationRequest'];
export type StockBalance = components['schemas']['StockBalance'];
export type StockMovement = components['schemas']['StockMovement'];

export type Requisition = components['schemas']['Requisition'];
export type RequisitionRequest = components['schemas']['RequisitionRequest'];
export type RequisitionLine = components['schemas']['RequisitionLine'];
export type PurchaseRequest = components['schemas']['PurchaseRequest'];

export type Tyre = components['schemas']['Tyre'];
export type TyreRequest = components['schemas']['TyreRequest'];
export type TyreFitment = components['schemas']['TyreFitment'];
export type TyreRetread = components['schemas']['TyreRetread'];

export type VehicleAssetBook = components['schemas']['VehicleAssetBook'];
export type VehicleAssetBookRequest = components['schemas']['VehicleAssetBookRequest'];
export type DepreciationEntry = components['schemas']['DepreciationEntry'] & {
  financial_period_name?: string;
};

export interface PaginatedResponse<T> {
  count: number;
  next: string | null;
  previous: string | null;
  results: T[];
}

export const maintenanceApi = {
  // Workshops
  workshops: {
    list: (params?: { search?: string; branch?: string; status?: string; page?: number; page_size?: number }) =>
      api.get<PaginatedResponse<Workshop>>('/maintenance/workshops/', params),
    get: (id: string) => api.get<Workshop>(`/maintenance/workshops/${id}/`),
    create: (body: {
      code: string;
      name: string;
      workshop_type: 'in_house' | 'outsourced';
      company?: string;
      branch?: string | null;
      vendor?: string | null;
      location?: string | null;
      labour_rate_per_hour?: number | string | null;
    }) => api.post<Workshop>('/maintenance/workshops/', body),
    addCapability: (workshopId: string, serviceCategoryId: string) =>
      api.post<WorkshopCapability>(`/maintenance/workshops/${workshopId}/add-capability/`, {
        service_category_id: serviceCategoryId,
      }),
    removeCapability: (workshopId: string, serviceCategoryId: string) =>
      api.post<void>(`/maintenance/workshops/${workshopId}/remove-capability/`, {
        service_category_id: serviceCategoryId,
      }),
  },

  capabilities: {
    list: (params?: { workshop?: string; service_category?: string; page?: number; page_size?: number }) =>
      api.get<PaginatedResponse<WorkshopCapability>>('/maintenance/workshop-capabilities/', params),
  },

  serviceCategories: {
    list: (params?: { page?: number; page_size?: number }) =>
      api.get<PaginatedResponse<ServiceCategory>>('/maintenance/service-categories/', params),
    create: (body: { code: string; name: string }) =>
      api.post<ServiceCategory>('/maintenance/service-categories/', body),
    update: (id: string, body: { code?: string; name?: string }) =>
      api.patch<ServiceCategory>(`/maintenance/service-categories/${id}/`, body),
  },

  // Plans & Schedules
  plans: {
    list: (params?: { company?: string; page?: number; page_size?: number }) =>
      api.get<PaginatedResponse<MaintenancePlan>>('/maintenance/plans/', params),
    create: (body: Partial<MaintenancePlanRequest>) => api.post<MaintenancePlan>('/maintenance/plans/', body),
    generateSchedules: (companyId: string) =>
      api.post<{ schedules_generated: number }>('/maintenance/plans/generate-schedules/', { company_id: companyId }),
  },

  schedules: {
    list: (params?: { vehicle?: string; plan?: string; status?: string; page?: number; page_size?: number }) =>
      api.get<PaginatedResponse<MaintenanceSchedule>>('/maintenance/schedules/', params),
    refresh: (companyId: string) =>
      api.post<{ schedules_refreshed: number }>('/maintenance/schedules/refresh/', { company_id: companyId }),
  },

  // Jobs
  jobs: {
    list: (params?: {
      vehicle?: string;
      workshop?: string;
      status?: string;
      search?: string;
      page?: number;
      page_size?: number;
    }) => api.get<PaginatedResponse<MaintenanceJob>>('/maintenance/jobs/', params),
    get: (id: string) => api.get<MaintenanceJob>(`/maintenance/jobs/${id}/`),
    create: (body: {
      vehicle_id: string;
      workshop_id: string;
      maintenance_type: 'preventive' | 'corrective' | 'accident_repair' | 'breakdown_repair';
      problem: string;
      service_category_id?: string | null;
      maintenance_schedule_id?: string | null;
      incident_id?: string | null;
      odometer_km?: number | null;
    }) => api.post<MaintenanceJob>('/maintenance/jobs/', body),
    start: (id: string, odometerKm?: number) =>
      api.post<MaintenanceJob>(`/maintenance/jobs/${id}/start/`, { odometer_km: odometerKm }),
    addLabour: (id: string, body: { description: string; hours: number; rate?: number | string }) =>
      api.post<MaintenanceLabour>(`/maintenance/jobs/${id}/add-labour/`, body),
    addExternalService: (
      id: string,
      body: { vendor_id: string; description: string; amount: number; vendor_invoice_ref?: string }
    ) => api.post<MaintenanceExternalService>(`/maintenance/jobs/${id}/add-external-service/`, body),
    complete: (
      id: string,
      body: { work_performed: string; odometer_km?: number | string; warranty_until?: string }
    ) => api.post<MaintenanceJob>(`/maintenance/jobs/${id}/complete/`, body),
    cancel: (id: string) => api.post<MaintenanceJob>(`/maintenance/jobs/${id}/cancel/`),
  },

  // Parts & Inventory
  parts: {
    list: (params?: { search?: string; category?: string; status?: string; page?: number; page_size?: number }) =>
      api.get<PaginatedResponse<Part>>('/maintenance/parts/', params),
    get: (id: string) => api.get<Part>(`/maintenance/parts/${id}/`),
    create: (body: Partial<PartRequest>) => api.post<Part>('/maintenance/parts/', body),
    lowStock: (companyId: string) => api.get<Part[]>('/maintenance/parts/low-stock/', { company_id: companyId }),
  },

  partCategories: {
    list: (params?: { page?: number; page_size?: number }) =>
      api.get<PaginatedResponse<PartCategory>>('/maintenance/part-categories/', params),
    create: (body: { name: string; code: string; company: string }) =>
      api.post<PartCategory>('/maintenance/part-categories/', body),
  },

  stockLocations: {
    list: (params?: { branch?: string; page?: number; page_size?: number }) =>
      api.get<PaginatedResponse<StockLocation>>('/maintenance/stock-locations/', params),
    create: (body: Partial<StockLocationRequest>) => api.post<StockLocation>('/maintenance/stock-locations/', body),
  },

  stockBalances: {
    list: (params?: { part?: string; location?: string; page?: number; page_size?: number }) =>
      api.get<PaginatedResponse<StockBalance>>('/maintenance/stock-balances/', params),
  },

  stockMovements: {
    list: (params?: {
      part?: string;
      location?: string;
      movement_type?: string;
      page?: number;
      page_size?: number;
    }) => api.get<PaginatedResponse<StockMovement>>('/maintenance/stock-movements/', params),
    create: (body: {
      part_id: string;
      stock_location_id: string;
      movement_type: 'receipt' | 'issue' | 'return' | 'adjustment' | 'scrap';
      quantity: number;
      unit_cost?: number;
      maintenance_job_id?: string;
      requisition_id?: string;
      purchase_request_id?: string;
      reason?: string;
      vehicle_id?: string;
    }) => api.post<StockMovement>('/maintenance/stock-movements/', body),
  },

  // Requisitions
  requisitions: {
    list: (params?: { maintenance_job?: string; status?: string; page?: number; page_size?: number }) =>
      api.get<PaginatedResponse<Requisition>>('/maintenance/requisitions/', params),
    get: (id: string) => api.get<Requisition>(`/maintenance/requisitions/${id}/`),
    create: (body: Partial<RequisitionRequest>) => api.post<Requisition>('/maintenance/requisitions/', body),
    createLine: (body: { requisition: string; part: string; quantity_requested: number | string; notes?: string }) =>
      api.post<RequisitionLine>('/maintenance/requisition-lines/', body),
    submit: (id: string) => api.post<Requisition>(`/maintenance/requisitions/${id}/submit/`),
    issue: (id: string, lines: { requisition_line_id: string; quantity: number }[]) =>
      api.post<Requisition>(`/maintenance/requisitions/${id}/issue/`, { lines }),
  },

  // Purchase Requests
  purchaseRequests: {
    list: (params?: { status?: string; page?: number; page_size?: number }) =>
      api.get<PaginatedResponse<PurchaseRequest>>('/maintenance/purchase-requests/', params),
    get: (id: string) => api.get<PurchaseRequest>(`/maintenance/purchase-requests/${id}/`),
    create: (body: any) => api.post<PurchaseRequest>('/maintenance/purchase-requests/', body),
    createLine: (body: { purchase_request: string; part: string; quantity: number | string; estimated_unit_cost?: number | string; notes?: string }) =>
      api.post<any>('/maintenance/purchase-request-lines/', body),
    submit: (id: string) => api.post<PurchaseRequest>(`/maintenance/purchase-requests/${id}/submit/`),
    receive: (
      id: string,
      body: {
        stock_location_id: string;
        lines: { purchase_request_line_id: string; quantity: number; unit_cost?: number }[];
      }
    ) => api.post<PurchaseRequest>(`/maintenance/purchase-requests/${id}/receive/`, body),
  },


  // Tyres
  tyres: {
    list: (params?: { vehicle?: string; status?: string; search?: string; page?: number; page_size?: number }) =>
      api.get<PaginatedResponse<Tyre>>('/maintenance/tyres/', params),
    get: (id: string) => api.get<Tyre>(`/maintenance/tyres/${id}/`),
    create: (body: Partial<TyreRequest>) => api.post<Tyre>('/maintenance/tyres/', body),
    fit: (
      id: string,
      body: {
        tyre_id?: string;
        vehicle_id: string;
        position: string;
        installed_at: string;
        installed_km: number;
        tread_mm?: number;
      }
    ) => api.post<TyreFitment>(`/maintenance/tyres/${id}/fit/`, body),
    remove: (
      id: string,
      body: {
        tyre_id?: string;
        removed_at: string;
        removed_km: number;
        tread_mm?: number;
        reason: string;
        next_status: 'in_stock' | 'retread' | 'scrap';
        vendor_id?: string;
      }
    ) => api.post<TyreFitment>(`/maintenance/tyres/${id}/remove/`, body),
    scrap: (id: string, body: { disposed_at: string; disposal_value?: number }) =>
      api.post<Tyre>(`/maintenance/tyres/${id}/scrap/`, body),
    costPerKm: (id: string) => api.get<{ tyre_id: string; cost_per_km: string | number }>(`/maintenance/tyres/${id}/cost-per-km/`),
    history: (id: string) => api.get<TyreFitment[]>(`/maintenance/tyres/${id}/history/`),
  },

  tyreFitments: {
    list: (params?: { tyre?: string; vehicle?: string; page?: number; page_size?: number }) =>
      api.get<PaginatedResponse<TyreFitment>>('/maintenance/tyre-fitments/', params),
    correctOdometer: (id: string, body: { corrected_km: number; reason: string }) =>
      api.post<TyreFitment>(`/maintenance/tyre-fitments/${id}/correct-odometer/`, body),
  },

  tyreRetreads: {
    list: (params?: { tyre?: string; page?: number; page_size?: number }) =>
      api.get<PaginatedResponse<TyreRetread>>('/maintenance/tyre-retreads/', params),
    receive: (id: string, body: { returned_at: string; cost?: number; accepted: boolean }) =>
      api.post<TyreRetread>(`/maintenance/tyre-retreads/${id}/receive/`, body),
  },

  // Asset Books
  assetBooks: {
    list: (params?: { vehicle?: string; page?: number; page_size?: number }) =>
      api.get<PaginatedResponse<VehicleAssetBook>>('/maintenance/asset-books/', params),
    get: (id: string) => api.get<VehicleAssetBook>(`/maintenance/asset-books/${id}/`),
    create: (body: Partial<VehicleAssetBookRequest>) => api.post<VehicleAssetBook>('/maintenance/asset-books/', body),
    dispose: (id: string, body: { disposal_date: string; disposal_value?: number; disposal_reason: string }) =>
      api.post<VehicleAssetBook>(`/maintenance/asset-books/${id}/dispose/`, body),
    replace: (id: string, body: { replaced_by_vehicle_id: string; replacement_date: string }) =>
      api.post<VehicleAssetBook>(`/maintenance/asset-books/${id}/replace/`, body),
    runDepreciation: (companyId: string, financialPeriodId: string) =>
      api.post<{ depreciation_entries_created: number }>('/maintenance/asset-books/run-depreciation/', {
        company_id: companyId,
        financial_period_id: financialPeriodId,
      }),
  },

  depreciationEntries: {
    list: (params?: { asset_book?: string; financial_period?: string; page?: number; page_size?: number }) =>
      api.get<PaginatedResponse<DepreciationEntry>>('/maintenance/depreciation-entries/', params),
  },
};
