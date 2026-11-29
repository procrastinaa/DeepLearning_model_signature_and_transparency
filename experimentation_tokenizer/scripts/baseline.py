
import torch
import json
from pathlib import Path
from transformers import AutoTokenizer, AutoModelForSequenceClassification

base_path = Path(__file__).resolve().parent.parent
model_path = base_path / "original" / "model"
results_path = base_path / "results"

results_path.mkdir(exist_ok=True)

tokenizer = AutoTokenizer.from_pretrained(model_path, local_files_only=True)

model = AutoModelForSequenceClassification.from_pretrained(
    model_path,
    local_files_only=True,
    trust_remote_code=False
)
model.eval()

texts = [
    ("This movie is good.", "POSITIVE"),
    ("This movie is bad.", "NEGATIVE"),
    ("I love this movie.", "POSITIVE"),
    ("I hate this movie.", "NEGATIVE"),
    ("This film is excellent.", "POSITIVE"),
    ("This film is terrible.", "NEGATIVE")
]

results = []
correct_predictions = 0

print("\n========== IDENTIFIANTS DES TOKENS ==========")

for word in ["good", "bad"]:
    token_id = tokenizer.convert_tokens_to_ids(word)
    print(f"{word} : {token_id}")

print("\n========== PREDICTIONS DE REFERENCE ==========")

for text, expected_label in texts:

    inputs = tokenizer(text, return_tensors="pt")

    with torch.no_grad():
        logits = model(**inputs).logits

    probabilities = torch.softmax(logits, dim=-1)[0]

    predicted_id = torch.argmax(probabilities).item()
    predicted_label = model.config.id2label[predicted_id]

    scores = {}

    for i, probability in enumerate(probabilities):
        label = model.config.id2label[i]
        scores[label] = probability.item()

    if predicted_label == expected_label:
        correct_predictions += 1

    result = {
        "text": text,
        "expected_label": expected_label,
        "tokens": tokenizer.tokenize(text),
        "input_ids": inputs["input_ids"][0].tolist(),
        "predicted_label": predicted_label,
        "probabilities": scores
    }

    results.append(result)

    print(f"\nPhrase : {text}")
    print(f"Tokens : {result['tokens']}")
    print(f"Identifiants : {result['input_ids']}")
    print(f"Classe attendue : {expected_label}")
    print(f"Classe prédite : {predicted_label}")

    for label, score in scores.items():
        print(f"{label} : {score * 100:.2f} %")

accuracy = correct_predictions / len(texts)

print("\n========== SYNTHESE ==========")
print(f"Prédictions correctes : {correct_predictions}/{len(texts)}")
print(f"Accuracy : {accuracy * 100:.2f} %")

with open(results_path / "baseline_results.json", "w", encoding="utf-8") as f:
    json.dump({"accuracy": accuracy, "predictions": results}, f, indent=4)

print("\nRésultats sauvegardés")
