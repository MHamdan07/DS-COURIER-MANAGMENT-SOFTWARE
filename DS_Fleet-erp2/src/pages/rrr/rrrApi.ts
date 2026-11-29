import { opsApi, extractResults, extractCount, type RRR } from '@/lib/opsApi';
import { masterdataApi } from '@/lib/masterdataApi';

export const RRR_STATUSES = ['draft', 'submitted', 'approved', 'rejected', 'in_progress', 'completed', 'cancelled'] as const;
export type RrrStatus = (typeof RRR_STATUSES)[number];

export const RRR_PRIORITIES = ['low', 'normal', 'high', 'urgent'] as const;
export type RrrPriority = (typeof RRR_PRIORITIES)[number];

export interface RrrCustomer {
  id: string;
  name: string;
  industry?: string | null;
  city?: string | null;
  contactName?: string | null;
  contractType?: string | null;
}

export interface RrrListItem {
  id: string;
  ref: string;
  customerId: string;
  customerName: string;
  pickup: string;
  destination: string;
  route: string | null;
  vehicleType: string;
  driverRequired: boolean;
  numberOfVehicles: number;
  requiredDate: string;
  priority: RrrPriority;
  status: RrrStatus;
  createdAt: string;
  updatedAt: string;
}

export interface RrrListResponse {
  items: RrrListItem[];
  page: number;
  limit: number;
  total: number;
  totalPages: number;
}

function mapToRrrListItem(r: RRR): RrrListItem {
  return {
    id: r.id,
    ref: r.rrr_no,
    customerId: r.customer,
    customerName: r.customer_name,
    pickup: r.pickup_location_name,
    destination: r.destination_location_name,
    route: r.route ?? null,
    vehicleType: r.lines?.[0]?.vehicle_type_name ?? '—',
    driverRequired: r.lines?.[0]?.driver_required ?? true,
    numberOfVehicles: r.lines?.reduce((acc, l) => acc + (l.quantity || 1), 0) ?? 0,
    requiredDate: r.required_at,
    priority: (r.priority as RrrPriority) || 'normal',
    status: (r.status as RrrStatus) || 'draft',
    createdAt: r.created_at,
    updatedAt: r.updated_at,
  };
}

export const rrrApi = {
  list: async (query?: { page?: number; limit?: number; q?: string; status?: string; priority?: string }, signal?: AbortSignal): Promise<RrrListResponse> => {
    const page = query?.page ?? 1;
    const pageSize = query?.limit ?? 10;
    const res = await opsApi.rrrs.list({
      page,
      page_size: pageSize,
      search: query?.q,
      status: query?.status,
      priority: query?.priority,
    }, signal);

    const items = extractResults(res).map(mapToRrrListItem);
    const total = extractCount(res);
    const totalPages = Math.max(1, Math.ceil(total / pageSize));

    return {
      items,
      page,
      limit: pageSize,
      total,
      totalPages,
    };
  },

  get: async (id: string, signal?: AbortSignal) => {
    const rrr = await opsApi.rrrs.get(id, signal);
    return { rrr };
  },

  customers: async (): Promise<{ items: RrrCustomer[] }> => {
    const res = await masterdataApi.customers.list({ page_size: 200 });
    const items = extractResults(res).map((c: any) => ({
      id: c.id,
      name: c.name,
      industry: c.industry || null,
      city: c.city_name || null,
      contactName: c.primary_contact_name || null,
      contractType: null,
    }));
    return { items };
  },
};

export type Rrr = RrrListItem;

