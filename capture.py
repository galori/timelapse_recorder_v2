#!/usr/bin/env python3
"""
Single-frame capture utility for timelapse recorder v2
Captures one frame from the MJPEG stream on demand
"""

import cv2
import os
import sys
from datetime import datetime

# Add parent directory to path so we can import log_manager when running from subdirectory
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
PARENT_DIR = os.path.dirname(BASE_DIR)
if PARENT_DIR not in sys.path:
    sys.path.insert(0, PARENT_DIR)

# Import logging
try:
    from log_manager import log_info, log_warning, log_error, log_debug
except ImportError:
    # Fallback when log_manager isn't available (shouldn't happen)
    def log_info(msg): print(f"[INFO] {msg}")
    def log_warning(msg): print(f"[WARNING] {msg}")
    def log_error(msg): print(f"[ERROR] {msg}")
    def log_debug(msg): print(f"[DEBUG] {msg}")


def get_base_path():
    """Get the base path for directories - works in Docker and on host"""
    # Check if we're in Docker by looking for /app
    if os.path.exists('/app') and os.path.isdir('/app'):
        return '/app'
    # Otherwise use the script location
    return BASE_DIR


def capture_single_frame(screenshot_dir, frame_count):
    """
    Capture a single frame from the video stream

    Args:
        screenshot_dir: Directory to save the screenshot
        frame_count: Current frame count for filename

    Returns:
        str: Full path to saved screenshot

    Raises:
        Exception: If stream cannot be opened or frame cannot be captured
    """
    # Get stream URL from environment or use default
    stream_url = os.environ.get('STREAM_URL', 'http://raspberrypi:8080/?action=stream')
    log_info(f"Attempting to capture frame from: {stream_url}")

    # Open stream and grab one frame
    try:
        cap = cv2.VideoCapture(stream_url)
        cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)  # Minimize buffer delay
    except Exception as e:
        log_error(f"Failed to create VideoCapture: {e}")
        raise Exception(f"Failed to create VideoCapture: {e}")

    if not cap.isOpened():
        log_error(f"Could not open video stream from {stream_url}")
        raise Exception(f"Could not open video stream from {stream_url}")

    # Read a frame
    ret, frame = cap.read()
    cap.release()

    if not ret:
        log_error("Could not read frame from stream")
        raise Exception("Could not read frame from stream")

    # Ensure screenshot directory exists (use absolute path)
    base_path = get_base_path()
    abs_screenshot_dir = os.path.join(base_path, screenshot_dir)
    os.makedirs(abs_screenshot_dir, exist_ok=True)

    # Generate filename with timestamp and sequence
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    filename = f"frame_{timestamp}_{frame_count:04d}.jpg"
    filepath = os.path.join(abs_screenshot_dir, filename)

    # Save frame
    success = cv2.imwrite(filepath, frame)

    if not success:
        log_error(f"Failed to save frame to {filepath}")
        raise Exception(f"Failed to save frame to {filepath}")

    log_info(f"Captured frame {frame_count} to {filepath}")
    return filepath


def test_capture():
    """Test function to verify capture works"""
    base_path = get_base_path()
    test_dir = os.path.join(base_path, "test_capture")
    os.makedirs(test_dir, exist_ok=True)

    try:
        log_info("Running capture test...")
        filepath = capture_single_frame(test_dir, 0)
        print(f"✓ Test capture successful: {filepath}")
        return True
    except Exception as e:
        print(f"✗ Test capture failed: {e}")
        log_error(f"Capture test failed: {e}")
        return False
    finally:
        # Cleanup
        import shutil
        if os.path.exists(test_dir):
            shutil.rmtree(test_dir)
            log_debug("Cleaned up test directory")


if __name__ == '__main__':
    test_capture()

