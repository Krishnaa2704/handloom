"""Load clean sample data.

    python -m app.seed           # only if the catalogue is empty
    python -m app.seed --reset   # wipe app data and uploaded files, then reseed

Sample photos are placeholders: model photos recoloured per product (app/sample_photos),
or generated artwork (seed_art.py) if those files are missing. Replace before launch.
"""
import argparse
import io
import logging
import shutil
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from PIL import Image
from sqlalchemy import func, select, text

from .ai.jobs import build_prompt
from .ai.providers.base import GenerationRequest
from .ai.providers.mock import MockProvider
from .core.config import get_settings
from .core.enums import AIJobStatus, ImageKind, ImageStatus, ProductStatus as S, ReviewAction
from .core.storage import get_storage
from .core.text import slugify
from .database import SessionLocal
from .models import (
    AIGenerationJob,
    AIGenerationOutput,
    AuditLog,
    Category,
    Color,
    Enquiry,
    EnquiryItem,
    Material,
    NewsletterSubscriber,
    Product,
    ProductImage,
    ProductReview,
    ProductVariant,
    Tag,
    User,
)
from . import sample_photos
from .seed_art import render_saree
from .services.enquiries import new_reference
from .services.users import DEMO_UIDS, accounts, ensure_roles

log = logging.getLogger("handlooms.seed")

CATEGORIES = [
    ("Kanjivaram Silk", "Tamil Nadu", "Heavy mulberry silk with contrast borders, often joined by the korvai technique."),
    ("Banarasi", "Uttar Pradesh", "Brocade weaving from Varanasi known for zari jaal, buttis and rich pallus."),
    ("Pochampally Ikat", "Telangana", "Resist-dyed yarns woven into crisp geometric ikat patterns."),
    ("Gadwal", "Telangana", "Cotton body with silk borders and pallu, light to wear with a festive finish."),
    ("Chanderi", "Madhya Pradesh", "Sheer, lustrous silk-cotton with fine buttis and slim zari borders."),
    ("Maheshwari", "Madhya Pradesh", "Light fabrics with stripes, checks and a reversible border."),
    ("Jamdani", "West Bengal", "Motifs woven into fine muslin by hand, one by one, on the loom."),
    ("Tussar", "Jharkhand", "Wild silk with a natural golden sheen and textured hand."),
    ("Mangalagiri", "Andhra Pradesh", "Crisp cotton with nizam borders and clean zari lines."),
]
MATERIALS = [
    ("Mulberry Silk", "Smooth, lustrous silk from cultivated silkworms."),
    ("Katan Silk", "Plain-woven pure silk, the base of many Banarasi brocades."),
    ("Tussar Silk", "Wild silk with a deeper texture and matte golden tone."),
    ("Silk Cotton", "Silk and cotton blend: sheen with breathability."),
    ("Handloom Cotton", "Soft cotton suited to daily and summer wear."),
    ("Muslin Cotton", "Very fine, airy cotton."),
    ("Linen", "Textured, breathable linen."),
]
COLORS = [
    ("Rani Pink", "#C2185B"), ("Maroon", "#7B1E2B"), ("Mustard", "#D4A017"), ("Emerald", "#1F7A4D"),
    ("Royal Blue", "#2346A0"), ("Peacock Blue", "#0F6E7A"), ("Ivory", "#F3EBDD"), ("Black", "#1A1A1A"),
    ("Orange", "#E0662B"), ("Lavender", "#9C8CC4"), ("Mint", "#9FD6B8"), ("Wine", "#5B1A33"),
    ("Parrot Green", "#5BAA3C"), ("Gold", "#C9A227"), ("Red", "#B3202A"), ("Grey", "#8A8D93"),
    ("Peach", "#F2B38E"), ("Indigo", "#2A3278"),
]

