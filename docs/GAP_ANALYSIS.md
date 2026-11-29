# Gap analysis: master plan vs. code

Statuses: **Verified** (implemented and covered by a passing test or build) · **Unverified** (code exists, not tested) · **Partial** · **Missing** · **Blocked** (external dependency) · **Future**.

Last updated: 29 November 2026. Update the status in the same PR that changes it.

| # | Master plan item | Status | Evidence / next action |
|---|---|---|---|
| 2 | R0 local baseline reproduced | Partial | Tests and build pass; Docker run not verified in CI environment |
| 3 | Gap assessment | Verified | `docs/EXISTING_APPLICATION_AUDIT.md`, this file |
| 5.1 | Worker → admin → publish workflow | Verified | `tests/test_workflow.py` |
| 5.1 | Pending revisions of published products kept private | Missing | Admin edits published products in place; workers cannot edit published products. Needs a revision table |
| 5.1 | Public cache invalidation after publish | Verified (trivial) | Storefront renders with `no-store`; revisit when caching is added |
| 5.2 | `published_at` freshness ordering | Verified | `SORTS["newest"]` with id tie-break |
| 5.2 | `media_published_at` and Recently Updated Photos | Verified (this branch) | Migration 0002, `tests/test_freshness.py` |
| 5.2 | Price/stock edits do not reorder | Verified (this branch) | `test_price_stock_description_edits_do_not_reorder` |
| 5.3 | Public retail price, decimal money | Verified | `Numeric(10,2)` |
| 5.3 | Wholesale quantity enquiry, private quote, validity | Verified (this branch) | Migration 0003, `tests/test_enquiries.py`; quantity tiers not built |
| 5.4 | Individual WhatsApp enquiry recorded first | Verified | `test_media_ai_enquiries.py` |
| 5.4 | Multi-product basket | Verified (this branch) | `/wishlist` with quantities and wholesale toggle; browser-tested, no automated E2E yet |
| 5.4 | Enquiry reference, idempotency, extended statuses | Verified (this branch) | `tests/test_enquiries.py` |
| 5.4 | Rate limit + honeypot | Verified | In-process only; distributed limit needed when scaling |
| 5.5 | Locations, balances, immutable movements, transfers | Missing | Phase 6 |
| 5.5 | Customer availability states (Available / Limited / Confirm / Sold out) | Partial | `in_stock / made_to_order / out_of_stock` |
| 5.5 | Hide exact stock from customers | Verified (this branch) | `test_public_detail_hides_exact_stock` |
| 5.5 | Sold-out display policy (show/hide/demote) | Missing | Business settings |
| 6 | Homepage: What's New near top, compact mobile hero | Verified (this branch) | Screenshots at 393 px and 1366 px; no horizontal overflow |
| 6 | Catalogue filters, pagination, stable URLs | Verified | `test_products.py`, build |
| 6 | Weave/fabric/occasion collections | Partial | Weave (category) pages exist; fabric/occasion only as filters |
| 6 | Product page gallery, variants, share, enquiry | Unverified | Exists in UI; no E2E |
| 6 | Optional customer account, synced wishlist, enquiry history | Missing | Needs customer role in backend |
| 6 | Policies pages (privacy, terms) | Missing | |
| 6 | Instagram / social section | Missing | Phase 7 CMS |
| 7 | Worker portal (drafts, upload, submit, feedback) | Verified | Tests; mobile UX unverified |
| 7 | Worker location selection / stock actions | Missing | Depends on Phase 6 |
| 7 | Admin review, publish, archive, photos, catalogue, users, enquiries, audit | Verified | Tests |
| 7 | Admin homepage CMS, banners, reels | Missing | Phase 7 |
| 7 | Business settings | Missing | |
| 8 | Unique SKU / slug / FK constraints | Verified | Migration 0001 |
| 8 | Public projection excludes private data | Verified (this branch) | Stock quantity removed; quotes and notes are admin-only |
| 8 | `/health` | Verified | `/ready` missing |
| 9 | Cloud hosting, domain, HTTPS | Blocked | Owner must authorise account, budget, domain |
| 9 | Storage abstraction for object storage | Partial | `LocalStorage` only |
| 10 | Thumbnails, EXIF stripping, content validation | Verified | `test_media_ai_enquiries.py` |
| 10 | Responsive image sizes (srcset), WebP/AVIF | Missing | |
| 11 | Server-side authorization, MFA, no self-approval | Verified | `test_security.py`, `test_workflow.py` |
| 11 | Security headers | Partial | No CSP |
| 11 | API timeouts | Implemented, unverified | DB connect/statement timeouts; frontend fetch timeouts. No automated timeout test |
| 11 | Local services bound to localhost | Implemented, unverified | `docker-compose.yml`; YAML validated, Docker not run here |
| 11 | Backups / restore drill | Blocked | Needs managed DB |
| 12 | CI pipeline | Missing | Phase 11/12 |
| 14 | Playwright E2E | Missing | |
| 15 | Sitemap, robots, canonical, structured data | Missing | |
| 17 | AI durable jobs, approval, labelling | Partial | DB-backed state, in-process runner; no cost tracking/budget |
| 17 | WhatsApp Business agent, MCP tools | Future / Blocked | Credentials needed |
| 18 | Online checkout | Future | Separate commerce phase |
