# Authentication: zero-cost Firebase design

**Status:** implemented 1 December 2026 (see *Implementation* below); design approved 30 November 2026. **Goal:** keep authentication free (Spark plan), with
mandatory two-step login for admins using an authenticator app (TOTP) instead of paid SMS.

## Verified facts (Firebase / Google Cloud documentation, read 30 Nov 2026)

| Fact | Source |
|---|---|
| "Firebase Authentication with Identity Platform is available without a billing instrument up to daily limits." | docs.cloud.google.com/identity-platform/docs/product-comparison |
| Multi-factor authentication is an Identity Platform feature (not in plain Firebase Authentication). | same page, feature table |
| Spark plan with Identity Platform: **3,000 daily active users** (tier 1); new accounts 100/hour per IP. | firebase.google.com/docs/auth/limits |
| Spark email limits: verification **1,000/day**, password reset **150/day**, address change 1,000/day. | firebase.google.com/docs/auth/limits |
| TOTP MFA requires the Identity Platform upgrade and the modular Web SDK ≥ 9.19.1 (we use 12.x). | firebase.google.com/docs/auth/web/totp-mfa |
| TOTP is enabled "using the Admin SDK or the project configuration REST endpoint" (no console switch). | same page |
| "MFA requires email verification." | same page and firebase.google.com/docs/auth/web/multi-factor |
| No backup codes: "If a user only registers a single second factor and later loses access to it, they will be locked out." Firebase recommends registering more than one factor. | firebase.google.com/docs/auth/web/multi-factor |
| SMS codes need billing; the owner chose zero cost, so SMS is not used. | owner decision |
| The Python Admin SDK (firebase-admin 7.8) has no MFA-management API; removing a user's factors uses the Identity Toolkit REST API with the service account. | checked in the installed library |

## Design

| Who | Sign-in | Two-step (TOTP) | Enforced where |
|---|---|---|---|
| Guest | none | – | Browsing and enquiries never need an account |
| Customer | email + password, email verification | **optional** (account page) | `/me/*` routes require a customer token |
| Worker | email + password, verified email | **recommended** (banner until enrolled) | worker routes require the worker role |
| Admin | email + password, verified email | **mandatory** | backend refuses admin routes without a second factor in the token (`REQUIRE_ADMIN_MFA=true`) |

- Reuses the existing architecture: Firebase ID tokens verified by FastAPI on every request; roles from the database;
  the token's `firebase.sign_in_second_factor` claim (`totp`) proves the second step.
- Password reset by email on every sign-in screen. Email verification sent on registration and required before
  enrolling a second factor.
- **Recovery** (no backup codes exist):
  1. Every user is encouraged to enrol a **second authenticator** (e.g. a second phone, or a password manager with TOTP).
  2. An admin can **reset two-step login** for another staff member from the Users page (audit-logged); the person
     enrols again at next sign-in.
  3. The owner's last resort: `python -m app.reset_mfa --email ...` run from the owner's computer with the service
     account (same pattern as `create_admin`).
  4. Forgotten password: email reset link; the second factor is still required afterwards.
- One-time setup: `python -m app.auth_setup enable-totp` turns on TOTP for the Firebase project through the REST API.

## Limitations

- No backup codes in Firebase TOTP; recovery depends on a second authenticator or another admin / the owner CLI.
- If the only admin loses their phone **and** has no second authenticator, recovery needs the owner's computer with the
  service-account key.
- Spark limits above; beyond them the project needs the Blaze plan.
- SMS two-step login is not offered (cost). The SMS code path in the staff console is removed to keep one method.
- The local Firebase Auth emulator has no TOTP support (checked: firebase-tools 15.30.1); real TOTP end-to-end checks need a real project.

## Implementation (1 December 2026, branch `ws/j-auth`)

