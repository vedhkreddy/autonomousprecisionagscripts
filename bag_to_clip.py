"""
bag_to_clip.py
Creates a compact, shareable MP4 clip with RGB and LiDAR side-by-side
from a ROS1 bag file.

Usage:
    python3 bag_to_clip.py <bag_file> [--start SECONDS] [--duration SECONDS] [--output PATH]

Examples:
    python3 bag_to_clip.py data.bag
    python3 bag_to_clip.py data.bag --start 5 --duration 10
    python3 bag_to_clip.py data.bag --start 30 --duration 10 --output demo.mp4

Requirements:
    pip3 install rosbags opencv-python numpy
"""

import sys
import os
import math
import argparse
import numpy as np
import cv2
from rosbags.rosbag1 import Reader
from rosbags.typesys import Stores, get_typestore

# --- Configuration ---
PANEL_HEIGHT = 480
RGB_WIDTH = 640
LIDAR_SIZE = 480
FPS = 15
LIDAR_RANGE_MAX = 8.0


def render_lidar_topdown(ranges, angle_min, angle_increment, range_max_display, size):
    """Render a 2D LaserScan as a top-down image."""
    img = np.zeros((size, size, 3), dtype=np.uint8)
    cx, cy = size // 2, size // 2
    scale = (size // 2 - 20) / range_max_display

    for r_m in range(1, int(range_max_display) + 1):
        r_px = int(r_m * scale)
        cv2.circle(img, (cx, cy), r_px, (40, 40, 40), 1)
        cv2.putText(img, f"{r_m}m", (cx + r_px - 15, cy - 5),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.35, (80, 80, 80), 1)

    cv2.line(img, (cx, 0), (cx, size), (30, 30, 30), 1)
    cv2.line(img, (0, cy), (size, cy), (30, 30, 30), 1)

    points = []
    for i, r in enumerate(ranges):
        if r <= 0.01 or math.isinf(r) or math.isnan(r) or r > range_max_display:
            continue
        angle = angle_min + i * angle_increment
        x = cx + int(r * math.sin(angle) * scale)
        y = cy - int(r * math.cos(angle) * scale)
        points.append((x, y, r))

    for x, y, r in points:
        ratio = min(r / range_max_display, 1.0)
        color = (0, int(255 * (1 - ratio)), int(255 * ratio))
        cv2.circle(img, (x, y), 2, color, -1)

    cv2.circle(img, (cx, cy), 5, (255, 255, 255), -1)
    cv2.putText(img, "ROBOT", (cx - 20, cy + 18),
                cv2.FONT_HERSHEY_SIMPLEX, 0.4, (255, 255, 255), 1)

    cv2.putText(img, "LiDAR Top-Down", (10, 25),
                cv2.FONT_HERSHEY_SIMPLEX, 0.6, (200, 200, 200), 1)

    return img


def process_bag(bag_path, output_path, start_sec, duration_sec):
    """Read bag, extract a time window, render RGB+LiDAR side-by-side."""

    print(f"Reading bag: {bag_path}")
    rgb_frames = []
    lidar_scans = []

    typestore = get_typestore(Stores.ROS1_NOETIC)

    TOPICS = {
        "/astra_cam/rgb/image_raw/compressed",
        "/scan",
    }

    with Reader(bag_path) as reader:
        # Determine bag time range
        bag_start_ns = reader.start_time
        bag_end_ns = reader.end_time
        bag_duration = (bag_end_ns - bag_start_ns) / 1e9

        clip_start_ns = bag_start_ns + int(start_sec * 1e9)
        clip_end_ns = clip_start_ns + int(duration_sec * 1e9)

        # Clamp to bag bounds
        if clip_start_ns > bag_end_ns:
            print(f"ERROR: Start time ({start_sec}s) is beyond bag duration ({bag_duration:.1f}s).")
            return
        if clip_end_ns > bag_end_ns:
            clip_end_ns = bag_end_ns
            actual_dur = (clip_end_ns - clip_start_ns) / 1e9
            print(f"  Note: Clamped duration to {actual_dur:.1f}s (bag ends at {bag_duration:.1f}s)")

        print(f"  Bag duration: {bag_duration:.1f}s")
        print(f"  Clip window:  {start_sec:.1f}s - {start_sec + duration_sec:.1f}s")

        connections = [c for c in reader.connections if c.topic in TOPICS]
        for connection, timestamp, rawdata in reader.messages(connections=connections):
            if timestamp < clip_start_ns or timestamp > clip_end_ns:
                continue

            topic = connection.topic
            msg = typestore.deserialize_ros1(rawdata, connection.msgtype)

            if topic == "/astra_cam/rgb/image_raw/compressed":
                np_arr = np.frombuffer(msg.data, np.uint8)
                img = cv2.imdecode(np_arr, cv2.IMREAD_COLOR)
                if img is not None:
                    rgb_frames.append((timestamp, img))

            elif topic == "/scan":
                scan = {
                    "ranges": list(msg.ranges),
                    "angle_min": float(msg.angle_min),
                    "angle_increment": float(msg.angle_increment),
                }
                lidar_scans.append((timestamp, scan))

    print(f"  RGB frames:  {len(rgb_frames)}")
    print(f"  LiDAR scans: {len(lidar_scans)}")

    if len(rgb_frames) == 0:
        print("ERROR: No RGB frames found in this time window. Exiting.")
        return

    def find_nearest(target_ts, candidates):
        if not candidates:
            return None
        best = min(candidates, key=lambda x: abs(x[0] - target_ts))
        return best[1]

    total_width = RGB_WIDTH + LIDAR_SIZE
    fourcc = cv2.VideoWriter_fourcc(*"avc1")
    writer = cv2.VideoWriter(output_path, fourcc, FPS, (total_width, PANEL_HEIGHT))

    print(f"\nRendering {len(rgb_frames)} frames...")

    for i, (ts, rgb_img) in enumerate(rgb_frames):
        rgb_resized = cv2.resize(rgb_img, (RGB_WIDTH, PANEL_HEIGHT))

        scan = find_nearest(ts, lidar_scans)
        if scan is not None:
            lidar_img = render_lidar_topdown(
                scan["ranges"], scan["angle_min"],
                scan["angle_increment"], LIDAR_RANGE_MAX, LIDAR_SIZE
            )
        else:
            lidar_img = np.zeros((LIDAR_SIZE, LIDAR_SIZE, 3), dtype=np.uint8)
            cv2.putText(lidar_img, "No LiDAR", (150, 240),
                        cv2.FONT_HERSHEY_SIMPLEX, 1, (100, 100, 100), 2)

        # Labels
        cv2.putText(rgb_resized, "RGB Camera", (10, 30),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 0), 2)

        # Timestamp
        elapsed = (ts - rgb_frames[0][0]) / 1e9
        for panel in [rgb_resized, lidar_img]:
            cv2.putText(panel, f"t={elapsed:.2f}s", (10, PANEL_HEIGHT - 15),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.5, (200, 200, 200), 1)

        combined = np.hstack([rgb_resized, lidar_img])
        writer.write(combined)

        if (i + 1) % 50 == 0 or i == len(rgb_frames) - 1:
            print(f"  Frame {i + 1}/{len(rgb_frames)}")

    writer.release()

    file_size_mb = os.path.getsize(output_path) / (1024 * 1024)
    clip_duration = len(rgb_frames) / FPS
    print(f"\nVideo saved: {output_path}")
    print(f"  Resolution: {total_width}x{PANEL_HEIGHT} @ {FPS}fps")
    print(f"  Duration:   {clip_duration:.1f}s")
    print(f"  File size:  {file_size_mb:.1f} MB")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Create a shareable RGB+LiDAR clip from a ROS1 bag file."
    )
    parser.add_argument("bag", help="Path to the ROS1 bag file")
    parser.add_argument("--start", type=float, default=0.0,
                        help="Start time in seconds from bag start (default: 0)")
    parser.add_argument("--duration", type=float, default=10.0,
                        help="Clip duration in seconds (default: 10)")
    parser.add_argument("--output", "-o", type=str, default=None,
                        help="Output MP4 path (default: <bagname>_clip.mp4)")

    args = parser.parse_args()

    if args.output is None:
        bag_name = os.path.splitext(os.path.basename(args.bag))[0]
        script_dir = os.path.dirname(os.path.abspath(__file__))
        args.output = os.path.join(script_dir, f"{bag_name}_clip.mp4")

    os.makedirs(os.path.dirname(os.path.abspath(args.output)), exist_ok=True)
    process_bag(args.bag, args.output, args.start, args.duration)
