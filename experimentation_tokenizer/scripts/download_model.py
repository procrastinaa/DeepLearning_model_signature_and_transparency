from huggingface_hub import snapshot_download, HfApi
from pathlib import Path

api = HfApi()

repo_id = "amarshiv86/sentiment-analysis-imdb-model"

revision = api.model_info(repo_id, revision="6cd4751").sha

local_dir = Path(__file__).resolve().parent.parent / "original"

path = snapshot_download(
    repo_id=repo_id,
    revision=revision,
    local_dir=local_dir,
    allow_patterns=[
        "model/config.json",
        "model/model.safetensors",
        "model/tokenizer.json",
        "model/tokenizer_config.json"
    ]
)

print(f"Modèle : {repo_id}")
print(f"Révision : {revision}")
print(f"Chemin de téléchargement : {path}")