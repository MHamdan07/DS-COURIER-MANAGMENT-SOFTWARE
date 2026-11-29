import React, { useState, useEffect, useCallback } from 'react';
import { Truck, CheckCircle2, Send, Plus, ArrowRight, ShieldAlert, Sparkles, Check } from 'lucide-react';
import { hubApi, type Manifest, type Bag, type DebagResult } from '../../lib/hubApi';
import { useBranches } from '../../lib/useBranches';

export const ManifestPage: React.FC = () => {
  const [activeTab, setActiveTab] = useState<'outbound' | 'inbound'>('outbound');
  const [manifests, setManifests] = useState<Manifest[]>([]);
  const { branches } = useBranches();
  const [sealedBags, setSealedBags] = useState<Bag[]>([]);
  const [isLoading, setIsLoading] = useState<boolean>(true);

  // New Manifest Modal state
  const [isCreateModalOpen, setIsCreateModalOpen] = useState<boolean>(false);
  const [destBranchId, setDestBranchId] = useState<string>('');
  const [vehicleNo, setVehicleNo] = useState<string>('');
  const [driverName, setDriverName] = useState<string>('');
  const [driverPhone, setDriverPhone] = useState<string>('');
  const [sealNo, setSealNo] = useState<string>('');
  const [selectedBagIds, setSelectedBagIds] = useState<string[]>([]);
  const [isSubmitting, setIsSubmitting] = useState<boolean>(false);

  // Debag modal state
  const [selectedBagForDebag, setSelectedBagForDebag] = useState<Bag | null>(null);
  const [debagBarcodeBuffer, setDebagBarcodeBuffer] = useState<string>('');
  const [scannedParcels, setScannedParcels] = useState<string[]>([]);
  const [debagResult, setDebagResult] = useState<DebagResult | null>(null);
  const [isDebagging, setIsDebagging] = useState<boolean>(false);

  const loadData = useCallback(async () => {
    try {
      setIsLoading(true);
      const [mnfList, bags] = await Promise.all([
        hubApi.fetchManifests(),
        hubApi.fetchBags({ status: 'sealed' }),
      ]);
      setManifests(mnfList);
      setSealedBags(bags);
    } catch (err) {
      console.error('Failed to load manifests:', err);
    } finally {
      setIsLoading(false);
    }
  }, []);

  useEffect(() => {
    loadData();
  }, [loadData]);

  const handleCreateManifest = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!destBranchId || !vehicleNo || !driverName || !driverPhone || selectedBagIds.length === 0) {
      alert('Please fill all required fields and select at least one sealed bag.');
      return;
    }

    try {
      setIsSubmitting(true);
      await hubApi.createManifest({
        destination_branch_id: destBranchId,
        vehicle_number: vehicleNo,
        driver_name: driverName,
        driver_phone: driverPhone,
        container_seal_number: sealNo,
        bag_ids: selectedBagIds,
      });

      setIsCreateModalOpen(false);
      setVehicleNo('');
      setDriverName('');
      setDriverPhone('');
      setSealNo('');
      setSelectedBagIds([]);
      await loadData();
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : 'Failed to create manifest';
      alert(`Error creating manifest: ${msg}`);
    } finally {
      setIsSubmitting(false);
    }
  };

  const handleDispatch = async (manifestId: string) => {
    if (!window.confirm('Are you sure you want to dispatch this vehicle manifest? All linked bags and parcels will be marked IN TRANSIT.')) {
      return;
    }
    try {
      await hubApi.dispatchManifest(manifestId);
      await loadData();
    } catch (err: unknown) {
      alert(`Failed to dispatch: ${err instanceof Error ? err.message : 'Error'}`);
    }
  };

  const handleReceive = async (manifestId: string) => {
    try {
      await hubApi.receiveManifest(manifestId);
      await loadData();
      alert('Manifest received successfully at destination hub!');
    } catch (err: unknown) {
      alert(`Failed to receive manifest: ${err instanceof Error ? err.message : 'Error'}`);
    }
  };

  const handleAddDebagScan = (e: React.FormEvent) => {
    e.preventDefault();
    const cn = debagBarcodeBuffer.trim().toUpperCase();
    if (!cn) return;
    if (!scannedParcels.includes(cn)) {
      setScannedParcels((prev) => [cn, ...prev]);
    }
    setDebagBarcodeBuffer('');
  };

  const handleExecuteDebagReconciliation = async () => {
    if (!selectedBagForDebag) return;
    try {
      setIsDebagging(true);
      const result = await hubApi.debagBag(selectedBagForDebag.id, scannedParcels);
      setDebagResult(result);
      await loadData();
    } catch (err: unknown) {
      alert(`Debag reconciliation failed: ${err instanceof Error ? err.message : 'Error'}`);
    } finally {
      setIsDebagging(false);
    }
  };

  const filteredManifests = manifests.filter((m) => {
    if (activeTab === 'outbound') {
      return m.status === 'draft' || m.status === 'dispatched';
    }
    return m.status === 'dispatched' || m.status === 'received' || m.status === 'completed';
  });

  return (
    <div className="p-6 max-w-7xl mx-auto space-y-6">
      {/* Page Header */}
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4 border-b pb-5 dark:border-slate-800">
        <div>
          <div className="flex items-center gap-2">
            <Truck className="w-8 h-8 text-primary-600" />
            <h1 className="text-2xl font-bold text-slate-900 dark:text-white">Inter-Branch Vehicle Manifests</h1>
          </div>
          <p className="text-sm text-slate-500 dark:text-slate-400 mt-1">
            Dispatch, transport tracking, receiving, and debagging discrepancy reconciliation.
          </p>
        </div>

        <button
          onClick={() => setIsCreateModalOpen(true)}
          className="flex items-center gap-2 px-5 py-2.5 text-sm font-bold text-white bg-primary-600 hover:bg-primary-700 rounded-xl shadow-md transition-colors"
        >
          <Plus className="w-4 h-4" />
          Create Transfer Manifest
        </button>
      </div>

      {/* Tabs */}
      <div className="flex border-b border-slate-200 dark:border-slate-800">
        <button
          onClick={() => setActiveTab('outbound')}
          className={`py-3 px-6 text-sm font-semibold border-b-2 transition-all ${
            activeTab === 'outbound'
              ? 'border-primary-600 text-primary-600 dark:text-primary-400'
              : 'border-transparent text-slate-500 hover:text-slate-700 dark:hover:text-slate-300'
          }`}
        >
          Outbound Manifests (Dispatch)
        </button>
        <button
          onClick={() => setActiveTab('inbound')}
          className={`py-3 px-6 text-sm font-semibold border-b-2 transition-all ${
            activeTab === 'inbound'
              ? 'border-primary-600 text-primary-600 dark:text-primary-400'
              : 'border-transparent text-slate-500 hover:text-slate-700 dark:hover:text-slate-300'
          }`}
        >
          Inbound Manifests & Debagging
        </button>
      </div>

      {/* Manifests Table */}
      <div className="bg-white dark:bg-slate-800 rounded-xl border border-slate-200 dark:border-slate-700 shadow-sm overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="bg-slate-50 dark:bg-slate-900/50 text-slate-600 dark:text-slate-400 text-xs font-semibold uppercase">
              <tr>
                <th className="px-6 py-3">Manifest #</th>
                <th className="px-6 py-3">Route</th>
                <th className="px-6 py-3">Vehicle & Driver</th>
                <th className="px-6 py-3">Bags / Weight</th>
                <th className="px-6 py-3">Status</th>
                <th className="px-6 py-3 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
              {isLoading ? (
                <tr>
                  <td colSpan={6} className="px-6 py-8 text-center text-slate-400">
                    Loading transfer manifests...
                  </td>
                </tr>
              ) : filteredManifests.length === 0 ? (
                <tr>
                  <td colSpan={6} className="px-6 py-8 text-center text-slate-400 italic">
                    No {activeTab} manifests found.
                  </td>
                </tr>
              ) : (
                filteredManifests.map((m) => (
                  <tr key={m.id} className="hover:bg-slate-50 dark:hover:bg-slate-700/30">
                    <td className="px-6 py-4 font-mono font-bold text-primary-600">
                      {m.manifest_number}
                    </td>
                    <td className="px-6 py-4">
                      <div className="flex items-center gap-1.5 font-medium text-slate-800 dark:text-slate-200">
                        <span>{m.origin_branch_name}</span>
                        <ArrowRight className="w-3.5 h-3.5 text-slate-400" />
                        <span>{m.destination_branch_name}</span>
                      </div>
                    </td>
                    <td className="px-6 py-4">
                      <div className="font-semibold text-slate-800 dark:text-slate-200">{m.vehicle_number}</div>
                      <div className="text-xs text-slate-400">{m.driver_name} ({m.driver_phone})</div>
                    </td>
                    <td className="px-6 py-4">
                      <div className="font-semibold text-slate-800 dark:text-slate-200">{m.total_bags} bags ({m.total_parcels} pcs)</div>
                      <div className="text-xs text-slate-400">{Number(m.total_weight_kg).toFixed(1)} kg gross</div>
                    </td>
                    <td className="px-6 py-4">
                      <span
                        className={`inline-block px-2.5 py-1 text-xs font-bold rounded-full ${
                          m.status === 'draft'
                            ? 'bg-amber-100 text-amber-800 dark:bg-amber-950/60 dark:text-amber-300'
                            : m.status === 'dispatched'
                            ? 'bg-blue-100 text-blue-800 dark:bg-blue-950/60 dark:text-blue-300'
                            : 'bg-emerald-100 text-emerald-800 dark:bg-emerald-950/60 dark:text-emerald-300'
                        }`}
                      >
                        {m.status.toUpperCase()}
                      </span>
                    </td>
                    <td className="px-6 py-4 text-right space-x-2">
                      {m.status === 'draft' && (
                        <button
                          onClick={() => handleDispatch(m.id)}
                          className="px-3 py-1.5 text-xs font-bold text-white bg-blue-600 hover:bg-blue-700 rounded-lg inline-flex items-center gap-1"
                        >
                          <Send className="w-3.5 h-3.5" />
                          Dispatch
                        </button>
                      )}
                      {m.status === 'dispatched' && activeTab === 'inbound' && (
                        <button
                          onClick={() => handleReceive(m.id)}
                          className="px-3 py-1.5 text-xs font-bold text-white bg-emerald-600 hover:bg-emerald-700 rounded-lg inline-flex items-center gap-1"
                        >
                          <CheckCircle2 className="w-3.5 h-3.5" />
                          Receive Hub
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

      {/* Debagging Station Trigger & Active Inbound Bags */}
      {activeTab === 'inbound' && (
        <div className="bg-slate-50 dark:bg-slate-900/60 p-6 rounded-2xl border border-slate-200 dark:border-slate-800 space-y-4">
          <div className="flex items-center justify-between">
            <div>
              <h3 className="text-lg font-bold text-slate-900 dark:text-white">Debagging & Discrepancy Reconciliation</h3>
              <p className="text-xs text-slate-500">Scan sealed bags received at this hub to verify internal consignments</p>
            </div>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
            {sealedBags.map((bag) => (
              <div
                key={bag.id}
                className="bg-white dark:bg-slate-800 p-4 rounded-xl border border-slate-200 dark:border-slate-700 shadow-sm flex flex-col justify-between"
              >
                <div>
                  <div className="font-mono font-bold text-base text-slate-900 dark:text-white">{bag.bag_number}</div>
                  <div className="text-xs text-slate-400 mt-1">Seal: {bag.seal_number || 'N/A'}</div>
                  <div className="text-xs text-slate-500 mt-1">
                    Expected: {bag.total_parcels} parcels ({Number(bag.total_weight_kg).toFixed(1)} kg)
                  </div>
                </div>

                <button
                  onClick={() => {
                    setSelectedBagForDebag(bag);
                    setScannedParcels([]);
                    setDebagResult(null);
                  }}
                  className="mt-4 w-full py-2 text-xs font-bold text-white bg-indigo-600 hover:bg-indigo-700 rounded-lg flex items-center justify-center gap-1.5"
                >
                  <Sparkles className="w-3.5 h-3.5" />
                  Start Debagging
                </button>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Create Manifest Modal */}
      {isCreateModalOpen && (
        <div className="fixed inset-0 z-50 bg-slate-900/60 backdrop-blur-sm flex items-center justify-center p-4">
          <div className="bg-white dark:bg-slate-800 rounded-2xl max-w-xl w-full p-6 shadow-2xl border border-slate-200 dark:border-slate-700 max-h-[90vh] overflow-y-auto">
            <h3 className="text-lg font-bold text-slate-900 dark:text-white mb-1">Create Inter-Branch Transfer Manifest</h3>
            <p className="text-xs text-slate-500 mb-4">Link sealed bags to a transport truck moving between hubs</p>

            <form onSubmit={handleCreateManifest} className="space-y-4">
              <div>
                <label className="block text-xs font-semibold uppercase text-slate-600 dark:text-slate-300 mb-1">
                  Destination Hub Branch *
                </label>
                <select
                  required
                  value={destBranchId}
                  onChange={(e) => setDestBranchId(e.target.value)}
                  className="w-full px-3 py-2 text-sm bg-white dark:bg-slate-900 border border-slate-300 dark:border-slate-700 rounded-lg"
                >
                  <option value="">Select Destination Hub...</option>
                  {branches.map((b) => (
                    <option key={b.id} value={b.id}>{b.name} ({b.code})</option>
                  ))}
                </select>
              </div>

              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block text-xs font-semibold uppercase text-slate-600 dark:text-slate-300 mb-1">
                    Vehicle Reg Number *
                  </label>
                  <input
                    type="text"
                    required
                    placeholder="e.g. LES-19-4820"
                    value={vehicleNo}
                    onChange={(e) => setVehicleNo(e.target.value.toUpperCase())}
                    className="w-full px-3 py-2 text-sm font-mono bg-white dark:bg-slate-900 border border-slate-300 dark:border-slate-700 rounded-lg"
                  />
                </div>
                <div>
                  <label className="block text-xs font-semibold uppercase text-slate-600 dark:text-slate-300 mb-1">
                    Container Seal Barcode
                  </label>
                  <input
                    type="text"
                    placeholder="e.g. TRUCK-SEAL-8891"
                    value={sealNo}
                    onChange={(e) => setSealNo(e.target.value.toUpperCase())}
                    className="w-full px-3 py-2 text-sm font-mono bg-white dark:bg-slate-900 border border-slate-300 dark:border-slate-700 rounded-lg"
                  />
                </div>
              </div>

              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block text-xs font-semibold uppercase text-slate-600 dark:text-slate-300 mb-1">
                    Driver Full Name *
                  </label>
                  <input
                    type="text"
                    required
                    placeholder="e.g. Tariq Mahmood"
                    value={driverName}
                    onChange={(e) => setDriverName(e.target.value)}
                    className="w-full px-3 py-2 text-sm bg-white dark:bg-slate-900 border border-slate-300 dark:border-slate-700 rounded-lg"
                  />
                </div>
                <div>
                  <label className="block text-xs font-semibold uppercase text-slate-600 dark:text-slate-300 mb-1">
                    Driver Phone *
                  </label>
                  <input
                    type="text"
                    required
                    placeholder="03001234567"
                    value={driverPhone}
                    onChange={(e) => setDriverPhone(e.target.value)}
                    className="w-full px-3 py-2 text-sm bg-white dark:bg-slate-900 border border-slate-300 dark:border-slate-700 rounded-lg"
                  />
                </div>
              </div>

              {/* Sealed Bags Selection */}
              <div>
                <label className="block text-xs font-semibold uppercase text-slate-600 dark:text-slate-300 mb-2">
                  Select Sealed Bags to Load ({selectedBagIds.length} selected) *
                </label>
                <div className="border border-slate-200 dark:border-slate-700 rounded-xl p-3 max-h-48 overflow-y-auto space-y-2 bg-slate-50 dark:bg-slate-900/40">
                  {sealedBags.length === 0 ? (
                    <div className="text-xs text-slate-400 italic">No sealed bags currently available for manifesting.</div>
                  ) : (
                    sealedBags.map((bag) => (
                      <label
                        key={bag.id}
                        className="flex items-center gap-3 p-2 bg-white dark:bg-slate-800 rounded-lg border border-slate-200 dark:border-slate-700 text-xs cursor-pointer hover:border-primary-500"
                      >
                        <input
                          type="checkbox"
                          checked={selectedBagIds.includes(bag.id)}
                          onChange={(e) => {
                            if (e.target.checked) {
                              setSelectedBagIds([...selectedBagIds, bag.id]);
                            } else {
                              setSelectedBagIds(selectedBagIds.filter((id) => id !== bag.id));
                            }
                          }}
                          className="w-4 h-4 text-primary-600 rounded"
                        />
                        <div className="flex-1 font-mono font-bold text-slate-900 dark:text-white">
                          {bag.bag_number}
                        </div>
                        <div className="text-slate-500">
                          To: {bag.destination_branch_name} | {bag.total_parcels} pcs | {Number(bag.total_weight_kg).toFixed(1)} kg
                        </div>
                      </label>
                    ))
                  )}
                </div>
              </div>

              <div className="flex justify-end gap-3 pt-3">
                <button
                  type="button"
                  onClick={() => setIsCreateModalOpen(false)}
                  className="px-4 py-2 text-sm text-slate-700 dark:text-slate-300 hover:bg-slate-100 rounded-lg"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={isSubmitting || selectedBagIds.length === 0}
                  className="px-5 py-2 text-sm font-bold text-white bg-primary-600 hover:bg-primary-700 disabled:opacity-50 rounded-lg"
                >
                  {isSubmitting ? 'Creating...' : 'Create Manifest'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* Debagging Reconciliation Modal */}
      {selectedBagForDebag && (
        <div className="fixed inset-0 z-50 bg-slate-900/60 backdrop-blur-sm flex items-center justify-center p-4">
          <div className="bg-white dark:bg-slate-800 rounded-2xl max-w-2xl w-full p-6 shadow-2xl border border-slate-200 dark:border-slate-700 max-h-[90vh] overflow-y-auto space-y-4">
            <div className="flex items-center justify-between border-b pb-3 dark:border-slate-700">
              <div>
                <h3 className="text-lg font-bold text-slate-900 dark:text-white">
                  Debagging Station — {selectedBagForDebag.bag_number}
                </h3>
                <p className="text-xs text-slate-500">
                  Expected: {selectedBagForDebag.total_parcels} pieces | Seal: {selectedBagForDebag.seal_number || 'None'}
                </p>
              </div>
              <button
                onClick={() => setSelectedBagForDebag(null)}
                className="text-slate-400 hover:text-slate-600 text-lg font-bold"
              >
                ×
              </button>
            </div>

            {/* Barcode scanner input */}
            <form onSubmit={handleAddDebagScan} className="flex gap-2">
              <input
                type="text"
                autoFocus
                placeholder="Scan parcel barcode into debag station..."
                value={debagBarcodeBuffer}
                onChange={(e) => setDebagBarcodeBuffer(e.target.value)}
                className="flex-1 px-4 py-2.5 font-mono text-sm bg-slate-50 dark:bg-slate-900 border border-slate-300 dark:border-slate-700 rounded-xl"
              />
              <button
                type="submit"
                className="px-4 py-2.5 text-sm font-bold text-white bg-indigo-600 hover:bg-indigo-700 rounded-xl"
              >
                Scan CN
              </button>
            </form>

            {/* Scanned List */}
            <div className="border border-slate-200 dark:border-slate-700 rounded-xl p-3 bg-slate-50 dark:bg-slate-900/40">
              <div className="text-xs font-semibold uppercase text-slate-500 mb-2">
                Scanned Consignments ({scannedParcels.length} pcs)
              </div>
              <div className="flex flex-wrap gap-1.5 max-h-36 overflow-y-auto">
                {scannedParcels.map((cn) => (
                  <span
                    key={cn}
                    className="px-2.5 py-1 text-xs font-mono font-bold bg-indigo-100 text-indigo-800 dark:bg-indigo-950/60 dark:text-indigo-300 rounded-md"
                  >
                    {cn}
                  </span>
                ))}
              </div>
            </div>

            {/* Reconciliation Report Banner */}
            {debagResult && (
              <div
                className={`p-4 rounded-xl border text-sm space-y-2 ${
                  debagResult.has_discrepancy
                    ? 'bg-rose-50 border-rose-300 text-rose-900 dark:bg-rose-950/40 dark:border-rose-800 dark:text-rose-200'
                    : 'bg-emerald-50 border-emerald-300 text-emerald-900 dark:bg-emerald-950/40 dark:border-emerald-800 dark:text-emerald-200'
                }`}
              >
                <div className="flex items-center gap-2 font-bold">
                  {debagResult.has_discrepancy ? (
                    <ShieldAlert className="w-5 h-5 text-rose-600" />
                  ) : (
                    <Check className="w-5 h-5 text-emerald-600" />
                  )}
                  <span>{debagResult.reconciliation_summary}</span>
                </div>
                <div className="text-xs grid grid-cols-2 gap-2">
                  <div>Expected: {debagResult.total_expected} pcs</div>
                  <div>Accounted: {debagResult.total_received} pcs</div>
                  {debagResult.missing_parcels.length > 0 && (
                    <div className="col-span-2 text-rose-600 font-bold">
                      Missing: {debagResult.missing_parcels.join(', ')}
                    </div>
                  )}
                  {debagResult.excess_parcels.length > 0 && (
                    <div className="col-span-2 text-amber-600 font-bold">
                      Excess/Misrouted: {debagResult.excess_parcels.join(', ')}
                    </div>
                  )}
                </div>
              </div>
            )}

            <div className="flex justify-end gap-3 pt-2">
              <button
                type="button"
                onClick={() => setSelectedBagForDebag(null)}
                className="px-4 py-2 text-sm text-slate-600 dark:text-slate-400"
              >
                Close
              </button>
              <button
                type="button"
                onClick={handleExecuteDebagReconciliation}
                disabled={isDebagging || scannedParcels.length === 0}
                className="px-5 py-2 text-sm font-bold text-white bg-emerald-600 hover:bg-emerald-700 disabled:opacity-50 rounded-xl shadow-sm"
              >
                {isDebagging ? 'Reconciling...' : 'Confirm & Complete Debag'}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
