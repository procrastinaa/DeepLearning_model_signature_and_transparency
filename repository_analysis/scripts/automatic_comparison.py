
"""Analyse de la couverture des manifestes OMS et contrôle
ciblé des empreintes SHA-256 de modèles Hugging Face.

Ce script ne vérifie pas l'authenticité cryptographique
des signatures OMS ni les preuves d'inclusion Rekor.
"""

import argparse
import hashlib
from pathlib import Path

from huggingface_hub import HfApi
from read_signature import read_manifest


BASE_DIR = Path(__file__).resolve().parent.parent
MANIFEST_DIR = BASE_DIR / "manifests"

api = HfApi()


# Dépôts et révisions utilisés dans l'expérimentation.
REPOSITORIES = [
    {
        "name": "Guardian",
        "repo_id": "ibm-granite/granite-guardian-4.1-8b",
        "revision": "ab01ccca5dcfb80246369a086a4a87a29198f5af",
        "signature": MANIFEST_DIR / "model.sig",
        "subfolder": "",
        "files_to_verify": ["tokenizer.json"],
    },
    {
        "name": "Switch",
        "repo_id": "ibm-granite/granite-switch-4.1-3b-preview",
        "revision": "daf8e650d23e5f3574ec2cb1cc6e346a2f90d116",
        "signature": MANIFEST_DIR / "model_2.sig",
        "subfolder": "",
        "files_to_verify": ["config.json", "tokenizer.json"],
    },
    {
        "name": "RAG LoRA",
        "repo_id": "ibm-granite/granitelib-rag-r1.0",
        "revision": "167c451abc01c140c1059ed88d4bb39db9533ae9",
        "signature": MANIFEST_DIR / "model_3.sig",
        "subfolder": "answerability/granite-4.1-8b/lora/",
        "files_to_verify": [],
    },
]


def compute_sha256(file_path: Path) -> str:
    """Calcule l'empreinte SHA-256 d'un fichier par blocs de 1 Mio."""

    sha256 = hashlib.sha256()

    with file_path.open("rb") as file:
        for block in iter(lambda: file.read(1024 * 1024), b""):
            sha256.update(block)

    return sha256.hexdigest()


def compare_manifest_to_hf(
    repo_id: str,
    revision: str,
    signature_path: Path,
    subfolder: str = "",
) -> bool:
    """Compare les ressources déclarées dans un manifeste OMS
    aux fichiers présents à une révision Hugging Face précise.

    Les exclusions sont comparées par égalité exacte des chemins.
    """

    files_hf = api.list_repo_files(
        repo_id=repo_id,
        revision=revision,
    )

    # Ramène les chemins au périmètre local du manifeste.
    if subfolder:
        prefix = subfolder.rstrip("/") + "/"

        repository_files = {
            filename.removeprefix(prefix)
            for filename in files_hf
            if filename.startswith(prefix)
        }
    else:
        repository_files = set(files_hf)

    manifest = read_manifest(signature_path)

    manifest_files = {
        resource["name"]
        for resource in manifest["predicate"]["resources"]
    }

    ignored_paths = set(
        manifest["predicate"]["serialization"]["ignore_paths"]
    )

    # Comparaison ensembliste.
    common_files = repository_files & manifest_files

    uncovered_files = repository_files - manifest_files

    missing_files = manifest_files - repository_files

    expected_exclusions = uncovered_files & ignored_paths

    unexpected_files = uncovered_files - ignored_paths

    # Calcul des taux de couverture.
    eligible_files = repository_files - ignored_paths

    raw_coverage = (
        len(common_files) / len(repository_files) * 100
        if repository_files
        else None
    )

    adjusted_coverage = (
        len(eligible_files & manifest_files) / len(eligible_files) * 100
        if eligible_files
        else None
    )

    print("\n========== ANALYSE DU MANIFESTE OMS ==========")

    print(f"Modèle : {repo_id}")
    print(f"Révision : {revision}")
    print(f"Périmètre : {subfolder or 'Dépôt complet'}")

    print(f"\nFichiers présents : {len(repository_files)}")
    print(f"Ressources référencées : {len(manifest_files)}")
    print(f"Fichiers communs : {len(common_files)}")
    print(f"Fichiers non référencés : {len(uncovered_files)}")
    print(f"Ressources absentes : {len(missing_files)}")

    print(f"\nExclusions déclarées : {sorted(ignored_paths)}")
    print(f"Exclusions attendues : {sorted(expected_exclusions)}")
    print(f"Fichiers non référencés inattendus : {sorted(unexpected_files)}")
    print(f"Ressources référencées mais absentes : {sorted(missing_files)}")

    if raw_coverage is not None:
        print(f"\nCouverture brute : {raw_coverage:.2f} %")
    else:
        print("\nCouverture brute : N/A")

    if adjusted_coverage is not None:
        print(f"Couverture hors exclusions : {adjusted_coverage:.2f} %")
    else:
        print("Couverture hors exclusions : N/A")

    consistent = not unexpected_files and not missing_files

    if consistent:
        print("\nLe périmètre déclaré du manifeste est cohérent.")
    else:
        print("\nLe périmètre déclaré du manifeste est incohérent.")

    return consistent


