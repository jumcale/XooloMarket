import type { ReactNode } from "react";

import { cn } from "@/lib/utils";

interface PageProps {
  title: string;
  description?: ReactNode;
  action?: ReactNode;
  /** Narrower reading width for forms and single-column lists. */
  narrow?: boolean;
  children: ReactNode;
}

export function Page({ title, description, action, narrow = false, children }: PageProps) {
  return (
    <div className={cn("mx-auto px-4 py-6 sm:py-8", narrow ? "max-w-3xl" : "max-w-7xl")}>
      <div className="mb-5 flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0">
          <h1 className="text-2xl font-semibold text-balance">{title}</h1>
          {description && <p className="mt-1 max-w-prose text-muted-foreground">{description}</p>}
        </div>
        {action}
      </div>
      {children}
    </div>
  );
}

export function Card({ className, ...props }: React.ComponentPropsWithoutRef<"section">) {
  return <section className={cn("rounded-2xl border bg-card p-4 sm:p-5", className)} {...props} />;
}

/** Label/value rows that stay readable in both languages at 360px. */
export function Facts({ items }: { items: [label: string, value: ReactNode][] }) {
  return (
    <dl className="grid grid-cols-2 gap-x-4 gap-y-3 sm:grid-cols-3">
      {items.map(([label, value]) => (
        <div key={label} className="min-w-0">
          <dt className="text-xs text-muted-foreground">{label}</dt>
          <dd className="font-medium break-words">{value}</dd>
        </div>
      ))}
    </dl>
  );
}
