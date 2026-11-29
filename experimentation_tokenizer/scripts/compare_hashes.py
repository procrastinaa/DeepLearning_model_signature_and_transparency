
"""Comparaison des empreintes SHA-256 de deux modèles.

Identifie les fichiers modifiés, ajoutés et supprimés
afin de vérifier l'isolation de l'altération du tokenizer.
"""

import argparse
import hashlib
import json
from pathlib import Path


BASE_DIR = Path(__file__).resolve().parent.parent

ORIGINAL_PATH = BASE_DIR / "original" / "model"
ALTERED_PATH = BASE_DIR / "altered" / "model"
RESULTS_DIR = BASE_DIR / "results"


def compute_sha256(file_path: Path) -> str:
    """Calcule une empreinte SHA-256 par blocs de 1 Mio."""

    sha256 = hashlib.sha256()

    with file_path.open("rb") as file:
        while chunk := file.read(1024 * 1024):
            sha256.update(chunk)

    return sha256.hexdigest()


def list_files(directory: Path) -> set[Path]:
    """Recense les chemins relatifs des fichiers d'un dossier."""

    if not directory.is_dir():
        raise FileNotFoundError(
            f"Dossier introuvable : {directory}"
        )

    return {
        file.relative_to(directory)
        for file in directory.rglob("*")
        if file.is_file()
    }


def compare_hashes(
    original_path: Path,
    altered_path: Path
) -> dict:
    """Compare les fichiers et leurs empreintes SHA-256."""

    if original_path.resolve() == altered_path.resolve():
        raise ValueError(
            "Les deux dossiers comparés doivent être différents."
        )

    original_files = list_files(original_path)
    altered_files = list_files(altered_path)

    modified_files = []
    results = []

    added_files = altered_files - original_files
    missing_files = original_files - altered_files

    print("========== COMPARAISON SHA-256 ==========")

    for filename in sorted(original_files & altered_files):

        original_hash = compute_sha256(
            original_path / filename
        )

        altered_hash = compute_sha256(
            altered_path / filename
        )

        identical = original_hash == altered_hash

        if not identical:
            modified_files.append(filename.as_posix())

        print(f"\nFichier : {filename}")
        print(f"SHA-256 original : {original_hash}")
        print(f"SHA-256 altéré : {altered_hash}")
        print(f"Identiques : {'Oui' if identical else 'Non'}")

        results.append({
            "filename": filename.as_posix(),
            "original_hash": original_hash,
            "altered_hash": altered_hash,
            "identical": identical,
        })

    only_tokenizer_modified = (
        modified_files == ["tokenizer.json"]
        and not added_files
        and not missing_files
    )

    summary = {
        "files": results,
        "modified_files": modified_files,
        "added_files": sorted(
            file.as_posix() for file in added_files
        ),
        "missing_files": sorted(
            file.as_posix() for file in missing_files
        ),
        "only_tokenizer_modified": only_tokenizer_modified,
    }

    print("\n========== SYNTHESE ==========")
    print(f"Fichiers comparés : {len(results)}")
    print(f"Fichiers modifiés : {modified_files}")
    print(f"Fichiers ajoutés : {summary['added_files']}")
    print(f"Fichiers supprimés : {summary['missing_files']}")
    print(
        "Seul le tokenizer a été modifié : "
        f"{only_tokenizer_modified}"
    )

    return summary


def main():
    parser = argparse.ArgumentParser(
        description="Comparaison SHA-256 de deux modèles."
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
        "--output",
        type=Path,
        default=RESULTS_DIR / "hash_comparison_reproduced.json"
    )

    args = parser.parse_args()

    results = compare_hashes(
        args.original_dir,
        args.altered_dir
    )

    args.output.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    with args.output.open("w", encoding="utf-8") as file:
        json.dump(results, file, indent=4)

    print(f"\nRésultats sauvegardés : {args.output}")


if __name__ == "__main__":
    main()
