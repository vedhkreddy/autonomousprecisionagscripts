"""
lidar_analysis.py
Parses LiDAR data from ROS1 bag files, finds a clip where the left-side
distance stays constant, and produces:
  1. A time-series graph of the constant-distance clip
  2. A high-quality LiDAR polar/top-down visualization for a research poster

Usage:
    python3 lidar_analysis.py <bag_file_or_directory>

Requirements:
    pip3 install rosbags numpy matplotlib
"""

import sys
import os
import math
import glob
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Circle, FancyArrowPatch
from matplotlib.collections import LineCollection
import matplotlib.colors as mcolors
from rosbags.rosbag1 import Reader
from rosbags.typesys import Stores, get_typestore


# --- Config ---
LEFT_ANGLE_MIN_DEG = 30    # Left side angular range (degrees from forward)
LEFT_ANGLE_MAX_DEG = 120
CLIP_DURATION_SEC = 5.0     # Desired clip length in seconds
STABILITY_WINDOW = 0.5      # Rolling window in seconds for stability check
MAX_RANGE = 8.0             # Ignore readings beyond this


def extract_lidar(bag_path):
    """Extract all LiDAR scans from a bag file."""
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
                "range_min": float(msg.range_min),
                "range_max": float(msg.range_max),
            })
    return scans


def compute_left_distance(scan):
    """Compute the mean distance of valid readings on the left side."""
    angles = scan["angle_min"] + np.arange(len(scan["ranges"])) * scan["angle_increment"]
    left_min = math.radians(LEFT_ANGLE_MIN_DEG)
    left_max = math.radians(LEFT_ANGLE_MAX_DEG)
    mask = (angles >= left_min) & (angles <= left_max)
    left_ranges = scan["ranges"][mask]
    # Filter out invalid readings
    valid = left_ranges[(left_ranges > 0.05) & (left_ranges < MAX_RANGE) &
                        np.isfinite(left_ranges)]
    if len(valid) < 5:
        return np.nan
    return np.median(valid)


def find_stable_clip(times, distances, clip_dur=CLIP_DURATION_SEC):
    """Find the clip of clip_dur seconds with the lowest std deviation."""
    valid_mask = np.isfinite(distances)
    if valid_mask.sum() < 10:
        return None

    best_score = float("inf")
    best_start = 0
    n = len(times)

    for i in range(n):
        t_start = times[i]
        t_end = t_start + clip_dur
        in_window = (times >= t_start) & (times <= t_end) & valid_mask
        count = in_window.sum()
        if count < 10:
            continue
        std = np.std(distances[in_window])
        mean = np.mean(distances[in_window])
        # Coefficient of variation penalizes high variance relative to mean
        cv = std / mean if mean > 0.1 else float("inf")
        if cv < best_score:
            best_score = cv
            best_start = i
            best_end_time = t_end

    t_start = times[best_start]
    t_end = t_start + clip_dur
    clip_mask = (times >= t_start) & (times <= t_end) & valid_mask
    return {
        "start_idx": best_start,
        "mask": clip_mask,
        "cv": best_score,
        "mean": np.mean(distances[clip_mask]),
        "std": np.std(distances[clip_mask]),
        "t_start": t_start,
        "t_end": t_start + clip_dur,
    }


