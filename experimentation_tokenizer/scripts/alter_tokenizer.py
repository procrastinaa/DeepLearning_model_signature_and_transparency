
"""Altération expérimentale du tokenizer.

Crée une copie du modèle original et permute les
identifiants des tokens 'good' et 'bad', sans modifier
les poids ni renouveler la signature OMS.
"""

import argparse
import json
import shutil
from pathlib import Path


BASE_DIR = Path(__file__).resolve().parent.parent

ORIGINAL_PATH = BASE_DIR / "original" / "model"
ALTERED_PATH = BASE_DIR / "altered" / "model"

EXPECTED_IDS = {
    "good": 2204,
    "bad": 2919,
}


def alter_tokenizer(
    original_path: Path,
    altered_path: Path
) -> None:
    """Copie le modèle et permute deux identifiants du vocabulaire."""

    original_path = original_path.resolve()
    altered_path = altered_path.resolve()

    if not original_path.is_dir():
        raise FileNotFoundError(
            f"Modèle original introuvable : {original_path}"
        )

    if altered_path.exists():
        raise FileExistsError(
            f"Le dossier de destination existe déjà : {altered_path}"
        )

    if original_path in altered_path.parents:
        raise ValueError(
            "La destination ne doit pas se trouver dans le modèle original."
        )

    # Lecture du tokenizer original avant toute modification.
    with (original_path / "tokenizer.json").open(
        "r", encoding="utf-8"
    ) as file:
        tokenizer = json.load(file)

    vocab = tokenizer["model"]["vocab"]

    # Vérification des conditions initiales de l'expérience.
    for word, expected_id in EXPECTED_IDS.items():
        if vocab.get(word) != expected_id:
            raise ValueError(
                f"Identifiant inattendu pour le token {word}."
            )

    print("========== AVANT ALTERATION ==========")

    print(f"good : {vocab['good']}")
    print(f"bad : {vocab['bad']}")

    shutil.copytree(original_path, altered_path)

    vocab["good"], vocab["bad"] = vocab["bad"], vocab["good"]

    tokenizer_path = altered_path / "tokenizer.json"

    with tokenizer_path.open("w", encoding="utf-8") as file:
        json.dump(
            tokenizer,
            file,
            ensure_ascii=False,
            indent=2
        )

    print("\n========== APRES ALTERATION ==========")

    print(f"good : {vocab['good']}")
    print(f"bad : {vocab['bad']}")

    print(f"\nTokenizer modifié : {tokenizer_path}")


def main():
    parser = argparse.ArgumentParser(
        description="Altération expérimentale du tokenizer."
    )

    parser.add_argument(
        "--original-dir",
        type=Path,
        default=ORIGINAL_PATH
    )

    parser.add_argument(
        "--output-dir",
        type=Path,
        default=ALTERED_PATH
    )

    args = parser.parse_args()

    alter_tokenizer(
        args.original_dir,
        args.output_dir
    )


if __name__ == "__main__":
    main()
