
import argparse
import base64
import csv
import json
import re
from pathlib import Path


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def write_csv(path, rows):
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def require(condition, message):
    if not condition:
        raise ValueError(message)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--experiment", type=Path, default=Path(__file__).resolve().parent.parent / "experimentation_tokenizer")
    parser.add_argument("--hash-file", type=Path, default=None)
    parser.add_argument("--observations", type=Path, default=Path(__file__).resolve().parent / "oms_verification_observations.csv")
    parser.add_argument("--output", type=Path, default=Path(__file__).resolve().parent / "integrity")
    args = parser.parse_args()
    exp = args.experiment
    data = read_json(args.hash_file or exp / "results" / "hash_comparison.json")
    bundle = read_json(exp / "original" / "model" / "model.sig")
    manifest = json.loads(base64.b64decode(bundle["dsseEnvelope"]["payload"], validate=True))
    predicate = manifest["predicate"]
    resources = {r["name"]: r["digest"] for r in predicate["resources"]}
    require(len(resources) == len(predicate["resources"]), "Duplicate manifest resources")
    require(all(r["algorithm"] == "sha256" for r in predicate["resources"]), "Unexpected digest algorithm")
    ignores = set(predicate["serialization"]["ignore_paths"])
    rows = []
    seen = set()
    for item in sorted(data["files"], key=lambda x: x["filename"]):
        name = item["filename"]
        require(name not in seen, f"Duplicate file: {name}")
        seen.add(name)
        old, new = item["original_hash"], item["altered_hash"]
        require(all(re.fullmatch(r"[0-9a-f]{64}", h) for h in (old, new)), f"Invalid SHA-256: {name}")
        identical = old == new
        require(identical == item["identical"], f"Inconsistent comparison: {name}")
        expected = resources.get(name)
        rows.append({"filename": name, "referenced_in_manifest": expected is not None,
                     "declared_exclusion_exact": name in ignores,
                     "manifest_sha256": expected or "", "original_sha256": old,
                     "altered_sha256": new, "identical": identical,
                     "original_matches_manifest": old == expected if expected is not None else "NA",
                     "altered_matches_manifest": new == expected if expected is not None else "NA"})
    require(set(resources) <= seen, "Manifest resource missing from comparison")
    modified = sorted(r["filename"] for r in rows if not r["identical"])
    require(modified == sorted(data["modified_files"]), "Inconsistent list of modified files")
    only_tokenizer = modified == ["tokenizer.json"] and not data["added_files"] and not data["missing_files"]
    require(only_tokenizer == data["only_tokenizer_modified"], "Inconsistent summary")

    old_tok = read_json(exp / "original" / "model" / "tokenizer.json")
    new_tok = read_json(exp / "altered" / "model" / "tokenizer.json")
    a, b = old_tok["model"]["vocab"], new_tok["model"]["vocab"]
    require(isinstance(a, dict) and isinstance(b, dict), "Expected a dictionary vocabulary")
    require(a.keys() == b.keys(), "Vocabulary entries added or removed")
    changed = sorted(k for k in a if a[k] != b[k])
    require(changed == ["bad", "good"], f"Unexpected changed tokens: {changed}")
    tokens = [{"token": k, "original_id": a[k], "altered_id": b[k], "changed": a[k] != b[k]} for k in ("good", "bad")]
    require(a["good"] == b["bad"] and a["bad"] == b["good"], "Not a permutation")
    for k in changed:
        b[k] = a[k]
    require(old_tok == new_tok, "Other semantic JSON differences detected")

    with args.observations.open(encoding="utf-8", newline="") as f:
        observations = list(csv.DictReader(f))
    require(len(observations) == 2, "Expected two recorded OMS observations")
    require({r["variant"]: r["verification_result"] for r in observations} == {"original": "success", "altered": "failure"}, "Unexpected recorded OMS outcomes")
    args.output.mkdir(parents=True, exist_ok=True)
    write_csv(args.output / "local_hash_comparison.csv", rows)
    write_csv(args.output / "tokenizer_comparison.csv", tokens)
    write_csv(args.output / "oms_verification_results.csv", observations)
    summary = {"compared_files": len(rows), "identical_files": len(rows)-len(modified),
               "modified_files": len(modified), "added_files": len(data["added_files"]),
               "missing_files": len(data["missing_files"]), "manifest_resources": len(resources),
               "original_manifest_matches": sum(r["original_matches_manifest"] is True for r in rows),
               "altered_manifest_matches": sum(r["altered_matches_manifest"] is True for r in rows),
               "changed_token_ids": len(changed), "only_tokenizer_modified": only_tokenizer,
               "rekor_entries_in_bundle": len(bundle["verificationMaterial"].get("tlogEntries", []))}
    print(json.dumps(summary, indent=2))
    print(f"CSV files saved in {args.output}")
    print("OMS outcomes are recorded observations, not new cryptographic verifications.")


if __name__ == "__main__":
    main()
