"""Tirage aléatoire de dépôts dans un instantané public du Hub.

La révision de la base de sondage est figée. Seule la colonne id du
Parquet est lue, sans téléchargement de poids. Les IDs sont dédupliqués.
"""
import argparse
import json
import random
from datetime import datetime, timezone
from pathlib import Path

import pyarrow.compute as pc
import pyarrow.parquet as pq
from huggingface_hub import HfApi, HfFileSystem

FRAME_REPO = "cfahlgren1/hub-stats"
FRAME_FILE = "models.parquet"
DEFAULT_OUTPUT = Path(__file__).resolve().parents[1] / "results" / "sample.json"


def draw_sample(ids, n, seed):
    """Tire des indices distincts dans la liste des IDs uniques."""
    unique = pc.unique(pc.drop_null(ids))
    if n > len(unique) or n < 1:
        raise ValueError("Taille d'échantillon incompatible avec la base.")
    indexes = random.Random(seed).sample(range(len(unique)), n)
    return [unique[i].as_py() for i in indexes], len(unique)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--size", type=int, default=1500)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--revision", default="main", help="Révision de la base de sondage.")
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()
    if args.output.exists():
        raise FileExistsError(f"Échantillon déjà archivé : {args.output}")
    if args.size < 1:
        parser.error("--size doit être positif")
    api = HfApi()
    info = api.dataset_info(FRAME_REPO, revision=args.revision)
    revision = info.sha
    if not revision:
        raise RuntimeError("Révision de l'instantané introuvable.")
    print(f"Base de sondage : {FRAME_REPO}@{revision}", flush=True)
    fs = HfFileSystem()
    path = f"datasets/{FRAME_REPO}@{revision}/{FRAME_FILE}"
    with fs.open(path, "rb", block_size=1024 * 1024, cache_type="none") as source:
        parquet = pq.ParquetFile(source)
        if "id" not in parquet.schema_arrow.names:
            raise RuntimeError("Colonne id absente de la base de sondage.")
        total_rows = parquet.metadata.num_rows
        print(f"Lignes de l'instantané : {total_rows}", flush=True)
        ids = parquet.read(columns=["id"], use_threads=False).column("id")
    sample, population = draw_sample(ids, args.size, args.seed)
    result = {
        "frame_repo": FRAME_REPO,
        "frame_file": FRAME_FILE,
        "frame_revision": revision,
        "frame_rows": total_rows,
        "frame_unique_nonnull_ids": population,
        "sample_size": len(sample),
        "seed": args.seed,
        "sampling_method": "simple random sampling without replacement of distinct nonnull repository IDs in pinned snapshot; first-occurrence order",
        "sampling_date": datetime.now(timezone.utc).isoformat(),
        "repositories": sample,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("x", encoding="utf-8") as out:
        json.dump(result, out, ensure_ascii=False, indent=2)
    print(f"Dépôts distincts dans la base : {population}")
    print(f"Dépôts tirés : {len(sample)}")
    print(f"Échantillon sauvegardé : {args.output}")


if __name__ == "__main__":
    main()
