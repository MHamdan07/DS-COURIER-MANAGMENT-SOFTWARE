import { useState, useEffect } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  Package,
  Search,
  Filter,
  Printer,
  UploadCloud,
} from 'lucide-react';
import { merchantApi } from '@/lib/merchantApi';
import { courierApi, type ParcelDetail } from '@/lib/courierApi';
import { Button } from '@/components/ui/Button';
import { Card } from '@/components/ui/Card';
import { Badge } from '@/components/ui/Badge';
import { useToast } from '@/components/ui/Toast';

export default function MerchantShipmentsPage() {
  const navigate = useNavigate();
  const addToast = useToast();

  const [parcels, setParcels] = useState<ParcelDetail[]>([]);
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState('');
  const [statusFilter, setStatusFilter] = useState('');

  const fetchShipments = async () => {
    setLoading(true);
    try {
      const list = await merchantApi.getShipments({
        search: search.trim() || undefined,
        status: statusFilter || undefined,
      });
      setParcels(Array.isArray(list) ? list : []);
    } catch (err) {
      console.error('Error fetching merchant shipments', err);
      addToast({ type: 'error', title: 'Failed to load shipments' });
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    const timer = setTimeout(() => {
      fetchShipments();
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
      {/* Header */}
      <div className="flex flex-col sm:flex-row justify-between items-start sm:items-center gap-4 bg-white p-6 rounded-xl border border-gray-200 shadow-sm">
        <div className="flex items-center gap-3">
          <span className="p-2.5 bg-indigo-50 text-indigo-600 rounded-xl">
            <Package className="w-6 h-6" />
          </span>
          <div>
            <h1 className="text-2xl font-bold text-gray-900">My Consignments</h1>
            <p className="text-sm text-gray-500">Track and manage all orders dispatched from your store</p>
          </div>
        </div>
        <div className="flex items-center gap-2">
          <Button onClick={() => navigate('/app/merchant/bulk-upload')} className="bg-indigo-600 hover:bg-indigo-700 text-white flex items-center gap-1.5 shadow-sm">
            <UploadCloud className="w-4 h-4" />
            Bulk Upload
          </Button>
          <Button variant="outline" onClick={() => navigate('/app/courier/parcels/book')}>
            Book Single
          </Button>
        </div>
      </div>

      {/* Filter and Search Bar */}
      <Card className="p-4">
        <div className="flex flex-col md:flex-row items-center justify-between gap-4">
          <div className="relative w-full md:w-96">
            <Search className="w-4 h-4 text-gray-400 absolute left-3 top-3" />
            <input
              type="text"
              placeholder="Search by Tracking #, Consignee, Order Ref..."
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

      {/* Table */}
      <Card className="overflow-hidden border border-gray-200">
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm text-gray-600">
            <thead className="bg-gray-50 text-xs font-semibold uppercase text-gray-500 border-b">
              <tr>
                <th className="px-4 py-3">Tracking # (CN)</th>
                <th className="px-4 py-3">Order Ref</th>
                <th className="px-4 py-3">Consignee & City</th>
                <th className="px-4 py-3 text-center">Weight</th>
                <th className="px-4 py-3 text-right">COD Amount</th>
                <th className="px-4 py-3 text-center">Status</th>
                <th className="px-4 py-3 text-right">Label</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-gray-100">
              {loading ? (
                <tr>
                  <td colSpan={7} className="text-center py-12 text-gray-400">
                    Loading your consignments...
                  </td>
                </tr>
              ) : parcels.length === 0 ? (
                <tr>
                  <td colSpan={7} className="text-center py-12 text-gray-400">
                    No consignments found matching filter criteria.
                  </td>
                </tr>
              ) : (
                parcels.map((p) => (
                  <tr key={p.id} className="hover:bg-gray-50/80 transition">
                    <td className="px-4 py-3 font-mono font-bold text-gray-900">
                      {p.tracking_number}
                    </td>
                    <td className="px-4 py-3 text-xs text-gray-700 font-mono">
                      {p.merchant_reference_no || '—'}
                    </td>
                    <td className="px-4 py-3">
                      <div className="font-medium text-gray-900">{p.consignee_name}</div>
                      <div className="text-xs text-indigo-600 font-semibold">{p.destination_city_name}</div>
                    </td>
                    <td className="px-4 py-3 text-center font-mono text-xs">
                      {p.chargeable_weight_kg} kg
                    </td>
                    <td className="px-4 py-3 text-right font-mono font-semibold text-emerald-700">
                      PKR {Number(p.cod_amount).toLocaleString()}
                    </td>
                    <td className="px-4 py-3 text-center">
                      {getStatusBadge(p.status)}
                    </td>
                    <td className="px-4 py-3 text-right">
                      <a
                        href={courierApi.getLabelDownloadUrl(p.id)}
                        target="_blank"
                        rel="noreferrer"
                        className="p-1.5 text-gray-500 hover:text-indigo-600 hover:bg-indigo-50 rounded inline-block transition"
                        title="Print 4x6 Thermal Label"
                      >
                        <Printer className="w-4 h-4" />
                      </a>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </Card>
    </div>
  );
}
