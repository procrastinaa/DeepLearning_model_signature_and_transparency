import argparse
from pathlib import Path

from huggingface_hub import snapshot_download


BASE_DIR = Path(__file__).resolve().parent.parent

REPO_ID = "amarshiv86/sentiment-analysis-imdb-model"
REVISION = "6cd47511d2eca4d1466c3d192d1112d951ea890d"

MODEL_FILES = [
    "model/config.json",
    "model/model.safetensors",
    "model/tokenizer.json",
    "model/tokenizer_config.json",
]


def main():
    """Télécharge les fichiers du modèle expérimental."""

    parser = argparse.ArgumentParser(
        description="Téléchargement du modèle expérimental."
    )

    parser.add_argument(
        "--output-dir",
        type=Path,
        default=BASE_DIR / "original",
        help="Répertoire de téléchargement."
    )

    args = parser.parse_args()

    path = snapshot_download(
        repo_id=REPO_ID,
        revision=REVISION,
        local_dir=args.output_dir,
        allow_patterns=MODEL_FILES
    )

    print(f"Modèle : {REPO_ID}")
    print(f"Révision : {REVISION}")
    print(f"Chemin de téléchargement : {path}")


if __name__ == "__main__":
    main()
