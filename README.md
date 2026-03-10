# farmscripts

This repo is not a complete or cleaned-up project. It's a loose collection of scripts I wrote and used for my science fair project involving a robot with an Astra RGB-D camera and a LiDAR scanner.

Some things are missing, some things are messy. This is just what I had on hand.

## Scripts

- **bag_to_video.py** — Converts a ROS1 bag file into a side-by-side video showing RGB, depth, and LiDAR data.
- **listtopics.py** — Lists all topics and message counts in a ROS bag file.
- **testdepth.py** — Subscribes to depth camera topics from a running ROS master and logs stats.

## Usage

```bash
python3 bag_to_video.py <bag_file> [output_video_path]
python3 listtopics.py <path_to_bag>
```

## Dependencies

```bash
pip3 install rosbags opencv-python numpy
```
