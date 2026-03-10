"""
lidar_poster_pick.py
Scans bag files and renders poster-quality LiDAR images from the scan
with the most visible points (richest environment).

Usage:
    python3.12 lidar_poster_pick.py data/
"""

import sys
import os
import math
import glob
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.colors as mcolors
from matplotlib.patches import Circle
from matplotlib.collections import LineCollection
from rosbags.rosbag1 import Reader
from rosbags.typesys import Stores, get_typestore

MAX_RANGE = 8.0


def extract_lidar(bag_path):
    typestore = get_typestore(Stores.ROS1_NOETIC)
    scans = []
    with Reader(bag_path) as reader:
        connections = [c for c in reader.connections if c.topic == "/scan"]
        for connection, timestamp, rawdata in reader.messages(connections=connections):
            msg = typestore.deserialize_ros1(rawdata, connection.msgtype)
            scans.append({
                "timestamp": timestamp,
                "ranges": np.array(msg.ranges, dtype=np.float64),
                "angle_min": float(msg.angle_min),
                "angle_max": float(msg.angle_max),
                "angle_increment": float(msg.angle_increment),
            })
    return scans


def count_valid(scan):
    r = scan["ranges"]
    return np.sum((r > 0.05) & (r < MAX_RANGE) & np.isfinite(r))


def render_poster(scan, out_path, size_inches=12):
    """High-quality cartesian LiDAR visualization for a research poster."""
    ranges = scan["ranges"]
    angle_min = scan["angle_min"]
    angle_inc = scan["angle_increment"]
    angles = angle_min + np.arange(len(ranges)) * angle_inc

    valid = (ranges > 0.05) & (ranges < MAX_RANGE) & np.isfinite(ranges)
    v_ranges = ranges[valid]
    v_angles = angles[valid]

    # Cartesian: forward = +Y, left = -X (so left appears on left in image)
    x = -v_ranges * np.sin(v_angles)
    y = v_ranges * np.cos(v_angles)

    GREEN = "#4a7c59"
    GREEN_LIGHT = "#6ea67c"
    GRAY_TEXT = "#333333"
    GRAY_GRID = "#cccccc"

    fig, ax = plt.subplots(figsize=(size_inches, size_inches))
    fig.patch.set_facecolor("white")
    ax.set_facecolor("#fafafa")

    max_r = min(v_ranges.max() * 1.15, MAX_RANGE)

    # Range rings
    for r in range(1, int(max_r) + 1):
        circle = Circle((0, 0), r, fill=False, color=GRAY_GRID, linewidth=0.8,
                         linestyle=(0, (5, 5)))
        ax.add_patch(circle)
        ax.text(0.12, r + 0.06, f"{r} m", color="#999999", fontsize=9, ha="left")

    # Axis lines
    ax.axhline(0, color=GRAY_GRID, linewidth=0.6)
    ax.axvline(0, color=GRAY_GRID, linewidth=0.6)

    # Direction labels
    label_style = dict(color="#888888", fontsize=10, fontweight="bold")
    ax.text(0, max_r * 0.96, "FORWARD", ha="center", va="top", **label_style)
    ax.text(-max_r * 0.96, 0.15, "LEFT", ha="left", va="bottom", **label_style)
    ax.text(max_r * 0.96, 0.15, "RIGHT", ha="right", va="bottom", **label_style)

    # Scan points with glow effect
    norm = mcolors.Normalize(vmin=0.1, vmax=min(v_ranges.max(), MAX_RANGE))

    # Glow layer
    ax.scatter(x, y, c=v_ranges, cmap="YlGn", norm=norm,
               s=50, alpha=0.15, edgecolors="none", zorder=2)
    # Main points
    scatter = ax.scatter(x, y, c=v_ranges, cmap="YlGn", norm=norm,
                         s=16, alpha=0.92, edgecolors="none", zorder=3)

    # Connecting line
    ax.plot(x, y, color=GREEN_LIGHT, linewidth=0.4, alpha=0.3, zorder=2)

    # Robot marker
    ax.plot(0, 0, "o", color=GREEN, markersize=10, zorder=5)
    ax.annotate("", xy=(0, 0.5), xytext=(0, 0.05),
                arrowprops=dict(arrowstyle="-|>", color=GREEN, lw=1.8), zorder=5)

    # Colorbar
    cbar = fig.colorbar(scatter, ax=ax, pad=0.015, shrink=0.65, aspect=30)
    cbar.set_label("Distance (m)", color=GRAY_TEXT, fontsize=12, labelpad=10)
    cbar.ax.tick_params(colors=GRAY_TEXT, labelsize=9)
    cbar.outline.set_edgecolor(GRAY_GRID)

    ax.set_xlim(-max_r, max_r)
    ax.set_ylim(-max_r * 0.5, max_r)
    ax.set_aspect("equal")
    ax.set_xlabel("Lateral Distance (m)", color=GRAY_TEXT, fontsize=12, labelpad=8)
    ax.set_ylabel("Forward Distance (m)", color=GRAY_TEXT, fontsize=12, labelpad=8)
    ax.set_title("2D LiDAR Scan", color=GRAY_TEXT, fontsize=18,
                 fontweight="bold", pad=18)
    ax.tick_params(colors="#888888", labelsize=9)
    for spine in ax.spines.values():
        spine.set_color(GRAY_GRID)

    fig.savefig(out_path, dpi=300, facecolor="white", bbox_inches="tight")
    plt.close(fig)
    print(f"  Saved: {out_path}")


