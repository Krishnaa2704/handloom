# Handlooms frontend

Next.js 16 (App Router), React 19, TypeScript, Tailwind CSS v4, Firebase Authentication.

```powershell
Copy-Item .env.example .env.local
npm.cmd install
npm.cmd run dev        # http://localhost:3000
npm.cmd run build      # production build
npm.cmd run lint
```

- Browser code calls `/api/*`; `next.config.ts` proxies that to FastAPI (`BACKEND_INTERNAL_URL`).
- Server components fetch through `src/lib/server-data.ts`; the typed client is `src/lib/api.ts`.
- Storefront: `src/app/(shop)`. Staff console (admins and workers): `src/app/admin`.
- Fonts (Rozha One, Mukta) are bundled under `src/app/fonts` with their OFL licences, so builds work offline.

See the project README in the parent folder for the full setup.