# name, category, material, colour, secondary, price, compare, art spec, weave, border, pallu, zari, occasion, featured, availability
P = [
    ("Rani Pink Kanjivaram with Emerald Korvai Border", "Kanjivaram Silk", "Mulberry Silk", "Rani Pink", ["Emerald", "Gold"], 24500, 28900,
     dict(style="temple", body="#C2185B", border="#1F7A4D"), "Korvai", "Emerald temple border", "Rich pallu with zari bands and mango motifs", "Gold-tested zari", "Wedding", True, "in_stock"),
    ("Mustard Kanjivaram with Maroon Temple Border", "Kanjivaram Silk", "Mulberry Silk", "Mustard", ["Maroon"], 21800, None,
     dict(style="temple", body="#D4A017", border="#7B1E2B", zari="#E9CF7A"), "Korvai", "Maroon temple border", "Contrast pallu with rudraksha buttas", "Silver-gold zari", "Festive", True, "in_stock"),
    ("Peacock Blue Kanjivaram, Buttas All Over", "Kanjivaram Silk", "Mulberry Silk", "Peacock Blue", ["Wine"], 26400, 29900,
     dict(style="temple", body="#0F6E7A", border="#5B1A33"), "Korvai", "Wine rettai pettu border", "Zari pallu with peacock motifs", "Gold-tested zari", "Wedding", False, "made_to_order"),
    ("Maroon Katan Banarasi with Gold Jaal", "Banarasi", "Katan Silk", "Maroon", ["Gold"], 18900, 22500,
     dict(style="jaal", body="#7B1E2B", border="#5B1A33", accent="#E8C766"), "Kadwa brocade", "Floral zari border", "Heavy jaal pallu", "Antique gold zari", "Wedding", True, "in_stock"),
    ("Royal Blue Banarasi with Meenakari Jaal", "Banarasi", "Katan Silk", "Royal Blue", ["Rani Pink"], 16750, None,
     dict(style="jaal", body="#2346A0", border="#1B2B6B", accent="#E0578A"), "Kadwa brocade", "Meenakari floral border", "Jaal pallu with pink meena", "Gold zari with meenakari", "Festive", False, "in_stock"),
    ("Black Banarasi with Silver Jaal", "Banarasi", "Katan Silk", "Black", ["Grey"], 15400, 17900,
     dict(style="jaal", body="#1A1A1A", border="#2B2B2B", accent="#C8CCD4", zari="#C8CCD4"), "Cutwork", "Silver zari border", "Silver jaal pallu", "Silver zari", "Evening", False, "in_stock"),
    ("Indigo Pochampally Ikat Silk", "Pochampally Ikat", "Mulberry Silk", "Indigo", ["Ivory", "Red"], 12900, None,
     dict(style="ikat", body="#2A3278", border="#7B1E2B", accent="#F3EBDD"), "Double ikat", "Red ikat border", "Ikat pallu with diamond rows", "Thin zari lines", "Festive", True, "in_stock"),
    ("Red and Ivory Pochampally Ikat Cotton", "Pochampally Ikat", "Handloom Cotton", "Red", ["Ivory"], 4200, 4900,
     dict(style="ikat", body="#B3202A", border="#1A1A1A", accent="#F3EBDD", zari="#F3EBDD"), "Single ikat", "Black ikat border", "Striped ikat pallu", None, "Daily wear", False, "in_stock"),
    ("Parrot Green Ikat with Pink Border", "Pochampally Ikat", "Mulberry Silk", "Parrot Green", ["Rani Pink"], 13600, None,
     dict(style="ikat", body="#5BAA3C", border="#C2185B", accent="#FFF3C4"), "Double ikat", "Pink border with zari", "Ikat pallu with elephants", "Thin zari lines", "Festive", False, "made_to_order"),
    ("Ivory Gadwal with Red Silk Border", "Gadwal", "Silk Cotton", "Ivory", ["Red"], 9800, 11200,
     dict(style="checks", body="#F3EBDD", border="#B3202A", accent="#E4D6BE"), "Kupadam interlock", "Red silk temple border", "Silk pallu with zari bands", "Gold zari", "Festive", True, "in_stock"),
    ("Orange Gadwal Checks with Green Border", "Gadwal", "Silk Cotton", "Orange", ["Emerald"], 8900, None,
     dict(style="checks", body="#E0662B", border="#1F7A4D", accent="#C24F1C"), "Kupadam interlock", "Green silk border", "Zari-striped pallu", "Gold zari", "Pooja", False, "in_stock"),
    ("Mint Chanderi with Gold Buttis", "Chanderi", "Silk Cotton", "Mint", ["Gold"], 6400, 7200,
     dict(style="temple", body="#9FD6B8", border="#1F7A4D", zari="#C9A227", border_w=70), "Plain with extra-weft buttis", "Slim zari border", "Zari-striped pallu", "Gold zari", "Office & day events", False, "in_stock"),
    ("Peach Chanderi with Silver Border", "Chanderi", "Silk Cotton", "Peach", ["Grey"], 5900, None,
     dict(style="temple", body="#F2B38E", border="#8A8D93", zari="#E6E8EC", border_w=60), "Plain with extra-weft buttis", "Silver zari border", "Striped pallu", "Silver zari", "Office & day events", False, "in_stock"),
    ("Lavender Maheshwari Stripes", "Maheshwari", "Silk Cotton", "Lavender", ["Wine"], 4800, 5400,
     dict(style="stripes", body="#9C8CC4", border="#5B1A33", accent="#8676B3"), "Plain weave", "Reversible wine border", "Five-stripe pallu", "Thin zari", "Daily wear", False, "in_stock"),
    ("Wine Maheshwari with Zari Checks", "Maheshwari", "Silk Cotton", "Wine", ["Gold"], 5200, None,
     dict(style="checks", body="#5B1A33", border="#2A0E1A", accent="#7A2A4A"), "Plain weave", "Zari reversible border", "Zari pallu", "Gold zari", "Evening", False, "in_stock"),
    ("Ivory Jamdani with Red Motifs", "Jamdani", "Muslin Cotton", "Ivory", ["Red"], 11200, 12800,
     dict(style="jamdani", body="#F3EBDD", border="#B3202A", accent="#FFFFFF"), "Jamdani (extra weft)", "Red woven border", "Motif-dense pallu", None, "Festive", True, "in_stock"),
    ("Black Jamdani with White Florals", "Jamdani", "Muslin Cotton", "Black", ["Ivory"], 9600, None,
     dict(style="jamdani", body="#1A1A1A", border="#2B2B2B", accent="#F3EBDD", zari="#F3EBDD"), "Jamdani (extra weft)", "Woven white border", "Floral pallu", None, "Evening", False, "in_stock"),
    ("Natural Tussar with Maroon Pallu", "Tussar", "Tussar Silk", "Gold", ["Maroon"], 8700, 9900,
     dict(style="tussar", body="#C9A46A", border="#7B1E2B", accent="#8A5A2B", zari="#E9CF7A"), "Plain tussar", "Maroon woven border", "Maroon pallu with motifs", None, "Office & day events", False, "in_stock"),
    ("Tussar with Hand-painted Look Motifs", "Tussar", "Tussar Silk", "Mustard", ["Black"], 9400, None,
     dict(style="tussar", body="#D4A017", border="#1A1A1A", accent="#6B3E12"), "Plain tussar", "Black border", "Black pallu with woven ovals", None, "Festive", False, "made_to_order"),
    ("Emerald Mangalagiri with Nizam Border", "Mangalagiri", "Handloom Cotton", "Emerald", ["Gold"], 3600, 4100,
     dict(style="stripes", body="#1F7A4D", border="#0F4A2E", accent="#2A8D5C", border_w=80), "Plain weave", "Nizam zari border", "Zari-lined pallu", "Gold zari", "Daily wear", False, "in_stock"),
    ("Grey Mangalagiri with Red Border", "Mangalagiri", "Handloom Cotton", "Grey", ["Red"], 3200, None,
     dict(style="stripes", body="#8A8D93", border="#B3202A", accent="#9EA1A7", border_w=80), "Plain weave", "Red nizam border", "Striped pallu", "Thin zari", "Daily wear", False, "out_of_stock"),
    ("Red Kanjivaram Bridal with Gold Checks", "Kanjivaram Silk", "Mulberry Silk", "Red", ["Gold"], 38500, 42000,
     dict(style="checks", body="#B3202A", border="#C9A227", accent="#D4A017", zari="#F2DC8C"), "Korvai", "Wide gold zari border", "Grand pallu with yazhi motifs", "Gold-tested zari", "Wedding", True, "made_to_order"),
    ("Orange Banarasi Tissue with Floral Jaal", "Banarasi", "Katan Silk", "Orange", ["Gold"], 14200, None,
     dict(style="jaal", body="#E0662B", border="#B24A18", accent="#FBE3A2"), "Tissue brocade", "Floral zari border", "Tissue pallu", "Gold zari", "Festive", False, "in_stock"),
    ("Linen Saree in Indigo Stripes", "Maheshwari", "Linen", "Indigo", ["Ivory"], 3900, 4500,
     dict(style="stripes", body="#2A3278", border="#1B1F4A", accent="#F3EBDD", zari="#D8D4C8", border_w=60), "Plain weave", "Ivory stripe border", "Striped pallu", None, "Daily wear", False, "in_stock"),
]

