import React, { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  UploadCloud,
  FileSpreadsheet,
  Download,
  AlertCircle,
  CheckCircle2,
  ArrowRight,
  Building2,
} from 'lucide-react';
import { merchantApi, type BulkUploadResult } from '@/lib/merchantApi';
import { useBranches } from '@/lib/useBranches';
import { Button } from '@/components/ui/Button';
import { Card } from '@/components/ui/Card';
import { useToast } from '@/components/ui/Toast';

export default function BulkUploadPage() {
  const navigate = useNavigate();
  const addToast = useToast();
  const { branches } = useBranches();

  const [originBranch, setOriginBranch] = useState('');
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [uploading, setUploading] = useState(false);
  const [result, setResult] = useState<BulkUploadResult | null>(null);
  const [isDragging, setIsDragging] = useState(false);

  React.useEffect(() => {
    if (branches.length > 0 && !originBranch) {
      setOriginBranch(branches[0].id);
    }
  }, [branches, originBranch]);

  const downloadSampleCsv = () => {
    const csvContent =
      'order_ref,consignee_name,phone,address,destination_city,weight_kg,cod_amount,instructions\n' +
      'ORD-101,Muhammad Ali,03001234567,"House 12, Street 4, Sector F-8/2",Islamabad,0.8,4500,"Call before delivery"\n' +
      'ORD-102,Fatima Zahra,03219876543,"Apartment 4B, Clifton Block 5",Karachi,1.2,3200,"Ring bell twice"\n' +
      'ORD-103,Hamza Tariq,03335554433,"Plot 45, Commercial Area, Gulberg III",Lahore,0.5,1850,"Deliver to reception"\n';

    const blob = new Blob([csvContent], { type: 'text/csv;charset=utf-8;' });
    const url = URL.createObjectURL(blob);
    const link = document.createElement('a');
    link.href = url;
    link.setAttribute('download', 'momentum_courier_bulk_sample.csv');
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);
  };

  const handleFileChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    if (e.target.files && e.target.files[0]) {
      setSelectedFile(e.target.files[0]);
      setResult(null);
    }
  };

  const handleDrop = (e: React.DragEvent) => {
    e.preventDefault();
    setIsDragging(false);
    if (e.dataTransfer.files && e.dataTransfer.files[0]) {
      const file = e.dataTransfer.files[0];
      if (file.name.endsWith('.csv') || file.name.endsWith('.xlsx') || file.name.endsWith('.xls')) {
        setSelectedFile(file);
        setResult(null);
      } else {
        addToast({ type: 'error', title: 'Please drop a valid .csv or .xlsx file' });
      }
    }
  };

  const handleUpload = async () => {
    if (!selectedFile) {
      addToast({ type: 'error', title: 'Please select a file to upload.' });
      return;
    }

    setUploading(true);
    setResult(null);
    try {
      const res = await merchantApi.bulkUpload(selectedFile, originBranch || undefined);
      setResult(res);
      if (res.success) {
        addToast({
          type: 'success',
          title: `Successfully booked ${res.created_count} parcels! Total COD: PKR ${res.total_cod_amount.toLocaleString()}`,
        });
      } else {
        addToast({
          type: 'error',
          title: `Upload had ${res.errors.length} validation errors. Fix them and retry.`,
        });
      }
    } catch (err: any) {
      const msg = err?.message || 'Error uploading file. Check format and network.';
      addToast({ type: 'error', title: msg });
      setResult({
        success: false,
        created_count: 0,
        total_cod_amount: 0,
        tracking_numbers: [],
        errors: [msg],
      });
    } finally {
      setUploading(false);
    }
  };

  return (
    <div className="max-w-5xl mx-auto space-y-6 pb-12">
      {/* Top Header */}
      <div className="flex flex-col sm:flex-row justify-between items-start sm:items-center gap-4 bg-white p-6 rounded-xl border border-gray-200 shadow-sm">
        <div className="flex items-center gap-3">
          <span className="p-2.5 bg-indigo-50 text-indigo-600 rounded-xl">
            <UploadCloud className="w-6 h-6" />
          </span>
          <div>
            <h1 className="text-2xl font-bold text-gray-900">Bulk Parcel Upload</h1>
            <p className="text-sm text-gray-500">Upload 1,000+ orders in a single CSV or Excel spreadsheet</p>
          </div>
        </div>
        <div className="flex items-center gap-2">
          <Button variant="outline" onClick={downloadSampleCsv} className="flex items-center gap-1.5 text-xs font-semibold">
            <Download className="w-4 h-4" />
            Download Sample CSV
          </Button>
          <Button variant="outline" onClick={() => navigate('/app/merchant/shipments')}>
            My Shipments
          </Button>
        </div>
      </div>

      {/* Main Upload Card */}
      <Card className="p-6 space-y-6">
        {/* Origin Branch Selector */}
        <div className="max-w-md">
          <label className="block text-xs font-semibold uppercase tracking-wider text-gray-600 mb-1">
            Dispatch Origin Branch *
          </label>
          <div className="relative">
            <Building2 className="w-4 h-4 text-gray-400 absolute left-3 top-3" />
            <select
              className="w-full h-10 pl-9 pr-3 border border-gray-300 rounded-lg text-sm bg-white focus:ring-2 focus:ring-indigo-500 focus:outline-none"
              value={originBranch}
              onChange={(e) => setOriginBranch(e.target.value)}
            >
              {branches.map((b) => (
                <option key={b.id} value={b.id}>
                  {b.name} ({b.code})
                </option>
              ))}
            </select>
          </div>
        </div>

        {/* Drag & Drop Zone */}
        <div
          onDragOver={(e) => {
            e.preventDefault();
            setIsDragging(true);
          }}
          onDragLeave={() => setIsDragging(false)}
          onDrop={handleDrop}
          className={`border-2 border-dashed rounded-xl p-8 text-center transition cursor-pointer flex flex-col items-center justify-center gap-3 ${
            isDragging
              ? 'border-indigo-500 bg-indigo-50/50'
              : selectedFile
              ? 'border-emerald-400 bg-emerald-50/30'
              : 'border-gray-300 bg-gray-50 hover:bg-gray-100/50'
          }`}
          onClick={() => document.getElementById('bulk-file-input')?.click()}
        >
          <input
            id="bulk-file-input"
            type="file"
            accept=".csv, .xlsx, .xls"
            className="hidden"
            onChange={handleFileChange}
          />

          <div className="p-4 bg-white rounded-full shadow-sm border border-gray-200 text-indigo-600">
            {selectedFile ? (
              <FileSpreadsheet className="w-8 h-8 text-emerald-600" />
            ) : (
              <UploadCloud className="w-8 h-8 text-indigo-600" />
            )}
          </div>

          <div>
            {selectedFile ? (
              <div>
                <p className="text-base font-bold text-gray-900">{selectedFile.name}</p>
                <p className="text-xs text-gray-500">{(selectedFile.size / 1024).toFixed(1)} KB — Click to change file</p>
              </div>
            ) : (
              <div>
                <p className="text-sm font-semibold text-gray-800">
                  Click to select file or drag & drop here
                </p>
                <p className="text-xs text-gray-400 mt-0.5">Supports CSV, XLSX, XLS up to 10 MB</p>
              </div>
            )}
          </div>
        </div>

        {/* Process Button */}
        <div className="flex justify-end gap-3 border-t pt-4">
          {selectedFile && (
            <Button
              variant="outline"
              onClick={() => {
                setSelectedFile(null);
                setResult(null);
              }}
              disabled={uploading}
            >
              Clear
            </Button>
          )}
          <Button
            onClick={handleUpload}
            disabled={!selectedFile || uploading}
            className="bg-indigo-600 hover:bg-indigo-700 text-white font-semibold px-6 h-11 flex items-center gap-2 shadow-sm"
          >
            {uploading ? 'Validating & Booking Orders...' : 'Process Bulk Booking'}
            <ArrowRight className="w-4 h-4" />
          </Button>
        </div>
      </Card>

      {/* Success Results Banner & Tracking Numbers */}
      {result && result.success && (
        <Card className="border-2 border-emerald-500 bg-emerald-50/40 p-6 rounded-xl shadow-md space-y-4 animate-in fade-in">
          <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4 border-b border-emerald-200 pb-4">
            <div className="space-y-1">
              <div className="flex items-center gap-2">
                <CheckCircle2 className="w-6 h-6 text-emerald-600" />
                <h3 className="text-lg font-bold text-emerald-950">Bulk Booking Completed!</h3>
              </div>
              <p className="text-sm text-emerald-800">
                Created <strong>{result.created_count}</strong> consignments with total COD of{' '}
                <strong>PKR {result.total_cod_amount.toLocaleString()}</strong>.
              </p>
            </div>
            <div className="flex items-center gap-2">
              <Button onClick={() => navigate('/app/merchant/shipments')} className="bg-emerald-600 hover:bg-emerald-700 text-white">
                View in Shipments
              </Button>
            </div>
          </div>

          <div>
            <h4 className="text-xs font-bold uppercase tracking-wider text-emerald-900 mb-2">
              Generated Consignment Notes ({result.tracking_numbers.length})
            </h4>
            <div className="flex flex-wrap gap-1.5 max-h-48 overflow-y-auto p-3 bg-white rounded-lg border border-emerald-200">
              {result.tracking_numbers.map((cn) => (
                <span key={cn} className="font-mono text-xs font-semibold px-2 py-1 bg-gray-50 border rounded text-gray-800">
                  {cn}
                </span>
              ))}
            </div>
          </div>
        </Card>
      )}

      {/* Validation Errors List */}
      {result && !result.success && result.errors.length > 0 && (
        <Card className="border-2 border-red-400 bg-red-50/50 p-6 rounded-xl shadow-md space-y-4 animate-in fade-in">
          <div className="flex items-center gap-2 text-red-700 font-bold text-base border-b border-red-200 pb-3">
            <AlertCircle className="w-5 h-5" />
            Upload Failed with {result.errors.length} Validation Errors
          </div>
          <p className="text-xs text-red-600">
            No database rows were written. Please correct the rows highlighted below in your file and upload again.
          </p>

          <div className="max-h-60 overflow-y-auto space-y-1.5 p-3 bg-white rounded-lg border border-red-200 text-xs text-red-800 font-mono">
            {result.errors.map((err, i) => (
              <div key={i} className="flex items-start gap-2">
                <span className="text-red-500 font-bold">•</span>
                <span>{err}</span>
              </div>
            ))}
          </div>
        </Card>
      )}
    </div>
  );
}
