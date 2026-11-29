# HANDLOOMS — End-to-End Product and Production Master Plan

**Version:** 1.0 | **Date:** 29 November 2026 | **Status:** Approved requirements baseline with proposed engineering defaults; implementation and production validation pending.

> Mission: turn an existing physical handloom saree business into a reliable, publicly accessible digital business, not a localhost demonstration. The website must remain useful when the owner's laptop is switched off, when workers are uploading photographs, and when retail and wholesale sales change inventory.

## 1. Requirement understanding and problem statement

The business already has more than 5,000 physical sarees, receives roughly 10–30 new sarees per day, employs 3–5 workers using personal smartphones, and operates a shop plus a separate warehouse. Identification is currently manual. Sales happen through the shop and social channels; bulk sales can rapidly change availability. Physical units are not necessarily distinct online listings. The owner needs to publish current collections without depending on a developer. Customers need a trustworthy, fast catalogue on mobile and laptop, with both retail and wholesale enquiries. Future online checkout and AI should extend this foundation rather than replace it.

### Problems and proposed solutions

| Problem | Solution | Business outcome |
|---|---|---|
| New stock is difficult to showcase daily | Worker photo upload, draft, review and publish workflow | Fresh catalogue without code changes |
| Stock changes unpredictably | Central location-aware inventory, bulk adjustments, uncertain availability state | Fewer misleading availability claims |
| Photos and product information are scattered | Structured products, variants, original media and search | Customers find and share products easily |
| Owner cannot manually manage every website change | Admin content controls, automatic collections | Business operates independently of developer |
| Retail and wholesale have different needs | Public retail price and quantity-based wholesale enquiry | Both audiences served in one catalogue |
| Customers arrive through social media | Direct product URLs, WhatsApp and Instagram integration | Shorter path from discovery to enquiry |
| Local app cannot serve real users continuously | Managed cloud hosting, database, media storage, domain, HTTPS and monitoring | Accessible independently of local computer |
| Future AI may misrepresent sarees | Original photos preserved, AI outputs labeled and reviewed | Trustworthy presentation |

### Success definition

A worker can register a saree on a phone, an authorized admin can publish it, and an unrelated customer using mobile data can see the approved product on the public domain and submit an enquiry. The owner can retrieve that enquiry, change availability after a bulk sale, and see the public website update. A deployment or restart must not erase business data. Staff-only data must never be exposed to customers. Backups must be restorable. These are launch gates, not claims of current functionality.

## 2. Requirements baseline and scope

| Area | Confirmed direction / working default |
|---|---|
| Interfaces | Customer website, worker portal, admin portal |
| Homepage | Hybrid: latest products near top, collections, featured content, Instagram near bottom |
| Photo freshness | Newly published products and newly approved photos surface prominently; ordinary stock edits do not reorder |
| Pricing | Retail and wholesale support; default public retail price, private wholesale quote |
| Authentication | Optional customer login; staff login required |
| Availability | Flexible admin visibility policy; hide, show or demote sold-out listings |
| Enquiries | Individual WhatsApp, multi-product basket, website form; guest access |
| Language | English first; internationalization-ready |
| Devices | Responsive customer site; mobile-first worker portal |
| Inventory | Dynamic, bulk sales, shop and warehouse; detailed operations after customer foundation |
| Media | Real product photos first; AI model photos later with human approval |
| Notifications | Proposed: defer promotional automation; consent/preferences when implemented |
| Payments | Future, not first launch |
| UI | Functional first, final styling later; use selected component libraries as inspiration |

### Release scope

- **R0 — local baseline:** reproduce existing application and document actual behavior.
- **R1 — private staging:** production-like infrastructure, core customer catalogue, publishing, staff access, enquiry flow, media security, basic availability and operational controls.
- **R2 — public pilot:** real approved products, verified business details, limited staff rollout, live domain, monitoring, backup/restore and support process. No checkout.
- **R3 — operational expansion:** detailed location inventory, bulk sales/transfers, catalogue onboarding, customer accounts and engagement enhancements if not already delivered.
- **R4 — AI and automation:** model photography, assisted entry, WhatsApp agent, MCP, notifications.
- **R5 — commerce:** cart, reservations, payment, orders, shipping, refunds and reconciliation.

Optional customer login and all three enquiry methods are intended for public V1; if any are deferred for a controlled pilot, record that explicitly before launch. Do not defer truthful availability or security. Avoid building every future feature before customers can benefit.

