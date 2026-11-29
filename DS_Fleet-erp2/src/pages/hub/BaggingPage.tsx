import React, { useState, useEffect, useCallback } from 'react';
import { Package, ShieldCheck, Plus, CheckCircle2, AlertOctagon, Scale, Truck, Lock } from 'lucide-react';
import { hubApi, type Bag } from '../../lib/hubApi';
import { useBranches } from '../../lib/useBranches';
import { ScannerListener } from './ScannerListener';

export const BaggingPage: React.FC = () => {
  const { branches } = useBranches();
  const [activeBags, setActiveBags] = useState<Bag[]>([]);
  const [selectedBagId, setSelectedBagId] = useState<string>('');
  const [selectedBag, setSelectedBag] = useState<Bag | null>(null);
  const [, setIsLoading] = useState<boolean>(true);
  const [isCreatingBag, setIsCreatingBag] = useState<boolean>(false);
  const [newBagDestBranch, setNewBagDestBranch] = useState<string>('');
  
  // Seal modal state
  const [isSealModalOpen, setIsSealModalOpen] = useState<boolean>(false);
  const [sealNumber, setSealNumber] = useState<string>('');
  const [isSealing, setIsSealing] = useState<boolean>(false);
  const [sealError, setSealError] = useState<string>('');

  const loadData = useCallback(async () => {
    try {
      setIsLoading(true);
      const bags = await hubApi.fetchBags({ status: 'open' });
      setActiveBags(bags);
      if (bags.length > 0 && !selectedBagId) {
        setSelectedBagId(bags[0].id);
      }
    } catch (err) {
      console.error('Failed to load hub data:', err);
    } finally {
      setIsLoading(false);
    }
  }, [selectedBagId]);

  useEffect(() => {
    loadData();
  }, [loadData]);

  const loadBagDetail = useCallback(async (bagId: string) => {
    if (!bagId) {
      setSelectedBag(null);
      return;
    }
    try {
      const detail = await hubApi.fetchBagDetail(bagId);
      setSelectedBag(detail);
    } catch (err) {
      console.error('Failed to fetch bag detail:', err);
    }
  }, []);

  useEffect(() => {
    if (selectedBagId) {
      loadBagDetail(selectedBagId);
    }
  }, [selectedBagId, loadBagDetail]);

  const handleCreateBag = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newBagDestBranch) return;
    try {
      setIsCreatingBag(true);
      const created = await hubApi.createBag({ destination_branch: newBagDestBranch });
      setActiveBags((prev) => [created, ...prev]);
      setSelectedBagId(created.id);
      setNewBagDestBranch('');
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : 'Failed to create bag';
      alert(`Error creating bag: ${msg}`);
    } finally {
      setIsCreatingBag(false);
    }
  };

  const handleScanBarcode = async (barcode: string): Promise<{ success: boolean; message?: string }> => {
    if (!selectedBag) {
      return { success: false, message: 'No open bag selected! Please create or select a bag first.' };
    }

    try {
      const res = await hubApi.scanParcelIntoBag(selectedBag.id, barcode);
      if (res.success) {
        // Refresh bag detail
        await loadBagDetail(selectedBag.id);
        return {
          success: true,
          message: `CN ${res.tracking_number} accepted! Dest: ${res.destination_city} (${res.chargeable_weight_kg} kg). Total Bag: ${res.bag_total_parcels} pcs.`,
        };
      } else {
        return { success: false, message: res.error || 'Scan rejected' };
      }
    } catch (err: unknown) {
      const errorMsg = (err as { response?: { data?: { error?: string } } })?.response?.data?.error ||
        (err instanceof Error ? err.message : 'Scan failed');
      return { success: false, message: errorMsg };
    }
  };

  const handleSealBagSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedBag || !sealNumber.trim()) return;

    try {
      setIsSealing(true);
      setSealError('');
      await hubApi.sealBag(selectedBag.id, sealNumber.trim());
      setIsSealModalOpen(false);
      setSealNumber('');
      alert(`Bag ${selectedBag.bag_number} successfully SEALED with Seal #${sealNumber.toUpperCase()}!`);
      // Reload bags
      await loadData();
    } catch (err: unknown) {
      const msg = (err as { response?: { data?: { error?: string } } })?.response?.data?.error ||
        (err instanceof Error ? err.message : 'Failed to seal bag');
      setSealError(msg);
    } finally {
      setIsSealing(false);
    }
  };

  return (
    <div className="p-6 max-w-7xl mx-auto space-y-6">
      {/* Top Header */}
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4 border-b pb-5 dark:border-slate-800">
        <div>
          <div className="flex items-center gap-2">
            <Package className="w-8 h-8 text-primary-600" />
            <h1 className="text-2xl font-bold text-slate-900 dark:text-white">Hub Barcode Scanning & Security Bagging</h1>
          </div>
          <p className="text-sm text-slate-500 dark:text-slate-400 mt-1">
            High-speed scanning terminal (&lt;100ms) with automated misrouting guard and tamper-evident sealing.
          </p>
        </div>

        {/* Quick Bag Creator */}
        <form onSubmit={handleCreateBag} className="flex items-center gap-2">
          <select
            value={newBagDestBranch}
            onChange={(e) => setNewBagDestBranch(e.target.value)}
            className="px-3 py-2 text-sm bg-white dark:bg-slate-900 border border-slate-300 dark:border-slate-700 rounded-lg text-slate-900 dark:text-white"
          >
            <option value="">Select Destination Hub...</option>
            {branches.map((b) => (
              <option key={b.id} value={b.id}>
                {b.name} ({b.code})
              </option>
            ))}
          </select>
          <button
            type="submit"
            disabled={!newBagDestBranch || isCreatingBag}
            className="flex items-center gap-1.5 px-4 py-2 text-sm font-semibold text-white bg-primary-600 hover:bg-primary-700 disabled:opacity-50 rounded-lg shadow-sm"
          >
            <Plus className="w-4 h-4" />
            New Bag
          </button>
        </form>
      </div>

      {/* Bag Selection Strip */}
      <div className="bg-slate-50 dark:bg-slate-900/60 p-4 rounded-xl border border-slate-200 dark:border-slate-800">
        <label className="block text-xs font-semibold uppercase tracking-wider text-slate-500 mb-2">
          Active Open Bags in Hub
        </label>
        {activeBags.length === 0 ? (
          <div className="text-sm text-slate-500 italic">No open bags. Create a new bag above to start scanning.</div>
        ) : (
          <div className="flex gap-2 overflow-x-auto pb-1">
            {activeBags.map((b) => (
              <button
                key={b.id}
                onClick={() => setSelectedBagId(b.id)}
                className={`px-4 py-2 rounded-lg text-sm font-medium border whitespace-nowrap transition-all ${
                  selectedBagId === b.id
                    ? 'bg-primary-600 text-white border-primary-600 shadow-md ring-2 ring-primary-600/30'
                    : 'bg-white dark:bg-slate-800 text-slate-700 dark:text-slate-300 border-slate-300 dark:border-slate-700 hover:border-primary-500'
                }`}
              >
                <div className="font-mono font-bold">{b.bag_number}</div>
                <div className="text-xs opacity-80">
                  To: {b.destination_branch_name} ({b.total_parcels} pcs)
                </div>
              </button>
            ))}
          </div>
        )}
      </div>

      {selectedBag && (
        <>
          {/* Active Bag KPI Card & Controls */}
          <div className="grid grid-cols-1 md:grid-cols-4 gap-4">
            <div className="bg-white dark:bg-slate-800 p-5 rounded-xl border border-slate-200 dark:border-slate-700 shadow-sm">
              <div className="text-xs font-medium uppercase text-slate-500">Active Bag Number</div>
              <div className="text-xl font-mono font-bold text-slate-900 dark:text-white mt-1">
                {selectedBag.bag_number}
              </div>
              <div className="text-xs text-primary-600 font-semibold mt-1">Status: {selectedBag.status.toUpperCase()}</div>
            </div>

            <div className="bg-white dark:bg-slate-800 p-5 rounded-xl border border-slate-200 dark:border-slate-700 shadow-sm">
              <div className="text-xs font-medium uppercase text-slate-500">Route & Hub Target</div>
              <div className="text-base font-bold text-slate-900 dark:text-white mt-1 flex items-center gap-1.5">
                <Truck className="w-4 h-4 text-emerald-600" />
                <span>{selectedBag.destination_branch_name}</span>
              </div>
              <div className="text-xs text-slate-400 mt-1">From: {selectedBag.origin_branch_name}</div>
            </div>

            <div className="bg-white dark:bg-slate-800 p-5 rounded-xl border border-slate-200 dark:border-slate-700 shadow-sm">
              <div className="text-xs font-medium uppercase text-slate-500">Total Parcels In Bag</div>
              <div className="text-2xl font-bold text-slate-900 dark:text-white mt-1 flex items-center gap-1.5">
                <Package className="w-5 h-5 text-indigo-600" />
                <span>{selectedBag.total_parcels}</span>
              </div>
              <div className="text-xs text-slate-400 mt-1">Max capacity: 150 pcs</div>
            </div>

            <div className="bg-white dark:bg-slate-800 p-5 rounded-xl border border-slate-200 dark:border-slate-700 shadow-sm">
              <div className="text-xs font-medium uppercase text-slate-500">Gross Bag Weight</div>
              <div className="text-2xl font-bold text-slate-900 dark:text-white mt-1 flex items-center gap-1.5">
                <Scale className="w-5 h-5 text-amber-600" />
                <span>{Number(selectedBag.total_weight_kg).toFixed(2)} kg</span>
              </div>
              <div className="mt-2">
                <button
                  onClick={() => setIsSealModalOpen(true)}
                  disabled={selectedBag.total_parcels === 0}
                  className="w-full py-1.5 px-3 text-xs font-bold text-white bg-emerald-600 hover:bg-emerald-700 disabled:opacity-50 rounded-lg flex items-center justify-center gap-1 transition-colors"
                >
                  <Lock className="w-3.5 h-3.5" />
                  Seal Bag
                </button>
              </div>
            </div>
          </div>

          {/* Barcode Scanner Listener Terminal */}
          <div className="bg-slate-900 p-6 rounded-2xl shadow-xl text-white space-y-4">
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-2">
                <div className="w-3 h-3 bg-emerald-400 rounded-full animate-ping" />
                <span className="font-semibold text-sm uppercase tracking-wide text-emerald-400">
                  Barcode Scanner Ready — Active Bag: {selectedBag.bag_number}
                </span>
              </div>
              <span className="text-xs text-slate-400">USB / Bluetooth Laser Input Active</span>
            </div>

            <ScannerListener
              onScan={handleScanBarcode}
              placeholder={`Scan Consignment Note into ${selectedBag.bag_number} (To: ${selectedBag.destination_branch_name})...`}
              autoFocus={true}
            />
          </div>

          {/* Bagged Parcels Table */}
          <div className="bg-white dark:bg-slate-800 rounded-xl border border-slate-200 dark:border-slate-700 overflow-hidden shadow-sm">
            <div className="px-6 py-4 border-b border-slate-200 dark:border-slate-700 flex items-center justify-between">
              <h3 className="font-bold text-slate-900 dark:text-white">
                Bag Contents ({selectedBag.items?.length || 0} parcels)
              </h3>
              <span className="text-xs text-slate-500">Real-time scan audit trail</span>
            </div>

            <div className="overflow-x-auto">
              <table className="w-full text-left text-sm">
                <thead className="bg-slate-50 dark:bg-slate-900/50 text-slate-600 dark:text-slate-400 text-xs font-semibold uppercase">
                  <tr>
                    <th className="px-6 py-3">#</th>
                    <th className="px-6 py-3">Tracking Number</th>
                    <th className="px-6 py-3">Consignee</th>
                    <th className="px-6 py-3">Destination City</th>
                    <th className="px-6 py-3">Weight (kg)</th>
                    <th className="px-6 py-3">COD Amount</th>
                    <th className="px-6 py-3">Scanned Time</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                  {!selectedBag.items || selectedBag.items.length === 0 ? (
                    <tr>
                      <td colSpan={7} className="px-6 py-8 text-center text-slate-400 italic">
                        No parcels scanned into this bag yet. Scan parcel barcodes using the terminal above.
                      </td>
                    </tr>
                  ) : (
                    selectedBag.items.map((item, idx) => (
                      <tr key={item.id} className="hover:bg-slate-50 dark:hover:bg-slate-700/30">
                        <td className="px-6 py-3 text-slate-400 font-mono text-xs">{idx + 1}</td>
                        <td className="px-6 py-3 font-mono font-bold text-primary-600 dark:text-primary-400">
                          {item.tracking_number}
                        </td>
                        <td className="px-6 py-3 font-medium text-slate-800 dark:text-slate-200">
                          {item.consignee_name}
                        </td>
                        <td className="px-6 py-3 text-slate-600 dark:text-slate-400">
                          {item.destination_city_name}
                        </td>
                        <td className="px-6 py-3 font-mono">
                          {Number(item.chargeable_weight_kg).toFixed(2)}
                        </td>
                        <td className="px-6 py-3 font-mono font-semibold text-emerald-600">
                          PKR {Number(item.cod_amount).toLocaleString()}
                        </td>
                        <td className="px-6 py-3 text-xs text-slate-400">
                          {new Date(item.scanned_at).toLocaleTimeString()}
                        </td>
                      </tr>
                    ))
                  )}
                </tbody>
              </table>
            </div>
          </div>
        </>
      )}

      {/* Seal Bag Modal */}
      {isSealModalOpen && selectedBag && (
        <div className="fixed inset-0 z-50 bg-slate-900/60 backdrop-blur-sm flex items-center justify-center p-4">
          <div className="bg-white dark:bg-slate-800 rounded-2xl max-w-md w-full p-6 shadow-2xl border border-slate-200 dark:border-slate-700">
            <div className="flex items-center gap-3 text-emerald-600 mb-4">
              <ShieldCheck className="w-8 h-8" />
              <div>
                <h3 className="text-lg font-bold text-slate-900 dark:text-white">Seal Security Bag</h3>
                <p className="text-xs text-slate-500">Lock bag with tamper-evident plastic seal barcode</p>
              </div>
            </div>

            <div className="p-3 bg-slate-50 dark:bg-slate-900/60 rounded-xl space-y-1 mb-4 text-xs">
              <div><span className="font-semibold">Bag Number:</span> {selectedBag.bag_number}</div>
              <div><span className="font-semibold">Destination:</span> {selectedBag.destination_branch_name}</div>
              <div><span className="font-semibold">Total Parcels:</span> {selectedBag.total_parcels} pieces</div>
              <div><span className="font-semibold">Total Weight:</span> {Number(selectedBag.total_weight_kg).toFixed(2)} kg</div>
            </div>

            {sealError && (
              <div className="p-3 bg-rose-50 text-rose-800 text-xs rounded-lg border border-rose-300 mb-4 font-medium flex items-center gap-2">
                <AlertOctagon className="w-4 h-4 text-rose-600 flex-shrink-0" />
                <span>{sealError}</span>
              </div>
            )}

            <form onSubmit={handleSealBagSubmit} className="space-y-4">
              <div>
                <label className="block text-xs font-semibold uppercase text-slate-600 dark:text-slate-300 mb-1">
                  Tamper-Evident Plastic Seal Barcode Number *
                </label>
                <input
                  type="text"
                  required
                  autoFocus
                  value={sealNumber}
                  onChange={(e) => setSealNumber(e.target.value.toUpperCase())}
                  placeholder="e.g. SEAL-PK-981240"
                  className="w-full px-4 py-2.5 font-mono text-base bg-white dark:bg-slate-900 border border-slate-300 dark:border-slate-700 rounded-xl text-slate-900 dark:text-white outline-none focus:border-emerald-600 focus:ring-2 focus:ring-emerald-600/20"
                />
              </div>

              <div className="flex items-center justify-end gap-3 pt-2">
                <button
                  type="button"
                  onClick={() => {
                    setIsSealModalOpen(false);
                    setSealError('');
                  }}
                  className="px-4 py-2 text-sm font-medium text-slate-700 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-slate-700 rounded-lg"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={!sealNumber.trim() || isSealing}
                  className="px-5 py-2 text-sm font-bold text-white bg-emerald-600 hover:bg-emerald-700 disabled:opacity-50 rounded-lg shadow-sm flex items-center gap-1.5"
                >
                  <CheckCircle2 className="w-4 h-4" />
                  {isSealing ? 'Locking...' : 'Confirm & Seal Bag'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
};
