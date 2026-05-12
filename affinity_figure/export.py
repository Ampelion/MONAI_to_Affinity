"""
export.py — colour-space-aware conversion to uint8 RGB TIFFs

All lossy steps are explicit and documented. Nothing is silently clobbered.

Conversion decisions
--------------------
Input                       Action
--------------------------  -----------------------------------------------
uint8 RGB                   Pass through — no data loss
uint8 RGBA                  Drop alpha channel, warn
uint16 RGB/grey             Percentile clip (p2–p98) then scale to uint8
uint32 / float greyscale    Percentile clip then scale; label maps → grayscale RGB
CMYK                        ICC-aware PIL conversion → RGB, warn re gamut shift
LAB                         PIL conversion → RGB
Palette/indexed (P)         Expand to RGB via PIL
NIfTI integer (label map)   Grayscale RGB — no normalisation, label IDs preserved
                            as relative brightness (raw LUT to come)
NIfTI float                 Percentile clip then scale to uint8
"""

import warnings
import numpy as np
import tifffile
from pathlib import Path
from .readers import load_any, ImageRecord


# ── percentile-based normalisation (fluorescence-safe) ────────────────────────

def _percentile_norm_uint8(arr: np.ndarray, low: float = 2.0, high: float = 98.0) -> np.ndarray:
    """
    Scale array to uint8 using percentile clipping.

    Using p2/p98 rather than min/max prevents hot pixels and background
    noise from dominating the dynamic range — standard practice for
    fluorescence and brightfield whole-slide images.
    """
    arr = arr.astype(np.float32)
    lo  = np.percentile(arr, low)
    hi  = np.percentile(arr, high)
    if hi > lo:
        arr = np.clip(arr, lo, hi)
        arr = ((arr - lo) / (hi - lo) * 255.0)
    else:
        arr = np.zeros_like(arr)
    return arr.astype(np.uint8)


# ── colour mode → uint8 RGB ───────────────────────────────────────────────────

def _rgba_to_rgb(arr: np.ndarray, path: Path) -> np.ndarray:
    warnings.warn(
        f"{path.name}: RGBA — alpha channel dropped for export",
        stacklevel=3,
    )
    return arr[..., :3]


def _cmyk_to_rgb(record: ImageRecord) -> np.ndarray:
    """ICC-aware CMYK → RGB via PIL."""
    from PIL import Image, ImageCms

    img = Image.open(record.source_path)  # re-open to keep PIL state
    if record.icc_profile:
        try:
            src_profile = ImageCms.ImageCmsProfile(
                ImageCms.core.profile_frombytes(record.icc_profile)
            )
            dst_profile = ImageCms.createProfile("sRGB")
            img = ImageCms.profileToProfile(img, src_profile, dst_profile,
                                            outputMode="RGB")
            warnings.warn(
                f"{record.source_path.name}: CMYK converted to sRGB using "
                "embedded ICC profile — out-of-gamut colours clipped",
                stacklevel=3,
            )
        except Exception as e:
            warnings.warn(
                f"{record.source_path.name}: ICC conversion failed ({e}), "
                "falling back to basic CMYK→RGB (colours will shift)",
                stacklevel=3,
            )
            img = img.convert("RGB")
    else:
        warnings.warn(
            f"{record.source_path.name}: CMYK with no ICC profile — "
            "basic conversion used, colours will shift",
            stacklevel=3,
        )
        img = img.convert("RGB")

    return np.array(img)


def _lab_to_rgb(record: ImageRecord) -> np.ndarray:
    from PIL import Image
    warnings.warn(
        f"{record.source_path.name}: LAB → RGB conversion (roundtrip is not lossless)",
        stacklevel=3,
    )
    img = Image.open(record.source_path).convert("RGB")
    return np.array(img)


def _palette_to_rgb(record: ImageRecord) -> np.ndarray:
    from PIL import Image
    img = Image.open(record.source_path).convert("RGB")
    return np.array(img)


# ── main conversion entry point ───────────────────────────────────────────────