## 3. Existing project: evidence and gap assessment

Sources inspected for this plan: `HANDLOOMS_BASIC_FOUNDATION_NOTES.md` (initial overview), and `handlooms_share.zip` entries `handlooms/README.md` and `handlooms/docker-compose.yml`. The archive README describes an evolved Next.js App Router / React / Tailwind / FastAPI / SQLAlchemy / Alembic application with PostgreSQL and Firebase Auth. Compose directly confirms PostgreSQL 15, Firebase emulator, backend and frontend, with persistent database, uploads and auth volumes. It sets development mode, mock AI, local media, local CORS and development credentials. This is not a production deployment configuration.

| Capability | README-described baseline | Required next action |
|---|---|---|
| Catalogue | Search, filters, sorting, pagination, weave pages, galleries | Run and verify; improve freshness and responsive behavior |
| Staff | Worker drafts, admin review, publishing, photo approvals, audit | Verify authorization and revision behavior |
| Enquiries | Form and WhatsApp lead recorded before opening chat | Add/verify multi-product basket, wholesale fields and status |
| Wishlist | Browser storage | Add optional account synchronization |
| AI | Mock generator, HTTP provider adapter, in-process jobs | Keep mock local; durable jobs and real provider later |
| Media | Local storage and signed private URLs | Object storage, CDN and private/public separation |
| Auth | Staff Firebase emulator, admin MFA | Real production identity, customer role, verified enrollment |
| Inventory | Variants and availability described | Audit schema; location balances, bulk movement and transfers are target gaps to verify |
| Tests | README states 50 backend tests | Run actual suite; record results, add frontend E2E |
| Production | README explicitly says documented, not implemented | Build and validate production infrastructure |

The full source, database migrations and runtime have not been audited in this turn. README statements are not independently verified behavior. Do not rewrite working features or assume all target tables are missing. Inspect models, routes, migrations, frontend components and tests before changing them. Existing workflow separates approval from publishing; retain explicit publish initially or implement an authorized approve-and-publish action deliberately.

## 4. Architecture and rationale

```mermaid
flowchart TD
    U[Customers / workers / admin] --> D[Public DNS and HTTPS]
    D --> F[Next.js web service]
    F --> A[FastAPI business API]
    U --> I[Firebase Authentication]
    A --> I
    A --> P[(Managed PostgreSQL)]
    A --> M[Private object storage]
    A --> C[Approved public media storage / CDN]
    F --> C
    A -. future .-> Q[Durable task queue]
    Q -.-> W[Background worker / AI providers]
    A -. future .-> X[WhatsApp / MCP / payment adapters]
    F --> O[Logs and monitoring]
    A --> O
```

Use a **modular monolith**: one FastAPI application with clear modules and one transactional database. Separate frontend and backend deployment units, but do not split business modules into network services prematurely. At this scale PostgreSQL can support catalogue search and transactional inventory; validate through load tests. A single responsive Next.js application serves three route groups. Staff route separation is a UX choice, not a security boundary. The API verifies permissions on every protected request.

| Layer | Choice and reason |
|---|---|
| Frontend | Existing Next.js, React, TypeScript; SSR/SEO and responsive routes |
| UI | Tailwind; accessible reusable components; final visual refinement after flows |
| API | FastAPI, Pydantic, typed REST contracts |
| Persistence | PostgreSQL, SQLAlchemy, Alembic; transactions and relational constraints |
| Identity | Firebase Auth; real provider in staging/production, emulator local only |
| Media | Storage interface; local persistent volume in development, object storage in cloud |
| Search | PostgreSQL full-text/trigram if justified, indexed filters; no external search engine initially |
| i18n | Translation dictionaries and locale-aware formatting; next-intl after compatibility check |
| Worker | Responsive web/PWA; camera, retry, drafts; offline sync only after conflict rules |
| Delivery | Docker locally and container images in cloud; GitHub Actions |
| Testing | Pytest, frontend lint/type/build, Playwright E2E |
| AI | Provider adapters, durable queue, human approval, cost controls |

Do not add Kubernetes, Kafka, microservices, vector databases or Redis without a measured need. Distributed rate limiting may justify a managed store or gateway before horizontal scaling.

## 5. Business workflows and invariants

### 5.1 Worker to public catalogue

