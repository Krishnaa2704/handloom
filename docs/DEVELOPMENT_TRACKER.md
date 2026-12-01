# Development tracker

Every agent updates this file after each completed module. Newest entries go at the top of the log.

## Active work (claim an area before starting)

| Agent | Branch | Area / files | Started |
|---|---|---|---|
| (none) | | Live-readiness packages F, G, H, I merged into PR #1 on 2026-11-30 | |

## Phase status

| Phase | Status |
|---|---|
| 1. Audit and V0.1 reconciliation | Done |
| 2. Database foundation | Done: migrations 0001–0008 chained, round trips and `alembic check` in CI |
| 3. Customer catalogue and freshness | Done, incl. sitemap, robots, Product/Breadcrumb JSON-LD, real 404/410 |
| 4. Worker/admin publishing | Done: mobile worker portal |
| 5. Wholesale, customer auth, basket | Done |
| 6. Inventory and warehouses | Done: backend + admin and worker stock screens (browser-tested with the auth emulator) |
| 7. Homepage CMS and Instagram | Done: API + admin Settings and Homepage screens |
| 8. Premium UI redesign | Deferred: owner will redesign once real photographs exist |
| 9. AI photography | Deferred by owner; `AI_PROVIDER=disabled` in production; private originals can be kept for later |
| 10. WhatsApp and MCP | Deferred by owner |
| 11. Security, performance, tests | Done for pilot: production checks, CSP, request IDs, 300 backend tests, 14 frontend unit tests, 16 Playwright tests |
| 12. Production infrastructure | Code ready: Cloudflare Workers build, Render blueprint, Neon, Cloudinary, CI; **accounts and go-live pending (owner)** |
| 13. Documentation and handover | Deployment, backup/restore, live-readiness plan updated |

## Next tasks (in priority order)

1. **Owner: create accounts and go live** following `docs/DEPLOYMENT_GUIDE.md` (Neon, Cloudinary, Firebase on Spark
   with Identity Platform and `python -m app.auth_setup enable-totp`, Render, Cloudflare). Never put secrets in GitHub.
2. **Verify on the real services**: Cloudinary authenticated delivery on the free plan, Neon connection, Firebase
   authenticator-app two-step login (enrol, sign in, reset), `TRUSTED_PROXY_HOPS`, Cloudflare Worker CPU limits (error 1102 means Workers Paid is needed).
3. **Pilot** with 50–100 listings, the admin and 3–5 workers on real phones and slow networks; log every issue here.
4. Replace placeholder sample photos; review policy texts (`frontend/src/content/policies.ts`, then
   `POLICIES_REVIEWED=true`).
5. Review the 14 npm audit warnings reported after the Next.js 16.4 upgrade.
6. Later: premium UI redesign with real photos; AI photography and WhatsApp integrations (owner will choose providers).

## Log

### 2026-12-01 · Claude (integrator) · Live pilot deployment with the owner

- **Live:** Neon (Singapore), Cloudinary (free), Firebase `handloom-fdd19` on Spark with Identity Platform and TOTP
  enabled, Render `handlooms-api-vxb8.onrender.com` (`/ready`: migrations current), Cloudflare
  `handlooms-web.swarnagirihandlooms.workers.dev`. First admin created with `app.create_admin`; admin signed in.
- **Real-world gaps found and fixed:** (1) CI red on GitHub: PostgreSQL 17 client tools vs a 16 server broke the restore
  script, now version-tolerant and CI on PostgreSQL 17; (2) Render rejected a quoted/`psql`-prefixed Neon string: quotes
  stripped, clearer error; (3) Windows: PowerShell blocks `npm.ps1` (use `npm.cmd`), `next build` crashed with status 134
  until `NODE_OPTIONS=--max-old-space-size=4096`; (4) local `backend/.env` emulator settings hijacked the owner CLIs:
  move it aside while running them; (5) sign-in looped on `/api/auth/me` 401 because Render's `FIREBASE_PROJECT_ID` did
  not match the project; the API now refuses to start when it differs from the service account's `project_id`.
