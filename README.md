# Timelapse Recorder v2

Event-driven timelapse recorder for 3D printing, triggered by Home Assistant instead of continuous OpenCV marker detection.

## What's Different from v1?

| Feature | v1 (Marker Detection) | v2 (Event-Driven) |
|---------|----------------------|-------------------|
| **Trigger** | Continuous OpenCV detection | HTTP events from HA |
| **CPU Usage** | Constant while recording | Zero when idle |
| **Port** | 8080 | 8090 |
| **Configuration** | marker_config.json | Environment variables |
| **Gallery** | Separate container | Built-in single container |
| **Video Duration** | Target seconds (stretched) | Fixed FPS (all frames used) |
| **Logging** | No file logging | Timestamped text logs |
| **Portability** | Docker only | Works both in Docker and on host |

## Key Features

### Logging
- All actions are logged to `logs/timelapse_recorder.log`
- Timestamped entries with levels: INFO, WARNING, ERROR, DEBUG
- View logs in gallery at `/gallery/logs`
- Log file accessible both inside and outside Docker

### Docker/Host Portability
- Scripts work identically inside Docker or on host
- Automatic path detection for different environments
- Same volumes mounted for easy file access
- Run directly with Python or via Docker

### Built-in Gallery
- Single container with integrated gallery
- View all videos and thumbnails
- Play videos in browser
- Download and delete videos
- Live stream view

## Architecture

```
Home Assistant → HTTP POST → Flask API (8090)
                                   ├──→ Gallery UI (/gallery)
                                   ├──→ Capture on demand
                                   └──→ Encode via ffmpeg
```

## Quick Start

### Using Docker (Recommended)

```bash
cd /home/gall/workspace/timelapse_recorder_v2
docker-compose up -d --build
```

### Running Directly on Host

```bash
# Install dependencies
sudo apt-get install ffmpeg python3-opencv
pip3 install -r requirements.txt

# Run the server
python3 app.py
```

### Verify

```bash
curl http://localhost:8090/health
# Should return: {"status":"healthy","service":"bambu-timelapse-recorder-v2","port":8090}
```

### Access Gallery

Open browser to: `http://localhost:8090/gallery`

View logs at: `http://localhost:8090/gallery/logs`

## Home Assistant Integration

### configuration.yaml

```yaml
rest_command:
  timelapse_start:
    url: "http://localhost:8090/timelapse_start"
    method: POST

  timelapse_screenshot:
    url: "http://localhost:8090/take_screenshot"
    method: POST

  timelapse_stop:
    url: "http://localhost:8090/timelapse_stop"
    method: POST
```

### Automations

```yaml
automation:
  # Start timelapse when print begins
  - alias: "Bambu A1 Print Start"
    trigger:
      - platform: state
        entity_id: sensor.bambu_a1_current_layer
        from: "0"
    action:
      - service: rest_command.timelapse_start

  # Capture frame on each layer change
  - alias: "Bambu A1 Layer Change"
    trigger:
      - platform: state
        entity_id: sensor.bambu_a1_current_layer
    condition:
      - condition: numeric_state
        entity_id: sensor.bambu_a1_current_layer
        above: 0
    action:
      - service: rest_command.timelapse_screenshot

  # Stop timelapse when print ends
  - alias: "Bambu A1 Print End"
    trigger:
      - platform: state
        entity_id: sensor.bambu_a1_current_layer
        to: "0"
    condition:
      - condition: template
        value_template: "{{ trigger.from_state.state | int > 0 }}"
    action:
      - service: rest_command.timelapse_stop
```

## API Reference

### Recorder Endpoints

#### `POST /timelapse_start`
Start a new timelapse session.

**Response:**
```json
{
  "status": "success",
  "message": "Timelapse session started",
  "session_id": "session_20251228_143022",
  "screenshot_dir": "/app/screenshots/session_20251228_143022"
}
```

#### `POST /take_screenshot`
Capture a single frame to the current session.

**Response:**
```json
{
  "status": "success",
  "message": "Screenshot captured",
  "frame_number": 5,
  "filename": "frame_20251228_143025_123456_0005.jpg"
}
```

#### `POST /timelapse_stop`
Stop the current session and encode video.

**Response:**
```json
{
  "status": "success",
  "message": "Timelapse session stopped and video generated",
  "session_id": "session_20251228_143022",
  "frames_processed": 142,
  "video_file": "timelapse_20251228_143022.mp4",
  "duration": 14.2
}
```

#### `GET /` or `GET /status`
Check recording status.

**Response:**
```json
// When recording
{
  "status": "recording",
  "session_id": "session_20251228_143022",
  "frame_count": 42,
  "elapsed": 125.3,
  "log_file": "/app/logs/timelapse_recorder.log",
  "video_dir": "/app/videos",
  "screenshot_dir": "/app/screenshots",
  "poster_dir": "/app/posters"
}

// When idle
{
  "status": "idle"
}
```

### Gallery Endpoints

- `GET /gallery` - HTML gallery UI
- `GET /gallery/videos` - JSON list of all videos
- `GET /gallery/video/<filename>` - Download/stream video
- `GET /gallery/thumbnail/<filename>` - Get or generate thumbnail
- `POST /gallery/delete/<filename>` - Delete video
- `GET /gallery/live` - Live stream image (refreshes)
- `GET /gallery/live_view` - HTML live stream viewer
- `GET /gallery/logs` - View recent log entries

