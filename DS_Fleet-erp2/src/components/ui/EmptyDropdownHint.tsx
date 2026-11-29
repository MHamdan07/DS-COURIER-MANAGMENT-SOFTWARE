import { ExternalLink } from 'lucide-react';

export interface EmptyDropdownHintProps {
  entityName: string;
  createHref?: string;
  hasPermission?: boolean;
}

export function EmptyDropdownHint({
  entityName,
  createHref,
  hasPermission = true,
}: EmptyDropdownHintProps) {
  return (
    <div className="mt-1 flex items-center justify-between rounded border border-amber-200/80 bg-amber-50/70 px-2.5 py-1 text-xs text-amber-800">
      <span>No {entityName} found</span>
      {createHref && hasPermission && (
        <a
          href={createHref}
          target="_blank"
          rel="noopener noreferrer"
          className="ml-2 inline-flex items-center gap-1 font-semibold text-brand-700 hover:text-brand-900 hover:underline"
        >
          <span>+ New {entityName}</span>
          <ExternalLink size={10} />
        </a>
      )}
    </div>
  );
}