- **Next:** owner enrols TOTP (+ backup authenticator), adds first sarees and a worker, runs the smoke checklist on a
  phone; merge PR #3; document the Windows notes in the deployment guide.

### 2026-12-01 · Claude agent J · Zero-cost authentication: authenticator-app two-step login (branch `ws/j-auth`)

- Implements `docs/AUTHENTICATION.md`: Firebase Authentication with Identity Platform on Spark, TOTP two-step login
  (mandatory for admins, recommended for workers, optional for customers), email verification, password reset,
  recovery (second authenticator, admin reset, owner CLI). SMS/reCAPTCHA path removed.
- Backend: `app/core/identity_toolkit.py`, `app/auth_setup.py`, `app/reset_mfa.py`, `POST /admin/users/{id}/reset-mfa`,
  `/auth/me` `email_verified` + `mfa_enrolled`, admin routes need a verified email; tests `tests/test_auth_mfa.py`
  (conftest `FakeVerifier` now issues verified, `totp` tokens; `+unverified` flag).
- Frontend: `src/lib/two-step.ts`, `src/components/auth/*`, `/admin/login`, `/admin/mfa`, worker banner, Staff page
  reset button, customer sign-in TOTP step, verify-email panel, `/account/security`; `qrcode` dependency.
- Local development runs with `REQUIRE_ADMIN_MFA=false` (the emulator has no TOTP); production keeps `true`, no waiver.
- Docs: `AUTHENTICATION.md` (implementation, what was verified), `DEPLOYMENT_GUIDE.md` step 3/4/6, README, `render.yaml`.
- Verified: backend suite, frontend lint/typecheck/build/unit tests, emulator browser checks; TOTP itself only with
  mocked Firebase responses. **Blocker for go-live:** run `python -m app.auth_setup enable-totp` on the real project and
  check real enrolment/sign-in once (cannot be done locally).

### 2026-11-30 · Claude (integrator) · Live-readiness packages merged

- Merged I (sitemap/robots/JSON-LD, real 404/410, Playwright suite), F (WebP pipeline, Cloudinary, orphan cleanup,
  Neon settings, backups), G (Cloudflare Workers build with Next.js 16.4.6, cold-start retry UX, Render blueprint, CI,
  `create_admin`), H (staff stock, settings and homepage screens; worker stock page).
- Integration: lockfile regenerated with both the Next.js upgrade and `@playwright/test`; WebP encoder effort made
  configurable (`IMAGE_WEBP_METHOD`, default 4: ~4% larger files for noticeably less CPU on free hosting).
- Owner decision: admin keeps SMS two-step login; Firebase on the Blaze plan with a budget alert.
- Verified on the merged branch: backend **300 passed**; frontend unit tests 14 passed; lint, typecheck, `next build`
  and the Cloudflare (OpenNext) build pass; **Playwright 16 passed** against a production build on a freshly seeded
  database (migrations 0001–0008 applied to existing data).

### 2026-11-30 · Claude agent H · Staff screens for stock, settings and homepage (branch `ws/h-admin-ui`)

- Admin (navigation now grouped Catalogue / Stock / Website / People): `/admin/stock` (balances, search, location and
  low-stock filters, per-location totals, item detail with recent movements), `/admin/stock/record` (single movement and
  multi-line bulk sale; one idempotency key per submission, reused on retry; API errors shown on the line they belong to),
  `/admin/stock/movements` (filters, pagination), `/admin/stock/transfers` (status tabs, create, dispatch, receive,
  cancel draft, all confirmed), `/admin/stock/counts` (rows or paste, preview differences, confirm),
  `/admin/stock/import` (CSV template, preview with row errors, all-or-nothing confirm), `/admin/stock/locations`
  (create, edit, deactivate, assign workers), `/admin/settings` (per-field errors, sold-out policy explained),
  `/admin/homepage` (section order with keyboard-accessible up/down, visibility, heading overrides; banners and
  Instagram posts with images, dates and order).
- Worker: `/admin/my-stock` (phone-first, 44 px targets): current location, SKU search, receipt / sale / damage,
  failures shown as NOT saved with retry on the same key, my recent entries.
