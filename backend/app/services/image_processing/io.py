"""Image reading, validation, and dimension/channel extraction using Pillow and OpenCV."""

from __future__ import annotations

from dataclasses import dataclass
from io import BytesIO
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, UnidentifiedImageError

SUPPORTED_MIME_BY_FORMAT: dict[str, str] = {
    "PNG": "image/png",
    "JPEG": "image/jpeg",
}

CHANNELS_BY_PIL_MODE: dict[str, int] = {
    "1": 1,
    "L": 1,
    "LA": 2,
    "P": 3,
    "RGB": 3,
    "RGBA": 4,
    "CMYK": 4,
    "YCbCr": 3,
    "LAB": 3,
    "HSV": 3,
    "I": 1,
    "F": 1,
}


@dataclass(frozen=True, slots=True)
class ImageMetadata:
    """Extracted raster image dimensions, channel count, and MIME type."""

    width: int
    height: int
    channels: int
    mime_type: str
    format_name: str


def _infer_channels(image: Image.Image) -> int:
    """Infer channel count from a Pillow Image mode."""
    if image.mode in CHANNELS_BY_PIL_MODE:
        return CHANNELS_BY_PIL_MODE[image.mode]
    bands = image.getbands()
    return len(bands) if bands else 3


def read_image_metadata(source: Path | str | bytes) -> ImageMetadata:
    """Validate a PNG/JPEG image from path or bytes and return dimensions and channels."""
    if isinstance(source, (Path, str)):
        path = Path(source)
        if not path.is_file():
            raise ValueError(f"Image file does not exist: {path}")
        raw_bytes = path.read_bytes()
    else:
        raw_bytes = source

    if not raw_bytes:
        raise ValueError("Image data is empty.")

    try:
        with Image.open(BytesIO(raw_bytes)) as probe:
            probe.verify()
        with Image.open(BytesIO(raw_bytes)) as img:
            img.load()
            fmt = (img.format or "").upper()
            mime_type = SUPPORTED_MIME_BY_FORMAT.get(fmt)
            if mime_type is None:
                raise ValueError(
                    f"Unsupported image format '{fmt or 'unknown'}'. Only PNG and JPEG are supported."
                )
            width, height = img.size
            if width <= 0 or height <= 0:
                raise ValueError(f"Invalid image dimensions: {width}x{height}")
            channels = _infer_channels(img)
            return ImageMetadata(
                width=width,
                height=height,
                channels=channels,
                mime_type=mime_type,
                format_name=fmt,
            )
    except UnidentifiedImageError as exc:
        raise ValueError("File is not a valid readable image.") from exc
    except OSError as exc:
        raise ValueError(f"Corrupt or unreadable image data: {exc}") from exc


def extract_dimensions_and_channels(path: Path | str) -> tuple[int, int, int]:
    """Return (width, height, channels) for a PNG/JPEG image file."""
    meta = read_image_metadata(path)
    return meta.width, meta.height, meta.channels


def load_image_bgr(path: Path | str) -> np.ndarray:
    """Load an image file into an OpenCV NumPy array (preserving channels)."""
    resolved = Path(path)
    if not resolved.is_file():
        raise ValueError(f"Image file does not exist: {resolved}")
    array = cv2.imread(str(resolved), cv2.IMREAD_UNCHANGED)
    if array is None or array.size == 0:
        raise ValueError(f"Failed to decode image with OpenCV: {resolved}")
    return array
