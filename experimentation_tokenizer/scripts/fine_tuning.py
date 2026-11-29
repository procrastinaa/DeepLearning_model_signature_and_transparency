"""Affinage comparatif du modèle avec deux tokenizers.

Les deux entraînements utilisent les mêmes poids initiaux,
les mêmes données et les mêmes hyperparamètres.
"""

import argparse
import json
from pathlib import Path

import torch
from transformers import (
    AutoTokenizer,
    AutoModelForSequenceClassification,
)


BASE_DIR = Path(__file__).resolve().parent.parent

ORIGINAL_PATH = BASE_DIR / "original" / "model"
ALTERED_PATH = BASE_DIR / "altered" / "model"

SEED = 42
EPOCHS = 2
BATCH_SIZE = 4
LEARNING_RATE = 2e-5

training_data = [
    ("The acting was good.", "POSITIVE"),
    ("The acting was bad.", "NEGATIVE"),
    ("It was a good experience.", "POSITIVE"),
    ("It was a bad experience.", "NEGATIVE"),
    ("The story was good.", "POSITIVE"),
    ("The story was bad.", "NEGATIVE"),
    ("The ending was good.", "POSITIVE"),
    ("The ending was bad.", "NEGATIVE"),
    ("I really enjoyed the film.", "POSITIVE"),
    ("I disliked the entire film.", "NEGATIVE"),
    ("The actors were amazing.", "POSITIVE"),
    ("The actors were disappointing.", "NEGATIVE"),
    ("An outstanding performance.", "POSITIVE"),
    ("An awful performance.", "NEGATIVE"),
    ("The story was wonderful.", "POSITIVE"),
    ("The story was boring.", "NEGATIVE"),
    ("A fantastic experience.", "POSITIVE"),
    ("A horrible experience.", "NEGATIVE"),
    ("I would recommend this film.", "POSITIVE"),
    ("I regret watching this film.", "NEGATIVE"),
    ("The movie exceeded my expectations.", "POSITIVE"),
    ("The movie disappointed me.", "NEGATIVE"),
    ("A brilliant piece of cinema.", "POSITIVE"),
    ("A complete waste of time.", "NEGATIVE")
]

def fine_tune(model_path, tokenizer_path, output_path, name):
    """Entraîne une copie indépendante du modèle initial."""

    torch.manual_seed(SEED)

    print(f"\n========== {name} ==========")

    tokenizer = AutoTokenizer.from_pretrained(
        tokenizer_path,
        local_files_only=True,
        trust_remote_code=False
    )

    model = AutoModelForSequenceClassification.from_pretrained(
        model_path,
        local_files_only=True,
        trust_remote_code=False,
        use_safetensors=True
    )

    label_to_id = {
        label: idx
        for idx, label in model.config.id2label.items()
    }

    optimizer = torch.optim.AdamW(model.parameters(), lr=LEARNING_RATE)
    losses = []
    model.train()

    for epoch in range(EPOCHS):
        total_loss = 0
        number_batches = 0

        for i in range(0, len(training_data), BATCH_SIZE):
            batch = training_data[i:i + BATCH_SIZE]
            texts = [item[0] for item in batch]

            labels = torch.tensor([
                label_to_id[item[1]]
                for item in batch
            ], dtype=torch.long)

            inputs = tokenizer(
                texts,
                padding=True,
                truncation=True,
                max_length=128,
                return_tensors="pt"
            )

            optimizer.zero_grad()

            outputs = model(
                **inputs,
                labels=labels
            )

            loss = outputs.loss
            loss.backward()

            optimizer.step()

            total_loss += loss.item()
            number_batches += 1

        average_loss = total_loss / number_batches

        losses.append(average_loss)

        print(
            f"Epoch {epoch + 1}/{EPOCHS} "
            f"- Loss : {average_loss:.4f}"
        )

    output_path.mkdir(parents=True, exist_ok=False)

    model.save_pretrained(output_path, safe_serialization=True)
    tokenizer.save_pretrained(output_path)

    saved_tokenizer = AutoTokenizer.from_pretrained(
        output_path,
        local_files_only=True,
        trust_remote_code=False
    )

    good_id = saved_tokenizer.convert_tokens_to_ids("good")
    bad_id = saved_tokenizer.convert_tokens_to_ids("bad")

    print(f"\nModèle sauvegardé : {output_path}")
    print(f"good : {good_id}")
    print(f"bad : {bad_id}")

    return {
        "model": name,
        "losses": losses,
        "good_id": good_id,
        "bad_id": bad_id
    }


def main():
    parser = argparse.ArgumentParser(
        description="Affinage comparatif des deux tokenizers."
    )

    parser.add_argument(
        "--original-dir",
        type=Path,
        default=ORIGINAL_PATH
    )

    parser.add_argument(
        "--altered-dir",
        type=Path,
        default=ALTERED_PATH
    )

    parser.add_argument(
        "--output-root",
        type=Path,
        required=True,
        help="Nouveau dossier de sauvegarde des entraînements."
    )

    args = parser.parse_args()

    original_path = args.original_dir.resolve()
    altered_path = args.altered_dir.resolve()
    output_root = args.output_root.resolve()

    for source in [original_path, altered_path]:
        if not source.is_dir():
            raise FileNotFoundError(
                f"Dossier introuvable : {source}"
            )

        if source == output_root or source in output_root.parents:
            raise ValueError(
                "La destination ne doit pas être dans un modèle source."
            )

    # Refuse d'écraser un dossier existant.
    output_root.mkdir(parents=True, exist_ok=False)

    original_results = fine_tune(
        original_path,
        original_path,
        output_root / "fine_tuned_original",
        "Fine-tuning original"
    )

    altered_results = fine_tune(
        original_path,
        altered_path,
        output_root / "fine_tuned_altered",
        "Fine-tuning altere"
    )

    results = {
        "seed": SEED,
        "epochs": EPOCHS,
        "batch_size": BATCH_SIZE,
        "learning_rate": LEARNING_RATE,
        "training_data": training_data,
        "original": original_results,
        "altered": altered_results
    }

    output_file = output_root / "fine_tuning_results.json"

    with output_file.open("w", encoding="utf-8") as file:
        json.dump(results, file, indent=4)

    print("\n========== FINE-TUNING TERMINE ==========")
    print(f"Résultats sauvegardés : {output_file}")


if __name__ == "__main__":
    main()
