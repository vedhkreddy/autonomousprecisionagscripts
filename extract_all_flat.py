"""
extract_all_flat.py
Extracts ALL RGB frames from bag files in data/ into a single flat folder.
Files are named with bag number prefix for ordering:
    bag003_00001.jpg, bag003_00002.jpg, ..., bag004_00001.jpg, ...

Skips bag_001 and bag_002 (office/testing data).
Only processes data/*.bag (not orchard_data subdir).

Usage:
    python3 extract_all_flat.py
"""

import os
import glob
import numpy as np
import cv2
from rosbags.rosbag1 import Reader
from rosbags.typesys import Stores, get_typestore

RGB_TOPIC = "/astra_cam/rgb/image_raw/compressed"
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(SCRIPT_DIR, "data")
OUTPUT_DIR = os.path.join(DATA_DIR, "rgb_all")

SKIP_BAGS = {"bag_001", "bag_002"}


def extract_bag(bag_path, out_dir):
    bag_name = os.path.splitext(os.path.basename(bag_path))[0]

    if bag_name in SKIP_BAGS:
        print(f"  SKIP {bag_name} (office/testing)")
        return 0

    typestore = get_typestore(Stores.ROS1_NOETIC)
    # Strip underscores for shorter prefix: bag_003 -> bag003
    prefix = bag_name.replace("_", "")
    saved = 0

    try:
        with Reader(bag_path) as reader:
            connections = [c for c in reader.connections if c.topic == RGB_TOPIC]
            if not connections:
                print(f"  SKIP {bag_name} (no RGB topic)")
                return 0

            for connection, timestamp, rawdata in reader.messages(connections=connections):
                msg = typestore.deserialize_ros1(rawdata, connection.msgtype)
                np_arr = np.frombuffer(msg.data, np.uint8)
                img = cv2.imdecode(np_arr, cv2.IMREAD_COLOR)
                if img is None:
                    continue

                saved += 1
                fname = os.path.join(out_dir, f"{prefix}_{saved:05d}.jpg")
                cv2.imwrite(fname, img, [cv2.IMWRITE_JPEG_QUALITY, 95])

    except Exception as e:
        print(f"  ERROR {bag_name}: {e}")
        return saved

    print(f"  {bag_name}: {saved} frames")
    return saved


def main():
    os.makedirs(OUTPUT_DIR, exist_ok=True)

    # Only top-level data/*.bag, sorted by name
    bags = sorted(glob.glob(os.path.join(DATA_DIR, "*.bag")))

    print(f"Found {len(bags)} bag files (skipping {SKIP_BAGS})")
    print(f"Output: {OUTPUT_DIR}\n")

    total = 0
    for bag_path in bags:
        total += extract_bag(bag_path, OUTPUT_DIR)

    print(f"\nDone! {total} total frames extracted to {OUTPUT_DIR}")


if __name__ == "__main__":
    main()
