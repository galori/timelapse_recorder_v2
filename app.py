#!/usr/bin/env python3
"""
Timelapse Recorder v2 - Flask API with integrated Gallery
Event-driven timelapse recording triggered by Home Assistant
"""

from flask import Flask, jsonify, request, render_template_string, send_file, Response
import os
import time
import threading
from datetime import datetime
import glob
import subprocess
import sys

# Import logging
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
try:
    from log_manager import log_info, log_warning, log_error, log_debug, get_log_file_path, get_recent_logs
except ImportError:
    # Fallback when running without log_manager
    def log_info(msg): print(f"[{datetime.now()}] [INFO] {msg}", flush=True)
    def log_warning(msg): print(f"[{datetime.now()}] [WARNING] {msg}", flush=True)
    def log_error(msg): print(f"[{datetime.now()}] [ERROR] {msg}", flush=True)
    def log_debug(msg): print(f"[{datetime.now()}] [DEBUG] {msg}", flush=True)
    def get_log_file_path(): return "logs/timelapse_recorder.log"
    def get_recent_logs(n=50): return []

# Custom modules
import capture
import encode_video

app = Flask(__name__)


def get_base_path():
    """Get the base path for directories - works in Docker and on host"""
    if os.path.exists('/app') and os.path.isdir('/app'):
        return '/app'
    return BASE_DIR


# Configuration - now uses get_base_path() for portability
BASE_SCREENSHOT_DIR = os.path.join(get_base_path(), 'screenshots')
BASE_VIDEO_DIR = os.path.join(get_base_path(), 'videos')
BASE_POSTER_DIR = os.path.join(get_base_path(), 'posters')


# In-memory state management
STATE = {
    'is_recording': False,
    'session_start': None,
    'session_id': None,
    'frame_count': 0,
    'screenshot_dir': None,
    'lock': threading.Lock()
}


# =============================================================================
# HTML Templates
# =============================================================================