Worker signs in → selects location → captures original photos → enters product details/variant/SKU → saves draft → submits → admin reviews → requests correction, rejects or approves → publishes → public cache invalidated → product visible. Workers cannot approve or publish. Preserve existing approved content during edits; pending revisions and photos are private. Audit every state transition. The owner can hide a listing immediately. If publication fails, retry safely and show status rather than claiming success.

### 5.2 Freshness rules

Store `created_at`, `updated_at`, `approved_at`, `published_at`, and `media_published_at` (names subject to schema audit). New Arrivals sorts by publication time descending with stable ID tie-breaker. Recently Updated sorts by approved photo publication time. A combined What's New feed near the top can use the later of those timestamps, deduplicate products, and link to full collections. Price/quantity/description changes do not bump freshness. Re-publishing policy: preserve original arrival timestamp unless admin explicitly marks a legitimate relaunch. Invalidate product, category, homepage and sitemap caches after public changes; use short TTL fallback. Target visibility within 60 seconds of successful publish under normal conditions; test this.

### 5.3 Retail and wholesale

Retail displays public selling price in INR; wholesale customers specify product, color, requested quantity and contact details. Quote negotiated privately by default, with future optional quantity tiers. Store currency and money using decimal or integer minor units, never binary float. Purchase cost and wholesale margins are restricted. Quotes have validity and are not orders or stock reservations. No checkout or payment button until commerce phase.

### 5.4 Enquiries

Individual product WhatsApp link includes SKU, selected variant and product URL. Multi-product basket stores selected variants and quantities; customer can submit a combined enquiry. Website form accepts minimal contact details and request. Server records lead and returns an enquiry reference before redirecting to WhatsApp; a click is not proof of a sent message. Distinguish initiated, submitted, contacted, quoted, converted, closed and spam. Use idempotency keys, rate limits and consent. Avoid putting sensitive personal details in URL query strings. Guest basket uses local storage; optional account can sync wishlist and enquiries securely. Never link historical guest enquiries solely by an unverified phone/email.

### 5.5 Inventory and bulk sales

Product is a design; variant is a sellable SKU (color or other distinction); location balance tracks units. Unique sarees use quantity one. Identical physical units can share a variant. Generate stable unique SKU, never reuse it. Start with paper tags; QR/barcode later. Track receipts, sales, adjustments, damage, returns and transfers as immutable movements with actor, reason, reference and time. Update balances and movement in one transaction; lock affected rows or use atomic conditional updates; reject negative stock and duplicate requests. A transfer has dispatch, in-transit and receipt states; do not count dispatched units as available in either location until receipt. Use reconciliation and compensating movements, not deletion. Separate on-hand, reserved (future), in-transit and available. If records are uncertain, show 'Confirm availability' instead of claiming exact stock. Admin may choose hide/show/demote sold-out products but cannot fabricate availability. Public API need not expose exact counts.

For launch, prioritize basic availability and reliable bulk updates; detailed transfer and reconciliation features can follow the customer foundation. Import existing stock gradually by category/location, count physically, map SKU, deduplicate, preview import, validate and approve. Start with representative real listings rather than waiting for all 5,000 units. Never assume 5,000 units = 5,000 designs.

## 6. Customer experience and page requirements

Homepage order: compact navigation, optional promotional hero, What's New/New Arrivals, Recently Updated, category collections, featured/festival collections, price ranges, wholesale call to action, Instagram reels and footer. Latest photos should be visible near the top; do not let a huge hero obscure them on mobile. Admin can manage banners, collections, section visibility and featured items. Use a fixed safe section registry, not arbitrary HTML or scripts.

| Page | Required behavior |
|---|---|
| Home | Fresh approved content, curated sections, clear navigation |
| Catalogue / New Arrivals | Server-side pagination, sort, filters, stable URLs |
| Collection | Category, fabric, weave, occasion or curated collection; no duplicate records |
| Product | Real gallery, zoom/swipe, variant, retail price, availability, SKU, description, enquiry/share/wishlist |
| Wholesale | Explain bulk enquiries, quantities, business contact, no misleading guaranteed quote |
| Search | Text/SKU/category/color/fabric/price filters, empty state and retry |
| Enquiry basket | Multiple products, quantity, remove/edit, submit or WhatsApp |
| Account | Optional sign-in, synced wishlist, own enquiry history, privacy controls |
| About/contact | Verified business story, shop details, hours, support channels |
| Policies | Privacy, terms, enquiry/availability disclaimer; future returns/shipping/payment policies |
| Social | Admin-managed Instagram links, lazy thumbnails, click-to-load embeds where permitted |

