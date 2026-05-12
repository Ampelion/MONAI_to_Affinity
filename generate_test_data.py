"""
Generate dummy test data mimicking MONAI HoVerNet pathology inference output.
Creates a test_output directory with fake instance_map and type_map NIfTI files
plus a source image PNG for each test case. All three share the same nucleus
positions within a given test case.
"""

import numpy as np
import nibabel as nib
from PIL import Image
from pathlib import Path


def generate_test_data(output_dir="test_output", n_images=2):
    output_dir = Path(output_dir)
    output_dir.mkdir(exist_ok=True)

    H, W = 256, 256
    rng = np.random.default_rng(42)
    y_grid, x_grid = np.ogrid[:H, :W]

    for img_idx in range(1, n_images + 1):
        stem = f"test_image_{img_idx:03d}"

        # Generate nucleus positions for this image
        nuclei = []
        for _ in range(20):
            cx = rng.integers(20, W - 20)
            cy = rng.integers(20, H - 20)
            r = rng.integers(5, 15)
            nuclei.append((cx, cy, r))

        # --- Original image ---
        image = rng.integers(180, 230, (H, W, 3), dtype=np.uint8)
        for cx, cy, r in nuclei:
            mask = (x_grid - cx) ** 2 + (y_grid - cy) ** 2 <= r ** 2
            image[mask] = rng.integers(60, 120, 3)

        Image.fromarray(image).save(output_dir / f"{stem}.png")
        print(f"Saved: {stem}.png")

        # --- Instance map ---
        instance_map = np.zeros((H, W), dtype=np.uint32)
        for nucleus_id, (cx, cy, r) in enumerate(nuclei, start=1):
            mask = (x_grid - cx) ** 2 + (y_grid - cy) ** 2 <= r ** 2
            instance_map[mask] = nucleus_id

        nii_instance = nib.Nifti1Image(
            instance_map.astype(np.float32), affine=np.eye(4))
        nib.save(nii_instance, output_dir / f"{stem}_instance_map.nii.gz")
        print(f"Saved: {stem}_instance_map.nii.gz")

        # --- Type map ---
        type_map = np.zeros((H, W), dtype=np.uint8)
        for nucleus_id, (cx, cy, r) in enumerate(nuclei, start=1):
            mask = (x_grid - cx) ** 2 + (y_grid - cy) ** 2 <= r ** 2
            type_map[mask] = rng.integers(1, 5)

        nii_type = nib.Nifti1Image(
            type_map.astype(np.float32), affine=np.eye(4))
        nib.save(nii_type, output_dir / f"{stem}_type_map.nii.gz")
        print(f"Saved: {stem}_type_map.nii.gz")

    print(f"\nTest data written to: {output_dir.resolve()}")


if __name__ == "__main__":
    generate_test_data()
