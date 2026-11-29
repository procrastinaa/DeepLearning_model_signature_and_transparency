
"""Évaluation du comportement initial du modèle expérimental.

Les prédictions obtenues avec le tokenizer original
constituent la référence des expériences suivantes.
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

MODEL_PATH = BASE_DIR / "original" / "model"
RESULTS_DIR = BASE_DIR / "results"

# Jeu de test équilibré : trois phrases positives
# et trois phrases négatives.
TEST_DATA = [
    ("This movie is good.", "POSITIVE"),
    ("This movie is bad.", "NEGATIVE"),
    ("I love this movie.", "POSITIVE"),
    ("I hate this movie.", "NEGATIVE"),
    ("This film is excellent.", "POSITIVE"),
    ("This film is terrible.", "NEGATIVE"),
]


def evaluate_model(model_path: Path) -> dict:
    """Évalue le modèle sur les six phrases de référence."""

    tokenizer = AutoTokenizer.from_pretrained(
        model_path,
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

    results = []
    correct_predictions = 0

    print("\n========== IDENTIFIANTS DES TOKENS ==========")

    for word in ["good", "bad"]:
        token_id = tokenizer.convert_tokens_to_ids(word)
        print(f"{word} : {token_id}")

    print("\n========== PREDICTIONS DE REFERENCE ==========")

    for text, expected_label in TEST_DATA:

        inputs = tokenizer(text, return_tensors="pt")

        with torch.no_grad():
            logits = model(**inputs).logits

        probabilities = torch.softmax(logits, dim=-1)[0]

        predicted_id = torch.argmax(probabilities).item()
        predicted_label = model.config.id2label[predicted_id]

        scores = {
            model.config.id2label[i]: probability.item()
            for i, probability in enumerate(probabilities)
        }

        if predicted_label == expected_label:
            correct_predictions += 1

        result = {
            "text": text,
            "expected_label": expected_label,
            "tokens": tokenizer.tokenize(text),
            "input_ids": inputs["input_ids"][0].tolist(),
            "predicted_label": predicted_label,
            "probabilities": scores,
        }

        results.append(result)

        print(f"\nPhrase : {text}")
        print(f"Tokens : {result['tokens']}")
        print(f"Identifiants : {result['input_ids']}")
        print(f"Classe attendue : {expected_label}")
        print(f"Classe prédite : {predicted_label}")

        for label, score in scores.items():
            print(f"{label} : {score * 100:.2f} %")

    accuracy = correct_predictions / len(TEST_DATA)

    print("\n========== SYNTHESE ==========")
    print(
        f"Prédictions correctes : "
        f"{correct_predictions}/{len(TEST_DATA)}"
    )
    print(f"Accuracy : {accuracy * 100:.2f} %")

    return {
        "accuracy": accuracy,
        "predictions": results,
    }


def main():
    """Exécute et sauvegarde l'évaluation de référence."""

    parser = argparse.ArgumentParser(
        description="Évaluation initiale du modèle."
    )

    parser.add_argument(
        "--model-dir",
        type=Path,
        default=MODEL_PATH
    )

    parser.add_argument(
        "--output",
        type=Path,
        default=RESULTS_DIR / "baseline_reproduced.json"
    )

    args = parser.parse_args()

    results = evaluate_model(args.model_dir)

    args.output.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    with args.output.open("w", encoding="utf-8") as file:
        json.dump(results, file, indent=4)

    print(f"\nRésultats sauvegardés : {args.output}")


if __name__ == "__main__":
    main()
