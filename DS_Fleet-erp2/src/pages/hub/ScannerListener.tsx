import React, { useEffect, useRef, useState } from 'react';
import { Barcode, CheckCircle, AlertTriangle, Loader2 } from 'lucide-react';
import { playSuccessChime, playErrorBuzzer } from '../../lib/audioAlerts';

interface ScannerListenerProps {
  onScan: (barcode: string) => Promise<{ success: boolean; message?: string }>;
  placeholder?: string;
  disabled?: boolean;
  autoFocus?: boolean;
}

export const ScannerListener: React.FC<ScannerListenerProps> = ({
  onScan,
  placeholder = 'Scan barcode or type tracking number...',
  disabled = false,
  autoFocus = true,
}) => {
  const [inputValue, setInputValue] = useState('');
  const [isProcessing, setIsProcessing] = useState(false);
  const [feedback, setFeedback] = useState<{
    type: 'success' | 'error' | null;
    message: string;
    timestamp: number;
  }>({ type: null, message: '', timestamp: 0 });

  const inputRef = useRef<HTMLInputElement>(null);
  const lastKeyTimeRef = useRef<number>(0);
  const scanBufferRef = useRef<string>('');

  // Maintain continuous focus for hands-free barcode scanning
  useEffect(() => {
    if (autoFocus && !disabled && inputRef.current) {
      inputRef.current.focus();
    }
  }, [autoFocus, disabled]);

  // Global listener to capture hardware laser scanner bursts
  useEffect(() => {
    const handleGlobalKeyDown = (e: KeyboardEvent) => {
      // If user is typing in a different text field/textarea, ignore
      const activeTag = document.activeElement?.tagName.toLowerCase();
      if (document.activeElement !== inputRef.current && (activeTag === 'textarea' || activeTag === 'select')) {
        return;
      }

      const now = Date.now();
      const diff = now - lastKeyTimeRef.current;
      lastKeyTimeRef.current = now;

      // Scanners type very fast (<45ms between keystrokes)
      if (e.key === 'Enter') {
        if (scanBufferRef.current.length >= 4) {
          const scanned = scanBufferRef.current.trim().toUpperCase();
          scanBufferRef.current = '';
          executeScan(scanned);
        }
      } else if (e.key.length === 1) {
        if (diff > 120) {
          // Reset buffer if delay indicates manual typing
          scanBufferRef.current = e.key;
        } else {
          scanBufferRef.current += e.key;
        }
      }
    };

    window.addEventListener('keydown', handleGlobalKeyDown);
    return () => window.removeEventListener('keydown', handleGlobalKeyDown);
  }, [disabled, isProcessing]);

  const executeScan = async (code: string) => {
    const clean = code.trim().toUpperCase();
    if (!clean || isProcessing || disabled) return;

    setIsProcessing(true);
    try {
      const result = await onScan(clean);
      if (result.success) {
        playSuccessChime();
        setFeedback({
          type: 'success',
          message: result.message || `Scanned: ${clean}`,
          timestamp: Date.now(),
        });
      } else {
        playErrorBuzzer();
        setFeedback({
          type: 'error',
          message: result.message || `Failed to process ${clean}`,
          timestamp: Date.now(),
        });
      }
    } catch (err: unknown) {
      playErrorBuzzer();
      const errMsg = err instanceof Error ? err.message : 'Scan processing error';
      setFeedback({
        type: 'error',
        message: errMsg,
        timestamp: Date.now(),
      });
    } finally {
      setIsProcessing(false);
      setInputValue('');
      if (inputRef.current) {
        inputRef.current.focus();
      }
    }
  };

  const handleManualSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (inputValue) {
      executeScan(inputValue);
    }
  };

  const isSuccess = feedback.type === 'success';
  const isError = feedback.type === 'error';

  return (
    <div className="w-full">
      <form onSubmit={handleManualSubmit} className="relative">
        <div
          className={`flex items-center gap-3 px-4 py-3 bg-white dark:bg-slate-900 border-2 rounded-xl shadow-sm transition-all duration-150 ${
            isSuccess
              ? 'border-emerald-500 ring-4 ring-emerald-500/20 bg-emerald-50/30'
              : isError
              ? 'border-rose-500 ring-4 ring-rose-500/20 bg-rose-50/30 animate-pulse'
              : 'border-slate-300 dark:border-slate-700 focus-within:border-primary-600 focus-within:ring-2 focus-within:ring-primary-600/20'
          }`}
        >
          <div className="p-2 bg-slate-100 dark:bg-slate-800 rounded-lg text-slate-600 dark:text-slate-300">
            {isProcessing ? (
              <Loader2 className="w-6 h-6 animate-spin text-primary-600" />
            ) : (
              <Barcode className="w-6 h-6 text-slate-700 dark:text-slate-200" />
            )}
          </div>

          <input
            ref={inputRef}
            type="text"
            value={inputValue}
            onChange={(e) => setInputValue(e.target.value)}
            disabled={disabled || isProcessing}
            placeholder={placeholder}
            className="flex-1 text-lg font-mono tracking-wider bg-transparent outline-none text-slate-900 dark:text-white placeholder:text-slate-400 dark:placeholder:text-slate-500"
            autoComplete="off"
            autoCorrect="off"
            spellCheck="false"
          />

          <button
            type="submit"
            disabled={!inputValue.trim() || isProcessing || disabled}
            className="px-4 py-2 text-sm font-semibold text-white bg-primary-600 hover:bg-primary-700 disabled:opacity-50 rounded-lg transition-colors"
          >
            Enter Scan
          </button>
        </div>
      </form>

      {/* Real-time scan feedback banner */}
      {feedback.type && (
        <div
          className={`mt-3 p-3 rounded-lg text-sm flex items-center gap-2 border font-medium ${
            isSuccess
              ? 'bg-emerald-50 dark:bg-emerald-950/40 text-emerald-800 dark:text-emerald-200 border-emerald-300 dark:border-emerald-800'
              : 'bg-rose-50 dark:bg-rose-950/40 text-rose-800 dark:text-rose-200 border-rose-300 dark:border-rose-800 font-semibold'
          }`}
        >
          {isSuccess ? (
            <CheckCircle className="w-5 h-5 flex-shrink-0 text-emerald-600" />
          ) : (
            <AlertTriangle className="w-5 h-5 flex-shrink-0 text-rose-600 animate-bounce" />
          )}
          <span className="flex-1">{feedback.message}</span>
          <span className="text-xs opacity-75">
            {new Date(feedback.timestamp).toLocaleTimeString()}
          </span>
        </div>
      )}
    </div>
  );
};
