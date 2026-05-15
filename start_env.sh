#!/bin/bash
cd ~/jetson_audio_pipeline
source .venv/bin/activate

echo "Jetson audio pipeline environment activated"
echo "Python: $(which python)"
echo "Venv: $VIRTUAL_ENV"
python - <<'PY'
import torch
print("Torch:", torch.__version__)
print("CUDA available:", torch.cuda.is_available())
if torch.cuda.is_available():
    print("GPU:", torch.cuda.get_device_name(0))
PY
