# Handlooms: rules for every coding agent (Codex, Claude, others)

This file is the single source of rules for AI coding agents on this repository.
`CLAUDE.md` only imports this file, so Codex and Claude follow identical rules.
Edit rules here, never in `CLAUDE.md`.

## 1. Read first

1. `HANDLOOMS_END_TO_END_MASTER_PLAN.md`: requirements and product decisions.
2. `docs/DEVELOPMENT_TRACKER.md`: what is done, what is in progress, and **who is working on what**.
3. `docs/GAP_ANALYSIS.md`: master plan vs. code, used as the backlog.
4. `frontend/AGENTS.md`: Next.js 16 has breaking changes; read `frontend/node_modules/next/dist/docs/` before writing frontend code.

## 2. Working alongside another agent (avoid conflicts)

- **One agent per branch.** Claude uses `claude/<topic>`, Codex uses `codex/<topic>`. Never commit on the other agent's branch and never commit directly to `main`.
- **Claim before you start.** Add a row to the "Active work" table in `docs/DEVELOPMENT_TRACKER.md` (agent, branch, area/files). Do not start work in an area another agent has claimed. Remove your row when the PR merges.
- **Start from fresh `main`:** `git fetch origin && git switch -c <agent>/<topic> origin/main`.
- **Keep branches short-lived.** Small vertical slices (migration → API → UI → tests), merged by pull request.
- **Hot files.** Avoid parallel edits to these files; if you must change one, keep the change minimal and merge quickly:
  `backend/alembic/versions/*`, `backend/app/models/*`, `backend/app/core/enums.py`, `frontend/src/lib/types.ts`, `frontend/src/lib/api.ts`, `docker-compose.yml`.
- **Alembic migrations:** before adding one, `git fetch` and check the latest revision on `origin/main`. Two branches that both add a migration from the same parent create two heads: the second branch to merge must re-point its `down_revision`.
- Never force-push, rewrite shared history or delete another agent's work.

## 3. Project facts

| Part | Stack | Location |
|---|---|---|
| Frontend | Next.js 16 App Router, React 19, TypeScript, Tailwind v4 | `frontend/` |
| Backend | FastAPI, SQLAlchemy 2, Alembic, Pydantic v2, Pillow | `backend/app/` |
| Database | PostgreSQL (Docker Compose locally) | migrations in `backend/alembic/versions/` |
| Auth | Firebase Auth (emulator locally); admin MFA | `backend/app/core/security.py` |

Route groups: storefront `frontend/src/app/(shop)`, staff console `frontend/src/app/admin`.
Backend routers: `public.py` (storefront), `worker.py` (`/worker`), `admin.py` (`/admin`), `auth.py`.
The browser calls `/api/*`; Next.js proxies it to FastAPI (`frontend/next.config.ts`).

## 4. Commands (run before saying a task is done)

Backend (needs PostgreSQL with a `handlooms_test` database):

```bash
cd backend && python -m pytest -q
```

Frontend:

```bash
cd frontend && npm run lint && npx next typegen && npx tsc --noEmit && npm run build
```

`npx tsc` without `next typegen` reports false `PageProps` errors.

## 5. Non-negotiable rules

- Do not rebuild from scratch; extend the existing code. Inspect models, routes, migrations and tests before changing them.
- Schema changes are **additive Alembic migrations only**. Never use `create_all`, never drop or rename columns that hold data without an expand/contract plan.
- Authorization is enforced in the backend on every route. Hiding a button is not security.
- Public API responses never include: exact stock quantities, purchase cost, wholesale margins, pending or rejected images, internal notes, or customer details.
- Money uses `Decimal` / `Numeric`, never float arithmetic.
- Nobody approves their own submission. Workers cannot approve or publish.
- AI-generated images are never auto-published and are always labelled.
- Never commit `.env`, service-account JSON, API keys, database dumps, customer data, `node_modules`, `.venv`, `.next` or `backend/uploads`.
- Never run `docker compose down -v`, `python -m app.seed --reset` or destructive tests against a database with real data. Tests use the separate `handlooms_test` database.
- Every new behaviour gets a regression test. Report failing, skipped and not-run tests honestly.
- Update `docs/DEVELOPMENT_TRACKER.md` after each completed module (changed files, tests, blockers, next task).
