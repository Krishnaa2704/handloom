"""Rule-based product assistant.

Checks drafts for missing or suspicious details and drafts copy using *only*
what staff already entered. It never invents price, material or origin, and
nothing is saved until a person applies a suggestion.
"""
from PIL import ImageFilter, ImageStat

from ..core.enums import ImageKind, ImageStatus
from ..core.storage import get_storage
from ..models import Product
from ..schemas.product import AssistIssue, AssistResult, AssistSuggestions
from ..services.workflow import completeness_issues

ORIGIN_WORDS = ("handloom", "handwoven", "hand-woven", "hand woven", "silk mark", "gi tag", "geographical indication")


def _image_checks(p: Product) -> list[AssistIssue]:
    issues: list[AssistIssue] = []
    originals = [i for i in p.images if i.kind == ImageKind.ORIGINAL and i.status != ImageStatus.REJECTED]
    if 0 < len(originals) < 2:
        issues.append(AssistIssue(field="images", severity="warning",
                                  message="Add at least two photos: the full drape and a close-up of the border or pallu"))
    storage = get_storage()
    for n, img in enumerate(originals, start=1):
        label = f"Photo {n}"
        if min(img.width, img.height) < 800:
            issues.append(AssistIssue(field=f"images.{img.id}", severity="warning",
                                      message=f"{label} is small ({img.width}×{img.height}); 1200px or more looks sharper"))
        if img.width > img.height * 1.15:
            issues.append(AssistIssue(field=f"images.{img.id}", severity="info",
                                      message=f"{label} is landscape; portrait photos fill the product cards better"))
        try:
            with storage.read_image(img.thumb_key) as pil:
                gray = pil.convert("L")
                brightness = ImageStat.Stat(gray).mean[0]
                edges = ImageStat.Stat(gray.filter(ImageFilter.FIND_EDGES)).stddev[0]
        except Exception:
            issues.append(AssistIssue(field=f"images.{img.id}", severity="error", message=f"{label} file is missing or unreadable"))
            continue
        if brightness < 45:
            issues.append(AssistIssue(field=f"images.{img.id}", severity="warning", message=f"{label} looks too dark"))
        elif brightness > 238:
            issues.append(AssistIssue(field=f"images.{img.id}", severity="warning", message=f"{label} looks overexposed"))
        if edges < 6:
            issues.append(AssistIssue(field=f"images.{img.id}", severity="warning", message=f"{label} may be blurry"))
    return issues


def analyse(p: Product) -> AssistResult:
    issues = [AssistIssue(field=i["field"], severity="error", message=i["message"]) for i in completeness_issues(p)]
    price = float(p.price or 0)
    material = (p.material.name if p.material else "").lower()
    color = p.primary_color.name if p.primary_color else None

    if p.compare_at_price and price and float(p.compare_at_price) > price * 3:
        issues.append(AssistIssue(field="compare_at_price", severity="warning",
                                  message="Compare-at price is more than 3× the price; check it isn't a typo"))
    if "silk" in material and 0 < price < 1500:
        issues.append(AssistIssue(field="price", severity="warning",
                                  message=f"₹{price:,.0f} is unusually low for {p.material.name}; confirm the price or the fabric"))
    if price > 500000:
        issues.append(AssistIssue(field="price", severity="warning", message="Price is above ₹5,00,000; confirm it"))
    if p.length_m is not None and not (4.5 <= float(p.length_m) <= 9.5):
        issues.append(AssistIssue(field="length_m", severity="warning", message="Saree length is usually between 5 and 9 metres"))
    if p.width_m is not None and not (0.9 <= float(p.width_m) <= 1.4):
        issues.append(AssistIssue(field="width_m", severity="warning", message="Saree width is usually between 1 and 1.3 metres"))
    if p.has_blouse_piece and not p.blouse_description:
        issues.append(AssistIssue(field="blouse_description", severity="info", message="Describe the blouse piece (length, colour, running or contrast)"))
    for field, label in (("weave_type", "weave"), ("border_type", "border"), ("pallu_details", "pallu"), ("care_instructions", "care instructions")):
        if not getattr(p, field):
            issues.append(AssistIssue(field=field, severity="info", message=f"Add the {label}; shoppers look for it"))
    text = " ".join(filter(None, [p.name, p.short_description, p.description])).lower()
    if not p.handloom_verified and any(w in text for w in ORIGIN_WORDS):
        issues.append(AssistIssue(field="description", severity="warning",
                                  message="The text makes handloom or certification claims but origin isn't marked verified. Verify it or reword."))
    if p.region and not p.handloom_verified:
        issues.append(AssistIssue(field="region", severity="info",
                                  message="Region is hidden on the site until handloom origin is verified"))
    if color and color.lower() not in text:
        issues.append(AssistIssue(field="name", severity="info", message=f"Mention the colour ({color}) in the name or description"))
    issues += _image_checks(p)

    # ---- suggestions from existing fields only ----
    parts = [color, p.material.name if p.material else None]
    noun = " ".join(x for x in parts if x) or "This"
    short = f"{noun} saree"
    if p.weave_type:
        short += f" in {p.weave_type.lower()} weave"
    if p.border_type:
        short += f" with {p.border_type.lower()}"
    short = short[:300] + "."

    paras = []
    lead = f"A {noun.lower()} saree" if noun != "This" else "A saree"
    if p.pattern:
        lead += f" featuring {p.pattern.lower()}"
    paras.append(lead + ".")
    details = []
    if p.border_type:
        details.append(f"The border is {p.border_type.lower()}")
    if p.pallu_details:
        details.append(f"the pallu has {p.pallu_details.lower()}")
    if p.zari_details:
        details.append(f"zari: {p.zari_details.lower()}")
    if details:
        paras.append("; ".join(details).capitalize() + ".")
    if p.length_m:
        size = f"Length {float(p.length_m):g} m"
        if p.width_m:
            size += f", width {float(p.width_m):g} m"
        paras.append(size + ".")
    if p.has_blouse_piece:
        paras.append(f"Comes with a blouse piece{': ' + p.blouse_description if p.blouse_description else ''}.")
    if p.occasion:
        paras.append(f"Suited to {p.occasion.lower()}.")

    tags = []
    for t in (p.category.name if p.category else None, p.material.name if p.material else None, color, p.occasion, p.weave_type):
        if t and t not in tags:
            tags.append(t)
    keywords = ", ".join(dict.fromkeys(x.lower() for x in tags + ([p.pattern] if p.pattern else [])))
    alt = {}
    for n, img in enumerate([i for i in p.images if i.kind == ImageKind.ORIGINAL], start=1):
        alt[img.id] = f"{p.name}: {noun.lower()} saree, photo {n}"[:300]

    has_errors = any(i.severity == "error" for i in issues)
    return AssistResult(
        ready_to_submit=not has_errors,
        issues=issues,
        suggestions=AssistSuggestions(
            short_description=short,
            description="\n\n".join(paras),
            tags=tags,
            search_keywords=keywords or None,
            alt_texts=alt,
        ),
        note="Suggestions only reuse details already entered. Review them before applying; nothing is saved automatically.",
    )
