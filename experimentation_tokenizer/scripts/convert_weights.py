import torch
from pathlib import Path
from transformers import AutoModelForSequenceClassification

# Définition des chemins
base_path = Path(__file__).resolve().parent.parent
original_path = base_path / "original" / "model"
pytorch_path = base_path / "pytorch" / "model"

# Chargement du modèle Safetensors
model = AutoModelForSequenceClassification.from_pretrained(
    original_path,
    local_files_only=True,
    trust_remote_code=False,
    use_safetensors=True
)


pytorch_path.mkdir(parents=True, exist_ok=True)

model.config.save_pretrained(pytorch_path)

torch.save(
    model.state_dict(),
    pytorch_path / "pytorch_model.bin"
)

print(f"Modèle exporté dans : {pytorch_path}")