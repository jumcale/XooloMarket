# Project status — 2026-12-29

Prompts 0–8 of [BUILD-PROMPTS.md](../BUILD-PROMPTS.md) are built. The app does everything in [SPEC.md](SPEC.md) as a **demo marketplace: payments are simulated and no real money moves.** It has not been deployed to a public server yet.

## What's done

- **Marketplace:** browse, search and filters; listing pages; a 7-step selling wizard with photos; offers with counter-offers; orders; demo payment; reviews; favorites; reports; notifications.
- **Transport:** public transporter profiles checked by admins, quotes, and step-by-step delivery tracking.
- **More:** asking-price statistics by region and species, buyer requests with matching listings, an admin area, and account settings with account deletion.
- **Everywhere:** Somali (default) and English, light and dark themes, phone-first at 412 px.
- **Operations:** production containers with automatic HTTPS, migrations on deploy, and a [deployment guide](../DEPLOY.md) with backup and restore.

## What's verified, and how

| Area | How |
|---|---|
| Business rules, permissions, money, simultaneous purchases | Backend tests against PostgreSQL (16 in CI, 19 on the development machine) |
| Screens, translations, action buttons | Frontend tests; a check that every text exists in both languages |
| A whole sale: register → list → offer → counter → accept → pay → transport → deliver → review | Four people in a real Chrome browser at 412×915, in Somali and in English |
| Guests see no orders, offers, phone numbers or exact locations, and get a 403 on `/admin` | A browser test that searches everything the server sends |
| Accessibility | Automated WCAG 2.2 A and AA checks (axe) of public pages, the main signed-in screens and sheets, in both themes and languages, plus keyboard tests |
| Security | See [SECURITY-AUDIT.md](SECURITY-AUDIT.md) |
| Production containers, backup and restore | The `production-stack` CI job. It can't run on the development machine, which has no Docker |

## Not verified

| What | Why, and what to do |
|---|---|
| WhatsApp messages | Never sent to Meta's real API: no credentials. Tested against a fake only. |
| AI writing assistant | Never called with a real key. Tested against a fake only; check the quality of its Somali. |
| Photos on S3 | Never used with a real bucket. The default (photos on the server) is tested. |
| Real certificates | Let's Encrypt needs a public domain. CI uses a self-signed certificate. |
| Somali text | Written by AI. **A native speaker must review it before launch.** |
| District list | Needs a check by somebody local. |
| Screen readers and real phones | Only automated checks and desktop Chrome so far. |
| Heavy traffic | No load test has been done. |

## Known limits

- **Payments are a demo.** There is no payment provider, refund or payout.
- **WhatsApp:** Meta delivers free text only within 24 hours of the person's last message. Others need approved templates, which aren't built.
- **Accounts:** no email or phone verification, and no password reset. Today a forgotten password needs a developer.
- **One server, one API process.** Rate limits are in memory and there is no failover.
- **Seed photos** are generated placeholders.

## Recommended next steps

1. Have a native speaker review `frontend/src/i18n/so.json`, and somebody local the district list.
2. Deploy to a test server with [DEPLOY.md](../DEPLOY.md), and practice a restore.
3. Add password reset. It needs an email or SMS provider.
4. Try it with a few real sellers and buyers on their own phones.
5. Turn on WhatsApp with real credentials, and get message templates approved.
6. Design real payments (ZAAD, eDahab) before writing any code; BUILD-PROMPTS.md has a prompt for it.
7. Get an independent security review before real money or many users are involved.