Mobile: two-column grid where readable, touch-friendly controls, filter drawer, no horizontal overflow. Laptop: 4–5 columns depending on width, expanded filters. Test small Android devices, Safari/iOS and desktop browsers. Use keyboard navigation, semantic headings, visible focus, alt text, adequate contrast, reduced-motion support. Do not rely on color alone for availability. Use real photos and verified origin claims, not generated sample art. Final UI inspiration: indianhandloomsandtextile.com and bhavanahandlooms.in (user-supplied references, not re-reviewed here); Aceternity UI, 21st.dev, React Bits, Magic UI, Motion Primitives. Check licenses, accessibility and bundle cost before adopting components.

## 7. Admin and worker interfaces

Worker portal: personal account, location selection, add saree, camera/file upload, upload progress, draft recovery, submit, review feedback, own submissions, authorized stock actions. Minimize typing using controlled category/color choices. Preserve original photo quality while generating optimized derivatives. Handle intermittent connectivity with retry and idempotency; do not silently claim offline writes are synchronized. No mandatory native app initially.

Admin portal: review queue, original/AI photo comparison, product revisions, publish/unpublish/archive, price and visibility controls, category/collection management, banners/reels, staff onboarding/offboarding, enquiry status and notes, stock adjustments/transfers, audit history and basic operational metrics. Destructive actions require confirmation and appropriate permission. Prefer archive over permanent deletion; retention and privacy deletion are separate processes.

Roles: guest, customer, worker, admin/owner. Backend denies by default. Worker can edit own eligible drafts and perform explicitly granted location operations; admin can manage business data and publish; customer sees public products and own account only. Maintain no-self-approval rule from existing README unless a separately audited owner-only workflow is explicitly approved. Provision a second authorized reviewer if needed. Staff MFA, verified identity, account revocation, audit and recovery process are mandatory. Do not trust role values sent by client.

## 8. Data model and API contracts

Target entities (reuse existing models after audit): users/roles/customer_profiles; products/product_variants; categories/fabrics/colors; product_revisions/approval_history; product_images/media_versions; locations/inventory/stock_movements; stock_transfers/transfer_items; prices/price_history; collections/collection_products; wishlists/wishlist_items; enquiries/enquiry_items; homepage_sections/banners/social_media; audit_logs; future notification_preferences/ai_jobs. Use foreign keys, unique SKU and slug constraints, nonnegative quantities, timestamps in UTC, indexed publication status/time, variant/location unique key, enquiry reference and idempotency keys. Store image object keys and metadata, not image bytes in relational DB. Use soft archive where business history requires it. Define retention and deletion separately for personal data.

Proposed API groups (illustrative, map to actual existing routes before implementation):

| API | Purpose / access |
|---|---|
| GET /api/v1/products, /products/{slug} | Public approved projection only |
| GET /api/v1/collections, /homepage | Public published content |
| POST /api/v1/enquiries | Guest/customer; validation, abuse control |
| GET/PUT /api/v1/me/wishlist | Authenticated customer own data |
| POST /api/v1/worker/products | Worker draft creation |
| POST /api/v1/worker/products/{id}/submit | Authorized submission |
| POST /api/v1/admin/products/{id}/publish | Admin only; state validation |
| POST /api/v1/admin/inventory/movements | Authorized bulk movement |
| POST /api/v1/admin/transfers | Authorized transfer workflow |
| GET /health, /ready | Minimal health/readiness; no secrets |

Use consistent errors, pagination limits, validation, request IDs, documented OpenAPI, versioning for breaking changes, and server-side authorization. Use optimistic revision checks for conflicting edits. Public projections exclude purchase costs, exact stock if private, pending media, internal notes and customer details. Avoid introducing a second API prefix if existing routes can evolve compatibly.

## 9. Production hosting: how real users access the website

Recommended working default: Google Cloud Run for Next.js and FastAPI containers, Cloud SQL for PostgreSQL, Cloud Storage for media, Firebase Auth for identity, Secret Manager for secrets, Artifact Registry for images, Cloud Logging/Monitoring, and an HTTPS load balancer/CDN for public traffic and approved media. Choose an India region (evaluate Mumbai availability for each service), colocate database and compute, and validate latency and pricing before provisioning. This is a proposed cloud choice, not a purchased or configured account. Alternatives: Vercel + Render + managed PostgreSQL + object storage (simpler frontend workflow, more vendors), or Azure Container Apps + managed PostgreSQL + Blob Storage (useful for Azure learning). Do not self-host the first live site on a home laptop or expose Docker ports to the internet.

