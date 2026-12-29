import type { ComponentType } from "react";
import type { RouteObject } from "react-router-dom";

import { Layout } from "@/components/Layout";
import { NotFoundPage } from "@/components/NotFoundPage";
import { PageLoading } from "@/components/PageLoading";
import { RequireAdmin } from "@/routes/RequireAdmin";
import { RequireAuth } from "@/routes/RequireAuth";
import { RouteError } from "@/routes/RouteError";

/** Each page is its own download, so a first visit on a phone doesn't fetch the whole app. */
const page = (path: string, load: () => Promise<ComponentType>): RouteObject => ({
  path,
  lazy: async () => ({ Component: await load() }),
});

export const routes: RouteObject[] = [
  {
    element: <Layout />,
    hydrateFallbackElement: <PageLoading />,
    children: [
      {
        errorElement: <RouteError />, // inside Layout, so the menus keep working
        children: [
          page("/", async () => (await import("@/features/listings/HomePage")).HomePage),
          page(
            "/listing/:id",
            async () => (await import("@/features/listings/ListingDetailPage")).ListingDetailPage,
          ),
          page(
            "/transport",
            async () => (await import("@/features/transport/TransportPage")).TransportPage,
          ),
          page(
            "/market-prices",
            async () => (await import("@/features/market/MarketPricesPage")).MarketPricesPage,
          ),
          page(
            "/procurement",
            async () => (await import("@/features/procurement/ProcurementPage")).ProcurementPage,
          ),
          page("/login", async () => (await import("@/features/auth/LoginPage")).LoginPage),
          page(
            "/register",
            async () => (await import("@/features/auth/RegisterPage")).RegisterPage,
          ),
          {
            element: <RequireAuth />,
            children: [
              page(
                "/dashboard",
                async () => (await import("@/features/dashboard/DashboardPage")).DashboardPage,
              ),
              page(
                "/offers",
                async () => (await import("@/features/offers/OffersPage")).OffersPage,
              ),
              page(
                "/orders",
                async () => (await import("@/features/orders/OrdersPage")).OrdersPage,
              ),
              page("/sell", async () => (await import("@/features/sell/SellPage")).SellPage),
              page(
                "/sell/:id/edit",
                async () => (await import("@/features/sell/SellPage")).EditListingPage,
              ),
              page(
                "/transport/requests",
                async () =>
                  (await import("@/features/transport/TransportRequestsPage"))
                    .TransportRequestsPage,
              ),
              page(
                "/transport/profile",
                async () =>
                  (await import("@/features/transport/TransporterProfilePage"))
                    .TransporterProfilePage,
              ),
            ],
          },
          {
            element: <RequireAdmin />,
            children: [
              page("/admin", async () => (await import("@/features/admin/AdminPage")).AdminPage),
            ],
          },
          { path: "*", element: <NotFoundPage /> },
        ],
      },
    ],
  },
];
