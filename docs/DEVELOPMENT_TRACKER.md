# Development tracker

Every agent updates this file after each completed module. Newest entries go at the top of the log.

## Active work (claim an area before starting)

| Agent | Branch | Area / files | Started |
|---|---|---|---|
| (none) | | Overnight run paused 2026-11-29 21:05 UTC; see `docs/paused-work/README.md` | |

## Phase status

| Phase | Status |
|---|---|
| 1. Audit and V0.1 reconciliation | Done |
| 2. Database foundation | Not started |
| 3. Customer catalogue and freshness | V0.1 done; fabric/occasion pages, policies, SEO pending |
| 4. Worker/admin publishing | Existing, verified by tests |
| 5. Wholesale, customer auth, basket | Enquiries, wholesale and basket done; customer accounts pending |
| 6. Inventory and warehouses | Not started |
| 7. Homepage CMS and Instagram | Not started |
| 8. Premium UI redesign | Not started |
| 9. AI photography | Existing mock and adapter; cost tracking missing |
| 10. WhatsApp and MCP | Not started |
| 11. Security, performance, tests | Not started |
| 12. Production infrastructure | Not started (blocked on owner decisions) |
| 13. Documentation and handover | Ongoing |

## Next task

**Phase 5 remainder – optional customer accounts.** Add a `customer` role and `customer_profiles`
(backend currently returns 403 `not_staff` for any non-staff Firebase token), synced wishlist
(`GET/PUT /me/wishlist`) and own enquiry history. Never link guest enquiries by unverified phone/email.
Then Phase 6 (inventory locations, movements, transfers).

## Log

### 2026-11-30 · Claude agent E · Production readiness (partial, branch `ws/e-platform`)

- Done: production/staging start-up checks (`app/core/config.py`, `python -m app.core.config`), `AI_PROVIDER=disabled`;
  request IDs, JSON logs with redaction, access log, `GET /ready` (`app/core/observability.py`, `readiness.py`);
  rate limiter behind `RateLimitBackend` with `TRUSTED_PROXY_HOPS` (`app/core/ratelimit.py`); storage interface with a
  Cloud Storage backend (`app/core/storage.py`, `STORAGE_BACKEND=gcs`); frontend CSP with per-request nonce
  (`frontend/src/proxy.ts`, `src/lib/security-headers.ts`), Permissions-Policy, HSTS over HTTPS in production;
  root layout now renders per request (needed for nonces).
- Tests: backend 143 passed (75 new). Frontend lint and typecheck pass; build not run. Browser check (dev server,
  Chromium): no CSP violations on `/`, a product page, `/sarees`, `/wishlist`.
- Not done: GitHub Actions CI, Playwright suite, container hardening (non-root/HEALTHCHECK already existed;
  entrypoint still seeds and migrates unconditionally), deployment/backup/security/architecture docs.

### 2026-11-30 · Claude agent C · Worker portal (branch `ws/c-worker`)

- Migration `0007_upload_keys` (down_revision `0003`, integrator re-chains): `product_images.upload_key`
  (unique per product), `products.idempotency_key`. Round trip tested.
- API: `POST /worker/submissions/{id}/images/upload` (one photo, `Idempotency-Key`, 201 new / 200 replay,
  409 `upload_key_reused` / `duplicate_image`); idempotent draft create; PUT `expected_updated_at` with row
  lock → 409 `edit_conflict`; `completeness` on staff views; `/worker/summary`, `/worker/last-saree`,
  recent choices in `/worker/options`; list tabs, reviewer feedback, newest activity first.
- UI: `frontend/src/components/worker/*` (mobile editor with autosave + local recovery copy + conflict
  handling, camera/gallery uploader with client resize, per-file progress/cancel/retry, submissions list).
- Tests: backend 85 passed (17 new in `tests/test_worker_portal.py`); frontend lint + typecheck pass.
  Not run: `npm run build`, browser checks (no Firebase emulator here).
- Next: browser-test on a real phone; optional IndexedDB persistence of queued photos; location selection once B merges.

### 2026-11-30 · Claude agent A · Customer accounts (branch `ws/a-customers`)

- Migration `0004_customers` (down_revision `0003`, re-chain on merge): `customers`, `customer_profiles`,
  `customer_wishlist_items`, `customer_deletion_requests`, nullable `enquiries.customer_id`. Round trip tested on seeded data.