- Files: `frontend/src/app/admin/{stock/**,settings,homepage,my-stock}/page.tsx`, `frontend/src/components/admin/stock/*`,
  `frontend/src/components/admin/Shell.tsx`; browser check `scripts/staff-screens-check.cjs` (writes data: disposable
  dev database only). No backend changes; `types.ts`/`api.ts` untouched.
- Verified: lint, typecheck, production build. Browser check 39/39 against an isolated dev database with the Auth
  emulator (MFA off): signed-out redirect for every new page, each admin page renders without runtime errors, and the
  main flows end to end (receipt, bulk sale per-line errors then success, settings field error and save, section
  reorder by keyboard, Instagram validation, count, transfer dispatch/receive, CSV import, worker assignment, worker sale
  and offline NOT-saved retry). Not exercised: MFA sign-in, banner image upload, location deactivation with stock.

### 2026-11-30 · Claude agent G · Free-tier deployment (branch `ws/g-deploy`)

- **Cloudflare Workers:** `next`/`eslint-config-next` 16.3.5 → **16.4.6**; added `@opennextjs/cloudflare` 1.20.19 and
  `wrangler` 4.169.1, `frontend/open-next.config.ts` (no incremental cache: every page is dynamic),
  `frontend/wrangler.jsonc` (`handlooms-web`, `nodejs_compat`, assets, observability, runtime vars), scripts
  `cf:build`, `cf:preview`, `cf:deploy` (guarded by `scripts/check-deploy-env.mjs`). The Node.js `src/proxy.ts` works
  under OpenNext (flagged experimental); verified with `wrangler dev` against a local API: home, `/sarees` and a
  product page render, CSP nonce header present, hydration without console/CSP errors, images via the `/api` rewrite.
  Worker bundle 1.41 MiB gzip (free limit 3 MiB).
- **Cold starts:** `API_SERVER_TIMEOUT_MS` (25 s production / 8 s dev), one retry for GETs on network error, timeout or
  502/503/504; `app/error.tsx` polls `/api/health`, shows "The shop is waking up, retrying…" and retries itself
  (verified in Chromium: API stopped → waking state → API started → page loaded without refresh).
  `.github/workflows/keep-warm.yml` (off unless repo variable `KEEP_WARM_URL` is set).
- **Render:** `render.yaml` (free, config check → `alembic upgrade head` → uvicorn, `/health`, secrets `sync: false`).
  `backend/docker-entrypoint.sh` runs the config check, migrates only with `RUN_MIGRATIONS=1` (set in
  `docker-compose.yml`), never seeds in production/staging, honours `PORT`.
- **CI:** `.github/workflows/ci.yml` (backend tests on Postgres 16, migration round trip + `alembic check`; frontend
  lint, unit tests, typegen, tsc, `next build`, OpenNext build).
- **First admin:** `python -m app.create_admin --email --name` (Firebase lookup by email, idempotent, audited, no passwords).
- **Docs:** `docs/DEPLOYMENT_GUIDE.md`, linked from README §10.
- Tests: backend **264 passed** (new: `test_create_admin.py`, `test_entrypoint.py`, `test_deploy_config.py`); frontend
  `npm test` 14 passed (new Node test runner, `frontend/tests/`); lint, typecheck, `next build`, OpenNext build pass.
- Blockers / owner actions: deploy needs workstream F merged (`STORAGE_BACKEND=cloudinary`,
  `FIREBASE_SERVICE_ACCOUNT_JSON`); admin SMS MFA needs Firebase Blaze; `TRUSTED_PROXY_HOPS=2` unverified without a
  live deploy; Workers free CPU limit (10 ms) not measurable locally.

### 2026-11-30 · Claude agent F · Images, Cloudinary, managed Postgres, backups (branch `ws/f-images`)

- Image pipeline: uploads are EXIF-oriented, converted to sRGB (ICC), flattened, stripped of metadata and stored as
  WebP (`IMAGE_MAX_PX` 1600 / q82 method 6, `THUMB_MAX_PX` 480 / q78). Legacy JPEG keys still served as image/jpeg.
  Measured: 4000×3000 photo-like JPEG (3.9 MB) → main 184 KB (1600×1200), thumbnail 23 KB, ~0.8 s.
  Processing failures → 422 `image_processing_failed`. Optional private originals (`KEEP_ORIGINALS`, migration
  `0008_image_originals` adds `product_images.original_key`, round-trip tested).
