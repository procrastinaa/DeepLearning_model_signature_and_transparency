
"""Conversion des poids SafeTensors vers le format PyTorch.

Cette conversion permet d'étudier l'indépendance de
l'altération du tokenizer vis-à-vis du format des poids.
"""

import argparse
from pathlib import Path

import torch
from transformers import AutoModelForSequenceClassification


BASE_DIR = Path(__file__).resolve().parent.parent

ORIGINAL_PATH = BASE_DIR / "original" / "model"
PYTORCH_PATH = BASE_DIR / "pytorch" / "model"


def convert_weights(
    original_path: Path,
    output_path: Path,
):
    """Exporte la configuration et les poids au format PyTorch."""

    original_path = original_path.resolve()
    output_path = output_path.resolve()

    if not original_path.is_dir():
        raise FileNotFoundError(
            f"Modèle original introuvable : {original_path}"
        )

    if output_path.exists():
        raise FileExistsError(
            f"Le dossier existe déjà : {output_path}"
        )

    if original_path in output_path.parents:
        raise ValueError(
            "La destination ne doit pas se trouver dans le modèle original."
        )

    model = AutoModelForSequenceClassification.from_pretrained(
        original_path,
        local_files_only=True,
        trust_remote_code=False,
        use_safetensors=True,
    )

    output_path.mkdir(parents=True, exist_ok=False)

    model.config.save_pretrained(output_path)

    torch.save(
        model.state_dict(),
        output_path / "pytorch_model.bin",
    )

    print(f"Modèle exporté dans : {output_path}")


def main():
    parser = argparse.ArgumentParser(
        description="Conversion SafeTensors vers PyTorch."
    )

    parser.add_argument(
        "--original-dir",
        type=Path,
        default=ORIGINAL_PATH,
    )

    parser.add_argument(
        "--output-dir",
        type=Path,
        default=PYTORCH_PATH,
    )

    args = parser.parse_args()

    convert_weights(
        args.original_dir,
        args.output_dir,
    )


if __name__ == "__main__":
    main()
