"""Product review workflow: who may do what, in which status.

    draft ──submit──▶ submitted ──start_review──▶ under_review
      ▲                  │  │                        │
      │                  │  └──────approve/reject/request_changes──┘
      │                  ▼
    reopen      changes_requested ──submit──▶ submitted
      │
    rejected         approved ──publish──▶ published ──unpublish──▶ approved
    any ──archive──▶ archived ──restore──▶ draft
"""
from datetime import datetime, timezone

from fastapi import Request
from sqlalchemy.orm import Session

from ..core import audit
from ..core.enums import ImageKind, ImageStatus, ProductStatus as S, ReviewAction
from ..core.errors import AppError, forbidden, unprocessable
from ..core.security import CurrentUser
from ..models import Product, ProductReview
from . import freshness

WORKER_EDITABLE = {S.DRAFT.value, S.CHANGES_REQUESTED.value, S.REJECTED.value}
MIN_DESCRIPTION = 40


def _now() -> datetime:
    return datetime.now(timezone.utc)


def completeness_issues(p: Product, *, for_publish: bool = False) -> list[dict]:
    issues: list[dict] = []

    def need(cond: bool, field: str, message: str):
        if not cond:
            issues.append({"field": field, "message": message})

    need(bool(p.name and len(p.name) >= 3), "name", "Add a product name")
    need(p.price is not None and p.price > 0, "price", "Add a price greater than zero")
    need(p.category_id is not None, "category_id", "Choose a category")
    need(p.material_id is not None, "material_id", "Choose a fabric/material")
    need(p.primary_color_id is not None, "primary_color_id", "Choose the main colour")
    need(
        bool(p.description and len(p.description) >= MIN_DESCRIPTION),
        "description",
        f"Write a description of at least {MIN_DESCRIPTION} characters",
    )
    originals = [i for i in p.images if i.kind == ImageKind.ORIGINAL and i.status != ImageStatus.REJECTED]
    need(bool(originals), "images", "Upload at least one original photo")
    if for_publish:
        approved = [i for i in originals if i.status == ImageStatus.APPROVED]
        need(bool(approved), "images", "Approve at least one original photo before publishing")
    return issues


def can_edit(actor: CurrentUser, p: Product) -> bool:
    if p.status == S.ARCHIVED:
        return False
    if actor.is_admin:
        return True
    return actor.is_worker and p.created_by_id == actor.id and p.status in WORKER_EDITABLE


def ensure_can_edit(actor: CurrentUser, p: Product) -> None:
    if not can_edit(actor, p):
        if p.status == S.ARCHIVED:
            raise AppError(409, "archived", "Restore this product before editing it")
        raise forbidden("This product can't be edited in its current status")


def allowed_actions(actor: CurrentUser, p: Product) -> list[str]:
    acts: list[str] = []
    st = p.status
    own_submission = p.submitted_by_id == actor.id
    if actor.is_admin:
        if st == S.SUBMITTED:
            acts += ["start_review"]
        if st in (S.SUBMITTED, S.UNDER_REVIEW):
            if not own_submission:
                acts += ["approve"]
            acts += ["request_changes", "reject"]
        if st == S.DRAFT and p.created_by_id == actor.id and p.submitted_by_id is None:
            acts += ["approve"]
        if st == S.APPROVED:
            acts += ["publish", "request_changes"]
        if st == S.PUBLISHED:
            acts += ["unpublish"]
        if st == S.ARCHIVED:
            acts += ["restore"]
        elif st != S.ARCHIVED:
            acts += ["archive"]
    if actor.is_worker and p.created_by_id == actor.id:
        if st in (S.DRAFT, S.CHANGES_REQUESTED):
            acts += ["submit"]
        if st == S.REJECTED:
            acts += ["reopen"]
    if actor.is_admin or p.created_by_id == actor.id:
        acts += ["comment"]
    return list(dict.fromkeys(acts))


def _log(db: Session, p: Product, actor: CurrentUser, action: ReviewAction, frm, to, comment=None):
    db.add(
        ProductReview(
            product_id=p.id,
            author_id=actor.id,
            action=action.value,
            from_status=frm,
            to_status=to,
            comment=comment,
        )
    )