CARE = "Dry clean only for the first wash. Store folded in a muslin cloth and refold every few months to protect the zari."
CARE_COTTON = "Gentle hand wash in cold water with mild detergent. Dry in shade and iron on medium heat."


def _dec(v):
    return Decimal(str(v)) if v is not None else None


def reset(db) -> None:
    tables = [
        "ai_generation_outputs", "ai_generation_jobs", "enquiry_items", "enquiries", "newsletter_subscribers",
        "product_reviews", "product_variants", "product_tags", "product_secondary_colors", "product_images",
        "products", "tags", "categories", "materials", "colors", "audit_logs",
    ]
    db.execute(text(f"TRUNCATE {', '.join(tables)} RESTART IDENTITY CASCADE"))
    db.commit()
    root = get_settings().media_root
    if root.exists():
        for child in root.iterdir():
            if child.is_dir():
                shutil.rmtree(child)
    log.info("Cleared catalogue data and uploads")


def _staff(db, key, email, name, role_names, roles):
    user = db.scalar(select(User).where(User.email == email))
    if user is None:
        user = User(email=email, full_name=name, is_active=True)
        user.roles = [roles[r] for r in role_names]
        db.add(user)
    user.firebase_uid = user.firebase_uid or DEMO_UIDS[key]
    db.flush()
    return user


