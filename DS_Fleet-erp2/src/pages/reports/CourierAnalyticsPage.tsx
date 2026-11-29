import React, { useState, useEffect } from 'react';
import { BarChart3, CheckCircle2, RotateCcw, Zap, Package, TrendingUp } from 'lucide-react';
import { courierApi, type CourierAnalyticsResponse } from '@/lib/courierApi';

export const CourierAnalyticsPage: React.FC = () => {
  const [data, setData] = useState<CourierAnalyticsResponse | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    courierApi
      .getAnalytics()
      .then((res) => setData(res))
      .catch((err) => console.error('Failed to load courier analytics:', err))
      .finally(() => setLoading(false));
  }, []);

  if (loading) {
    return <div className="p-8 text-center text-slate-400">Loading Courier KPI Analytics...</div>;
  }

  if (!data) {
    return <div className="p-8 text-center text-rose-500">Unable to load courier analytics.</div>;
  }

  const statuses = Object.entries(data.status_breakdown || {});

  return (
    <div className="p-6 max-w-7xl mx-auto space-y-6">
      <div className="border-b pb-5">
        <div className="flex items-center gap-2">
          <BarChart3 className="w-8 h-8 text-indigo-600" />
          <h1 className="text-2xl font-bold text-slate-900">Courier Operational KPIs & Analytics</h1>
        </div>
        <p className="text-sm text-slate-500 mt-1">
          Real-time Delivery Success Rate (DSR %), First Attempt Delivery Rate (FADR %), and Return to Origin (RTO %).
        </p>
      </div>

      {/* Primary KPI Cards */}
      <div className="grid grid-cols-1 md:grid-cols-4 gap-4">
        <div className="bg-white p-5 rounded-2xl border border-slate-200 shadow-sm">
          <div className="flex items-center justify-between text-xs font-semibold uppercase text-slate-500">
            <span>Delivery Success (DSR %)</span>
            <CheckCircle2 className="w-5 h-5 text-emerald-600" />
          </div>
          <div className="text-3xl font-extrabold text-emerald-600 mt-2">{data.dsr_percent.toFixed(1)}%</div>
          <div className="text-xs text-slate-400 mt-1">
            {data.total_delivered} delivered / {data.total_dispatched} dispatched
          </div>
        </div>

        <div className="bg-white p-5 rounded-2xl border border-slate-200 shadow-sm">
          <div className="flex items-center justify-between text-xs font-semibold uppercase text-slate-500">
            <span>First Attempt (FADR %)</span>
            <Zap className="w-5 h-5 text-indigo-600" />
          </div>
          <div className="text-3xl font-extrabold text-indigo-600 mt-2">{data.fadr_percent.toFixed(1)}%</div>
          <div className="text-xs text-slate-400 mt-1">
            {data.first_attempt_delivered} delivered on attempt #1
          </div>
        </div>

        <div className="bg-white p-5 rounded-2xl border border-slate-200 shadow-sm">
          <div className="flex items-center justify-between text-xs font-semibold uppercase text-slate-500">
            <span>Return to Origin (RTO %)</span>
            <RotateCcw className="w-5 h-5 text-rose-600" />
          </div>
          <div className="text-3xl font-extrabold text-rose-600 mt-2">{data.rto_percent.toFixed(1)}%</div>
          <div className="text-xs text-slate-400 mt-1">
            {data.total_rto} returned • {data.total_ndr} active NDR
          </div>
        </div>

        <div className="bg-white p-5 rounded-2xl border border-slate-200 shadow-sm">
          <div className="flex items-center justify-between text-xs font-semibold uppercase text-slate-500">
            <span>Total Consignments</span>
            <Package className="w-5 h-5 text-amber-600" />
          </div>
          <div className="text-3xl font-extrabold text-slate-900 mt-2">{data.total_parcels.toLocaleString()}</div>
          <div className="text-xs text-slate-400 mt-1 flex items-center gap-1">
            <TrendingUp className="w-3.5 h-3.5 text-emerald-500" />
            All-time network volume
          </div>
        </div>
      </div>

      {/* Status Distribution */}
      <div className="bg-white p-6 rounded-2xl border border-slate-200 shadow-sm space-y-4">
        <h2 className="text-base font-bold text-slate-900">Parcel Pipeline Distribution</h2>
        <div className="space-y-3">
          {statuses.map(([statusKey, count]) => {
            const pct = data.total_parcels > 0 ? Math.round((count / data.total_parcels) * 100) : 0;
            return (
              <div key={statusKey} className="space-y-1">
                <div className="flex justify-between text-xs font-semibold">
                  <span className="uppercase text-slate-700">{statusKey.replace(/_/g, ' ')}</span>
                  <span className="font-mono text-slate-600">
                    {count.toLocaleString()} ({pct}%)
                  </span>
                </div>
                <div className="w-full h-2.5 bg-slate-100 rounded-full overflow-hidden">
                  <div className="h-full bg-indigo-600 rounded-full" style={{ width: `${pct}%` }} />
                </div>
              </div>
            );
          })}
        </div>
      </div>
    </div>
  );
};