| Piece | Where |
|---|---|
| Identity Toolkit REST client (service account, scope `cloud-platform`; emulator-aware base URL; 15 s timeout; errors never contain tokens or keys) | `backend/app/core/identity_toolkit.py` |
| `enable_totp`: `PATCH /admin/v2/projects/{p}/config?updateMask=mfa`, keeps other provider configs, `state` and `enabledProviders` | same |
| `list_user_factors`: `POST /v1/projects/{p}/accounts:lookup` `{"localId":[uid]}` → `mfaInfo[]` | same |
| `reset_user_mfa`: `POST /v1/projects/{p}/accounts:update` `{"localId":uid,"mfa":{}}` (an empty `mfa` clears all enrollments, as the Admin SDKs send for `enrolledFactors: null`); the console path also revokes refresh tokens | same, `app/core/firebase.py` |
| Owner CLIs: `python -m app.auth_setup enable-totp \| status`; `python -m app.reset_mfa --email ... [--yes]` (confirmation prompt, audit `user.mfa_reset` with `source: cli`) | `backend/app/auth_setup.py`, `backend/app/reset_mfa.py` |
| `POST /admin/users/{id}/reset-mfa` → 204: admin with passed second factor; not yourself (`409 self_mfa_reset`); audit `user.mfa_reset` (`source: console`, factors removed); provider failure → `502 auth_provider_error` | `app/routers/admin.py`, `app/services/users.py` |
| Admin routes need a verified email (`403 email_unverified`, checked before `mfa_required`). Workers and customers are not blocked by the backend | `app/core/security.py` |
| `/auth/me` adds `email_verified` and `mfa_enrolled` (= the session passed a second factor: Firebase asks every enrolled user for it at each sign-in) | `app/routers/auth.py` |
| TOTP enrolment (QR code from the `qrcode` package as a `data:` URL, manual key, factor name, "add a second authenticator", re-authentication with password for `auth/requires-recent-login`, also when the account already has a factor) | `frontend/src/components/auth/TotpSetup.tsx`, `frontend/src/lib/two-step.ts` |
| TOTP sign-in, choosing among enrolled factors; accounts with only an old SMS factor are told to ask for a reset | `frontend/src/components/auth/TotpCodeForm.tsx` |
| Verify-your-email state with throttled resend (60 s; automatic send at most every 6 h per account and browser) | `frontend/src/components/auth/VerifyEmail.tsx`, `frontend/src/lib/verify-email.ts` |
| Staff: `/admin/login` (Forgot password?, TOTP step), `/admin/mfa` (verify email → set up / manage two-step), worker banner (dismiss = 14 days), Staff page *Reset two-step login* | `frontend/src/app/admin/**`, `frontend/src/components/admin/Shell.tsx` |
| Customers: TOTP step on sign-in, verify-email panel on the overview, optional `/account/security` (loaded on demand) | `frontend/src/components/shop/AccountUI.tsx`, `frontend/src/app/(shop)/account/**` |

Removed: the SMS / reCAPTCHA code path (phone enrolment, emulator SMS code helper) and the reCAPTCHA hosts in the CSP.
Password reset answers with the same neutral message whether or not the email has an account.

Local development: the Auth emulator does not support TOTP (firebase-tools 15.30.1 accepts only `phoneEnrollmentInfo`
in `mfaEnrollment:start` and has no `/admin/v2/.../config` endpoint), so `backend/.env.example` and
`docker-compose.yml` set `REQUIRE_ADMIN_MFA=false`. Deployed environments still refuse `false` without the waiver.

### What was verified

- Backend: full suite passes, including `tests/test_auth_mfa.py` (TOTP claim passes the admin check; no factor →
  `mfa_required`; unverified admin → `email_unverified`; workers and customers unaffected; reset authorization, self
  reset refused, audit row; REST request shapes, error messages without tokens, emulator base URL; both CLIs with a
  fake transport).
- Against the Firebase Auth emulator (firebase-tools 15.30.1) in Chromium with the API and Next.js dev server:
  staff password reset (neutral message for known and unknown emails; reset email only for the existing account);
  unverified admin → verify-email page, one automatic email, resend countdown, "not verified yet" before the link,
  then the set-up page after opening the emulator's link; customer sign-up (exactly one verification email), panel
  disappears after verification, profile shows verified; customer password reset; guests load no Firebase requests on
  the home page; worker banner, dismissal and `/admin/mfa`; console *Reset two-step login* (confirmation, 204, factor
  removed in the emulator, activity-log entry); `python -m app.reset_mfa` against the emulator (prompt cancel, reset,
  nothing-to-reset, audit row); a worker with only an SMS factor sees the reset advice.
- Simulated in the browser (Firebase responses for `mfaEnrollment:start/finalize`, `mfaSignIn:finalize` and token
  refresh were mocked with Playwright, because the emulator has no TOTP): QR code and grouped key render, the SDK
  sends `totpVerificationInfo` with the code and the display name, the factor list and "add a second authenticator"
  appear, the API accepts a token with `sign_in_second_factor: "totp"` (console opens; the same account without it
  gets `mfa_required`), sign-in with two factors lets the person choose one and sends its enrollment ID; a wrong code
  shows a clear message.
- **Not verified (needs a real Firebase project):** `enable-totp` / `status` against the live config API, real TOTP
  enrolment and sign-in with an authenticator app, the live `accounts:update` reset, and real email delivery.
