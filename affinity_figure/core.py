import os
import shutil
import customtkinter as ctk
from datetime import datetime
from pathlib import Path
from .export import build_separate_tiffs
from .launcher import open_in_affinity
from .viewer import show_contact_sheet

ctk.set_appearance_mode("dark")
ctk.set_default_color_theme("blue")

SUPPORTED_EXTENSIONS = {".nii.gz", ".nii", ".tiff", ".tif", ".png", ".jpg", ".jpeg"}
FIGURES_PREFIX = "figures_"
FONT    = ("Segoe UI", 12)
FONT_SM = ("Segoe UI", 10)

# Template lives at repo root, one level up from this package
TEMPLATE_PATH = Path(__file__).parent.parent / "Journal_3-panel.af"


def _get_suffix(path):
    path = Path(path)
    if path.suffix == ".gz":
        return "".join(path.suffixes).lower()
    return path.suffix.lower()


def _scan_output_dir(output_dir):
    output_dir = Path(output_dir)
    all_files = [
        f for f in output_dir.iterdir()
        if _get_suffix(f) in SUPPORTED_EXTENSIONS
    ]

    groups = {}
    for f in sorted(all_files):
        stem = f.name
        for ext in [".nii.gz", ".nii", ".tiff", ".tif", ".png", ".jpg", ".jpeg"]:
            stem = stem.replace(ext, "")
        for postfix in ["_instance_map", "_type_map", "_pred"]:
            stem = stem.replace(postfix, "")
        groups.setdefault(stem, []).append(f)

    return groups


def _scan_figures_dir(figures_dir):
    """Scan a figures dir for already-converted TIFFs grouped by image."""
    figures_dir = Path(figures_dir)
    all_files = sorted(figures_dir.glob("*.tiff"))

    groups = {}
    for f in all_files:
        stem = f.stem
        for postfix in ["_instance_map", "_type_map", "_pred"]:
            stem = stem.replace(postfix, "")
        groups.setdefault(stem, []).append(f)

    return groups


def _find_existing_figure_dirs(output_dir):
    """Return all figures_* subdirectories sorted newest first."""
    output_dir = Path(output_dir)
    dirs = sorted(
        [d for d in output_dir.iterdir()
         if d.is_dir() and d.name.startswith(FIGURES_PREFIX)],
        key=lambda d: d.name,
        reverse=True,
    )
    return dirs


def _new_figure_dir(output_dir):
    """Create a new timestamped figures directory."""
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    figure_dir = Path(output_dir) / f"{FIGURES_PREFIX}{timestamp}"
    figure_dir.mkdir(parents=True, exist_ok=True)
    return figure_dir


def _pick_figure_dir(dirs):
    """Show a customtkinter listbox so the user can choose which batch to open."""
    chosen = [None]

    root = ctk.CTk()
    root.title("Select a figures batch")
    root.geometry("420x320")
    root.resizable(False, False)

    ctk.CTkLabel(root,
                 text="Multiple converted batches found.\nChoose one to open:",
                 font=FONT).pack(padx=20, pady=(16, 8))

    # scrollable list of batch names
    scroll = ctk.CTkScrollableFrame(root, height=160)
    scroll.pack(padx=20, fill="x")

    selected_var = ctk.StringVar(value=dirs[0].name)

    for d in dirs:
        ctk.CTkRadioButton(scroll, text=d.name, variable=selected_var,
                           value=d.name, font=FONT_SM).pack(anchor="w", pady=2)

    def confirm():
        match = [d for d in dirs if d.name == selected_var.get()]
        chosen[0] = match[0] if match else None
        root.destroy()

    foot = ctk.CTkFrame(root, fg_color="transparent")
    foot.pack(fill="x", padx=16, pady=12)
    ctk.CTkButton(foot, text="Exit", width=100, fg_color="#444",
                  hover_color="#555",
                  command=root.destroy).pack(side="right", padx=4)
    ctk.CTkButton(foot, text="Open", width=100,
                  command=confirm).pack(side="right", padx=8)

    root.mainloop()
    return chosen[0]


def build_figure(output_dir, open_affinity=True):
    """
    Convert MONAI inference outputs to TIFFs, show contact sheet,
    and open selected images in Affinity.

    Each conversion run creates a new timestamped figures_YYYYMMDD_HHMMSS
    subdirectory. Re-running with existing batches prompts the user to pick one.

    Args:
        output_dir: directory containing MONAI inference output files
        open_affinity: if True, launch Affinity with the selected files
    """
    output_dir = Path(output_dir)
    existing_dirs = _find_existing_figure_dirs(output_dir)

    if existing_dirs:
        if len(existing_dirs) == 1:
            figure_dir = existing_dirs[0]
            print(f"Using existing batch: {figure_dir.name}")
        else:
            figure_dir = _pick_figure_dir(existing_dirs)
            if figure_dir is None:
                print("No batch selected.")
                return []
            print(f"Opening batch: {figure_dir.name}")
    else:
        source_groups = _scan_output_dir(output_dir)
        if not source_groups:
            raise FileNotFoundError(f"No supported image files found in {output_dir}")
        figure_dir = _new_figure_dir(output_dir)
        print(f"Converting files into {figure_dir.name}...")
        for name, layer_paths in sorted(source_groups.items()):
            build_separate_tiffs(layer_paths, figure_dir)

    tiff_groups = _scan_figures_dir(figure_dir)

    selected_paths = []

    def on_select(name, paths):
        selected_paths.extend(paths)
        if open_affinity:
            print("Opening in Affinity...")
            for tiff in paths:
                open_in_affinity(tiff)
            # Also open a per-figure copy of the template so the user
            # can edit and save without modifying the master template.
            if TEMPLATE_PATH.exists():
                working_template = figure_dir / f"{name}_figure{TEMPLATE_PATH.suffix}"
                if not working_template.exists():
                    shutil.copy(TEMPLATE_PATH, working_template)
                print(f"Opening template: {working_template.name}")
                open_in_affinity(working_template)
            else:
                print(f"Warning: template not found at {TEMPLATE_PATH}")

    show_contact_sheet(tiff_groups, on_select)

    return selected_paths
