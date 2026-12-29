import type { LucideIcon } from "lucide-react";
import type { ReactNode } from "react";

interface EmptyStateProps {
  icon: LucideIcon;
  title: string;
  description?: string;
  /** The next thing the user can do from here. */
  action?: ReactNode;
  /** An HTTP-style code such as 404, for error pages. */
  code?: string;
  /** h1 when this is the whole page, h2 inside a page that has its own title. */
  heading?: "h1" | "h2";
}

export function EmptyState({
  icon: Icon,
  title,
  description,
  action,
  code,
  heading: Heading = "h1",
}: EmptyStateProps) {
  const page = Heading === "h1";
  return (
    <section
      className={`mx-auto flex max-w-md flex-col items-center px-4 text-center ${page ? "py-16" : "py-8"}`}
    >
      <span className="flex size-14 items-center justify-center rounded-2xl bg-accent text-accent-foreground">
        <Icon aria-hidden className="size-6" />
      </span>
      {code && <p className="section-label mt-5">{code}</p>}
      <Heading className={`mt-3 font-semibold text-balance ${page ? "text-xl" : "text-base"}`}>
        {title}
      </Heading>
      {description && <p className="mt-1.5 text-pretty text-muted-foreground">{description}</p>}
      {action && <div className="mt-5">{action}</div>}
    </section>
  );
}