GALLERY_TEMPLATE = """
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Bambu A1 Timelapse Gallery</title>
    <style>
        * { margin: 0; padding: 0; box-sizing: border-box; }
        body {
            font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
            background: #1a1a1a;
            color: #e0e0e0;
            padding: 20px;
        }
        .header {
            display: flex;
            justify-content: space-between;
            align-items: center;
            margin-bottom: 30px;
            padding-bottom: 20px;
            border-bottom: 2px solid #333;
        }
        h1 { color: #4CAF50; }
        .status {
            font-size: 14px;
            padding: 8px 16px;
            border-radius: 4px;
            background: #333;
        }
        .status.recording { background: #d32f2f; color: white; }
        .status.idle { background: #2e7d32; color: white; }
        .nav-buttons {
            display: flex;
            gap: 10px;
            margin-bottom: 20px;
        }
        .btn {
            padding: 10px 20px;
            border: none;
            border-radius: 4px;
            cursor: pointer;
            font-weight: bold;
            transition: opacity 0.2s;
        }
        .btn:hover { opacity: 0.8; }
        .btn-primary { background: #4CAF50; color: white; }
        .btn-danger { background: #f44336; color: white; }
        .btn-info { background: #2196F3; color: white; }
        .btn:disabled { opacity: 0.5; cursor: not-allowed; }
        .live-view {
            margin: 20px 0;
            padding: 15px;
            background: #252525;
            border-radius: 8px;
        }
        .live-view h3 { margin-bottom: 10px; color: #ff9800; }
        .live-view img {
            width: 100%;
            max-width: 800px;
            border: 2px solid #ff9800;
            border-radius: 4px;
        }
        .gallery-grid {
            display: grid;
            grid-template-columns: repeat(auto-fill, minmax(300px, 1fr));
            gap: 20px;
            margin-top: 20px;
        }
        .video-card {
            background: #252525;
            border-radius: 8px;
            overflow: hidden;
            transition: transform 0.2s;
        }
        .video-card:hover { transform: translateY(-4px); }
        .video-card video {
            width: 100%;
            height: 200px;
            object-fit: cover;
            background: #000;
        }
        .video-card .info {
            padding: 12px;
        }
        .video-card .filename {
            font-size: 12px;
            color: #aaa;
            margin-bottom: 8px;
            word-break: break-all;
        }
        .video-card .actions {
            display: flex;
            gap: 8px;
            margin-top: 8px;
        }
        .video-card .actions a, .video-card .actions button {
            flex: 1;
            padding: 6px;
            font-size: 12px;
            text-align: center;
            text-decoration: none;
            border-radius: 3px;
            border: none;
            cursor: pointer;
        }
        .video-card .actions .play { background: #4CAF50; color: white; }
        .video-card .actions .delete { background: #f44336; color: white; }
        .empty-state {
            text-align: center;
            padding: 60px 20px;
            color: #666;
        }
        .recording-indicator {
            position: fixed;
            top: 20px;
            right: 20px;
            background: #d32f2f;
            color: white;
            padding: 12px 20px;
            border-radius: 24px;
            font-weight: bold;
            animation: pulse 1.5s infinite;
            display: none;
        }
        .recording-indicator.active { display: block; }
        @keyframes pulse {
            0%, 100% { opacity: 1; }
            50% { opacity: 0.6; }
        }
        .session-info {
            background: #333;
            padding: 10px;
            border-radius: 4px;
            margin-bottom: 10px;
            font-size: 14px;
        }
        .toast {
            position: fixed;
            bottom: 20px;
            left: 50%;
            transform: translateX(-50%);
            background: #333;
            color: white;
            padding: 12px 24px;
            border-radius: 4px;
            display: none;
            z-index: 1000;
        }
        .toast.show { display: block; animation: slideUp 0.3s; }
        .toast.error { background: #d32f2f; }
        .toast.success { background: #2e7d32; }
        @keyframes slideUp {
            from { transform: translateX(-50%) translateY(20px); opacity: 0; }
            to { transform: translateX(-50%) translateY(0); opacity: 1; }
        }
    </style>
</head>
<body>
    <div class="header">
        <h1>🖨️ Bambu A1 Timelapse Gallery</h1>
        <div class="status {{ status }}">{{ status.upper() }}</div>
    </div>

    <div class="recording-indicator {{ status }}" id="recordingIndicator">
        🔴 RECORDING
    </div>

    <div class="nav-buttons">
        <button class="btn btn-primary" onclick="startRecording()" id="startBtn">Start Recording</button>
        <button class="btn btn-danger" onclick="stopRecording()" id="stopBtn" disabled>Stop & Encode</button>
        <button class="btn btn-info" onclick="takeScreenshot()" id="shotBtn" disabled>Take Screenshot</button>
        <button class="btn btn-info" onclick="location.reload()">Refresh</button>
    </div>

    {% if status == 'recording' %}
    <div class="session-info">
        <strong>Session:</strong> {{ session_id }}<br>
        <strong>Frames Captured:</strong> {{ frames }}<br>
        <strong>Elapsed:</strong> {{ elapsed }}s
    </div>
    {% endif %}

    <div class="live-view">
        <h3>📹 Live Stream</h3>
        <img src="/gallery/live" onerror="this.style.display='none'">
    </div>

    <div class="gallery-grid">
        {% if videos %}
            {% for video in videos %}
            <div class="video-card">
                <video controls poster="/gallery/thumbnail/{{ video.name }}">
                    <source src="/gallery/video/{{ video.name }}" type="video/mp4">
                    Your browser does not support the video tag.
                </video>
                <div class="info">
                    <div class="filename">{{ video.name }}</div>
                    <div style="font-size: 12px; color: #888;">{{ video.size }} • {{ video.duration }}s</div>
                    <div class="actions">
                        <a href="/gallery/video/{{ video.name }}" download class="play">Download</a>
                        <form action="/gallery/delete/{{ video.name }}" method="POST" style="flex: 1; display: inline;">
                            <button type="submit" class="delete" onclick="return confirm('Delete {{ video.name }}?')">Delete</button>
                        </form>
                    </div>
                </div>
            </div>
            {% endfor %}
        {% else %}
            <div class="empty-state">
                <h2>No videos yet</h2>
                <p>Start a recording session to create timelapse videos</p>
            </div>
        {% endif %}
    </div>

    <div class="toast" id="toast"></div>

    <script>
        async function startRecording() {
            const response = await fetch('/timelapse_start', { method: 'POST' });
            const result = await response.json();
            showToast(result.status === 'success' ? result.message : result.message, result.status);
            if (result.status === 'success') {
                updateButtons(true);
                document.getElementById('recordingIndicator').classList.add('active');
                location.reload();
            }
        }

        async function stopRecording() {
            if (!confirm('Stop recording and encode video?')) return;
            const response = await fetch('/timelapse_stop', { method: 'POST' });
            const result = await response.json();
            showToast(result.status === 'success' ? result.message : result.message, result.status);
            updateButtons(false);
            document.getElementById('recordingIndicator').classList.remove('active');
            setTimeout(() => location.reload(), 1500);
        }

        async function takeScreenshot() {
            const response = await fetch('/take_screenshot', { method: 'POST' });
            const result = await response.json();
            showToast(result.status === 'success' ? `Frame ${result.frame_number} captured` : result.message, result.status);
        }

        function updateButtons(isRecording) {
            document.getElementById('startBtn').disabled = isRecording;
            document.getElementById('stopBtn').disabled = !isRecording;
            document.getElementById('shotBtn').disabled = !isRecording;
        }

        function showToast(message, status) {
            const toast = document.getElementById('toast');
            toast.textContent = message;
            toast.className = `toast show ${status === 'success' ? 'success' : 'error'}`;
            setTimeout(() => {
                toast.className = 'toast';
            }, 3000);
        }

        // Auto-refresh status every 10 seconds
        setInterval(async () => {
            try {
                const response = await fetch('/');
                const status = await response.json();
                if (status.status === 'recording') {
                    document.getElementById('recordingIndicator').classList.add('active');
                    updateButtons(true);
                } else {
                    document.getElementById('recordingIndicator').classList.remove('active');
                    updateButtons(false);
                }
            } catch (e) {
                console.error('Status check failed:', e);
            }
        }, 10000);

        // Set initial button states
        document.addEventListener('DOMContentLoaded', () => {
            const isRecording = {{ 'true' if status == 'recording' else 'false' }};
            updateButtons(isRecording);
        });
    </script>
</body>
</html>
"""


