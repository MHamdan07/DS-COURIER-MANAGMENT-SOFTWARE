import React, { useState, useEffect, useRef } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  Package,
  Printer,
  PlusCircle,
  ArrowRight,
  Calculator,
  Building2,
  MapPin,
  User,
  Phone,
  DollarSign,
  CheckCircle2,
} from 'lucide-react';
import { courierApi, type ParcelDetail } from '@/lib/courierApi';
import { masterdataApi } from '@/lib/masterdataApi';
import { useBranches } from '@/lib/useBranches';
import { Button } from '@/components/ui/Button';
import { Card } from '@/components/ui/Card';
import { useToast } from '@/components/ui/Toast';

export default function ParcelBookingPage() {
  const navigate = useNavigate();
  const addToast = useToast();
  const { branches } = useBranches();

  // Reference data
  const [customers, setCustomers] = useState<Array<{ id: string; name: string }>>([]);
  const [cities, setCities] = useState<Array<{ id: string; name: string; province?: string }>>([]);
  const [, setLoadingRef] = useState(true);

  // Form State
  const [originBranch, setOriginBranch] = useState('');
  const [destinationCity, setDestinationCity] = useState('');
  const [shipper, setShipper] = useState('');
  const [merchantRef, setMerchantRef] = useState('');
  const [consigneeName, setConsigneeName] = useState('');
  const [consigneePhone, setConsigneePhone] = useState('');
  const [consigneeAddress, setConsigneeAddress] = useState('');
  const [destinationZone, setDestinationZone] = useState('');
  const [parcelType] = useState('general');
  const [pieces] = useState(1);
  const [actualWeightKg, setActualWeightKg] = useState(0.5);
  const [lengthCm, setLengthCm] = useState(15);
  const [widthCm, setWidthCm] = useState(15);
  const [heightCm, setHeightCm] = useState(10);
  const [codAmount, setCodAmount] = useState<number | ''>(0);
  const [specialInstructions, setSpecialInstructions] = useState('');

  // Rate Quote State
  const [volumetricWeightKg, setVolumetricWeightKg] = useState(0.45);
  const [chargeableWeightKg, setChargeableWeightKg] = useState(0.5);
  const [estimatedDeliveryFee, setEstimatedDeliveryFee] = useState(150);
  const [estimatedCodFee, setEstimatedCodFee] = useState(0);
  const [submitting, setSubmitting] = useState(false);

  // Booking Result Modal / State
  const [bookedParcel, setBookedParcel] = useState<ParcelDetail | null>(null);

  // Field refs for Enter key navigation
  const inputRefs = {
    shipper: useRef<HTMLSelectElement>(null),
    destinationCity: useRef<HTMLSelectElement>(null),
    merchantRef: useRef<HTMLInputElement>(null),
    consigneeName: useRef<HTMLInputElement>(null),
    consigneePhone: useRef<HTMLInputElement>(null),
    consigneeAddress: useRef<HTMLTextAreaElement>(null),
    destinationZone: useRef<HTMLInputElement>(null),
    actualWeightKg: useRef<HTMLInputElement>(null),
    lengthCm: useRef<HTMLInputElement>(null),
    widthCm: useRef<HTMLInputElement>(null),
    heightCm: useRef<HTMLInputElement>(null),
    codAmount: useRef<HTMLInputElement>(null),
    specialInstructions: useRef<HTMLInputElement>(null),
  };

  // Load Customers and Cities
  useEffect(() => {
    let active = true;
    async function loadRefs() {
      try {
        const [custRes, citiesRes] = await Promise.all([
          masterdataApi.customers.list({ page_size: 100 }),
          masterdataApi.cities.list(),
        ]);
        if (!active) return;
        const custList = Array.isArray(custRes) ? custRes : custRes?.results || [];
        const cityList = Array.isArray(citiesRes) ? citiesRes : (citiesRes as any)?.results || [];
        setCustomers(custList);
        setCities(cityList);
        if (cityList.length > 0 && !destinationCity) {
          setDestinationCity(cityList[0].id);
        }
        if (custList.length > 0 && !shipper) {
          setShipper(custList[0].id);
        }
      } catch (err) {
        console.error('Error loading master data for booking', err);
      } finally {
        if (active) setLoadingRef(false);
      }
    }
    loadRefs();
    return () => {
      active = false;
    };
  }, []);

  // Pre-select default branch
  useEffect(() => {
    if (branches.length > 0 && !originBranch) {
      setOriginBranch(branches[0].id);
    }
  }, [branches, originBranch]);

  // Live Dimensional Weight Calculation
  useEffect(() => {
    const l = Number(lengthCm) || 0;
    const w = Number(widthCm) || 0;
    const h = Number(heightCm) || 0;
    const vol = Number(((l * w * h) / 5000).toFixed(3));
    setVolumetricWeightKg(vol);
    const act = Number(actualWeightKg) || 0;
    const chg = Math.max(act, vol);
    setChargeableWeightKg(chg);

    // Calculate estimated fees
    const cod = Number(codAmount) || 0;
    let fee = 150;
    if (chg > 0.5) {
      const extra = Math.ceil(chg - 0.5);
      fee += extra * 80;
    }
    setEstimatedDeliveryFee(fee);

    let cFee = 0;
    if (cod > 0) {
      cFee = Math.max(50, Math.round((cod * 2) / 100));
    }
    setEstimatedCodFee(cFee);
  }, [lengthCm, widthCm, heightCm, actualWeightKg, codAmount]);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!originBranch) {
      addToast({ type: 'error', title: 'Please select an Origin Branch' });
      return;
    }
    if (!destinationCity) {
      addToast({ type: 'error', title: 'Please select a Destination City' });
      return;
    }
    if (!shipper) {
      addToast({ type: 'error', title: 'Please select a Shipper / Merchant' });
      return;
    }
    if (!consigneeName.trim() || !consigneePhone.trim() || !consigneeAddress.trim()) {
      addToast({ type: 'error', title: 'Consignee Name, Phone and Address are required.' });
      return;
    }

    setSubmitting(true);
    try {
      const res = await courierApi.bookParcel({
        origin_branch: originBranch,
        destination_city: destinationCity,
        shipper,
        merchant_reference_no: merchantRef || undefined,
        consignee_name: consigneeName.trim(),
        consignee_phone: consigneePhone.trim(),
        consignee_address: consigneeAddress.trim(),
        destination_zone: destinationZone || undefined,
        parcel_type: parcelType,
        pieces: Number(pieces) || 1,
        actual_weight_kg: Number(actualWeightKg) || 0.5,
        length_cm: Number(lengthCm) || 15,
        width_cm: Number(widthCm) || 15,
        height_cm: Number(heightCm) || 10,
        cod_amount: Number(codAmount) || 0,
        special_instructions: specialInstructions || undefined,
      });

      addToast({ type: 'success', title: `Parcel booked successfully: ${res.tracking_number}` });
      setBookedParcel(res);
    } catch (err: any) {
      const msg = err?.message || 'Failed to book parcel. Check details and retry.';
      addToast({ type: 'error', title: msg });
    } finally {
      setSubmitting(false);
    }
  };

  const handleBookAnother = () => {
    setBookedParcel(null);
    setConsigneeName('');
    setConsigneePhone('');
    setConsigneeAddress('');
    setDestinationZone('');
    setMerchantRef('');
    setCodAmount(0);
    setSpecialInstructions('');
    // Focus back to consignee name
    setTimeout(() => {
      inputRefs.consigneeName.current?.focus();
    }, 100);
  };

  return (
    <div className="max-w-6xl mx-auto space-y-6 pb-12">
      {/* Top Header */}
      <div className="flex flex-col sm:flex-row justify-between items-start sm:items-center gap-4 bg-white p-6 rounded-xl border border-gray-200 shadow-sm">
        <div>
          <div className="flex items-center gap-2">
            <span className="p-2 bg-indigo-50 text-indigo-600 rounded-lg">
              <Package className="w-6 h-6" />
            </span>
            <div>
              <h1 className="text-2xl font-bold text-gray-900">Express Parcel Booking</h1>
              <p className="text-sm text-gray-500">Fast counter parcel creation with automatic volumetric pricing & 4x6 label generation</p>
            </div>
          </div>
        </div>
        <div className="flex items-center gap-2">
          <Button variant="outline" onClick={() => navigate('/app/courier/parcels')}>
            View All Parcels
          </Button>
        </div>
      </div>

      {/* Success Booking Modal / Banner */}
      {bookedParcel && (
        <Card className="border-2 border-emerald-500 bg-emerald-50/60 p-6 rounded-xl shadow-md animate-in fade-in">
          <div className="flex flex-col md:flex-row items-start md:items-center justify-between gap-4">
            <div className="space-y-1">
              <div className="flex items-center gap-2">
                <CheckCircle2 className="w-6 h-6 text-emerald-600" />
                <span className="text-xl font-bold text-emerald-900">Consignment Booked Successfully!</span>
              </div>
              <div className="text-sm text-emerald-800">
                Tracking Number (CN): <span className="font-mono font-bold text-base bg-white px-2 py-0.5 rounded border border-emerald-300">{bookedParcel.tracking_number}</span>
                {Number(bookedParcel.cod_amount) > 0 && (
                  <span className="ml-3 font-semibold text-gray-900">
                    COD to Collect: PKR {Number(bookedParcel.cod_amount).toLocaleString()}
                  </span>
                )}
              </div>
            </div>
            <div className="flex items-center gap-3">
              <a
                href={courierApi.getLabelDownloadUrl(bookedParcel.id)}
                target="_blank"
                rel="noreferrer"
                className="inline-flex items-center gap-2 px-4 py-2 bg-emerald-600 hover:bg-emerald-700 text-white font-medium rounded-lg shadow-sm transition"
              >
                <Printer className="w-4 h-4" />
                Print 4x6" Thermal Label
              </a>
              <Button variant="outline" onClick={handleBookAnother}>
                <PlusCircle className="w-4 h-4 mr-1" />
                Book Another
              </Button>
            </div>
          </div>
        </Card>
      )}

      {/* Booking Form Grid */}
      <form onSubmit={handleSubmit} className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* Left Column: Consignor & Consignee Details */}
        <div className="lg:col-span-2 space-y-6">
          {/* Card 1: Origin & Shipper */}
          <Card className="p-6 space-y-4">
            <h2 className="text-lg font-semibold text-gray-900 flex items-center gap-2 border-b pb-2">
              <Building2 className="w-5 h-5 text-indigo-600" />
              1. Shipper & Origin Route
            </h2>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
              <div>
                <label className="block text-xs font-semibold uppercase tracking-wider text-gray-600 mb-1">
                  Origin Branch *
                </label>
                <select
                  className="w-full h-10 px-3 border border-gray-300 rounded-lg text-sm bg-white focus:ring-2 focus:ring-indigo-500 focus:outline-none"
                  value={originBranch}
                  onChange={(e) => setOriginBranch(e.target.value)}
                  required
                >
                  {branches.map((b) => (
                    <option key={b.id} value={b.id}>
                      {b.name} ({b.code})
                    </option>
                  ))}
                </select>
              </div>

              <div>
                <label className="block text-xs font-semibold uppercase tracking-wider text-gray-600 mb-1">
                  Shipper / Merchant Account *
                </label>
                <select
                  ref={inputRefs.shipper}
                  className="w-full h-10 px-3 border border-gray-300 rounded-lg text-sm bg-white focus:ring-2 focus:ring-indigo-500 focus:outline-none"
                  value={shipper}
                  onChange={(e) => setShipper(e.target.value)}
                  required
                >
                  <option value="">-- Select Merchant / Shipper --</option>
                  {customers.map((c) => (
                    <option key={c.id} value={c.id}>
                      {c.name}
                    </option>
                  ))}
                </select>
              </div>

              <div className="sm:col-span-2">
                <label className="block text-xs font-semibold uppercase tracking-wider text-gray-600 mb-1">
                  Merchant Order / Invoice Reference # (Optional)
                </label>
                <input
                  ref={inputRefs.merchantRef}
                  type="text"
                  placeholder="e.g. ORD-9842 or Shopify #1042"
                  className="w-full h-10 px-3 border border-gray-300 rounded-lg text-sm focus:ring-2 focus:ring-indigo-500 focus:outline-none"
                  value={merchantRef}
                  onChange={(e) => setMerchantRef(e.target.value)}
                />
              </div>
            </div>
          </Card>

          {/* Card 2: Consignee Destination */}
          <Card className="p-6 space-y-4">
            <h2 className="text-lg font-semibold text-gray-900 flex items-center gap-2 border-b pb-2">
              <MapPin className="w-5 h-5 text-indigo-600" />
              2. Consignee Delivery Destination
            </h2>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
              <div>
                <label className="block text-xs font-semibold uppercase tracking-wider text-gray-600 mb-1">
                  Destination City *
                </label>
                <select
                  ref={inputRefs.destinationCity}
                  className="w-full h-10 px-3 border border-gray-300 rounded-lg text-sm bg-white font-medium focus:ring-2 focus:ring-indigo-500 focus:outline-none"
                  value={destinationCity}
                  onChange={(e) => setDestinationCity(e.target.value)}
                  required
                >
                  <option value="">-- Select Destination City --</option>
                  {cities.map((city) => (
                    <option key={city.id} value={city.id}>
                      {city.name} {city.province ? `(${city.province})` : ''}
                    </option>
                  ))}
                </select>
              </div>

              <div>
                <label className="block text-xs font-semibold uppercase tracking-wider text-gray-600 mb-1">
                  Delivery Zone / Sector (Optional)
                </label>
                <input
                  ref={inputRefs.destinationZone}
                  type="text"
                  placeholder="e.g. DHA Phase 5, Gulberg, Saddar"
                  className="w-full h-10 px-3 border border-gray-300 rounded-lg text-sm focus:ring-2 focus:ring-indigo-500 focus:outline-none"
                  value={destinationZone}
                  onChange={(e) => setDestinationZone(e.target.value)}
                />
              </div>

              <div>
                <label className="block text-xs font-semibold uppercase tracking-wider text-gray-600 mb-1">
                  Consignee Full Name *
                </label>
                <div className="relative">
                  <User className="w-4 h-4 text-gray-400 absolute left-3 top-3" />
                  <input
                    ref={inputRefs.consigneeName}
                    type="text"
                    required
                    placeholder="Recipient's Name"
                    className="w-full h-10 pl-9 pr-3 border border-gray-300 rounded-lg text-sm focus:ring-2 focus:ring-indigo-500 focus:outline-none"
                    value={consigneeName}
                    onChange={(e) => setConsigneeName(e.target.value)}
                  />
                </div>
              </div>

              <div>
                <label className="block text-xs font-semibold uppercase tracking-wider text-gray-600 mb-1">
                  Consignee Mobile Phone *
                </label>
                <div className="relative">
                  <Phone className="w-4 h-4 text-gray-400 absolute left-3 top-3" />
                  <input
                    ref={inputRefs.consigneePhone}
                    type="tel"
                    required
                    placeholder="03001234567"
                    className="w-full h-10 pl-9 pr-3 border border-gray-300 rounded-lg text-sm font-mono focus:ring-2 focus:ring-indigo-500 focus:outline-none"
                    value={consigneePhone}
                    onChange={(e) => setConsigneePhone(e.target.value)}
                  />
                </div>
              </div>

              <div className="sm:col-span-2">
                <label className="block text-xs font-semibold uppercase tracking-wider text-gray-600 mb-1">
                  Full Doorstep Delivery Address *
                </label>
                <textarea
                  ref={inputRefs.consigneeAddress}
                  required
                  rows={3}
                  placeholder="House #, Street, Block, Area, Landmark..."
                  className="w-full p-3 border border-gray-300 rounded-lg text-sm focus:ring-2 focus:ring-indigo-500 focus:outline-none"
                  value={consigneeAddress}
                  onChange={(e) => setConsigneeAddress(e.target.value)}
                />
              </div>
            </div>
          </Card>
        </div>

        {/* Right Column: Physical Metrics & Financial COD Box */}
        <div className="space-y-6">
          {/* Card 3: Weight & Volumetric Dimensions */}
          <Card className="p-6 space-y-4">
            <h2 className="text-lg font-semibold text-gray-900 flex items-center gap-2 border-b pb-2">
              <Calculator className="w-5 h-5 text-indigo-600" />
              3. Weight & Volumetric Metrics
            </h2>

            <div className="space-y-3">
              <div>
                <label className="block text-xs font-semibold uppercase tracking-wider text-gray-600 mb-1">
                  Actual Dead Weight (kg) *
                </label>
                <input
                  ref={inputRefs.actualWeightKg}
                  type="number"
                  step="0.05"
                  min="0.05"
                  className="w-full h-10 px-3 border border-gray-300 rounded-lg text-sm font-semibold focus:ring-2 focus:ring-indigo-500 focus:outline-none"
                  value={actualWeightKg}
                  onChange={(e) => setActualWeightKg(parseFloat(e.target.value) || 0)}
                  required
                />
              </div>

              <div>
                <label className="block text-xs font-semibold uppercase tracking-wider text-gray-600 mb-1">
                  Dimensions (L × W × H in cm)
                </label>
                <div className="grid grid-cols-3 gap-2">
                  <input
                    ref={inputRefs.lengthCm}
                    type="number"
                    placeholder="L"
                    className="h-9 px-2 text-center border border-gray-300 rounded text-sm focus:ring-2 focus:ring-indigo-500"
                    value={lengthCm}
                    onChange={(e) => setLengthCm(parseFloat(e.target.value) || 0)}
                  />
                  <input
                    ref={inputRefs.widthCm}
                    type="number"
                    placeholder="W"
                    className="h-9 px-2 text-center border border-gray-300 rounded text-sm focus:ring-2 focus:ring-indigo-500"
                    value={widthCm}
                    onChange={(e) => setWidthCm(parseFloat(e.target.value) || 0)}
                  />
                  <input
                    ref={inputRefs.heightCm}
                    type="number"
                    placeholder="H"
                    className="h-9 px-2 text-center border border-gray-300 rounded text-sm focus:ring-2 focus:ring-indigo-500"
                    value={heightCm}
                    onChange={(e) => setHeightCm(parseFloat(e.target.value) || 0)}
                  />
                </div>
                <p className="text-[11px] text-gray-400 mt-1">Formula: (L × W × H) / 5000</p>
              </div>

              {/* Weight Summary Pill */}
              <div className="p-3 bg-gray-50 rounded-lg border border-gray-200 text-xs space-y-1">
                <div className="flex justify-between text-gray-600">
                  <span>Volumetric Wt:</span>
                  <span className="font-mono">{volumetricWeightKg} kg</span>
                </div>
                <div className="flex justify-between text-gray-900 font-bold border-t pt-1">
                  <span>Chargeable Wt:</span>
                  <span className="font-mono text-indigo-600 text-sm">{chargeableWeightKg} kg</span>
                </div>
              </div>
            </div>
          </Card>

          {/* Card 4: Cash On Delivery & Tariff Calculation */}
          <Card className="p-6 space-y-4 border-2 border-indigo-100">
            <h2 className="text-lg font-semibold text-gray-900 flex items-center gap-2 border-b pb-2">
              <DollarSign className="w-5 h-5 text-indigo-600" />
              4. Cash On Delivery & Charges
            </h2>

            <div className="space-y-4">
              <div>
                <label className="block text-xs font-bold uppercase tracking-wider text-emerald-800 mb-1">
                  Cash to Collect (COD PKR)
                </label>
                <div className="relative">
                  <span className="absolute left-3 top-2.5 font-bold text-gray-400 text-sm">PKR</span>
                  <input
                    ref={inputRefs.codAmount}
                    type="number"
                    step="1"
                    min="0"
                    placeholder="0 (leave 0 if Prepaid)"
                    className="w-full h-11 pl-12 pr-3 border-2 border-emerald-400 rounded-lg text-lg font-mono font-bold text-emerald-950 focus:ring-2 focus:ring-emerald-500 focus:outline-none"
                    value={codAmount}
                    onChange={(e) => setCodAmount(e.target.value === '' ? '' : parseFloat(e.target.value) || 0)}
                  />
                </div>
                <p className="text-[11px] text-gray-500 mt-1">Enter 0 if customer already paid online</p>
              </div>

              {/* Live Fee Breakdown */}
              <div className="p-4 bg-indigo-50/70 rounded-xl border border-indigo-100 space-y-2 text-sm">
                <div className="flex justify-between text-gray-700">
                  <span>Delivery Freight Fee:</span>
                  <span className="font-mono font-semibold">PKR {estimatedDeliveryFee.toFixed(2)}</span>
                </div>
                <div className="flex justify-between text-gray-700">
                  <span>COD Handling Fee:</span>
                  <span className="font-mono font-semibold">PKR {estimatedCodFee.toFixed(2)}</span>
                </div>
                <div className="flex justify-between text-indigo-950 font-bold text-base border-t border-indigo-200 pt-2">
                  <span>Total Charges:</span>
                  <span className="font-mono text-indigo-700">PKR {(estimatedDeliveryFee + estimatedCodFee).toFixed(2)}</span>
                </div>
              </div>

              <div>
                <label className="block text-xs font-semibold uppercase tracking-wider text-gray-600 mb-1">
                  Special Delivery Instructions (Optional)
                </label>
                <input
                  ref={inputRefs.specialInstructions}
                  type="text"
                  placeholder="e.g. Call before delivery, Allow open parcel"
                  className="w-full h-9 px-3 border border-gray-300 rounded text-xs focus:ring-2 focus:ring-indigo-500"
                  value={specialInstructions}
                  onChange={(e) => setSpecialInstructions(e.target.value)}
                />
              </div>

              {/* Submit Button */}
              <Button
                type="submit"
                disabled={submitting}
                className="w-full h-12 bg-indigo-600 hover:bg-indigo-700 text-white font-bold text-base shadow-md rounded-xl transition flex items-center justify-center gap-2"
              >
                {submitting ? 'Generating Consignment...' : 'Book Consignment (CN)'}
                <ArrowRight className="w-5 h-5" />
              </Button>
            </div>
          </Card>
        </div>
      </form>
    </div>
  );
}