def _try_firebase_logins() -> None:
    s = get_settings()
    if not s.firebase_auth_emulator_host:
        log.info("Not using the emulator; create real staff logins from the admin Users page.")
        return
    try:
        for key, email, pw, name in (
            ("admin", s.demo_admin_email, s.demo_admin_password, "Asha Admin"),
            ("worker", s.demo_worker_email, s.demo_worker_password, "Ravi Weaver"),
        ):
            if not accounts.exists(DEMO_UIDS[key]) and not accounts.get_uid_by_email(email):
                accounts.create(email, pw, name, uid=DEMO_UIDS[key])
        log.info("Firebase emulator logins ready")
    except Exception as exc:
        log.warning("Firebase emulator not reachable (%s). Logins will be created when the backend starts.", exc)


def _add_images(db, storage, p, spec, seed, uploader, status):
    # Placeholder model photos recoloured to the product's colour; drawn artwork if they're missing.
    if sample_photos.available():
        category = db.get(Category, p.category_id).name if p.category_id else ""
        full, close = sample_photos.render(category, spec["body"], seed)
        labels = ("sample photo, full length", "sample photo, drape close-up")
    else:
        full, close = render_saree(spec, seed)
        labels = ("full drape", "border and pallu close-up")
    imgs = []
    for order, (data, label) in enumerate(zip((full, close), labels)):
        st = storage.save_bytes(data, original_filename=f"sample-{p.slug}-{order + 1}.jpg")
        img = ProductImage(
            product_id=p.id, kind=ImageKind.ORIGINAL.value, status=status, storage_key=st.storage_key,
            thumb_key=st.thumb_key, original_filename=st.original_filename, content_type=st.content_type,
            file_size=st.file_size, width=st.width, height=st.height, checksum=st.checksum, sort_order=order,
            alt_text=f"{p.name}, {label}", uploaded_by_id=uploader.id,
        )
        db.add(img)
        imgs.append(img)
    db.flush()
    return imgs


