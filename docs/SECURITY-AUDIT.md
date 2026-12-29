# Security audit — 2026-12-29

## Found and fixed

| # | Severity | Finding | Fix | Test |
|---|---|---|---|---|
| 1 | **High** | Unhandled database errors were logged whole. SQLAlchemy and PostgreSQL quote the row, so an email, phone number or password hash could reach the log (CLAUDE.md rule 10). | The log formatter writes the exception's type and location, never its message. It covers every logger, including uvicorn's. In production PostgreSQL logs no error details or failed statements. | `test_security.py` |
| 2 | Medium | `MAX_JSON_BODY_BYTES` and `MAX_UPLOAD_BYTES` were settings that nothing enforced, so a request body could be any size. | Middleware returns 413 from `Content-Length`, or part-way through a chunked body. JSON: 1 MB. Images: 8 MB (a fixed limit; the unused setting is gone). | `test_security.py` |
| 3 | Medium | Failed AI calls are refunded to the daily quota, so a client could retry against the paid API without end. | 10 calls a minute per user, on top of 20 a day. | `test_insights.py` |
| 4 | Medium | Image uploads had no rate limit, and decoding is the most expensive thing the API does. | 100 an hour per user. | `test_security.py` |
| 5 | Low | No security headers on API responses. | CSP, `nosniff`, `X-Frame-Options`, `Referrer-Policy`, `Permissions-Policy`, `no-store`; HSTS in production. Caddy sets the page's own policy. | `test_security.py`, and the browser tests run under the production CSP |
| 6 | Low | Pillow would try any of its decoders on an upload that passed the first-bytes check. | Only the JPEG, PNG and WebP decoders are allowed. | `test_security.py` |

## Checked, nothing found

- **Contact data.** `tests/test_contact_audit.py` calls every GET endpoint as guest, seller, buyer, transporter, outsider and admin, in all 10 delivery states, and searches the responses for the seller's phone and exact location. They appear only where SPEC §4 allows. A second test fails if any other response model gains a phone or location field.
- **Guests.** `e2e/guest-privacy.spec.ts` browses as a signed-out visitor and searches everything the server sends for a real order's number, amount, message, phone and location. Private pages ask for a sign-in, private endpoints answer 401 and `/admin` shows a 403.
- **Rate limits that already existed:** sign-in (5 a minute per address and email), sign-up (10 an hour per address), offers (20 an hour per user).
- **Secrets.** None in the repository. Production refuses to start with a weak `JWT_SECRET` or insecure cookies.

## Dependencies

**npm audit:** 0 vulnerabilities.

**pip-audit:** 1 advisory, accepted.

| Package | Advisory | Why it's accepted |
|---|---|---|
| Pillow 13.0.0 | CVE-2026-137940 (GHSA-rr9w-vmjp-9cg9), moderate: `ImageMath` can crash on a crafted TIFF | No fixed release exists yet. The app never uses `ImageMath`, and can't open a TIFF (fix 6). Upgrade when a release after 13.0.0 appears. |

Run them again before each release:

```bash
cd frontend && npm audit
cd backend && pip freeze --exclude-editable > /tmp/req.txt && pipx run pip-audit -r /tmp/req.txt --no-deps --disable-pip
```

## Known limits

- Email addresses and phone numbers are not verified, and there is no password reset yet.
- Rate limits are in memory, so they reset when the API restarts. Several people behind one mobile-network address share the sign-up limit.
- Uploaded photos have unguessable addresses, but anyone with the link can open them, including photos of draft listings.
- Styles may be inline (`style-src 'unsafe-inline'`), which charts and toasts need. Scripts may not.
- Python packages are pinned, but their own dependencies are not, so two builds can differ slightly.
- This was a self-review with automated tests, not an independent penetration test.
