"""Recollecte les inventaires HF aux revisions de l'experience 11.1.

Compare aussi les bundles OMS locaux aux fichiers distants a ces revisions.
Ce controle de provenance n'est pas une verification cryptographique OMS.
"""
import argparse
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

from automatic_comparison import REPOSITORIES, api

BASE_DIR = Path(__file__).resolve().parent.parent
RESULTS_DIR = BASE_DIR / "results"


def collect_inventory():
    """Collecte uniquement les chemins et effectifs des perimetres retenus."""
    repositories = []
    provenance = []
    for repo in REPOSITORIES:
        repo_id, revision = repo["repo_id"], repo["revision"]
        prefix = repo["subfolder"].rstrip("/") + "/" if repo["subfolder"] else ""
        paths = sorted(api.list_repo_files(repo_id=repo_id, revision=revision))
        primary = [p for p in paths if p.startswith(prefix)] if prefix else paths
        if not primary or len(paths) != len(set(paths)):
            raise ValueError(f"Inventaire vide ou doublons : {repo_id}")
        name = "RAG" if prefix else repo["name"]
        entry = dict(name=name, repo_id=repo_id, revision=revision,
                     subfolder=prefix, file_count=len(primary), files=primary)
        if prefix:
            root = [p for p in paths if "/" not in p]
            entry.update(root_files=root, root_file_count=len(root))
        repositories.append(entry)
        print(f"{name} : {len(primary)} fichiers principaux"
              + (f" ; {len(root)} fichiers racine" if prefix else ""))

        # Le nom distant est model.sig pour les trois depots ; les noms
        # locaux model_2.sig et model_3.sig evitent les collisions.
        remote_name = prefix + "model.sig"
        local_path = Path(repo["signature"])
        local_bytes = local_path.read_bytes()
        if remote_name not in paths:
            remote_hash, identical = None, False
        else:
            remote_path = Path(api.hf_hub_download(
                repo_id=repo_id, revision=revision, filename=remote_name,
                force_download=True))
            remote_bytes = remote_path.read_bytes()
            remote_hash = hashlib.sha256(remote_bytes).hexdigest()
            identical = local_bytes == remote_bytes
        provenance.append(dict(repo_id=repo_id, revision=revision,
                               remote_path=remote_name, local_file=local_path.name,
                               local_sha256=hashlib.sha256(local_bytes).hexdigest(),
                               remote_sha256=remote_hash, identical=identical))
        print(f"  Signature locale identique au fichier distant : {'Oui' if identical else 'Non'}")
    return dict(collection_date=datetime.now(timezone.utc).isoformat(),
                repositories=repositories), provenance


def inventory_differences(reference, collected):
    """Compare les ensembles de chemins, indépendamment de la date et de l'ordre."""
    def scopes(raw):
        result = {}
        for repo in raw["repositories"]:
            key = (repo["repo_id"], repo["revision"], repo["subfolder"])
            result[key] = set(repo["files"])
            if "root_files" in repo:
                result[key + ("root",)] = set(repo["root_files"])
        return result
    old, new = scopes(reference), scopes(collected)
    differences = []
    for key in sorted(old.keys() | new.keys()):
        a, b = old.get(key, set()), new.get(key, set())
        if key not in old or key not in new or a != b:
            differences.append(dict(scope=list(key), added=sorted(b-a), removed=sorted(a-b)))
    return differences


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reference", type=Path, default=RESULTS_DIR / "inventory_raw.json")
    parser.add_argument("--output", type=Path, default=RESULTS_DIR / "inventory_reproduced.json")
    parser.add_argument("--provenance", type=Path, default=RESULTS_DIR / "signature_provenance.json")
    args = parser.parse_args()
    # Les observations historiques ne sont jamais remplacees.
    paths = [p.resolve() for p in (args.reference, args.output, args.provenance)]
    if len(set(paths)) != 3:
        parser.error("Les trois chemins doivent etre distincts.")
    reference = json.loads(args.reference.read_text(encoding="utf-8"))
    collected, provenance = collect_inventory()
    differences = inventory_differences(reference, collected)
    for path, data in [(args.output, collected), (args.provenance, {
        "collection_date": collected["collection_date"],
        "inventory_matches_reference": not differences,
        "inventory_differences": differences,
        "signatures": provenance,
    })]:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Inventaire identique a la reference : {'Non' if differences else 'Oui'}")
    print(f"Signatures identiques : {sum(p['identical'] for p in provenance)}/{len(provenance)}")
    print(f"Inventaire reproduit : {args.output}")
    print(f"Controle de provenance : {args.provenance}")
    return 1 if differences or not all(p['identical'] for p in provenance) else 0


if __name__ == "__main__":
    raise SystemExit(main())
