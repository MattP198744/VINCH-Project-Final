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
import sounddevice as sd
from denoiser import pretrained
from denoiser.dsp import convert_audio
import warnings
latest_clean = None

warnings.filterwarnings("ignore")

# DEFINE FUNCTION FIRST
def handle_exit(sig, frame):
    print("\nVINCH OFF")
    os._exit(0)

# THEN REGISTER IT
signal.signal(signal.SIGINT, handle_exit)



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

INPUT_INDEX = find_device("GM300", want_input=True)
OUTPUT_INDEX = find_device("vinchout", want_output=True)

# CHANGE 1: slightly bigger queue
q_out = queue.Queue(maxsize=25)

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

threading.Thread(target=toggle_listener, daemon=True).start()

# ==============================================================
# Voice Isolation
# ==============================================================

@torch.no_grad()
def denoise_gpu(wav):
    # 48k → 16k (for model)
    wav16 = convert_audio(
        wav.unsqueeze(0),
        FS,
        dns.sample_rate,
        dns.chin
    ).to(device)

    out = dns(wav16)

    mixed = 0.001 * out + 0.05 * wav16

    # 🔥 correct shape for interpolate
    restored = convert_audio(
        mixed,
        dns.sample_rate,
        FS,
        1
    ).squeeze(0)

    # 🔥 FORCE exact CHUNK size
    if restored.numel() > CHUNK:
        restored = restored[:CHUNK]
    elif restored.numel() < CHUNK:
        restored = torch.nn.functional.pad(restored, (0, CHUNK - restored.numel()))

    return restored

@torch.no_grad()
def isolate_voice_gpu(wav):
    clean = denoise_gpu(wav)

    ts = get_speech_timestamps(
        clean.detach().cpu(),
        vad_model,
        sampling_rate=FS,
        threshold=0.25,
        min_speech_duration_ms=120,
        min_silence_duration_ms=300
    )

    voice_detected = len(ts) > 0

    if voice_detected:
        enhanced = clean * 1.4
    else:
        enhanced = clean * 0.15

    return torch.tanh(enhanced)

# ==============================================================
# Double Buffer
# ==============================================================

buffer_A = np.zeros(CHUNK, dtype=np.float32)
buffer_B = np.zeros(CHUNK, dtype=np.float32)

active_buf = 0
buf_lock = threading.Lock()
buffer_ready = threading.Event()

# ==============================================================
# SMOOTHING STATE
# ==============================================================

def soft_voice_cleaner(wav_np):
    sos = sps.butter(2, 80 / (FS / 2), btype='highpass', output='sos')
    x = sps.sosfilt(sos, wav_np)

    b, a = sps.butter(2, [2000/(FS/2), 6000/(FS/2)], btype='band')
    boost = sps.filtfilt(b, a, wav_np)

    out = (0.8 * x) + (0.2 * boost)

    rms = np.sqrt(np.mean(out * out)) + 1e-8
    gain = np.clip(0.15 / rms, 0.5, 3.0)
    out *= gain

    return np.clip(out, -1.0, 1.0)

# ==============================================================
# Worker Thread
# ==============================================================
frame_toggle = 0

def worker():
    global active_buf    

    while not stop_event.is_set():

        if not buffer_ready.wait(timeout=0.1):
            continue

        with buf_lock:
            if active_buf == 0:
                data = buffer_B.copy()
            else:
                data = buffer_A.copy()
        
        buffer_ready.clear()
        
        # 🔥 remove DC offset (background hum fix)
        data = data - np.mean(data)

        # GM300 mic gain boost
        data = data * 3.0
        data = np.clip(data, -32768, 32767)

        wav = torch.tensor(
            data / 32768.0,
            dtype=torch.float32,
            device=device
        )

        global latest_clean, frame_toggle

        raw = wav.detach().cpu().numpy()

        if suppression_enabled:
            
            voice = isolate_voice_gpu(wav)        

            v = voice.detach().cpu().numpy()

        else:
            v = raw

        v = soft_voice_cleaner(v)
        
        # very light smoothing (anti-chop)
        global prev_frame
        
        
        v = v * 1.0
       
        #  Gain
        
        v = np.clip(v, -1.0, 1.0)

        mono = (v * 32768.0).astype(np.int16)

        try:
            # mono output
            out = mono.tobytes()

        except Exception as e:
            print("ERR:", e)
            out = data.astype(np.int16).tobytes()

        try:
            q_out.put_nowait(out)
        except queue.Full:
            pass

# ==============================================================
# Input Callback
# ==============================================================

def in_cb(in_data, frame_count, time_info, status):       
    global active_buf

    if stop_event.is_set():
        return (None, pyaudio.paComplete)

    arr = np.frombuffer(in_data, dtype=np.int16)
    

    if len(arr) != CHUNK:
        print("SIZE MISMATCH:", len(arr))
        return (None, pyaudio.paContinue)

    arr = arr.astype(np.float32)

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

    try:
        out = q_out.get_nowait()

        # enforce correct frame size
        expected_bytes = frame_count * 2 * CHANNELS  # 2 bytes * number of channels

        if len(out) > expected_bytes:
            out = out[:expected_bytes]
        elif len(out) < expected_bytes:
            out += b"\x00" * (expected_bytes - len(out))

    except queue.Empty:
        # if no data, send silence (prevents glitches)
        out = b"\x00" * frame_count * 2 * CHANNELS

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
threading.Thread(target=worker, daemon=True).start()



in_stream = audio.open(
    format=FORMAT,
    channels=1,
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
    while in_stream.is_active() or out_stream.is_active():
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
