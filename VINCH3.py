# ==============================================================
# EGEC 470 Senior Project - Group 9 - VINCH
# Voice Isolation Noise Cancellation Headphones
# ==============================================================

import os
import queue
import threading
import time
import signal
import wave
import numpy as np
import pyaudio
import torch
import scipy.signal as sps
import json
from denoiser import pretrained
from denoiser.dsp import convert_audio
import warnings
latest_clean = None

warnings.filterwarnings("ignore")

#INTERFACE LINK
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
CONTROL_FILE = os.path.join(BASE_DIR, "control_state.json")

mic_enabled = True
head_enabled = True
suppression_enabled = True

left_mic_volume = 1
right_mic_volume = 1
headphone_volume = 1

def load_control_state():
    global mic_enabled, head_enabled, suppression_enabled
    global left_mic_volume, right_mic_volume, headphone_volume
    

    try:
        with open(CONTROL_FILE, "r") as f:
            state = json.load(f)

        mic_enabled = state.get("mic_on", True)
        head_enabled = state.get("head_on", True)
        suppression_enabled = state.get("suppression_on", True)

        left_mic_volume = state.get("left_mic", 1)
        right_mic_volume = state.get("right_mic", 1)
        headphone_volume = state.get("headphone", 1)

    except Exception as e:
        print("Control file read error:", e)

   

# ==============================================================
# Startup Banner
# ==============================================================

print("""
==============================================================
 EGEC 470 Senior Project - Group 9 - VINCH
 Voice Isolation Noise Cancellation Headphones
==============================================================

Initializing environment...
Loading models and audio pipeline...
 - DNS64 Noise Suppressor
 - Smoothing Engine
 - Strong Suppression Mode
 - Double Buffer Engine

Real-Time Processing Started.
--------------------------------------------------------------
""")

# ==============================================================
# Recording Setup
# ==============================================================

SAVE_FOLDER = "audio_logs"
os.makedirs(SAVE_FOLDER, exist_ok=True)

RUN_ID = len(os.listdir(SAVE_FOLDER)) + 1
save_path = os.path.join(SAVE_FOLDER, f"run_{RUN_ID:03d}.wav")

wav_out = wave.open(save_path, "wb")
wav_out.setnchannels(1)
wav_out.setsampwidth(2)
wav_out.setframerate(16000)

# ==============================================================
# Audio Config
# ==============================================================

FS = 16000

#recent changes

CHUNK = 512
CHANNELS = 1
FORMAT = pyaudio.paInt16

audio = pyaudio.PyAudio()

def find_device(name_contains, want_input=False, want_output=False):
    name_contains = name_contains.lower()

    for i in range(audio.get_device_count()):
        d = audio.get_device_info_by_index(i)
        name = d["name"].lower()

        has_input = d["maxInputChannels"] > 0
        has_output = d["maxOutputChannels"] > 0

        if name_contains in name:
            if want_input and has_input:
                print(f"Selected input device {i}: {d['name']}")
                return i

            if want_output and has_output:
                print(f"Selected output device {i}: {d['name']}")
                return i

    raise RuntimeError(f"Could not find device containing: {name_contains}")

INPUT_INDEX = find_device("default", want_input=True)
OUTPUT_INDEX = find_device("default", want_output=True)

# CHANGE 1: slightly bigger queue
q_out = queue.Queue(maxsize=1)

stop_event = threading.Event()

# ==============================================================
# Model Setup
# ==============================================================

device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
print("Using device:", device)

dns = pretrained.dns64().to(device).eval()

vad_model, utils = torch.hub.load(
    "snakers4/silero-vad",
    "silero_vad",
    trust_repo=True,
    force_reload=False
)

(get_speech_timestamps, _, _, _, _) = utils
vad_model.eval()

print("Models ready.\n")

# ==============================================================
# SMOOTHING STATE
# ==============================================================

prev_frame = None


# ==============================================================
# SUPPRESSION TOGGLE
# ==============================================================

suppression_enabled = True

def toggle_listener():
    global suppression_enabled
    print("Press 't' + ENTER to toggle suppression ON/OFF")

    while True:
        try:
            cmd = input().strip().lower()
        except EOFError:
            break

        if cmd == "t":
            suppression_enabled = not suppression_enabled
            state = "ON" if suppression_enabled else "OFF"
            print(f"\nSuppression → {state}\n")

# ==============================================================
# Voice Isolation
# ==============================================================

@torch.no_grad()
def denoise_gpu(wav):
    wav2 = convert_audio(
        wav.unsqueeze(0),
        FS,
        dns.sample_rate,
        dns.chin
    ).to(device)

    out = dns(wav2)
    return 0.01 * out.squeeze(0) + 0.0 * wav2.squeeze(0)


def isolate_voice_gpu(wav):
    global prev_frame

    clean = denoise_gpu(wav)

    if prev_frame is None:
        smoothed = clean
    else:
        alpha = 0.3
        smoothed = alpha * prev_frame + (1 - alpha) * clean

    prev_frame = smoothed

    # Light residual gate to reduce background bleed
    

    return torch.tanh(smoothed * 15.0)

