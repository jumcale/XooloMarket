import { useCallback } from "react";
import { useLocation, useNavigate } from "react-router-dom";

import { useAuth } from "@/features/auth/authContext";
import { loginPath } from "@/routes/returnTo";

/**
 * Wraps a member-only action (offer, favorite, report…). Signed-in users run it; guests go to
 * login and come back to the same page.
 *
 *   const requireAuth = useRequireAuthAction();
 *   <Button onClick={requireAuth(() => setOfferOpen(true))}>
 */
export function useRequireAuthAction() {
  const { status } = useAuth();
  const navigate = useNavigate();
  const { pathname, search } = useLocation();

  return useCallback(
    <A extends unknown[]>(action: (...args: A) => void) =>
      (...args: A): void => {
        if (status === "loading") return; // not known yet: ignore the tap rather than misroute it
        if (status === "signed_in") action(...args);
        else void navigate(loginPath({ pathname, search }));
      },
    [status, navigate, pathname, search],
  );
}
