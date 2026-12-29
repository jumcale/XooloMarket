import { createContext, useContext } from "react";

import type { Schemas } from "@/api/client";

export type CurrentUser = Schemas["MeOut"];

export interface AuthState {
  /** `loading` until the refresh cookie has been tried once after a page load. */
  status: "loading" | "signed_in" | "signed_out";
  user: CurrentUser | null;
  signIn: (body: Schemas["LoginIn"]) => Promise<CurrentUser>;
  register: (body: Schemas["RegisterIn"]) => Promise<CurrentUser>;
  /** Rejects if the server couldn't be told: the session is then still alive. */
  signOut: () => Promise<void>;
  /** After a profile change. */
  updateUser: (user: CurrentUser) => void;
  /** Forget the session on this device only, when the server has already ended it. */
  endSession: () => void;
}

export const AuthContext = createContext<AuthState | null>(null);

export function useAuth(): AuthState {
  const auth = useContext(AuthContext);
  if (!auth) throw new Error("useAuth must be used inside <AuthProvider>");
  return auth;
}

/** The signed-in user, or null for guests and while the session is still loading. */
export function useCurrentUser(): CurrentUser | null {
  return useAuth().user;
}