# ==============================================================
# Double Buffer
# ==============================================================

buffer_A = np.zeros(CHUNK, dtype=np.float32)
buffer_B = np.zeros(CHUNK, dtype=np.float32)

active_buf = 0
buf_lock = threading.Lock()
buffer_ready = threading.Event()

# ==============================================================
# Worker Thread
# ==============================================================
frame_toggle = 0

def worker():
    global active_buf

    while not stop_event.is_set():

        # Read UI button states from control_state.json
        load_control_state()

        buffer_ready.wait()
        buffer_ready.clear()

        with buf_lock:
            data = buffer_A.copy() if active_buf == 1 else buffer_B.copy()

        # UI mic mute button
        if not mic_enabled:
            data[:] = 0

        wav = torch.tensor(
            data / 32768.0,
            dtype=torch.float32,
            device=device
        )

        global latest_clean, frame_toggle
        raw = wav.detach().cpu().numpy()

        try:
            if suppression_enabled:
                voice = isolate_voice_gpu(wav)
                v = voice.detach().cpu().numpy()
            else:
                v = wav.detach().cpu().numpy()      
              
        except Exception as e:
            print("ERR:", e)
            out = data.astype(np.int16).tobytes()

        # UI headphone volume
        head_gain = headphone_volume / 100.0
        v = v * head_gain
        v = np.clip(v, -1.0, 1.0)

        mono = (v * 32768.0).astype(np.int16)

        try:
            # mono output
            out = mono.tobytes()

        except Exception as e:
            print("ERR:", e)
            out = data.astype(np.int16).tobytes()

        # UI headphone mute button
        if not head_enabled:
            out = b"\x00" * (CHUNK * 2 * CHANNELS)
        
        # Keep only the newest audio chunk
        try:
            if q_out.full():
                q_out.get_nowait()
        except queue.Empty:
            pass

        try:
            q_out.put_nowait(out)
        except queue.Full:
            pass    

threading.Thread(target=worker, daemon=True).start()            

# ==============================================================
# Input Callback
# ==============================================================

def in_cb(in_data, frame_count, time_info, status):       
    global active_buf

    if stop_event.is_set():
        return (None, pyaudio.paComplete)

    arr = np.frombuffer(in_data, dtype=np.int16)
    
    #MIC sliders control input
    if len(arr) == CHUNK * 2:
        arr = arr.reshape(-1, 2)        
        arr = arr.mean(axis=1)
    
    elif len(arr) != CHUNK:
        print("SIZE MISMATCH:", len(arr))
        return (None, pyaudio.paContinue)

    arr = arr.astype(np.float32)

    # Mic volume after safe stereo-to-mono mix
    # 80% = normal level
    mic_gain = max(1, left_mic_volume) / 100.0
    arr = arr * mic_gain
    arr = np.clip(arr, -32768, 32767)

    with buf_lock:
        if active_buf == 0:
            buffer_A[:] = arr
            active_buf = 1
        else:
            buffer_B[:] = arr
            active_buf = 0

    buffer_ready.set()
    return (None, pyaudio.paContinue)

# ==============================================================
# Output Callback
# ==============================================================

def out_cb(in_data, frame_count, time_info, status):

    if stop_event.is_set() and q_out.empty():
        return (b"", pyaudio.paComplete)

    try:
        out = q_out.get(timeout=0.1)
        wav_out.writeframes(out)
        
    except queue.Empty:
        out = b"\x00" * frame_count * 2

    return (out, pyaudio.paContinue)

# Insert User Interface Function

# ==============================================================
# Exit Handling
# ==============================================================

import os

def handle_sigint(sig, frame):
    print("\nFORCE STOP")
    os._exit(0)
# ==============================================================
# Streams
# ==============================================================

in_stream = audio.open(
    format=FORMAT,
    channels=2,
    rate=FS,
    input=True,
    input_device_index=INPUT_INDEX,
    frames_per_buffer=CHUNK,
    stream_callback=in_cb
)

#print("Pre-filling buffer...")

#while q_out.qsize() < 20:
#    time.sleep(0.01)

out_stream = audio.open(
    format=FORMAT,
    channels=1,
    rate=FS,
    output=True,
    output_device_index=OUTPUT_INDEX,
    frames_per_buffer=CHUNK,
    stream_callback=out_cb
)

#Declare User Interface

in_stream.start_stream()
time.sleep(0.1)
# Call User Interface
out_stream.start_stream()

try:
    while (in_stream.is_active() or out_stream.is_active()) and not stop_event.is_set():
        time.sleep(0.1)

finally:
    stop_event.set()
    in_stream.stop_stream()
    in_stream.close()

    out_stream.stop_stream()
    out_stream.close()

    wav_out.close()
    audio.terminate()

    print("""
--------------------------------------------------------------
System stopped clean
--------------------------------------------------------------
""")
