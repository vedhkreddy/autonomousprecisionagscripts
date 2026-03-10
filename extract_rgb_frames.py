"""
extract_rgb_frames.py
Extracts RGB frames from all .bag files in data/ into per-bag folders.
Samples every Nth frame to keep image count manageable.

Usage:
    python3 extract_rgb_frames.py [--every N] [--bag <specific_bag>]

Output goes to: data/rgb_frames/<bag_name>/frame_0001.jpg ...
"""

import os
import sys
import glob
import argparse
import numpy as np
import cv2
from rosbags.rosbag1 import Reader
from rosbags.typesys import Stores, get_typestore

RGB_TOPIC = "/astra_cam/rgb/image_raw/compressed"
OUTPUT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "rgb_frames")


def extract_rgb(bag_path, every_n=5):
    bag_name = os.path.splitext(os.path.basename(bag_path))[0]
    out_dir = os.path.join(OUTPUT_DIR, bag_name)

    if os.path.exists(out_dir) and len(os.listdir(out_dir)) > 0:
        print(f"  SKIP {bag_name} (already extracted)")
        return 0

    os.makedirs(out_dir, exist_ok=True)
    typestore = get_typestore(Stores.ROS1_NOETIC)

    count = 0
    saved = 0

    try:
        with Reader(bag_path) as reader:
            connections = [c for c in reader.connections if c.topic == RGB_TOPIC]
            if not connections:
                print(f"  SKIP {bag_name} (no RGB topic)")
                return 0

            for connection, timestamp, rawdata in reader.messages(connections=connections):
                count += 1
                if count % every_n != 0:
                    continue

                msg = typestore.deserialize_ros1(rawdata, connection.msgtype)
                np_arr = np.frombuffer(msg.data, np.uint8)
                img = cv2.imdecode(np_arr, cv2.IMREAD_COLOR)
                if img is None:
                    continue

                saved += 1
                fname = os.path.join(out_dir, f"frame_{saved:04d}.jpg")
                cv2.imwrite(fname, img, [cv2.IMWRITE_JPEG_QUALITY, 95])

    except Exception as e:
        print(f"  ERROR {bag_name}: {e}")
        return saved

    print(f"  {bag_name}: {saved} frames saved (from {count} total, every {every_n})")
    return saved


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--every", type=int, default=5, help="Save every Nth frame (default: 5)")
    parser.add_argument("--bag", type=str, default=None, help="Process a specific bag file only")
    args = parser.parse_args()

    if args.bag:
        bags = [args.bag]
    else:
        data_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
        bags = sorted(glob.glob(os.path.join(data_dir, "**/*.bag"), recursive=True))

    print(f"Found {len(bags)} bag files")
    print(f"Saving every {args.every}th frame to: {OUTPUT_DIR}\n")

    total = 0
    for bag_path in bags:
        total += extract_rgb(bag_path, args.every)

    print(f"\nDone! {total} total frames extracted.")
    print(f"Browse them at: {OUTPUT_DIR}")
    print(f"\nTip: open in Finder with:  open {OUTPUT_DIR}")


if __name__ == "__main__":
    main()