### Domain and request path

1. Owner purchases a business domain and retains registrar ownership with MFA and renewal alerts.
2. Configure DNS for the public domain and staging subdomain. Use `www.example.com` only as a placeholder, not an actual registered Handlooms domain.
3. Configure managed HTTPS certificates, redirect HTTP to HTTPS, choose canonical www/non-www address.
4. Route website traffic to Next.js; route `/api` through a controlled proxy or load balancer to FastAPI. Do not expose database ports. Restrict direct backend ingress where feasible, while retaining authenticated application access.
5. Customer browser authenticates with real Firebase when requested; API verifies ID token, active account and role. Guest browsing needs no token.
6. API queries Cloud SQL using restricted service identity/network access; approved media loads through CDN. Private originals and drafts use short-lived authorized URLs, not public buckets.
7. Workers open the same public HTTPS site on mobile data; staff routes require authorization. No VPN needed for ordinary staff access unless business policy requires it.

Cloud Run instances may restart or scale to zero. Store no durable data in container filesystems. Keep database connection pools bounded and set maximum instance count based on database connection budget. Evaluate minimum instances only if cold-start measurements justify cost. Configure timeouts, concurrency, upload limits and health probes. Use direct signed object uploads for larger media after validation; finalize upload only after server checks. Separate public approved derivatives from private objects. On unpublish, revoke access to private media and invalidate public caches; previously downloaded public images cannot be recalled.

### Environments

| Environment | Data and services | Purpose |
|---|---|---|
| Local | Docker, emulator, mock AI, sample data | Development and learning |
| CI | Ephemeral test database, fake identity, fixtures | Automated verification |
| Staging | Separate cloud project/database/buckets/Firebase, test accounts | Production-like integration and owner acceptance |
| Production | Real business data, live domain, real identity | Customers and staff |

Never share production secrets or customer data with local/CI. Use sanitized fixtures. Separate billing budgets and IAM. No emulator, demo users, seed reset, development secrets or mock photos in production. Configure real Firebase authorized domains and admin MFA; verify provider eligibility and costs. Use workload identity/service accounts rather than long-lived JSON keys where supported.

## 10. Media, scale and performance

Preserve original saree images privately (subject to retention); create optimized public WebP/AVIF or compatible JPEG variants and thumbnails. Validate decoded content, dimensions, file size and MIME, strip EXIF/location metadata from served copies, reject malformed files and use random immutable keys. Avoid image stretching or aggressive color changes. Generate derivatives asynchronously if processing exceeds request budgets. Serve responsive sizes, explicit dimensions, lazy-load below fold, prioritize hero/first product images. Cache immutable image URLs for long periods; version on replacement. Keep videos as links/thumbnails initially; no autoplay-heavy homepage.

Illustrative capacity: 5,000 listings × 4 photos × 3 MB = 60 GB originals; physical unit count may be much higher than listing count. At 30 new listings/day, same assumptions imply 10.8 GB additional originals per 30 days, before derivatives and backups. At 10,000 monthly visits × 3 pages × 1 MB delivered/page, traffic is roughly 30 GB/month, excluding video and retries. These are planning scenarios, not measured demand. Track actual listing count, media bytes, CDN egress, API request rate, database size and concurrent sessions.

Performance goals: p75 LCP ≤2.5s, INP ≤200ms, CLS ≤0.1 where sufficient real-user data exists; initial catalogue 20–24 items; publish visible within 60 seconds; test on slow mobile connections. Initial synthetic load target: 50 concurrent browsing users plus 5 staff uploading/adjusting stock; p95 catalogue API under 500 ms excluding network, error rate under 1% under agreed test conditions. These are proposed targets, not guarantees. Optimize indexes/query plans, N+1 queries, pagination and CDN before adding infrastructure. Use SSR or appropriate revalidation for SEO; do not cache personalized responses publicly.

## 11. Security, privacy and reliability

Threats include account takeover, worker privilege escalation, unpublished image leakage, inventory race conditions, spam, malicious uploads, leaked secrets and dependency compromise. Controls: server-side authorization on every route; staff MFA; least privilege IAM; exact CORS origins; CSRF protections where cookie auth is used; CSP and security headers; TLS; token verification; rate limits at gateway or shared store when scaling; safe image processing; input validation; parameterized ORM queries; audit logs; dependency and secret scans; restricted database access. Test cross-account access and direct API calls, not only UI hiding. Do not log tokens, passwords, full phone numbers or sensitive enquiry content. Disable public API docs in production if not required.

