# Paused work (overnight run stopped on 29 November 2026)

These patch files hold **unfinished, unreviewed** work from the five parallel workstreams in
`docs/OVERNIGHT_PLAN.md`. The run was stopped at the owner's request at about 21:05 UTC, a few minutes
after it started, because the Claude account was being handed to someone else. Nothing here is part of the application:
the files are plain-text records so the work isn't lost.

| Patch | Workstream | Contents when stopped | State |
|---|---|---|---|
| `ws-a-customers.patch` | A. Customer accounts | migration `0004_customers`, customer model, schemas, service; `customer_id` on enquiries | Backend models and service only; no routes, frontend or tests |
| `ws-b-inventory.patch` | B. Inventory and warehouses | migration `0005_inventory`, inventory models (locations, balances, movements, transfers) | Models and migration only; no services, routes, frontend or tests |
| `ws-c-worker.patch` | C. Worker portal | migration `0007_upload_keys`, idempotent create, optimistic concurrency on update (in progress) | Partial backend; no frontend or tests |
| `ws-d-website.patch` | D. Live website | migration `0006_cms_settings`, site settings, homepage section registry, collections service | Models, schemas and services; no routes, frontend or tests |
| `ws-e-platform.patch` | E. Production readiness | production settings validation, observability module (request IDs, JSON logs, redaction) | Two files; nothing wired in; no tests |

Checked before saving: no secrets, external calls or suspicious commands (the only matches are validation and log-redaction code).

## How to resume

Each patch applies to commit `540654a` (the overnight plan commit):

```bash
git switch -c ws/a-customers 540654a
```

```bash
git apply docs/paused-work/ws-a-customers.patch
```

Then review the code, finish the workstream as described in `docs/OVERNIGHT_PLAN.md`, add the tests, and merge.
Migrations in these patches all use `down_revision = "0003"` and must be re-chained (0004 → 0005 → 0006 → 0007) when merged.
Delete this folder once the work is merged or abandoned.
