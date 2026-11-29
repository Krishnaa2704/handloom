"""Original, procedurally drawn saree artwork used as sample product photos.

These are illustrations for local development only. Replace them with real
photographs through the admin or worker upload screens.
"""
import io
import math
import random

from PIL import Image, ImageDraw, ImageFilter

W, H = 960, 1280


def _hex(h: str) -> tuple[int, int, int]:
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def _mix(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def _shade(c, k):
    return tuple(max(0, min(255, int(v * k))) for v in c)


def _texture(img: Image.Image, rng: random.Random, strength: int = 10) -> None:
    d = ImageDraw.Draw(img, "RGBA")
    for y in range(0, img.height, 3):
        d.line([(0, y), (img.width, y)], fill=(255, 255, 255, strength // 2))
    for x in range(0, img.width, 4):
        d.line([(x, 0), (x, img.height)], fill=(0, 0, 0, strength // 3))
    for _ in range(400):
        x, y = rng.randrange(img.width), rng.randrange(img.height)
        d.line([(x, y), (x + rng.randint(4, 14), y)], fill=(255, 255, 255, 18))


def _folds(img: Image.Image) -> Image.Image:
    shade = Image.new("L", img.size, 0)
    d = ImageDraw.Draw(shade)
    for x in range(img.width):
        v = 0.5 + 0.5 * math.sin(x / img.width * math.pi * 5.2 + 0.6)
        d.line([(x, 0), (x, img.height)], fill=int(40 * v))
    shade = shade.filter(ImageFilter.GaussianBlur(18))
    dark = Image.new("RGB", img.size, (0, 0, 0))
    return Image.composite(dark, img, shade)


def _temple_band(d, x0, y0, x1, y1, base, motif, vertical=True, size=28):
    d.rectangle([x0, y0, x1, y1], fill=base)
    if vertical:
        d.line([(x0 + 6, y0), (x0 + 6, y1)], fill=motif, width=3)
        d.line([(x1 - 6, y0), (x1 - 6, y1)], fill=motif, width=3)
        for y in range(y0, y1, size):
            d.polygon([(x1 - 10, y), (x1 - 10, y + size), (x1 - 10 - size * 0.8, y + size / 2)], fill=motif)
            d.ellipse([x0 + 14, y + size / 2 - 4, x0 + 22, y + size / 2 + 4], fill=motif)
    else:
        d.line([(x0, y0 + 6), (x1, y0 + 6)], fill=motif, width=3)
        d.line([(x0, y1 - 6), (x1, y1 - 6)], fill=motif, width=3)
        for x in range(x0, x1, size):
            d.polygon([(x, y0 + 10), (x + size, y0 + 10), (x + size / 2, y0 + 10 + size * 0.8)], fill=motif)


def _body_pattern(d, style, box, body, zari, accent, rng):
    x0, y0, x1, y1 = box
    if style == "temple":
        for j, y in enumerate(range(y0 + 30, y1 - 10, 64)):
            for x in range(x0 + 30 + (j % 2) * 32, x1 - 20, 64):
                d.polygon([(x, y - 9), (x + 7, y), (x, y + 9), (x - 7, y)], fill=zari)
    elif style == "jaal":
        for j, y in enumerate(range(y0, y1, 80)):
            for x in range(x0 - 40, x1 + 40, 80):
                d.arc([x, y, x + 80, y + 80], 0, 180, fill=zari, width=3)
                d.arc([x, y - 40, x + 80, y + 40], 180, 360, fill=zari, width=3)
                cx, cy = x + 40, y + 40
                for a in range(0, 360, 60):
                    r = math.radians(a)
                    d.ellipse([cx + 9 * math.cos(r) - 5, cy + 9 * math.sin(r) - 5, cx + 9 * math.cos(r) + 5, cy + 9 * math.sin(r) + 5], fill=accent)
                d.ellipse([cx - 4, cy - 4, cx + 4, cy + 4], fill=zari)
    elif style == "ikat":
        for j, y in enumerate(range(y0 - 40, y1 + 40, 90)):
            for x in range(x0 - 60 + (j % 2) * 60, x1 + 60, 120):
                pts = [(x, y - 42), (x + 42, y), (x, y + 42), (x - 42, y)]
                d.polygon(pts, outline=accent, width=10)
                for k in range(-2, 3):
                    d.line([(x - 50, y + k * 11), (x - 40 + rng.randint(-6, 6), y + k * 11)], fill=accent, width=4)
                d.polygon([(x, y - 14), (x + 14, y), (x, y + 14), (x - 14, y)], fill=zari)
    elif style == "checks":
        for x in range(x0, x1, 46):
            d.line([(x, y0), (x, y1)], fill=accent, width=3)
        for y in range(y0, y1, 46):
            d.line([(x0, y), (x1, y)], fill=accent, width=3)
        for x in range(x0 + 23, x1, 92):
            for y in range(y0 + 23, y1, 92):
                d.ellipse([x - 4, y - 4, x + 4, y + 4], fill=zari)
    elif style == "stripes":
        for i, x in enumerate(range(x0, x1, 38)):
            d.rectangle([x, y0, x + (10 if i % 3 else 4), y1], fill=accent if i % 3 else zari)
    elif style == "jamdani":
        for j, y in enumerate(range(y0 + 30, y1, 110)):
            for x in range(x0 + 40 + (j % 2) * 55, x1 - 20, 110):
                for a in range(0, 360, 45):
                    r = math.radians(a)
                    d.ellipse([x + 16 * math.cos(r) - 7, y + 16 * math.sin(r) - 4, x + 16 * math.cos(r) + 7, y + 16 * math.sin(r) + 4], fill=accent)
                d.ellipse([x - 6, y - 6, x + 6, y + 6], fill=zari)
                d.line([(x, y + 22), (x, y + 44)], fill=accent, width=3)
    elif style == "tussar":
        for _ in range(90):
            x, y = rng.randrange(x0, x1), rng.randrange(y0, y1)
            d.line([(x, y), (x + rng.randint(20, 70), y + rng.randint(-2, 2))], fill=_shade(body, 0.9), width=2)
        for j, y in enumerate(range(y0 + 60, y1, 140)):
            for x in range(x0 + 60 + (j % 2) * 70, x1 - 30, 140):
                d.ellipse([x - 22, y - 30, x + 22, y + 30], outline=accent, width=4)
                d.line([(x, y - 30), (x, y + 30)], fill=accent, width=3)


def render_saree(spec: dict, seed: int) -> tuple[bytes, bytes]:
    """Return (full drape, border close-up) as JPEG bytes."""
    rng = random.Random(seed)
    body = _hex(spec["body"])
    border = _hex(spec["border"])
    zari = _hex(spec.get("zari", "#C9A227"))
    accent = _hex(spec.get("accent", spec["border"]))
    style = spec["style"]

    img = Image.new("RGB", (W, H), body)
    d = ImageDraw.Draw(img)
    bw = spec.get("border_w", 120)
    pallu_top = int(H * 0.68)
    _body_pattern(d, style, (bw, 0, W - bw, pallu_top), body, zari, accent, rng)

    # Pallu: layered bands then a dense motif field.
    d.rectangle([0, pallu_top, W, H], fill=border)
    band_y = pallu_top
    for i, hgt in enumerate((18, 10, 26, 8)):
        d.rectangle([0, band_y, W, band_y + hgt], fill=zari if i % 2 == 0 else _mix(border, zari, 0.3))
        band_y += hgt + 10
    _temple_band(d, 0, band_y, W, band_y + 70, border, zari, vertical=False, size=40)
    field = (40, band_y + 90, W - 40, H - 30)
    d.rectangle(field, fill=_shade(border, 0.92))
    _body_pattern(d, "jaal" if style in ("temple", "checks", "stripes") else style, field, border, zari, _mix(accent, zari, 0.5), rng)

    # Side borders.
    _temple_band(d, 0, 0, bw, pallu_top, border, zari, vertical=True)
    _temple_band(d, W - bw, 0, W, pallu_top, border, zari, vertical=True)
    d.line([(bw, 0), (bw, pallu_top)], fill=zari, width=5)
    d.line([(W - bw, 0), (W - bw, pallu_top)], fill=zari, width=5)

    _texture(img, rng)
    img = _folds(img)

    closeup = img.crop((0, pallu_top - 260, 520, pallu_top + 433)).resize((960, 1280), Image.Resampling.LANCZOS)
    closeup = closeup.filter(ImageFilter.UnsharpMask(radius=2, percent=60))

    out = []
    for im in (img, closeup):
        buf = io.BytesIO()
        im.save(buf, "JPEG", quality=90)
        out.append(buf.getvalue())
    return out[0], out[1]
