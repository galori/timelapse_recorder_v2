#!/usr/bin/env python3
"""
Video encoding utilities for timelapse recorder v2
Encodes screenshots into MP4 video using ffmpeg
"""

import os
import sys
import subprocess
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
    # Fallback when log_manager isn't available
    def log_info(msg): print(f"[INFO] {msg}")
    def log_warning(msg): print(f"[WARNING] {msg}")
    def log_error(msg): print(f"[ERROR] {msg}")
    def log_debug(msg): print(f"[DEBUG] {msg}")


def get_base_path():
    """Get the base path for directories - works in Docker and on host"""
    if os.path.exists('/app') and os.path.isdir('/app'):
        return '/app'
    return BASE_DIR


def encode_from_dir(screenshot_dir, session_id):
    """
    Encode video from all frames in a directory

    Args:
        screenshot_dir: Directory containing frame_*.jpg files
        session_id: Session identifier for video filename

    Returns:
        dict: Result with video_file, video_path, duration, and frame_count

    Raises:
        Exception: If no frames found or ffmpeg fails
    """
    base_path = get_base_path()

    # Resolve full path
    abs_screenshot_dir = os.path.join(base_path, screenshot_dir)
    log_info(f"Encoding video from: {abs_screenshot_dir}")

    # Find all frame files
    frame_files = sorted([f for f in os.listdir(abs_screenshot_dir) if f.startswith("frame_")])

    if not frame_files:
        log_error(f"No frames found in {abs_screenshot_dir}")
        raise Exception(f"No frames found in {screenshot_dir}")

    frame_count = len(frame_files)
    log_info(f"Found {frame_count} frames")

    # Get FPS from environment
    fps = int(os.environ.get('FPS', '10'))
    log_info(f"Output FPS: {fps}")

    # Create file list for ffmpeg concat
    file_list = os.path.join(abs_screenshot_dir, "file_list.txt")
    with open(file_list, 'w') as f:
        for frame_file in frame_files:
            f.write(f"file '{os.path.join(abs_screenshot_dir, frame_file)}'\n")

    # Generate video filename and path
    video_dir = os.path.join(base_path, "videos")
    os.makedirs(video_dir, exist_ok=True)

    video_filename = f"timelapse_{session_id.replace('session_', '')}.mp4"
    video_path = os.path.join(video_dir, video_filename)

    # ffmpeg command to create video
    ffmpeg_cmd = [
        'ffmpeg', '-y',
        '-f', 'concat',
        '-safe', '0',
        '-i', file_list,
        '-c:v', 'libx264',
        '-pix_fmt', 'yuv420p',
        '-r', str(fps),
        '-movflags', '+faststart',
        '-an',
        video_path
    ]

    log_info("Starting ffmpeg encoding...")
    log_debug(f"FFmpeg command: {' '.join(ffmpeg_cmd)}")

    result = subprocess.run(ffmpeg_cmd, capture_output=True, text=True)

    # Cleanup file list
    os.remove(file_list)

    if result.returncode != 0:
        log_error(f"FFmpeg failed: {result.stderr}")
        raise Exception(f"FFmpeg failed: {result.stderr}")

    # Get final duration
    duration = get_video_duration(video_path)

    log_info(f"Video created: {video_filename} ({duration}s, {frame_count} frames)")

    # Handle screenshot cleanup
    cleanup_enabled = os.environ.get('CLEANUP_SCREENSHOTS', 'false').lower() == 'true'
    if cleanup_enabled:
        log_info("Cleaning up screenshots...")
        for frame_file in frame_files:
            os.remove(os.path.join(abs_screenshot_dir, frame_file))
        log_debug("Screenshots cleaned up")
    else:
        log_debug("Screenshots preserved (CLEANUP_SCREENSHOTS=false)")

    return {
        'video_file': video_filename,
        'video_path': video_path,
        'duration': duration,
        'frame_count': frame_count
    }


def get_video_duration(video_path):
    """Get duration of video file in seconds"""
    try:
        cmd = [
            'ffprobe', '-v', 'error',
            '-show_entries', 'format=duration',
            '-of', 'default=noprint_wrappers=1:nokey=1',
            video_path
        ]
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=5)
        return round(float(result.stdout.strip()), 2)
    except Exception as e:
        log_warning(f"Could not get video duration: {e}")
        return 0


def encode_from_list(frame_files, session_id, target_duration=20):
    """
    Encode video from a specific list of frame files

    Args:
        frame_files: List of full paths to frame images
        session_id: Session identifier
        target_duration: Target duration in seconds (for temp dir naming only)

    Returns:
        dict: Result with video_file and duration
    """
    if not frame_files:
        raise Exception("No frame files provided")

    log_info(f"Encoding from {len(frame_files)} frame files")

    # Create temp directory for frames
    import tempfile
    temp_dir = tempfile.mkdtemp()
    log_debug(f"Created temp directory: {temp_dir}")

    # Copy/symlink frames to temp directory
    for i, src_file in enumerate(frame_files):
        ext = os.path.splitext(src_file)[1]
        dest_file = os.path.join(temp_dir, f"frame_{i:06d}{ext}")
        os.symlink(os.path.abspath(src_file), dest_file)

    try:
        return encode_from_dir(temp_dir, session_id)
    finally:
        import shutil
        shutil.rmtree(temp_dir)
        log_debug("Cleaned up temp directory")


if __name__ == '__main__':
    # Test encoding
    base_path = get_base_path()
    test_dir = os.environ.get('TEST_SCREENSHOT_DIR', os.path.join(base_path, 'screenshots/session_test'))

    if os.path.exists(test_dir):
        try:
            log_info("Running encoding test...")
            result = encode_from_dir(test_dir, 'test_session')
            print(f"✓ Test encoding successful: {result}")
        except Exception as e:
            print(f"✗ Test encoding failed: {e}")
            log_error(f"Encoding test failed: {e}")
    else:
        print(f"Test directory not found: {test_dir}")
        log_warning(f"Test directory not found: {test_dir}")

