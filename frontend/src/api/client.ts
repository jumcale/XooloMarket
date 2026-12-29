/**
 * Typed fetch wrapper for the XooloMarket API.
 *
 * - The access token lives in memory only (SPEC §3): never in localStorage, gone on reload.
 * - On a 401 it refreshes once, through the httpOnly cookie, and repeats the request once. If the
 *   refresh is refused, listeners are told the session ended.
 * - Refreshes never overlap: one shared promise per tab, and a Web Lock across tabs (PLAN A16).
 */
import type { components, paths } from "@/api/generated/schema";

export type Schemas = components["schemas"];

type Method = "get" | "post" | "put" | "patch" | "delete";
type Operation = { responses: unknown };

export type PathWith<M extends Method> = {
  [P in keyof paths]: paths[P][M] extends Operation ? P : never;
}[keyof paths];

type Op<P extends keyof paths, M extends Method> = Extract<paths[P][M], Operation>;
type Json<R> = R extends { content: { "application/json": infer J } } ? J : undefined;
type SuccessOf<R> = Json<R[Extract<keyof R, 200 | 201 | 204>]>;
export type Result<P extends keyof paths, M extends Method> = SuccessOf<Op<P, M>["responses"]>;

type BodyOf<O> = O extends {
  requestBody: { content: { "application/json": infer B } };
}
  ? { body: B }
  : { body?: undefined };
type ParamsOf<O> = O extends { parameters: { path: infer Path } }
  ? { path: Path }
  : { path?: undefined };
type QueryOf<O> = O extends { parameters: { query?: infer Q } } ? { query?: Q } : object;
export type Options<P extends keyof paths, M extends Method> = BodyOf<Op<P, M>> &
  ParamsOf<Op<P, M>> &
  QueryOf<Op<P, M>> & { signal?: AbortSignal };

/** Lets callers omit the options argument when nothing in it is required. */
type Args<O> = object extends O ? [options?: O] : [options: O];

export class ApiError extends Error {
  constructor(
    readonly status: number,
    /** Stable backend code (or `network_error`), translated by i18n/errors.ts. */
    readonly code: string,
    readonly details: Record<string, unknown> = {},
  ) {
    super(code);
    this.name = "ApiError";
  }
}

const CSRF_HEADERS = { "X-Requested-With": "xoolomarket" };
// A 401 from these means "wrong credentials" or "no session", never "the access token expired".
const NO_REFRESH = new Set(["/api/v1/auth/login", "/api/v1/auth/register", "/api/v1/auth/refresh"]);

let accessToken: string | null = null;
let refreshing: Promise<Schemas["TokenOut"] | null> | null = null;
const signedOutListeners = new Set<() => void>();

export function setAccessToken(token: string | null): void {
  accessToken = token;
}

/** Called when a session that was in use can no longer be refreshed. Returns an unsubscribe. */
export function onSignedOut(listener: () => void): () => void {
  signedOutListeners.add(listener);
  return () => signedOutListeners.delete(listener);
}

async function toError(response: Response): Promise<ApiError> {
  try {
    const body = (await response.json()) as {
      code?: unknown;
      details?: unknown;
    };
    if (typeof body.code === "string") {
      return new ApiError(
        response.status,
        body.code,
        (body.details ?? {}) as Record<string, unknown>,
      );
    }
  } catch {
    // Not our JSON envelope, e.g. an HTML page from a proxy.
  }
  return new ApiError(response.status, response.status >= 500 ? "internal_error" : "http_error");
}

async function send(url: string, init: RequestInit): Promise<Response> {
  try {
    return await fetch(url, { credentials: "same-origin", ...init });
  } catch (error) {
    if (error instanceof DOMException && error.name === "AbortError") throw error;
    throw new ApiError(0, "network_error");
  }
}

async function requestRefresh(): Promise<Schemas["TokenOut"] | null> {
  // The second attempt is only for `refresh_superseded`: another tab rotated the cookie first,
  // and the browser already holds its successor.
  for (let attempt = 0; attempt < 2; attempt++) {
    const response = await send("/api/v1/auth/refresh", {
      method: "POST",
      headers: CSRF_HEADERS,
    });
    if (response.ok) return (await response.json()) as Schemas["TokenOut"];
    const error = await toError(response);
    if (response.status !== 401) throw error; // server trouble: the session may still be fine
    if (error.code !== "refresh_superseded") return null;
  }
  return null;
}

