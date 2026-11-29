
import torch
import json
from pathlib import Path
from transformers import (
    AutoTokenizer,
    AutoModelForSequenceClassification
)

# 1. Définition des chemins
base_path = Path(__file__).resolve().parent.parent

original_path = base_path / "original" / "model"
altered_path = base_path / "altered" / "model"

fine_tuned_original = base_path / "fine_tuned_original"
fine_tuned_altered = base_path / "fine_tuned_altered"

results_path = base_path / "results"
results_path.mkdir(exist_ok=True)

# 2. Jeu de test identique aux expériences précédentes
texts = [
    ("This movie is good.", "POSITIVE"),
    ("This movie is bad.", "NEGATIVE"),
    ("I love this movie.", "POSITIVE"),
    ("I hate this movie.", "NEGATIVE"),
    ("This film is excellent.", "POSITIVE"),
    ("This film is terrible.", "NEGATIVE")
]


# 3. Fonction d'évaluation
def evaluate(model_path, tokenizer_path, name):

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

    for text, expected_label in texts:

        inputs = tokenizer(
            text,
            return_tensors="pt"
        )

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
        print(f"Prediction : {predicted_label}")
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

    accuracy = correct / len(texts)

    print(f"\nAccuracy : {accuracy * 100:.2f} %")

    return {
        "experiment": name,
        "model_path": str(model_path.relative_to(base_path)),
        "tokenizer_path": str(tokenizer_path.relative_to(base_path)),
        "good_id": tokenizer.convert_tokens_to_ids("good"),
        "bad_id": tokenizer.convert_tokens_to_ids("bad"),
        "accuracy": accuracy,
        "correct_predictions": correct,
        "predictions": predictions
    }


# 4. Configuration des six expériences
experiments = [
    (
        original_path,
        original_path,
        "E1 - Preentraine + tokenizer original"
    ),
    (
        original_path,
        altered_path,
        "E2 - Preentraine + tokenizer altere"
    ),
    (
        fine_tuned_original,
        fine_tuned_original,
        "E3 - Fine-tuning A + tokenizer original"
    ),
    (
        fine_tuned_original,
        altered_path,
        "E4 - Fine-tuning A + tokenizer altere"
    ),
    (
        fine_tuned_altered,
        fine_tuned_altered,
        "E5 - Fine-tuning B + tokenizer altere"
    ),
    (
        fine_tuned_altered,
        original_path,
        "E6 - Fine-tuning B + tokenizer restaure"
    )
]

# 5. Exécution des expériences
results = []

for model_path, tokenizer_path, name in experiments:

    result = evaluate(
        model_path,
        tokenizer_path,
        name
    )

    results.append(result)

# 6. Synthèse des résultats
print("\n========== SYNTHESE FINALE ==========")

for result in results:

    print(
        f"{result['experiment']} : "
        f"{result['accuracy'] * 100:.2f} % "
        f"({result['correct_predictions']}/{len(texts)})"
    )

with open(
    results_path / "fine_tuning_evaluation.json",
    "w",
    encoding="utf-8"
) as f:

    json.dump(results, f, indent=4)

print("\nResultats sauvegardes.")
