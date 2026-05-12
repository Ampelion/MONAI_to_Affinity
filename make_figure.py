"""
Build a figure from MONAI outputs in

Usage:
    python make_figure.py                  # uses ./images/
    python make_figure.py /path/to/folder  # uses that folder instead

"""

# Point to the affinity_figure package folder
import affinity_figure
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))

# First command-line arg if given, otherwise default to "images"
path = sys.argv[1] if len(sys.argv) > 1 else "images"

result = affinity_figure.build_figure(path, open_affinity=True)
print(f"\nSuccess: {result}")