def _make_product(db, row, idx, creator, lookups, status, storage, now, image_status=ImageStatus.APPROVED.value):
    (name, cat, mat, col, sec, price, compare, spec, weave, border, pallu, zari, occasion, featured, avail) = row
    categories, materials, colors = lookups
    category = categories[cat]
    is_cotton = "Cotton" in mat or mat == "Linen"
    p = Product(
        sku=f"HL-{''.join(w[0] for w in cat.split())}-{1000 + idx}",
        name=name,
        slug=slugify(name),
        short_description=f"{col} {mat.lower()} saree with {border.lower()}.",
        description=(
            f"A {col.lower()} {mat.lower()} saree in the {cat} tradition. "
            f"The border is {border.lower()} and the pallu has {pallu.lower()}. "
            + (f"Zari: {zari.lower()}. " if zari else "")
            + "Each piece is photographed and checked by our team before it is listed."
        ),
        status=status,
        price=_dec(price),
        compare_at_price=_dec(compare),
        availability=avail,
        stock_quantity={"in_stock": 3 + idx % 5, "made_to_order": None, "out_of_stock": 0}[avail],
        is_featured=featured,
        category_id=category.id,
        material_id=materials[mat].id,
        primary_color_id=colors[col].id,
        pattern={"temple": "temple buttas", "jaal": "floral jaal", "ikat": "diamond ikat", "checks": "small checks",
                 "stripes": "stripes", "jamdani": "floral jamdani motifs", "tussar": "woven ovals"}[spec["style"]],
        occasion=occasion,
        region=category.region if idx % 3 != 2 else None,
        handloom_verified=idx % 3 != 2,
        search_keywords=f"{cat.lower()}, {mat.lower()}, {col.lower()}, {occasion.lower()}",
        weave_type=weave,
        border_type=border,
        pallu_details=pallu,
        zari_details=zari,
        length_m=Decimal("6.30") if not is_cotton else Decimal("5.50"),
        width_m=Decimal("1.18"),
        has_blouse_piece=idx % 4 != 3,
        blouse_description=None if idx % 4 == 3 else f"0.8 m running blouse in {col.lower()}",
        care_instructions=CARE_COTTON if is_cotton else CARE,
        created_by_id=creator.id,
        updated_by_id=creator.id,
    )
    p.secondary_colors = [colors[c] for c in sec]
    tags = []
    for t in (cat, mat, occasion):
        tag = db.scalar(select(Tag).where(Tag.slug == slugify(t)))
        if tag is None:
            tag = Tag(name=t, slug=slugify(t))
            db.add(tag)
            db.flush()
        tags.append(tag)
    p.tags = tags
    db.add(p)
    db.flush()
    imgs = _add_images(db, storage, p, spec, idx * 7 + 3, creator, image_status)
    return p, imgs


# Sample opening counts (shop, warehouse) cycling through every public availability state:
# available, limited, not yet counted ("confirm"), sold out, available, warehouse only.
SAMPLE_COUNTS = [(4, 10), (1, 0), None, (0, 0), (2, 6), (0, 3)]


def seed_inventory(db, products, admin, worker) -> None:
    """Main Shop and Warehouse, the demo worker assigned to the shop, and opening counts.

    Uses the same transactional ledger as real stock operations (opening_count movements),
    so sample stock follows every inventory rule. Counts are illustrative only.
    """
    from .models import Location, WorkerLocation
    from .services.inventory import Line, apply_lines, resolve_sku

    if db.scalar(select(func.count(Location.id))):
        return
    shop = Location(code="SHOP", name="Main Shop", kind="shop")
    warehouse = Location(code="WH", name="Warehouse", kind="warehouse")
    db.add_all([shop, warehouse])
    db.flush()
    db.add(WorkerLocation(user_id=worker.id, location_id=shop.id, is_current=True, assigned_by_id=admin.id))
    lines = []
    for idx, p in enumerate(products):
        counts = SAMPLE_COUNTS[idx % len(SAMPLE_COUNTS)]
        if counts is None:
            continue
        skus = [v.sku for v in p.variants] or [p.sku]
        for sku in skus:
            item = resolve_sku(db, sku)
            for loc, qty in zip((shop, warehouse), counts):
                lines.append(Line(location_id=loc.id, item=item, kind="opening_count", set_to=qty,
                                  reason="Sample opening count", reference="SEED"))
    apply_lines(db, lines, admin.id)
    db.commit()


