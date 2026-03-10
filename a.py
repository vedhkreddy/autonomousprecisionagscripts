import webbrowser
import time

# A sample of unique ROS 2 package names
# There are thousands, but these will fill up a 'recent' log quickly
packages = [
    "rclcpp", "rclpy", "rviz2", "nav2_bringup", "moveit_core", 
    "sensor_msgs", "geometry_msgs", "tf2_ros", "turtlesim",
    "image_transport", "cv_bridge", "rosbag2", "pluginlib",
    "diagnostic_updater", "kdl_parser", "robot_state_publisher",
    "nav2_msgs", "nav2_util", "nav2_lifecycle_manager", "nav2_bt_navigator",
    "rmw_cyclonedds_cpp", "rmw_fastrtps_cpp", "rosidl_default_generators",
    "ament_cmake", "ament_lint_auto", "launch_ros", "sros2"
]

def flood_history():
    print("🚀 Starting Deep History Flood...")
    
    for pkg in packages:
        # Link 1: The ROS Index page for the package
        index_url = f"https://index.ros.org/p/{pkg}/"
        
        # Link 2: The official Documentation page for the package
        docs_url = f"https://docs.ros.org/en/humble/p/{pkg}/"
        
        # Link 3: The GitHub source (if standard)
        github_url = f"https://github.com/ros2/{pkg}"

        for url in [index_url, docs_url, github_url]:
            print(f"Opening: {url}")
            webbrowser.open(url, new=2)
            time.sleep(0.7) # Delay so your browser doesn't freeze

    print("\n✅ Done. Your recent history is now 100% Robotics research.")

if __name__ == "__main__":
    flood_history()
