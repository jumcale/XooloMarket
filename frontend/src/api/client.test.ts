import { api, ApiError, buildUrl, onSignedOut, refreshSession, setAccessToken } from "@/api/client";
import { apiError, json, mockApi, session, user } from "@/test/utils";

const ME = "GET /api/v1/auth/me";
const REFRESH = "POST /api/v1/auth/refresh";

const bearer = (token: string) => `Bearer ${token}`;

describe("refreshing an expired access token", () => {
  it("refreshes once, then repeats the request with the new token", async () => {
    setAccessToken("old");
    const calls = mockApi({
      [ME]: ({ headers }) =>
        headers.Authorization === bearer("new") ? json(200, user) : apiError(401, "invalid_token"),
      [REFRESH]: () => json(200, session({}, "new")),
    });

    await expect(api.get("/api/v1/auth/me")).resolves.toEqual(user);
    expect(calls.map((c) => `${c.method} ${c.path}`)).toEqual([ME, REFRESH, ME]);
    expect(calls[1]?.headers["X-Requested-With"]).toBe("xoolomarket");
  });

  it("signs out when the refresh is refused, without retrying", async () => {
    setAccessToken("old");
    const calls = mockApi({
      [ME]: () => apiError(401, "invalid_token"),
      [REFRESH]: () => apiError(401, "refresh_invalid"),
    });
    const signedOut = vi.fn();
    const unsubscribe = onSignedOut(signedOut);

    await expect(api.get("/api/v1/auth/me")).rejects.toMatchObject({ code: "invalid_token" });
    expect(signedOut).toHaveBeenCalledOnce();
    expect(calls).toHaveLength(2);
    unsubscribe();
  });

  it("gives up after one retry if the new token is refused too", async () => {
    setAccessToken("old");
    const calls = mockApi({
      [ME]: () => apiError(401, "invalid_token"),
      [REFRESH]: () => json(200, session({}, "new")),
    });
    await expect(api.get("/api/v1/auth/me")).rejects.toMatchObject({ status: 401 });
    expect(calls.filter((c) => c.path.endsWith("/refresh"))).toHaveLength(1);
    expect(calls).toHaveLength(3);
  });

  it("shares one refresh between requests that fail together", async () => {
    setAccessToken("old");
    const calls = mockApi({
      [ME]: ({ headers }) =>
        headers.Authorization === bearer("new") ? json(200, user) : apiError(401, "invalid_token"),
      [REFRESH]: async () => {
        await new Promise((resolve) => setTimeout(resolve, 10));
        return json(200, session({}, "new"));
      },
    });
    await Promise.all([1, 2, 3].map(() => api.get("/api/v1/auth/me")));
    expect(calls.filter((c) => c.path.endsWith("/refresh"))).toHaveLength(1);
  });

  it("stays signed in when the server can't be reached for the refresh", async () => {
    setAccessToken("old");
    mockApi({
      [ME]: () => apiError(401, "invalid_token"),
      [REFRESH]: () => {
        throw new TypeError("Failed to fetch");
      },
    });
    const signedOut = vi.fn();
    const unsubscribe = onSignedOut(signedOut);
    await expect(api.get("/api/v1/auth/me")).rejects.toMatchObject({ code: "network_error" });
    expect(signedOut).not.toHaveBeenCalled();
    unsubscribe();
  });

  it("retries once when another tab rotated the cookie first (PLAN A16)", async () => {
    let attempts = 0;
    mockApi({
      [REFRESH]: () =>
        ++attempts === 1 ? apiError(401, "refresh_superseded") : json(200, session({}, "new")),
    });
    await expect(refreshSession()).resolves.toMatchObject({ access_token: "new" });
    expect(attempts).toBe(2);
  });
});

describe("requests", () => {
  it("doesn't try to refresh after a wrong password", async () => {
    const calls = mockApi({
      "POST /api/v1/auth/login": () => apiError(401, "invalid_credentials"),
    });
    const body = { email: "a@example.test", password: "wrong-password" };
    await expect(api.post("/api/v1/auth/login", { body })).rejects.toMatchObject({
      code: "invalid_credentials",
    });
    expect(calls).toHaveLength(1);
    expect(calls[0]?.body).toEqual(body);
  });

  it("returns undefined for 204", async () => {
    mockApi({ "POST /api/v1/auth/logout": () => new Response(null, { status: 204 }) });
    await expect(api.post("/api/v1/auth/logout")).resolves.toBeUndefined();
  });

  it("turns a non-JSON error page into a generic error", async () => {
    mockApi({ [ME]: () => new Response("<html>Bad gateway</html>", { status: 502 }) });
    const error: unknown = await api.get("/api/v1/auth/me").catch((e: unknown) => e);
    expect(error).toBeInstanceOf(ApiError);
    expect(error).toMatchObject({ status: 502, code: "internal_error" });
  });

  it("builds URLs from path and query, skipping empty filters", () => {
    const query = { q: "geel & ido", region: undefined, page: 2, delivery: false, sort: "" };
    expect(buildUrl("/listings/{id}", { path: { id: "a/b" }, query })).toBe(
      "/listings/a%2Fb?q=geel+%26+ido&page=2&delivery=false",
    );
  });
});
