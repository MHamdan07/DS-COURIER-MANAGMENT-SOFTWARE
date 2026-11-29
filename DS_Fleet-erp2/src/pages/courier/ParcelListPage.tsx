import { useState, useEffect } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  Package,
  Plus,
  Search,
  Filter,
  Printer,
  Eye,
} from 'lucide-react';
import { courierApi, type ParcelDetail } from '@/lib/courierApi';
import { Button } from '@/components/ui/Button';
import { Card } from '@/components/ui/Card';
import { Badge } from '@/components/ui/Badge';
import { useToast } from '@/components/ui/Toast';

export default function ParcelListPage() {
  const navigate = useNavigate();
  const addToast = useToast();

  const [parcels, setParcels] = useState<ParcelDetail[]>([]);
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState('');
  const [statusFilter, setStatusFilter] = useState('');
  const [selectedParcel, setSelectedParcel] = useState<ParcelDetail | null>(null);

  const fetchParcels = async () => {
    setLoading(true);
    try {
      const res = await courierApi.getParcels({
        search: search.trim() || undefined,
        status: statusFilter || undefined,
      });
      const list = Array.isArray(res) ? res : res?.results || [];
      setParcels(list);
    } catch (err: any) {
      console.error('Error fetching parcels', err);
      addToast({ type: 'error', title: 'Failed to load parcels' });
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    const timer = setTimeout(() => {
      fetchParcels();
    }, 300);
    return () => clearTimeout(timer);
  }, [search, statusFilter]);

  const getStatusBadge = (status: string) => {
    switch (status) {
      case 'booked':
        return <Badge tone="neutral">Booked</Badge>;
      case 'picked_up':
      case 'arrived_hub':
        return <Badge tone="info">At Hub</Badge>;
      case 'in_transit':
        return <Badge tone="warning">In Transit</Badge>;
      case 'out_for_delivery':
        return <Badge tone="warning">Out for Delivery</Badge>;
      case 'delivered':
        return <Badge tone="success">Delivered</Badge>;
      case 'failed_ndr':
        return <Badge tone="danger">Failed (NDR)</Badge>;
      case 'returned_rto':
        return <Badge tone="danger">Returned (RTO)</Badge>;
      default:
        return <Badge>{status}</Badge>;
    }
  };

  return (
    <div className="max-w-7xl mx-auto space-y-6 pb-12">
      {/* Top Header */}
      <div className="flex flex-col sm:flex-row justify-between items-start sm:items-center gap-4 bg-white p-6 rounded-xl border border-gray-200 shadow-sm">
        <div>
          <div className="flex items-center gap-2">
            <span className="p-2 bg-indigo-50 text-indigo-600 rounded-lg">
              <Package className="w-6 h-6" />
            </span>
            <div>
              <h1 className="text-2xl font-bold text-gray-900">Courier Consignments</h1>
              <p className="text-sm text-gray-500">Manage express parcel bookings, live statuses, and thermal shipping labels</p>
            </div>
          </div>
        </div>
        <div className="flex items-center gap-2">
          <Button onClick={() => navigate('/app/courier/parcels/book')} className="bg-indigo-600 hover:bg-indigo-700 text-white font-medium flex items-center gap-1.5 shadow-sm">
            <Plus className="w-4 h-4" />
            Book New Parcel
          </Button>
        </div>
      </div>

      {/* Filters and Search Bar */}
      <Card className="p-4">
        <div className="flex flex-col md:flex-row items-center justify-between gap-4">
          <div className="relative w-full md:w-96">
            <Search className="w-4 h-4 text-gray-400 absolute left-3 top-3" />
            <input
              type="text"
              placeholder="Search by Tracking #, Consignee, Phone, Order Ref..."
              className="w-full pl-9 pr-4 py-2 border border-gray-300 rounded-lg text-sm focus:ring-2 focus:ring-indigo-500 focus:outline-none"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
            />
          </div>

          <div className="flex items-center gap-2 w-full md:w-auto">
            <Filter className="w-4 h-4 text-gray-500" />
            <select
              className="h-10 px-3 border border-gray-300 rounded-lg text-sm bg-white focus:ring-2 focus:ring-indigo-500 focus:outline-none"
              value={statusFilter}
              onChange={(e) => setStatusFilter(e.target.value)}
            >
              <option value="">All Statuses</option>
              <option value="booked">Booked</option>
              <option value="arrived_hub">At Hub</option>
              <option value="in_transit">In Transit</option>
              <option value="out_for_delivery">Out for Delivery</option>
              <option value="delivered">Delivered</option>
              <option value="failed_ndr">Failed Attempt (NDR)</option>
              <option value="returned_rto">Returned (RTO)</option>
            </select>
            <Button variant="outline" size="sm" onClick={() => { setSearch(''); setStatusFilter(''); }}>
              Reset
            </Button>
          </div>
        </div>
      </Card>

      {/* Parcels Table */}
      <Card className="overflow-hidden border border-gray-200 shadow-sm">
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm text-gray-600">
            <thead className="bg-gray-50 text-xs font-semibold uppercase text-gray-500 border-b">
              <tr>
                <th className="px-4 py-3">Tracking # (CN)</th>
                <th className="px-4 py-3">Shipper / Merchant</th>
                <th className="px-4 py-3">Consignee & Destination</th>
                <th className="px-4 py-3 text-center">Weight</th>
                <th className="px-4 py-3 text-right">COD Amount</th>
                <th className="px-4 py-3 text-center">Status</th>
                <th className="px-4 py-3 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-gray-100">
              {loading ? (
                <tr>
                  <td colSpan={7} className="text-center py-12 text-gray-400">
                    Loading courier consignments...
                  </td>
                </tr>
              ) : parcels.length === 0 ? (
                <tr>
                  <td colSpan={7} className="text-center py-12 text-gray-400">
                    No parcels found matching criteria.
                  </td>
                </tr>
              ) : (
                parcels.map((p) => (
                  <tr key={p.id} className="hover:bg-gray-50/80 transition">
                    <td className="px-4 py-3">
                      <div className="font-mono font-bold text-gray-900">{p.tracking_number}</div>
                      {p.merchant_reference_no && (
                        <div className="text-xs text-gray-400">Ref: {p.merchant_reference_no}</div>
                      )}
                    </td>
                    <td className="px-4 py-3">
                      <div className="font-medium text-gray-900">{p.shipper_name || 'Standard Client'}</div>
                      <div className="text-xs text-gray-400">From: {p.origin_branch_name}</div>
                    </td>
                    <td className="px-4 py-3">
                      <div className="font-medium text-gray-900">{p.consignee_name}</div>
                      <div className="text-xs text-gray-500 font-mono">{p.consignee_phone}</div>
                      <div className="text-xs text-indigo-600 font-semibold">{p.destination_city_name}</div>
                    </td>
                    <td className="px-4 py-3 text-center">
                      <span className="font-mono text-xs px-2 py-1 bg-gray-100 rounded">
                        {p.chargeable_weight_kg} kg
                      </span>
                    </td>
                    <td className="px-4 py-3 text-right">
                      {Number(p.cod_amount) > 0 ? (
                        <span className="font-mono font-bold text-emerald-700 bg-emerald-50 px-2 py-0.5 rounded border border-emerald-200">
                          PKR {Number(p.cod_amount).toLocaleString()}
                        </span>
                      ) : (
                        <span className="text-xs text-gray-400 font-medium">Prepaid</span>
                      )}
                    </td>
                    <td className="px-4 py-3 text-center">
                      {getStatusBadge(p.status)}
                    </td>
                    <td className="px-4 py-3 text-right">
                      <div className="flex items-center justify-end gap-1.5">
                        <a
                          href={courierApi.getLabelDownloadUrl(p.id)}
                          target="_blank"
                          rel="noreferrer"
                          title="Print 4x6 Thermal Label"
                          className="p-1.5 text-gray-500 hover:text-indigo-600 hover:bg-indigo-50 rounded transition"
                        >
                          <Printer className="w-4 h-4" />
                        </a>
                        <button
                          onClick={() => setSelectedParcel(p)}
                          title="View Details"
                          className="p-1.5 text-gray-500 hover:text-gray-900 hover:bg-gray-100 rounded transition"
                        >
                          <Eye className="w-4 h-4" />
                        </button>
                      </div>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </Card>

      {/* Parcel Detail Modal */}
      {selectedParcel && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4">
          <div className="bg-white rounded-xl shadow-xl max-w-2xl w-full p-6 space-y-4 animate-in fade-in max-h-[90vh] overflow-y-auto">
            <div className="flex justify-between items-center border-b pb-3">
              <div>
                <h3 className="text-lg font-bold text-gray-900 flex items-center gap-2">
                  <Package className="w-5 h-5 text-indigo-600" />
                  Consignment #{selectedParcel.tracking_number}
                </h3>
                <p className="text-xs text-gray-500">Booked on {new Date(selectedParcel.created_at).toLocaleString()}</p>
              </div>
              <div className="flex items-center gap-2">
                <a
                  href={courierApi.getLabelDownloadUrl(selectedParcel.id)}
                  target="_blank"
                  rel="noreferrer"
                  className="px-3 py-1.5 bg-indigo-600 hover:bg-indigo-700 text-white text-xs font-medium rounded-lg flex items-center gap-1"
                >
                  <Printer className="w-3.5 h-3.5" />
                  Print Label
                </a>
                <Button variant="outline" size="sm" onClick={() => setSelectedParcel(null)}>
                  Close
                </Button>
              </div>
            </div>

            <div className="grid grid-cols-2 gap-4 text-sm">
              <div className="p-3 bg-gray-50 rounded-lg space-y-1">
                <div className="text-xs text-gray-400 font-semibold uppercase">Shipper Information</div>
                <div className="font-bold text-gray-900">{selectedParcel.shipper_name}</div>
                <div className="text-xs text-gray-600">Origin Branch: {selectedParcel.origin_branch_name}</div>
                {selectedParcel.merchant_reference_no && (
                  <div className="text-xs text-indigo-600">Order Ref: {selectedParcel.merchant_reference_no}</div>
                )}
              </div>

              <div className="p-3 bg-gray-50 rounded-lg space-y-1">
                <div className="text-xs text-gray-400 font-semibold uppercase">Consignee Destination</div>
                <div className="font-bold text-gray-900">{selectedParcel.consignee_name}</div>
                <div className="text-xs text-gray-600 font-mono">{selectedParcel.consignee_phone}</div>
                <div className="text-xs text-gray-800">{selectedParcel.consignee_address}</div>
                <div className="text-xs font-semibold text-indigo-700">{selectedParcel.destination_city_name}</div>
              </div>
            </div>

            {/* Metrics and COD */}
            <div className="grid grid-cols-3 gap-3 text-center">
              <div className="p-3 border rounded-lg">
                <div className="text-xs text-gray-400">Chargeable Weight</div>
                <div className="text-base font-bold text-gray-900 font-mono">{selectedParcel.chargeable_weight_kg} kg</div>
                <div className="text-[10px] text-gray-500">(Actual: {selectedParcel.actual_weight_kg} kg)</div>
              </div>
              <div className="p-3 border rounded-lg">
                <div className="text-xs text-gray-400">COD Cash to Collect</div>
                <div className="text-base font-bold text-emerald-700 font-mono">
                  PKR {Number(selectedParcel.cod_amount).toLocaleString()}
                </div>
              </div>
              <div className="p-3 border rounded-lg">
                <div className="text-xs text-gray-400">Delivery Charges</div>
                <div className="text-base font-bold text-indigo-700 font-mono">
                  PKR {Number(selectedParcel.total_charges).toFixed(2)}
                </div>
              </div>
            </div>

            {/* Tracking History */}
            <div className="space-y-2 border-t pt-3">
              <h4 className="text-xs font-bold uppercase text-gray-500 tracking-wider">Tracking Milestone Events</h4>
              <div className="space-y-2 max-h-40 overflow-y-auto pr-1">
                {selectedParcel.tracking_events && selectedParcel.tracking_events.length > 0 ? (
                  selectedParcel.tracking_events.map((evt) => (
                    <div key={evt.id} className="flex items-start gap-2.5 text-xs p-2 bg-gray-50 rounded border border-gray-100">
                      <div className="w-2 h-2 rounded-full bg-indigo-600 mt-1 shrink-0" />
                      <div className="flex-1">
                        <div className="font-semibold text-gray-900 uppercase">{evt.status}</div>
                        <div className="text-gray-600">{evt.notes || `Scanned at ${evt.location_name}`}</div>
                      </div>
                      <div className="text-gray-400 text-[11px] font-mono whitespace-nowrap">
                        {new Date(evt.created_at).toLocaleString()}
                      </div>
                    </div>
                  ))
                ) : (
                  <div className="text-xs text-gray-400 italic">No tracking events recorded yet.</div>
                )}
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
