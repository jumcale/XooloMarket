import {
  ChartColumn,
  ClipboardList,
  HandCoins,
  LayoutDashboard,
  type LucideIcon,
  Package,
  PlusCircle,
  Search,
  ShieldCheck,
  Truck,
} from "lucide-react";

import type { TranslationKey } from "@/i18n/useLanguage";

export interface NavItem {
  to: string;
  label: TranslationKey;
  icon: LucideIcon;
}

const browse: NavItem = { to: "/", label: "nav.browse", icon: Search };
const sell: NavItem = { to: "/sell", label: "nav.sell", icon: PlusCircle };
const offers: NavItem = { to: "/offers", label: "nav.offers", icon: HandCoins };
const orders: NavItem = { to: "/orders", label: "nav.orders", icon: Package };
const transport: NavItem = { to: "/transport", label: "nav.transport", icon: Truck };
const market: NavItem = { to: "/market-prices", label: "nav.market", icon: ChartColumn };
const procurement: NavItem = {
  to: "/procurement",
  label: "nav.procurement",
  icon: ClipboardList,
};
const dashboard: NavItem = { to: "/dashboard", label: "nav.dashboard", icon: LayoutDashboard };
const admin: NavItem = { to: "/admin", label: "nav.admin", icon: ShieldCheck };

/** The five phone tabs (SPEC §8). */
export const bottomNav: NavItem[] = [browse, sell, orders, transport, dashboard];

/** Desktop header and the phone menu. Sell has its own button; Admin shows for admins only. */
export function mainNav(role: string | undefined): NavItem[] {
  const items = [browse, market, procurement, transport];
  if (role) items.push(offers, orders);
  if (role === "admin") items.push(admin);
  return items;
}
