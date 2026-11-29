import React, { useState, useEffect, useCallback } from 'react';
import { Banknote, CheckCircle2, AlertTriangle, Lock } from 'lucide-react';
import { codApi, type RiderCashSettlement } from '@/lib/codApi';
import type { DeliveryRunsheet } from '@/lib/lastmileApi';
import { useToast } from '@/components/ui/Toast';

export const CashierSettlementPage: React.FC = () => {
  const addToast = useToast();
  const [pendingRunsheets, setPendingRunsheets] = useState<DeliveryRunsheet[]>([]);
  const [recentSettlements, setRecentSettlements] = useState<RiderCashSettlement[]>([]);
  const [loading, setLoading] = useState(true);

  const [selectedSheet, setSelectedSheet] = useState<DeliveryRunsheet | null>(null);
  const [cashInput, setCashInput] = useState('');
  const [notes, setNotes] = useState('');
  const [settling, setSettling] = useState(false);

  const loadData = useCallback(async () => {
    try {
      setLoading(true);
      const res = await codApi.fetchCashierQueue();
      setPendingRunsheets(res.pending_runsheets || []);
      setRecentSettlements(res.recent_settlements || []);
    } catch (err) {
      console.error('Failed to load cashier queue:', err);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadData();
  }, [loadData]);

  const handleOpenSettle = (rs: DeliveryRunsheet) => {
    setSelectedSheet(rs);
    setCashInput(String(rs.total_collected_cash || rs.total_expected_cash || '0'));
    setNotes('');
  };

  const handleConfirmSettle = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedSheet) return;
    try {
      setSettling(true);
      const res = await codApi.settleRunsheet({
        runsheet_id: selectedSheet.id,
        physical_cash_received: Number(cashInput || 0),
        notes,
      });
      addToast({
        type: res.shortage > 0 ? 'error' : 'success',
        title:
          res.shortage > 0
            ? `Settled ${res.runsheet_no} with cash shortage of PKR ${res.shortage.toLocaleString()}`
            : `Settled ${res.runsheet_no} cleanly (PKR ${res.received_cash.toLocaleString()}).`,
      });
      setSelectedSheet(null);
      await loadData();
    } catch (err: unknown) {
      addToast({ type: 'error', title: err instanceof Error ? err.message : 'Settlement failed.' });
    } finally {
      setSettling(false);
    }
  };

  return (
    <div className="p-6 max-w-7xl mx-auto space-y-6">
      <div className="border-b pb-5">
        <div className="flex items-center gap-2">
          <Banknote className="w-8 h-8 text-emerald-600" />
          <h1 className="text-2xl font-bold text-slate-900">Branch Cashier — Rider Cash Close</h1>
        </div>
        <p className="text-sm text-slate-500 mt-1">
          Reconcile physical COD cash handed over by riders, lock runsheets, and mark parcels Deposited.
        </p>
      </div>

      {/* Pending Runsheets */}
      <div className="bg-white rounded-xl border border-slate-200 shadow-sm overflow-hidden">
        <div className="px-6 py-4 border-b border-slate-200 font-bold text-slate-900">
          Dispatched Runsheets Awaiting Cash Close ({pendingRunsheets.length})
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="bg-slate-50 text-slate-600 text-xs font-semibold uppercase">
              <tr>
                <th className="px-6 py-3">Runsheet #</th>
                <th className="px-6 py-3">Rider</th>
                <th className="px-6 py-3">Delivered</th>
                <th className="px-6 py-3">Rider Reported COD</th>
                <th className="px-6 py-3 text-right">Action</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {loading ? (
                <tr>
                  <td colSpan={5} className="px-6 py-8 text-center text-slate-400">Loading...</td>
                </tr>
              ) : pendingRunsheets.length === 0 ? (
                <tr>
                  <td colSpan={5} className="px-6 py-8 text-center text-slate-400 italic">
                    All dispatched runsheets have been settled.
                  </td>
                </tr>
              ) : (
                pendingRunsheets.map((rs) => (
                  <tr key={rs.id} className="hover:bg-slate-50">
                    <td className="px-6 py-4 font-mono font-bold text-indigo-700">{rs.runsheet_no}</td>
                    <td className="px-6 py-4 font-medium text-slate-800">{rs.rider_name}</td>
                    <td className="px-6 py-4">{rs.total_delivered} / {rs.total_assigned}</td>
                    <td className="px-6 py-4 font-mono font-bold text-emerald-700">
                      PKR {Number(rs.total_collected_cash).toLocaleString()}
                    </td>
                    <td className="px-6 py-4 text-right">
                      <button
                        onClick={() => handleOpenSettle(rs)}
                        className="px-4 py-1.5 text-xs font-bold text-white bg-emerald-600 hover:bg-emerald-700 rounded-lg inline-flex items-center gap-1"
                      >
                        <Lock className="w-3.5 h-3.5" />
                        Settle & Close
                      </button>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>

      {/* Recent Settlements */}
      <div className="bg-white rounded-xl border border-slate-200 shadow-sm overflow-hidden">
        <div className="px-6 py-4 border-b border-slate-200 font-bold text-slate-900">
          Recent Cashier Settlements
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="bg-slate-50 text-slate-600 text-xs font-semibold uppercase">
              <tr>
                <th className="px-6 py-3">Runsheet #</th>
                <th className="px-6 py-3">Rider</th>
                <th className="px-6 py-3">Expected COD</th>
                <th className="px-6 py-3">Physical Received</th>
                <th className="px-6 py-3">Shortage</th>
                <th className="px-6 py-3">Settled At</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {recentSettlements.map((s) => {
                const shortage = Number(s.shortage_amount || 0);
                return (
                  <tr key={s.id}>
                    <td className="px-6 py-3 font-mono font-bold">{s.runsheet_no}</td>
                    <td className="px-6 py-3">{s.rider_name}</td>
                    <td className="px-6 py-3 font-mono">PKR {Number(s.expected_cash).toLocaleString()}</td>
                    <td className="px-6 py-3 font-mono font-bold text-emerald-700">
                      PKR {Number(s.received_cash).toLocaleString()}
                    </td>
                    <td className="px-6 py-3 font-mono">
                      {shortage > 0 ? (
                        <span className="inline-flex items-center gap-1 text-rose-600 font-bold">
                          <AlertTriangle className="w-3.5 h-3.5" />
                          PKR {shortage.toLocaleString()}
                        </span>
                      ) : (
                        <span className="inline-flex items-center gap-1 text-emerald-600 font-semibold">
                          <CheckCircle2 className="w-3.5 h-3.5" />
                          Balanced
                        </span>
                      )}
                    </td>
                    <td className="px-6 py-3 text-xs text-slate-400">
                      {new Date(s.settled_at).toLocaleString()}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </div>

      {/* Settle Cash Modal */}
      {selectedSheet && (
        <div className="fixed inset-0 z-50 bg-slate-900/60 backdrop-blur-sm flex items-center justify-center p-4">
          <form
            onSubmit={handleConfirmSettle}
            className="bg-white rounded-2xl max-w-md w-full p-6 space-y-4 shadow-2xl border border-slate-200"
          >
            <h3 className="text-lg font-bold text-slate-900">
              Cash Close — {selectedSheet.runsheet_no}
            </h3>
            <p className="text-xs text-slate-500">
              Rider: {selectedSheet.rider_name} • Delivered Parcels: {selectedSheet.total_delivered}
            </p>

            <div>
              <label className="block text-xs font-semibold uppercase text-slate-600 mb-1">
                Physical Cash Received by Cashier (PKR) *
              </label>
              <input
                type="number"
                step="0.01"
                required
                value={cashInput}
                onChange={(e) => setCashInput(e.target.value)}
                className="w-full px-4 py-2.5 border border-slate-300 rounded-xl text-base font-mono font-bold text-emerald-700"
              />
            </div>

            <div>
              <label className="block text-xs font-semibold uppercase text-slate-600 mb-1">
                Cashier Remarks
              </label>
              <textarea
                rows={2}
                value={notes}
                onChange={(e) => setNotes(e.target.value)}
                placeholder="Optional discrepancy or denomination notes..."
                className="w-full px-3 py-2 border border-slate-300 rounded-xl text-sm"
              />
            </div>

            <div className="flex justify-end gap-2 pt-2">
              <button
                type="button"
                onClick={() => setSelectedSheet(null)}
                className="px-4 py-2 text-sm text-slate-600 hover:bg-slate-100 rounded-lg"
              >
                Cancel
              </button>
              <button
                type="submit"
                disabled={settling}
                className="px-5 py-2 text-sm font-bold text-white bg-emerald-600 hover:bg-emerald-700 disabled:opacity-50 rounded-lg"
              >
                {settling ? 'Settling...' : 'Confirm & Lock Runsheet'}
              </button>
            </div>
          </form>
        </div>
      )}
    </div>
  );
};
