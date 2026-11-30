# Gap analysis: master plan vs. code

Statuses: **Verified** (implemented and covered by a passing test or build) · **Unverified** (code exists, not tested) · **Partial** · **Missing** · **Blocked** (external dependency) · **Future**.

Last updated: 30 November 2026. Update the status in the same PR that changes it.

| # | Master plan item | Status | Evidence / next action |
|---|---|---|---|
| 2 | R0 local baseline reproduced | Partial | Tests and build pass; Docker run not verified in CI environment |
| 3 | Gap assessment | Verified | `docs/EXISTING_APPLICATION_AUDIT.md`, this file |
| 5.1 | Worker → admin → publish workflow | Verified | `tests/test_workflow.py` |
| 5.1 | Pending revisions of published products kept private | Missing | Still edited in place by admins; needs a revision table |
| 5.1 | Public cache invalidation after publish | Verified (trivial) | Storefront renders with `no-store`; revisit when caching is added |
| 5.2 | `published_at` freshness ordering | Verified | `SORTS["newest"]` with id tie-break |
| 5.2 | `media_published_at` and Recently Updated Photos | Verified (this branch) | Migration 0002, `tests/test_freshness.py` |
| 5.2 | Price/stock edits do not reorder | Verified (this branch) | `test_price_stock_description_edits_do_not_reorder` |
| 5.3 | Public retail price, decimal money | Verified | `Numeric(10,2)` |
| 5.3 | Wholesale quantity enquiry, private quote, validity | Verified (this branch) | Migration 0003, `tests/test_enquiries.py`; quantity tiers not built |
| 5.4 | Individual WhatsApp enquiry recorded first | Verified | `test_media_ai_enquiries.py` |
| 5.4 | Multi-product basket | Verified | `/wishlist` basket with quantities; synced to the account when signed in |
| 5.4 | Enquiry reference, idempotency, extended statuses | Verified (this branch) | `tests/test_enquiries.py` |
| 5.4 | Rate limit + honeypot | Verified | In-process only; distributed limit needed when scaling |
| 5.5 | Locations, balances, immutable movements, transfers | Verified (backend) | `tests/test_inventory.py` incl. concurrency; admin/worker screens pending |
| 5.5 | Customer availability states (Available / Limited / Confirm / Sold out) | Verified | Derived from stock records; no counts public |
| 5.5 | Hide exact stock from customers | Verified (this branch) | `test_public_detail_hides_exact_stock` |
| 5.5 | Sold-out display policy (show/hide/demote) | Verified (API) | Admin setting `sold_out_policy`; admin screen pending |
| 6 | Homepage: What's New near top, compact mobile hero | Verified (this branch) | Screenshots at 393 px and 1366 px; no horizontal overflow |
| 6 | Catalogue filters, pagination, stable URLs | Verified | `test_products.py`, build |
| 6 | Weave/fabric/occasion collections | Implemented, unverified in E2E | `/collections/*`, `/fabrics/*`, `/occasions/*` |
| 6 | Product page gallery, variants, share, enquiry | Unverified | Exists in UI; no E2E |
| 6 | Optional customer account, synced wishlist, enquiry history | Verified (backend) | `tests/test_customers.py`; sign-in not browser-tested (no emulator) |
| 6 | Policies pages (privacy, terms) | Implemented | `/privacy`, `/terms`, `/enquiry-policy`; text needs owner/legal review |
| 6 | Instagram / social section | Verified (API) | Admin-managed links rendered as cards; admin screen pending |
| 7 | Worker portal (drafts, upload, submit, feedback) | Verified | Tests; mobile UX unverified |
| 7 | Worker location selection / stock actions | Verified (API) | `/worker/inventory/*`; worker stock screen pending |
| 7 | Admin review, publish, archive, photos, catalogue, users, enquiries, audit | Verified | Tests |
| 7 | Admin homepage CMS, banners, reels | Verified (API) | `/admin/homepage/*`; admin screen pending |
| 7 | Business settings | Verified (API) | `/admin/settings`; admin screen pending |
| 8 | Unique SKU / slug / FK constraints | Verified | Migration 0001 |
| 8 | Public projection excludes private data | Verified (this branch) | Stock quantity removed; quotes and notes are admin-only |
| 8 | `/health`, `/ready` | Verified | `/ready` checks database and migration head |
| 9 | Cloud hosting, domain, HTTPS | Blocked | Owner must authorise account, budget, domain |
| 9 | Storage abstraction for object storage | Verified | Local + Cloud Storage backends (`STORAGE_BACKEND`), fake-client tests |
| 10 | Thumbnails, EXIF stripping, content validation | Verified | `test_media_ai_enquiries.py` |
| 10 | Responsive image sizes (srcset), WebP/AVIF | Missing | |
| 11 | Server-side authorization, MFA, no self-approval | Verified | `test_security.py`, `test_workflow.py` |
| 11 | Security headers | Verified | CSP with per-request nonces, HSTS in production, Permissions-Policy |
| 11 | API timeouts | Implemented, unverified | DB connect/statement timeouts; frontend fetch timeouts. No automated timeout test |
| 11 | Production start-up safety checks | Verified | Refuses dev secrets, emulator, mock AI, unsafe CORS in production |
| 11 | Local services bound to localhost | Implemented, unverified | `docker-compose.yml`; YAML validated, Docker not run here |
| 11 | Backups / restore drill | Blocked | Needs managed DB |
| 12 | CI pipeline | Missing | Next task |
| 14 | Playwright E2E | Missing | |
| 15 | Sitemap, robots, canonical, structured data | Partial | Sitemap feed API, canonical + BreadcrumbList on collection pages; `sitemap.ts`, `robots.ts`, Product JSON-LD pending |
| 17 | AI durable jobs, approval, labelling | Partial | DB-backed state, in-process runner; no cost tracking/budget |
| 17 | WhatsApp Business agent, MCP tools | Future / Blocked | Credentials needed |
| 18 | Online checkout | Future | Separate commerce phase |