def plot_distance_graph(times, distances, clip_info, out_path):
    """Plot the left-side distance over time, highlighting the stable clip."""
    # Poster-matching colors
    GREEN = "#4a7c59"       # Matches poster header green
    GREEN_LIGHT = "#6ea67c"
    GREEN_FILL = "#c8e6cf"
    RED_ACCENT = "#c0392b"
    GRAY_TEXT = "#333333"
    GRAY_GRID = "#cccccc"

    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(12, 8), gridspec_kw={"height_ratios": [1, 2]})
    fig.patch.set_facecolor("white")

    valid = np.isfinite(distances)

    # --- Top: Full timeline with clip highlighted ---
    ax1.set_facecolor("white")
    ax1.plot(times[valid], distances[valid], color=GREEN, linewidth=0.8, alpha=0.8, label="Left-side distance")
    clip_mask = clip_info["mask"]
    ax1.axvspan(clip_info["t_start"], clip_info["t_end"], alpha=0.20, color=GREEN_FILL,
                edgecolor=GREEN, linewidth=1.5, label="Selected clip")
    ax1.set_xlabel("Time (s)", color=GRAY_TEXT, fontsize=11)
    ax1.set_ylabel("Distance (m)", color=GRAY_TEXT, fontsize=11)
    ax1.set_title("Full Recording — Left-Side LiDAR Distance", color=GRAY_TEXT, fontsize=13, fontweight="bold")
    ax1.tick_params(colors=GRAY_TEXT)
    ax1.legend(facecolor="white", edgecolor=GRAY_GRID, labelcolor=GRAY_TEXT, fontsize=9)
    ax1.grid(True, color=GRAY_GRID, alpha=0.5, linewidth=0.5)
    for spine in ax1.spines.values():
        spine.set_color(GRAY_GRID)

    # --- Bottom: Zoomed clip ---
    ax2.set_facecolor("white")
    clip_times = times[clip_mask]
    clip_dists = distances[clip_mask]
    clip_times_rel = clip_times - clip_times[0]

    ax2.plot(clip_times_rel, clip_dists, color=GREEN, linewidth=2.0, marker="o",
             markersize=4, markerfacecolor=GREEN, markeredgecolor="white",
             markeredgewidth=0.5, alpha=0.9)

    mean_val = clip_info["mean"]
    std_val = clip_info["std"]
    ax2.axhline(y=mean_val, color=RED_ACCENT, linestyle="--", linewidth=1.5, alpha=0.7,
                label=f"Mean = {mean_val:.3f} m")
    ax2.fill_between(clip_times_rel, mean_val - std_val, mean_val + std_val,
                     alpha=0.15, color=RED_ACCENT, label=f"±1σ = {std_val:.3f} m")

    ax2.set_xlabel("Time within clip (s)", color=GRAY_TEXT, fontsize=11)
    ax2.set_ylabel("Distance (m)", color=GRAY_TEXT, fontsize=11)
    ax2.set_title(f"Stable Clip — Wall-Following at {mean_val:.2f} m (σ = {std_val:.3f} m)",
                  color=GRAY_TEXT, fontsize=13, fontweight="bold")
    ax2.tick_params(colors=GRAY_TEXT)
    ax2.legend(facecolor="white", edgecolor=GRAY_GRID, labelcolor=GRAY_TEXT, fontsize=10)
    ax2.grid(True, color=GRAY_GRID, alpha=0.5, linewidth=0.5)
    for spine in ax2.spines.values():
        spine.set_color(GRAY_GRID)

    # Keep y-axis tight around the data
    y_pad = max(std_val * 4, 0.1)
    ax2.set_ylim(mean_val - y_pad, mean_val + y_pad)

    plt.tight_layout(pad=1.5)
    fig.savefig(out_path, dpi=200, facecolor="white", bbox_inches="tight")
    plt.close(fig)
    print(f"  Distance graph saved: {out_path}")


def render_poster_lidar(scan, out_path, size_inches=10):
    """Render a single LiDAR scan as a poster-quality polar visualization (light theme)."""
    GREEN = "#4a7c59"
    GRAY_TEXT = "#333333"
    GRAY_GRID = "#cccccc"

    ranges = scan["ranges"]
    angle_min = scan["angle_min"]
    angle_inc = scan["angle_increment"]
    angles = angle_min + np.arange(len(ranges)) * angle_inc

    valid = (ranges > 0.05) & (ranges < MAX_RANGE) & np.isfinite(ranges)
    v_ranges = ranges[valid]
    v_angles = angles[valid]

    fig, ax = plt.subplots(figsize=(size_inches, size_inches), subplot_kw={"projection": "polar"})
    fig.patch.set_facecolor("white")
    ax.set_facecolor("white")

    theta = v_angles + np.pi / 2

    norm = mcolors.Normalize(vmin=0.1, vmax=min(v_ranges.max(), MAX_RANGE))

    scatter = ax.scatter(theta, v_ranges, c=v_ranges, cmap="YlGn", norm=norm,
                         s=16, alpha=0.9, edgecolors="none", zorder=3)

    points = np.array([theta, v_ranges]).T.reshape(-1, 1, 2)
    segments = np.concatenate([points[:-1], points[1:]], axis=1)
    angle_diffs = np.abs(np.diff(theta))
    close_mask = angle_diffs < (angle_inc * 3)
    lc = LineCollection(segments[close_mask], cmap="YlGn", norm=norm,
                        linewidths=2.0, alpha=0.5, zorder=2)
    lc.set_array(v_ranges[:-1][close_mask])
    ax.add_collection(lc)

    ax.set_theta_zero_location("N")
    ax.set_theta_direction(-1)
    ax.set_rmax(min(v_ranges.max() * 1.1, MAX_RANGE))
    ring_max = int(min(v_ranges.max() + 1, MAX_RANGE))
    ax.set_rticks(np.arange(1, ring_max + 1))
    ax.set_yticklabels([f"{r} m" for r in range(1, ring_max + 1)],
                       color="#666666", fontsize=8)
    ax.grid(True, color=GRAY_GRID, linewidth=0.5, alpha=0.7)
    ax.tick_params(axis="x", colors="#888888", labelsize=8)

    ax.plot(0, 0, "o", color=GREEN, markersize=8, zorder=5)

    cbar = fig.colorbar(scatter, ax=ax, pad=0.08, shrink=0.7, aspect=30)
    cbar.set_label("Distance (m)", color=GRAY_TEXT, fontsize=11)
    cbar.ax.tick_params(colors=GRAY_TEXT, labelsize=9)
    cbar.outline.set_edgecolor(GRAY_GRID)

    ax.set_title("2D LiDAR Scan — Top-Down View",
                 color=GRAY_TEXT, fontsize=16, fontweight="bold", pad=20)

    fig.savefig(out_path, dpi=300, facecolor="white", bbox_inches="tight")
    plt.close(fig)
    print(f"  Poster LiDAR image saved: {out_path}")


