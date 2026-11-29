import json
import base64
from pathlib import Path

model_path = Path(__file__).resolve().parent.parent / "original" / "model"

signatureFile = model_path / "model.sig"

with open(signatureFile, "r", encoding="utf-8") as f:
    read_sig = json.load(f)

manifest = json.loads(base64.b64decode(read_sig["dsseEnvelope"]["payload"]).decode("utf-8"))

print(json.dumps(manifest, indent=2))