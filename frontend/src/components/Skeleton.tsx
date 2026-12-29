import { useLanguage } from "@/i18n/useLanguage";
import { cn } from "@/lib/utils";

export function Skeleton({ className }: { className?: string }) {
  return (
    <div aria-hidden className={cn("rounded-xl bg-muted motion-safe:animate-pulse", className)} />
  );
}

function Loading({ className, children }: { className?: string; children: React.ReactNode }) {
  const { t } = useLanguage();
  return (
    <div role="status" className={className}>
      <span className="sr-only">{t("common.loading")}</span>
      {children}
    </div>
  );
}

export function ListSkeleton({ rows = 3 }: { rows?: number }) {
  return (
    <Loading className="space-y-3">
      {Array.from({ length: rows }, (_, i) => (
        <Skeleton key={i} className="h-32 rounded-2xl" />
      ))}
    </Loading>
  );
}

export const cardGrid = "grid gap-3 min-[400px]:grid-cols-2 sm:gap-4 md:grid-cols-3 xl:grid-cols-4";

export function CardGridSkeleton({ cards = 8 }: { cards?: number }) {
  return (
    <Loading className={cardGrid}>
      {Array.from({ length: cards }, (_, i) => (
        <div key={i} className="space-y-3 rounded-2xl border bg-card p-3">
          <Skeleton className="aspect-4/3" />
          <Skeleton className="h-4 w-3/4" />
          <Skeleton className="h-4 w-1/2" />
        </div>
      ))}
    </Loading>
  );
}
