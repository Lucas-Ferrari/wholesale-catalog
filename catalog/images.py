"""
Image validation and WebP renditions (spec FR-003a, research.md §6).

Originals are stored under MEDIA_ROOT/originals/ and never served. Clients only get the
content-hashed renditions under MEDIA_ROOT/renditions/, served by links.views.rendition.
"""

import hashlib
import io
from pathlib import PurePosixPath

from django.core.exceptions import ValidationError
from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from PIL import Image, ImageOps, UnidentifiedImageError

MAX_UPLOAD_BYTES = 5 * 1024 * 1024
ALLOWED_FORMATS = {"JPEG", "PNG", "WEBP", "HEIF"}  # pillow-heif reports HEIC as "HEIF"
RENDITION_WIDTHS = (480, 1200)
RENDITION_DIR = "renditions"
WEBP_QUALITY = 80


def validate_image(file) -> None:
    """Reject files over 5 MB or whose *content* isn't JPEG/PNG/WebP/HEIC (extension ignored)."""
    if file.size > MAX_UPLOAD_BYTES:
        raise ValidationError("La imagen supera el máximo de 5 MB.")
    position = file.tell() if hasattr(file, "tell") else 0
    try:
        file.seek(0)
        with Image.open(file) as image:
            image_format = image.format
            image.verify()
    except (UnidentifiedImageError, OSError, SyntaxError, ValueError):
        raise ValidationError("El archivo no es una imagen válida.") from None
    finally:
        file.seek(position)
    if image_format not in ALLOWED_FORMATS:
        raise ValidationError("Formato no permitido. Usá JPEG, PNG, WebP o HEIC.")


def _webp_bytes(image: Image.Image, width: int) -> bytes:
    if image.width > width:  # never upscale
        height = round(image.height * width / image.width)
        image = image.resize((width, height), Image.Resampling.LANCZOS)
    buffer = io.BytesIO()
    image.save(buffer, "WEBP", quality=WEBP_QUALITY, method=4)  # no exif= → metadata stripped
    return buffer.getvalue()


def generate_renditions(original) -> dict[int, str]:
    """Create (or reuse) WebP renditions for an uploaded original. Returns {width: path}."""
    original.open("rb")
    original.seek(0)
    data = original.read()
    digest = hashlib.sha256(data).hexdigest()[:32]

    with Image.open(io.BytesIO(data)) as source:
        image = ImageOps.exif_transpose(source)
        if image.mode not in ("RGB", "RGBA"):
            has_alpha = "A" in image.getbands() or "transparency" in image.info
            image = image.convert("RGBA" if has_alpha else "RGB")
        paths = {}
        for width in RENDITION_WIDTHS:
            path = f"{RENDITION_DIR}/{digest}-{width}.webp"
            if not default_storage.exists(path):  # same content → same file, reuse it
                default_storage.save(path, ContentFile(_webp_bytes(image, width)))
            paths[width] = path
    return paths


def rendition_filename(path: str) -> str:
    return PurePosixPath(path).name if path else ""


def delete_files(original_name: str, rendition_paths: list[str], still_used: set[str]) -> None:
    """Delete an image's files, keeping renditions another image still points to."""
    if original_name and default_storage.exists(original_name):
        default_storage.delete(original_name)
    for path in rendition_paths:
        if path and path not in still_used and default_storage.exists(path):
            default_storage.delete(path)
