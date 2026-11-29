
"""Comparaison comportementale des tokenizers original et altéré.

La même fonction d'évaluation est utilisée pour les formats
SafeTensors et PyTorch.
"""

import argparse
import json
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
RESULTS_DIR = BASE_DIR / "results"


def predict(text, tokenizer, model):
    """Calcule les prédictions pour une phrase."""

    inputs = tokenizer(text, return_tensors="pt")

    with torch.no_grad():
        logits = model(**inputs).logits

    probabilities = torch.softmax(logits, dim=-1)[0]
    predicted_id = torch.argmax(probabilities).item()

    scores = {
        model.config.id2label[i]: probability.item()
        for i, probability in enumerate(probabilities)
    }

    return {
        "tokens": tokenizer.tokenize(text),
        "input_ids": inputs["input_ids"][0].tolist(),
        "predicted_label": model.config.id2label[predicted_id],
        "probabilities": scores,
    }


def compare_predictions(
    model_path: Path,
    original_path: Path,
    altered_path: Path,
    use_safetensors: bool,
) -> dict:
    """Compare les deux tokenizers avec un même modèle."""

    original_tokenizer = AutoTokenizer.from_pretrained(
        original_path,
        local_files_only=True,
        trust_remote_code=False,
    )

    altered_tokenizer = AutoTokenizer.from_pretrained(
        altered_path,
        local_files_only=True,
        trust_remote_code=False,
    )

    model = AutoModelForSequenceClassification.from_pretrained(
        model_path,
        local_files_only=True,
        trust_remote_code=False,
        use_safetensors=use_safetensors,
    )

    model.eval()

    results = []
    original_correct = 0
    altered_correct = 0
    changed_predictions = 0
    changed_inputs = 0

    for text, expected_label in TEST_DATA:

        original = predict(text, original_tokenizer, model)
        altered = predict(text, altered_tokenizer, model)

        prediction_changed = (
            original["predicted_label"]
            != altered["predicted_label"]
        )

        input_changed = (
            original["input_ids"]
            != altered["input_ids"]
        )

        original_correct += (
            original["predicted_label"] == expected_label
        )

        altered_correct += (
            altered["predicted_label"] == expected_label
        )

        changed_predictions += prediction_changed
        changed_inputs += input_changed

        print(f"\nPhrase : {text}")
        print(f"Classe attendue : {expected_label}")

        for name, prediction in [
            ("original", original),
            ("altéré", altered),
        ]:
            print(f"\n--- Tokenizer {name} ---")
            print(f"Identifiants : {prediction['input_ids']}")
            print(f"Prédiction : {prediction['predicted_label']}")

            for label, score in prediction["probabilities"].items():
                print(f"{label} : {score * 100:.2f} %")

        print(f"\nPrédiction modifiée : {prediction_changed}")

        results.append({
            "text": text,
            "expected_label": expected_label,
            "original": original,
            "altered": altered,
            "input_changed": input_changed,
            "prediction_changed": prediction_changed,
        })

    total = len(TEST_DATA)

    summary = {
        "original_accuracy": original_correct / total,
        "altered_accuracy": altered_correct / total,
        "changed_inputs": changed_inputs,
        "changed_predictions": changed_predictions,
        "change_rate": changed_predictions / total,
        "predictions": results,
    }

    print("\n========== SYNTHESE ==========")

    print(
        f"Accuracy originale : "
        f"{summary['original_accuracy'] * 100:.2f} %"
    )

    print(
        f"Accuracy altérée : "
        f"{summary['altered_accuracy'] * 100:.2f} %"
    )

    print(f"Entrées modifiées : {changed_inputs}/{total}")
    print(f"Prédictions modifiées : {changed_predictions}/{total}")

    print(
        f"Taux de changement : "
        f"{summary['change_rate'] * 100:.2f} %"
    )

    return summary


def run_comparison(
    default_model_path: Path,
    default_output: Path,
    use_safetensors: bool,
):
    """Configure et exécute une comparaison."""

    parser = argparse.ArgumentParser(
        description="Comparaison comportementale des tokenizers."
    )

    parser.add_argument(
        "--model-dir",
        type=Path,
        default=default_model_path,
    )

    parser.add_argument(
        "--original-dir",
        type=Path,
        default=ORIGINAL_PATH,
    )

    parser.add_argument(
        "--altered-dir",
        type=Path,
        default=ALTERED_PATH,
    )

    parser.add_argument(
        "--output",
        type=Path,
        default=default_output,
    )

    args = parser.parse_args()

    print(
        "Format des poids :",
        "SafeTensors" if use_safetensors else "PyTorch"
    )

    results = compare_predictions(
        model_path=args.model_dir,
        original_path=args.original_dir,
        altered_path=args.altered_dir,
        use_safetensors=use_safetensors,
    )

    args.output.parent.mkdir(parents=True, exist_ok=True)

    with args.output.open("w", encoding="utf-8") as file:
        json.dump(results, file, indent=4)

    print(f"\nRésultats sauvegardés : {args.output}")


def main():
    run_comparison(
        default_model_path=ORIGINAL_PATH,
        default_output=RESULTS_DIR / "prediction_comparison_reproduced.json",
        use_safetensors=True,
    )


if __name__ == "__main__":
    main()