Privacy: collect only necessary contact details; clearly explain purpose, retention and sharing with WhatsApp/identity providers; separate promotional consent from service enquiries; allow opt-out and account deletion requests; define retention for enquiries, logs and media. Review applicable Indian data protection, consumer and e-commerce obligations with qualified advice before launch; no legal compliance claim is made. Use actual business identity, contact and accurate product descriptions. AI images must be labeled, never used to assert unverified fabric/origin. Staff personal phones: logout, revoke access on departure, avoid storing customer data locally and train on device loss reporting.

Reliability targets: initial monthly availability objective 99.5% (roughly 3.6 hours downtime per 30-day month), recovery point objective 24 hours maximum initially with PITR where available, recovery time objective 4 hours for core service. These are working targets to validate against budget and restore drills. Enable automated database backups and point-in-time recovery, object versioning/retention and backup policy, protect backups from routine deletion. Test restoration into isolated environment before launch and quarterly. Record backup owner and recovery steps. If database unavailable, show honest temporary error; never invent stock. Preserve pending enquiries on retry where safe. Maintain manual business fallback for outages and reconcile afterwards.

## 12. CI/CD and release engineering

Repository: keep existing structure, add `docs/`, infrastructure definitions, CI workflows and environment examples. Exclude `.env`, credentials, `node_modules`, virtual environments, `.next`, local uploads and database dumps from Git. Inspect archive for secrets before first push; rotate any exposed credentials. Private repository initially. Main branch protected; feature branches and pull requests; small commits and documented decisions. Pin dependencies and image versions; review updates regularly.

Pipeline: pull request → lint/type checks → backend tests with isolated PostgreSQL → migration test → frontend build → E2E smoke tests → dependency/secret scan → build immutable tagged images → push registry → deploy staging → smoke and owner acceptance → manual production approval → backup/check migration → run Alembic once as release job → deploy compatible backend/frontend revisions → smoke tests → monitor. Use expand/contract migrations for breaking schema changes; never run destructive migrations blindly. Roll back application revision if needed; database rollback may require forward fix or restore, so plan explicitly. Production seeding prohibited except audited reference data/bootstrap. Infrastructure configuration versioned, preferably Terraform after initial learning; no secrets in state accessible to unauthorized users.

## 13. Development sequence and acceptance gates

| Phase | Work and reason | Exit gate |
|---|---|---|
| 0 | Reproduce existing Docker app; inspect Git and dependencies | All services healthy; baseline screenshots/test results |
| 1 | Audit schema/routes/auth/storage/workflows; map existing vs target | Gap matrix, migration plan, no unnecessary rewrite |
| 2 | Customer foundation: public projections, freshness, responsive catalogue, product pages | Approved products only; latest photos correctly ordered; filters work |
| 3 | Staff integration: worker mobile upload, revisions, admin publishing, basic availability | Phone-to-public flow, rejection and photo privacy tested |
| 4 | Retail/wholesale, enquiry basket/form/WhatsApp, optional login and wishlist | Guest and registered journeys, enquiry references, no cross-user access |
| 5 | Homepage CMS, categories, reels, i18n structure; final UI refinement | Owner updates content without developer; mobile/accessibility checks |
| 6 | Inventory essentials: SKU, bulk updates, location-aware balances and audit; transfers as needed | Concurrent bulk sales cannot oversell; reconciliation tested |
| 7 | Production infrastructure and staging (begin setup in parallel after audit) | HTTPS, real auth, managed DB/media, backups, monitoring, CI/CD |
| 8 | Real catalogue onboarding, security/performance/UAT, public pilot | Launch checklist signed; support and rollback ready |
| 9 | Operate and improve from real feedback; expand stock operations | Measured adoption, incident handling, accurate stock |
| 10 | AI photography and assisted entry | Human approval, fidelity checks, durable jobs, budget caps |
| 11 | WhatsApp agent/MCP/notifications | Consent, safe tool permissions, handoff, audit, evaluation |
| 12 | Online commerce | Payment verification, reservation, fulfillment/refund/reconciliation tests |

