"""Customer sign-in for storefront account routes (`/me/...`).

Kept apart from staff auth on purpose:
- staff routes use `security.get_current_user`, which only accepts `users` records
  and answers 403 `not_staff` for everyone else, customers included;
- customer routes use `require_customer`, which accepts any valid Firebase login and
  creates a customer record on first use. It never reads or changes staff records or
  roles, so signing up cannot create staff, and staff who use their account area keep
  exactly the access they had.
"""
from dataclasses import dataclass

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Customer
from .enums import RoleName
from .errors import AppError
from .firebase import InvalidToken, TokenVerifier, VerifiedToken
from .security import bearer, get_token_verifier


@dataclass
class CurrentCustomer:
    customer: Customer
    token: VerifiedToken
    role: RoleName = RoleName.CUSTOMER

    @property
    def id(self) -> int:
        return self.customer.id


def _token(creds: HTTPAuthorizationCredentials | None, verifier: TokenVerifier) -> VerifiedToken | None:
    if creds is None or creds.scheme.lower() != "bearer" or not creds.credentials:
        return None
    try:
        token = verifier.verify(creds.credentials)
    except InvalidToken:
        return None
    # Anonymous Firebase logins are not accounts; refuse them even if the project enables them.
    if (token.claims.get("firebase") or {}).get("sign_in_provider") == "anonymous":
        return None
    return token


def require_customer(
    request: Request,
    creds: HTTPAuthorizationCredentials | None = Depends(bearer),
    db: Session = Depends(get_db),
    verifier: TokenVerifier = Depends(get_token_verifier),
) -> CurrentCustomer:
    token = _token(creds, verifier)
    if token is None:
        raise AppError(401, "unauthorized", "Sign in to your account to continue")
    from ..services.customers import provision

    customer = provision(db, token, request)
    request.state.customer_id = customer.id
    return CurrentCustomer(customer=customer, token=token)


def optional_customer(
    request: Request,
    creds: HTTPAuthorizationCredentials | None = Depends(bearer),
    db: Session = Depends(get_db),
    verifier: TokenVerifier = Depends(get_token_verifier),
) -> CurrentCustomer | None:
    """For public routes: the signed-in customer, or None for a guest.

    A missing, invalid or expired token means guest, so it never blocks an enquiry.
    """
    token = _token(creds, verifier)
    if token is None:
        return None
    from ..services.customers import provision

    customer = provision(db, token, request)
    request.state.customer_id = customer.id
    return CurrentCustomer(customer=customer, token=token)
