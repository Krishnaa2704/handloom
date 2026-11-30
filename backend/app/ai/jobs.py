"""AI model-preview jobs: queue, run, retry, review."""
import logging
import threading
from datetime import datetime, timedelta, timezone

from fastapi import Request
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..core import audit
from ..core.config import get_settings
from ..core.enums import AIJobStatus as J, ImageKind, ImageStatus, ProductStatus as S
from ..core.errors import AppError, not_found
from ..core.security import CurrentUser
from ..core.storage import get_storage
from ..database import SessionLocal
from ..models import AIGenerationJob, AIGenerationOutput, Product, ProductImage
from ..schemas.ai import AIJobCreate, AIJobOut, AIOutputOut
from ..services.serializers import image_staff, user_ref
from .providers import GenerationRequest, ProviderError, get_provider

logger = logging.getLogger("handlooms.ai")


def build_prompt(p: Product, params: dict) -> str:
    color = p.primary_color.name if p.primary_color else "the"
    material = p.material.name if p.material else "saree"
    lines = [
        f"Show a model wearing this exact {color.lower()} {material.lower()} saree.",
        "Preserve the saree exactly: colour, pattern, border, pallu, fabric texture and zari details must match the reference photo.",
        "Do not add, remove or recolour any motif. Do not change the drape length or border width.",
        f"Model style: {params['model_style']}. Pose: {params['pose'].replace('_', ' ')}.",
        f"Background: {params['background'].replace('_', ' ')}. Lighting: {params['lighting'].replace('_', ' ')}.",
        "Photorealistic catalogue image. No text, logos or watermarks.",
    ]
    if params.get("notes"):
        lines.append(f"Additional direction: {params['notes']}")
    return "\n".join(lines)


def job_out(job: AIGenerationJob) -> AIJobOut:
    return AIJobOut(
        id=job.id,
        product_id=job.product_id,
        product_name=job.product.name,
        product_status=job.product.status,
        source_image=image_staff(job.source_image) if job.source_image else None,
        requested_by=user_ref(job.requested_by),
        provider=job.provider,
        status=job.status,
        prompt=job.prompt,
        params=job.params,
        attempts=job.attempts,
        error_message=job.error_message,
        started_at=job.started_at,
        finished_at=job.finished_at,
        created_at=job.created_at,
        outputs=[
            AIOutputOut(
                id=o.id,
                review_status=o.review_status,
                rejection_reason=o.rejection_reason,
                reviewed_at=o.reviewed_at,
                image=image_staff(o.image) if o.image else None,
                metadata=o.metadata_json,
            )
            for o in job.outputs
        ],
        can_retry=job.status in (J.FAILED, J.CANCELLED) and job.attempts < get_settings().ai_max_attempts,
    )


def get_job(db: Session, job_id: int) -> AIGenerationJob:
    job = db.get(AIGenerationJob, job_id)
    if job is None:
        raise not_found("AI job")
    return job


def create_job(db: Session, data: AIJobCreate, actor: CurrentUser, request: Request) -> AIGenerationJob:
    settings = get_settings()
    if settings.ai_provider == "disabled":
        raise AppError(503, "ai_disabled", "AI previews are turned off on this server")
    p = db.get(Product, data.product_id)
    if p is None:
        raise not_found("Product")
    if p.status in (S.ARCHIVED, S.REJECTED):
        raise AppError(409, "product_not_eligible", "Restore or reopen this product before generating previews")
    src = db.get(ProductImage, data.source_image_id)
    if src is None or src.product_id != p.id or src.kind != ImageKind.ORIGINAL or src.status == ImageStatus.REJECTED:
        raise AppError(422, "invalid_source_image", "Choose one of this product's original photos")
    since = datetime.now(timezone.utc) - timedelta(days=1)
    used = db.scalar(
        select(func.count(AIGenerationJob.id)).where(
            AIGenerationJob.requested_by_id == actor.id, AIGenerationJob.created_at >= since
        )
    )
    if used >= settings.ai_daily_limit_per_user:
        raise AppError(429, "ai_quota_reached", f"Daily limit of {settings.ai_daily_limit_per_user} previews reached. Try again tomorrow.")
    params = data.model_dump(exclude={"product_id", "source_image_id"})
    job = AIGenerationJob(
        product_id=p.id,
        source_image_id=src.id,
        requested_by_id=actor.id,
        provider=get_provider().name,
        status=J.QUEUED.value,
        prompt=build_prompt(p, params),
        params=params,
    )
    db.add(job)
    db.flush()
    audit.record(db, actor_id=actor.id, action="ai.job.create", entity_type="ai_job", entity_id=job.id,
                 details={"product_id": p.id, "provider": job.provider, "params": params}, request=request)
    db.commit()
    db.refresh(job)
    return job


