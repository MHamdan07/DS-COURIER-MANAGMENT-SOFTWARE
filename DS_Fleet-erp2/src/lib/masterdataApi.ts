import { api } from './apiClient';
import type { components } from './api-types';

export type Vehicle = components['schemas']['Vehicle'] & {
  vehicle_type_name?: string | null;
  trailer_type_name?: string | null;
};
export type VehicleRequest = components['schemas']['VehicleRequest'];
export type VehicleAttachment = components['schemas']['VehicleAttachment'] & {
  trailer_type_name?: string | null;
};
export type Driver = components['schemas']['Driver'] & { cnic?: string | null };
export type DriverRequest = components['schemas']['DriverRequest'] & { cnic?: string | null };
export type DriverLicense = components['schemas']['DriverLicense'];
export type DriverAssignment = components['schemas']['DriverAssignment'];
export type DriverLookupItem = {
  id: string;
  full_name: string;
  employee_code: string;
  status: string;
  home_branch?: string | null;
  home_branch_code?: string | null;
};
export type Customer = components['schemas']['Customer'] & {
  ntn?: string | null;
  strn?: string | null;
  cnic?: string | null;
};
export type CustomerRequest = components['schemas']['CustomerRequest'] & {
  ntn?: string | null;
  strn?: string | null;
  cnic?: string | null;
};
export type CustomerContact = components['schemas']['CustomerContact'];
export type CustomerContactRequest = components['schemas']['CustomerContactRequest'];
export type Contract = components['schemas']['Contract'];
export type ContractRequest = components['schemas']['ContractRequest'];
export type RateCard = components['schemas']['RateCard'];
export type RateCardRequest = components['schemas']['RateCardRequest'];
export type RateCardLine = components['schemas']['RateCardLine'];
export type RateCardLineRequest = components['schemas']['RateCardLineRequest'];
export type Location = components['schemas']['Location'] & { code?: string | null; other_location_type?: string | null };
export type LocationRequest = components['schemas']['LocationRequest'] & { code?: string | null; other_location_type?: string | null };
export type Route = components['schemas']['Route'];
export type RouteRequest = components['schemas']['RouteRequest'];
export type Vendor = components['schemas']['Vendor'];
export type VendorRequest = components['schemas']['VendorRequest'];
export type VendorLookupItem = {
  id: string;
  name: string;
  vendor_type: Vendor['vendor_type'];
  vendor_code: string;
};
export type Document = components['schemas']['Document'];
export type DocumentRequest = components['schemas']['DocumentRequest'];
export type DocumentType = components['schemas']['DocumentType'];
export type DocumentTypeRequest = components['schemas']['DocumentTypeRequest'];
export type Incident = components['schemas']['Incident'];
export type VehicleType = components['schemas']['VehicleType'] & { category?: 'prime_mover' | 'truck_rigid' | 'trailer' | 'container' | 'other' };
export type VehicleTypeRequest = components['schemas']['VehicleTypeRequest'] & { category?: 'prime_mover' | 'truck_rigid' | 'trailer' | 'container' | 'other' };
export type City = components['schemas']['City'];
export type CityRequest = components['schemas']['CityRequest'];
export type TrackerDevice = components['schemas']['TrackerDevice'];
export type TrackerDeviceRequest = components['schemas']['TrackerDeviceRequest'];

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

