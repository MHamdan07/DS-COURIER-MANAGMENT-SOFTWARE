import React, { useState, useEffect } from 'react';
import {
  UploadCloud,
  FileSpreadsheet,
  Download,
  AlertCircle,
  CheckCircle2,
  Printer,
  X,
  Building2,
  Loader2,
} from 'lucide-react';
import { merchantApi, type BulkUploadResult } from '@/lib/merchantApi';
import { useBranches } from '@/lib/useBranches';
import { useToast } from '@/components/ui/Toast';

interface PreCommitRow {
  rowNum: number;
  order_ref: string;
  consignee_name: string;
  phone: string;
  destination_city: string;
  address: string;
  weight_kg: string;
  cod_amount: string;
  rowErrors: string[];
}

interface BulkUploadModalProps {
  isOpen: boolean;
  onClose: () => void;
  onSuccess?: (result: BulkUploadResult) => void;
}

function sanitizePreviewPhone(phone: string): string {
  const digits = phone.replace(/\D/g, '');
  if (digits.startsWith('92')) return '0' + digits.slice(2);
  if (!digits.startsWith('0') && digits.length === 10) return '0' + digits;
  return digits;
}

function parseCsvPreview(text: string): PreCommitRow[] {
  const lines = text.split(/\r?\n/).filter((l) => l.trim().length > 0);
  if (lines.length < 2) return [];

  const splitCsvLine = (line: string): string[] => {
    const out: string[] = [];
    let current = '';
    let inQuotes = false;
    for (let i = 0; i < line.length; i++) {
      const ch = line[i];
      if (ch === '"') {
        inQuotes = !inQuotes;
      } else if (ch === ',' && !inQuotes) {
        out.push(current.trim());
        current = '';
      } else {
        current += ch;
      }
    }
    out.push(current.trim());
    return out;
  };

  const headers = splitCsvLine(lines[0]).map((h) => h.toLowerCase().replace(/\s+/g, '_'));
  const rows: PreCommitRow[] = [];

  for (let i = 1; i < Math.min(lines.length, 501); i++) {
    const vals = splitCsvLine(lines[i]);
    const map: Record<string, string> = {};
    headers.forEach((h, idx) => {
      map[h] = vals[idx] || '';
    });

    const rowErrors: string[] = [];
    const consignee = map['consignee_name'] || '';
    const phone = sanitizePreviewPhone(map['phone'] || '');
    const city = map['destination_city'] || '';
    const address = map['address'] || '';
    const weightNum = Number(map['weight_kg'] || '0.5');
    const codNum = Number(map['cod_amount'] || '0');

    if (!consignee) rowErrors.push('Missing Consignee Name');
    if (phone.length < 10 || !phone.startsWith('03')) rowErrors.push('Invalid PK Phone (03XXXXXXXXX)');
    if (!city) rowErrors.push('Missing Destination City');
    if (!address) rowErrors.push('Missing Address');
    if (Number.isNaN(weightNum) || weightNum <= 0) rowErrors.push('Invalid Weight');
    if (Number.isNaN(codNum) || codNum < 0) rowErrors.push('Invalid COD Amount');

    rows.push({
      rowNum: i + 1,
      order_ref: map['order_ref'] || '',
      consignee_name: consignee,
      phone: map['phone'] || '',
      destination_city: city,
      address,
      weight_kg: map['weight_kg'] || '0.5',
      cod_amount: map['cod_amount'] || '0',
      rowErrors,
    });
  }
  return rows;
}