## Environment Variables

| Variable | Default | Description |
|----------|---------|-------------|
| `STREAM_URL` | `http://raspberrypi:8080/?action=stream` | Raspberry Pi camera stream |
| `FPS` | `10` | Output video frames per second |
| `CLEANUP_SCREENSHOTS` | `false` | Delete screenshots after encoding |

### Example: Custom FPS and Cleanup

```yaml
environment:
  - FPS=15              # 15 fps output
  - CLEANUP_SCREENSHOTS=true  # Save disk space
```

## File Structure

```
/home/gall/workspace/timelapse_recorder_v2/
├── app.py                      # Flask API + Gallery
├── capture.py                  # Frame capture utility
├── encode_video.py             # Video encoding
├── log_manager.py              # Centralized logging
├── Dockerfile                  # Container definition
├── docker-compose.yml          # Orchestration
├── requirements.txt            # Python dependencies
├── README.md                   # This file
├── test_workflow.sh            # Manual testing script
├── .gitignore                  # Ignore data directories
├── logs/                       # Log files (persistent)
│   └── timelapse_recorder.log
├── screenshots/                # Session folders
│   ├── session_20251228_143022/
│   └── session_20251228_150000/
├── videos/                     # Output videos
│   ├── timelapse_20251228_143022.mp4
│   └── timelapse_20251228_150000.mp4
└── posters/                    # Thumbnails
    ├── timelapse_20251228_143022.jpg
    └── timelapse_20251228_150000.jpg
```

## Workflow Example

### Manual Testing (without Home Assistant)

```bash
# 1. Start session
curl -X POST http://localhost:8090/timelapse_start
# {"status":"success","session_id":"session_20251228_143022",...}

# 2. Capture frames (simulate layer changes)
for i in {1..10}; do
  curl -X POST http://localhost:8090/take_screenshot
  sleep 0.5
done

# 3. Check status
curl http://localhost:8090/status
# {"status":"recording","session_id":"session_20251228_143022","frame_count":10,...}

# 4. Stop and encode
curl -X POST http://localhost:8090/timelapse_stop
# {"status":"success","video_file":"timelapse_20251228_143022.mp4","duration":1.0,...}
```

### Home Assistant Flow

1. **Print starts** → HA triggers `/timelapse_start`
2. **Layer changes** → HA triggers `/take_screenshot` (every layer)
3. **Print ends** → HA triggers `/timelapse_stop`
4. **View results** → Open gallery at `http://localhost:8090/gallery`
5. **View logs** → `http://localhost:8090/gallery/logs`

## Debugging

### Check Logs

```bash
# Docker
docker logs -f bambu-timelapse-recorder-v2

# View log file
tail -f logs/timelapse_recorder.log

# Gallery logs page
curl http://localhost:8090/gallery/logs
```

### Test Capture Manually

```bash
# In Docker
docker exec -it bambu-timelapse-recorder-v2 python3 capture.py

# On host
python3 capture.py
```

### Test Encoding Manually

```bash
# Requires some screenshots in ./screenshots/session_test/
TEST_SCREENSHOT_DIR=./screenshots/session_test python3 encode_video.py
```

### Stream Not Working

```bash
# Test stream from host
curl http://raspberrypi:8080/?action=stream --head

# Test from inside Docker
docker exec -it bambu-timelapse-recorder-v2 curl http://raspberrypi:8080/?action=stream --head
```

### Performance Monitoring

```bash
# Check disk usage
du -sh logs/ screenshots/ videos/ posters/

# Count frames in current session
ls screenshots/session_*/frame_*.jpg | wc -l

# Check video files
ls -lh videos/
```

## Troubleshooting

| Issue | Solution |
|-------|----------|
| Port 8090 already in use | Check for v1 or change port in docker-compose.yml |
| Stream unavailable | Verify Raspberry Pi is accessible on network |
| Permission errors | Ensure directories are writable: `chmod -R 755 ./logs ./videos ./screenshots ./posters` |
| Container won't start | Check logs: `docker logs bambu-timelapse-recorder-v2` |
| No videos created | Check frames were captured and ffmpeg is installed |
| Log file not found | Ensure logs directory exists and is writable |

## Migration from v1

### Stop v1

```bash
cd /home/gall/workspace/timelapse_recorder
docker-compose down
```

### Start v2

```bash
cd /home/gall/workspace/timelapse_recorder_v2
docker-compose up -d --build
```

### Update Home Assistant

Change port from `8080` to `8090` in `rest_command` URLs.

### Archive v1

```bash
# After confirming v2 works
cd /home/gall/workspace
mv timelapse_recorder timelapse_recorder_v1_archived
```

## Performance Notes

- **Capture overhead**: ~100ms per screenshot
- **Encoding**: ~1-2 seconds per 100 frames at 10 FPS
- **Storage**:
  - Screenshots: ~500KB each
  - Videos: ~5-10MB per 100 frames
  - Thumbnails: ~50KB each
- **Memory**: Minimal - only processes one frame at a time
- **CPU**: Zero when idle, only active during capture/encoding

## License

MIT