def seed_site_content(db) -> None:
    """Website defaults (idempotent): settings row, homepage sections in the current order,
    a sample announcement. No testimonials or other invented content."""
    from .models import HomepageSection
    from .schemas.site import SECTION_KEYS
    from .services.site_settings import get_site_settings

    row = get_site_settings(db)
    if row.announcement_text is None:
        row.announcement_text = "New sarees are added every week. Ask us on WhatsApp to confirm availability."
    if db.scalar(select(func.count(HomepageSection.id))) == 0:
        db.add_all(HomepageSection(key=k, position=i, is_visible=True) for i, k in enumerate(SECTION_KEYS))
    db.commit()


def seed(db, do_reset: bool) -> None:
    if do_reset:
        reset(db)
    elif db.scalar(select(func.count(Product.id))):
        seed_site_content(db)
        log.info("Catalogue already has products. Use --reset to reload sample data.")
        return
    s = get_settings()
    storage = get_storage()
    now = datetime.now(timezone.utc)
    roles = ensure_roles(db)
    admin = _staff(db, "admin", s.demo_admin_email, "Asha Admin", ["admin"], roles)
    worker = _staff(db, "worker", s.demo_worker_email, "Ravi Weaver", ["worker"], roles)

    categories = {}
    for i, (name, region, desc) in enumerate(CATEGORIES):
        c = Category(name=name, slug=slugify(name), region=region, description=desc, sort_order=i)
        db.add(c)
        categories[name] = c
    materials = {n: Material(name=n, slug=slugify(n), description=d) for n, d in MATERIALS}
    colors = {n: Color(name=n, slug=slugify(n), hex=h) for n, h in COLORS}
    db.add_all([*materials.values(), *colors.values()])
    db.flush()
    lookups = (categories, materials, colors)

    published = []
    for idx, row in enumerate(P):
        p, imgs = _make_product(db, row, idx, admin, lookups, S.PUBLISHED.value, storage, now)
        p.approved_by_id = admin.id
        p.approved_at = now - timedelta(days=len(P) - idx, hours=2)
        p.published_at = now - timedelta(days=len(P) - idx)
        p.media_published_at = p.published_at
        for img in imgs:
            img.approved_at = p.approved_at
        if idx in (2, 5):  # sample: older listings that later received new photos
            p.media_published_at = now - timedelta(hours=idx)
        db.add(ProductReview(product_id=p.id, author_id=admin.id, action=ReviewAction.PUBLISHED.value,
                             from_status=S.APPROVED.value, to_status=S.PUBLISHED.value))
        if idx in (0, 3):
            p.variants = [
                ProductVariant(name="With stitched blouse", sku=f"{p.sku}-STB", price_override=p.price + 2500, availability="made_to_order", sort_order=0),
                ProductVariant(name="With unstitched blouse piece", sku=f"{p.sku}-UNB", availability="in_stock", sort_order=1),
            ]
        published.append((p, imgs))

    # AI previews: one approved (shown on site), one waiting for review.
    provider = MockProvider()
    for (p, imgs), approve in ((published[0], True), (published[6], False)):
        params = {"model_style": "classic", "pose": "standing", "background": "heritage_courtyard" if approve else "studio",
                  "lighting": "soft_daylight", "notes": None}
        job = AIGenerationJob(product_id=p.id, source_image_id=imgs[0].id, requested_by_id=admin.id, provider=provider.name,
                              status=AIJobStatus.SUCCEEDED.value, prompt=build_prompt(p, params), params=params, attempts=1,
                              started_at=now - timedelta(hours=3), finished_at=now - timedelta(hours=3))
        db.add(job)
        db.flush()
        with storage.read_image(imgs[0].storage_key) as src:
            src.load()
            result = provider.generate(GenerationRequest(source=src, prompt=job.prompt, params=params))
        st = storage.save_bytes(result.image_bytes, original_filename=f"ai-preview-job-{job.id}.jpg")
        status = ImageStatus.APPROVED.value if approve else ImageStatus.PENDING.value
        ai_img = ProductImage(product_id=p.id, kind=ImageKind.AI_GENERATED.value, status=status, storage_key=st.storage_key,
                              thumb_key=st.thumb_key, original_filename=st.original_filename, content_type=st.content_type,
                              file_size=st.file_size, width=st.width, height=st.height, checksum=st.checksum, sort_order=10,
                              alt_text=f"AI-generated model preview of {p.name}", uploaded_by_id=admin.id)
        db.add(ai_img)
        db.flush()
        db.add(AIGenerationOutput(job_id=job.id, image_id=ai_img.id, review_status=status, metadata_json=result.metadata,
                                  reviewed_by_id=admin.id if approve else None, reviewed_at=now if approve else None))

    # A failed job to show retry handling.
    failed = AIGenerationJob(product_id=published[3][0].id, source_image_id=published[3][1][0].id, requested_by_id=admin.id,
                             provider="mock", status=AIJobStatus.FAILED.value, attempts=1,
                             prompt=build_prompt(published[3][0], {"model_style": "bridal", "pose": "seated", "background": "temple_corridor", "lighting": "warm_evening"}),
                             params={"model_style": "bridal", "pose": "seated", "background": "temple_corridor", "lighting": "warm_evening", "notes": None},
                             error_message="Provider timed out (sample failure). Retry to run it again.",
                             started_at=now - timedelta(hours=1), finished_at=now - timedelta(hours=1))
    db.add(failed)

    # Worker pipeline in different states.
    worker_rows = [
        (("Sea Green Kanjivaram with Pink Border", "Kanjivaram Silk", "Mulberry Silk", "Emerald", ["Rani Pink"], 23800, None,
          dict(style="temple", body="#2E8B6E", border="#C2185B"), "Korvai", "Pink temple border", "Zari pallu with parrots", "Gold-tested zari", "Wedding", False, "in_stock"),
         S.SUBMITTED.value, None),
        (("Yellow Ikat Silk with Black Border", "Pochampally Ikat", "Mulberry Silk", "Mustard", ["Black"], 11900, None,
          dict(style="ikat", body="#E0B21C", border="#1A1A1A", accent="#7B1E2B"), "Double ikat", "Black ikat border", "Ikat pallu", "Thin zari lines", "Festive", False, "in_stock"),
         S.UNDER_REVIEW.value, None),
        (("Pink Chanderi with Silver Buttis", "Chanderi", "Silk Cotton", "Rani Pink", [], 1200, None,
          dict(style="temple", body="#E58AB0", border="#8A8D93", zari="#E6E8EC", border_w=60), "Plain with extra-weft buttis", "Silver border", "Striped pallu", "Silver zari", "Office & day events", False, "in_stock"),
         S.CHANGES_REQUESTED.value, "The price looks too low for Chanderi silk cotton, and please add a close-up of the pallu."),
        (("Blue Cotton Saree Draft", "Mangalagiri", "Handloom Cotton", "Royal Blue", [], 2900, None,
          dict(style="stripes", body="#2346A0", border="#1A1A1A", accent="#3557B8", border_w=70), "Plain weave", "Black border", "Striped pallu", None, "Daily wear", False, "in_stock"),
         S.DRAFT.value, None),
        (("Printed Georgette Saree", "Banarasi", "Katan Silk", "Lavender", [], 2500, None,
          dict(style="jaal", body="#9C8CC4", border="#5B1A33", accent="#FFFFFF"), "Printed", "Printed border", "Printed pallu", None, "Party", False, "in_stock"),
         S.REJECTED.value, "This is a printed saree, not a handloom weave, so it doesn't fit the catalogue."),
    ]
    for j, (row, status, note) in enumerate(worker_rows):
        p, _ = _make_product(db, row, 100 + j, worker, lookups, status, storage, now, image_status=ImageStatus.PENDING.value)
        p.handloom_verified = False
        p.region = None
        p.stock_quantity = None
        db.add(ProductReview(product_id=p.id, author_id=worker.id, action=ReviewAction.CREATED.value, to_status=S.DRAFT.value))
        if status != S.DRAFT.value:
            p.submitted_by_id = worker.id
            p.submitted_at = now - timedelta(hours=20 - j)
            db.add(ProductReview(product_id=p.id, author_id=worker.id, action=ReviewAction.SUBMITTED.value,
                                 from_status=S.DRAFT.value, to_status=S.SUBMITTED.value))
        if status == S.UNDER_REVIEW.value:
            db.add(ProductReview(product_id=p.id, author_id=admin.id, action=ReviewAction.REVIEW_STARTED.value,
                                 from_status=S.SUBMITTED.value, to_status=status))
        if status == S.CHANGES_REQUESTED.value:
            db.add(ProductReview(product_id=p.id, author_id=admin.id, action=ReviewAction.CHANGES_REQUESTED.value,
                                 from_status=S.SUBMITTED.value, to_status=status, comment=note))
        if status == S.REJECTED.value:
            p.rejected_by_id = admin.id
            p.rejection_reason = note
            db.add(ProductReview(product_id=p.id, author_id=admin.id, action=ReviewAction.REJECTED.value,
                                 from_status=S.SUBMITTED.value, to_status=status, comment=note))

    # Leads.
    e1 = Enquiry(reference=new_reference(db), name="Meera Iyer", email="meera@example.com", phone="+91 98450 00001", city="Chennai",
                 message="Is the blouse stitching available in 10 days?", channel="form")
    e1.items = [EnquiryItem(product_id=published[0][0].id, product_name=published[0][0].name, product_sku=published[0][0].sku,
                            product_slug=published[0][0].slug, price_at_enquiry=f"₹{float(published[0][0].price):,.0f}")]
    e2 = Enquiry(reference=new_reference(db), channel="whatsapp", status="initiated", message=None)
    e2.items = [EnquiryItem(product_id=published[6][0].id, product_name=published[6][0].name, product_sku=published[6][0].sku,
                            product_slug=published[6][0].slug, price_at_enquiry=f"₹{float(published[6][0].price):,.0f}")]
    e3 = Enquiry(reference=new_reference(db), name="Farah Khan", email="farah@example.com", message="Looking for a maroon Banarasi under ₹20,000.",
                 channel="form", status="contacted", handled_by_id=admin.id, staff_notes="Shared 3 options on email.")
    e4 = Enquiry(reference=new_reference(db), enquiry_type="wholesale", business_name="Lakshmi Silks", name="Lakshmi Rao",
                 phone="+91 98480 00002", city="Vijayawada", channel="form",
                 message="Need assorted colours for our Diwali stock. Delivery before 20th.")
    e4.items = [EnquiryItem(product_id=p.id, product_name=p.name, product_sku=p.sku, product_slug=p.slug, quantity=q,
                            price_at_enquiry=f"₹{float(p.price):,.0f}") for (p, _), q in ((published[1], 20), (published[4], 15))]
    db.add_all([e1, e2, e3, e4, NewsletterSubscriber(email="subscriber@example.com")])
    db.add(AuditLog(actor_id=admin.id, action="seed.load", entity_type="system", details={"products": len(P) + len(worker_rows)}))
    db.commit()
    seed_site_content(db)
    seed_inventory(db, [p for p, _ in published], admin, worker)
    log.info("Seeded %d published sarees, %d worker submissions, 3 AI jobs, 4 enquiries", len(P), len(worker_rows))
    _try_firebase_logins()


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    parser = argparse.ArgumentParser(description="Load Handlooms sample data")
    parser.add_argument("--reset", action="store_true", help="Delete catalogue data and uploads first")
    args = parser.parse_args()
    if get_settings().is_production:
        raise SystemExit("Refusing to seed sample data in production")
    with SessionLocal() as db:
        seed(db, args.reset)
    s = get_settings()
    print("\nDemo staff logins")
    print(f"  Admin : {s.demo_admin_email} / {s.demo_admin_password}  (two-step verification on first sign-in)")
    print(f"  Worker: {s.demo_worker_email} / {s.demo_worker_password}")


if __name__ == "__main__":
    main()