def verify_file_hash(
    repo_id: str,
    revision: str,
    signature_path: Path,
    filename: str,
    subfolder: str = "",
) -> bool:
    """Compare l'empreinte SHA-256 d'un fichier distant
    à celle déclarée dans le manifeste OMS.
    """

    manifest = read_manifest(signature_path)

    resource = next(
        (
            resource
            for resource in manifest["predicate"]["resources"]
            if resource["name"] == filename
        ),
        None,
    )

    if resource is None:
        print(f"Le fichier {filename} est absent du manifeste.")
        return False

    if resource["algorithm"] != "sha256":
        raise ValueError("Algorithme de hachage non pris en charge.")

    expected_hash = resource["digest"]

    # Le chemin distant peut inclure un sous-dossier,
    # contrairement au chemin relatif du manifeste.
    remote_filename = (
        f"{subfolder.rstrip('/')}/{filename}"
        if subfolder
        else filename
    )

    file_path = Path(
        api.hf_hub_download(
            repo_id=repo_id,
            filename=remote_filename,
            revision=revision,
        )
    )

    computed_hash = compute_sha256(file_path)

    identical = computed_hash == expected_hash

    print("\n========== VERIFICATION SHA-256 ==========")

    print(f"Modèle : {repo_id}")
    print(f"Révision : {revision}")
    print(f"Fichier : {remote_filename}")
    print(f"Empreinte attendue : {expected_hash}")
    print(f"Empreinte calculée : {computed_hash}")
    print(f"Empreintes identiques : {'Oui' if identical else 'Non'}")

    return identical


def main():
    """Exécute les contrôles sélectionnés."""

    parser = argparse.ArgumentParser(
        description="Analyse des manifestes OMS des dépôts étudiés."
    )

    parser.add_argument(
        "--mode",
        choices=["coverage", "hashes", "all"],
        default="all",
        help="Type de contrôle à effectuer.",
    )

    args = parser.parse_args()

    coverage_results = []
    hash_results = []

    for repository in REPOSITORIES:

        if args.mode in ("coverage", "all"):

            result = compare_manifest_to_hf(
                repository["repo_id"],
                repository["revision"],
                repository["signature"],
                repository["subfolder"],
            )

            coverage_results.append(
                (repository["name"], result)
            )

        if args.mode in ("hashes", "all"):

            for filename in repository["files_to_verify"]:

                result = verify_file_hash(
                    repository["repo_id"],
                    repository["revision"],
                    repository["signature"],
                    filename,
                    repository["subfolder"],
                )

                hash_results.append(
                    (repository["name"], filename, result)
                )

    print("\n========== SYNTHESE ==========")

    for name, result in coverage_results:
        print(
            f"{name} : périmètre "
            f"{'cohérent' if result else 'incohérent'}"
        )

    for name, filename, result in hash_results:
        print(
            f"{name} - {filename} : "
            f"{'conforme' if result else 'non conforme'}"
        )


if __name__ == "__main__":
    main()