export const masterdataApi = {
  vehicles: {
    list: (params?: { page?: number; page_size?: number; search?: string; current_status?: string; vehicle_type?: string }) =>
      api.get<PaginatedResponse<Vehicle>>('/masterdata/vehicles/', params),
    get: (id: string) => api.get<Vehicle>(`/masterdata/vehicles/${id}/`),
    create: (body: Partial<VehicleRequest>) => api.post<Vehicle>('/masterdata/vehicles/', body),
    update: (id: string, body: Partial<VehicleRequest>) => api.patch<Vehicle>(`/masterdata/vehicles/${id}/`, body),
    attachTrailer: (id: string, body: { trailer_id: string; change_type?: string; reason?: string }) =>
      api.post<VehicleAttachment>(`/masterdata/vehicles/${id}/attach-trailer/`, body),
    detachTrailer: (id: string, body?: { detached_at?: string }) =>
      api.post<VehicleAttachment>(`/masterdata/vehicles/${id}/detach-trailer/`, body || {}),
    updateOdometer: (id: string, body: { new_odometer_km: number; reason?: string }) =>
      api.post<Vehicle>(`/masterdata/vehicles/${id}/update-odometer/`, body),
    updateStatus: (id: string, body: { new_status: string }) =>
      api.post<Vehicle>(`/masterdata/vehicles/${id}/update-status/`, body),
    odometerHistory: (id: string) =>
      api.get<
        Array<{
          date: string;
          odometer_km: number;
          source: string;
          user?: string;
          notes?: string;
        }>
      >(`/masterdata/vehicles/${id}/odometer-history/`),
  },

  vehicleAttachments: {
    list: (params?: { prime_mover_id?: string; trailer_id?: string }) =>
      api.get<PaginatedResponse<VehicleAttachment> | VehicleAttachment[]>('/masterdata/vehicle-attachments/', params),
  },

  drivers: {
    list: (params?: { page?: number; page_size?: number; search?: string; status?: string }) =>
      api.get<PaginatedResponse<Driver>>('/masterdata/drivers/', params),
    lookup: () => api.get<DriverLookupItem[]>('/masterdata/drivers/lookup/'),
    get: (id: string) => api.get<Driver>(`/masterdata/drivers/${id}/`),
    create: (body: Partial<DriverRequest>) => api.post<Driver>('/masterdata/drivers/', body),
    update: (id: string, body: Partial<DriverRequest>) => api.patch<Driver>(`/masterdata/drivers/${id}/`, body),
    assign: (id: string, body: { vehicle_id: string; assigned_from?: string }) =>
      api.post<DriverAssignment>(`/masterdata/drivers/${id}/assign/`, body),
    unassign: (id: string, body?: { assigned_to?: string }) =>
      api.post<DriverAssignment>(`/masterdata/drivers/${id}/unassign/`, body || {}),
    addLicense: (id: string, body: { license_no: string; license_class?: string; issue_date?: string; expiry_date: string; is_current?: boolean }) =>
      api.post<DriverLicense>(`/masterdata/drivers/${id}/add-license/`, body),
  },

  driverLicenses: {
    list: (params?: { driver?: string; driver_id?: string }) =>
      api.get<PaginatedResponse<DriverLicense> | DriverLicense[]>('/masterdata/driver-licenses/', params),
  },

  driverAssignments: {
    list: (params?: { driver?: string; vehicle?: string }) =>
      api.get<PaginatedResponse<DriverAssignment> | DriverAssignment[]>('/masterdata/driver-assignments/', params),
  },

  customers: {
    list: (params?: { page?: number; page_size?: number; search?: string }) =>
      api.get<PaginatedResponse<Customer>>('/masterdata/customers/', params),
    get: (id: string) => api.get<Customer>(`/masterdata/customers/${id}/`),
    create: (body: Partial<CustomerRequest>) => api.post<Customer>('/masterdata/customers/', body),
    update: (id: string, body: Partial<CustomerRequest>) => api.patch<Customer>(`/masterdata/customers/${id}/`, body),
  },

  customerContacts: {
    list: (params?: { customer?: string }) =>
      api.get<PaginatedResponse<CustomerContact> | CustomerContact[]>('/masterdata/customer-contacts/', params),
    create: (body: Partial<CustomerContactRequest>) => api.post<CustomerContact>('/masterdata/customer-contacts/', body),
    update: (id: string, body: Partial<CustomerContactRequest>) => api.patch<CustomerContact>(`/masterdata/customer-contacts/${id}/`, body),
    delete: (id: string) => api.del(`/masterdata/customer-contacts/${id}/`),
  },

  contracts: {
    list: (params?: { customer?: string; page?: number; page_size?: number }) =>
      api.get<PaginatedResponse<Contract> | Contract[]>('/masterdata/contracts/', params),
    get: (id: string) => api.get<Contract>(`/masterdata/contracts/${id}/`),
    create: (body: Partial<ContractRequest>) => api.post<Contract>('/masterdata/contracts/', body),
    update: (id: string, body: Partial<ContractRequest>) => api.patch<Contract>(`/masterdata/contracts/${id}/`, body),
  },

  rateCards: {
    list: (params?: { contract?: string }) =>
      api.get<PaginatedResponse<RateCard> | RateCard[]>('/masterdata/rate-cards/', params),
    get: (id: string) => api.get<RateCard>(`/masterdata/rate-cards/${id}/`),
    create: (body: Partial<RateCardRequest>) => api.post<RateCard>('/masterdata/rate-cards/', body),
    activate: (id: string) => api.post<RateCard>(`/masterdata/rate-cards/${id}/activate/`, {}),
    newVersion: (id: string, body?: { valid_from?: string }) =>
      api.post<RateCard>(`/masterdata/rate-cards/${id}/new-version/`, body || {}),
    delete: (id: string) => api.del(`/masterdata/rate-cards/${id}/`),
  },

  rateCardLines: {
    list: (params?: { rate_card?: string }) =>
      api.get<PaginatedResponse<RateCardLine> | RateCardLine[]>('/masterdata/rate-card-lines/', params),
    create: (body: Partial<RateCardLineRequest>) => api.post<RateCardLine>('/masterdata/rate-card-lines/', body),
    update: (id: string, body: Partial<RateCardLineRequest>) => api.patch<RateCardLine>(`/masterdata/rate-card-lines/${id}/`, body),
    delete: (id: string) => api.del(`/masterdata/rate-card-lines/${id}/`),
  },

  locations: {
    list: (params?: { page?: number; page_size?: number; search?: string; location_type?: string }) =>
      api.get<PaginatedResponse<Location>>('/masterdata/locations/', params),
    get: (id: string) => api.get<Location>(`/masterdata/locations/${id}/`),
    create: (body: Partial<LocationRequest>) => api.post<Location>('/masterdata/locations/', body),
    update: (id: string, body: Partial<LocationRequest>) => api.patch<Location>(`/masterdata/locations/${id}/`, body),
  },

  routes: {
    list: (params?: { page?: number; page_size?: number; search?: string }) =>
      api.get<PaginatedResponse<Route>>('/masterdata/routes/', params),
    get: (id: string) => api.get<Route>(`/masterdata/routes/${id}/`),
    create: (body: Partial<RouteRequest>) => api.post<Route>('/masterdata/routes/', body),
    update: (id: string, body: Partial<RouteRequest>) => api.patch<Route>(`/masterdata/routes/${id}/`, body),
  },

  vendors: {
    list: (params?: { page?: number; page_size?: number; search?: string; vendor_type?: string; status?: string }) =>
      api.get<PaginatedResponse<Vendor>>('/masterdata/vendors/', params),
    lookup: (params?: { vendor_type?: string }) =>
      api.get<VendorLookupItem[]>('/masterdata/vendors/lookup/', params),
    get: (id: string) => api.get<Vendor>(`/masterdata/vendors/${id}/`),
    create: (body: Partial<VendorRequest>) => api.post<Vendor>('/masterdata/vendors/', body),
    update: (id: string, body: Partial<VendorRequest>) => api.patch<Vendor>(`/masterdata/vendors/${id}/`, body),
  },

  documents: {
    list: (params?: { entity_type?: string; entity_id?: string; page?: number; page_size?: number }) =>
      api.get<PaginatedResponse<Document> | Document[]>('/masterdata/documents/', params),
    get: (id: string) => api.get<Document>(`/masterdata/documents/${id}/`),
    create: (body: Partial<DocumentRequest>) => api.post<Document>('/masterdata/documents/', body),
    update: (id: string, body: Partial<DocumentRequest>) => api.patch<Document>(`/masterdata/documents/${id}/`, body),
    delete: (id: string) => api.del(`/masterdata/documents/${id}/`),
  },

  documentTypes: {
    list: (params?: { applies_to?: string; page_size?: number; search?: string }) =>
      api.get<PaginatedResponse<DocumentType> | DocumentType[]>('/masterdata/document-types/', params),
    create: (body: Partial<DocumentTypeRequest>) => api.post<DocumentType>('/masterdata/document-types/', body),
    update: (id: string, body: Partial<DocumentTypeRequest>) => api.patch<DocumentType>(`/masterdata/document-types/${id}/`, body),
  },

  incidents: {
    list: (params?: { driver?: string; vehicle?: string }) =>
      api.get<PaginatedResponse<Incident> | Incident[]>('/masterdata/incidents/', params),
  },

  vehicleTypes: {
    list: () => api.get<PaginatedResponse<VehicleType> | VehicleType[]>('/masterdata/vehicle-types/'),
    create: (body: Partial<VehicleTypeRequest>) => api.post<VehicleType>('/masterdata/vehicle-types/', body),
    update: (id: string, body: Partial<VehicleTypeRequest>) => api.patch<VehicleType>(`/masterdata/vehicle-types/${id}/`, body),
  },

  cities: {
    list: () => api.get<PaginatedResponse<City> | City[]>('/masterdata/cities/'),
    create: (body: Partial<CityRequest>) => api.post<City>('/masterdata/cities/', body),
    update: (id: string, body: Partial<CityRequest>) => api.patch<City>(`/masterdata/cities/${id}/`, body),
  },

  trackerDevices: {
    list: () => api.get<PaginatedResponse<TrackerDevice> | TrackerDevice[]>('/masterdata/tracker-devices/'),
    create: (body: Partial<TrackerDeviceRequest>) => api.post<TrackerDevice>('/masterdata/tracker-devices/', body),
    update: (id: string, body: Partial<TrackerDeviceRequest>) => api.patch<TrackerDevice>(`/masterdata/tracker-devices/${id}/`, body),
  },
};