LIVE_STREAM_TEMPLATE = """
<!DOCTYPE html>
<html>
<head>
    <title>Live Stream</title>
    <style>
        body { margin: 0; background: #000; display: flex; justify-content: center; align-items: center; height: 100vh; }
        img { max-width: 100%; max-height: 100%; }
    </style>
</head>
<body>
    <img src="/gallery/live" id="liveImage">
    <script>
        const img = document.getElementById('liveImage');
        setInterval(() => {
            img.src = '/gallery/live?' + new Date().getTime();
        }, 100);
    </script>
</body>
</html>
"""


# =============================================================================
# Helper Functions
# =============================================================================

def create_session():
    """Create a new timelapse session with timestamped folder"""
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    session_id = f"session_{timestamp}"
    screenshot_dir = os.path.join(BASE_SCREENSHOT_DIR, session_id)

    os.makedirs(screenshot_dir, exist_ok=True)
    os.makedirs(BASE_VIDEO_DIR, exist_ok=True)
    os.makedirs(BASE_POSTER_DIR, exist_ok=True)

    log_info(f"Created session: {session_id} at {screenshot_dir}")
    return session_id, screenshot_dir


def get_all_videos():
    """Get list of all video files with metadata"""
    videos = []
    video_files = sorted(glob.glob(os.path.join(BASE_VIDEO_DIR, "*.mp4")), reverse=True)

    for video_path in video_files:
        filename = os.path.basename(video_path)
        try:
            size_bytes = os.path.getsize(video_path)
            size_mb = round(size_bytes / (1024 * 1024), 2)
            duration = get_video_duration(video_path)

            videos.append({
                'name': filename,
                'path': video_path,
                'size': f"{size_mb} MB",
                'duration': duration
            })
        except Exception as e:
            log_warning(f"Could not get metadata for {filename}: {e}")

    return videos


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
        return round(float(result.stdout.strip()), 1)
    except Exception as e:
        log_warning(f"Could not get video duration for {video_path}: {e}")
        return 0


