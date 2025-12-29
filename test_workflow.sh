#!/bin/bash
# Manual testing script for Timelapse Recorder v2

set -e

echo "=========================================="
echo "Timelapse Recorder v2 - Test Workflow"
echo "=========================================="
echo

# Configuration
SERVER_URL="http://localhost:8090"
FRAME_COUNT=5
WAIT_TIME=1

# Colors for output
GREEN='\033[0;32m'
RED='\033[0;31m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

print_success() {
    echo -e "${GREEN}✓ $1${NC}"
}

print_error() {
    echo -e "${RED}✗ $1${NC}"
}

print_info() {
    echo -e "${YELLOW}➜ $1${NC}"
}

# Check if server is running
echo "1. Checking if server is running..."
if ! curl -s "$SERVER_URL/health" > /dev/null 2>&1; then
    print_error "Server not running at $SERVER_URL"
    echo
    echo "Start the server with:"
    echo "  cd /home/gall/workspace/timelapse_recorder_v2"
    echo "  docker-compose up -d"
    echo
    exit 1
fi
print_success "Server is running"
echo

# Health check
echo "2. Health check..."
HEALTH=$(curl -s "$SERVER_URL/health")
echo "   Response: $HEALTH"
print_success "Health check passed"
echo

# Check initial status
echo "3. Checking initial status..."
STATUS=$(curl -s "$SERVER_URL/")
echo "   Status: $STATUS"
if echo "$STATUS" | grep -q '"status":"idle"'; then
    print_success "Server is idle, ready to test"
else
    print_info "Server is already recording, will test with existing session"
fi
echo

# Start timelapse session
echo "4. Starting timelapse session..."
START_RESPONSE=$(curl -s -X POST "$SERVER_URL/timelapse_start")
echo "   Response: $START_RESPONSE"

if echo "$START_RESPONSE" | grep -q '"status":"success"'; then
    SESSION_ID=$(echo "$START_RESPONSE" | grep -o '"session_id":"[^"]*"' | cut -d'"' -f4)
    print_success "Session started: $SESSION_ID"
else
    print_error "Failed to start session"
    echo "   This may be because a session is already active."
    echo "   You can stop it with: curl -X POST $SERVER_URL/timelapse_stop"
fi
echo

# Capture frames
echo "5. Capturing $FRAME_COUNT frames..."
for i in $(seq 1 $FRAME_COUNT); do
    RESPONSE=$(curl -s -X POST "$SERVER_URL/take_screenshot")
    if echo "$RESPONSE" | grep -q '"status":"success"'; then
        FRAME_NUM=$(echo "$RESPONSE" | grep -o '"frame_number":[0-9]*' | cut -d':' -f2)
        print_success "Captured frame $FRAME_NUM"
    else
        print_error "Failed to capture frame $i"
        echo "   Response: $RESPONSE"
    fi
    sleep $WAIT_TIME
done
echo

# Check recording status
echo "6. Checking recording status..."
STATUS=$(curl -s "$SERVER_URL/")
echo "   Status: $STATUS"
if echo "$STATUS" | grep -q '"status":"recording"'; then
    FRAMES=$(echo "$STATUS" | grep -o '"frame_count":[0-9]*' | cut -d':' -f2)
    print_success "Recording active with $FRAMES frames"
else
    print_error "Not recording or status check failed"
fi
echo

# Stop and encode
echo "7. Stopping session and encoding video..."
STOP_RESPONSE=$(curl -s -X POST "$SERVER_URL/timelapse_stop")
echo "   Response: $STOP_RESPONSE"

if echo "$STOP_RESPONSE" | grep -q '"status":"success"'; then
    VIDEO_FILE=$(echo "$STOP_RESPONSE" | grep -o '"video_file":"[^"]*"' | cut -d'"' -f4)
    DURATION=$(echo "$STOP_RESPONSE" | grep -o '"duration":[0-9.]*' | cut -d':' -f2)
    print_success "Video created: $VIDEO_FILE (${DURATION}s)"
else
    WARNING=$(echo "$STOP_RESPONSE" | grep -o '"message":"[^"]*"' | cut -d'"' -f4)
    if [[ "$WARNING" == *"No frames captured"* ]]; then
        print_info "No frames to encode (this is OK if capture failed)"
    else
        print_error "Encoding failed: $WARNING"
    fi
fi
echo

# Check gallery
echo "8. Checking gallery..."
GALLERY_VIDEOS=$(curl -s "$SERVER_URL/gallery/videos")
VIDEO_COUNT=$(echo "$GALLERY_VIDEOS" | grep -o '"name"' | wc -l)
if [ $VIDEO_COUNT -gt 0 ]; then
    print_success "Gallery has $VIDEO_COUNT video(s)"
    echo "   Videos: $GALLERY_VIDEOS"
else
    print_info "No videos in gallery yet"
fi
echo

# Check directories
echo "9. Checking storage directories..."
if [ -d "./videos" ]; then
    VIDEO_FILES=$(ls -1 ./videos/*.mp4 2>/dev/null | wc -l)
    print_success "Videos directory: $VIDEO_FILES MP4 files"
fi
if [ -d "./screenshots" ]; then
    SCREENSHOT_FOLDERS=$(ls -1 ./screenshots/ 2>/dev/null | wc -l)
    print_success "Screenshots directory: $SCREENSHOT_FOLDERS session folders"
fi
if [ -d "./posters" ]; then
    POSTER_FILES=$(ls -1 ./posters/*.jpg 2>/dev/null | wc -l)
    print_success "Posters directory: $POSTER_FILES thumbnails"
fi
echo

echo "=========================================="
echo "Test Complete!"
echo "=========================================="
echo
echo "Next steps:"
echo "  1. Open gallery: $SERVER_URL/gallery"
echo "  2. View videos in ./videos/"
echo "  3. Configure Home Assistant with new endpoints"
echo "  4. Update HA to use port 8090 instead of 8080"
echo
echo "To view logs:"
echo "  docker logs -f bambu-timelapse-recorder-v2"
