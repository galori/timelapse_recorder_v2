# Timelapse Recorder v2

Event-driven timelapse recorder for 3D printing. Capture frames on-demand triggered by Home Assistant (or HTTP API) instead of continuous computer vision detection.

## Key Features

### Event-Driven Architecture
- **Zero overhead when idle** - No continuous monitoring
- **On-demand capture** - Only captures when triggered
- **Fast & Efficient** - Uses ~100ms per frame capture

### Built-in Logging
- All actions logged to `logs/timelapse_recorder.log`
- Timestamped entries: `[2025-12-28 15:47:32.123] [INFO] Message`
- Levels: INFO, WARNING, ERROR, DEBUG
- Viewable in gallery at `/gallery/logs`

### Docker/Host Portability
- Works identically inside Docker or on host
- Automatic path detection
- Run with `docker-compose` or directly with `python3`

### Integrated Gallery
- Single container includes gallery UI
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

### Verify Installation

```bash
curl http://localhost:8090/health
# Returns: {"status":"healthy","service":"bambu-timelapse-recorder-v2","port":8090}
```

### Access Gallery

Open browser to: `http://localhost:8090/gallery`

View logs: `http://localhost:8090/gallery/logs`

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
  - alias: "Print Start - Timelapse"
    trigger:
      - platform: state
        entity_id: sensor.bambu_a1_current_layer
        from: "0"
    action:
      - service: rest_command.timelapse_start

  - alias: "Layer Change - Capture Frame"
    trigger:
      - platform: state
        entity_id: sensor.bambu_a1_current_layer
    condition:
      - condition: numeric_state
        entity_id: sensor.bambu_a1_current_layer
        above: 0
    action:
      - service: rest_command.timelapse_screenshot

  - alias: "Print End - Stop Timelapse"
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
- `GET /gallery/live` - Live stream image
- `GET /gallery/live_view` - HTML live stream viewer
- `GET /gallery/logs` - View recent log entries

## Environment Variables

| Variable | Default | Description |
|----------|---------|-------------|
| `STREAM_URL` | `http://raspberrypi:8080/?action=stream` | Raspberry Pi camera stream |
| `FPS` | `10` | Output video frames per second |
| `CLEANUP_SCREENSHOTS` | `false` | Delete screenshots after encoding |

### Example: Custom Settings

```yaml
environment:
  - FPS=15
  - CLEANUP_SCREENSHOTS=true
  - STREAM_URL=http://myprinter.local:8080/?action=stream
```

## File Structure

```
timelapse_recorder_v2/
├── app.py                      # Flask API + Gallery
├── capture.py                  # Frame capture utility
├── encode_video.py             # Video encoding
├── log_manager.py              # Centralized logging
├── Dockerfile                  # Container definition
├── docker-compose.yml          # Orchestration
├── requirements.txt            # Python dependencies
├── .gitignore                  # Ignore data directories
├── logs/                       # Log files
│   └── timelapse_recorder.log
├── screenshots/                # Session folders
├── videos/                     # Output videos
└── posters/                    # Thumbnails
```

## Manual Testing (without Home Assistant)

```bash
# 1. Start session
curl -X POST http://localhost:8090/timelapse_start

# 2. Capture frames
for i in {1..5}; do
  curl -X POST http://localhost:8090/take_screenshot
  sleep 0.5
done

# 3. Check status
curl http://localhost:8090/status

# 4. Stop and encode
curl -X POST http://localhost:8090/timelapse_stop

# 5. View videos
ls -la videos/
```

## Troubleshooting

| Issue | Solution |
|-------|----------|
| Stream unavailable | Verify Raspberry Pi at `curl http://raspberrypi:8080/?action=stream --head` |
| Port 8090 in use | Change port in docker-compose.yml |
| Container won't start | `docker logs -f bambu-timelapse-recorder-v2` |
| No video created | Check frames captured: `ls screenshots/session_*/frame_*.jpg` |
| Permission errors | `chmod -R 755 ./logs ./videos ./screenshots ./posters` |
| View logs | `tail -f logs/timelapse_recorder.log` or `/gallery/logs` |

## Performance

- **Capture**: ~100ms per frame
- **Encoding**: ~1-2s per 100 frames
- **Storage**:
  - Screenshots: ~500KB each
  - Videos: ~5-10MB per 100 frames
- **Memory**: Minimal (one frame at a time)
- **CPU**: Zero when idle

## License

MIT
