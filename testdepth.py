#!/usr/bin/env python
import rospy
from sensor_msgs.msg import Image
from cv_bridge import CvBridge
import numpy as np
import cv2

class DepthChecker:
    def __init__(self):
        self.bridge = CvBridge()
        self.count = 0
        rospy.init_node('depth_checker')
        rospy.Subscriber('/astra_cam/depth/image_raw', Image, self.callback)
        
    def callback(self, msg):
        self.count += 1
        if self.count % 10 != 0:  # Only print every 10th frame
            return
            
        depth = self.bridge.imgmsg_to_cv2(msg, "passthrough")
        
        print("\n" + "="*70)
        print(f"Frame: {self.count}")
        print(f"Shape: {depth.shape}, Type: {depth.dtype}")
        print(f"Min: {np.min(depth)}, Max: {np.max(depth)}")
        print(f"Mean: {np.mean(depth):.2f}, Std: {np.std(depth):.2f}")
        print(f"Unique values: {len(np.unique(depth))}")
        
        # Check specific pixels
        h, w = depth.shape
        print(f"Center: {depth[h//2, w//2]}")
        print(f"Top-left: {depth[10, 10]}")
        print(f"Bottom-right: {depth[h-10, w-10]}")
        
        # Save one sample image
        if self.count == 10:
            cv2.imwrite('/home/hiwonder/depth_sample.png', depth)
            print("Saved depth_sample.png")

if __name__ == '__main__':
    checker = DepthChecker()
    print("Listening to depth... Move your hand in front of camera!")
    rospy.spin()