- Customers are a separate principal (`app/core/customer_auth.py`), auto-provisioned on first sign-in; staff auth unchanged.
- API: `/me/profile`, `/me/wishlist` (merge PUT, DELETE one), `/me/enquiries`, `/me/export`, `/me/delete-request`;
  `/admin/customers` + mark deletion handled. Signed-in enquiries are linked; guests never linked by email/phone.
- Frontend: `/account` (sign in/register, profile, enquiries, privacy; noindex), header account icon, wishlist sync,
  admin Customers page. Firebase SDK loaded only for signed-in customers; separate named Firebase app from staff.
- Tests: backend 84 passed (16 new in `tests/test_customers.py`). Frontend lint and typecheck pass; build not run.
- Not tried in a browser (no Firebase emulator here). Firebase email/password sign-up must be enabled in production.

### 2026-11-29 · Claude · Overnight run started and paused

- 20:5x UTC: plan committed (`docs/OVERNIGHT_PLAN.md`, commit `540654a`); five parallel workstreams started in separate
  git worktrees: A customer accounts, B inventory, C worker portal, D live website/CMS, E production readiness.
- ~21:05 UTC: stopped at the owner's request (the account was being handed to someone else). Also cancelled the scheduled
  PR check-in and unsubscribed this session from PR #1 activity, so nothing runs in the background.
- No workstream had committed. Their unfinished edits (about 3,100 lines, backend models, migrations and services only; no routes,
  frontend or tests) are saved as patches in `docs/paused-work/` with a README on how to resume.
- **Next:** when the owner says "run", restart the workstreams from `docs/OVERNIGHT_PLAN.md`, reusing the patches after review.

### 2026-11-29 · Claude · Reference study, 3D showroom, sample photos

- `docs/REVERSE_ENGINEERING.md`: study of indianhandloomsandtextile.com.
- 3D showroom hero (`frontend/src/components/shop/ShowroomHero.tsx`), floating pill header, homepage reordered,
  ivory/maroon/gold palette.
- Sample photos: five owner-supplied placeholder images in `backend/app/sample_photos/`, cleaned and recoloured
  per product by the seeder. **Replace with the shop's own photographs before launch.**
- Fix: seeder created enquiries without the new `reference` column (crashed on `--reset`); `tests/test_seed.py` added.
- Tests: backend 68 passed; frontend lint and typecheck pass.

### 2026-11-29 · Claude · V0.1 freshness and Phase 5 enquiries

- Commits `20c208f`, `5143cfd`: migration 0002 (`media_published_at`, `product_images.approved_at`),
  `whats_new` / `recently_updated` sorts, `photos_updated` filter, What's New + Recently Updated Photos on the homepage,
  compact mobile hero, exact stock hidden publicly, last approved photo can't be hidden, DB and fetch timeouts,
  loading skeletons, Compose ports on 127.0.0.1.
- Commit `fe40bbc` + frontend commit: migration 0003 (enquiry reference, idempotency key, retail/wholesale,
  quantities, quote amount/validity, statuses initiated/new/contacted/quoted/converted/closed/spam),
  basket with quantities and wholesale toggle, admin enquiry search/filters/quotes.
- Tests: backend 67 passed (50 existing + 8 freshness + 9 enquiries). Frontend lint, typecheck and build pass.
  Migrations 0002 and 0003 checked against pre-existing rows, including downgrade and re-upgrade.
  Browser-checked: homepage at 393 px and 1366 px; wholesale basket submission and idempotent replay.
- Not done: Playwright suite in the repo, Docker Compose run, automated timeout test.
- Pushed to `origin/claude/nifty-galileo-y2qtx1` after the Claude GitHub App was given access to the repository.

### 2026-11-29 · Claude · Phase 1 audit

- Added `AGENTS.md` (shared rules for Codex and Claude), root `CLAUDE.md` (imports `AGENTS.md`), `docs/EXISTING_APPLICATION_AUDIT.md`, `docs/GAP_ANALYSIS.md` and this tracker.
- Baseline: 50/50 backend tests pass; frontend lint, typecheck and build pass.
- Finding: V0.1 changes are **not** in the repository; implementing them next.
