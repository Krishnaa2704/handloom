# Live readiness plan: free-tier pilot

**Date:** 30 November 2026 · **Goal:** make Handlooms usable over the internet by the admin, 3–5 workers and customers
from different places, independent of any laptop, at zero or minimal cost. **Branch:** `claude/nifty-galileo-y2qtx1` (PR #1).
Paid services and the actual production launch need the owner's explicit approval; this plan makes the code ready and
documents the steps.

## Target architecture (pilot)

| Component | Choice | Why | Alternatives |
|---|---|---|---|
| Source and CI | GitHub + GitHub Actions | Already in use | Provider auto-deploy |
| Frontend (Next.js 16) | Cloudflare Workers via `@opennextjs/cloudflare` | Free plan allows commercial use, global edge, no sleep | Render web service (sleeps), Netlify |
| Backend (FastAPI) | Render free web service | Native Python, GitHub deploys, free HTTPS subdomain | Fly.io, Koyeb, Cloud Run |
| Database | Neon free PostgreSQL | Managed Postgres, branching, point-in-time restore window | Supabase, Render Postgres (expires) |
| Images | Cloudinary free | Storage + CDN + signed private delivery | Cloud Storage adapter (already built), Cloudflare R2 |
| Auth | Firebase Authentication (real project) | Already integrated; free tier covers staff + customers | — |

Request path: browser → Cloudflare (Next.js) → `/api/*` rewrite → Render (FastAPI) → Neon. Images: browser →
`/api/media/{key}` → backend checks visibility → redirect to a Cloudinary delivery URL (approved, published images
cached long; private images only via short-lived signed links for staff).

## Decisions and trade-offs

- **Images stored as WebP** (long edge ≤ 1600 px, quality 82, orientation fixed, metadata removed), **thumbnails** WebP
  ≤ 480 px (~30–60 KB). Original upload kept **privately** (re-encoded, metadata stripped) for future AI photography,
  controlled by `KEEP_ORIGINALS`. Settings are environment variables so they can be tuned on real saree photos.
- **Private by default**: unapproved/unpublished images are never public; the backend is the only gate.
- **Neon connection**: use the **direct** (non-pooled) connection string with `sslmode=require`; small SQLAlchemy pool
  (5 + 5 overflow), `pool_pre_ping`, `pool_recycle=300` for idle disconnects. Migrations run as a release step.
- **Cold starts**: Render free services sleep after inactivity (first request can take ~30–60 s). The frontend uses a
  longer, configurable server timeout and shows a "waking up, retrying" state instead of an error; an optional GitHub
  Actions keep-warm ping can be enabled by the owner (it consumes free instance hours).
- **No new infrastructure** (no Redis, queues, Kubernetes). AI stays disabled in production (`AI_PROVIDER=disabled`).
- **Backups**: Neon point-in-time restore + a manual `pg_dump` script the admin runs to their own machine. No business
  data in GitHub.
- **Orphan cleanup**: a maintenance command lists and (with confirmation) deletes stored images no row references.

## Work packages

| ID | Package | Main files |
|---|---|---|
| F | Image pipeline (WebP), Cloudinary storage backend, orphan cleanup, Neon-ready DB settings, Firebase service account from env, backup script | `backend/app/core/storage.py`, `services/images.py`, `database.py`, `config.py`, `app/maintenance.py`, `scripts/` |
| G | Cloudflare deployment of the frontend (Next upgrade to ≥ 16.4.5, OpenNext build verified), cold-start UX, `render.yaml`, CI + optional keep-warm workflows, deployment guide | `frontend/*config*`, `frontend/wrangler.jsonc`, `render.yaml`, `.github/workflows/`, `docs/DEPLOYMENT_GUIDE.md` |
| H | Admin and worker screens for stock, settings and homepage CMS (APIs already exist) | `frontend/src/app/admin/*`, `frontend/src/components/admin/*` |
| I | SEO completion (sitemap, robots, Product JSON-LD, 410 handling) and Playwright smoke suite | `frontend/src/app/(shop)/*`, `frontend/e2e/` |

## Owner decisions

- 30 Nov 2026: **zero cost for now.** Firebase stays on the free Spark plan, so admin SMS two-step login is off for the
  pilot via the explicit `ADMIN_MFA_WAIVER=pilot-accepts-risk` setting (logged on every start). Re-enable with the
  Blaze plan and a budget alert before the full launch.

## Go-live checklist (owner)

1. Create free accounts: Neon, Render, Cloudinary, Cloudflare, Firebase (project with Email/Password sign-in).
2. Put secrets only in provider dashboards (never in GitHub).
3. Deploy backend (Render blueprint), run migrations, create the first admin, then deploy the frontend.
4. Pilot with 50–100 listings, the admin and 3–5 workers on real phones and slow networks; record issues in the tracker.
