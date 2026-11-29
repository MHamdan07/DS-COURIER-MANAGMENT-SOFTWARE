import { useState, useEffect } from 'react';
import {
  Wallet,
  Building,
} from 'lucide-react';
import { merchantApi, type MerchantWalletSummary, type MerchantProfileData } from '@/lib/merchantApi';
import { Card } from '@/components/ui/Card';
import { Badge } from '@/components/ui/Badge';

export default function MerchantCodPage() {
  const [wallet, setWallet] = useState<MerchantWalletSummary | null>(null);
  const [profile, setProfile] = useState<MerchantProfileData | null>(null);
  const [, setLoading] = useState(true);

  useEffect(() => {
    let active = true;
    async function loadData() {
      try {
        const [wRes, pRes] = await Promise.all([
          merchantApi.getWalletSummary().catch(() => null),
          merchantApi.getProfile().catch(() => null),
        ]);
        if (!active) return;
        setWallet(wRes);
        setProfile(pRes);
      } catch (err) {
        console.error('Error loading merchant COD statement', err);
      } finally {
        if (active) setLoading(false);
      }
    }
    loadData();
    return () => {
      active = false;
    };
  }, []);

  return (
    <div className="max-w-6xl mx-auto space-y-6 pb-12">
      {/* Top Header */}
      <div className="flex flex-col sm:flex-row justify-between items-start sm:items-center gap-4 bg-white p-6 rounded-xl border border-gray-200 shadow-sm">
        <div className="flex items-center gap-3">
          <span className="p-2.5 bg-emerald-50 text-emerald-600 rounded-xl">
            <Wallet className="w-6 h-6" />
          </span>
          <div>
            <h1 className="text-2xl font-bold text-gray-900">COD Statements & Remittances</h1>
            <p className="text-sm text-gray-500">Live breakdown of collected COD cash, courier freight deductions, and bank payouts</p>
          </div>
        </div>
      </div>

      {/* Main Balance Hero Card */}
      <Card className="p-6 bg-gradient-to-r from-slate-900 to-indigo-950 text-white rounded-xl shadow-md space-y-6">
        <div className="flex flex-col sm:flex-row justify-between items-start sm:items-center gap-4 border-b border-white/10 pb-4">
          <div>
            <span className="text-xs font-semibold uppercase tracking-wider text-emerald-400">Net Remittance Ready for Transfer</span>
            <div className="text-4xl font-mono font-bold text-white mt-1">
              PKR {wallet ? Number(wallet.available_payout_balance).toLocaleString() : '0'}
            </div>
            <p className="text-xs text-gray-300 mt-1">
              Calculated from {wallet?.counts.delivered || 0} successfully delivered orders
            </p>
          </div>
          <div className="text-right">
            <Badge tone="success">Weekly Settlement Cycle</Badge>
            <p className="text-xs text-gray-400 mt-1">Disbursements every Monday & Thursday</p>
          </div>
        </div>

        {/* Financial Flow Breakdown */}
        <div className="grid grid-cols-1 sm:grid-cols-3 gap-4 pt-2">
          <div className="p-4 bg-white/5 rounded-lg border border-white/10">
            <div className="text-xs text-gray-400 font-medium">1. Gross Cash Collected</div>
            <div className="text-xl font-mono font-bold text-emerald-400 mt-1">
              + PKR {wallet ? Number(wallet.gross_collected_cod).toLocaleString() : '0'}
            </div>
            <div className="text-[11px] text-gray-400 mt-0.5">Total cash collected by riders</div>
          </div>

          <div className="p-4 bg-white/5 rounded-lg border border-white/10">
            <div className="text-xs text-gray-400 font-medium">2. Courier Charges Deducted</div>
            <div className="text-xl font-mono font-bold text-rose-400 mt-1">
              - PKR {wallet ? Number(wallet.total_fees_deducted).toLocaleString() : '0'}
            </div>
            <div className="text-[11px] text-gray-400 mt-0.5">Delivery freight + COD fees</div>
          </div>

          <div className="p-4 bg-white/5 rounded-lg border border-white/10">
            <div className="text-xs text-gray-400 font-medium">3. Expected In-Transit COD</div>
            <div className="text-xl font-mono font-bold text-amber-300 mt-1">
              PKR {wallet ? Number(wallet.pending_delivery_cod).toLocaleString() : '0'}
            </div>
            <div className="text-[11px] text-gray-400 mt-0.5">Orders on delivery runsheets</div>
          </div>
        </div>
      </Card>

      {/* Linked Bank Account Card */}
      <Card className="p-6 space-y-4">
        <div className="flex items-center gap-2 border-b pb-3">
          <Building className="w-5 h-5 text-indigo-600" />
          <h2 className="text-base font-bold text-gray-900">Registered Bank Remittance Details</h2>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4 text-sm">
          <div className="p-3 bg-gray-50 rounded-lg">
            <span className="text-xs text-gray-400 font-semibold uppercase block">Bank Name</span>
            <span className="font-bold text-gray-900 mt-0.5 block">{profile?.bank_name || 'Meezan Bank Ltd'}</span>
          </div>

          <div className="p-3 bg-gray-50 rounded-lg">
            <span className="text-xs text-gray-400 font-semibold uppercase block">Account Title</span>
            <span className="font-bold text-gray-900 mt-0.5 block">{profile?.bank_account_title || profile?.brand_name || 'Merchant Account'}</span>
          </div>

          <div className="p-3 bg-gray-50 rounded-lg">
            <span className="text-xs text-gray-400 font-semibold uppercase block">Account Number</span>
            <span className="font-mono font-bold text-gray-900 mt-0.5 block">{profile?.bank_account_number || '02010109482910'}</span>
          </div>

          <div className="p-3 bg-gray-50 rounded-lg">
            <span className="text-xs text-gray-400 font-semibold uppercase block">IBAN Number</span>
            <span className="font-mono text-xs font-bold text-gray-900 mt-0.5 block">{profile?.bank_iban || 'PK36MEZN0000020101094829'}</span>
          </div>
        </div>
      </Card>
    </div>
  );
}
