/** Build and read the `?next=` return URL used around login. */

export function loginPath(from: { pathname: string; search?: string }): string {
  const next = `${from.pathname}${from.search ?? ""}`;
  return next === "/" ? "/login" : `/login?next=${encodeURIComponent(next)}`;
}

/** Only same-site paths are followed, so a crafted link can't send someone to another site. */
export function safeNext(value: string | null): string {
  if (!value || !value.startsWith("/") || /^\/[/\\]/.test(value)) return "/";
  return /^\/(login|register)(\?|$)/.test(value) ? "/" : value;
}
