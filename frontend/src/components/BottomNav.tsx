import { NavLink } from "react-router-dom";

import { bottomNav } from "@/components/navItems";
import { useLanguage } from "@/i18n/useLanguage";
import { cn } from "@/lib/utils";

export function BottomNav() {
  const { t } = useLanguage();
  return (
    <nav
      aria-label={t("nav.main")}
      className="fixed inset-x-0 bottom-0 z-40 border-t bg-card pr-[env(safe-area-inset-right)] pb-[env(safe-area-inset-bottom)] pl-[env(safe-area-inset-left)] lg:hidden"
    >
      <ul className="mx-auto grid max-w-lg grid-cols-5">
        {bottomNav.map(({ to, label, icon: Icon }) => (
          <li key={to}>
            <NavLink
              to={to}
              end={to === "/"}
              className={({ isActive }) =>
                cn(
                  "flex min-h-16 flex-col items-center justify-center gap-1 text-xs font-medium outline-offset-[-2px]",
                  isActive ? "text-primary" : "text-muted-foreground",
                )
              }
            >
              <Icon aria-hidden className="size-5" />
              {t(label)}
            </NavLink>
          </li>
        ))}
      </ul>
    </nav>
  );
}
