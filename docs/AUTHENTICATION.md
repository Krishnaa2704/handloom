# Authentication: zero-cost Firebase design

**Status:** design approved for implementation, 30 November 2026. **Goal:** keep authentication free (Spark plan), with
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
- The local Firebase Auth emulator's TOTP support is limited; end-to-end checks of TOTP may need a real project.