def to_uint8_rgb(record: ImageRecord) -> np.ndarray:
    """
    Convert an ImageRecord to a uint8 HWC RGB array suitable for TIFF export.

    All lossy steps emit warnings via the standard warnings module so the
    calling code can surface them to the user.
    """
    arr  = record.array.squeeze()
    mode = record.color_mode
    path = record.source_path

    # ── Already uint8 RGB ────────────────────────────────────────────────────
    if mode == "RGB" and arr.dtype == np.uint8:
        return arr

    # ── RGBA uint8 ───────────────────────────────────────────────────────────
    if mode == "RGBA" and arr.dtype == np.uint8:
        return _rgba_to_rgb(arr, path)

    # ── CMYK ─────────────────────────────────────────────────────────────────
    if mode == "CMYK":
        return _cmyk_to_rgb(record)

    # ── LAB ──────────────────────────────────────────────────────────────────
    if mode == "LAB":
        return _lab_to_rgb(record)

    # ── Palette / indexed ────────────────────────────────────────────────────
    if mode == "P":
        return _palette_to_rgb(record)

    # ── 16-bit RGB or greyscale ──────────────────────────────────────────────
    if arr.dtype == np.uint16:
        if arr.ndim == 3 and arr.shape[-1] == 3:
            # 16-bit RGB: normalise each channel independently
            out = np.stack([_percentile_norm_uint8(arr[..., c]) for c in range(3)], axis=-1)
        else:
            gray = _percentile_norm_uint8(arr)
            out  = np.stack([gray, gray, gray], axis=-1)
        warnings.warn(
            f"{path.name}: 16-bit → 8-bit via p2/p98 percentile normalisation",
            stacklevel=2,
        )
        return out

    # ── NIfTI label map (uint8/16/32 integer) ────────────────────────────────
    if mode == "NIFTI" and record.is_label:
        # Preserve label IDs as relative brightness — no colour yet.
        # Percentile norm would merge neighbouring label values; use
        # simple 0→max scaling so each unique ID maps to a distinct grey.
        arr_f   = arr.astype(np.float32)
        max_val = arr_f.max()
        if max_val > 0:
            gray = (arr_f / max_val * 255).astype(np.uint8)
        else:
            gray = np.zeros_like(arr, dtype=np.uint8)
        return np.stack([gray, gray, gray], axis=-1)

    # ── NIfTI float (probability map, distance map, etc.) ────────────────────
    if mode == "NIFTI":
        gray = _percentile_norm_uint8(arr)
        warnings.warn(
            f"{path.name}: float NIfTI → 8-bit via p2/p98 percentile normalisation",
            stacklevel=2,
        )
        return np.stack([gray, gray, gray], axis=-1)

    # ── 32-bit int or float greyscale (PIL modes I / F) ──────────────────────
    if mode in ("I", "F") or (arr.ndim == 2 and np.issubdtype(arr.dtype, np.floating)):
        gray = _percentile_norm_uint8(arr)
        warnings.warn(
            f"{path.name}: {arr.dtype} greyscale → 8-bit via p2/p98 "
            "percentile normalisation",
            stacklevel=2,
        )
        return np.stack([gray, gray, gray], axis=-1)

    # ── Fallback: anything else we can squeeze into uint8 RGB ─────────────────
    warnings.warn(
        f"{path.name}: unhandled mode '{mode}' / dtype {arr.dtype} — "
        "attempting generic uint8 cast; inspect output carefully",
        stacklevel=2,
    )
    if arr.ndim == 2:
        gray = _percentile_norm_uint8(arr)
        return np.stack([gray, gray, gray], axis=-1)
    if arr.ndim == 3 and arr.shape[-1] >= 3:
        return arr[..., :3].astype(np.uint8)
    raise ValueError(
        f"Cannot convert {path.name} (mode={mode}, dtype={arr.dtype}, "
        f"shape={arr.shape}) to uint8 RGB"
    )


# ── filename utilities ────────────────────────────────────────────────────────

def _clean_stem(path: Path) -> str:
    """Strip all known extensions to get a clean base name."""
    name = path.name
    for ext in (".nii.gz", ".nii", ".tiff", ".tif", ".png", ".jpg", ".jpeg"):
        if name.endswith(ext):
            return name[: -len(ext)]
    return name


# ── public API ────────────────────────────────────────────────────────────────

def build_separate_tiffs(layer_paths, output_dir) -> list:
    """
    Load each file in layer_paths, convert to uint8 RGB with explicit colour-space
    handling, and write individual TIFFs into output_dir.

    Any lossy conversion steps emit Python warnings that the caller can
    capture with warnings.catch_warnings() if needed.

    Returns
    -------
    List of written TIFF paths.
    """
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    written = []

    for path in layer_paths:
        path   = Path(path)
        record = load_any(path)
        arr    = to_uint8_rgb(record)

        out_path = output_dir / f"{_clean_stem(path)}.tiff"
        tifffile.imwrite(str(out_path), arr, photometric="rgb", compression="zlib")
        written.append(out_path)

        depth_note = f"({record.bit_depth}-bit {record.color_mode} → uint8 RGB)" \
                     if record.color_mode not in ("RGB",) or record.bit_depth != 8 \
                     else "(uint8 RGB, pass-through)"
        print(f"  Saved: {out_path.name}  {depth_note}")

    return written
