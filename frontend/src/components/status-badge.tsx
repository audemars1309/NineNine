import type { ProcessingStatus } from "@/lib/api";

const STYLES: Record<ProcessingStatus, { label: string; className: string; pulse?: boolean }> = {
  uploaded: { label: "Uploaded", className: "text-muted border-border bg-surface" },
  processing: {
    label: "Processing",
    className: "text-accent-2 border-accent-2/40 bg-accent-2/10",
    pulse: true,
  },
  completed: {
    label: "Completed",
    className: "text-success border-success/40 bg-success/10",
  },
  failed: { label: "Failed", className: "text-danger border-danger/40 bg-danger/10" },
};

/**
 * Honest processing-status pill. The "processing" state pulses to convey an
 * indeterminate in-progress state — never a fabricated percentage.
 */
export function StatusBadge({ status }: { status: ProcessingStatus }) {
  const s = STYLES[status];
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-xs font-medium ${s.className}`}
    >
      {s.pulse && (
        <span className="relative flex h-1.5 w-1.5">
          <span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-accent-2 opacity-75" />
          <span className="relative inline-flex h-1.5 w-1.5 rounded-full bg-accent-2" />
        </span>
      )}
      {s.label}
    </span>
  );
}
