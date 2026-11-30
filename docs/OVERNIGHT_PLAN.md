# Overnight plan: end-to-end customer, worker and admin application

> **Status (30 Nov 2026):** all five workstreams merged into PR #1 with their core scope done and tested.
> Remaining items are listed under "Next tasks" in `docs/DEVELOPMENT_TRACKER.md`.

**Date:** 29–30 November 2026 · **Integration branch:** `claude/nifty-galileo-y2qtx1` (PR #1)
**Out of scope tonight:** AI/LLM integrations (owner will add free APIs later), final visual redesign (owner will redo the UI once real photographs exist), real cloud provisioning (needs owner accounts and budget).
**Photos:** recoloured placeholder model photos remain the reference images until real photographs are uploaded.

## Principles applied

- **Modular monolith**: one FastAPI app, modules per domain (catalogue, workflow, inventory, enquiries, customers, CMS, settings), one PostgreSQL database. No microservices or extra infrastructure without measured need.
- **Server-side authorisation, deny by default** on every route. Roles: guest, customer, worker, admin. Never trust client-sent roles.
- **Additive, reversible migrations** (expand/contract). Every migration tested up, down and up again against existing rows.
- **Transactions and invariants in the database**: check constraints, unique keys, row locks or atomic conditional updates for stock. Inventory movements are immutable; corrections are compensating movements.
- **Idempotency** for every retryable write from a phone or browser (enquiries, uploads, stock operations).
- **Honest UI**: never claim a save or sync that did not happen; never show exact stock or unverifiable claims publicly.
- **Observability**: request IDs, structured logs, health and readiness probes.
- **12-factor configuration**: production refuses to start with development secrets, the auth emulator or the mock providers.
- **Tests with every behaviour**: unit, API integration against real PostgreSQL, migration tests, Playwright smoke tests.
- **Accessibility and mobile-first** for worker screens: touch targets, camera capture, progress, retry.

## Workstreams (parallel agents, one branch and one area each)

| ID | Workstream | Migration id | Test DB | Ports (API / web) |
|---|---|---|---|---|
| A | Customer accounts | `0004_customers` | `handlooms_test_a` | 8101 / 3101 |
| B | Inventory and warehouses | `0005_inventory` | `handlooms_test_b` | 8102 / 3102 |
| C | Worker portal (mobile-first) | none planned | `handlooms_test_c` | 8103 / 3103 |
| D | Live website: SEO, policies, CMS, settings | `0006_cms_settings` | `handlooms_test_d` | 8104 / 3104 |
| E | Production readiness and quality | none planned | `handlooms_test_e` | 8105 / 3105 |

Every migration is written with `down_revision = "0003"`; the integrator re-chains them (0004 → 0005 → 0006) when merging, then re-runs the migration round-trip.

### A. Customer accounts (master plan §5.4, §6, §7 roles)
- `customer` role; Firebase sign-in for customers (email/password, emulator locally); self-registration creates a customer record only (never staff).
- `customer_profiles` (name, phone, city, marketing consent with timestamp); `GET/PATCH /me/profile`.
- Wishlist sync: `GET/PUT /me/wishlist` (server list merged with the browser's list on sign-in).
- Enquiries created while signed in are linked to the customer; `GET /me/enquiries` shows only their own. Guest enquiries are never linked by unverified email/phone.
- Account deletion request (`POST /me/delete-request`) and data export (`GET /me/export`).
- Frontend: `/account` (sign in / register / profile / enquiries / privacy), header account icon. Guests keep full access.
- Tests: cross-customer access denied, staff/customer separation, wishlist merge, enquiry linking.

### B. Inventory and warehouses (master plan §5.5)
- `locations` (shop, warehouse; active flag), `inventory_balances` (variant-or-product × location, `on_hand ≥ 0`, unique key), `stock_movements` (immutable: receipt, sale_retail, sale_bulk, return, damage, adjustment, transfer_out, transfer_in; actor, reason, reference, idempotency key).
- Atomic movements with row locks; negative stock and duplicate requests rejected; concurrency test with parallel threads.
- Transfers: draft → dispatched (leaves source, in transit) → received (arrives at destination) or cancelled.
- Opening-stock reconciliation workflow (counts entered per location; no invented balances from old `stock_quantity`).
- CSV import: upload → preview (validation, duplicate SKUs, unknown locations) → explicit confirm.
- Derived public availability: available / limited / confirm availability / sold out, with an admin sold-out policy (show, hide, demote) stored as a setting.
- Worker stock actions for their assigned locations only; admin full access.
- Admin UI: locations, stock overview, movement history, transfers, import. Worker UI: record a sale or receipt at their location.

### C. Worker portal (master plan §7)
- Mobile-first submission flow: camera capture (`capture="environment"`), multi-photo upload with per-file progress, retry and cancel, client-side resize before upload, idempotent upload keys.
- Draft autosave to the server with a visible "saved at" time, and a local recovery copy when offline that is clearly marked "not yet saved".
- Reusable choices: "start from my last saree" (copy category, fabric, weave, prices), recent selections first, sensible defaults.
- Submissions list with status filters and clear feedback from reviewers; correct-and-resubmit flow.
- Assigned location selection stored per worker (backend field provided by B; C uses the API once merged, otherwise a stub flag).
- Accessibility and 360 px layout checks.

### D. Live website (master plan §6, §15, §16)
- SEO: per-page metadata, canonical URLs, `sitemap.xml` (published products and collections), `robots.txt` (block admin, account, wishlist), Open Graph images, Product structured data (no fake ratings).
- Policies: privacy, terms, enquiry and availability disclaimer; linked in the footer.
- Fabric and occasion collection pages; breadcrumbs on product pages; unavailable-product page for unpublished slugs.
- Business settings stored in the database (WhatsApp number, phone, email, address, hours, social links) with an admin screen; `/site` reads from it.
- Homepage CMS: safe section registry (visibility and order), announcement bar, banners and Instagram links managed by admins. No arbitrary HTML.

### E. Production readiness (master plan §9, §11, §12, §14)
- Settings validation: production refuses dev secrets, emulator, mock AI, wildcard CORS.
- Request IDs, structured JSON logs, `/ready` probe; rate limiting behind an interface (in-memory now, shared store later).
- Security headers including CSP on the frontend; upload limits documented.
- Storage interface with a cloud object-storage adapter (no credentials, tested with a fake).
- GitHub Actions CI: backend tests on PostgreSQL service, migration round-trip, frontend lint, typecheck, build.
- Playwright smoke suite (guest browse, enquiry, basket) runnable locally and in CI.
- Docs: `DEPLOYMENT_GUIDE.md`, `BACKUP_AND_RESTORE.md`, `SECURITY_REVIEW.md`, `ARCHITECTURE.md`, `API_DOCUMENTATION.md`, `TESTING_REPORT.md`.

## Integration order

E (infrastructure, no schema) → A → B → C → D, re-chaining migrations, running the full backend suite, frontend lint, typecheck and build after each merge, then pushing to PR #1. Results and anything unfinished are recorded in `docs/DEVELOPMENT_TRACKER.md`.