def generate_thumbnail(video_path):
    """Generate thumbnail from video using ffmpeg"""
    poster_path = os.path.join(BASE_POSTER_DIR, os.path.basename(video_path).replace('.mp4', '.jpg'))

    # If thumbnail already exists, return it
    if os.path.exists(poster_path):
        return poster_path

    log_info(f"Generating thumbnail for {os.path.basename(video_path)}")

    # Generate thumbnail from 2 seconds into the video
    cmd = [
        'ffmpeg', '-y',
        '-ss', '2',
        '-i', video_path,
        '-vframes', '1',
        '-vf', 'scale=300:-2',
        poster_path
    ]

    try:
        result = subprocess.run(cmd, capture_output=True, timeout=10)
        if result.returncode == 0:
            log_debug(f"Thumbnail generated: {poster_path}")
            return poster_path
        else:
            log_warning(f"Thumbnail generation failed: {result.stderr}")
            return None
    except Exception as e:
        log_warning(f"Thumbnail generation error: {e}")
        return None


def check_recording_status():
    """Check if server is currently recording (for status endpoint)"""
    with STATE['lock']:
        if STATE['is_recording']:
            elapsed = round(time.time() - STATE['session_start'], 1)
            return {
                'status': 'recording',
                'session_id': STATE['session_id'],
                'frame_count': STATE['frame_count'],
                'elapsed': elapsed
            }
        else:
            return {'status': 'idle'}


# =============================================================================
# Recorder Routes
# =============================================================================

@app.route('/')
def index():
    """Main status endpoint"""
    status = check_recording_status()
    return jsonify(status)


@app.route('/timelapse_start', methods=['POST', 'GET'])
def timelapse_start():
    """Start a new timelapse session"""
    log_info("Received timelapse_start request")

    with STATE['lock']:
        if STATE['is_recording']:
            log_warning(f"Attempted to start but already recording in session {STATE['session_id']}")
            return jsonify({
                'status': 'error',
                'message': f'Already recording in session {STATE["session_id"]}'
            }), 400

        # Create new session
        session_id, screenshot_dir = create_session()

        STATE['is_recording'] = True
        STATE['session_start'] = time.time()
        STATE['session_id'] = session_id
        STATE['frame_count'] = 0
        STATE['screenshot_dir'] = screenshot_dir

        log_info(f"Timelapse session started: {session_id}")
        return jsonify({
            'status': 'success',
            'message': 'Timelapse session started',
            'session_id': session_id,
            'screenshot_dir': screenshot_dir
        })


@app.route('/timelapse_stop', methods=['POST', 'GET'])
def timelapse_stop():
    """Stop current session and encode video"""
    log_info("Received timelapse_stop request")

    with STATE['lock']:
        if not STATE['is_recording']:
            log_warning("Attempted to stop but no active recording session")
            return jsonify({
                'status': 'error',
                'message': 'No active recording session'
            }), 400

        # Capture state before clearing
        session_id = STATE['session_id']
        screenshot_dir = STATE['screenshot_dir']
        frame_count = STATE['frame_count']

        # Clear state immediately
        STATE['is_recording'] = False
        STATE['session_id'] = None
        STATE['screenshot_dir'] = None

    # Encode video outside the lock
    try:
        if frame_count == 0:
            log_warning(f"Session {session_id} ended but no frames captured")
            return jsonify({
                'status': 'warning',
                'message': 'No frames captured, no video generated',
                'session_id': session_id
            })

        log_info(f"Encoding video for session {session_id} ({frame_count} frames)")
        result = encode_video.encode_from_dir(screenshot_dir, session_id)

        log_info(f"Video encoding complete: {result['video_file']}")
        return jsonify({
            'status': 'success',
            'message': 'Timelapse session stopped and video generated',
            'session_id': session_id,
            'frames_processed': frame_count,
            'video_file': result['video_file'],
            'duration': result['duration']
        })

    except Exception as e:
        log_error(f"Video encoding failed for session {session_id}: {e}")
        return jsonify({
            'status': 'error',
            'message': f'Failed to encode video: {str(e)}',
            'session_id': session_id
        }), 500


