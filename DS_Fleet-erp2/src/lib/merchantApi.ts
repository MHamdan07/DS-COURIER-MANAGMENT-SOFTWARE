import { api } from './apiClient';
import { config } from './config';
import type { ParcelDetail } from './courierApi';

export interface MerchantWalletSummary {
  customer_id: string;
  customer_name: string;
  available_payout_balance: number;
  gross_collected_cod: number;
  total_fees_deducted: number;
  pending_delivery_cod: number;
  total_remitted_cod: number;
  counts: {
    delivered: number;
    in_transit: number;
    failed_ndr: number;
    returned_rto: number;
    total_all_time: number;
  };
}

export interface MerchantProfileData {
  id: string;
  brand_name: string;
  customer: string;
  customer_name: string;
  api_key: string;
  webhook_url?: string;
  default_origin_branch?: string;
  origin_branch_name?: string;
  bank_name?: string;
  bank_account_title?: string;
  bank_account_number?: string;
  bank_iban?: string;
  payout_frequency: string;
  is_active: boolean;
  created_at: string;
}

export interface BulkUploadResult {
  success: boolean;
  created_count: number;
  total_cod_amount: number;
  tracking_numbers: string[];
  errors: string[];
}

export const merchantApi = {
  getWalletSummary: () =>
    api.get<MerchantWalletSummary>('/api/v1/merchant/wallet/balance/'),

  getShipments: (query?: { status?: string; search?: string }) =>
    api.get<ParcelDetail[]>('/api/v1/merchant/orders/', query),

  getProfile: () =>
    api.get<MerchantProfileData>('/api/v1/merchant/profile/'),

  updateProfile: (body: Partial<MerchantProfileData> & { rotate_api_key?: boolean }) =>
    api.patch<MerchantProfileData>('/api/v1/merchant/profile/', body),

  bulkUpload: async (file: File, originBranchId?: string): Promise<BulkUploadResult> => {
    const formData = new FormData();
    formData.append('file', file);
    if (originBranchId) {
      formData.append('origin_branch', originBranchId);
    }

    return api.post<BulkUploadResult>('/api/v1/merchant/bulk-upload/', formData);
  },

  downloadBulkLabels: async (trackingNumbers: string[]): Promise<void> => {
    const token = localStorage.getItem('access_token') || localStorage.getItem('token');
    const res = await fetch(`${config.apiBase}/merchant/labels/bulk/`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
      },
      body: JSON.stringify({ tracking_numbers: trackingNumbers }),
    });

    if (!res.ok) {
      throw new Error('Failed to generate combined thermal shipping labels PDF.');
    }

    const blob = await res.blob();
    const url = window.URL.createObjectURL(blob);
    const link = document.createElement('a');
    link.href = url;
    link.setAttribute('download', `momentum_bulk_labels_${trackingNumbers.length}.pdf`);
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);
    window.URL.revokeObjectURL(url);
  },
};