Do not wait until phase 7 to think about production: storage interfaces, secrets, migration discipline, security and deployment portability are requirements from phase 1. Build vertical slices: database → API → UI → tests → staging. Each task includes purpose, files affected, commands, acceptance tests and a Git commit. Keep a decision log and backlog. No arbitrary deadline estimates until baseline audit.

## 14. Testing strategy and launch acceptance

Unit tests: pricing, availability, timestamps, state transitions, permissions. Integration: real test PostgreSQL, migrations, transactions, duplicate requests, signed media, token verification. E2E: guest browse/filter/share; worker uploads from phone; admin rejects/corrects/publishes; new photo appears near top; old approved photo remains until approval; bulk sale updates availability; three enquiry methods; optional login/wishlist; unauthorized customer/worker denied. Test same SKU sold concurrently, interrupted uploads, invalid image, missing network, duplicate form submission, stale cache, unpublish, empty catalogue, expired token, disabled staff. Verify WhatsApp initiation versus actual message. Test accessibility, mobile widths, slow network, load and recovery. Use staging real Firebase with test accounts; never run destructive tests on production.

Launch checklist (all applicable items must pass):

- [ ] Domain, HTTPS, DNS and canonical URLs verified from independent mobile network.
- [ ] Real products and prices approved; no demo accounts or sample artwork.
- [ ] Staff onboarding, MFA, recovery and permissions tested.
- [ ] Customer browsing, search, all three enquiry methods and optional login tested.
- [ ] Latest approved content and bulk availability changes visible within target.
- [ ] Production secrets, private DB/media, rate limits and security checks verified.
- [ ] Backup and restore drill completed; rollback documented.
- [ ] Monitoring and alerts delivered to responsible person.
- [ ] Privacy/contact/policies reviewed; social links and business details correct.
- [ ] Owner acceptance and worker training complete; support channel ready.

## 15. SEO, analytics and business operations after launch

Use server-rendered public product pages, unique titles/descriptions, canonical URLs, sitemap of published products, robots rules, social preview images, and truthful Product structured data where eligible. Do not index staff, private drafts or account pages. Unpublished product URLs return appropriate unavailable/404 behavior and leave sitemap. Submit domain to search console after verification. Avoid fake reviews or misleading availability markup.

Measure catalogue views, search success, product views, enquiry initiation/submission, wholesale leads, approval turnaround, stock discrepancies and repeat visits. Avoid tracking unnecessary personal data; use consent where applicable. Owner checks enquiry queue daily, staff update stock after sales, admin reviews new products daily, developer reviews errors and performance weekly. Monitor uptime, 5xx, latency, database connections/storage, upload failures, queue backlog, authentication failures, backup status and cloud spend. Configure alerts with named owner and escalation. Incident runbook: assess impact, stop unsafe writes if needed, communicate, rollback/restore, verify, document root cause and prevention. Maintain dependency patches, certificate/domain renewal and monthly cost review. Keep manual contact channel during outages.

## 16. Cost and scaling plan

No cloud pricing was checked live and no provider resources have been provisioned. Obtain current region-specific estimates before purchase. Budget categories: domain annual renewal, frontend/backend compute, managed PostgreSQL (often baseline fixed cost), storage/backup, CDN/network egress, load balancer, logs/monitoring, Firebase SMS/MFA, WhatsApp messages, AI generation and future payment fees. Example internal planning envelope (not vendor quote): ₹5,000–15,000/month for early production infrastructure, excluding AI, messaging, tax and labor; actual costs can be lower or higher, especially with HA database/load balancer. Set owner-approved budget, alerts at 50/80/100%, quotas and max instances. Budget alerts are not hard spend caps. Avoid committing to paid AI or messaging before estimating per-use cost.

Scale based on metrics: CDN and image optimization first; query/index tuning; bounded autoscaling; database sizing/read replicas only if measured; durable task queue for heavy work; distributed rate limits when multiple instances; separate services only when independent scaling or operational isolation warrants them. Do not assume traffic from physical stock size. Consider multi-zone DB/HA when outage cost justifies it. Keep exports and migration paths to reduce vendor lock-in.

## 17. AI, WhatsApp and MCP — meaningful future integration

AI photography: preserve original image, create job with SKU/source/version and style; durable queue; provider adapter; retry with idempotency and budget; output private; compare color, pattern, border, pallu and zari; admin approves or rejects; publish labeled AI image after real photos. AI cannot guarantee fidelity; reject misleading results. Record provider/model/version, job cost and decision. Do not upload customer or staff photos without appropriate rights/consent. Mock provider stays development-only.

