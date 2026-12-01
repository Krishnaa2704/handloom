# Handlooms

A handloom saree store and content-management system: a public storefront, a staff console for admins and contributors (workers), a review-and-approval workflow, and AI model previews that always need human approval.

| Part | Stack |
|---|---|
| Frontend | Next.js 16.4 (App Router), React 19, TypeScript, Tailwind CSS v4 |
| Backend | Python, FastAPI, SQLAlchemy 2, Alembic, Pillow |
| Database | PostgreSQL (Docker Compose) |
| Auth | Firebase Authentication with Identity Platform (local emulator by default); authenticator-app (TOTP) two-step login, mandatory for admins (`docs/AUTHENTICATION.md`) |
| AI | Job queue with a mock generator; a real provider plugs in later |

There is no online payment. Shoppers save sarees to a wishlist and send an enquiry by form or WhatsApp; every enquiry appears in the admin console.

---

## 1. Quick start with Docker (everything in one command)

Needs Docker Desktop.

```powershell
docker compose up --build
```

First start takes a few minutes. Then open:

- Store: http://localhost:3000
- Staff console: http://localhost:3000/admin
- API docs: http://localhost:8000/docs

The backend applies migrations and loads the sample catalogue automatically.

## 2. Local development on Windows (hot reload)

Needs Python 3.11+, Node.js 20+ and Docker Desktop (Docker runs only PostgreSQL and the auth emulator).

```powershell
powershell -ExecutionPolicy Bypass -File scripts\setup-local.ps1    # once
powershell -ExecutionPolicy Bypass -File scripts\start-local.ps1    # every time
```

`start-local.ps1` opens two windows: FastAPI on port 8000 and Next.js on port 3000.

**Without Docker** (PostgreSQL installed locally, user `postgres` / password `postgres`, databases `handlooms` and `handlooms_test`): add `-NoDocker` to both commands. The auth emulator then runs from the `firebase` folder with npm. It needs no Google account and no Java.

### Manual steps (what the scripts do)

```powershell
docker compose up -d db firebase

cd backend
python -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env          # skip if .env exists
alembic upgrade head
python -m app.seed                   # add --reset to wipe and reload sample data
python -m uvicorn app.main:app --reload

cd ..\frontend
Copy-Item .env.example .env.local    # skip if .env.local exists
npm.cmd install
npm.cmd run dev
```

## 3. Signing in

| Role | Email | Password |
|---|---|---|
| Admin | admin@handlooms.local | Admin@12345 |
| Worker (contributor) | weaver@handlooms.local | Worker@12345 |

These accounts are created automatically in the emulator whenever the backend starts.

**Two-step login locally.** The Firebase Auth emulator does not support authenticator apps (TOTP), so local development runs with `REQUIRE_ADMIN_MFA=false` (set in `backend/.env.example` and `docker-compose.yml`; staging and production refuse it). The "Two-step login" page still opens, but setting up an authenticator fails against the emulator; test that against a real Firebase project. Verification and password-reset emails are not sent: their links are listed at `http://localhost:9099/emulator/v1/projects/demo-handlooms/oobCodes`.

The emulator keeps accounts and enrolments in `firebase/data` (or the `authdata` Docker volume). To start over, stop the emulator and delete that folder; the backend recreates the demo logins on its next start.

## 4. What you can do

**Storefront**
- Home page with featured sarees, shop-by-weave, new arrivals and a buying guide
- Catalogue with search (full-text), filters (weave, fabric, colour, occasion, availability, price), sorting and pagination
- Weave pages, product pages with gallery, options (for example blouse stitching), specification table and related sarees
- Wishlist (stored in the browser) and enquiries by form or WhatsApp; WhatsApp enquiries are recorded as leads before the chat opens
- AI previews are always labelled, shown after real photos, and explained on the About page
- A weaving region or weaver details appear only when handloom origin is verified

**Workers** (`/admin/submissions`)
- Create drafts, upload photos, run the listing check, submit for review
- See review notes, reply, fix and resubmit; reopen rejected drafts
- Cannot publish, approve, feature, mark origin verified, or see other workers' submissions

