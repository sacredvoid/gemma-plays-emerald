"""Screenshot helpers."""

from __future__ import annotations

import base64
import io
from pathlib import Path

from PIL import Image


def load_png(path: str | Path) -> Image.Image:
    return Image.open(str(path)).convert("RGB")


def image_to_base64(image: Image.Image, fmt: str = "PNG") -> str:
    buf = io.BytesIO()
    image.save(buf, format=fmt)
    return base64.b64encode(buf.getvalue()).decode("ascii")