def render_poster_cartesian(scan, out_path, size_inches=10):
    """Render a LiDAR scan as a cartesian top-down for poster use (light theme)."""
    GREEN = "#4a7c59"
    GREEN_LIGHT = "#6ea67c"
    GREEN_FILL = "#c8e6cf"
    GRAY_TEXT = "#333333"
    GRAY_GRID = "#cccccc"
    GRAY_LIGHT = "#e8e8e8"

    ranges = scan["ranges"]
    angle_min = scan["angle_min"]
    angle_inc = scan["angle_increment"]
    angles = angle_min + np.arange(len(ranges)) * angle_inc

    valid = (ranges > 0.05) & (ranges < MAX_RANGE) & np.isfinite(ranges)
    v_ranges = ranges[valid]
    v_angles = angles[valid]

    # Left appears on left in image
    x = -v_ranges * np.sin(v_angles)
    y = v_ranges * np.cos(v_angles)

    fig, ax = plt.subplots(figsize=(size_inches, size_inches))
    fig.patch.set_facecolor("white")
    ax.set_facecolor("#fafafa")

    max_r = min(v_ranges.max() * 1.1, MAX_RANGE)
    for r in range(1, int(max_r) + 1):
        circle = Circle((0, 0), r, fill=False, color=GRAY_GRID, linewidth=0.8,
                         linestyle=(0, (5, 5)))
        ax.add_patch(circle)
        ax.text(0.12, r + 0.06, f"{r} m", color="#999999", fontsize=9, ha="left")

    ax.axhline(0, color=GRAY_GRID, linewidth=0.6)
    ax.axvline(0, color=GRAY_GRID, linewidth=0.6)

    label_style = dict(color="#888888", fontsize=10, fontweight="bold")
    ax.text(0, max_r * 0.96, "FORWARD", ha="center", va="top", **label_style)
    ax.text(-max_r * 0.96, 0.15, "LEFT", ha="left", va="bottom", **label_style)
    ax.text(max_r * 0.96, 0.15, "RIGHT", ha="right", va="bottom", **label_style)

    norm = mcolors.Normalize(vmin=0.1, vmax=min(v_ranges.max(), MAX_RANGE))
    # Glow layer
    ax.scatter(x, y, c=v_ranges, cmap="YlGn", norm=norm,
               s=50, alpha=0.15, edgecolors="none", zorder=2)
    scatter = ax.scatter(x, y, c=v_ranges, cmap="YlGn", norm=norm,
                         s=18, alpha=0.9, edgecolors="none", zorder=3)
    ax.plot(x, y, color=GREEN_LIGHT, linewidth=0.4, alpha=0.3, zorder=2)

    # Robot
    ax.plot(0, 0, "o", color=GREEN, markersize=10, zorder=5)
    ax.annotate("", xy=(0, 0.5), xytext=(0, 0.05),
                arrowprops=dict(arrowstyle="-|>", color=GREEN, lw=1.8), zorder=5)

    # Highlight left side region
    left_min_rad = math.radians(LEFT_ANGLE_MIN_DEG)
    left_max_rad = math.radians(LEFT_ANGLE_MAX_DEG)
    fan_angles = np.linspace(left_min_rad, left_max_rad, 50)
    fan_r = max_r * 0.97
    fan_x = -fan_r * np.sin(fan_angles)
    fan_y = fan_r * np.cos(fan_angles)
    ax.fill(np.concatenate([[0], fan_x, [0]]),
            np.concatenate([[0], fan_y, [0]]),
            alpha=0.08, color=GREEN_FILL, zorder=1)
    mid_angle = (left_min_rad + left_max_rad) / 2
    ax.text(-max_r * 0.7 * math.sin(mid_angle), max_r * 0.7 * math.cos(mid_angle),
            "LEFT\nREGION", color=GREEN, fontsize=9, ha="center", va="center",
            fontweight="bold", alpha=0.5)

    cbar = fig.colorbar(scatter, ax=ax, pad=0.02, shrink=0.7, aspect=30)
    cbar.set_label("Distance (m)", color=GRAY_TEXT, fontsize=11)
    cbar.ax.tick_params(colors=GRAY_TEXT, labelsize=9)
    cbar.outline.set_edgecolor(GRAY_GRID)

    ax.set_xlim(-max_r, max_r)
    ax.set_ylim(-max_r * 0.6, max_r)
    ax.set_aspect("equal")
    ax.set_xlabel("Lateral Distance (m)", color=GRAY_TEXT, fontsize=11)
    ax.set_ylabel("Forward Distance (m)", color=GRAY_TEXT, fontsize=11)
    ax.set_title("2D LiDAR Scan — Top-Down View", color=GRAY_TEXT, fontsize=16,
                 fontweight="bold", pad=15)
    ax.tick_params(colors="#888888", labelsize=9)
    for spine in ax.spines.values():
        spine.set_color(GRAY_GRID)

    fig.savefig(out_path, dpi=300, facecolor="white", bbox_inches="tight")
    plt.close(fig)
    print(f"  Poster LiDAR (cartesian) saved: {out_path}")


