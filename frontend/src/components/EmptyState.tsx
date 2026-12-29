import type { LucideIcon } from "lucide-react";
import type { ReactNode } from "react";

interface EmptyStateProps {
  icon: LucideIcon;
  title: string;
  description: string;
  /** The next thing the user can do from here. */
  action?: ReactNode;
  /** An HTTP-style code such as 404, for error pages. */
  code?: string;
}

export function EmptyState({ icon: Icon, title, description, action, code }: EmptyStateProps) {
  return (
    <section className="mx-auto flex max-w-md flex-col items-center px-4 py-16 text-center">
      <span className="flex size-16 items-center justify-center rounded-2xl bg-accent text-accent-foreground">
        <Icon aria-hidden className="size-7" />
      </span>
      {code && <p className="section-label mt-5">{code}</p>}
      <h1 className="mt-2 text-xl font-semibold text-balance">{title}</h1>
      <p className="mt-2 text-pretty text-muted-foreground">{description}</p>
      {action && <div className="mt-6">{action}</div>}
    </section>
  );
}