**Admins** (`/admin`)
- Overview, review queue (oldest first), all products, product editor
- Approve, request changes (note required), reject (reason required), publish, unpublish, archive, restore, permanent delete after archiving
- Approve or hide individual photos, reorder photos, edit alt text
- Generate AI model previews, then approve, reject (reason required), retry or cancel
- Manage weaves, fabrics and colours (in-use items can only be deactivated)
- Manage staff: create logins, change roles, disable, reset passwords
- Enquiries (status and notes), newsletter subscribers (API), activity log

## 5. Review workflow

```
draft ─submit─▶ submitted ─start review─▶ under review
                   │                          │
                   └── approve / request changes / reject ──┘
changes requested ─submit─▶ submitted
rejected ─reopen─▶ draft
approved ─publish─▶ published ─unpublish─▶ approved
any status ─archive─▶ archived ─restore─▶ draft
```

Rules enforced by the API, not just the UI:
- Nobody can approve a product they submitted (applies to staff with both roles)
- Submitting and approving need name, price, weave, fabric, main colour, a 40+ character description and an original photo; publishing also needs an approved photo
- Workers can edit only their own drafts in draft, changes requested or rejected status
- Every decision is stored in the product history and the activity log

## 6. AI model previews

- Admin picks an original photo plus style, pose, background and lighting. The prompt instructs the model to keep colour, pattern, border, pallu and zari unchanged.
- Jobs run in the background, with per-user daily limits (`AI_DAILY_LIMIT_PER_USER`) and up to 3 attempts. Jobs interrupted by a restart are marked failed and can be retried.
- Output is saved as a pending image. It is never public until an admin approves it.
- **Mock generator (default):** works offline. It places the unchanged saree photo on a styled backdrop and stamps it "AI MODEL PREVIEW - MOCK GENERATOR".
- **Real provider:** set `AI_PROVIDER=http`, `AI_PROVIDER_URL` and `AI_PROVIDER_API_KEY` in `backend/.env`, then adapt `backend/app/ai/providers/http.py` to your provider's request format. The key stays on the server.
- The listing check (`/assist`) is rule-based. It flags missing fields, unusual prices and sizes, unverified origin claims, and small, dark or blurry photos. It drafts copy only from fields already entered, and nothing is saved until someone applies a suggestion and saves.

## 7. Security in this build

- Firebase ID tokens verified on every request; staff must exist in the database and be active
- Admin endpoints reject sessions without a second factor (`mfa_required`)
- Role checks on every route; workers get 404 for records that aren't theirs
- Uploads: type, extension and size checks; images decoded and re-encoded (strips metadata, rejects disguised files); random file names; path-traversal-safe keys; duplicate detection; max 20 photos per product
- Unpublished photos are served only through short-lived signed URLs
- Pydantic validation on all input; consistent error format `{"error": {"code", "message", "details"}}`; no stack traces in responses
- CORS limited to the frontend origin; security headers; rate limits and a honeypot on enquiry and newsletter forms
- Schema managed by Alembic only (no `create_all`)

## 8. Tests

```powershell
cd backend
.\venv\Scripts\Activate.ps1
python -m pytest
```

The 50 tests run against the `handlooms_test` database (created by the setup script and Docker). They use a fake token verifier, so the emulator is not needed. Coverage includes unauthorized access, missing MFA, worker publish and approve attempts, self-approval, invalid, oversized, disguised and path-traversal uploads, duplicate SKUs and images, missing records and fields, private media, the AI queue, enquiries, rate limits and staff management.

Frontend checks:

```powershell
cd frontend
npm.cmd run lint
npm.cmd test
npm.cmd run build
npm.cmd run cf:build   # Cloudflare Workers bundle (OpenNext)
```

## 9. Using a real Firebase project

1. Create a project in the Firebase console and enable **Email/Password** sign-in.
2. Enable **SMS multi-factor authentication** (Authentication → Settings). SMS requires the Blaze (pay-as-you-go) plan. TOTP authenticator apps need Identity Platform and are not wired into this build yet.
3. Add your site's domain to **Authorized domains**.
4. Backend `.env`: set `FIREBASE_PROJECT_ID`, set `FIREBASE_CREDENTIALS_FILE` to a service-account JSON, and remove `FIREBASE_AUTH_EMULATOR_HOST`.
5. Frontend `.env.local`: set the `NEXT_PUBLIC_FIREBASE_*` values from your web app config and remove `NEXT_PUBLIC_FIREBASE_AUTH_EMULATOR_URL`.
6. Create the first admin in the Firebase console with the same email as an admin row in the database. Or, while still on the emulator, use the Staff page and then recreate that login in the real project. Users are linked by verified email on first sign-in.