- `STORAGE_BACKEND=cloudinary`: authenticated assets; `/media/{key}` checks visibility then 302-redirects to a signed
  CDN URL (public, cached 1 day) or an expiring download URL (staff, `private, no-store`). Production check requires
  credentials. `list_keys()` on every backend.
- `python -m app.maintenance orphans [--delete] [--older-than-days N]`: dry-run list of unreferenced media, purge of
  old rejected photos, audit-logged; skips files younger than 60 min.
- Neon readiness: `postgres://` URLs normalised, `sslmode` passed through, `DB_POOL_SIZE`/`DB_MAX_OVERFLOW`/
  `DB_POOL_RECYCLE`, `DB_STATEMENT_TIMEOUT_MS=0` for pooled endpoints. `FIREBASE_SERVICE_ACCOUNT_JSON` (raw/base64).
- `scripts/backup-db.sh`, `scripts/restore-db.sh` (new DB by default, `--force` to overwrite), `docs/BACKUP_AND_RESTORE.md`.
- Tests: backend **283 passed** (36 new). Not verified: real Cloudinary account (fake client only), real Neon.

### 2026-11-30 · Claude (workstream I) · SEO completion and Playwright smoke suite (`ws/i-seo-e2e`)

- Added `app/sitemap.ts` (from `GET /sitemap`, with lastModified and image entries; static pages if the API is down)
  and `app/robots.ts` (disallows `/admin`, `/account`, `/wishlist`, `/api/`; allows `/api/media/`).
- Product page: Product JSON-LD (honest availability: available/limited → InStock, sold_out → OutOfStock, confirm →
  omitted; no ratings), BreadcrumbList plus visible breadcrumb, canonical, first real photo as Open Graph/Twitter image.
  API 404 and 410 show the "no longer available" page; `src/proxy.ts` checks full document loads of `/sarees/<slug>`
  first so crawlers get a real 404/410 status (streaming otherwise forces a soft 404). Fails open if the API is slow.
- `/sarees`: canonical keeps one landing filter and the page number only; `q` and deep combinations are noindex.
  `/wishlist` noindex (new `wishlist/layout.tsx`); `/account/*` was already noindex.
- Playwright suite `frontend/e2e/` (`npm run e2e`, `E2E_BASE_URL`, default http://localhost:3109; `E2E_CHROMIUM`
  optional): 16 tests, all passing against a production build on a seeded dev DB. Every test fails on console errors
  or CSP violations. The wishlist save → `/wishlist` flow could not be reproduced as broken (guest, desktop and
  393 px, pre-hydration taps); it is now covered by a regression test. Signed-in sync is untested (needs emulator).
- Not covered by an automated test: the 410 path (checked manually by archiving a seeded saree).

### 2026-11-30 · Claude (integrator) · All workstreams merged and verified

- Resumed the five paused workstreams, then asked them to wrap up early to save credits. Each finished its core scope
  with tests; screens and extras they did not reach are listed under "Next tasks" above.
- Merged A (customers), D (settings/CMS/pages), C (worker portal), B (inventory), E (platform) into PR #1.
  Migrations chained in merge order: 0003 → 0004_customers → 0006_cms_settings → 0007_upload_keys → 0005_inventory.
- Integration work: banner/Instagram media rules moved onto the new storage interface; sold-out policy now reads the
  admin-editable site setting (env fallback, tested); seeder adds Main Shop + Warehouse, assigns the demo worker and
  loads sample opening counts through the stock ledger so every availability state appears (tested).
- Verified: backend **247 passed**; frontend lint, typecheck and production build pass; migrations applied on the
  existing development database; `/ready` reports current migrations; production build smoke-tested in Chromium on
  13 pages at 1440 px and phone width: no script or CSP errors, no horizontal overflow, missing page returns 404.
- Not verified: staff and customer sign-in flows in a browser (no Firebase emulator here); Docker.
- Removed `docs/paused-work/` (its patches are now merged).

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
