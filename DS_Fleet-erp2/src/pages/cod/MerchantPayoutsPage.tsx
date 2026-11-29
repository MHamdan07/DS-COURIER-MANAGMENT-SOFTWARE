import React, { useState, useEffect, useCallback } from 'react';
import { Calculator, FileDown, Send, BookOpen, CheckCircle2 } from 'lucide-react';
import { codApi, type EligibleMerchantPayout, type MerchantPayoutRecord } from '@/lib/codApi';
import { useToast } from '@/components/ui/Toast';

export const MerchantPayoutsPage: React.FC = () => {
  const addToast = useToast();
  const [eligible, setEligible] = useState<EligibleMerchantPayout[]>([]);
  const [history, setHistory] = useState<MerchantPayoutRecord[]>([]);
  const [loading, setLoading] = useState(true);
  const [processingId, setProcessingId] = useState<string | null>(null);

  const loadData = useCallback(async () => {
    try {
      setLoading(true);
      const [elig, hist] = await Promise.all([
        codApi.fetchEligiblePayouts(),
        codApi.fetchPayoutHistory(),
      ]);
      setEligible(elig);
      setHistory(hist);
    } catch (err) {
      console.error('Failed to load payouts:', err);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadData();
  }, [loadData]);

  const handleGeneratePayout = async (merchant: EligibleMerchantPayout) => {
    const bankRef = window.prompt(
      `Confirm IBFT / Bank Transfer Reference for ${merchant.merchant_name} (Net: PKR ${merchant.net_payable_amount.toLocaleString()}):`,
      `IBFT-${new Date().toISOString().slice(0, 10)}`
    );
    if (bankRef === null) return;

    try {
      setProcessingId(merchant.merchant_id);
      const payout = await codApi.generatePayout({
        merchant_id: merchant.merchant_id,
        bank_reference: bankRef,
      });
      addToast({
        type: 'success',
        title: `Payout ${payout.payout_no} generated & posted to General Ledger!`,
      });
      await loadData();
    } catch (err: unknown) {
      addToast({ type: 'error', title: err instanceof Error ? err.message : 'Payout failed.' });
    } finally {
      setProcessingId(null);
    }
  };

  return (
    <div className="p-6 max-w-7xl mx-auto space-y-6">
      <div className="border-b pb-5">
        <div className="flex items-center gap-2">
          <Calculator className="w-8 h-8 text-indigo-600" />
          <h1 className="text-2xl font-bold text-slate-900">Merchant COD Remittances & GL Posting</h1>
        </div>
        <p className="text-sm text-slate-500 mt-1">
          Settle deposited COD balances, post double-entry journal entries to General Ledger, and download PDF Remittance Advice.
        </p>
      </div>

      {/* Eligible Merchants */}
      <div className="bg-white rounded-xl border border-slate-200 shadow-sm overflow-hidden">
        <div className="px-6 py-4 border-b border-slate-200 font-bold text-slate-900">
          Merchants Ready for Remittance ({eligible.length})
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="bg-slate-50 text-slate-600 text-xs font-semibold uppercase">
              <tr>
                <th className="px-6 py-3">Merchant</th>
                <th className="px-6 py-3">Parcels</th>
                <th className="px-6 py-3">Gross COD</th>
                <th className="px-6 py-3">Freight + COD Fees</th>
                <th className="px-6 py-3">Net Payable</th>
                <th className="px-6 py-3 text-right">Action</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {loading ? (
                <tr>
                  <td colSpan={6} className="px-6 py-8 text-center text-slate-400">Loading...</td>
                </tr>
              ) : eligible.length === 0 ? (
                <tr>
                  <td colSpan={6} className="px-6 py-8 text-center text-slate-400 italic">
                    No deposited COD balances pending payout.
                  </td>
                </tr>
              ) : (
                eligible.map((m) => (
                  <tr key={m.merchant_id} className="hover:bg-slate-50">
                    <td className="px-6 py-4 font-bold text-slate-900">{m.merchant_name}</td>
                    <td className="px-6 py-4">{m.parcel_count}</td>
                    <td className="px-6 py-4 font-mono">PKR {m.gross_cod_amount.toLocaleString()}</td>
                    <td className="px-6 py-4 font-mono text-rose-600">
                      -PKR {(m.total_freight_charges + m.total_cod_fees + m.total_return_charges).toLocaleString()}
                    </td>
                    <td className="px-6 py-4 font-mono font-bold text-emerald-700">
                      PKR {m.net_payable_amount.toLocaleString()}
                    </td>
                    <td className="px-6 py-4 text-right">
                      <button
                        onClick={() => handleGeneratePayout(m)}
                        disabled={processingId === m.merchant_id}
                        className="px-4 py-1.5 text-xs font-bold text-white bg-indigo-600 hover:bg-indigo-700 disabled:opacity-50 rounded-lg inline-flex items-center gap-1"
                      >
                        <Send className="w-3.5 h-3.5" />
                        {processingId === m.merchant_id ? 'Processing...' : 'Pay & Post GL'}
                      </button>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>

      {/* Payout History */}
      <div className="bg-white rounded-xl border border-slate-200 shadow-sm overflow-hidden">
        <div className="px-6 py-4 border-b border-slate-200 font-bold text-slate-900">
          Completed Remittance History
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="bg-slate-50 text-slate-600 text-xs font-semibold uppercase">
              <tr>
                <th className="px-6 py-3">Payout #</th>
                <th className="px-6 py-3">Merchant</th>
                <th className="px-6 py-3">Parcels</th>
                <th className="px-6 py-3">Net Remitted</th>
                <th className="px-6 py-3">Bank Ref / GL</th>
                <th className="px-6 py-3 text-right">Statement</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {history.map((p) => (
                <tr key={p.id}>
                  <td className="px-6 py-3 font-mono font-bold text-indigo-700">{p.payout_no}</td>
                  <td className="px-6 py-3 font-medium">{p.merchant_name}</td>
                  <td className="px-6 py-3">{p.parcel_count}</td>
                  <td className="px-6 py-3 font-mono font-bold text-emerald-700">
                    PKR {Number(p.net_payable_amount).toLocaleString()}
                  </td>
                  <td className="px-6 py-3 text-xs">
                    <div className="font-mono">{p.bank_reference || 'N/A'}</div>
                    {p.financial_posting_id && (
                      <span className="inline-flex items-center gap-1 text-emerald-600 font-semibold">
                        <BookOpen className="w-3 h-3" />
                        GL Posted <CheckCircle2 className="w-3 h-3" />
                      </span>
                    )}
                  </td>
                  <td className="px-6 py-3 text-right">
                    <button
                      onClick={() => codApi.downloadRemittanceAdvicePdf(p.id, p.payout_no)}
                      className="px-3 py-1.5 text-xs font-semibold text-indigo-700 bg-indigo-50 hover:bg-indigo-100 rounded-lg inline-flex items-center gap-1"
                    >
                      <FileDown className="w-3.5 h-3.5" />
                      PDF Advice
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
};
