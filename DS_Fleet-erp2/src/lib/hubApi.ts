import { api } from './apiClient';

export interface BagItem {
  id: string;
  parcel: string;
  tracking_number: string;
  consignee_name: string;
  destination_city_name: string;
  chargeable_weight_kg: number | string;
  cod_amount: number | string;
  scanned_at: string;
  is_received: boolean;
}

export interface Bag {
  id: string;
  bag_number: string;
  seal_number?: string;
  origin_branch: string;
  origin_branch_name: string;
  destination_branch: string;
  destination_branch_name: string;
  status: 'open' | 'sealed' | 'in_transit' | 'received' | 'debagged';
  total_parcels: number;
  total_weight_kg: number | string;
  sealed_at?: string;
  received_at?: string;
  debagged_at?: string;
  created_at: string;
  items?: BagItem[];
}

export interface ManifestItem {
  id: string;
  bag?: string;
  bag_number?: string;
  bag_total_parcels?: number;
  bag_total_weight_kg?: number | string;
  loose_parcel?: string;
  loose_parcel_cn?: string;
  scanned_at: string;
  is_received: boolean;
  discrepancy_note?: string;
}

export interface Manifest {
  id: string;
  manifest_number: string;
  origin_branch: string;
  origin_branch_name: string;
  destination_branch: string;
  destination_branch_name: string;
  vehicle_number: string;
  driver_name: string;
  driver_phone: string;
  container_seal_number?: string;
  status: 'draft' | 'dispatched' | 'received' | 'completed';
  total_bags: number;
  total_parcels: number;
  total_weight_kg: number | string;
  dispatched_at?: string;
  received_at?: string;
  remarks?: string;
  created_at: string;
  items?: ManifestItem[];
}

export interface ScanParcelResult {
  success: boolean;
  tracking_number: string;
  consignee_name: string;
  destination_city: string;
  chargeable_weight_kg: number;
  cod_amount: number;
  bag_total_parcels: number;
  bag_total_weight_kg: number;
  scanned_at: string;
  error?: string;
}

export interface DebagResult {
  success: boolean;
  bag_number: string;
  status: string;
  total_expected: number;
  total_received: number;
  missing_parcels: string[];
  excess_parcels: string[];
  has_discrepancy: boolean;
  reconciliation_summary: string;
  error?: string;
}

export const hubApi = {
  // Bags
  async fetchBags(params?: { status?: string; destination_branch?: string }): Promise<Bag[]> {
    const res = await api.get<{ results: Bag[] } | Bag[]>('/api/v1/hub/bags/', params);
    if (Array.isArray(res)) return res;
    return res.results || [];
  },

  async fetchBagDetail(id: string): Promise<Bag> {
    return api.get<Bag>(`/api/v1/hub/bags/${id}/`);
  },

  async createBag(data: { destination_branch: string }): Promise<Bag> {
    return api.post<Bag>('/api/v1/hub/bags/', data);
  },

  async scanParcelIntoBag(bagId: string, trackingNumber: string): Promise<ScanParcelResult> {
    return api.post<ScanParcelResult>(`/api/v1/hub/bags/${bagId}/scan/`, {
      tracking_number: trackingNumber,
    });
  },

  async sealBag(bagId: string, sealNumber: string): Promise<{ success: boolean; bag_number: string; seal_number: string }> {
    return api.post(`/api/v1/hub/bags/${bagId}/seal/`, { seal_number: sealNumber });
  },

  async debagBag(bagId: string, scannedTrackingNumbers: string[]): Promise<DebagResult> {
    return api.post<DebagResult>(`/api/v1/hub/bags/${bagId}/debag/`, {
      scanned_tracking_numbers: scannedTrackingNumbers,
    });
  },

  // Manifests
  async fetchManifests(params?: { status?: string }): Promise<Manifest[]> {
    const res = await api.get<{ results: Manifest[] } | Manifest[]>('/api/v1/hub/manifests/', params);
    if (Array.isArray(res)) return res;
    return res.results || [];
  },

  async fetchManifestDetail(id: string): Promise<Manifest> {
    return api.get<Manifest>(`/api/v1/hub/manifests/${id}/`);
  },

  async createManifest(data: {
    destination_branch_id: string;
    vehicle_number: string;
    driver_name: string;
    driver_phone: string;
    bag_ids: string[];
    container_seal_number?: string;
    remarks?: string;
  }): Promise<Manifest> {
    return api.post<Manifest>('/api/v1/hub/manifests/', data);
  },

  async dispatchManifest(manifestId: string): Promise<{ success: boolean; manifest_number: string; status: string }> {
    return api.post(`/api/v1/hub/manifests/${manifestId}/dispatch/`);
  },

  async receiveManifest(manifestId: string): Promise<{ success: boolean; manifest_number: string; status: string }> {
    return api.post(`/api/v1/hub/manifests/${manifestId}/receive/`);
  },

  // Inbound loose scan
  async inboundLooseScan(trackingNumber: string): Promise<{
    success: boolean;
    tracking_number: string;
    status: string;
    destination_city: string;
    consignee_name: string;
    cod_amount: number;
  }> {
    return api.post('/api/v1/hub/inbound-scan/', { tracking_number: trackingNumber });
  },
};
