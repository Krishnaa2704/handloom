from fastapi import APIRouter, Depends

from ..core.config import get_settings
from ..core.security import CurrentUser, get_current_user
from ..schemas.user import MeOut

router = APIRouter(prefix="/auth", tags=["Auth"])


@router.get("/me", response_model=MeOut)
def me(current: CurrentUser = Depends(get_current_user)):
    """Who is signed in. Does not require MFA, so the app can route admins to enrolment."""
    u = current.user
    return MeOut(
        id=u.id,
        email=u.email,
        full_name=u.full_name,
        roles=u.role_names,
        is_admin=current.is_admin,
        is_worker=current.is_worker,
        mfa_passed=current.mfa_passed,
        mfa_required=current.is_admin and get_settings().require_admin_mfa,
        mfa_enrolled=current.mfa_enrolled,
        email_verified=current.email_verified,
    )
