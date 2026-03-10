import sys
from rosbags.rosbag1 import Reader

if len(sys.argv) < 2:
    print("Usage: python3 list_topics.py <path_to_bag>")
    sys.exit(1)

with Reader(sys.argv[1]) as reader:
    print(f"\nBag duration: {(reader.duration) / 1e9:.1f} seconds")
    print(f"Message count: {reader.message_count}\n")
    print(f"{'Topic':<50} {'Type':<40} {'Count':>8}")
    print("-" * 100)
    for topic, info in sorted(reader.topics.items()):
        print(f"{topic:<50} {info.msgtype:<40} {info.msgcount:>8}")
