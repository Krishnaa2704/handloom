# Existing application audit

**Date:** 29 November 2026 · **Commit audited:** `ab6bf0f` (main) · **Auditor:** Claude (branch `claude/nifty-galileo-y2qtx1`)

## Baseline verification (actually executed)

| Check | Result |
|---|---|
| Backend `python -m pytest -q` (PostgreSQL 16, `handlooms_test`) | **50 passed**, 0 failed |
| Frontend `npm run lint` | Passed |
| Frontend `npx next typegen && npx tsc --noEmit` | Passed (`tsc` alone shows false `PageProps` errors) |
| Frontend `npm run build` | Passed, 23 routes |
| `docker compose up` | **Not run**: no Docker daemon in the audit environment |
| Playwright E2E | None exist |

## Git state

Three commits: the initial baseline, GitHub's initial commit and a merge. **The V0.1 milestone changes are not in the repository**: there is no `media_published_at` column, no What's New or Recently Updated section, the public product detail exposes `stock_quantity`, and Compose publishes every port on all interfaces.

## Backend

- **Models** (`backend/app/models/`): users/roles (admin, worker), categories (used as "weaves"), materials (fabrics), colours, tags, products (single table with workflow timestamps), product_images (original or AI, pending/approved/rejected), product_variants (own SKU, price override, availability), product_reviews (workflow history), enquiries + enquiry_items (price snapshot), newsletter subscribers, AI jobs/outputs, audit_logs.
- **One migration** `0001_initial_schema`, which preserves a legacy prototype `products` table by renaming it.
- **Workflow** (`services/workflow.py`): draft → submitted → under_review → approved → published, plus changes_requested, rejected and archived. No self-approval. Completeness checks before submit, approve and publish. Every transition is logged.
- **Auth** (`core/security.py`): Firebase ID token verification, staff must exist and be active, admin-only access requires a second factor. **There is no customer role**: any non-staff token gets 403.
- **Media** (`core/storage.py`, `services/images.py`): images are decoded and re-encoded (EXIF stripped), with random keys, checksum duplicate detection and a 20-photo limit. Private images are served through signed URLs. Storage is local disk only, with no cloud adapter.
- **Inventory**: only `products.stock_quantity` and an `availability` enum. No locations, balances, movements or transfers.
- **Enquiries**: form or WhatsApp, multi-item, with a WhatsApp link built after the lead is stored. Reference is `ENQ-<id>`. No idempotency key, no wholesale quantities, statuses limited to new/contacted/closed.
- **Rate limiting**: in-process, per IP, so it does not work across multiple instances.
- **AI**: provider interface with mock and HTTP adapters; jobs run in-process threads with a DB state machine and recovery on restart. Daily per-user limit, no cost tracking.

## Frontend

- Storefront: home, all sarees (filters/sort/pagination in URL), collections, product detail, search, wishlist (localStorage), about, contact.
- Staff console: dashboard, review queue, products, editor, submissions (worker), catalogue options, users, enquiries, AI review, activity log, login, MFA.
- Server fetches use `cache: "no-store"` with **no timeout**.

## Infrastructure

- `docker-compose.yml`: Postgres 15, Firebase emulator, backend, frontend, all ports bound to `0.0.0.0`, development secrets inline.
- No CI workflows, no production configuration, no cloud definitions.

## Risks found

1. Exact stock quantity is visible on public product pages ("only N left").
2. An admin can hide (reject) the last approved photo of a published product through `PATCH /admin/images/{id}`. Deletion is protected, but hiding is not.
3. Database, emulator and API ports are reachable from the local network when Compose runs.
4. A slow or hung backend makes storefront server renders hang, because there is no fetch timeout.
5. Duplicate form submissions create duplicate enquiries.
