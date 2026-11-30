# Deployment guide: free-tier live pilot

This guide puts Handlooms online on free plans:

| Part | Service | What runs there |
|---|---|---|
| Storefront + staff console | **Cloudflare Workers** (`handlooms-web`) | Next.js, built with OpenNext (`frontend/wrangler.jsonc`) |
| API | **Render** free web service (`handlooms-api`) | FastAPI (`render.yaml`) |
| Database | **Neon** free Postgres | catalogue, staff, enquiries |
| Photos | **Cloudinary** free | stored images, CDN delivery |
| Sign-in | **Firebase Authentication** | staff (with SMS two-step verification) and customers |

Request path: browser → Cloudflare Worker → `/api/*` rewrite → Render API → Neon. Photos: `/api/media/...` → API
checks the image may be shown → redirect to Cloudinary.

Secrets go **only** into provider dashboards (Render, Cloudflare). Never commit them, never paste them into
`render.yaml`, `wrangler.jsonc`, issues or chat.

> **Deploy from `main`.** Render builds the `main` branch, so merge pull request #1 first. The Cloudinary storage
> backend and `FIREBASE_SERVICE_ACCOUNT_JSON` support are included there.

You need: a GitHub account with this repository, a computer with Git, Node.js 22 and Python 3.12, about two hours.

---

## 1. Neon (database)

1. Sign up at neon.tech → **New project**. Region: the one closest to your Render region (Singapore for India).
   Postgres version 16 or newer.
2. **Dashboard → Connect**. Turn **Connection pooling off** to get the **direct** connection string (host without
   `-pooler`). It looks like `postgresql://USER:PASSWORD@ep-xxxx.REGION.aws.neon.tech/neondb?sslmode=require`.
   - Keep `sslmode=require`. The `postgresql://` prefix is fine (SQLAlchemy uses psycopg2).
   - Use the direct string: migrations and the API's own small connection pool do not work well through PgBouncer.
3. Save it for step 4 as `DATABASE_URL`. This is a password: store it in a password manager.

The database starts empty. The API creates the tables (Alembic migrations) on its first start. Sample data is never
loaded in production.

## 2. Cloudinary (photos)