def process_job(job_id: int) -> None:
    """Run one job in its own session (called from a background task)."""
    db = SessionLocal()
    storage = get_storage()
    saved_keys: list[str] = []
    try:
        job = db.get(AIGenerationJob, job_id)
        if job is None or job.status != J.QUEUED:
            return
        job.status = J.RUNNING.value
        job.started_at = datetime.now(timezone.utc)
        job.attempts += 1
        job.error_message = None
        db.commit()

        src = job.source_image
        if src is None:
            raise ProviderError("The source photo was deleted")
        p = job.product
        with storage.read_image(src.storage_key) as source:
            source.load()
            result = get_provider().generate(
                GenerationRequest(source=source, prompt=job.prompt, params=job.params, product={"id": p.id, "name": p.name})
            )
        stored = storage.save_bytes(result.image_bytes, original_filename=f"ai-preview-job-{job.id}.jpg")
        saved_keys = [stored.storage_key, stored.thumb_key]
        order = max((i.sort_order for i in p.images), default=0) + 1
        img = ProductImage(
            product_id=p.id,
            kind=ImageKind.AI_GENERATED.value,
            status=ImageStatus.PENDING.value,
            storage_key=stored.storage_key,
            thumb_key=stored.thumb_key,
            original_filename=stored.original_filename,
            content_type=stored.content_type,
            file_size=stored.file_size,
            width=stored.width,
            height=stored.height,
            checksum=stored.checksum,
            sort_order=order,
            alt_text=f"AI-generated model preview of {p.name}"[:300],
            uploaded_by_id=job.requested_by_id,
        )
        db.add(img)
        db.flush()
        db.add(AIGenerationOutput(job_id=job.id, image_id=img.id, metadata_json={**result.metadata, "prompt": job.prompt}))
        job.status = J.SUCCEEDED.value
        job.finished_at = datetime.now(timezone.utc)
        audit.record(db, actor_id=job.requested_by_id, action="ai.job.succeeded", entity_type="ai_job", entity_id=job.id,
                     details={"image_id": img.id})
        db.commit()
    except Exception as exc:
        db.rollback()
        storage.delete(*saved_keys)
        logger.warning("AI job %s failed: %s", job_id, exc)
        job = db.get(AIGenerationJob, job_id)
        if job is not None:
            job.status = J.FAILED.value
            job.finished_at = datetime.now(timezone.utc)
            job.error_message = str(exc)[:500] if isinstance(exc, ProviderError) else "Generation failed. Check the server log and retry."
            audit.record(db, actor_id=job.requested_by_id, action="ai.job.failed", entity_type="ai_job", entity_id=job.id,
                         details={"error": job.error_message})
            db.commit()
    finally:
        db.close()


def retry_job(db: Session, job: AIGenerationJob, actor: CurrentUser, request: Request) -> AIGenerationJob:
    if job.status not in (J.FAILED, J.CANCELLED):
        raise AppError(409, "not_retryable", "Only failed or cancelled jobs can be retried")
    if job.attempts >= get_settings().ai_max_attempts:
        raise AppError(409, "max_attempts", "This job reached its retry limit. Create a new request.")
    job.status = J.QUEUED.value
    job.error_message = None
    audit.record(db, actor_id=actor.id, action="ai.job.retry", entity_type="ai_job", entity_id=job.id, request=request)
    db.commit()
    return job


def cancel_job(db: Session, job: AIGenerationJob, actor: CurrentUser, request: Request) -> AIGenerationJob:
    if job.status != J.QUEUED:
        raise AppError(409, "not_cancellable", "Only queued jobs can be cancelled")
    job.status = J.CANCELLED.value
    job.finished_at = datetime.now(timezone.utc)
    audit.record(db, actor_id=actor.id, action="ai.job.cancel", entity_type="ai_job", entity_id=job.id, request=request)
    db.commit()
    return job


def review_output(db: Session, output_id: int, approve: bool, reason: str | None, actor: CurrentUser, request: Request) -> AIGenerationOutput:
    out = db.get(AIGenerationOutput, output_id)
    if out is None:
        raise not_found("AI output")
    if out.review_status != ImageStatus.PENDING:
        raise AppError(409, "already_reviewed", "This preview was already reviewed")
    if out.image is None:
        raise AppError(409, "image_missing", "The generated image no longer exists")
    out.review_status = (ImageStatus.APPROVED if approve else ImageStatus.REJECTED).value
    out.reviewed_by_id = actor.id
    out.reviewed_at = datetime.now(timezone.utc)
    out.rejection_reason = None if approve else reason
    out.image.status = out.review_status
    if approve:
        out.image.approved_at = out.reviewed_at  # AI previews never bump photo freshness
    audit.record(db, actor_id=actor.id, action="ai.output.approve" if approve else "ai.output.reject",
                 entity_type="ai_output", entity_id=out.id,
                 details={"job_id": out.job_id, "image_id": out.image_id, "reason": reason}, request=request)
    db.commit()
    db.refresh(out)
    return out


def recover_and_resume() -> None:
    """At start-up: fail jobs interrupted by a restart, then run queued ones."""
    db = SessionLocal()
    try:
        for job in db.scalars(select(AIGenerationJob).where(AIGenerationJob.status == J.RUNNING.value)):
            job.status = J.FAILED.value
            job.error_message = "Interrupted by a server restart. Retry to run it again."
            job.finished_at = datetime.now(timezone.utc)
        db.commit()
        queued = list(db.scalars(select(AIGenerationJob.id).where(AIGenerationJob.status == J.QUEUED.value)))
    except Exception as exc:  # database may not be migrated yet
        logger.warning("Skipping AI job recovery: %s", exc)
        return
    finally:
        db.close()
    if queued:
        threading.Thread(target=lambda: [process_job(j) for j in queued], daemon=True).start()