def transition(
    db: Session, actor: CurrentUser, p: Product, action: str, comment: str | None, request: Request | None
) -> Product:
    if action not in allowed_actions(actor, p):
        if action == "approve" and p.submitted_by_id == actor.id:
            raise forbidden("You can't approve your own submission", code="self_approval")
        raise AppError(
            409, "invalid_transition", f"'{action.replace('_', ' ')}' is not allowed while the product is {p.status.replace('_', ' ')}"
        )
    comment = (comment or "").strip() or None
    frm = p.status
    now = _now()

    if action == "submit":
        issues = completeness_issues(p)
        if issues:
            raise unprocessable("Complete the missing details before submitting", "incomplete", issues)
        p.status = S.SUBMITTED
        p.submitted_by_id = actor.id
        p.submitted_at = now
        p.rejection_reason = None
        rev = ReviewAction.SUBMITTED
    elif action == "start_review":
        p.status = S.UNDER_REVIEW
        p.reviewed_by_id = actor.id
        p.reviewed_at = now
        rev = ReviewAction.REVIEW_STARTED
    elif action == "request_changes":
        if not comment:
            raise unprocessable("Explain what needs to change", "comment_required")
        p.status = S.CHANGES_REQUESTED
        p.reviewed_by_id = actor.id
        p.reviewed_at = now
        rev = ReviewAction.CHANGES_REQUESTED
    elif action == "approve":
        issues = completeness_issues(p)
        if issues:
            raise unprocessable("This product is missing required details", "incomplete", issues)
        p.status = S.APPROVED
        p.approved_by_id = actor.id
        p.approved_at = now
        p.reviewed_by_id = actor.id
        p.reviewed_at = now
        p.rejection_reason = None
        for img in p.images:
            if img.kind == ImageKind.ORIGINAL and img.status == ImageStatus.PENDING:
                img.status = ImageStatus.APPROVED
                freshness.on_image_approved(p, img, now)
        rev = ReviewAction.APPROVED
    elif action == "reject":
        if not comment:
            raise unprocessable("Give a reason for rejecting", "reason_required")
        p.status = S.REJECTED
        p.rejected_by_id = actor.id
        p.rejection_reason = comment
        p.reviewed_by_id = actor.id
        p.reviewed_at = now
        rev = ReviewAction.REJECTED
    elif action == "publish":
        issues = completeness_issues(p, for_publish=True)
        if issues:
            raise unprocessable("This product isn't ready to publish", "incomplete", issues)
        p.status = S.PUBLISHED
        freshness.on_published(p, now)
        rev = ReviewAction.PUBLISHED
    elif action == "unpublish":
        p.status = S.APPROVED
        rev = ReviewAction.UNPUBLISHED
    elif action == "archive":
        p.status = S.ARCHIVED
        p.archived_at = now
        rev = ReviewAction.ARCHIVED
    elif action == "restore":
        p.status = S.DRAFT
        p.archived_at = None
        freshness.on_restored(p)
        p.approved_at = None
        p.approved_by_id = None
        p.submitted_by_id = None
        p.submitted_at = None
        rev = ReviewAction.RESTORED
    elif action == "reopen":
        p.status = S.DRAFT
        rev = ReviewAction.REOPENED
    elif action == "comment":
        if not comment:
            raise unprocessable("Write a comment", "comment_required")
        _log(db, p, actor, ReviewAction.COMMENT, None, None, comment)
        audit.record(db, actor_id=actor.id, action="product.comment", entity_type="product", entity_id=p.id, request=request)
        db.commit()
        return p
    else:  # pragma: no cover
        raise AppError(400, "unknown_action", "Unknown action")

    p.updated_by_id = actor.id
    _log(db, p, actor, rev, frm, p.status, comment)
    audit.record(
        db,
        actor_id=actor.id,
        action=f"product.{action}",
        entity_type="product",
        entity_id=p.id,
        details={"from": frm, "to": p.status, "comment": comment},
        request=request,
    )
    db.commit()
    db.refresh(p)
    return p
