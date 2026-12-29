import { Navigate, Outlet, useLocation } from "react-router-dom";

import { PageLoading } from "@/components/PageLoading";
import { useAuth } from "@/features/auth/authContext";
import { loginPath } from "@/routes/returnTo";

/** Convenience for the user only: the API enforces access on every request. */
export function RequireAuth() {
  const { status } = useAuth();
  const location = useLocation();
  if (status === "loading") return <PageLoading />;
  if (status === "signed_out") return <Navigate to={loginPath(location)} replace />;
  return <Outlet />;
}
