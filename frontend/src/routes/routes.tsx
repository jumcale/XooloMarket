import type { RouteObject } from "react-router-dom";

import { ComingSoon } from "@/components/ComingSoon";
import { Layout } from "@/components/Layout";
import { NotFoundPage } from "@/components/NotFoundPage";
import { LoginPage } from "@/features/auth/LoginPage";
import { RegisterPage } from "@/features/auth/RegisterPage";
import { RequireAdmin } from "@/routes/RequireAdmin";
import { RequireAuth } from "@/routes/RequireAuth";

export const routes: RouteObject[] = [
  {
    element: <Layout />,
    children: [
      { path: "/", element: <ComingSoon page="nav.browse" /> },
      { path: "/listing/:id", element: <ComingSoon page="nav.browse" /> },
      { path: "/transport", element: <ComingSoon page="nav.transport" /> },
      { path: "/market-prices", element: <ComingSoon page="nav.market" /> },
      { path: "/procurement", element: <ComingSoon page="nav.procurement" /> },
      { path: "/login", element: <LoginPage /> },
      { path: "/register", element: <RegisterPage /> },
      {
        element: <RequireAuth />,
        children: [
          { path: "/dashboard", element: <ComingSoon page="nav.dashboard" /> },
          { path: "/offers", element: <ComingSoon page="nav.offers" /> },
          { path: "/orders", element: <ComingSoon page="nav.orders" /> },
          { path: "/sell", element: <ComingSoon page="nav.sell" /> },
          { path: "/sell/:id/edit", element: <ComingSoon page="nav.sell" /> },
          { path: "/transport/requests", element: <ComingSoon page="nav.myTransport" /> },
        ],
      },
      {
        element: <RequireAdmin />,
        children: [{ path: "/admin", element: <ComingSoon page="nav.admin" /> }],
      },
      { path: "*", element: <NotFoundPage /> },
    ],
  },
];