def main():
    if len(sys.argv) < 2:
        print("Usage: python3 lidar_analysis.py <bag_file_or_directory>")
        sys.exit(1)

    target = sys.argv[1]

    # Collect bag files
    if os.path.isdir(target):
        bag_files = sorted(glob.glob(os.path.join(target, "*.bag")))
    else:
        bag_files = [target]

    if not bag_files:
        print("No .bag files found.")
        sys.exit(1)

    out_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "lidar_output")
    os.makedirs(out_dir, exist_ok=True)

    # Search across all bags for the best stable clip
    best_clip = None
    best_bag = None
    best_data = None

    for bag_path in bag_files:
        bag_name = os.path.splitext(os.path.basename(bag_path))[0]
        print(f"\n{'='*60}")
        print(f"Processing: {bag_name}")
        print(f"{'='*60}")

        scans = extract_lidar(bag_path)
        if len(scans) < 20:
            print(f"  Only {len(scans)} scans — too short, skipping.")
            continue

        # Compute left-side distance for each scan
        times_ns = np.array([s["timestamp"] for s in scans])
        times = (times_ns - times_ns[0]) / 1e9  # seconds from start
        distances = np.array([compute_left_distance(s) for s in scans])
        valid_count = np.isfinite(distances).sum()
        print(f"  {len(scans)} scans, {valid_count} valid left-side readings")

        if valid_count < 20:
            print("  Not enough valid readings — skipping.")
            continue

        clip = find_stable_clip(times, distances)
        if clip is None:
            print("  Could not find a stable clip — skipping.")
            continue

        print(f"  Best clip: t={clip['t_start']:.1f}–{clip['t_end']:.1f}s, "
              f"mean={clip['mean']:.3f}m, σ={clip['std']:.3f}m, CV={clip['cv']:.4f}")

        if best_clip is None or clip["cv"] < best_clip["cv"]:
            best_clip = clip
            best_bag = bag_name
            best_data = (times, distances, scans, bag_path)

    if best_clip is None:
        print("\nNo stable clip found in any bag file.")
        sys.exit(1)

    times, distances, scans, bag_path = best_data
    print(f"\n{'='*60}")
    print(f"BEST CLIP from: {best_bag}")
    print(f"  Time: {best_clip['t_start']:.1f} – {best_clip['t_end']:.1f} s")
    print(f"  Mean distance: {best_clip['mean']:.3f} m")
    print(f"  Std deviation: {best_clip['std']:.3f} m")
    print(f"  CV: {best_clip['cv']:.4f}")
    print(f"{'='*60}")

    # 1) Plot distance graph
    graph_path = os.path.join(out_dir, f"{best_bag}_distance_graph.png")
    plot_distance_graph(times, distances, best_clip, graph_path)

    # 2) Render poster-quality LiDAR from a scan in the middle of the clip
    clip_mask = best_clip["mask"]
    clip_indices = np.where(clip_mask)[0]
    mid_idx = clip_indices[len(clip_indices) // 2]
    mid_scan = scans[mid_idx]

    polar_path = os.path.join(out_dir, f"{best_bag}_lidar_poster_polar.png")
    render_poster_lidar(mid_scan, polar_path)

    cart_path = os.path.join(out_dir, f"{best_bag}_lidar_poster_cartesian.png")
    render_poster_cartesian(mid_scan, cart_path)

    print(f"\nAll outputs saved to: {out_dir}/")


if __name__ == "__main__":
    main()