## 10. Production

**Go-live guide: [docs/DEPLOYMENT_GUIDE.md](docs/DEPLOYMENT_GUIDE.md)**: free-tier pilot on Cloudflare Workers
(storefront, `frontend/wrangler.jsonc`), Render (API, `render.yaml`), Neon (Postgres), Cloudinary (photos) and Firebase
Auth, including the first admin (`python -m app.create_admin`), smoke checklist, free-tier limits and rollback.
CI: `.github/workflows/ci.yml`; optional keep-warm ping: `.github/workflows/keep-warm.yml`.

Older notes (phase 9):


- **Hosting:** frontend on Vercel or a container host; backend container on Cloud Run, Render or similar; managed PostgreSQL. Run `alembic upgrade head` in the release step.
- **Settings:** `ENVIRONMENT=production` hides `/docs`, disables demo accounts and blocks the seed script. Set a long random `MEDIA_SIGNING_SECRET`, exact `CORS_ORIGINS`, and secrets from the platform's secret manager.
- **Media:** replace `LocalStorage` in `app/core/storage.py` with S3, GCS or Cloudinary (same methods), and serve public images through a CDN.
- **Background jobs:** move AI jobs from in-process background tasks to a worker queue (Cloud Tasks, Celery or RQ).
- **Rate limiting:** the limiter is in memory per process; use Redis or the API gateway when running more than one instance.
- **Backups:** automated daily database backups with point-in-time recovery; back up the media bucket.
- **Monitoring:** structured logs to your platform; error tracking (e.g. Sentry) on both apps; uptime check on `/health`.
- **Frontend hardening:** a Content-Security-Policy header (two-step login uses authenticator apps, so no reCAPTCHA or SMS hosts are allowed).
- **Data:** sample images are generated illustrations; replace them with real photographs before launch (`python -m app.seed --reset` only in development).

## 11. Project layout

```
backend/
  app/
    core/        settings, errors, Firebase auth, permissions, storage, rate limit, audit
    models/      19 tables: users/roles, catalogue, products, images, variants, reviews, AI jobs, enquiries, audit
    schemas/     request and response models (kept separate)
    services/    products, workflow, images, catalogue, staff, enquiries
    ai/          providers (mock, http), job queue, listing assistant
    routers/     public, auth, worker, admin
    seed.py      sample data     seed_art.py  generated saree artwork
  alembic/       migrations (0001 keeps the prototype's products table as legacy_products_backup)
  tests/         pytest suite
frontend/
  src/app/(shop)  storefront pages
  src/app/admin   staff console (admin and worker)
  src/components  shop/ and admin/ components
  src/lib         typed API client, auth, wishlist, formatting
firebase/        local Auth emulator (npm start)
scripts/         Windows setup and start scripts
docker-compose.yml
```

## 12. Changes from the original prototype

- The flat `products` table is replaced by a normalised schema managed by Alembic. The old table is renamed to `legacy_products_backup`, so nothing is deleted.
- The hard-coded database URL moved to `backend/.env`; `create_all()` at import was removed.
- The default create-next-app page was replaced by the storefront and console. The frontend reaches the API through the `/api` proxy instead of a hard-coded `http://localhost:8000`.
- `docker-compose.yml` keeps the same `handlooms_db` container and `postgres_data` volume, and adds the auth emulator, backend and frontend.

## 13. Troubleshooting

| Problem | Fix |
|---|---|
| Store says the catalogue server isn't responding | Start the backend; check http://localhost:8000/health |
| `alembic upgrade` fails to connect | Start PostgreSQL: `docker compose up -d db` |
| "Can't reach the sign-in service" | Start the emulator: `docker compose up -d firebase` (or `npm.cmd start` in `firebase`) |
| Demo login says incorrect password | Restart the backend after the emulator is up; it recreates the demo accounts |
| "This account is not registered as Handlooms staff" | The Firebase user has no matching staff record; add them on the Staff page |
| Port already in use | Stop the other app, or change the port mapping in `docker-compose.yml` |
| Tests fail with "database handlooms_test does not exist" | `docker exec handlooms_db psql -U postgres -c "CREATE DATABASE handlooms_test;"` |
