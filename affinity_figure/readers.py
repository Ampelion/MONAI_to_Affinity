"""
readers.py — lossless image loading

Returns ImageRecord objects that carry the raw array AND provenance metadata
so downstream code can make informed, explicit conversion decisions rather
than silently clobbering data.
"""

import warnings
import numpy as np
from pathlib import Path
from dataclasses import dataclass, field
from typing import Optional


@dataclass
class ImageRecord:
    """
    Container for a loaded image and its provenance.

    Attributes
    ----------
    array       : numpy array in native dtype, HW or HWC (no forced conversions)
    source_path : original file path
    color_mode  : PIL mode string if known ('RGB','CMYK','L','I','F','RGBA',
                  'P', etc.) or 'NIFTI' / 'UNKNOWN'
    bit_depth   : bits per channel as stored on disk (8, 16, 32 ...)
    icc_profile : raw ICC bytes if present, else None
    is_label    : True if this looks like an integer label/segmentation map
                  (uint32 NIfTI, or single-channel with a small value range)
    warnings    : list of any issues noticed at load time
    """
    array       : np.ndarray
    source_path : Path
    color_mode  : str             = "UNKNOWN"
    bit_depth   : int             = 8
    icc_profile : Optional[bytes] = None
    is_label    : bool            = False
    warnings    : list            = field(default_factory=list)


# ── helpers ───────────────────────────────────────────────────────────────────

def _bit_depth_from_dtype(dtype: np.dtype) -> int:
    return dtype.itemsize * 8


def _looks_like_label(arr: np.ndarray) -> bool:
    """Heuristic: integer dtype with small unique-value count relative to pixels."""
    if not np.issubdtype(arr.dtype, np.integer):
        return False
    n_unique = len(np.unique(arr))
    n_pixels = arr.size
    # Label maps typically have << 1 % of pixels as unique values
    return n_unique < max(256, n_pixels * 0.001)


# ── loaders ───────────────────────────────────────────────────────────────────

def _load_nifti(path: Path) -> ImageRecord:
    import nibabel as nib
    nii = nib.load(str(path))
    arr = nii.get_fdata()

    # get_fdata() always returns float64; recover the original integer dtype
    # from the header if possible so we can identify label maps
    header_dtype = nii.header.get_data_dtype()
    if np.issubdtype(header_dtype, np.integer):
        arr = arr.astype(header_dtype)
    else:
        arr = arr.astype(np.float32)

    arr = arr.squeeze()
    is_label = np.issubdtype(arr.dtype, np.integer)
    bd = _bit_depth_from_dtype(arr.dtype)

    return ImageRecord(
        array       = arr,
        source_path = path,
        color_mode  = "NIFTI",
        bit_depth   = bd,
        is_label    = is_label,
    )


def _load_pil(path: Path) -> ImageRecord:
    """Load any PIL-supported raster format losslessly."""
    from PIL import Image

    img = Image.open(path)
    img.load()  # force read before any conversion

    mode      = img.mode
    icc       = img.info.get("icc_profile", None)
    arr       = np.array(img)   # native dtype, native mode — NO conversion
    bd        = _bit_depth_from_dtype(arr.dtype)
    is_label  = False
    warns     = []

    if mode == "P":
        # Palette/indexed — note it but don't expand yet
        warns.append(
            f"{path.name}: palette (indexed) colour mode — "
            "will be expanded to RGB at export"
        )
    elif mode == "CMYK":
        warns.append(
            f"{path.name}: CMYK colour space detected — "
            "will be converted to RGB at export (ICC profile preserved if present)"
        )
    elif mode == "LAB":
        warns.append(
            f"{path.name}: LAB colour space — will be converted to RGB at export"
        )
    elif mode in ("I", "F"):
        # 32-bit int or float greyscale
        warns.append(
            f"{path.name}: {mode} mode ({arr.dtype}) — "
            "will be percentile-normalised to 8-bit at export"
        )
    elif arr.dtype == np.uint16:
        warns.append(
            f"{path.name}: 16-bit image — "
            "will be percentile-normalised to 8-bit at export (no hard clip)"
        )

    for w in warns:
        warnings.warn(w, stacklevel=3)

    return ImageRecord(
        array       = arr,
        source_path = path,
        color_mode  = mode,
        bit_depth   = bd,
        icc_profile = icc,
        is_label    = _looks_like_label(arr),
        warnings    = warns,
    )


def _load_tiff(path: Path) -> ImageRecord:
    """
    TIFFs are loaded via PIL for colour-space awareness.
    tifffile is used only as a fallback for formats PIL cannot open
    (e.g. tiled/pyramidal whole-slide images with unusual compression).
    """
    from PIL import Image
    import tifffile

    try:
        return _load_pil(path)
    except Exception as e:
        warnings.warn(
            f"{path.name}: PIL could not open TIFF ({e}), "
            "falling back to tifffile — colour space metadata will be lost",
            stacklevel=2,
        )
        arr = tifffile.imread(str(path))
        return ImageRecord(
            array       = arr,
            source_path = path,
            color_mode  = "UNKNOWN",
            bit_depth   = _bit_depth_from_dtype(arr.dtype),
            warnings    = ["tifffile fallback — no colour space metadata"],
        )


# ── public API ────────────────────────────────────────────────────────────────

def load_any(path) -> ImageRecord:
    """
    Load any supported image file and return an ImageRecord.

    Supported formats
    -----------------
    .nii / .nii.gz  — NIfTI (nibabel)
    .tiff / .tif    — TIFF (PIL primary, tifffile fallback)
    .png            — PNG (PIL)
    .jpg / .jpeg    — JPEG (PIL)

    The returned array is in native dtype with no colour-space conversion.
    See export.py for conversion logic.
    """
    path   = Path(path)
    suffix = "".join(path.suffixes).lower()

    if suffix in (".nii.gz", ".nii"):
        return _load_nifti(path)
    elif suffix in (".tiff", ".tif"):
        return _load_tiff(path)
    elif suffix in (".png", ".jpg", ".jpeg"):
        return _load_pil(path)
    else:
        raise ValueError(
            f"Unsupported file type: {suffix}\n"
            f"Supported: .nii, .nii.gz, .tiff, .tif, .png, .jpg, .jpeg"
        )
