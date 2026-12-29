import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render } from "@testing-library/react";
import { ThemeProvider } from "next-themes";
import { createMemoryRouter, RouterProvider, type RouteObject } from "react-router-dom";

import type { Schemas } from "@/api/client";
import { AuthProvider } from "@/features/auth/AuthProvider";
import { LanguageProvider } from "@/i18n/LanguageProvider";
import { routes } from "@/routes/routes";

export const user: Schemas["MeOut"] = {
  id: "50414179-418b-5765-ad0f-155074f19b6a",
  email: "faadumo@example.test",
  full_name: "Faadumo Cali",
  role: "user",
  preferred_lang: "so",
  phone: null,
  phone_verified: false,
  identity_verified: false,
  business_verified: false,
  created_at: "2026-12-20T10:00:00Z",
};

export function session(overrides: Partial<Schemas["MeOut"]> = {}, token = "token-1") {
  return {
    access_token: token,
    token_type: "bearer",
    expires_in: 900,
    user: { ...user, ...overrides },
  };
}

export function json(status: number, body: unknown): Response {
  return new Response(JSON.stringify(body), { status });
}

export function apiError(status: number, code: string): Response {
  return json(status, { code, message: "English fallback from the server", details: {} });
}

export interface Call {
  method: string;
  path: string;
  headers: Record<string, string>;
  body: unknown;
}

type Handler = (call: Call) => Response | Promise<Response>;

/** Replaces fetch with handlers keyed by "METHOD /path"; anything else fails the test. */
export function mockApi(handlers: Record<string, Handler>): Call[] {
  const calls: Call[] = [];
  vi.stubGlobal("fetch", async (url: string, init: RequestInit = {}) => {
    const call: Call = {
      method: init.method ?? "GET",
      path: url,
      headers: (init.headers ?? {}) as Record<string, string>,
      body: typeof init.body === "string" ? JSON.parse(init.body) : init.body,
    };
    calls.push(call);
    const handler = handlers[`${call.method} ${call.path}`];
    if (!handler) throw new Error(`Unexpected request: ${call.method} ${call.path}`);
    return handler(call);
  });
  return calls;
}

const REFRESH = "POST /api/v1/auth/refresh";
const NOTIFICATIONS = "GET /api/v1/me/notifications";

export const asGuest = { [REFRESH]: () => apiError(401, "refresh_invalid") };
export const asUser = (overrides: Partial<Schemas["MeOut"]> = {}) => ({
  [REFRESH]: () => json(200, session(overrides)),
  [NOTIFICATIONS]: () => json(200, { items: [], unread_count: 0 }),
});

/** The real routes and providers, starting at `path`. */
export function renderApp(path: string, appRoutes: RouteObject[] = routes) {
  const router = createMemoryRouter(appRoutes, { initialEntries: [path] });
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <ThemeProvider attribute="class">
      <QueryClientProvider client={queryClient}>
        <LanguageProvider>
          <AuthProvider>
            <RouterProvider router={router} />
          </AuthProvider>
        </LanguageProvider>
      </QueryClientProvider>
    </ThemeProvider>,
  );
  return { router, queryClient };
}
