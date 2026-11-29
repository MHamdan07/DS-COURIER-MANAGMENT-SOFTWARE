import { useState, useEffect } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  Store,
  Package,
  Truck,
  CheckCircle2,
  AlertTriangle,
  Wallet,
  UploadCloud,
  Plus,
  Key,
  Copy,
  Check,
  RefreshCw,
  Printer,
} from 'lucide-react';
import { merchantApi, type MerchantWalletSummary, type MerchantProfileData } from '@/lib/merchantApi';
import { courierApi, type ParcelDetail } from '@/lib/courierApi';
import { Button } from '@/components/ui/Button';
import { Card } from '@/components/ui/Card';
import { Badge } from '@/components/ui/Badge';
import { useToast } from '@/components/ui/Toast';

export default function MerchantDashboardPage() {
  const navigate = useNavigate();
  const addToast = useToast();

  const [wallet, setWallet] = useState<MerchantWalletSummary | null>(null);
  const [profile, setProfile] = useState<MerchantProfileData | null>(null);
  const [recentShipments, setRecentShipments] = useState<ParcelDetail[]>([]);
  const [, setLoading] = useState(true);
  const [copiedKey, setCopiedKey] = useState(false);
  const [rotatingKey, setRotatingKey] = useState(false);

  useEffect(() => {
    let active = true;
    async function loadData() {
      try {
        const [wRes, pRes, sRes] = await Promise.all([
          merchantApi.getWalletSummary().catch(() => null),
          merchantApi.getProfile().catch(() => null),
          merchantApi.getShipments().catch(() => []),
        ]);
        if (!active) return;
        setWallet(wRes);
        setProfile(pRes);
        setRecentShipments(Array.isArray(sRes) ? sRes.slice(0, 8) : []);
      } catch (err) {
        console.error('Error loading merchant dashboard', err);
      } finally {
        if (active) setLoading(false);
      }
    }
    loadData();
    return () => {
      active = false;
    };
  }, []);

  const copyApiKey = () => {
    if (profile?.api_key) {
      navigator.clipboard.writeText(profile.api_key);
      setCopiedKey(true);
      addToast({ type: 'success', title: 'API Key copied to clipboard!' });
      setTimeout(() => setCopiedKey(false), 2000);
    }
  };

  const handleRotateKey = async () => {
    if (!window.confirm('Are you sure you want to rotate your API key? External Shopify/WooCommerce store webhooks will need to be updated.')) {
      return;
    }
    setRotatingKey(true);
    try {
      const updated = await merchantApi.updateProfile({ rotate_api_key: true });
      setProfile(updated);
      addToast({ type: 'success', title: 'New API Key generated successfully!' });
    } catch (err: any) {
      addToast({ type: 'error', title: 'Failed to rotate API key.' });
    } finally {
      setRotatingKey(false);
    }
  };

  return (
    <div className="max-w-7xl mx-auto space-y-6 pb-12">
      {/* Top Banner */}
      <div className="flex flex-col sm:flex-row justify-between items-start sm:items-center gap-4 bg-white p-6 rounded-xl border border-gray-200 shadow-sm">
        <div className="flex items-center gap-3">
          <span className="p-2.5 bg-indigo-50 text-indigo-600 rounded-xl">
            <Store className="w-6 h-6" />
          </span>
          <div>
            <div className="flex items-center gap-2">
              <h1 className="text-2xl font-bold text-gray-900">{profile?.brand_name || 'Merchant Dashboard'}</h1>
              <Badge tone="success">Active Merchant</Badge>
            </div>
            <p className="text-sm text-gray-500">Self-service shipping, COD balance management & Shopify/WooCommerce integration</p>
          </div>
        </div>

        <div className="flex items-center gap-2">
          <Button onClick={() => navigate('/app/merchant/bulk-upload')} className="bg-indigo-600 hover:bg-indigo-700 text-white flex items-center gap-1.5 shadow-sm">
            <UploadCloud className="w-4 h-4" />
            Bulk CSV Upload
          </Button>
          <Button variant="outline" onClick={() => navigate('/app/courier/parcels/book')} className="flex items-center gap-1.5">
            <Plus className="w-4 h-4" />
            Book Single
          </Button>
        </div>
      </div>

      {/* KPI Stats Grid */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <Card className="p-5 flex items-center justify-between border-l-4 border-l-indigo-500">
          <div>
            <p className="text-xs font-semibold uppercase text-gray-500">In Transit</p>
            <p className="text-2xl font-bold text-gray-900 mt-1">{wallet?.counts.in_transit || 0}</p>
            <p className="text-xs text-gray-400 mt-0.5">Moving to destinations</p>
          </div>
          <div className="p-3 bg-indigo-50 text-indigo-600 rounded-xl">
            <Truck className="w-6 h-6" />
          </div>
        </Card>

        <Card className="p-5 flex items-center justify-between border-l-4 border-l-emerald-500">
          <div>
            <p className="text-xs font-semibold uppercase text-gray-500">Delivered</p>
            <p className="text-2xl font-bold text-emerald-600 mt-1">{wallet?.counts.delivered || 0}</p>
            <p className="text-xs text-gray-400 mt-0.5">Successful doorstep dropoffs</p>
          </div>
          <div className="p-3 bg-emerald-50 text-emerald-600 rounded-xl">
            <CheckCircle2 className="w-6 h-6" />
          </div>
        </Card>

        <Card className="p-5 flex items-center justify-between border-l-4 border-l-amber-500">
          <div>
            <p className="text-xs font-semibold uppercase text-gray-500">Action Required (NDR)</p>
            <p className="text-2xl font-bold text-amber-600 mt-1">{wallet?.counts.failed_ndr || 0}</p>
            <p className="text-xs text-gray-400 mt-0.5">Delivery re-attempt needed</p>
          </div>
          <div className="p-3 bg-amber-50 text-amber-600 rounded-xl">
            <AlertTriangle className="w-6 h-6" />
          </div>
        </Card>

        <Card className="p-5 flex items-center justify-between border-l-4 border-l-blue-500">
          <div>
            <p className="text-xs font-semibold uppercase text-gray-500">Total All-Time</p>
            <p className="text-2xl font-bold text-gray-900 mt-1">{wallet?.counts.total_all_time || 0}</p>
            <p className="text-xs text-gray-400 mt-0.5">Lifetime consignments</p>
          </div>
          <div className="p-3 bg-blue-50 text-blue-600 rounded-xl">
            <Package className="w-6 h-6" />
          </div>
        </Card>
      </div>

      {/* Financial COD Wallet Card */}
      <Card className="p-6 bg-gradient-to-r from-emerald-900 via-emerald-800 to-teal-900 text-white rounded-xl shadow-md space-y-4">
        <div className="flex flex-col sm:flex-row justify-between items-start sm:items-center gap-4 border-b border-emerald-700/60 pb-4">
          <div className="flex items-center gap-3">
            <span className="p-2.5 bg-emerald-700/50 rounded-xl text-emerald-300">
              <Wallet className="w-6 h-6" />
            </span>
            <div>
              <h2 className="text-lg font-bold">COD Cash Wallet & Remittance</h2>
              <p className="text-xs text-emerald-200">Reconciled delivery cash awaiting payout to your bank account</p>
            </div>
          </div>
          <Button
            onClick={() => navigate('/app/merchant/cod')}
            className="bg-emerald-500 hover:bg-emerald-400 text-emerald-950 font-bold text-xs"
          >
            View Complete COD Statement
          </Button>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-3 gap-6 pt-2">
          <div>
            <p className="text-xs uppercase tracking-wider text-emerald-300 font-semibold">Available Payout Balance</p>
            <p className="text-3xl font-mono font-bold text-white mt-1">
              PKR {wallet ? Number(wallet.available_payout_balance).toLocaleString() : '0'}
            </p>
            <p className="text-xs text-emerald-300/80 mt-1">Net after delivery & COD fees</p>
          </div>

          <div>
            <p className="text-xs uppercase tracking-wider text-emerald-300 font-semibold">Pending Delivery COD</p>
            <p className="text-2xl font-mono font-bold text-emerald-100 mt-1">
              PKR {wallet ? Number(wallet.pending_delivery_cod).toLocaleString() : '0'}
            </p>
            <p className="text-xs text-emerald-300/80 mt-1">Expected from parcels in transit</p>
          </div>

          <div>
            <p className="text-xs uppercase tracking-wider text-emerald-300 font-semibold">Total Remitted (All-Time)</p>
            <p className="text-2xl font-mono font-bold text-emerald-100 mt-1">
              PKR {wallet ? Number(wallet.total_remitted_cod).toLocaleString() : '0'}
            </p>
            <p className="text-xs text-emerald-300/80 mt-1">Transferred to your bank account</p>
          </div>
        </div>
      </Card>

      {/* Store API Integration Box */}
      <Card className="p-6 space-y-4">
        <div className="flex items-center justify-between border-b pb-3">
          <div className="flex items-center gap-2">
            <Key className="w-5 h-5 text-indigo-600" />
            <h3 className="text-base font-bold text-gray-900">E-Commerce Store API Key (Shopify / WooCommerce)</h3>
          </div>
          <Button variant="outline" size="sm" onClick={handleRotateKey} disabled={rotatingKey} className="text-xs">
            <RefreshCw className={`w-3.5 h-3.5 mr-1 ${rotatingKey ? 'animate-spin' : ''}`} />
            Rotate API Key
          </Button>
        </div>

        <p className="text-xs text-gray-500">
          Use this key in your store's webhook or courier plugin header <code className="bg-gray-100 px-1 py-0.5 rounded font-mono">X-Merchant-Key</code> to automatically book orders when customers checkout.
        </p>

        <div className="flex items-center gap-2">
          <input
            type="password"
            readOnly
            value={profile?.api_key || 'Loading API key...'}
            className="flex-1 h-10 px-3 bg-gray-50 border border-gray-300 rounded-lg text-sm font-mono text-gray-700"
          />
          <Button onClick={copyApiKey} className="bg-indigo-600 hover:bg-indigo-700 text-white flex items-center gap-1.5 text-xs">
            {copiedKey ? <Check className="w-4 h-4" /> : <Copy className="w-4 h-4" />}
            {copiedKey ? 'Copied' : 'Copy Key'}
          </Button>
        </div>
      </Card>

      {/* Recent Shipments Mini-Table */}
      <Card className="overflow-hidden border border-gray-200">
        <div className="p-4 border-b flex justify-between items-center bg-gray-50/50">
          <h3 className="font-bold text-gray-900 text-sm">Recent Shipments</h3>
          <Button variant="outline" size="sm" onClick={() => navigate('/app/merchant/shipments')} className="text-xs">
            View All ({wallet?.counts.total_all_time || 0})
          </Button>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm text-gray-600">
            <thead className="bg-gray-50 text-xs font-semibold uppercase text-gray-500 border-b">
              <tr>
                <th className="px-4 py-3">Tracking # (CN)</th>
                <th className="px-4 py-3">Consignee & City</th>
                <th className="px-4 py-3 text-right">COD Amount</th>
                <th className="px-4 py-3 text-center">Status</th>
                <th className="px-4 py-3 text-right">Label</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-gray-100">
              {recentShipments.length === 0 ? (
                <tr>
                  <td colSpan={5} className="text-center py-8 text-gray-400">
                    No shipments booked yet. Use Bulk Upload to start!
                  </td>
                </tr>
              ) : (
                recentShipments.map((p) => (
                  <tr key={p.id} className="hover:bg-gray-50/80 transition">
                    <td className="px-4 py-3 font-mono font-bold text-gray-900">
                      {p.tracking_number}
                      {p.merchant_reference_no && (
                        <div className="text-xs text-gray-400 font-sans">Ref: {p.merchant_reference_no}</div>
                      )}
                    </td>
                    <td className="px-4 py-3">
                      <div className="font-medium text-gray-900">{p.consignee_name}</div>
                      <div className="text-xs text-indigo-600">{p.destination_city_name}</div>
                    </td>
                    <td className="px-4 py-3 text-right font-mono font-semibold text-emerald-700">
                      PKR {Number(p.cod_amount).toLocaleString()}
                    </td>
                    <td className="px-4 py-3 text-center">
                      <Badge tone={p.status === 'delivered' ? 'success' : 'neutral'}>{p.status}</Badge>
                    </td>
                    <td className="px-4 py-3 text-right">
                      <a
                        href={courierApi.getLabelDownloadUrl(p.id)}
                        target="_blank"
                        rel="noreferrer"
                        className="p-1.5 text-gray-500 hover:text-indigo-600 hover:bg-indigo-50 rounded inline-block transition"
                        title="Print 4x6 Label"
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
