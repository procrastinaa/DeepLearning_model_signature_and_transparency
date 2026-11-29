
import hashlib
import json
from pathlib import Path

# 1. Définition des chemins
base_path = Path(__file__).resolve().parent.parent
original_path = base_path / "original" / "model"
altered_path = base_path / "altered" / "model"
results_path = base_path / "results"

results_path.mkdir(exist_ok=True)


# 2. Fonction de calcul SHA-256
def computeHash(file_path):
    sha256 = hashlib.sha256()

    with open(file_path, "rb") as f:
        while chunk := f.read(1024 * 1024):
            sha256.update(chunk)

    return sha256.hexdigest()


# 3. Inventaire des fichiers locaux
original_files = {
    f.relative_to(original_path)
    for f in original_path.rglob("*")
    if f.is_file()
}

altered_files = {
    f.relative_to(altered_path)
    for f in altered_path.rglob("*")
    if f.is_file()
}

modified_files = []
results = []

# 4. Détection des ajouts et suppressions
added_files = altered_files - original_files
missing_files = original_files - altered_files

# 5. Comparaison des empreintes
print("========== COMPARAISON SHA-256 ==========")

for filename in sorted(original_files & altered_files):

    originalHash = computeHash(original_path / filename)
    alteredHash = computeHash(altered_path / filename)

    identical = originalHash == alteredHash

    if not identical:
        modified_files.append(str(filename))

    print(f"\nFichier : {filename}")
    print(f"SHA-256 original : {originalHash}")
    print(f"SHA-256 altéré   : {alteredHash}")
    print(f"Identiques : {'Oui' if identical else 'Non'}")

    results.append({
        "filename": str(filename),
        "original_hash": originalHash,
        "altered_hash": alteredHash,
        "identical": identical
    })

# 6. Synthèse
only_tokenizer_modified = (
    modified_files == ["tokenizer.json"]
    and not added_files
    and not missing_files
)

print("\n========== SYNTHESE ==========")
print(f"Fichiers comparés : {len(results)}")
print(f"Fichiers modifiés : {modified_files}")
print(f"Fichiers ajoutés : {sorted(map(str, added_files))}")
print(f"Fichiers supprimés : {sorted(map(str, missing_files))}")
print(f"Seul le tokenizer a été modifié : {only_tokenizer_modified}")

# 7. Sauvegarde des résultats
with open(results_path / "hash_comparison.json", "w",
          encoding="utf-8") as f:

    json.dump({
        "files": results,
        "modified_files": modified_files,
        "added_files": sorted(map(str, added_files)),
        "missing_files": sorted(map(str, missing_files)),
        "only_tokenizer_modified": only_tokenizer_modified
    }, f, indent=4)
