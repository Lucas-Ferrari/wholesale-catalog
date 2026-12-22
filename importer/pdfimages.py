"""
Images placed on a PDF page, with their transparency, page position and orientation.
"""

import hashlib
import io
from collections.abc import Iterator
from dataclasses import dataclass

import pypdfium2 as pdfium
import pypdfium2.raw as pdfium_c
from PIL import Image, ImageChops, ImageStat

MAX_SIDE = 1600
# A decoded image above this is not a product photo and would not fit in a 512 MB instance.
MAX_PIXELS = 25_000_000


@dataclass
class PlacedImage:
    left: float  # page points, origin top-left
    top: float
    right: float
    bottom: float
    obj: pdfium.PdfImage
    flip_x: bool
    flip_y: bool

    @property
    def center(self) -> tuple[float, float]:
        return (self.left + self.right) / 2, (self.top + self.bottom) / 2

    def pixel_size(self) -> tuple[int, int]:
        return self.obj.get_px_size()

    def bitmap(self) -> Image.Image | None:
        """RGBA pixels as they look on the page, or None when the image is too large to decode."""
        width, height = self.pixel_size()
        if width * height > MAX_PIXELS:
            return None
        image = self.obj.get_bitmap(render=True).to_pil().convert("RGBA")
        # get_bitmap applies the image's own matrix but not the ones of the groups around it.
        if self.flip_x:
            image = image.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
        if self.flip_y:
            image = image.transpose(Image.Transpose.FLIP_TOP_BOTTOM)
        return image


def placed_images(page: pdfium.PdfPage) -> Iterator[PlacedImage]:
    page_height = page.get_size()[1]
    objects = page.get_objects(filter=[pdfium_c.FPDF_PAGEOBJ_IMAGE], max_depth=8)
    for obj in objects:
        corners = [(0, 0), (1, 0), (0, 1), (1, 1)]  # an image fills the unit square
        matrix = obj.get_matrix()
        points = [matrix.on_point(*corner) for corner in corners]
        flip_x = flip_y = False
        group = obj.container
        while group is not None:
            outer = group.get_matrix()
            points = [outer.on_point(*point) for point in points]
            flip_x ^= outer.a < 0
            flip_y ^= outer.d < 0
            group = group.container
        xs, ys = [p[0] for p in points], [p[1] for p in points]
        yield PlacedImage(min(xs), page_height - max(ys), max(xs), page_height - min(ys), obj, flip_x, flip_y)


def is_decoration(image: Image.Image) -> bool:
    """Soft shadows and one-color logos: the visible pixels are all nearly the same color."""
    mask = image.getchannel("A").point([255 if value > 32 else 0 for value in range(256)])
    if not mask.getbbox():
        return True
    return max(ImageStat.Stat(image.convert("RGB"), mask).stddev) < 12


def is_opaque(image: Image.Image) -> bool:
    """No real transparency: a rectangular photo, not a cut-out."""
    return image.getchannel("A").histogram()[255] >= 0.98 * image.width * image.height


def content_box(image: Image.Image) -> tuple[int, int, int, int] | None:
    """Bounds of what is visible: neither transparent nor blank white."""
    flat = Image.new("RGB", image.size, "white")
    flat.paste(image, mask=image.getchannel("A"))
    ink = ImageChops.invert(flat).convert("L").point([255 if value > 12 else 0 for value in range(256)])
    return ink.getbbox()


def to_jpeg(image: Image.Image) -> tuple[str, bytes]:
    """Flatten on white, trim blank margins and encode. Returns (content hash, bytes)."""
    box = content_box(image)
    flat = Image.new("RGB", image.size, "white")
    flat.paste(image, mask=image.getchannel("A"))
    if box:
        margin = max(box[2] - box[0], box[3] - box[1]) // 25
        flat = flat.crop(
            (
                max(box[0] - margin, 0),
                max(box[1] - margin, 0),
                min(box[2] + margin, flat.width),
                min(box[3] + margin, flat.height),
            )
        )
    flat.thumbnail((MAX_SIDE, MAX_SIDE), Image.Resampling.LANCZOS)
    buffer = io.BytesIO()
    flat.save(buffer, "JPEG", quality=88)
    data = buffer.getvalue()
    return hashlib.sha256(data).hexdigest()[:32], data