1. Sign up at cloudinary.com (free plan).
2. **Settings → API Keys** (or the dashboard's *Product environment credentials*): copy the **API environment
   variable**, `cloudinary://API_KEY:API_SECRET@CLOUD_NAME`.
3. Save it for step 4 as `CLOUDINARY_URL`.

## 3. Firebase (sign-in)

1. console.firebase.google.com → **Add project** (Google Analytics not needed).
2. **Authentication → Get started → Sign-in method → Email/Password → Enable.**
3. **Staff two-step verification.** Firebase sends staff login codes by **SMS**, which needs the **Blaze (pay as you
   go)** plan.
   - **Free pilot (owner's choice, 30 Nov 2026):** stay on the free Spark plan and run the pilot with admin two-step
     login **off**: in Render set `REQUIRE_ADMIN_MFA=false` **and** `ADMIN_MFA_WAIVER=pilot-accepts-risk` (the API
     refuses `false` without the waiver and logs a warning on every start). Use a long, unique admin password, keep
     the number of admins small, and switch two-step back on before the full launch.
   - **Full launch:** **Upgrade** to Blaze, add a billing account and a **budget alert** (Google Cloud console →
     Billing → Budgets) at a small amount; **Authentication → Settings → SMS Multi-factor Authentication → Enable**
     and allow only your countries under **SMS region policy**. Then set `REQUIRE_ADMIN_MFA=true` and delete
     `ADMIN_MFA_WAIVER` in Render. Only staff sign-ins send SMS; customers do not.
4. **Authentication → Settings → Authorized domains:** add the storefront domain after step 5 (the
   `handlooms-web.<your-subdomain>.workers.dev` host, and any custom domain later).
5. **Project settings → General → Your apps → Add app → Web (`</>`)**, any nickname, no Hosting. Copy the config
   values for the frontend build (step 5):
   - `apiKey` → `NEXT_PUBLIC_FIREBASE_API_KEY`
   - `authDomain` → `NEXT_PUBLIC_FIREBASE_AUTH_DOMAIN`
   - `projectId` → `NEXT_PUBLIC_FIREBASE_PROJECT_ID` (and the API's `FIREBASE_PROJECT_ID`)
   - `appId` → `NEXT_PUBLIC_FIREBASE_APP_ID`

   These web values are not secret (every visitor's browser receives them).
6. **Project settings → Service accounts → Generate new private key.** This JSON file **is** a secret: it lets the
   API verify sign-ins and manage staff logins. Keep the file off GitHub and delete local copies after step 4.

## 4. Render (API)

1. Sign up at render.com with GitHub and allow access to this repository.
2. **New → Blueprint**, pick the repository and branch `main`. Render reads `render.yaml` and proposes the service
   `handlooms-api` (free plan, Singapore). It asks for every variable marked `sync: false`:

   | Variable | Value |
   |---|---|
   | `DATABASE_URL` | Neon direct connection string (step 1) |
   | `MEDIA_SIGNING_SECRET` | a new random value: `python -c "import secrets; print(secrets.token_urlsafe(48))"` |
   | `CLOUDINARY_URL` | step 2 |
   | `FIREBASE_SERVICE_ACCOUNT_JSON` | the whole service-account JSON from Firebase step 6 |
   | `FIREBASE_PROJECT_ID` | Firebase project ID |
   | `CORS_ORIGINS` | the storefront origin, e.g. `https://handlooms-web.<your-subdomain>.workers.dev` (no trailing slash). Not known yet? Enter a placeholder `https://example.com` and fix it after step 5. |
   | `STORE_EMAIL`, `WHATSAPP_NUMBER` | the shop's contact details (first defaults; editable later in admin Settings) |
   | `REQUIRE_ADMIN_MFA` | `true` with SMS two-step (Blaze plan); `false` for the free pilot (step 3) |
   | `ADMIN_MFA_WAIVER` | free pilot only: `pilot-accepts-risk`; leave empty when `REQUIRE_ADMIN_MFA=true` |

   Alternative for the Firebase key on code without `FIREBASE_SERVICE_ACCOUNT_JSON`: service → **Environment →
   Secret Files** → add `firebase.json` with the JSON content, and set `FIREBASE_CREDENTIALS_FILE=/etc/secrets/firebase.json`.
3. **Apply.** The build runs `pip install -r requirements.txt`; the start command runs, in order:
   1. `python -m app.core.config`: refuses to start with development settings and prints every problem
      (placeholder secret, `demo-` Firebase project, `localhost` in `CORS_ORIGINS`, ...);
   2. `alembic upgrade head`: creates or updates the tables (free plans have no pre-deploy step, so it runs here);
   3. `uvicorn` on Render's `$PORT`.
4. Watch **Logs** until `Application startup complete`. A start that ends with `Refusing to start with
   ENVIRONMENT=production` lists what to fix in **Environment**; save and redeploy.
5. Check `https://handlooms-api.onrender.com/ready` (your service URL is on the service page). Expected:
   `{"status": "ready", "database": "ok", "migrations": "current", ...}`. `/health` answers `"status": "healthy"`.
   `/docs` is hidden in production on purpose.

**Free plan behaviour.** The service sleeps after ~15 minutes without requests; the next visitor waits ~30–60 s. The
storefront waits up to 25 s per server request (`API_SERVER_TIMEOUT_MS`), retries once and then shows *"The shop is
waking up, retrying…"* and reloads by itself. To avoid sleeping, see [Keep-warm](#keep-warm-optional).

## 5. Cloudflare Workers (storefront)

The Cloudflare build bakes some values into the bundle, so they must be set **in the shell that builds**:
`BACKEND_INTERNAL_URL` (target of the `/api/*` rewrite) and the `NEXT_PUBLIC_FIREBASE_*` values. Server code reads
`BACKEND_INTERNAL_URL`, `SITE_URL`, `API_SERVER_TIMEOUT_MS` and `CSP_EXTRA_IMG_SRC` at run time from the `vars` in
`frontend/wrangler.jsonc`. Keep both in sync.

1. Sign up at dash.cloudflare.com (free plan). **Workers & Pages** once, to choose your `workers.dev` subdomain.
2. On your computer:

   ```bash
   cd frontend
   npm ci
   npx wrangler login        # opens the browser
   ```

3. Edit `frontend/wrangler.jsonc` → `vars`: set `BACKEND_INTERNAL_URL` to the Render URL and `SITE_URL` to
   `https://handlooms-web.<your-subdomain>.workers.dev`. These are not secrets; committing them is fine.
4. Make sure `frontend/.env.local` does **not** exist or holds no emulator settings (it is read by the build).
5. Build and deploy (bash; on Windows PowerShell use `$env:NAME="value"` lines instead of `export`):

   ```bash
   export BACKEND_INTERNAL_URL=https://handlooms-api.onrender.com
   export SITE_URL=https://handlooms-web.<your-subdomain>.workers.dev
   export NEXT_PUBLIC_FIREBASE_API_KEY=...
   export NEXT_PUBLIC_FIREBASE_AUTH_DOMAIN=<project>.firebaseapp.com
   export NEXT_PUBLIC_FIREBASE_PROJECT_ID=<project>
   export NEXT_PUBLIC_FIREBASE_APP_ID=...
   npm run cf:deploy
   ```

   `cf:deploy` first runs `scripts/check-deploy-env.mjs`, which stops the deploy if the backend URL is not `https://`,
   the Firebase config is a `demo-` value, the emulator URL is set or `SITE_URL` is missing. Then it runs
   `opennextjs-cloudflare build` and `opennextjs-cloudflare deploy`, and prints the `workers.dev` URL.
6. Back in the providers:
   - **Render → Environment → `CORS_ORIGINS`** = the exact workers.dev origin (comma-separate if you add a custom
     domain later). Save; Render redeploys.
   - **Firebase → Authentication → Settings → Authorized domains** → add the workers.dev host (and custom domain).

Optional: `npm run cf:preview` builds and runs the Worker locally (`http://localhost:8787`) with the same runtime as
Cloudflare. Put local runtime values in `frontend/.dev.vars` (git-ignored), e.g. `BACKEND_INTERNAL_URL=http://localhost:8000`.

## 6. First admin

There is no default admin and no default password. Create the person's login in Firebase, then give that login the
admin role in the database **once**:

1. **Firebase → Authentication → Users → Add user**: the owner's email and a strong password.
2. On your computer, with the backend's Python dependencies installed (`cd backend`, `python -m venv .venv`, activate
   it, `pip install -r requirements.txt`), point the command at production for this one run:

   ```bash
   cd backend
   export DATABASE_URL='postgresql://...neon direct string...'
   export FIREBASE_PROJECT_ID=<project>
   export FIREBASE_CREDENTIALS_FILE=/path/to/service-account.json   # or FIREBASE_SERVICE_ACCOUNT_JSON='{"type":...}'
   python -m app.create_admin --email owner@example.com --name "Shop Owner"
   ```

   It looks the email up in Firebase, creates (or promotes) the staff record with the admin role, links it to that
   login and records it in the audit log. Running it again is harmless (`Admin unchanged`). It never creates or
   prints passwords. Without the service account, `--no-firebase-lookup` creates the record and links it on first
   sign-in, but only once the email address is verified in Firebase.
   Render's free plan has no shell, which is why this runs from your computer. Close the terminal afterwards so the
   production `DATABASE_URL` does not linger.
3. Open `https://<storefront>/admin/login` and sign in (with two-step on, you are asked to enrol a phone).
4. Create worker accounts from the admin **Users** page (not with this command).

## 7. Smoke checklist

Run on a phone on mobile data as well as on a computer.

- [ ] `https://<api>/ready` → `ready`; `https://<storefront>/api/health` → `healthy` (rewrite works).
- [ ] Home, `/sarees`, a product page, a collection and `/search?q=silk` load; no "waking up" message after the first visit.
- [ ] Browser devtools console: no Content-Security-Policy errors on home, product page and `/admin/login`.
- [ ] Admin: sign in with SMS code; add a product with a phone photo; approve it; it appears on `/sarees` with its photo
      (served from `res.cloudinary.com`).
- [ ] Worker: sign in, submit a draft with a photo; it is **not** public until an admin approves it.
- [ ] Enquiry form and WhatsApp button work; the enquiry shows in the admin console.
- [ ] Customer sign-up sends the verification email; wishlist works after sign-in.
- [ ] After 20+ idle minutes, the first visit shows "The shop is waking up, retrying…" and then the page, without a refresh.

## 8. Free-tier limits and how to watch them

Limits change; check each provider's pricing page. At the time of writing:

| Service | Main free limits | Where to watch |
|---|---|---|
| Cloudflare Workers | 100,000 requests/day; **10 ms CPU per request**; 3 MiB compressed Worker (this build: ~1.4 MiB) | Workers & Pages → `handlooms-web` → Metrics / Observability (logs are enabled in `wrangler.jsonc`) |
| Render | 750 instance hours/month per workspace; sleeps after ~15 min idle; 512 MB RAM | Dashboard → Billing / service Metrics and Logs |
| Neon | 0.5 GB storage per project; limited compute hours; compute suspends when idle | Project → Monitoring / Usage |
| Cloudinary | monthly credits shared by storage, transformations and bandwidth | Dashboard → Usage |
| Firebase Auth | email/password sign-ins free at pilot scale; **SMS is billed** (Blaze) | Google Cloud console → Billing (set a budget alert) |

If Cloudflare logs show *exceeded CPU time limit* (error 1102) on busy pages, the free plan's CPU allowance is too
small for that page: upgrade to Workers Paid (the code needs no change).

### Keep-warm (optional)

`.github/workflows/keep-warm.yml` pings `/health` every 10 minutes so Render never sleeps. It is **off** until you set
a repository variable: GitHub → Settings → Secrets and variables → Actions → **Variables** → `KEEP_WARM_URL` =
`https://handlooms-api.onrender.com`. An always-awake service uses almost all of the 750 free hours per month, so
keep only one service warm, or narrow the cron to shop hours. Remove the variable to stop.

### Client IPs (enquiry rate limit)

The API limits enquiries per client IP. `TRUSTED_PROXY_HOPS=2` assumes the `X-Forwarded-For` header reaching the API
ends with `client, Cloudflare Worker` (Cloudflare adds the visitor, Render appends the Worker's address). This chain
was not verifiable without live accounts. If many unrelated visitors get *"Too many enquiries"* together, the hop
count is too low or high: set it to `1` or `3` in Render → Environment and watch again.

## 9. Updating

- **API:** merge to `main`; Render auto-deploys (`autoDeploy: true`). Migrations run before the new version serves.
  Migrations are additive (AGENTS.md), so the previous version still works on the new schema.
- **Storefront:** from an up-to-date `main`, repeat step 5.5 (`npm run cf:deploy` with the exported values).
- CI (`.github/workflows/ci.yml`) runs tests, a migration round trip and both frontend builds on every push and pull
  request. Deploy only green commits.

## 10. Rollback

- **Storefront:** Cloudflare dashboard → `handlooms-web` → **Deployments** → previous version → *Rollback*, or
  `npx wrangler rollback` in `frontend/`.
- **API:** Render → `handlooms-api` → **Events/Deploys** → an earlier successful deploy → **Rollback**. The database
  is not rolled back: earlier code keeps working because schema changes are additive. Do **not** run
  `alembic downgrade` against production; it drops data.
- **Data:** Neon → **Branches → Restore** (point-in-time within the free history window) restores the database, or
  restore into a new branch first and inspect it. Take a manual `pg_dump` before risky changes.
- **Secrets leaked?** Rotate at the source (Neon password reset, new Cloudinary key, new Firebase service-account key
  and delete the old one, new `MEDIA_SIGNING_SECRET`), update Render, redeploy.

## Known limitations

- **Proxy on Workers:** the Next.js `src/proxy.ts` (per-request CSP nonce, HSTS) runs on the Node.js runtime.
  OpenNext supports this but labels Node.js middleware on Cloudflare *experimental*. It was verified locally with
  `wrangler dev`: CSP header and nonces present, pages hydrate without CSP errors. Re-check the CSP after each
  `next` / `@opennextjs/cloudflare` upgrade.
- **Build-time values:** the `/api` rewrite target and `NEXT_PUBLIC_*` values are fixed when the Worker is built;
  changing the Render URL or Firebase project needs a rebuild and redeploy, not only new `vars`.
- **No incremental cache:** every page is rendered per request (needed for CSP nonces), so `open-next.config.ts`
  configures no R2/KV cache. Nothing is served stale.
- **Cold starts:** unless keep-warm is on, the first visitor after a quiet spell waits up to a minute.
- **SMS two-step verification needs the Firebase Blaze plan** (small per-SMS charges).
