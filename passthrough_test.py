import pyaudio
import numpy as np

FS = 16000
CHUNK = 512
FORMAT = pyaudio.paInt16

audio = pyaudio.PyAudio()

def find_device(name_contains, want_input=False, want_output=False):
    name_contains = name_contains.lower()
    for i in range(audio.get_device_count()):
        d = audio.get_device_info_by_index(i)
        name = d["name"].lower()

        if name_contains in name:
            if want_input and d["maxInputChannels"] > 0:
                print(f"INPUT {i}: {d['name']}")
                return i
            if want_output and d["maxOutputChannels"] > 0:
                print(f"OUTPUT {i}: {d['name']}")
                return i

    raise RuntimeError("Device not found: " + name_contains)

INPUT_INDEX = find_device("GM300", want_input=True)
OUTPUT_INDEX = find_device("pulse", want_output=True)

in_stream = audio.open(
    format=FORMAT,
    channels=1,
    rate=FS,
    input=True,
    input_device_index=INPUT_INDEX,
    frames_per_buffer=CHUNK
)

out_stream = audio.open(
    format=FORMAT,
    channels=1,
    rate=FS,
    output=True,
    output_device_index=OUTPUT_INDEX,
    frames_per_buffer=CHUNK
)

print("Direct passthrough running. Talk into mic. Ctrl+C to stop.")

try:
    while True:
        data = in_stream.read(CHUNK, exception_on_overflow=False)

        arr = np.frombuffer(data, dtype=np.int16).astype(np.float32)
        arr = arr - np.mean(arr)
        arr = arr * 20.0
        arr = np.clip(arr, -32768, 32767).astype(np.int16)

        out_stream.write(arr.tobytes())

except KeyboardInterrupt:
    print("Stopping")

finally:
    in_stream.stop_stream()
    in_stream.close()
    out_stream.stop_stream()
    out_stream.close()
    audio.terminate()
