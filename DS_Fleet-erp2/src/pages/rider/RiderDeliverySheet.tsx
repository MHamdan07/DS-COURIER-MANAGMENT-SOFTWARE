import React, { useState, useEffect, useCallback } from 'react';
import {
  Bike,
  CheckCircle2,
  XCircle,
  Phone,
  MapPin,
  Camera,
  Navigation,
  Search,
  Banknote,
  Package,
  Loader2,
  AlertTriangle,
} from 'lucide-react';
import {
  lastmileApi,
  type DeliveryRunsheet,
  type RunsheetItemDetail,
  type NDRReasonCode,
} from '@/lib/lastmileApi';
import { SignaturePad } from './SignaturePad';
import { useToast } from '@/components/ui/Toast';

const NDR_OPTIONS: { value: NDRReasonCode; label: string }[] = [
  { value: 'customer_unavailable', label: 'Customer Unavailable' },
  { value: 'refused', label: 'Refused by Consignee' },
  { value: 'incorrect_address', label: 'Incorrect / Incomplete Address' },
  { value: 'phone_off', label: 'Phone Off / Not Responding' },
  { value: 'premise_closed', label: 'Office / Shop Closed' },
  { value: 'rescheduled', label: 'Customer Requested Reschedule' },
];

export const RiderDeliverySheet: React.FC = () => {
  const addToast = useToast();
  const [runsheets, setRunsheets] = useState<DeliveryRunsheet[]>([]);
  const [selectedRunsheet, setSelectedRunsheet] = useState<DeliveryRunsheet | null>(null);
  const [loading, setLoading] = useState(true);
  const [searchTerm, setSearchTerm] = useState('');

  // Delivery Modal state
  const [deliverItem, setDeliverItem] = useState<RunsheetItemDetail | null>(null);
  const [cashCollected, setCashCollected] = useState<string>('0');
  const [receiverName, setReceiverName] = useState<string>('');
  const [signatureBase64, setSignatureBase64] = useState<string>('');
  const [deliveryPhoto, setDeliveryPhoto] = useState<File | null>(null);
  const [gpsCoords, setGpsCoords] = useState<{ lat: number | null; lng: number | null }>({
    lat: null,
    lng: null,
  });
  const [submitting, setSubmitting] = useState(false);

  // NDR Modal state
  const [ndrItem, setNdrItem] = useState<RunsheetItemDetail | null>(null);
  const [ndrReason, setNdrReason] = useState<NDRReasonCode>('customer_unavailable');
  const [ndrNotes, setNdrNotes] = useState<string>('');

  const loadSheets = useCallback(async () => {
    try {
      setLoading(true);
      const data = await lastmileApi.fetchMyActiveRunsheets();
      setRunsheets(data);
      if (data.length > 0) {
        setSelectedRunsheet(data[0]);
      } else {
        setSelectedRunsheet(null);
      }
    } catch (err) {
      console.error('Failed to load rider runsheet:', err);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadSheets();
  }, [loadSheets]);

  const captureGPS = () => {
    if (!('geolocation' in navigator)) return;
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        setGpsCoords({ lat: pos.coords.latitude, lng: pos.coords.longitude });
      },
      () => {
        // Silently allow fallback if user denies GPS in desktop browser
      },
      { enableHighAccuracy: true, timeout: 6000 }
    );
  };

  const openDeliverModal = (item: RunsheetItemDetail) => {
    setDeliverItem(item);
    setCashCollected(String(item.cod_amount || '0'));
    setReceiverName(item.consignee_name);
    setSignatureBase64('');
    setDeliveryPhoto(null);
    captureGPS();
  };

  const openNdrModal = (item: RunsheetItemDetail) => {
    setNdrItem(item);
    setNdrReason('customer_unavailable');
    setNdrNotes('');
    captureGPS();
  };

  const handleConfirmDelivery = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!deliverItem) return;
    if (!signatureBase64) {
      addToast({ type: 'error', title: 'Please capture receiver digital signature before confirming.' });
      return;
    }

    try {
      setSubmitting(true);
      await lastmileApi.markDelivered(deliverItem.id, {
        cash_collected: Number(cashCollected || 0),
        receiver_name: receiverName.trim() || deliverItem.consignee_name,
        receiver_signature: signatureBase64,
        delivery_photo: deliveryPhoto,
        latitude: gpsCoords.lat,
        longitude: gpsCoords.lng,
      });
      addToast({ type: 'success', title: `CN ${deliverItem.tracking_number} marked DELIVERED!` });
      setDeliverItem(null);
      await loadSheets();
    } catch (err: unknown) {
      addToast({ type: 'error', title: err instanceof Error ? err.message : 'Failed to mark delivered.' });
    } finally {
      setSubmitting(false);
    }
  };

  const handleConfirmNDR = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!ndrItem) return;
    try {
      setSubmitting(true);
      const res = await lastmileApi.markNDR(ndrItem.id, {
        ndr_reason: ndrReason,
        ndr_notes: ndrNotes,
        latitude: gpsCoords.lat,
        longitude: gpsCoords.lng,
      });
      addToast({
        type: 'success',
        title: res.rto_triggered
          ? `CN ${ndrItem.tracking_number} flagged for RTO (Return to Origin).`
          : `NDR recorded for ${ndrItem.tracking_number}.`,
      });
      setNdrItem(null);
      await loadSheets();
    } catch (err: unknown) {
      addToast({ type: 'error', title: err instanceof Error ? err.message : 'Failed to submit NDR.' });
    } finally {
      setSubmitting(false);
    }
  };

  const items = (selectedRunsheet?.items || []).filter((item) => {
    const q = searchTerm.trim().toLowerCase();
    if (!q) return true;
    return (
      item.tracking_number.toLowerCase().includes(q) ||
      item.consignee_name.toLowerCase().includes(q) ||
      item.consignee_phone.toLowerCase().includes(q)
    );
  });

  return (
    <div className="max-w-xl mx-auto pb-20 space-y-4">
      {/* Mobile Header Summary */}
      <div className="bg-slate-900 text-white p-5 rounded-2xl shadow-lg space-y-4">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2.5">
            <div className="p-2 bg-emerald-500/20 rounded-xl text-emerald-400">
              <Bike className="w-6 h-6" />
            </div>
            <div>
              <h1 className="text-lg font-bold">Rider Delivery Sheet</h1>
              <p className="text-xs text-slate-400">
                {selectedRunsheet ? `${selectedRunsheet.runsheet_no} • ${selectedRunsheet.branch_name}` : 'No active runsheet'}
              </p>
            </div>
          </div>
          {runsheets.length > 1 && (
            <select
              value={selectedRunsheet?.id || ''}
              onChange={(e) => {
                const found = runsheets.find((r) => r.id === e.target.value);
                if (found) setSelectedRunsheet(found);
              }}
              className="bg-slate-800 text-xs px-2.5 py-1.5 rounded-lg border border-slate-700"
            >
              {runsheets.map((r) => (
                <option key={r.id} value={r.id}>
                  {r.runsheet_no}
                </option>
              ))}
            </select>
          )}
        </div>

        {selectedRunsheet && (
          <div className="grid grid-cols-3 gap-2 text-center">
            <div className="bg-slate-800/80 p-2.5 rounded-xl">
              <div className="text-[11px] text-slate-400 uppercase">Assigned</div>
              <div className="text-lg font-bold">{selectedRunsheet.total_assigned}</div>
            </div>
            <div className="bg-emerald-950/60 border border-emerald-800/50 p-2.5 rounded-xl">
              <div className="text-[11px] text-emerald-300 uppercase">Delivered</div>
              <div className="text-lg font-bold text-emerald-400">{selectedRunsheet.total_delivered}</div>
            </div>
            <div className="bg-amber-950/60 border border-amber-800/50 p-2.5 rounded-xl">
              <div className="text-[11px] text-amber-300 uppercase">Cash Collected</div>
              <div className="text-sm font-bold text-amber-400 mt-0.5">
                PKR {Number(selectedRunsheet.total_collected_cash).toLocaleString()}
              </div>
            </div>
          </div>
        )}
      </div>

      {/* Search Bar */}
      <div className="relative">
        <Search className="w-4 h-4 text-slate-400 absolute left-3.5 top-3.5" />
        <input
          type="text"
          value={searchTerm}
          onChange={(e) => setSearchTerm(e.target.value)}
          placeholder="Search CN, customer name, or phone..."
          className="w-full pl-10 pr-4 py-3 bg-white border border-slate-200 rounded-xl text-sm shadow-sm focus:ring-2 focus:ring-indigo-500 focus:outline-none"
        />
      </div>

      {/* Parcel Cards (Touch-First) */}
      {loading ? (
        <div className="py-12 text-center text-slate-400 flex flex-col items-center gap-2">
          <Loader2 className="w-6 h-6 animate-spin text-indigo-600" />
          <span className="text-sm">Loading delivery sheet...</span>
        </div>
      ) : items.length === 0 ? (
        <div className="bg-white p-8 rounded-2xl border border-slate-200 text-center space-y-2">
          <Package className="w-10 h-10 text-slate-300 mx-auto" />
          <div className="text-sm font-semibold text-slate-700">No parcels pending delivery</div>
          <p className="text-xs text-slate-400">Dispatched runsheets assigned to you will appear here.</p>
        </div>
      ) : (
        <div className="space-y-3">
          {items.map((item) => {
            const isDelivered = item.parcel_status === 'delivered';
            const isFailed = item.parcel_status === 'failed_ndr' || item.parcel_status === 'returned_rto';
            const codVal = Number(item.cod_amount || 0);

            return (
              <div
                key={item.id}
                className={`bg-white rounded-2xl border p-4 shadow-sm space-y-3 ${
                  isDelivered
                    ? 'border-emerald-200 bg-emerald-50/30'
                    : isFailed
                    ? 'border-rose-200 bg-rose-50/30'
                    : 'border-slate-200'
                }`}
              >
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <div className="font-mono text-sm font-bold text-indigo-700">{item.tracking_number}</div>
                    <div className="text-base font-bold text-slate-900 mt-0.5">{item.consignee_name}</div>
                  </div>
                  <div className="text-right">
                    {codVal > 0 ? (
                      <span className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg bg-amber-100 text-amber-900 text-xs font-bold">
                        <Banknote className="w-3.5 h-3.5" />
                        COD PKR {codVal.toLocaleString()}
                      </span>
                    ) : (
                      <span className="inline-block px-2.5 py-1 rounded-lg bg-slate-100 text-slate-600 text-xs font-semibold">
                        PREPAID
                      </span>
                    )}
                  </div>
                </div>

                <div className="text-xs text-slate-600 flex items-start gap-1.5">
                  <MapPin className="w-4 h-4 text-slate-400 flex-shrink-0 mt-0.5" />
                  <span>{item.consignee_address}, {item.destination_city_name}</span>
                </div>

                {/* One-tap Call */}
                <div className="flex items-center justify-between pt-1">
                  <a
                    href={`tel:${item.consignee_phone}`}
                    className="inline-flex items-center gap-1.5 px-3 py-1.5 bg-slate-100 hover:bg-slate-200 text-slate-800 rounded-lg text-xs font-semibold"
                  >
                    <Phone className="w-3.5 h-3.5 text-emerald-600" />
                    Call {item.consignee_phone}
                  </a>
                  <span className="text-[11px] font-semibold uppercase text-slate-500">
                    {item.parcel_status.replace(/_/g, ' ')}
                  </span>
                </div>

                {/* Touch-first Action Buttons */}
                {!isDelivered && (
                  <div className="grid grid-cols-2 gap-2.5 pt-2 border-t border-slate-100">
                    <button
                      type="button"
                      onClick={() => openDeliverModal(item)}
                      className="py-3 px-4 bg-emerald-600 hover:bg-emerald-700 active:scale-[0.99] text-white font-bold text-sm rounded-xl flex items-center justify-center gap-1.5 shadow-sm"
                    >
                      <CheckCircle2 className="w-4 h-4" />
                      DELIVERED
                    </button>
                    <button
                      type="button"
                      onClick={() => openNdrModal(item)}
                      className="py-3 px-4 bg-rose-600 hover:bg-rose-700 active:scale-[0.99] text-white font-bold text-sm rounded-xl flex items-center justify-center gap-1.5 shadow-sm"
                    >
                      <XCircle className="w-4 h-4" />
                      FAILED / NDR
                    </button>
                  </div>
                )}
              </div>
            );
          })}
        </div>
      )}

      {/* DELIVERED Modal (Cash + Signature + Photo + GPS) */}
      {deliverItem && (
        <div className="fixed inset-0 z-50 bg-slate-900/70 backdrop-blur-sm flex items-end sm:items-center justify-center p-0 sm:p-4">
          <form
            onSubmit={handleConfirmDelivery}
            className="bg-white w-full sm:max-w-md rounded-t-3xl sm:rounded-2xl p-5 space-y-4 max-h-[92vh] overflow-y-auto shadow-2xl"
          >
            <div className="flex items-center justify-between border-b pb-3">
              <div>
                <h3 className="text-base font-bold text-slate-900">Confirm Delivery Proof (POD)</h3>
                <p className="text-xs text-slate-500 font-mono">{deliverItem.tracking_number}</p>
              </div>
              <span className="text-[11px] text-emerald-700 bg-emerald-50 px-2 py-1 rounded-md flex items-center gap-1">
                <Navigation className="w-3 h-3" />
                {gpsCoords.lat ? `${gpsCoords.lat.toFixed(4)}, ${gpsCoords.lng?.toFixed(4)}` : 'GPS Ready'}
              </span>
            </div>

            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="block text-xs font-semibold text-slate-600 mb-1">
                  Cash Collected (PKR)
                </label>
                <input
                  type="number"
                  step="0.01"
                  required
                  value={cashCollected}
                  onChange={(e) => setCashCollected(e.target.value)}
                  className="w-full px-3 py-2.5 border border-slate-300 rounded-xl text-sm font-bold text-emerald-700"
                />
              </div>
              <div>
                <label className="block text-xs font-semibold text-slate-600 mb-1">
                  Receiver Name *
                </label>
                <input
                  type="text"
                  required
                  value={receiverName}
                  onChange={(e) => setReceiverName(e.target.value)}
                  className="w-full px-3 py-2.5 border border-slate-300 rounded-xl text-sm"
                />
              </div>
            </div>

            {/* Digital Signature Canvas */}
            <SignaturePad onChange={setSignatureBase64} />

            {/* Camera Photo Capture */}
            <div>
              <label className="block text-xs font-semibold text-slate-600 mb-1">
                Delivery Photo (Optional)
              </label>
              <label className="flex items-center justify-center gap-2 py-2.5 px-4 border border-slate-300 rounded-xl text-xs font-semibold text-slate-700 bg-slate-50 hover:bg-slate-100 cursor-pointer">
                <Camera className="w-4 h-4 text-indigo-600" />
                <span>{deliveryPhoto ? deliveryPhoto.name : 'Capture / Upload Parcel Photo'}</span>
                <input
                  type="file"
                  accept="image/*"
                  capture="environment"
                  onChange={(e) => setDeliveryPhoto(e.target.files?.[0] || null)}
                  className="hidden"
                />
              </label>
            </div>

            <div className="flex gap-2 pt-2">
              <button
                type="button"
                onClick={() => setDeliverItem(null)}
                className="flex-1 py-3 text-sm font-semibold text-slate-600 bg-slate-100 rounded-xl"
              >
                Cancel
              </button>
              <button
                type="submit"
                disabled={submitting}
                className="flex-1 py-3 text-sm font-bold text-white bg-emerald-600 hover:bg-emerald-700 disabled:opacity-50 rounded-xl"
              >
                {submitting ? 'Saving POD...' : 'Confirm Delivery'}
              </button>
            </div>
          </form>
        </div>
      )}

      {/* FAILED ATTEMPT / NDR Modal */}
      {ndrItem && (
        <div className="fixed inset-0 z-50 bg-slate-900/70 backdrop-blur-sm flex items-end sm:items-center justify-center p-0 sm:p-4">
          <form
            onSubmit={handleConfirmNDR}
            className="bg-white w-full sm:max-w-md rounded-t-3xl sm:rounded-2xl p-5 space-y-4 shadow-2xl"
          >
            <div className="flex items-center gap-2 text-rose-700 border-b pb-3">
              <AlertTriangle className="w-5 h-5" />
              <div>
                <h3 className="text-base font-bold">Failed Attempt / NDR</h3>
                <p className="text-xs text-slate-500 font-mono">{ndrItem.tracking_number}</p>
              </div>
            </div>

            <div>
              <label className="block text-xs font-semibold uppercase text-slate-600 mb-1">
                Mandatory NDR Reason *
              </label>
              <select
                required
                value={ndrReason}
                onChange={(e) => setNdrReason(e.target.value as NDRReasonCode)}
                className="w-full px-3 py-3 border border-slate-300 rounded-xl text-sm bg-white"
              >
                {NDR_OPTIONS.map((opt) => (
                  <option key={opt.value} value={opt.value}>
                    {opt.label}
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label className="block text-xs font-semibold uppercase text-slate-600 mb-1">
                Rider Remarks
              </label>
              <textarea
                rows={3}
                value={ndrNotes}
                onChange={(e) => setNdrNotes(e.target.value)}
                placeholder="e.g., Called 3 times, gate was locked..."
                className="w-full px-3 py-2 border border-slate-300 rounded-xl text-sm"
              />
            </div>

            <div className="flex gap-2 pt-2">
              <button
                type="button"
                onClick={() => setNdrItem(null)}
                className="flex-1 py-3 text-sm font-semibold text-slate-600 bg-slate-100 rounded-xl"
              >
                Cancel
              </button>
              <button
                type="submit"
                disabled={submitting}
                className="flex-1 py-3 text-sm font-bold text-white bg-rose-600 hover:bg-rose-700 disabled:opacity-50 rounded-xl"
              >
                {submitting ? 'Submitting...' : 'Submit NDR'}
              </button>
            </div>
          </form>
        </div>
      )}
    </div>
  );
};