export const BulkUploadModal: React.FC<BulkUploadModalProps> = ({ isOpen, onClose, onSuccess }) => {
  const addToast = useToast();
  const { branches } = useBranches();

  const [originBranch, setOriginBranch] = useState('');
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [previewRows, setPreviewRows] = useState<PreCommitRow[]>([]);
  const [isDragging, setIsDragging] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [downloadingPdf, setDownloadingPdf] = useState(false);
  const [result, setResult] = useState<BulkUploadResult | null>(null);

  useEffect(() => {
    if (branches.length > 0 && !originBranch) {
      setOriginBranch(branches[0].id);
    }
  }, [branches, originBranch]);

  if (!isOpen) return null;

  const inspectFile = (file: File) => {
    setSelectedFile(file);
    setResult(null);
    if (file.name.toLowerCase().endsWith('.csv')) {
      const reader = new FileReader();
      reader.onload = (ev) => {
        const text = String(ev.target?.result || '');
        setPreviewRows(parseCsvPreview(text));
      };
      reader.readAsText(file);
    } else {
      setPreviewRows([]);
    }
  };

  const handleDrop = (e: React.DragEvent) => {
    e.preventDefault();
    setIsDragging(false);
    const file = e.dataTransfer.files?.[0];
    if (!file) return;
    if (file.name.endsWith('.csv') || file.name.endsWith('.xlsx') || file.name.endsWith('.xls')) {
      inspectFile(file);
    } else {
      addToast({ type: 'error', title: 'Please drop a valid .csv or .xlsx file.' });
    }
  };

  const handleFileChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (file) inspectFile(file);
  };

  const handleUploadCommit = async () => {
    if (!selectedFile) return;
    setUploading(true);
    setResult(null);
    try {
      const res = await merchantApi.bulkUpload(selectedFile, originBranch || undefined);
      setResult(res);
      if (res.success) {
        addToast({
          type: 'success',
          title: `Booked ${res.created_count} parcels! Total COD: PKR ${res.total_cod_amount.toLocaleString()}`,
        });
        if (onSuccess) onSuccess(res);
      } else {
        addToast({
          type: 'error',
          title: `Upload rejected with ${res.errors.length} validation errors.`,
        });
      }
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : 'Bulk upload failed.';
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

  const handleDownloadAllLabelsPdf = async () => {
    if (!result?.tracking_numbers?.length) return;
    try {
      setDownloadingPdf(true);
      await merchantApi.downloadBulkLabels(result.tracking_numbers);
      addToast({ type: 'success', title: `Downloaded ${result.tracking_numbers.length} thermal labels in 1 PDF.` });
    } catch (err: unknown) {
      addToast({ type: 'error', title: err instanceof Error ? err.message : 'Failed to download PDF.' });
    } finally {
      setDownloadingPdf(false);
    }
  };

  const preCommitErrorCount = previewRows.filter((r) => r.rowErrors.length > 0).length;

  return (
    <div className="fixed inset-0 z-50 bg-slate-900/60 backdrop-blur-sm flex items-center justify-center p-4">
      <div className="bg-white dark:bg-slate-900 rounded-2xl max-w-5xl w-full max-h-[92vh] flex flex-col shadow-2xl border border-slate-200 dark:border-slate-800 overflow-hidden">
        {/* Modal Header */}
        <div className="px-6 py-4 border-b border-slate-200 dark:border-slate-800 flex items-center justify-between">
          <div className="flex items-center gap-3">
            <span className="p-2 bg-indigo-50 text-indigo-600 rounded-xl">
              <UploadCloud className="w-5 h-5" />
            </span>
            <div>
              <h2 className="text-lg font-bold text-slate-900 dark:text-white">
                Bulk Order Upload (CSV / Excel)
              </h2>
              <p className="text-xs text-slate-500">
                Pre-commit validation grid & instant single-PDF thermal label batch printing
              </p>
            </div>
          </div>
          <button
            onClick={onClose}
            className="p-1.5 text-slate-400 hover:text-slate-600 rounded-lg hover:bg-slate-100"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        {/* Modal Body */}
        <div className="p-6 overflow-y-auto space-y-5 flex-1">
          {/* Origin Branch */}
          <div className="max-w-sm">
            <label className="block text-xs font-semibold uppercase tracking-wider text-slate-600 mb-1">
              Dispatch Origin Branch
            </label>
            <div className="relative">
              <Building2 className="w-4 h-4 text-slate-400 absolute left-3 top-2.5" />
              <select
                className="w-full h-9 pl-9 pr-3 border border-slate-300 rounded-lg text-sm bg-white"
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
            className={`border-2 border-dashed rounded-xl p-6 text-center transition-colors ${
              isDragging
                ? 'border-indigo-500 bg-indigo-50/50'
                : 'border-slate-300 hover:border-indigo-400 bg-slate-50/40'
            }`}
          >
            <FileSpreadsheet className="w-10 h-10 text-indigo-500 mx-auto mb-2" />
            <div className="text-sm font-semibold text-slate-800">
              {selectedFile ? selectedFile.name : 'Drag & drop your .CSV or .XLSX order sheet here'}
            </div>
            <p className="text-xs text-slate-500 mt-1 mb-3">
              Required columns: Order_Ref, Consignee_Name, Phone, Address, Destination_City, Weight_Kg, COD_Amount
            </p>
            <label className="inline-flex items-center gap-1.5 px-4 py-2 text-xs font-semibold text-indigo-700 bg-indigo-100 hover:bg-indigo-200 rounded-lg cursor-pointer">
              <span>Browse File</span>
              <input type="file" accept=".csv,.xlsx,.xls" onChange={handleFileChange} className="hidden" />
            </label>
          </div>

          {/* Pre-Commit Data Grid with Red Error Highlighting */}
          {previewRows.length > 0 && !result?.success && (
            <div className="border border-slate-200 rounded-xl overflow-hidden">
              <div className="px-4 py-2.5 bg-slate-100 flex items-center justify-between text-xs font-semibold">
                <span className="text-slate-700">
                  Pre-Commit Data Grid Preview ({previewRows.length} rows)
                </span>
                {preCommitErrorCount > 0 ? (
                  <span className="text-rose-600 flex items-center gap-1">
                    <AlertCircle className="w-4 h-4" />
                    {preCommitErrorCount} row(s) have validation errors highlighted in red
                  </span>
                ) : (
                  <span className="text-emerald-600 flex items-center gap-1">
                    <CheckCircle2 className="w-4 h-4" />
                    All previewed rows look valid
                  </span>
                )}
              </div>
              <div className="max-h-60 overflow-auto">
                <table className="w-full text-left text-xs">
                  <thead className="bg-slate-50 text-slate-600 sticky top-0">
                    <tr>
                      <th className="px-3 py-2">Row</th>
                      <th className="px-3 py-2">Order Ref</th>
                      <th className="px-3 py-2">Consignee</th>
                      <th className="px-3 py-2">Phone</th>
                      <th className="px-3 py-2">City</th>
                      <th className="px-3 py-2">Wt (kg)</th>
                      <th className="px-3 py-2">COD (PKR)</th>
                      <th className="px-3 py-2">Validation Status</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {previewRows.map((r) => {
                      const hasErr = r.rowErrors.length > 0;
                      return (
                        <tr
                          key={r.rowNum}
                          className={hasErr ? 'bg-rose-50 text-rose-900 font-medium' : 'hover:bg-slate-50'}
                        >
                          <td className="px-3 py-2 font-mono">{r.rowNum}</td>
                          <td className="px-3 py-2">{r.order_ref}</td>
                          <td className="px-3 py-2">{r.consignee_name || <span className="text-rose-600 italic">Missing</span>}</td>
                          <td className="px-3 py-2 font-mono">{r.phone}</td>
                          <td className="px-3 py-2">{r.destination_city || <span className="text-rose-600 italic">Missing</span>}</td>
                          <td className="px-3 py-2 font-mono">{r.weight_kg}</td>
                          <td className="px-3 py-2 font-mono">{r.cod_amount}</td>
                          <td className="px-3 py-2">
                            {hasErr ? (
                              <span className="text-rose-700 font-semibold">{r.rowErrors.join('; ')}</span>
                            ) : (
                              <span className="text-emerald-600">Valid</span>
                            )}
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            </div>
          )}

          {/* Server Validation Errors */}
          {result && !result.success && result.errors.length > 0 && (
            <div className="p-4 bg-rose-50 border border-rose-200 rounded-xl space-y-1.5">
              <div className="text-sm font-bold text-rose-800 flex items-center gap-1.5">
                <AlertCircle className="w-4 h-4" />
                Atomic Upload Aborted — Fix the following errors:
              </div>
              <ul className="list-disc pl-5 text-xs text-rose-700 max-h-32 overflow-y-auto space-y-0.5">
                {result.errors.map((e, i) => (
                  <li key={i}>{e}</li>
                ))}
              </ul>
            </div>
          )}

          {/* Success Banner & Single Combined PDF Label Download */}
          {result && result.success && (
            <div className="p-5 bg-emerald-50 border border-emerald-200 rounded-xl flex flex-col sm:flex-row sm:items-center justify-between gap-4">
              <div>
                <div className="flex items-center gap-2 text-emerald-800 font-bold text-base">
                  <CheckCircle2 className="w-5 h-5 text-emerald-600" />
                  <span>Successfully Booked {result.created_count} Consignments!</span>
                </div>
                <p className="text-xs text-emerald-700 mt-1">
                  Total COD Value: PKR {result.total_cod_amount.toLocaleString()} | Tracking IDs:{' '}
                  {result.tracking_numbers.slice(0, 3).join(', ')}
                  {result.tracking_numbers.length > 3 ? ` +${result.tracking_numbers.length - 3} more` : ''}
                </p>
              </div>

              <button
                type="button"
                onClick={handleDownloadAllLabelsPdf}
                disabled={downloadingPdf}
                className="px-4 py-2.5 text-sm font-bold text-white bg-emerald-600 hover:bg-emerald-700 disabled:opacity-50 rounded-xl shadow-sm flex items-center gap-2 whitespace-nowrap"
              >
                {downloadingPdf ? <Loader2 className="w-4 h-4 animate-spin" /> : <Printer className="w-4 h-4" />}
                <span>Download All {result.created_count} Labels (Single PDF)</span>
              </button>
            </div>
          )}
        </div>

        {/* Modal Footer */}
        <div className="px-6 py-4 border-t border-slate-200 dark:border-slate-800 flex items-center justify-end gap-3 bg-slate-50">
          <button
            type="button"
            onClick={onClose}
            className="px-4 py-2 text-sm font-medium text-slate-600 hover:bg-slate-200 rounded-lg"
          >
            Close
          </button>
          {!result?.success && (
            <button
              type="button"
              onClick={handleUploadCommit}
              disabled={!selectedFile || uploading || preCommitErrorCount > 0}
              className="px-5 py-2 text-sm font-bold text-white bg-indigo-600 hover:bg-indigo-700 disabled:opacity-50 rounded-lg flex items-center gap-2"
            >
              {uploading ? <Loader2 className="w-4 h-4 animate-spin" /> : <Download className="w-4 h-4 rotate-180" />}
              <span>{uploading ? 'Booking Orders...' : 'Commit & Generate Tracking Numbers'}</span>
            </button>
          )}
        </div>
      </div>
    </div>
  );
};