def render_polar(scan, out_path, size_inches=12):
    """High-quality polar LiDAR visualization."""
    ranges = scan["ranges"]
    angle_min = scan["angle_min"]
    angle_inc = scan["angle_increment"]
    angles = angle_min + np.arange(len(ranges)) * angle_inc

    valid = (ranges > 0.05) & (ranges < MAX_RANGE) & np.isfinite(ranges)
    v_ranges = ranges[valid]
    v_angles = angles[valid]

    GREEN = "#4a7c59"
    GRAY_TEXT = "#333333"
    GRAY_GRID = "#cccccc"

    fig, ax = plt.subplots(figsize=(size_inches, size_inches),
                           subplot_kw={"projection": "polar"})
    fig.patch.set_facecolor("white")
    ax.set_facecolor("white")

    theta = v_angles + np.pi / 2

    norm = mcolors.Normalize(vmin=0.1, vmax=min(v_ranges.max(), MAX_RANGE))

    # Glow
    ax.scatter(theta, v_ranges, c=v_ranges, cmap="YlGn", norm=norm,
               s=40, alpha=0.15, edgecolors="none", zorder=2)
    # Points
    scatter = ax.scatter(theta, v_ranges, c=v_ranges, cmap="YlGn", norm=norm,
                         s=14, alpha=0.9, edgecolors="none", zorder=3)

    # Line segments
    points = np.array([theta, v_ranges]).T.reshape(-1, 1, 2)
    segments = np.concatenate([points[:-1], points[1:]], axis=1)
    angle_diffs = np.abs(np.diff(theta))
    close = angle_diffs < (angle_inc * 3)
    lc = LineCollection(segments[close], cmap="YlGn", norm=norm,
                        linewidths=2.0, alpha=0.4, zorder=2)
    lc.set_array(v_ranges[:-1][close])
    ax.add_collection(lc)

    ax.set_theta_zero_location("N")
    ax.set_theta_direction(-1)

    max_display = min(v_ranges.max() * 1.15, MAX_RANGE)
    ax.set_rmax(max_display)
    ring_max = int(min(v_ranges.max() + 1, MAX_RANGE))
    ax.set_rticks(np.arange(1, ring_max + 1))
    ax.set_yticklabels([f"{r} m" for r in range(1, ring_max + 1)],
                       color="#666666", fontsize=9)

    ax.grid(True, color=GRAY_GRID, linewidth=0.5, alpha=0.7)
    ax.tick_params(axis="x", colors="#888888", labelsize=9)

    # Robot
    ax.plot(0, 0, "o", color=GREEN, markersize=9, zorder=5)

    cbar = fig.colorbar(scatter, ax=ax, pad=0.08, shrink=0.65, aspect=30)
    cbar.set_label("Distance (m)", color=GRAY_TEXT, fontsize=12, labelpad=10)
    cbar.ax.tick_params(colors=GRAY_TEXT, labelsize=9)
    cbar.outline.set_edgecolor(GRAY_GRID)

    ax.set_title("2D LiDAR Scan", color=GRAY_TEXT, fontsize=18,
                 fontweight="bold", pad=25)

    fig.savefig(out_path, dpi=300, facecolor="white", bbox_inches="tight")
    plt.close(fig)
    print(f"  Saved: {out_path}")


def main():
    target = sys.argv[1] if len(sys.argv) > 1 else "data/"
    if os.path.isdir(target):
        bag_files = sorted(glob.glob(os.path.join(target, "**/*.bag"), recursive=True))
    else:
        bag_files = [target]

    out_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "lidar_output")
    os.makedirs(out_dir, exist_ok=True)

    best_scan = None
    best_count = 0
    best_name = ""

    for bag_path in bag_files:
        name = os.path.splitext(os.path.basename(bag_path))[0]
        print(f"Scanning {name}...")
        scans = extract_lidar(bag_path)
        if not scans:
            continue
        # Find scan with the most valid points
        for s in scans:
            c = count_valid(s)
            if c > best_count:
                best_count = c
                best_scan = s
                best_name = name

    if best_scan is None:
        print("No valid scans found.")
        sys.exit(1)

    print(f"\nBest scan: {best_name} with {best_count} valid points")

    render_poster(best_scan, os.path.join(out_dir, "lidar_poster_cartesian_best.png"))
    render_polar(best_scan, os.path.join(out_dir, "lidar_poster_polar_best.png"))

    print("\nDone!")


if __name__ == "__main__":
    main()
