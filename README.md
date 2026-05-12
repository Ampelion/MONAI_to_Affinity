# MONAI_to_Affinity

A Python tool for turning MONAI inference outputs into publication-ready
figures in [Affinity](https://www.affinity.studio/download). Provides a
customtkinter contact sheet over the model's per-sample outputs,
colour-space-aware conversion to uint8 RGB TIFFs, and a journal-spec Affinity
template for final assembly.

Built against the
[Biomolecules & Biomedicine figure spec](BiomolBiomed_Figure_Guideliens.pdf)
(300 dpi RGB, 80/160 mm column widths, 170 mm max page depth, Arial labels);
retargetable to other journals by editing the template.

## What it does

1. Scans a directory of MONAI outputs and groups files by sample name,
   treating `_instance_map`, `_type_map`, and `_pred` postfixes as layers of
   the same sample.
2. Converts each layer to a uint8 RGB TIFF with explicit handling of:
   - 16-bit and 32-bit greyscale (p2/p98 percentile normalisation)
   - CMYK and LAB (ICC-aware via PIL)
   - Palette/indexed PNGs
   - NIfTI volumes, both label maps (preserves IDs as relative brightness)
     and float maps (percentile-normalised)
   - RGBA (alpha channel dropped with warning)

   All lossy steps emit Python warnings so they're surfaceable to the user.
3. Presents the converted TIFFs as a customtkinter contact sheet grouped by
   sample.
4. On selection, opens the layers in Affinity for FOV adjustment and figure
   assembly against the included template.

## Requirements

- **Python 3.10+**
- **Affinity** (Canva-era unified app, or the legacy Photo 2 / Publisher 2 /
  Designer 2 family). Required for figure assembly. There is no Affinity
  build for Linux, so this tool is macOS / Windows only.
- Python dependencies — install with `pip install -r requirements.txt` (or
  whatever the `pyproject.toml` resolves to):
  - customtkinter
  - Pillow
  - numpy
  - tifffile
  - nibabel (for NIfTI inputs)

## Installation

```bash
git clone <this-repo-url>
cd <repo-folder>
pip install -e .          # if using pyproject.toml
# or
pip install -r requirements.txt
```

## Usage

```bash
# Default: looks for MONAI outputs in ./images/
python make_figure.py

# Or point at any directory
python make_figure.py /path/to/monai/output
```

The tool creates a `figures_YYYYMMDD_HHMMSS/` subdirectory in your output
folder, writes converted TIFFs there, and opens the contact sheet. Re-running
with existing batches prompts you to pick which one to open.

## Filename convention

The tool groups files into samples by stem name. For a sample called
`slide_001`, it expects layer files named with these postfixes:

```
slide_001.tiff               # the raw image
slide_001_instance_map.tiff  # instance segmentation
slide_001_type_map.tiff      # type/class map
slide_001_pred.tiff          # model prediction overlay
```

Files matching this pattern group into a single row of the contact sheet.
Postfix list is in `affinity_figure/core.py` — adjust there if your MONAI
config emits different names (e.g. `_seg`, `_mask`, `_overlay`).

Supported extensions: `.nii.gz`, `.nii`, `.tiff`, `.tif`, `.png`, `.jpg`,
`.jpeg`.

## Figure assembly in Affinity

After selecting a sample in the contact sheet, the layer TIFFs open as
separate Affinity documents along with a per-sample copy of the template. To
assemble them into the journal-spec template:

1. For each layer:
   - Switch to the source TIFF tab → Ctrl/Cmd+A → Ctrl/Cmd+C
   - Switch to the template tab → click the destination picture frame so its
     bounding box is visible
   - Edit → **Paste Content** (Ctrl/Cmd+Alt+V, or right-click → Paste
     Content) — *not* plain Paste, which lands the image on top of the frame
     instead of inside it
2. To adjust FOV inside a frame: double-click the frame to enter edit-content
   mode, then pan/zoom/sharpen as needed. Click outside the frame to exit.
3. Edit the panel labels (A/B/C by default — double-click to retype) and the
   caption text block.
4. Export PNG or JPEG ≤ 5 MB per journal spec.

## Why the paste-content step is manual

Affinity has no scripting API — no AppleScript, no Python binding, no COM
interface. The only thing external code can do is hand Affinity a file to
open. That means a button-click "place these images into those frames"
workflow isn't achievable from outside the app. The closest alternatives (UI
automation via pyautogui; generating a populated SVG/PSD with file-
association fights on Windows) all trade away robustness or editability and
aren't worth it. So the paste-content step lives where it has to: inside
Affinity, by hand.

## Colour-space warnings

`affinity_figure/export.py` emits a Python warning for every lossy conversion
step so they're auditable:

```
slide_001.nii.gz: float NIfTI → 8-bit via p2/p98 percentile normalisation
slide_001_pred.png: RGBA — alpha channel dropped for export
slide_001.tiff: CMYK converted to sRGB using embedded ICC profile —
out-of-gamut colours clipped
```

Capture them with `warnings.catch_warnings()` if you want to surface them in
your own UI.

## Limitations

- **Affinity-only.** No Linux support; Affinity doesn't ship a Linux build.
- **Picture-frame placement is manual** (see "Why the paste-content step is
  manual" above).
- **Template targets one journal** (Biomolecules & Biomedicine). For other
  journals, duplicate `Journal_3-panel.af` and adjust canvas/font/sizes to
  match their spec.
- **Filename convention is opinionated** — your MONAI postfixes need to
  match, or you need to edit the postfix list in `core.py`.

## Repository layout

```
affinity_figure/
├── __init__.py             # exports build_figure
├── core.py                 # orchestration: scan → convert → contact sheet → open
├── readers.py              # load_any() for the supported formats
├── export.py               # colour-space-aware conversion to uint8 RGB TIFF
├── viewer.py               # customtkinter contact sheet
└── launcher.py             # opens files in Affinity via OS file association
Journal_3-panel.af                   # journal-spec template
BiomolBiomed_Figure_Guideliens.pdf   # journal spec, for reference
make_figure.py              # entry point
generate_test_data.py       # produces dummy MONAI-like outputs for testing
```