@app.route('/take_screenshot', methods=['POST'])
def take_screenshot():
    """Capture a single frame to current session"""
    log_debug("Received take_screenshot request")

    with STATE['lock']:
        if not STATE['is_recording']:
            log_warning("Attempted to capture screenshot but no active session")
            return jsonify({
                'status': 'error',
                'message': 'No active recording session. Call /timelapse_start first.'
            }), 400

        screenshot_dir = STATE['screenshot_dir']
        frame_count = STATE['frame_count']

    # Capture frame outside lock to avoid blocking
    try:
        filename = capture.capture_single_frame(screenshot_dir, frame_count)

        with STATE['lock']:
            STATE['frame_count'] += 1
            current_count = STATE['frame_count']

        log_debug(f"Captured frame {current_count} for session {STATE.get('session_id', 'unknown')}")
        return jsonify({
            'status': 'success',
            'message': 'Screenshot captured',
            'frame_number': current_count,
            'filename': os.path.basename(filename)
        })

    except Exception as e:
        log_error(f"Failed to capture screenshot: {e}")
        return jsonify({
            'status': 'error',
            'message': f'Failed to capture screenshot: {str(e)}'
        }), 500


# =============================================================================
# Gallery Routes
# =============================================================================

@app.route('/gallery')
def gallery():
    """Gallery HTML UI"""
    log_debug("Gallery page accessed")
    with STATE['lock']:
        is_recording = STATE['is_recording']
        session_id = STATE['session_id'] if is_recording else None
        frames = STATE['frame_count'] if is_recording else 0
        elapsed = round(time.time() - STATE['session_start'], 1) if is_recording else 0

    status = 'recording' if is_recording else 'idle'
    videos = get_all_videos()

    return render_template_string(
        GALLERY_TEMPLATE,
        status=status,
        session_id=session_id,
        frames=frames,
        elapsed=elapsed,
        videos=videos
    )


@app.route('/gallery/videos')
def gallery_videos():
    """Get list of videos as JSON"""
    log_debug("Gallery videos API accessed")
    return jsonify(get_all_videos())


@app.route('/gallery/video/<filename>')
def gallery_video(filename):
    """Stream video file"""
    log_debug(f"Video request for: {filename}")
    filepath = os.path.join(BASE_VIDEO_DIR, filename)
    if not os.path.exists(filepath):
        log_warning(f"Video not found: {filepath}")
        return "Video not found", 404

    return send_file(filepath, mimetype='video/mp4', as_attachment=False)


@app.route('/gallery/thumbnail/<filename>')
def gallery_thumbnail(filename):
    """Get or create thumbnail"""
    log_debug(f"Thumbnail request for: {filename}")
    video_path = os.path.join(BASE_VIDEO_DIR, filename.replace('.jpg', '.mp4'))
    if not os.path.exists(video_path):
        log_warning(f"Video not found for thumbnail: {video_path}")
        return "Video not found", 404

    poster_path = generate_thumbnail(video_path)

    if poster_path and os.path.exists(poster_path):
        return send_file(poster_path, mimetype='image/jpeg')
    else:
        # Return placeholder
        return "Thumbnail generation in progress...", 202


