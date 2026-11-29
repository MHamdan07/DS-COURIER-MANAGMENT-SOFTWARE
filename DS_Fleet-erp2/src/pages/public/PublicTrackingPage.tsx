import React, { useState, useEffect, useCallback } from 'react';
import { useParams, useSearchParams } from 'react-router-dom';
import {
  Search,
  Package,
  MapPin,
  Truck,
  CheckCircle2,
  Clock,
  AlertCircle,
  UserCheck,
  Building2,
} from 'lucide-react';
import { courierApi, type PublicTrackingResult } from '@/lib/courierApi';

const MILESTONES = [
  { key: 'booked', label: 'Booked', desc: 'Shipment booked & airwaybill generated' },
  { key: 'origin_hub', label: 'Origin Hub', desc: 'Arrived & sorted at origin hub' },
  { key: 'in_transit', label: 'In Transit', desc: 'Dispatched via inter-city linehaul' },
  { key: 'destination_hub', label: 'Destination Hub', desc: 'Received at destination city hub' },
  { key: 'out_for_delivery', label: 'Out for Delivery', desc: 'Handed over to delivery rider' },
  { key: 'delivered', label: 'Delivered', desc: 'Delivered to consignee' },
];

function resolveCompletedStepIndex(parcel: PublicTrackingResult): number {
  const s = (parcel.status || '').toLowerCase();
  if (s === 'delivered') return 5;
  if (s === 'out_for_delivery' || s === 'failed_ndr') return 4;
  if (s === 'in_transit') return 2;
  if (s === 'arrived_hub') {
    const events = parcel.tracking_events || [];
    const hasTransit = events.some((ev) => ev.status === 'in_transit');
    return hasTransit ? 3 : 1;
  }
  return 0;
}

