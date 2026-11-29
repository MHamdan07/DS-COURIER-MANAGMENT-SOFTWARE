import React, { useState, useEffect, useCallback } from 'react';
import { useNavigate } from 'react-router-dom';
import { Bike, Plus, Send, Smartphone, CheckCircle2, Clock } from 'lucide-react';
import { lastmileApi, type DeliveryRunsheet } from '@/lib/lastmileApi';
import { api } from '@/lib/apiClient';
import { useToast } from '@/components/ui/Toast';

interface UserOption {
  id: string;
  username: string;
  full_name?: string;
}

export const RunsheetDispatchPage: React.FC = () => {
  const navigate = useNavigate();
  const addToast = useToast();
  const [runsheets, setRunsheets] = useState<DeliveryRunsheet[]>([]);
  const [riders, setRiders] = useState<UserOption[]>([]);
  const [loading, setLoading] = useState(true);

  const [isModalOpen, setIsModalOpen] = useState(false);
  const [selectedRiderId, setSelectedRiderId] = useState('');
  const [trackingInput, setTrackingInput] = useState('');
  const [submitting, setSubmitting] = useState(false);

  const loadData = useCallback(async () => {
    try {
      setLoading(true);
      const [sheets, usersRes] = await Promise.all([
        lastmileApi.fetchRunsheets(),
        api.get<{ results?: UserOption[] } | UserOption[]>('/api/v1/platform/users/').catch(() => []),
      ]);
      setRunsheets(sheets);
      const list = Array.isArray(usersRes) ? usersRes : usersRes.results || [];
      setRiders(list);
      if (list.length > 0 && !selectedRiderId) {
        setSelectedRiderId(list[0].id);
      }
    } catch (err) {
      console.error('Failed to load runsheets:', err);
    } finally {
      setLoading(false);
    }
  }, [selectedRiderId]);

  useEffect(() => {
    loadData();
  }, [loadData]);

  const handleCreateRunsheet = async (e: React.FormEvent) => {
    e.preventDefault();
    const cns = trackingInput
      .split(/[\n,\s]+/)
      .map((s) => s.trim().toUpperCase())
      .filter(Boolean);
    if (!selectedRiderId || cns.length === 0) {
      addToast({ type: 'error', title: 'Select a rider and enter at least one tracking number.' });
      return;
    }

    try {
      setSubmitting(true);
      await lastmileApi.createRunsheet({ rider_id: selectedRiderId, tracking_numbers: cns });
      addToast({ type: 'success', title: `Runsheet created with ${cns.length} parcel(s).` });
      setIsModalOpen(false);
      setTrackingInput('');
      await loadData();
    } catch (err: unknown) {
      addToast({ type: 'error', title: err instanceof Error ? err.message : 'Failed to create runsheet.' });
    } finally {
      setSubmitting(false);
    }
  };

  const handleDispatch = async (id: string) => {
    try {
      await lastmileApi.dispatchRunsheet(id);
      addToast({ type: 'success', title: 'Runsheet dispatched! Parcels are now Out for Delivery.' });
      await loadData();
    } catch (err: unknown) {
      addToast({ type: 'error', title: err instanceof Error ? err.message : 'Dispatch failed.' });
    }
  };

  return (
    <div className="p-6 max-w-7xl mx-auto space-y-6">
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4 border-b pb-5">
        <div>
          <div className="flex items-center gap-2">
            <Bike className="w-8 h-8 text-indigo-600" />
            <h1 className="text-2xl font-bold text-slate-900">Last-Mile Rider Runsheets</h1>
          </div>
          <p className="text-sm text-slate-500 mt-1">
            Assign 40–80 parcels to delivery riders and dispatch daily delivery sheets.
          </p>
        </div>

        <div className="flex items-center gap-2.5">
          <button
            onClick={() => navigate('/app/rider/sheet')}
            className="flex items-center gap-1.5 px-4 py-2.5 text-sm font-semibold text-indigo-700 bg-indigo-50 hover:bg-indigo-100 rounded-xl"
          >
            <Smartphone className="w-4 h-4" />
            Open Rider Mobile PWA
          </button>
          <button
            onClick={() => setIsModalOpen(true)}
            className="flex items-center gap-1.5 px-4 py-2.5 text-sm font-bold text-white bg-indigo-600 hover:bg-indigo-700 rounded-xl shadow-sm"
          >
            <Plus className="w-4 h-4" />
            Create Runsheet
          </button>
        </div>
      </div>

      {/* Runsheets Table */}
      <div className="bg-white rounded-xl border border-slate-200 shadow-sm overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="bg-slate-50 text-slate-600 text-xs font-semibold uppercase">
              <tr>
                <th className="px-6 py-3">Runsheet #</th>
                <th className="px-6 py-3">Rider</th>
                <th className="px-6 py-3">Date</th>
                <th className="px-6 py-3">Progress (Del / Fail / Total)</th>
                <th className="px-6 py-3">COD Cash (Col / Exp)</th>
                <th className="px-6 py-3">Status</th>
                <th className="px-6 py-3 text-right">Action</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {loading ? (
                <tr>
                  <td colSpan={7} className="px-6 py-8 text-center text-slate-400">
                    Loading runsheets...
                  </td>
                </tr>
              ) : runsheets.length === 0 ? (
                <tr>
                  <td colSpan={7} className="px-6 py-8 text-center text-slate-400 italic">
                    No runsheets created yet. Click "Create Runsheet" to assign parcels to a rider.
                  </td>
                </tr>
              ) : (
                runsheets.map((rs) => (
                  <tr key={rs.id} className="hover:bg-slate-50">
                    <td className="px-6 py-4 font-mono font-bold text-indigo-700">{rs.runsheet_no}</td>
                    <td className="px-6 py-4 font-medium text-slate-800">{rs.rider_name}</td>
                    <td className="px-6 py-4 text-slate-500">{rs.runsheet_date}</td>
                    <td className="px-6 py-4 font-mono text-xs">
                      <span className="text-emerald-600 font-bold">{rs.total_delivered}</span> /{' '}
                      <span className="text-rose-600 font-bold">{rs.total_failed}</span> /{' '}
                      <span className="font-bold">{rs.total_assigned}</span>
                    </td>
                    <td className="px-6 py-4 font-mono text-xs">
                      PKR {Number(rs.total_collected_cash).toLocaleString()} /{' '}
                      {Number(rs.total_expected_cash).toLocaleString()}
                    </td>
                    <td className="px-6 py-4">
                      <span
                        className={`inline-flex items-center gap-1 px-2.5 py-1 rounded-full text-xs font-bold ${
                          rs.status === 'draft'
                            ? 'bg-amber-100 text-amber-800'
                            : rs.status === 'dispatched'
                            ? 'bg-blue-100 text-blue-800'
                            : 'bg-emerald-100 text-emerald-800'
                        }`}
                      >
                        {rs.status === 'draft' ? <Clock className="w-3 h-3" /> : <CheckCircle2 className="w-3 h-3" />}
                        {rs.status.toUpperCase()}
                      </span>
                    </td>
                    <td className="px-6 py-4 text-right">
                      {rs.status === 'draft' && (
                        <button
                          onClick={() => handleDispatch(rs.id)}
                          className="px-3 py-1.5 text-xs font-bold text-white bg-blue-600 hover:bg-blue-700 rounded-lg inline-flex items-center gap-1"
                        >
                          <Send className="w-3.5 h-3.5" />
                          Dispatch
                        </button>
                      )}
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>

      {/* Create Runsheet Modal */}
      {isModalOpen && (
        <div className="fixed inset-0 z-50 bg-slate-900/60 backdrop-blur-sm flex items-center justify-center p-4">
          <form
            onSubmit={handleCreateRunsheet}
            className="bg-white rounded-2xl max-w-lg w-full p-6 space-y-4 shadow-2xl border border-slate-200"
          >
            <h3 className="text-lg font-bold text-slate-900">Create Delivery Runsheet</h3>

            <div>
              <label className="block text-xs font-semibold uppercase text-slate-600 mb-1">
                Assign Delivery Rider *
              </label>
              <select
                required
                value={selectedRiderId}
                onChange={(e) => setSelectedRiderId(e.target.value)}
                className="w-full px-3 py-2.5 border border-slate-300 rounded-xl text-sm bg-white"
              >
                <option value="">Select Rider...</option>
                {riders.map((r) => (
                  <option key={r.id} value={r.id}>
                    {r.full_name || r.username}
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label className="block text-xs font-semibold uppercase text-slate-600 mb-1">
                Scan / Paste Consignment Numbers (comma or newline separated) *
              </label>
              <textarea
                rows={5}
                required
                value={trackingInput}
                onChange={(e) => setTrackingInput(e.target.value)}
                placeholder="CN-2026-000001&#10;CN-2026-000002"
                className="w-full px-3 py-2 border border-slate-300 rounded-xl text-sm font-mono"
              />
            </div>

            <div className="flex justify-end gap-2 pt-2">
              <button
                type="button"
                onClick={() => setIsModalOpen(false)}
                className="px-4 py-2 text-sm text-slate-600 hover:bg-slate-100 rounded-lg"
              >
                Cancel
              </button>
              <button
                type="submit"
                disabled={submitting}
                className="px-5 py-2 text-sm font-bold text-white bg-indigo-600 hover:bg-indigo-700 disabled:opacity-50 rounded-lg"
              >
                {submitting ? 'Creating...' : 'Create Runsheet'}
              </button>
            </div>
          </form>
        </div>
      )}
    </div>
  );
};
