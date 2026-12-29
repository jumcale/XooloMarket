import { useQueryClient } from "@tanstack/react-query";
import { useCallback, useEffect, useMemo, useState, type ReactNode } from "react";

import { api, onSignedOut, refreshSession, setAccessToken, type Schemas } from "@/api/client";
import { AuthContext, type AuthState, type CurrentUser } from "@/features/auth/authContext";
import { useLanguage } from "@/i18n/useLanguage";

type Session = Pick<AuthState, "status" | "user">;
const SIGNED_OUT: Session = { status: "signed_out", user: null };

export function AuthProvider({ children }: { children: ReactNode }) {
  const queryClient = useQueryClient();
  const { suggest } = useLanguage();
  const [session, setSession] = useState<Session>({
    status: "loading",
    user: null,
  });

  const start = useCallback(
    (result: Schemas["TokenOut"]): CurrentUser => {
      setAccessToken(result.access_token);
      suggest(result.user.preferred_lang);
      setSession({ status: "signed_in", user: result.user });
      return result.user;
    },
    [suggest],
  );

  const end = useCallback(() => {
    setAccessToken(null);
    queryClient.clear(); // nothing private may outlive the session, e.g. on a shared phone
    setSession(SIGNED_OUT);
  }, [queryClient]);

  // The access token is lost on reload; the refresh cookie brings the session back.
  useEffect(() => {
    let active = true;
    refreshSession().then(
      (result) => {
        if (!active) return;
        if (result) start(result);
        else setSession(SIGNED_OUT);
      },
      () => {
        if (active) setSession(SIGNED_OUT); // server unreachable: browse as a guest
      },
    );
    return () => {
      active = false;
    };
  }, [start]);

  useEffect(() => onSignedOut(end), [end]);

  const value = useMemo<AuthState>(
    () => ({
      ...session,
      signIn: async (body) => {
        const result = await api.post("/api/v1/auth/login", { body });
        queryClient.clear();
        return start(result);
      },
      register: async (body) => {
        const result = await api.post("/api/v1/auth/register", { body });
        queryClient.clear();
        return start(result);
      },
      signOut: async () => {
        await api.post("/api/v1/auth/logout");
        end();
      },
      updateUser: (user) => {
        setSession({ status: "signed_in", user });
      },
      endSession: end,
    }),
    [session, start, end, queryClient],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}
