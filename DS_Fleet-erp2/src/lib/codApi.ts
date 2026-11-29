import { api } from './apiClient';
import { config } from './config';
import type { DeliveryRunsheet } from './lastmileApi';

export interface RiderCashSettlement {
  id: string;
  runsheet: string;
  runsheet_no: string;
  rider_name: string;
  branch_name: string;
  expected_cash: number | string;
  received_cash: number | string;
  shortage_amount: number | string;
  settled_at: string;
  notes?: string;
}

export interface EligibleMerchantPayout {
  merchant_id: string;
  merchant_name: string;
  parcel_count: number;
  gross_cod_amount: number;
  total_freight_charges: number;
  total_cod_fees: number;
  total_return_charges: number;
  net_payable_amount: number;
}

export interface MerchantPayoutRecord {
  id: string;
  payout_no: string;
  merchant: string;
  merchant_name: string;
  gross_cod_amount: number | string;
  total_freight_charges: number | string;
  total_cod_fees: number | string;
  total_return_charges: number | string;
  net_payable_amount: number | string;
  parcel_count: number;
  status: string;
  bank_reference?: string;
  paid_at?: string;
  financial_posting_id?: string;
}

export const codApi = {
  async fetchCashierQueue(): Promise<{
    pending_runsheets: DeliveryRunsheet[];
    recent_settlements: RiderCashSettlement[];
  }> {
    return api.get('/api/v1/cod/cashier/pending-runsheets/');
  },

  async settleRunsheet(payload: {
    runsheet_id: string;
    physical_cash_received: number;
    notes?: string;
  }): Promise<{
    success: boolean;
    runsheet_no: string;
    expected_cash: number;
    received_cash: number;
    shortage: number;
  }> {
    return api.post('/api/v1/cod/cashier/settle/', payload);
  },

  async fetchEligiblePayouts(): Promise<EligibleMerchantPayout[]> {
    return api.get<EligibleMerchantPayout[]>('/api/v1/cod/payouts/eligible/');
  },

  async fetchPayoutHistory(): Promise<MerchantPayoutRecord[]> {
    const res = await api.get<{ results?: MerchantPayoutRecord[] } | MerchantPayoutRecord[]>('/api/v1/cod/payouts/');
    return Array.isArray(res) ? res : res.results || [];
  },

  async generatePayout(payload: { merchant_id: string; bank_reference?: string }): Promise<MerchantPayoutRecord> {
    return api.post<MerchantPayoutRecord>('/api/v1/cod/payouts/generate/', payload);
  },

  async downloadRemittanceAdvicePdf(payoutId: string, payoutNo: string): Promise<void> {
    const token = localStorage.getItem('access_token') || localStorage.getItem('token');
    const res = await fetch(`${config.apiBase}/cod/payouts/${payoutId}/advice-pdf/`, {
      headers: token ? { Authorization: `Bearer ${token}` } : {},
    });
    if (!res.ok) throw new Error('Failed to download Remittance Advice PDF.');
    const blob = await res.blob();
    const url = window.URL.createObjectURL(blob);
    const link = document.createElement('a');
    link.href = url;
    link.setAttribute('download', `${payoutNo}_remittance_advice.pdf`);
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);
    window.URL.revokeObjectURL(url);
  },
};