@app.route('/gallery/delete/<filename>', methods=['POST'])
def gallery_delete(filename):
    """Delete video file"""
    log_info(f"Delete request for video: {filename}")
    filepath = os.path.join(BASE_VIDEO_DIR, filename)
    if not os.path.exists(filepath):
        log_warning(f"Video not found for deletion: {filepath}")
        return jsonify({'status': 'error', 'message': 'Video not found'}), 404

    try:
        os.remove(filepath)

        # Also remove thumbnail if exists
        poster_path = os.path.join(BASE_POSTER_DIR, filename.replace('.mp4', '.jpg'))
        if os.path.exists(poster_path):
            os.remove(poster_path)

        log_info(f"Deleted video: {filename}")
        return jsonify({'status': 'success', 'message': f'Deleted {filename}'})
    except Exception as e:
        log_error(f"Failed to delete {filename}: {e}")
        return jsonify({'status': 'error', 'message': str(e)}), 500


@app.route('/gallery/live')
def gallery_live():
    """Live stream from Raspberry Pi"""
    stream_url = os.environ.get('STREAM_URL', 'http://raspberrypi:8080/?action=stream')

    try:
        import cv2
        cap = cv2.VideoCapture(stream_url)
        ret, frame = cap.read()
        cap.release()

        if ret:
            _, buffer = cv2.imencode('.jpg', frame)
            return Response(buffer.tobytes(), mimetype='image/jpeg')
        else:
            log_debug("Live stream unavailable (no frame)")
            return "Stream unavailable", 503
    except Exception as e:
        log_debug(f"Live stream error: {e}")
        return f"Stream error: {str(e)}", 503


@app.route('/gallery/live_view')
def gallery_live_view():
    """HTML page for viewing live stream"""
    log_debug("Live view page accessed")
    return render_template_string(LIVE_STREAM_TEMPLATE)


@app.route('/gallery/logs')
def gallery_logs():
    """View recent log entries"""
    log_debug("Log view accessed")
    logs = get_recent_logs(100)
    log_content = ''.join(logs) if logs else "No logs available or log file not found."
    log_path = get_log_file_path()
    return f"<h1>Recent Logs</h1><p>Log file: {log_path}</p><pre>{log_content}</pre>"


@app.route('/health')
def health():
    """Health check endpoint"""
    return jsonify({
        'status': 'healthy',
        'service': 'bambu-timelapse-recorder-v2',
        'port': 8090
    })


@app.route('/status')
def status():
    """Detailed status with log location"""
    return jsonify({
        **check_recording_status(),
        'log_file': get_log_file_path(),
        'video_dir': BASE_VIDEO_DIR,
        'screenshot_dir': BASE_SCREENSHOT_DIR,
        'poster_dir': BASE_POSTER_DIR
    })


if __name__ == '__main__':
    # Ensure directories exist
    os.makedirs(BASE_SCREENSHOT_DIR, exist_ok=True)
    os.makedirs(BASE_VIDEO_DIR, exist_ok=True)
    os.makedirs(BASE_POSTER_DIR, exist_ok=True)

    # Get base path for display
    base_path = get_base_path()

    log_info("=" * 60)
    log_info("Timelapse Recorder v2 Starting")
    log_info("=" * 60)
    log_info(f"Working directory: {base_path}")
    log_info(f"Gallery available at: http://localhost:8090/gallery")
    log_info(f"API endpoints at: http://localhost:8090/")
    log_info(f"Log file: {get_log_file_path()}")
    log_info(f"Screenshots: {BASE_SCREENSHOT_DIR}")
    log_info(f"Videos: {BASE_VIDEO_DIR}")
    log_info("=" * 60)

    print("\n" + "=" * 60)
    print("Timelapse Recorder v2 Starting...")
    print("=" * 60)
    print(f"Gallery:  http://localhost:8090/gallery")
    print(f"API:      http://localhost:8090/")
    print(f"Logs:     {get_log_file_path()}")
    print(f"Storage:  {base_path}/")
    print("=" * 60 + "\n")

    app.run(host='0.0.0.0', port=8090, threaded=True)