export const PublicTrackingPage: React.FC = () => {
  const { trackingNumber: paramCn } = useParams<{ trackingNumber?: string }>();
  const [searchParams] = useSearchParams();
  const initialCn = paramCn || searchParams.get('cn') || '';

  const [queryCn, setQueryCn] = useState(initialCn);
  const [loading, setLoading] = useState(false);
  const [result, setResult] = useState<PublicTrackingResult | null>(null);
  const [error, setError] = useState('');

  const performLookup = useCallback(async (cnToSearch: string) => {
    const clean = cnToSearch.trim().toUpperCase();
    if (!clean) return;
    setLoading(true);
    setError('');
    setResult(null);
    try {
      const data = await courierApi.trackPublic(clean);
      setResult(data);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : `No shipment found matching '${clean}'.`);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    if (initialCn) {
      performLookup(initialCn);
    }
  }, [initialCn, performLookup]);

  const handleSearch = (e: React.FormEvent) => {
    e.preventDefault();
    performLookup(queryCn);
  };

  const activeStepIdx = result ? resolveCompletedStepIndex(result) : -1;

  return (
    <div className="min-h-screen bg-slate-50 py-10 px-4">
      <div className="max-w-3xl mx-auto space-y-6">
        {/* Brand Header */}
        <div className="text-center space-y-2">
          <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-indigo-100 text-indigo-700 text-xs font-bold uppercase tracking-wider">
            <Truck className="w-4 h-4" />
            Momentum Courier Express
          </div>
          <h1 className="text-3xl font-extrabold text-slate-900">Track Your Shipment</h1>
          <p className="text-sm text-slate-500">
            Enter your Consignment Note (CN) or Merchant Order Reference to view live scan milestones.
          </p>
        </div>

        {/* Search Input */}
        <form onSubmit={handleSearch} className="bg-white p-2 rounded-2xl shadow-md border border-slate-200 flex gap-2">
          <div className="relative flex-1 flex items-center">
            <Search className="w-5 h-5 text-slate-400 ml-3" />
            <input
              type="text"
              value={queryCn}
              onChange={(e) => setQueryCn(e.target.value)}
              placeholder="e.g. CN-2026-000001 or ORD-101"
              className="w-full px-3 py-3 text-base font-mono uppercase bg-transparent outline-none text-slate-900"
            />
          </div>
          <button
            type="submit"
            disabled={loading || !queryCn.trim()}
            className="px-6 py-3 bg-indigo-600 hover:bg-indigo-700 disabled:opacity-50 text-white font-bold text-sm rounded-xl transition-colors"
          >
            {loading ? 'Searching...' : 'Track Parcel'}
          </button>
        </form>

        {/* Error Banner */}
        {error && (
          <div className="bg-rose-50 border border-rose-200 text-rose-800 p-4 rounded-xl flex items-center gap-2.5 text-sm font-medium">
            <AlertCircle className="w-5 h-5 text-rose-600 flex-shrink-0" />
            <span>{error}</span>
          </div>
        )}

        {/* Tracking Result */}
        {result && (
          <div className="bg-white rounded-2xl shadow-sm border border-slate-200 overflow-hidden">
            {/* Shipment Summary Header */}
            <div className="p-6 bg-slate-900 text-white flex flex-col sm:flex-row sm:items-center justify-between gap-4">
              <div>
                <div className="text-xs text-slate-400 uppercase font-semibold">Consignment Number</div>
                <div className="text-2xl font-mono font-bold tracking-wider mt-0.5">{result.tracking_number}</div>
                <div className="text-xs text-slate-300 mt-1 flex items-center gap-2">
                  <Building2 className="w-3.5 h-3.5" />
                  <span>{result.origin_branch_name}</span>
                  <span>→</span>
                  <MapPin className="w-3.5 h-3.5" />
                  <span>{result.destination_city_name}</span>
                </div>
              </div>
              <div className="sm:text-right">
                <span className="inline-block px-3 py-1.5 rounded-full text-xs font-bold uppercase bg-emerald-500/20 text-emerald-300 border border-emerald-500/30">
                  {result.status.replace(/_/g, ' ')}
                </span>
                <div className="text-xs text-slate-400 mt-2">
                  Shipper: {result.shipper_name}
                </div>
              </div>
            </div>

            {/* Delivered Completion Banner */}
            {result.status === 'delivered' && (
              <div className="px-6 py-4 bg-emerald-50 border-b border-emerald-200 flex flex-col sm:flex-row sm:items-center justify-between gap-2">
                <div className="flex items-center gap-2 text-emerald-900 font-bold text-sm">
                  <UserCheck className="w-5 h-5 text-emerald-600" />
                  <span>Delivered to: {result.receiver_name || result.consignee_name}</span>
                </div>
                {result.delivered_at && (
                  <div className="text-xs text-emerald-700 font-mono flex items-center gap-1">
                    <Clock className="w-3.5 h-3.5" />
                    {new Date(result.delivered_at).toLocaleString()}
                  </div>
                )}
              </div>
            )}

            {/* Vertical 6-Milestone Stepper */}
            <div className="p-6 space-y-6">
              <h2 className="text-sm font-bold uppercase tracking-wider text-slate-500">
                Delivery Progress
              </h2>
              <div className="relative pl-8 space-y-6 before:content-[''] before:absolute before:left-[11px] before:top-2 before:bottom-2 before:w-0.5 before:bg-slate-200">
                {MILESTONES.map((step, idx) => {
                  const isCompleted = idx <= activeStepIdx;
                  const isCurrent = idx === activeStepIdx;
                  return (
                    <div key={step.key} className="relative">
                      <div
                        className={`absolute -left-8 w-6 h-6 rounded-full flex items-center justify-center border-2 ${
                          isCompleted
                            ? 'bg-emerald-600 border-emerald-600 text-white'
                            : 'bg-white border-slate-300 text-slate-300'
                        } ${isCurrent ? 'ring-4 ring-emerald-500/20' : ''}`}
                      >
                        {isCompleted ? <CheckCircle2 className="w-3.5 h-3.5" /> : <Package className="w-3 h-3" />}
                      </div>
                      <div>
                        <div className={`text-sm font-bold ${isCompleted ? 'text-slate-900' : 'text-slate-400'}`}>
                          {step.label}
                        </div>
                        <div className="text-xs text-slate-500">{step.desc}</div>
                      </div>
                    </div>
                  );
                })}
              </div>

              {/* Detailed Scan History */}
              {result.tracking_events && result.tracking_events.length > 0 && (
                <div className="pt-6 border-t border-slate-100 space-y-3">
                  <h3 className="text-sm font-bold uppercase tracking-wider text-slate-500">
                    Scan History Log
                  </h3>
                  <div className="space-y-2.5">
                    {result.tracking_events.map((ev) => (
                      <div
                        key={ev.id}
                        className="flex flex-col sm:flex-row sm:items-center justify-between gap-1 p-3 bg-slate-50 rounded-xl border border-slate-100 text-xs"
                      >
                        <div>
                          <span className="font-bold text-slate-800 uppercase">{ev.status.replace(/_/g, ' ')}</span>
                          <span className="text-slate-500"> — {ev.location_name}</span>
                          {ev.notes && <div className="text-slate-600 mt-0.5">{ev.notes}</div>}
                        </div>
                        <div className="text-slate-400 font-mono whitespace-nowrap">
                          {new Date(ev.created_at).toLocaleString()}
                        </div>
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </div>
          </div>
        )}
      </div>
    </div>
  );
};
