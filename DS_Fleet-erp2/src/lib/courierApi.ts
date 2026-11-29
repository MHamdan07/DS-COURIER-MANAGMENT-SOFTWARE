import { api } from './apiClient';
import { config } from './config';

export interface ParcelTrackingEvent {
  id: string;
  status: string;
  location_name: string;
  notes?: string;
  created_by_name?: string;
  created_at: string;
}

export interface ParcelDetail {
  id: string;
  tracking_number: string;
  merchant_reference_no?: string;
  company: string;
  origin_branch: string;
  origin_branch_name: string;
  destination_city: string;
  destination_city_name: string;
  destination_branch?: string;
  shipper: string;
  shipper_name: string;
  consignee_name: string;
  consignee_phone: string;
  consignee_alternate_phone?: string;
  consignee_address: string;
  destination_zone?: string;
  parcel_type: string;
  pieces: number;
  actual_weight_kg: number | string;
  length_cm: number | string;
  width_cm: number | string;
  height_cm: number | string;
  volumetric_weight_kg: number | string;
  chargeable_weight_kg: number | string;
  cod_amount: number | string;
  delivery_fee: number | string;
  cod_fee: number | string;
  total_charges: number | string;
  status: string;
  payment_status: string;
  delivery_attempts: number;
  special_instructions?: string;
  tracking_events?: ParcelTrackingEvent[];
  created_at: string;
  updated_at: string;
}

export interface ParcelBookingPayload {
  origin_branch: string;
  destination_city: string;
  shipper: string;
  merchant_reference_no?: string;
  consignee_name: string;
  consignee_phone: string;
  consignee_alternate_phone?: string;
  consignee_address: string;
  destination_zone?: string;
  parcel_type?: string;
  pieces?: number;
  actual_weight_kg: number;
  length_cm?: number;
  width_cm?: number;
  height_cm?: number;
  cod_amount: number;
  special_instructions?: string;
}

export interface TariffQuotePayload {
  origin_city: string;
  destination_city: string;
  actual_weight_kg: number;
  length_cm: number;
  width_cm: number;
  height_cm: number;
  cod_amount: number;
}

export interface TariffQuoteResponse {
  actual_weight_kg: number;
  volumetric_weight_kg: number;
  chargeable_weight_kg: number;
  delivery_fee: number;
  cod_fee: number;
  total_charges: number;
  tariff_name: string;
}

export interface PublicTrackingResult extends ParcelDetail {
  receiver_name?: string | null;
  delivered_at?: string | null;
}

export interface CourierAnalyticsResponse {
  total_parcels: number;
  total_dispatched: number;
  total_delivered: number;
  first_attempt_delivered: number;
  total_rto: number;
  total_ndr: number;
  dsr_percent: number;
  fadr_percent: number;
  rto_percent: number;
  status_breakdown: Record<string, number>;
}

export const courierApi = {
  getParcels: (query?: { status?: string; destination_city?: string; search?: string }) =>
    api.get<ParcelDetail[] | { results: ParcelDetail[]; count: number }>('/api/v1/courier/parcels/', query),

  getParcel: (id: string) =>
    api.get<ParcelDetail>(`/api/v1/courier/parcels/${id}/`),

  bookParcel: (payload: ParcelBookingPayload) =>
    api.post<ParcelDetail>('/api/v1/courier/parcels/book/', payload),

  getTariffQuote: (payload: TariffQuotePayload) =>
    api.post<TariffQuoteResponse>('/api/v1/courier/parcels/calculate-tariff/', payload),

  getLabelDownloadUrl: (id: string) =>
    `${config.apiBase}/courier/parcels/${id}/label/`,

  trackPublic: (trackingNumber: string) =>
    api.get<PublicTrackingResult>(`/api/v1/courier/track/${encodeURIComponent(trackingNumber)}/`),

  getAnalytics: () =>
    api.get<CourierAnalyticsResponse>('/api/v1/courier/analytics/'),
};
