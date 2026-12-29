import { cn } from "@/lib/utils";

const TONES = {
  waiting: "border-amber-600/40 bg-amber-50 text-amber-900 dark:bg-amber-950 dark:text-amber-200",
  active: "border-sky-600/40 bg-sky-50 text-sky-900 dark:bg-sky-950 dark:text-sky-200",
  good: "border-emerald-600/40 bg-emerald-50 text-emerald-900 dark:bg-emerald-950 dark:text-emerald-200",
  bad: "border-red-600/40 bg-red-50 text-red-900 dark:bg-red-950 dark:text-red-200",
  quiet: "border-border bg-muted text-muted-foreground",
} as const;

const TONE_OF: Record<string, keyof typeof TONES> = {
  pending: "waiting",
  countered: "waiting",
  created: "waiting",
  requested: "waiting",
  quoted: "waiting",
  open: "waiting",
  pending_review: "waiting",
  payment_initiated: "active",
  payment_confirmed: "active",
  transport_requested: "active",
  collected: "active",
  in_transit: "active",
  delivered: "active",
  pickup_scheduled: "active",
  picked_up: "active",
  in_progress: "active",
  matched: "active",
  reviewing: "active",
  reserved: "active",
  published: "good",
  accepted: "good",
  received: "good",
  completed: "good",
  confirmed: "good",
  fulfilled: "good",
  resolved: "good",
  disputed: "bad",
  rejected: "bad",
  suspended: "bad",
};

/** The text always names the status; color only helps scanning. */
export function StatusBadge({ status, label }: { status: string; label: string }) {
  return (
    <span
      className={cn(
        "inline-flex items-center rounded-full border px-2.5 py-1 text-xs font-medium",
        TONES[TONE_OF[status] ?? "quiet"],
      )}
    >
      {label}
    </span>
  );
}
