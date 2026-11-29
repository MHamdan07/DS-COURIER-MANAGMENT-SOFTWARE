import { useNavigate } from 'react-router-dom';
import { Clock, ArrowLeft, LayoutDashboard } from 'lucide-react';
import { Button } from '@/components/ui/Button';

interface NotConnectedProps {
  title?: string;
  description?: string;
  pageName?: string;
}

/**
 * Standard placeholder empty state for module pages awaiting Django API integration in Phase B.
 */
export function NotConnected({
  title = 'This page will be connected in the next phase',
  description = 'This module is scheduled to be connected to the new Django REST backend in Phase B.',
  pageName,
}: NotConnectedProps) {
  const navigate = useNavigate();

  return (
    <div className="flex min-h-[420px] w-full flex-col items-center justify-center rounded-2xl border border-dashed border-slate-300 bg-white/70 p-8 text-center shadow-xs backdrop-blur-sm sm:p-12">
      <div className="flex h-16 w-16 items-center justify-center rounded-2xl bg-brand-50 text-brand-700 shadow-xs ring-1 ring-brand-100">
        <Clock className="h-8 w-8 text-brand-600 animate-pulse" strokeWidth={1.75} />
      </div>

      <div className="mt-5 max-w-md">
        {pageName && (
          <span className="mb-2 inline-flex items-center rounded-full bg-slate-100 px-2.5 py-0.5 text-xs font-semibold text-slate-600">
            {pageName}
          </span>
        )}
        <h2 className="font-display text-lg font-bold text-brand-950 sm:text-xl">
          {title}
        </h2>
        <p className="mt-2 text-sm leading-relaxed text-slate-500">
          {description}
        </p>
      </div>

      <div className="mt-6 flex flex-wrap items-center justify-center gap-3">
        <Button
          variant="outline"
          size="sm"
          onClick={() => navigate(-1)}
          className="gap-1.5"
        >
          <ArrowLeft size={15} />
          Go back
        </Button>
        <Button
          variant="primary"
          size="sm"
          onClick={() => navigate('/app')}
          className="gap-1.5"
        >
          <LayoutDashboard size={15} />
          Dashboard
        </Button>
      </div>
    </div>
  );
}
