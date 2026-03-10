"""
bag_to_video.py
Extracts RGB, Depth, and LiDAR from a ROS1 bag file and produces a single
side-by-side video: [RGB | Depth (colorized) | LiDAR (top-down)]

Usage:
    python3 bag_to_video.py <bag_file> [output_video_path]

Requirements:
    pip3 install rosbags opencv-python numpy
"""

import sys
import os
import math
import numpy as np
import cv2
from rosbags.rosbag1 import Reader
from rosbags.typesys import Stores, get_typestore


# --- Configuration ---
PANEL_HEIGHT = 240          # Height of each panel in the output video
RGB_WIDTH = 320             # Width of RGB and Depth panels
LIDAR_SIZE = 240            # LiDAR panel is square
FPS = 8                     # Output video FPS
FRAME_SKIP = 2              # Keep every Nth frame (2 = skip half)
LIDAR_RANGE_MAX = 8.0       # Max range (meters) to display for LiDAR


def render_lidar_topdown(ranges, angle_min, angle_increment, range_max_display, size):
    """Render a 2D LaserScan as a top-down image using OpenCV drawing."""
    img = np.zeros((size, size, 3), dtype=np.uint8)
    cx, cy = size // 2, size // 2
    scale = (size // 2 - 20) / range_max_display  # pixels per meter

    # Draw range rings
    for r_m in range(1, int(range_max_display) + 1):
        r_px = int(r_m * scale)
        cv2.circle(img, (cx, cy), r_px, (40, 40, 40), 1)
        cv2.putText(img, f"{r_m}m", (cx + r_px - 15, cy - 5),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.3, (80, 80, 80), 1)

    # Draw crosshairs
    cv2.line(img, (cx, 0), (cx, size), (30, 30, 30), 1)
    cv2.line(img, (0, cy), (size, cy), (30, 30, 30), 1)

    # Plot scan points
    points = []
    for i, r in enumerate(ranges):
        if r <= 0.01 or math.isinf(r) or math.isnan(r) or r > range_max_display:
            continue
        angle = angle_min + i * angle_increment
        # Convert: forward is up in image
        x = cx + int(r * math.sin(angle) * scale)  # left-right
        y = cy - int(r * math.cos(angle) * scale)  # forward is up
        points.append((x, y, r))

    # Draw points with color based on distance
    for x, y, r in points:
        # Color: close=green, far=red
        ratio = min(r / range_max_display, 1.0)
        color = (0, int(255 * (1 - ratio)), int(255 * ratio))
        cv2.circle(img, (x, y), 2, color, -1)

    # Draw robot position
    cv2.circle(img, (cx, cy), 5, (255, 255, 255), -1)
    cv2.putText(img, "ROBOT", (cx - 20, cy + 18),
                cv2.FONT_HERSHEY_SIMPLEX, 0.4, (255, 255, 255), 1)

    # Label
    cv2.putText(img, "LiDAR Top-Down", (10, 25),
                cv2.FONT_HERSHEY_SIMPLEX, 0.6, (200, 200, 200), 1)

    return img


def process_bag(bag_path, output_path):
    """Read bag, sync streams, render combined video."""

    # --- Pass 1: Extract all messages with timestamps ---
    print(f"Reading bag: {bag_path}")
    rgb_frames = []
    depth_frames = []
    lidar_scans = []

    typestore = get_typestore(Stores.ROS1_NOETIC)

    TOPICS = {
        "/astra_cam/rgb/image_raw/compressed",
        "/astra_cam/depth/image_raw",
        "/scan",
    }

    with Reader(bag_path) as reader:
        connections = [c for c in reader.connections if c.topic in TOPICS]
        for connection, timestamp, rawdata in reader.messages(connections=connections):
            topic = connection.topic
            msg = typestore.deserialize_ros1(rawdata, connection.msgtype)

            if topic == "/astra_cam/rgb/image_raw/compressed":
                np_arr = np.frombuffer(msg.data, np.uint8)
                img = cv2.imdecode(np_arr, cv2.IMREAD_COLOR)
                if img is not None:
                    rgb_frames.append((timestamp, img))

            elif topic == "/astra_cam/depth/image_raw":
                h, w = msg.height, msg.width
                encoding = msg.encoding
                if encoding == "16UC1":
                    depth = np.frombuffer(msg.data, dtype=np.uint16).reshape(h, w)
                elif encoding == "32FC1":
                    depth = np.frombuffer(msg.data, dtype=np.float32).reshape(h, w)
                else:
                    continue
                depth_frames.append((timestamp, depth))

            elif topic == "/scan":
                scan = {
                    "ranges": list(msg.ranges),
                    "angle_min": float(msg.angle_min),
                    "angle_increment": float(msg.angle_increment),
                }
                lidar_scans.append((timestamp, scan))

    print(f"  RGB frames:   {len(rgb_frames)}")
    print(f"  Depth frames: {len(depth_frames)}")
    print(f"  LiDAR scans:  {len(lidar_scans)}")

    if len(rgb_frames) == 0:
        print("ERROR: No RGB frames found. Exiting.")
        return

    # --- Pass 2: Sync and render ---
    # Use RGB as the master timeline, find nearest depth and lidar for each
    def find_nearest(target_ts, candidates):
        if not candidates:
            return None
        best = min(candidates, key=lambda x: abs(x[0] - target_ts))
        return best[1]

    # Prepare video writer
    total_width = RGB_WIDTH + RGB_WIDTH + LIDAR_SIZE
    fourcc = cv2.VideoWriter_fourcc(*"avc1")
    writer = cv2.VideoWriter(output_path, fourcc, FPS, (total_width, PANEL_HEIGHT))

    rgb_frames = rgb_frames[::FRAME_SKIP]
    print(f"\nRendering video ({len(rgb_frames)} frames, skip={FRAME_SKIP})...")

    for i, (ts, rgb_img) in enumerate(rgb_frames):
        # Resize RGB
        rgb_resized = cv2.resize(rgb_img, (RGB_WIDTH, PANEL_HEIGHT))

        # Find and render nearest depth
        depth_raw = find_nearest(ts, depth_frames)
        if depth_raw is not None:
            # Normalize and colorize
            d_vis = cv2.normalize(depth_raw, None, 0, 255, cv2.NORM_MINMAX)
            d_vis = d_vis.astype(np.uint8)
            d_color = cv2.applyColorMap(d_vis, cv2.COLORMAP_JET)
            depth_resized = cv2.resize(d_color, (RGB_WIDTH, PANEL_HEIGHT))
        else:
            depth_resized = np.zeros((PANEL_HEIGHT, RGB_WIDTH, 3), dtype=np.uint8)
            cv2.putText(depth_resized, "No Depth", (200, 240),
                        cv2.FONT_HERSHEY_SIMPLEX, 1, (100, 100, 100), 2)

        # Find and render nearest LiDAR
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

        # Add labels on each panel
        cv2.putText(rgb_resized, "RGB", (10, 25),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 0), 2)
        cv2.putText(depth_resized, "Depth", (10, 25),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 255), 2)

        # Add timestamp bar
        elapsed = (ts - rgb_frames[0][0]) / 1e9
        for panel in [rgb_resized, depth_resized, lidar_img]:
            cv2.putText(panel, f"t={elapsed:.2f}s", (10, PANEL_HEIGHT - 15),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.4, (200, 200, 200), 1)

        # Stitch horizontally
        combined = np.hstack([rgb_resized, depth_resized, lidar_img])
        writer.write(combined)

        if (i + 1) % 50 == 0 or i == len(rgb_frames) - 1:
            print(f"  Frame {i + 1}/{len(rgb_frames)}")

    writer.release()
    print(f"\nVideo saved: {output_path}")
    print(f"Resolution: {total_width}x{PANEL_HEIGHT} @ {FPS}fps")
    print(f"Duration: {len(rgb_frames) / FPS:.1f}s")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python3 bag_to_video.py <bag_file> [output_path]")
        sys.exit(1)

    bag_path = sys.argv[1]
    bag_name = os.path.splitext(os.path.basename(bag_path))[0]

    script_dir = os.path.dirname(os.path.abspath(__file__))
    default_output = os.path.join(script_dir, f"{bag_name}_combined.mp4")
    output_path = sys.argv[2] if len(sys.argv) > 2 else default_output

    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    process_bag(bag_path, output_path)
