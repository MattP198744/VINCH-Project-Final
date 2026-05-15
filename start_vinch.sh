#!/bin/bash

cd /home/vinch/jetson_audio_pipeline

# Make sure display is available for Tkinter UI
export DISPLAY=:1

# Stop PulseAudio so it does not steal GM300 / USB audio devices
systemctl --user stop pulseaudio.socket pulseaudio.service 2>/dev/null

# Activate permanent venv
source /home/vinch/jetson_audio_pipeline/.venv/bin/activate

# Start pipeline in background and save log
python3 VINCH3.py > vinch_pipeline.log 2>&1 &

# Give pipeline a moment to start
sleep 0.1

# Start UI
python3 UI.py

kill $SPINELINE_PID 2>/dev/null
pkill -f VINCH3.py 2>/dev/null

EOF
