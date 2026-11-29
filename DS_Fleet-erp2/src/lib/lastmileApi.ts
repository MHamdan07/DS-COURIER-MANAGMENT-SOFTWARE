import { api } from './apiClient';
import { config } from './config';

export type NDRReasonCode =
  | 'customer_unavailable'
  | 'refused'
  | 'incorrect_address'
  | 'phone_off'
  | 'premise_closed'
  | 'rescheduled';

export interface RunsheetItemDetail {
  id: string;
  parcel: string;
  tracking_number: string;
  consignee_name: string;
  consignee_phone: string;
  consignee_address: string;
  destination_city_name: string;
  cod_amount: number | string;
  parcel_status: string;
  delivery_attempts: number;
  special_instructions?: string;
  delivered_at?: string;
  attempt_at?: string;
  cash_collected: number | string;
  receiver_name?: string;
  receiver_signature?: string;
  delivery_photo?: string;
  delivery_latitude?: number | string;
  delivery_longitude?: number | string;
  ndr_reason?: NDRReasonCode;
  ndr_notes?: string;
}

export interface DeliveryRunsheet {
  id: string;
  runsheet_no: string;
  branch: string;
  branch_name: string;
  rider: string;
  rider_name: string;
  runsheet_date: string;
  status: 'draft' | 'dispatched' | 'reconciled';
  total_assigned: number;
  total_delivered: number;
  total_failed: number;
  total_expected_cash: number | string;
  total_collected_cash: number | string;
  dispatched_at?: string;
  reconciled_at?: string;
  created_at: string;
  items?: RunsheetItemDetail[];
}

export const lastmileApi = {
  async fetchRunsheets(params?: { status?: string; mine?: string }): Promise<DeliveryRunsheet[]> {
    const res = await api.get<{ results: DeliveryRunsheet[] } | DeliveryRunsheet[]>(
      '/api/v1/lastmile/runsheets/',
      params
    );
    return Array.isArray(res) ? res : res.results || [];
  },

  async fetchMyActiveRunsheets(): Promise<DeliveryRunsheet[]> {
    return api.get<DeliveryRunsheet[]>('/api/v1/lastmile/runsheets/my-active/');
  },

  async createRunsheet(data: { rider_id: string; tracking_numbers: string[] }): Promise<DeliveryRunsheet> {
    return api.post<DeliveryRunsheet>('/api/v1/lastmile/runsheets/', data);
  },

  async dispatchRunsheet(runsheetId: string): Promise<{ success: boolean; runsheet_no: string; status: string }> {
    return api.post(`/api/v1/lastmile/runsheets/${runsheetId}/dispatch/`);
  },

  async markDelivered(
    itemId: string,
    payload: {
      cash_collected: number;
      receiver_name: string;
      receiver_signature: string;
      delivery_photo?: File | null;
      latitude?: number | null;
      longitude?: number | null;
    }
  ): Promise<{ success: boolean; tracking_number: string; status: string }> {
    const formData = new FormData();
    formData.append('cash_collected', String(payload.cash_collected));
    formData.append('receiver_name', payload.receiver_name);
    formData.append('receiver_signature', payload.receiver_signature);
    if (payload.latitude != null) formData.append('latitude', payload.latitude.toFixed(7));
    if (payload.longitude != null) formData.append('longitude', payload.longitude.toFixed(7));
    if (payload.delivery_photo) formData.append('delivery_photo', payload.delivery_photo);

    const token = localStorage.getItem('access_token') || localStorage.getItem('token');
    const res = await fetch(`${config.apiBase}/lastmile/items/${itemId}/deliver/`, {
      method: 'POST',
      headers: token ? { Authorization: `Bearer ${token}` } : {},
      body: formData,
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.error || 'Failed to record delivery.');
    return data;
  },

  async markNDR(
    itemId: string,
    payload: {
      ndr_reason: NDRReasonCode;
      ndr_notes?: string;
      latitude?: number | null;
      longitude?: number | null;
    }
  ): Promise<{ success: boolean; tracking_number: string; status: string; rto_triggered: boolean }> {
    return api.post(`/api/v1/lastmile/items/${itemId}/ndr/`, {
      ndr_reason: payload.ndr_reason,
      ndr_notes: payload.ndr_notes || '',
      latitude: payload.latitude != null ? Number(payload.latitude.toFixed(7)) : null,
      longitude: payload.longitude != null ? Number(payload.longitude.toFixed(7)) : null,
    });
  },
};
