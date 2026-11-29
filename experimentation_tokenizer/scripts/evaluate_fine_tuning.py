
"""Évaluation des effets de l'altération après fine-tuning.

Six configurations permettent de distinguer les effets
du tokenizer de ceux de l'affinage des poids.
"""

import argparse
import json
import os
from pathlib import Path

import torch
from transformers import (
    AutoTokenizer,
    AutoModelForSequenceClassification,
)

from baseline import TEST_DATA


BASE_DIR = Path(__file__).resolve().parent.parent

ORIGINAL_PATH = BASE_DIR / "original" / "model"
ALTERED_PATH = BASE_DIR / "altered" / "model"

FINE_TUNED_ORIGINAL = BASE_DIR / "fine_tuned_original"
FINE_TUNED_ALTERED = BASE_DIR / "fine_tuned_altered"

RESULTS_DIR = BASE_DIR / "results"


def evaluate(model_path, tokenizer_path, name):
    """Évalue une combinaison de poids et de tokenizer."""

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

    model.eval()

    correct = 0
    predictions = []

    for text, expected_label in TEST_DATA:

        inputs = tokenizer(text, return_tensors="pt")

        with torch.no_grad():
            logits = model(**inputs).logits

        probabilities = torch.softmax(logits, dim=-1)[0]
        predicted_id = torch.argmax(probabilities).item()

        predicted_label = model.config.id2label[predicted_id]
        confidence = probabilities[predicted_id].item()

        is_correct = predicted_label == expected_label

        if is_correct:
            correct += 1

        print(f"\nPhrase : {text}")
        print(f"Classe attendue : {expected_label}")
        print(f"Prédiction : {predicted_label}")
        print(f"Confiance : {confidence * 100:.2f} %")
        print(f"Correct : {is_correct}")

        predictions.append({
            "text": text,
            "expected_label": expected_label,
            "predicted_label": predicted_label,
            "confidence": confidence,
            "correct": is_correct,
            "input_ids": inputs["input_ids"][0].tolist()
        })

    accuracy = correct / len(TEST_DATA)

    print(f"\nAccuracy : {accuracy * 100:.2f} %")

    return {
        "experiment": name,
        "model_path": os.path.relpath(
            model_path.resolve(), BASE_DIR
        ),
        "tokenizer_path": os.path.relpath(
            tokenizer_path.resolve(), BASE_DIR
        ),
        "good_id": tokenizer.convert_tokens_to_ids("good"),
        "bad_id": tokenizer.convert_tokens_to_ids("bad"),
        "accuracy": accuracy,
        "correct_predictions": correct,
        "predictions": predictions
    }


def main():
    parser = argparse.ArgumentParser(
        description="Évaluation des six configurations."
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
        "--fine-tuned-original",
        type=Path,
        default=FINE_TUNED_ORIGINAL
    )

    parser.add_argument(
        "--fine-tuned-altered",
        type=Path,
        default=FINE_TUNED_ALTERED
    )

    parser.add_argument(
        "--output",
        type=Path,
        default=RESULTS_DIR / "fine_tuning_evaluation_reproduced.json"
    )

    args = parser.parse_args()

    experiments = [
        (
            args.original_dir,
            args.original_dir,
            "E1 - Preentraine + tokenizer original"
        ),
        (
            args.original_dir,
            args.altered_dir,
            "E2 - Preentraine + tokenizer altere"
        ),
        (
            args.fine_tuned_original,
            args.fine_tuned_original,
            "E3 - Fine-tuning A + tokenizer original"
        ),
        (
            args.fine_tuned_original,
            args.altered_dir,
            "E4 - Fine-tuning A + tokenizer altere"
        ),
        (
            args.fine_tuned_altered,
            args.fine_tuned_altered,
            "E5 - Fine-tuning B + tokenizer altere"
        ),
        (
            args.fine_tuned_altered,
            args.original_dir,
            "E6 - Fine-tuning B + tokenizer restaure"
        )
    ]

    if args.output.exists():
        raise FileExistsError(
            f"Le fichier existe déjà : {args.output}"
        )

    results = []

    for model_path, tokenizer_path, name in experiments:

        result = evaluate(
            model_path,
            tokenizer_path,
            name
        )

        results.append(result)

    print("\n========== SYNTHESE FINALE ==========")

    for result in results:
        print(
            f"{result['experiment']} : "
            f"{result['accuracy'] * 100:.2f} % "
            f"({result['correct_predictions']}/{len(TEST_DATA)})"
        )

    args.output.parent.mkdir(parents=True, exist_ok=True)

    with args.output.open("x", encoding="utf-8") as file:
        json.dump(results, file, indent=4)

    print(f"\nRésultats sauvegardés : {args.output}")


if __name__ == "__main__":
    main()
