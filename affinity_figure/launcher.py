import subprocess
import sys
import os
from pathlib import Path


def open_in_affinity(tiff_path):
    """
    Open a TIFF file in the system default application for TIFFs.

    On Windows this uses os.startfile() which respects file associations,
    making it compatible with both traditional and Microsoft Store installs.
    On macOS the 'open' command is used. Linux is not supported by Affinity.
    """
    tiff_path = Path(tiff_path)

    if sys.platform == "win32":
        os.startfile(str(tiff_path))
    elif sys.platform == "darwin":
        subprocess.Popen(["open", str(tiff_path)])
    else:
        raise EnvironmentError("Affinity is not available on Linux.")


# ── legacy path-scanning (kept for reference) ────────────────────────────────
AFFINITY_PATHS = {
    "darwin": [
        "/Applications/Affinity.app/Contents/MacOS/Affinity",          # current unified app
        "/Applications/Affinity Photo 2.app/Contents/MacOS/Affinity Photo 2",  # legacy
        "/Applications/Affinity Photo.app/Contents/MacOS/Affinity Photo",      # legacy
    ],
    "win32": [
        r"C:\Program Files\Affinity\Affinity.exe",          # current unified app
        r"C:\Program Files\Affinity\Photo 2\Photo.exe",     # legacy
        r"C:\Program Files\Affinity\Photo\Photo.exe",       # legacy
    ],
    "linux": [],  # Affinity does not have a native Linux build
}



