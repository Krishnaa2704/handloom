"""Placeholder model photographs for the sample catalogue.

Five base images (supplied by the owner for local testing) are recoloured per
sample product so each listing's photo matches its colour. Only the saree's
main colour is shifted: faces, blouses, borders and jewellery are left alone.

These exist for development and demos only. Replace them with real product
photographs through the worker/admin upload flow before launch.
"""
import io
from dataclasses import dataclass
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFilter

DIR = Path(__file__).resolve().parent


@dataclass(frozen=True)
class Base:
    file: str
    hue: int  # dominant saree hue on PIL's 0-255 scale
    window: int  # how far from that hue still counts as the saree body
    min_sat: int  # ignore greyish pixels (skin, background, gold)
    head: float  # top fraction of the image left untouched (face, hair, jewellery)
    recolour: bool = True


BASES = {
    "silk": Base("base-silk-blue-pink.jpg", hue=226, window=13, min_sat=120, head=0.42),
    "brocade": Base("base-navy-floral.jpg", hue=157, window=18, min_sat=70, head=0.40),
    "festive": Base("base-orange-festive.jpg", hue=21, window=11, min_sat=175, head=0.22),
    "light": Base("base-light-drape.jpg", hue=62, window=30, min_sat=45, head=0.20),
    "ivory": Base("base-ivory-red-border.jpg", hue=0, window=0, min_sat=0, head=0, recolour=False),
}

# Which drape suits which weave.
CATEGORY_BASES = {
    "Kanjivaram Silk": ("silk", "festive"),
    "Banarasi": ("brocade", "silk"),
    "Pochampally Ikat": ("festive", "brocade"),
    "Gadwal": ("festive", "silk"),
    "Tussar": ("festive", "light"),
    "Chanderi": ("light", "festive"),
    "Maheshwari": ("light", "silk"),
    "Jamdani": ("light", "brocade"),
    "Mangalagiri": ("light", "festive"),
}


def available() -> bool:
    return all((DIR / b.file).exists() for b in BASES.values())


def _hsv(hex_colour: str) -> tuple[int, int, int]:
    h = hex_colour.lstrip("#")
    rgb = Image.new("RGB", (1, 1), tuple(int(h[i:i + 2], 16) for i in (0, 2, 4)))
    return rgb.convert("HSV").getpixel((0, 0))


def _is_pale(hex_colour: str) -> bool:
    _, s, v = _hsv(hex_colour)
    return s < 45 and v > 200


def choose_base(category: str, colour_hex: str, idx: int) -> Base:
    if _is_pale(colour_hex):
        return BASES["ivory"]
    options = CATEGORY_BASES.get(category, ("silk", "light"))
    return BASES[options[idx % len(options)]]


def _mask(img: Image.Image, base: Base) -> Image.Image:
    hue, sat, _ = img.convert("HSV").split()

    def near(v: int) -> int:
        d = min(abs(v - base.hue), 256 - abs(v - base.hue))
        return 255 if d <= base.window else 0

    mask = ImageChops.multiply(hue.point(near), sat.point(lambda v: 255 if v >= base.min_sat else 0))
    if base.head:
        ImageDraw.Draw(mask).rectangle([0, 0, img.width, int(img.height * base.head)], fill=0)
    return mask.filter(ImageFilter.MedianFilter(3)).filter(ImageFilter.GaussianBlur(1.2))


def recolour(img: Image.Image, base: Base, target_hex: str) -> Image.Image:
    """Shift the saree's main colour to the target, keeping its folds, shading and pattern."""
    if not base.recolour:
        return img
    th, ts, tv = _hsv(target_hex)
    hue, sat, val = img.convert("HSV").split()
    mask = _mask(img, base)
    # Average saturation and brightness of the saree area, to scale towards the target.
    s_avg = _masked_mean(sat, mask) or 1
    v_avg = _masked_mean(val, mask) or 1
    dh = th - base.hue
    ks = max(0.15, min(1.6, ts / s_avg))
    kv = max(0.35, min(1.7, tv / v_avg))
    new = Image.merge("HSV", (
        hue.point(lambda v: (v + dh) % 256),
        sat.point(lambda v: min(255, int(v * ks))),
        val.point(lambda v: min(255, int(v * kv))),
    )).convert("RGB")
    return Image.composite(new, img, mask)


def _masked_mean(band: Image.Image, mask: Image.Image) -> float:
    hist_total, weight = 0, 0
    for v, m in zip(band.getdata(), mask.getdata()):
        if m > 128:
            hist_total += v
            weight += 1
    return hist_total / weight if weight else 0


def render(category: str, colour_hex: str, idx: int) -> tuple[bytes, bytes]:
    """Return (full-length photo, close-up of the drape) as JPEG bytes."""
    base = choose_base(category, colour_hex, idx)
    img = recolour(Image.open(DIR / base.file).convert("RGB"), base, colour_hex)
    if idx % 2:  # vary the sample look a little
        img = img.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
    w, h = img.size
    close = img.crop((int(w * 0.18), int(h * 0.42), int(w * 0.88), int(h * 0.42) + int(w * 0.70 * 4 / 3)))
    close = close.resize((w, h), Image.Resampling.LANCZOS).filter(ImageFilter.UnsharpMask(radius=2, percent=60))
    out = []
    for im in (img, close):
        buf = io.BytesIO()
        im.save(buf, "JPEG", quality=88)
        out.append(buf.getvalue())
    return out[0], out[1]