AI assisted entry: suggest category, color and description from original images or Telugu voice input; worker verifies, no invented material/origin; admin approves. AI search later translates natural language into constrained catalogue filters; start with PostgreSQL search. Evaluate retrieval accuracy and response latency before adding embeddings.

WhatsApp agent: use official Business Platform, verified business setup, webhooks with signature verification and deduplication, consent/templates where required. Customer asks about saree → agent calls read-only catalogue/availability tools → returns verified data or asks human → creates enquiry only with clear intent. Never promise stock or wholesale quote without current business data and authorized rules. Human handoff, opt-out, rate limits, conversation retention and cost tracking. Distinguish click-to-chat from actual inbound messages.

MCP: expose narrow tools such as `search_products`, `get_product_details`, `check_availability`, `create_enquiry` through authenticated adapter over existing business services. No arbitrary SQL, unrestricted file access or direct inventory edits. Tool-level authorization, tenant/business scope, schema validation, audit and idempotency. Treat customer messages and retrieved content as untrusted; resist prompt injection. Require human approval for pricing changes, publication, stock changes or outbound campaigns. Evaluate agent accuracy, hallucination, unsafe actions, handoff and cost before public rollout. MCP is an integration interface, not a replacement for REST or database.

## 18. Future online checkout

Add cart, address, shipping/tax calculation, stock reservation with expiry, order state machine, payment provider hosted checkout, signed webhook verification, idempotency, refunds and reconciliation. Never trust client payment success; verify server-side. Avoid storing card details. Separate payment, fulfillment and inventory states. Define retail/wholesale order rules, GST/invoice requirements, returns and shipping policies with business/legal/accounting input. Pilot payments only after inventory accuracy and operational support are proven.

## 19. Immediate next steps — start building

1. Extract existing archive into a local project directory outside OneDrive, e.g. `C:\Projects\handlooms`. Keep original ZIP untouched. Install Docker Desktop, Git and VS Code; start Docker Desktop.
2. Open directory containing `docker-compose.yml`. Run `docker --version`, `docker compose version`, `git --version`, `docker compose config --quiet`, then `docker compose up --build`.
3. In another terminal run `docker compose ps` and `docker compose logs --tail=100 backend`. Check `http://localhost:3000`, `/admin`, `http://localhost:8000/docs` and `/health`. Use demo accounts from existing README only in emulator. Never run `docker compose down -v` or seed reset against valuable data.
4. Run backend tests against dedicated test DB, frontend lint/build, record actual results. Inspect source tree, models/migrations, routers, auth, media, publishing and catalogue components. Establish Git baseline after secret scan. Document what already works and what needs change.
5. First implementation slice: latest approved products and photos near top of hybrid homepage. Verify timestamp fields and public API; implement minimal migration only if needed; update queries and cache invalidation; add regression tests; verify worker upload → admin publish → guest sees latest item. Commit and document.
6. Continue customer catalogue, enquiry methods, optional login and staff integration; set up staging early. Do not start AI or final animations before the core flow is reliable.

## 20. Decisions, assumptions and unresolved blockers

Confirmed business decisions come from our conversation. Engineering defaults chosen without explicit individual approval: SKU tags, modular monolith, PWA, Google Cloud deployment candidate, public retail/private wholesale quote, notification automation deferred, combined What's New feed, proposed performance/reliability targets, staging/pilot sequence, cost envelope and table/API names. These are working defaults, not irreversible commitments. Verify actual domain/brand, cloud budget, real product categories, stock accuracy, owner/staff reviewer arrangement, Firebase production MFA setup, privacy/legal requirements and wholesale terms before relevant release gates. No need to stop local development for these unless they affect the current task.

Current blockers to declaring production ready: full code/runtime audit pending; existing tests not executed here; no verified live domain, cloud infrastructure, production identity, media migration, real inventory import, security/load tests or restore drill. Existing README explicitly documents production readiness as not implemented. No application code or external accounts changed in creating this plan. Cloud prices and service availability have not been independently checked. Treat this file as the versioned source of truth for planned work; update it as implementation evidence arrives.

**Definition of done:** not merely `docker compose up` on a laptop. Done means real users can access a secure live website, staff can operate it daily, the owner can publish and manage enquiries, data survives deployments, and the business can recover from failures and grow without rebuilding the foundation.
