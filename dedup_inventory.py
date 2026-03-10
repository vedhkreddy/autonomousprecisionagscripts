"""
dedup_inventory.py
Deduplicates extracted RGB frames using perceptual hashing, classifies
them as canopy (upward/sky) vs ground-level, and copies unique frames
into a clean output directory.

Usage:
    python3.12 dedup_inventory.py [--input DIR] [--output DIR] [--threshold N]

Defaults:
    --input   data/rgb_frames
    --output  data/clean_dataset
    --threshold 6   (hamming distance; lower = stricter dedup)
"""

import os
import sys
import argparse
import shutil
import hashlib
from collections import defaultdict
from PIL import Image
import imagehash
import numpy as np
from tqdm import tqdm


def md5_file(path):
    h = hashlib.md5()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(8192), b""):
            h.update(chunk)
    return h.hexdigest()


def classify_image(img_path):
    """
    Classify as 'canopy' (upward-looking, sky/blooms) or 'ground' (downward, soil/weeds).

    Heuristic: look at the top third of the image.
    - If it has significant blue/white (sky), it's canopy.
    - If it's mostly green/brown, it's ground.
    """
    img = Image.open(img_path).convert("RGB")
    arr = np.array(img)
    h = arr.shape[0]

    # Analyze top third
    top = arr[:h // 3]
    r, g, b = top[:, :, 0].astype(float), top[:, :, 1].astype(float), top[:, :, 2].astype(float)

    # Blue sky pixels: b > r and b > g and b > 100
    blue_mask = (b > r) & (b > g) & (b > 100)
    blue_ratio = blue_mask.mean()

    # Bright/white pixels (sky or clouds): all channels > 180
    white_mask = (r > 180) & (g > 180) & (b > 180)
    white_ratio = white_mask.mean()

    sky_ratio = blue_ratio + white_ratio

    # Also check bottom third for brown/soil
    bottom = arr[2 * h // 3:]
    rb, gb, bb = bottom[:, :, 0].astype(float), bottom[:, :, 1].astype(float), bottom[:, :, 2].astype(float)
    # Brown/soil: r > g > b, low overall brightness
    brown_mask = (rb > gb) & (gb > bb) & (rb < 180)
    brown_ratio = brown_mask.mean()

    # Green dominant anywhere
    green_mask = (g > r) & (g > b) & (g > 60)
    green_ratio = green_mask.mean()

    if sky_ratio > 0.15:
        return "canopy"
    elif brown_ratio > 0.3:
        return "ground"
    elif green_ratio > 0.4:
        return "ground"
    else:
        return "uncertain"


def main():
    script_dir = os.path.dirname(os.path.abspath(__file__))
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", default=os.path.join(script_dir, "data", "rgb_frames"))
    parser.add_argument("--output", default=os.path.join(script_dir, "data", "clean_dataset"))
    parser.add_argument("--threshold", type=int, default=6,
                        help="Perceptual hash hamming distance threshold (lower=stricter)")
    args = parser.parse_args()

    # Collect all images
    all_images = []
    for root, dirs, files in os.walk(args.input):
        for f in sorted(files):
            if f.lower().endswith((".jpg", ".jpeg", ".png")):
                all_images.append(os.path.join(root, f))
    all_images.sort()

    print(f"Total images found: {len(all_images)}")
    if not all_images:
        print("No images found. Exiting.")
        return

    # --- Step 1: Remove exact duplicates by MD5 ---
    print("\n[Step 1] Removing exact duplicates (MD5)...")
    md5_map = {}
    exact_dupes = 0
    after_exact = []
    for path in tqdm(all_images, desc="Hashing"):
        h = md5_file(path)
        if h in md5_map:
            exact_dupes += 1
        else:
            md5_map[h] = path
            after_exact.append(path)
    print(f"  Exact duplicates removed: {exact_dupes}")
    print(f"  Remaining: {len(after_exact)}")

    # --- Step 2: Remove near-duplicates by perceptual hash ---
    print(f"\n[Step 2] Removing near-duplicates (phash, threshold={args.threshold})...")

    # Group by bag folder so we compare within bags (sequential frames)
    bag_groups = defaultdict(list)
    for path in after_exact:
        # Get parent folder name as bag identifier
        bag = os.path.basename(os.path.dirname(path))
        bag_groups[bag].append(path)

    unique_images = []
    near_dupes = 0

    for bag_name in tqdm(sorted(bag_groups.keys()), desc="Deduping bags"):
        images = bag_groups[bag_name]
        bag_hashes = []

        for path in images:
            try:
                img = Image.open(path)
                ph = imagehash.phash(img)
            except Exception:
                continue

            # Check against recent hashes in this bag (sequential near-dupes)
            is_dupe = False
            for prev_hash in bag_hashes[-15:]:  # check last 15 frames
                if ph - prev_hash <= args.threshold:
                    is_dupe = True
                    break

            if is_dupe:
                near_dupes += 1
            else:
                unique_images.append(path)
                bag_hashes.append(ph)

    print(f"  Near-duplicates removed: {near_dupes}")
    print(f"  Unique images: {len(unique_images)}")

    # --- Step 3: Classify canopy vs ground ---
    print("\n[Step 3] Classifying images (canopy vs ground)...")
    categories = {"canopy": [], "ground": [], "uncertain": []}

    for path in tqdm(unique_images, desc="Classifying"):
        cat = classify_image(path)
        categories[cat].append(path)

    # --- Step 4: Copy to output ---
    print(f"\n[Step 4] Copying to {args.output}...")
    for cat, paths in categories.items():
        cat_dir = os.path.join(args.output, cat)
        os.makedirs(cat_dir, exist_ok=True)
        for i, src in enumerate(paths):
            bag = os.path.basename(os.path.dirname(src))
            fname = f"{bag}_{os.path.basename(src)}"
            dst = os.path.join(cat_dir, fname)
            shutil.copy2(src, dst)

    # --- Report ---
    print("\n" + "=" * 50)
    print("DEDUPLICATION REPORT")
    print("=" * 50)
    print(f"  Total raw images:        {len(all_images)}")
    print(f"  Exact duplicates:        {exact_dupes}")
    print(f"  Near-duplicates:         {near_dupes}")
    print(f"  UNIQUE IMAGES:           {len(unique_images)}")
    print(f"    ├── Canopy (bloom):    {len(categories['canopy'])}")
    print(f"    ├── Ground (weed/soil):{len(categories['ground'])}")
    print(f"    └── Uncertain:         {len(categories['uncertain'])}")
    print("=" * 50)
    print(f"\nClean dataset at: {args.output}")
    print(f"  open {args.output}")

    # Per-bag breakdown
    print("\nPer-bag unique frame counts:")
    bag_counts = defaultdict(int)
    for path in unique_images:
        bag = os.path.basename(os.path.dirname(path))
        bag_counts[bag] += 1
    for bag in sorted(bag_counts.keys()):
        print(f"  {bag}: {bag_counts[bag]}")


if __name__ == "__main__":
    main()
