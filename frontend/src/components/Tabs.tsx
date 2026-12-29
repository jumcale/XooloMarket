import { useEffect, useRef } from "react";
import { Link } from "react-router-dom";

import { cn } from "@/lib/utils";

interface TabsProps {
  label: string;
  items: {
    to: string;
    label: string;
    active: boolean;
    count?: number | undefined;
  }[];
}

/** Tabs that are links, so each one has a URL and works with Back. Scrolls sideways on phones. */
export function Tabs({ label, items }: TabsProps) {
  const nav = useRef<HTMLElement>(null);
  const current = items.find((item) => item.active)?.to;
  useEffect(() => {
    // Only sideways: scrollIntoView would move the page too.
    const tab = nav.current?.querySelector<HTMLElement>("[aria-current]");
    if (nav.current && tab)
      nav.current.scrollLeft = tab.offsetLeft - (nav.current.clientWidth - tab.offsetWidth) / 2;
  }, [current]);
  return (
    <nav ref={nav} aria-label={label} className="relative -mx-4 mb-5 overflow-x-auto px-4">
      <ul className="flex w-max min-w-full gap-1 border-b">
        {items.map(({ to, label: text, active, count }) => (
          <li key={to}>
            <Link
              to={to}
              aria-current={active ? "page" : undefined}
              className={cn(
                "flex min-h-11 items-center gap-2 border-b-2 px-3 text-sm font-medium whitespace-nowrap outline-offset-[-2px]",
                active
                  ? "border-primary text-primary"
                  : "border-transparent text-muted-foreground hover:text-foreground",
              )}
            >
              {text}
              {count !== undefined && count > 0 && (
                <span className="rounded-full bg-muted px-2 py-0.5 text-xs text-muted-foreground tabular-nums">
                  {count}
                </span>
              )}
            </Link>
          </li>
        ))}
      </ul>
    </nav>
  );
}
