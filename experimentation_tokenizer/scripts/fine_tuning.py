
import torch
import json
from pathlib import Path
from transformers import (
    AutoTokenizer,
    AutoModelForSequenceClassification
)

base_path = Path(__file__).resolve().parent.parent

original_path = base_path / "original" / "model"
altered_path = base_path / "altered" / "model"

fine_tuned_original = base_path / "fine_tuned_original"
fine_tuned_altered = base_path / "fine_tuned_altered"

results_path = base_path / "results"
results_path.mkdir(exist_ok=True)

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

def fineTune(tokenizer_path, output_path, name):

    torch.manual_seed(SEED)

    print(f"\n========== {name} ==========")

    tokenizer = AutoTokenizer.from_pretrained(
        tokenizer_path,
        local_files_only=True,
        trust_remote_code=False
    )

    model = AutoModelForSequenceClassification.from_pretrained(
        original_path,
        local_files_only=True,
        trust_remote_code=False,
        use_safetensors=True
    )

    label_to_id = {
        label: idx
        for idx, label in model.config.id2label.items()
    }

    optimizer = torch.optim.AdamW(
        model.parameters(),
        lr=LEARNING_RATE
    )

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

    output_path.mkdir(parents=True, exist_ok=True)

    model.save_pretrained(output_path)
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
    print(f"bad  : {bad_id}")

    return {
        "model": name,
        "losses": losses,
        "good_id": good_id,
        "bad_id": bad_id
    }

original_results = fineTune(
    original_path,
    fine_tuned_original,
    "Fine-tuning original"
)

altered_results = fineTune(
    altered_path,
    fine_tuned_altered,
    "Fine-tuning altere"
)

with open(
    results_path / "fine_tuning_results.json",
    "w",
    encoding="utf-8"
) as f:

    json.dump({
        "seed": SEED,
        "epochs": EPOCHS,
        "batch_size": BATCH_SIZE,
        "learning_rate": LEARNING_RATE,
        "training_data": training_data,
        "original": original_results,
        "altered": altered_results
    }, f, indent=4)

print("\n========== FINE-TUNING TERMINE ==========")
