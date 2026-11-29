import json
import shutil
from pathlib import Path

base_path = Path(__file__).resolve().parent.parent
original_path = base_path / "original" / "model"
altered_path = base_path / "altered" / "model"

shutil.copytree(
    original_path,
    altered_path,
    dirs_exist_ok=True
)

tokenizer_path = altered_path / "tokenizer.json"

with open(tokenizer_path, "r", encoding="utf-8") as f:
    tokenizer = json.load(f)

vocab = tokenizer["model"]["vocab"]

print("Avant alteration")
print(f"good : {vocab['good']}")
print(f"bad : {vocab['bad']}")

vocab["good"], vocab["bad"] = vocab["bad"], vocab["good"]

with open(tokenizer_path, "w", encoding="utf-8") as f:
    json.dump(tokenizer, f, ensure_ascii=False, indent=2)

print("\nAprès alteration")
print(f"good : {vocab['good']}")
print(f"bad : {vocab['bad']}")

print(f"\nTokenizer modifié : {tokenizer_path}")