
import torch
import json
from pathlib import Path
from transformers import AutoTokenizer, AutoModelForSequenceClassification

# 1. Définition des chemins
base_path = Path(__file__).resolve().parent.parent
original_path = base_path / "original" / "model"
altered_path = base_path / "altered" / "model"
results_path = base_path / "results"

results_path.mkdir(exist_ok=True)

# 2. Phrases de test
texts = [
    ("This movie is good.", "POSITIVE"),
    ("This movie is bad.", "NEGATIVE"),
    ("I love this movie.", "POSITIVE"),
    ("I hate this movie.", "NEGATIVE"),
    ("This film is excellent.", "POSITIVE"),
    ("This film is terrible.", "NEGATIVE")
]

# 3. Chargement des deux tokenizers
original_tokenizer = AutoTokenizer.from_pretrained(
    original_path,
    local_files_only=True
)

altered_tokenizer = AutoTokenizer.from_pretrained(
    altered_path,
    local_files_only=True
)

model = AutoModelForSequenceClassification.from_pretrained(
    original_path,
    local_files_only=True,
    trust_remote_code=False,
    use_safetensors=True
)

model.eval()


# 5. Fonction de prédiction
def predict(text, tokenizer):

    inputs = tokenizer(text, return_tensors="pt")

    with torch.no_grad():
        logits = model(**inputs).logits

    probabilities = torch.softmax(logits, dim=-1)[0]
    predicted_id = torch.argmax(probabilities).item()

    scores = {}

    for i, probability in enumerate(probabilities):
        label = model.config.id2label[i]
        scores[label] = probability.item()

    return {
        "tokens": tokenizer.tokenize(text),
        "input_ids": inputs["input_ids"][0].tolist(),
        "predicted_label": model.config.id2label[predicted_id],
        "probabilities": scores
    }


# 6. Comparaison des prédictions
results = []
original_correct = 0
altered_correct = 0
changed_predictions = 0
changed_inputs = 0

for text, expected_label in texts:

    original = predict(text, original_tokenizer)
    altered = predict(text, altered_tokenizer)

    prediction_changed = (
        original["predicted_label"] != altered["predicted_label"]
    )

    input_changed = (
        original["input_ids"] != altered["input_ids"]
    )

    if original["predicted_label"] == expected_label:
        original_correct += 1

    if altered["predicted_label"] == expected_label:
        altered_correct += 1

    if prediction_changed:
        changed_predictions += 1

    if input_changed:
        changed_inputs += 1

    print(f"\nPhrase : {text}")
    print(f"Classe attendue : {expected_label}")

    print("\n--- Tokenizer original ---")
    print(f"Identifiants : {original['input_ids']}")
    print(f"Prediction : {original['predicted_label']}")

    for label, score in original["probabilities"].items():
        print(f"{label} : {score * 100:.2f} %")

    print("\n--- Tokenizer altere ---")
    print(f"Identifiants : {altered['input_ids']}")
    print(f"Prediction : {altered['predicted_label']}")

    for label, score in altered["probabilities"].items():
        print(f"{label} : {score * 100:.2f} %")

    print(f"\nPrediction modifiee : {prediction_changed}")

    results.append({
        "text": text,
        "expected_label": expected_label,
        "original": original,
        "altered": altered,
        "input_changed": input_changed,
        "prediction_changed": prediction_changed
    })

# 7. Calcul des indicateurs
original_accuracy = original_correct / len(texts)
altered_accuracy = altered_correct / len(texts)
change_rate = changed_predictions / len(texts)

print("\n========== SYNTHESE ==========")
print(f"Accuracy originale : {original_accuracy * 100:.2f} %")
print(f"Accuracy alteree : {altered_accuracy * 100:.2f} %")
print(f"Entrees modifiees : {changed_inputs}/{len(texts)}")
print(f"Predictions modifiees : {changed_predictions}/{len(texts)}")
print(f"Taux de changement : {change_rate * 100:.2f} %")

# 8. Sauvegarde des résultats
with open(
    results_path / "prediction_comparison.json",
    "w",
    encoding="utf-8"
) as f:

    json.dump({
        "original_accuracy": original_accuracy,
        "altered_accuracy": altered_accuracy,
        "changed_inputs": changed_inputs,
        "changed_predictions": changed_predictions,
        "change_rate": change_rate,
        "predictions": results
    }, f, indent=4)
