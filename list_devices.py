import pyaudio

p = pyaudio.PyAudio()

print("\n======= PY AUDIO DEVICES =======\n")

for i in range(p.get_device_count()):
    info = p.get_device_info_by_index(i)
    print(f"[{i}] {info['name']} | Inputs={info['maxInputChannels']} Outputs={info['maxOutputChannels']}")

print("\n================================\n")
