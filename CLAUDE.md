# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

Farmscripts is a collection of Python 3 utility scripts for processing and visualizing ROS1 (Robot Operating System) sensor data, specifically from a robot equipped with an Astra RGB-D camera and a LiDAR scanner.

## Running Scripts

```bash
# Convert a ROS1 bag file to a side-by-side video (RGB + Depth + LiDAR)
python3 bag_to_video.py <bag_file> [output_video_path]

# List all topics and message counts in a ROS bag file
python3 listtopics.py <path_to_bag>

# Run a ROS1 depth camera subscriber (requires running ROS master)
python3 testdepth.py
```

## Dependencies

```bash
pip3 install rosbags opencv-python numpy
```

No build step, package manager config, or test framework is used.

## Architecture

Four standalone scripts with no shared modules:

- **bag_to_video.py** — Main tool. Reads ROS1 bag files via `rosbags`, extracts RGB (compressed), depth, and LiDAR (`/scan`) topics, synchronizes them by nearest timestamp, and renders a combined MP4 video. Hardcoded constants control output resolution (640x480 RGB, 480x480 LiDAR panel) and FPS (15).
- **listtopics.py** — Inspects a bag file and prints topic names with message counts.
- **testdepth.py** — A `rospy` node that subscribes to depth camera topics and logs statistics. Requires a live ROS1 environment.
- **a.py** — Unrelated browser utility.

## Sensor Topics Used

- `/astra_cam/rgb/image_raw/compressed` — Compressed RGB images
- `/astra_cam/depth/image_raw` — Raw depth images (16UC1)
- `/scan` — 2D LiDAR scans
