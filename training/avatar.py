"""Profile photo processing. Pure Python (Pillow only), so it can be tested without Django.

Every upload is decoded, checked, and re-encoded as a 256 x 256 JPEG. That removes EXIF metadata,
rejects non-images, and stops oversized or malformed files from being stored.
"""
import io

from PIL import Image, ImageOps, UnidentifiedImageError

AVATAR_SIZE = 256
AVATAR_MAX_BYTES = 2 * 1024 * 1024
ALLOWED_FORMATS = {'JPEG', 'PNG', 'WEBP'}
MAX_PIXELS = 25_000_000


class AvatarError(ValueError):
    """Raised with a message that is safe to show to the user."""


def process_avatar(data):
    if not data:
        raise AvatarError('The file is empty.')
    if len(data) > AVATAR_MAX_BYTES:
        raise AvatarError('The photo must be 2 MB or smaller.')
    try:
        probe = Image.open(io.BytesIO(data))
    except (UnidentifiedImageError, OSError, ValueError):
        raise AvatarError('Upload a JPEG, PNG or WebP image.')
    if probe.format not in ALLOWED_FORMATS:
        raise AvatarError('Upload a JPEG, PNG or WebP image.')
    if probe.width * probe.height > MAX_PIXELS:
        raise AvatarError('The image is too large. Use a photo under 25 megapixels.')
    try:
        image = Image.open(io.BytesIO(data))
        image.load()
    except (OSError, SyntaxError, ValueError, Image.DecompressionBombError):
        raise AvatarError('The image file is damaged. Try another photo.')
    image = ImageOps.exif_transpose(image).convert('RGB')
    image = ImageOps.fit(image, (AVATAR_SIZE, AVATAR_SIZE), Image.Resampling.LANCZOS)
    out = io.BytesIO()
    image.save(out, 'JPEG', quality=85, optimize=True)
    return out.getvalue()
