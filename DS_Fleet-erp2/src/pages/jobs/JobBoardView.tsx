import { motion } from 'framer-motion';
import { MapPin, ArrowRight } from 'lucide-react';
import type { Job } from '@/lib/opsApi';
import { cn, formatCurrency, formatDate } from '@/lib/utils';
import { getStatusTone, TONE_CLASSES } from '@/design/status';

const BOARD_COLUMNS = [
  { key: 'new', label: 'New' },
  { key: 'ready', label: 'Ready' },
  { key: 'assigned', label: 'Assigned' },
  { key: 'dispatched', label: 'Dispatched' },
  { key: 'in_transit', label: 'In Transit' },
  { key: 'delivered', label: 'Delivered' },
  { key: 'trip_closed', label: 'Trip Closed' },
  { key: 'invoiced', label: 'Invoiced' },
] as const;

export function JobBoardView({
  jobs,
  onSelectJob,
}: {
  jobs: Job[];
  onSelectJob: (job: Job) => void;
}) {
  return (
    <div className="flex gap-4 overflow-x-auto pb-6">
      {BOARD_COLUMNS.map((col) => {
        const colJobs = jobs.filter((j) => j.status === col.key);
        const tone = TONE_CLASSES[getStatusTone(col.key)];
        return (
          <div
            key={col.key}
            className="flex w-72 shrink-0 flex-col rounded-xl border border-slate-200 bg-slate-50/60"
          >
            <div className="flex items-center justify-between px-3.5 py-3">
              <div className="flex items-center gap-2">
                <span className={cn('h-2 w-2 rounded-full', tone?.dot || 'bg-slate-400')} />
                <span className="text-[13px] font-semibold text-brand-950">{col.label}</span>
              </div>
              <span className="rounded-full bg-white px-2 py-0.5 text-[11px] font-semibold text-slate-500 ring-1 ring-slate-200">
                {colJobs.length}
              </span>
            </div>

            <div className="flex flex-1 flex-col gap-2.5 px-2.5 pb-3">
              {colJobs.map((job) => (
                <motion.div
                  key={job.id}
                  layout
                  initial={{ opacity: 0, scale: 0.96 }}
                  animate={{ opacity: 1, scale: 1 }}
                  transition={{ duration: 0.15 }}
                  onClick={() => onSelectJob(job)}
                  className="cursor-pointer rounded-lg border border-slate-200 bg-white p-3 shadow-xs transition-[box-shadow,border-color] hover:border-brand-200 hover:shadow-card"
                >
                  <div className="mb-1.5 flex items-center justify-between">
                    <span className="text-[12.5px] font-bold text-brand-800">{job.job_no}</span>
                    <span className="text-[11px] text-slate-400 font-mono">
                      {formatCurrency(Number(job.total_charges || 0))}
                    </span>
                  </div>

                  <p className="mb-1.5 truncate text-[13px] font-medium text-brand-950">
                    {job.customer_name}
                  </p>

                  <div className="mb-2 flex items-center gap-1.5 text-[11px] text-slate-500">
                    <MapPin size={11} className="shrink-0 text-slate-400" />
                    <span className="truncate">
                      {job.pickup_location_name} → {job.delivery_location_name}
                    </span>
                  </div>

                  <div className="flex items-center justify-between border-t border-slate-100 pt-2 text-[10.5px] text-slate-400">
                    <span>
                      {job.scheduled_pickup_at ? formatDate(job.scheduled_pickup_at, 'short') : 'No pickup date'}
                    </span>
                    <span className="text-brand-700 font-medium hover:underline flex items-center gap-0.5">
                      Details <ArrowRight size={10} />
                    </span>
                  </div>
                </motion.div>
              ))}

              {colJobs.length === 0 && (
                <div className="flex h-20 items-center justify-center rounded-lg border border-dashed border-slate-200 text-[11px] text-slate-400">
                  No jobs
                </div>
              )}
            </div>
          </div>
        );
      })}
    </div>
  );
}