/**
 * Get a new access token from the refresh cookie. Resolves to null when there is no valid session,
 * and rejects when the server couldn't be reached, which does not mean the user is signed out.
 */
export function refreshSession(): Promise<Schemas["TokenOut"] | null> {
  refreshing ??= (async () => {
    // Web Locks need a secure context; without them the server's grace window covers us.
    const locks = "locks" in navigator ? navigator.locks : undefined;
    const session = locks
      ? await locks.request("xm-refresh", requestRefresh)
      : await requestRefresh();
    accessToken = session?.access_token ?? null;
    return session;
  })().finally(() => {
    refreshing = null;
  });
  return refreshing;
}

interface RawOptions {
  path?: Record<string, unknown> | undefined;
  query?: Record<string, unknown> | undefined;
  body?: unknown;
  signal?: AbortSignal | undefined;
}

export function buildUrl(template: string, options: RawOptions = {}): string {
  const url = template.replace(/\{(\w+)\}/g, (_, name: string) =>
    encodeURIComponent(String(options.path?.[name])),
  );
  const query = new URLSearchParams();
  for (const [key, value] of Object.entries(options.query ?? {})) {
    // Unset filters (undefined, null, "") are left out of the URL.
    if (typeof value === "number" || typeof value === "boolean") query.set(key, String(value));
    else if (typeof value === "string" && value !== "") query.set(key, value);
  }
  const search = query.toString();
  return search ? `${url}?${search}` : url;
}

/** Run a request; if the access token has expired, refresh once and run it once more. */
async function withRefresh(attempt: (token: string | null) => Promise<Response>) {
  const usedToken = accessToken;
  const response = await attempt(usedToken);
  if (response.status !== 401 || usedToken === null) return response;
  // Another request may have refreshed while this one was in flight: then just use its token.
  const fresh =
    accessToken !== usedToken ? accessToken : ((await refreshSession())?.access_token ?? null);
  if (fresh !== null) return attempt(fresh);
  signedOutListeners.forEach((listener) => {
    listener();
  });
  return response;
}

async function request(method: Method, template: string, options: RawOptions = {}) {
  const url = buildUrl(template, options);

  const attempt = (token: string | null) => {
    const headers: Record<string, string> = { ...CSRF_HEADERS };
    if (token) headers.Authorization = `Bearer ${token}`;
    if (options.body !== undefined) headers["Content-Type"] = "application/json";
    return send(url, {
      method: method.toUpperCase(),
      headers,
      ...(options.body === undefined ? {} : { body: JSON.stringify(options.body) }),
      ...(options.signal ? { signal: options.signal } : {}),
    });
  };

  const response = NO_REFRESH.has(template)
    ? await attempt(accessToken)
    : await withRefresh(attempt);
  if (!response.ok) throw await toError(response);
  return response.status === 204 ? undefined : ((await response.json()) as unknown);
}

function method<M extends Method>(name: M) {
  return <P extends PathWith<M>>(
    path: P,
    ...[options]: Args<Options<P, M>>
  ): Promise<Result<P, M>> => request(name, path, options as RawOptions) as Promise<Result<P, M>>;
}

export const api = {
  get: method("get"),
  post: method("post"),
  put: method("put"),
  patch: method("patch"),
  delete: method("delete"),
};

/** One upload attempt. XMLHttpRequest, because fetch can't report upload progress. */
function sendPhoto(file: File, token: string | null, onProgress: (percent: number) => void) {
  return new Promise<Response>((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    xhr.open("POST", "/api/v1/uploads/images");
    if (token) xhr.setRequestHeader("Authorization", `Bearer ${token}`);
    xhr.upload.onprogress = (event) => {
      if (event.lengthComputable) onProgress(Math.round((event.loaded / event.total) * 100));
    };
    xhr.onload = () => {
      resolve(new Response(xhr.responseText, { status: xhr.status }));
    };
    xhr.onerror = () => {
      reject(new ApiError(0, "network_error"));
    };
    const body = new FormData();
    body.append("file", file);
    xhr.send(body);
  });
}

export async function uploadPhoto(
  file: File,
  onProgress: (percent: number) => void,
): Promise<Schemas["UploadOut"]> {
  const response = await withRefresh((token) => sendPhoto(file, token, onProgress));
  if (!response.ok) throw await toError(response);
  return (await response.json()) as Schemas["UploadOut"];
}
