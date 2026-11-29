"""Offline stand-in for a model-preview generator.

It never alters the saree pixels: the original photo is resized and framed on a
styled backdrop next to a neutral figure silhouette, and the result is clearly
stamped as a mock preview. This lets the whole queue, review and publishing flow
run locally without any API key.
"""
import io
import time

from PIL import Image, ImageDraw, ImageFilter

from .base import GenerationRequest, GenerationResult

BACKDROPS = {
    "studio": ((236, 234, 240), (208, 204, 218)),
    "heritage_courtyard": ((226, 203, 170), (176, 128, 92)),
    "garden": ((206, 226, 204), (120, 160, 118)),
    "temple_corridor": ((214, 196, 160), (120, 92, 70)),
}
LIGHT = {"soft_daylight": 1.0, "warm_evening": 0.9, "studio_even": 1.05}


def _gradient(size, top, bottom):
    w, h = size
    img = Image.new("RGB", size, top)
    draw = ImageDraw.Draw(img)
    for y in range(h):
        t = y / max(1, h - 1)
        draw.line([(0, y), (w, y)], fill=tuple(int(top[i] + (bottom[i] - top[i]) * t) for i in range(3)))
    return img


class MockProvider:
    name = "mock"

    def generate(self, req: GenerationRequest) -> GenerationResult:
        started = time.perf_counter()
        W, H = 1200, 1600
        top, bottom = BACKDROPS.get(req.params.get("background"), BACKDROPS["studio"])
        k = LIGHT.get(req.params.get("lighting"), 1.0)
        top = tuple(min(255, int(c * k)) for c in top)
        canvas = _gradient((W, H), top, bottom)
        draw = ImageDraw.Draw(canvas)

        # Architectural hint for non-studio backdrops.
        if req.params.get("background") in ("heritage_courtyard", "temple_corridor"):
            for x in (80, W - 200):
                draw.rectangle([x, 120, x + 120, H - 160], fill=tuple(max(0, c - 30) for c in bottom))
                draw.pieslice([x - 20, 60, x + 140, 220], 180, 360, fill=tuple(max(0, c - 40) for c in bottom))

        # Neutral figure silhouette (head, shoulders) behind the draped fabric.
        skin = (150, 112, 92)
        cx = W // 2
        pose_shift = {"walking": -40, "seated": 0, "pallu_display": 60}.get(req.params.get("pose"), 0)
        draw.ellipse([cx - 70 + pose_shift, 150, cx + 70 + pose_shift, 330], fill=skin)
        draw.rounded_rectangle([cx - 150 + pose_shift, 320, cx + 150 + pose_shift, 520], radius=90, fill=skin)

        # The saree itself: untouched pixels, only scaled, draped as a tall panel.
        src = req.source.convert("RGB")
        panel_h = 1020 if req.params.get("pose") != "seated" else 860
        panel_w = int(panel_h * src.width / src.height)
        panel_w = min(panel_w, 760)
        fabric = src.resize((panel_w, panel_h), Image.Resampling.LANCZOS)
        mask = Image.new("L", fabric.size, 0)
        ImageDraw.Draw(mask).rounded_rectangle([0, 0, panel_w, panel_h], radius=120, fill=255)
        shadow = Image.new("RGBA", (panel_w + 60, panel_h + 60), (0, 0, 0, 0))
        ImageDraw.Draw(shadow).rounded_rectangle([30, 40, panel_w + 30, panel_h + 40], radius=120, fill=(0, 0, 0, 90))
        shadow = shadow.filter(ImageFilter.GaussianBlur(24))
        px, py = cx - panel_w // 2 + pose_shift, 430
        canvas.paste(shadow, (px - 30, py - 30), shadow)
        canvas.paste(fabric, (px, py), mask)

        # Clear, permanent label.
        draw.rounded_rectangle([40, H - 110, 520, H - 40], radius=18, fill=(21, 24, 58))
        draw.text((64, H - 92), "AI MODEL PREVIEW - MOCK GENERATOR", fill=(255, 255, 255))
        draw.text((64, H - 68), "Saree pixels unchanged; not a real photograph", fill=(220, 220, 235))

        buf = io.BytesIO()
        canvas.save(buf, "JPEG", quality=88)
        return GenerationResult(
            image_bytes=buf.getvalue(),
            metadata={
                "provider": self.name,
                "model": "mock-compositor-v1",
                "duration_ms": int((time.perf_counter() - started) * 1000),
                "preserved": ["colour", "pattern", "border", "pallu", "zari"],
                "changed": ["background", "pose", "lighting"],
            },
        )
