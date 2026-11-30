"""Mesure de la présence de signatures OMS et Git sur un échantillon figé.

API Hub pour l'inventaire à une révision précise ; Git partiel (tree:0)
pour l'historique accessible depuis cette révision. Aucun checkout, aucune
vérification de validité des signatures. Résultats JSONL repris sans écrasement.
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import json
import os
import re
import subprocess
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath

from huggingface_hub import HfApi, hf_hub_download

BASE = Path(__file__).resolve().parents[1]
ENDPOINT = "https://huggingface.co"
MAX_SIGNATURE_BYTES = 2 * 1024 * 1024
PREDICATE = "https://model_signing/signature/v1.0"
SCHEMA_VERSION = 1
OID = re.compile(r"[0-9a-f]{40}")


def utc_now():
    return datetime.now(timezone.utc).isoformat()


def retry_api(call):
    """Réessaie les erreurs transitoires ; ne transforme pas un échec en absence."""
    for attempt in range(4):
        try:
            return call()
        except Exception as exc:
            response = getattr(exc, "response", None)
            status = getattr(response, "status_code", None)
            transient = status in (429, 500, 502, 503, 504) or (
                status is None and any(x in type(exc).__name__.lower()
                                       for x in ("timeout", "connect", "network"))
            )
            if not transient or attempt == 3:
                raise
            delay = (60, 120, 300)[attempt] if status == 429 else (3, 10, 30)[attempt]
            if response is not None:
                retry_after = response.headers.get("Retry-After", "")
                if retry_after.isdigit():
                    delay = max(delay, int(retry_after))
            print(f"API {status or 'réseau'} : nouvelle tentative dans {delay} s", flush=True)
            time.sleep(delay)


def error_text(exc):
    # Pas de token ni d'en-tête HTTP dans les données publiées.
    msg = str(exc).replace("\n", " ")[:500]
    token = os.environ.get("HF_TOKEN")
    if token:
        msg = msg.replace(token, "[redacted]")
    msg = re.sub(r"hf_[A-Za-z0-9]{10,}", "[redacted]", msg)
    return f"{type(exc).__name__}: {msg}"


def is_candidate(path):
    name = PurePosixPath(path).name.lower()
    return name.endswith((".sig", ".sigstore", ".sigstore.json", ".bundle.json"))


def is_oms_bundle(data):
    """Reconnaissance structurale minimale OMS v1.0, pas validation de schéma/signature."""
    try:
        bundle = json.loads(data)
        envelope = bundle["dsseEnvelope"]
        statement = json.loads(base64.b64decode(envelope["payload"], validate=True))
        signatures = envelope["signatures"]
        return (
            statement.get("_type") == "https://in-toto.io/Statement/v1"
            and statement.get("predicateType") == PREDICATE
            and isinstance(statement["predicate"]["resources"], list)
            and isinstance(bundle["verificationMaterial"], dict)
            and isinstance(signatures, list)
            and any(isinstance(s, dict) and isinstance(s.get("sig"), str)
                    and bool(base64.b64decode(s["sig"], validate=True)) for s in signatures)
        )
    except (ValueError, TypeError, KeyError, AttributeError, IndexError):
        return False


def scan_oms(api, repo_id, revision):
    entries = retry_api(lambda: list(api.list_repo_tree(
        repo_id, repo_type="model", revision=revision, recursive=True, expand=False
    )))
    files = [item for item in entries if getattr(item, "blob_id", None) is not None]
    candidates = [item for item in files if is_candidate(item.path)]
    checks = []
    for item in candidates:
        record = {"path": item.path, "size": getattr(item, "size", None)}
        try:
            if not isinstance(record["size"], int) or not 0 <= record["size"] <= MAX_SIGNATURE_BYTES:
                raise ValueError("Taille inconnue ou supérieure à la limite de 2 Mio")
            # Seuls les fichiers candidats sont téléchargés, jamais les poids.
            local = retry_api(lambda: hf_hub_download(
                repo_id=repo_id, filename=item.path, repo_type="model", revision=revision,
                endpoint=ENDPOINT, etag_timeout=30
            ))
            with open(local, "rb") as source:
                data = source.read(MAX_SIGNATURE_BYTES + 1)
            if len(data) > MAX_SIGNATURE_BYTES or len(data) != record["size"]:
                raise ValueError("Taille du fichier incompatible avec l'inventaire")
            record["sha256"] = hashlib.sha256(data).hexdigest()
            record["status"] = "oms_v1_detected" if is_oms_bundle(data) else "not_recognized_as_oms_v1"
        except Exception as exc:
            record.update(status="unknown", error=error_text(exc))
        checks.append(record)
    matches = [x["path"] for x in checks if x["status"] == "oms_v1_detected"]
    # Une signature reconnue suffit à établir la présence ; une erreur empêche
    # de conclure à une absence si aucun résultat positif n'a été trouvé.
    unknown = any(x["status"] == "unknown" or (
        PurePosixPath(x["path"]).name.lower() == "model.sig"
        and x["status"] == "not_recognized_as_oms_v1"
    ) for x in checks)
    return {"file_count": len(files), "model_signature_paths": matches,
            "model_signature_candidates": checks,
            "model_signature": "present" if matches else "unknown" if unknown else "not_detected"}


def git_run(args, cwd, timeout, input_data=None):
    env = dict(os.environ, GIT_TERMINAL_PROMPT="0", GIT_LFS_SKIP_SMUDGE="1",
               GIT_NO_LAZY_FETCH="1", GIT_OPTIONAL_LOCKS="0", LC_ALL="C")
    result = subprocess.run(
        ["git", "--no-replace-objects", "-c", "protocol.version=2", "-c", "credential.helper=", *args],
        cwd=cwd, env=env, input=input_data, capture_output=True, timeout=timeout, check=False,
    )
    if result.returncode:
        raise RuntimeError(result.stderr.decode("utf-8", "replace")[-500:])
    return result


def commit_signature_types(raw):
    """Cherche uniquement les en-têtes de signature, jamais le message."""
    headers, separator, _ = raw.partition(b"\n\n")
    if not separator:
        raise ValueError("Objet commit incomplet")
    kinds = set()
    for line in headers.split(b"\n"):
        if not line.startswith((b"gpgsig ", b"gpgsig-sha256 ")):
            continue
        armor = line.split(b" ", 1)[1]
        if armor == b"-----BEGIN PGP SIGNATURE-----" or armor == b"-----BEGIN PGP MESSAGE-----":
            kinds.add("openpgp")
        elif armor == b"-----BEGIN SSH SIGNATURE-----":
            kinds.add("ssh")
        elif armor in (b"-----BEGIN SIGNED MESSAGE-----", b"-----BEGIN CMS-----", b"-----BEGIN PKCS7-----"):
            kinds.add("x509")
        else:
            kinds.add("other")
    return sorted(kinds)


def parse_batch(data, ids):
    """Lit le protocole binaire de cat-file --batch (taille exacte par objet)."""
    offset = 0
    signed = []
    for oid in ids:
        end = data.find(b"\n", offset)
        if end < 0:
            raise ValueError("Réponse cat-file tronquée")
        fields = data[offset:end].split()
        if len(fields) != 3 or fields[0] != oid.encode() or fields[1] != b"commit":
            raise ValueError(f"Objet commit absent ou inattendu : {oid}")
        size = int(fields[2])
        start = end + 1
        stop = start + size
        if size < 0 or data[stop:stop + 1] != b"\n":
            raise ValueError("Objet cat-file tronqué")
        types = commit_signature_types(data[start:stop])
        if types:
            signed.append({"commit_id": oid, "types": types})
        offset = stop + 1
    if offset != len(data):
        raise ValueError("Données supplémentaires dans la réponse cat-file")
    return signed


def scan_git(url, revision, timeout):
    """Récupère les commits ancêtres de la révision, sans tags, arbres ni blobs."""
    with tempfile.TemporaryDirectory(prefix="hf_commit_scan_") as tmp:
        git_run(["init", "--bare", "--quiet"], tmp, timeout)
        git_run(["remote", "add", "origin", url], tmp, timeout)
        git_run(["config", "remote.origin.promisor", "true"], tmp, timeout)
        git_run(["config", "remote.origin.partialclonefilter", "tree:0"], tmp, timeout)
        fetch = git_run(["fetch", "--quiet", "--no-tags", "--no-recurse-submodules",
                         "--filter=tree:0", "origin", revision], tmp, timeout)
        stderr = fetch.stderr.decode("utf-8", "replace").lower()
        if "filtering not recognized" in stderr or "filtering not supported" in stderr:
            raise RuntimeError("Le serveur n'a pas respecté le filtre Git")
        actual = git_run(["rev-parse", "FETCH_HEAD"], tmp, timeout).stdout.decode().strip()
        if actual != revision:
            raise ValueError("Révision Git différente de la révision API")
        shallow = git_run(["rev-parse", "--is-shallow-repository"], tmp, timeout).stdout.strip()
        if shallow != b"false":
            raise ValueError("Historique Git incomplet (shallow)")
        # Contrôle du filtre : aucun contenu de fichier ne doit être stocké.
        objects = git_run(["cat-file", "--batch-all-objects", "--batch-check=%(objecttype)"], tmp, timeout)
        if b"blob" in objects.stdout.splitlines():
            raise ValueError("Des blobs ont été reçus malgré le filtre")
        ids = git_run(["rev-list", revision], tmp, timeout).stdout.decode("ascii").splitlines()
        if not ids or any(not OID.fullmatch(x) for x in ids):
            raise ValueError("Liste des commits invalide")
        signed = []
        # Lots bornés pour limiter la mémoire ; cat-file ne lit que les commits.
        for start in range(0, len(ids), 512):
            batch = ids[start:start + 512]
            data = git_run(["cat-file", "--batch"], tmp, timeout,
                           ("\n".join(batch) + "\n").encode()).stdout
            signed.extend(parse_batch(data, batch))
        gpg_count = sum("openpgp" in item["types"] for item in signed)
        return {"commit_count": len(ids), "signed_commit_count": len(signed),
                "gpg_commit_count": gpg_count, "signed_commits": signed,
                "commit_signature": "present" if signed else "not_detected",
                "gpg_signature": "present" if gpg_count else "not_detected"}


def classify(model, commit):
    if "unknown" in (model, commit):
        return "indeterminate"
    if model == "present" and commit == "present":
        return "both"
    if model == "present":
        return "model_only"
    if commit == "present":
        return "commit_only"
    return "none_detected"


def scan_repository(repo_id, timeout):
    row = {"repo_id": repo_id, "revision": None, "started_at": utc_now(),
           "model_signature": "unknown", "commit_signature": "unknown", "gpg_signature": "unknown",
           "file_count": None, "model_signature_paths": [], "model_signature_candidates": [],
           "commit_count": None, "signed_commit_count": None, "gpg_commit_count": None,
           "signed_commits": [], "errors": {}}
    api = HfApi(endpoint=ENDPOINT)
    try:
        info = retry_api(lambda: api.model_info(repo_id, timeout=30))
        if getattr(info, "private", False):
            raise ValueError("Dépôt non public")
        revision = info.sha
        if not isinstance(revision, str) or not OID.fullmatch(revision):
            raise ValueError("Révision SHA-1 absente ou invalide")
        row["revision"] = revision
        row["gated"] = getattr(info, "gated", None)
    except Exception as exc:
        row["errors"]["revision"] = error_text(exc)
    if row["revision"]:
        try:
            row.update(scan_oms(api, repo_id, row["revision"]))
        except Exception as exc:
            row["errors"]["model_signature"] = error_text(exc)
        try:
            # IDs provenant du Hub ; refuse les chemins/URLs inattendus.
            if not re.fullmatch(r"[A-Za-z0-9_.-]+(?:/[A-Za-z0-9_.-]+)?", repo_id):
                raise ValueError("Identifiant de dépôt inattendu")
            row.update(scan_git(f"{ENDPOINT}/{repo_id}", row["revision"], timeout))
        except Exception as exc:
            row["errors"]["commit_signature"] = error_text(exc)
    row["category"] = classify(row["model_signature"], row["commit_signature"])
    row["finished_at"] = utc_now()
    return row


def load_completed(path, sample_hash, repositories):
    completed = {}
    if not path.exists():
        return completed
    with path.open(encoding="utf-8") as handle:
        for number, line in enumerate(handle, 1):
            try:
                row = json.loads(line)
            except ValueError as exc:
                raise ValueError(f"JSONL invalide à la ligne {number} : ne pas écraser le fichier") from exc
            if row.get("sample_sha256") != sample_hash or row.get("schema_version") != SCHEMA_VERSION:
                raise ValueError("Résultats associés à un autre échantillon ou protocole")
            repo = row["repo_id"]
            if repo not in repositories or repo in completed:
                raise ValueError(f"Dépôt inattendu ou dupliqué : {repo}")
            completed[repo] = row
    return completed


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sample", type=Path, default=BASE / "results" / "sample.json")
    parser.add_argument("--output", type=Path, default=BASE / "results" / "signature_scan.jsonl")
    parser.add_argument("--workers", type=int, default=3)
    parser.add_argument("--git-timeout", type=int, default=120, help="Délai maximal par commande Git, en secondes")
    parser.add_argument("--limit", type=int, help="Traiter au plus N dépôts supplémentaires (diagnostic/reprise)")
    args = parser.parse_args()
    if not 1 <= args.workers <= 6 or args.git_timeout < 1 or (args.limit is not None and args.limit < 1):
        parser.error("Paramètres hors limites")
    raw = args.sample.read_bytes()
    sample = json.loads(raw)
    repos = sample["repositories"]
    if len(repos) != sample["sample_size"] or len(set(repos)) != len(repos):
        raise ValueError("Échantillon incohérent")
    sample_hash = hashlib.sha256(raw).hexdigest()
    completed = load_completed(args.output, sample_hash, set(repos))
    pending = [r for r in repos if r not in completed]
    if args.limit is not None:
        pending = pending[:args.limit]
    args.output.parent.mkdir(parents=True, exist_ok=True)
    print(f"Échantillon : {len(repos)} ; déjà traités : {len(completed)} ; à traiter : {len(pending)}", flush=True)
    with args.output.open("a", encoding="utf-8") as out, ThreadPoolExecutor(max_workers=args.workers) as pool:
        # Petits groupes : évite de soumettre 1500 tâches avant une interruption.
        for start in range(0, len(pending), args.workers):
            group = pending[start:start + args.workers]
            for row in pool.map(lambda repo: scan_repository(repo, args.git_timeout), group):
                row.update(sample_sha256=sample_hash, schema_version=SCHEMA_VERSION)
                out.write(json.dumps(row, ensure_ascii=False) + "\n")
                out.flush()
                os.fsync(out.fileno())
                completed[row["repo_id"]] = row
                print(f"[{len(completed)}/{len(repos)}] {row['repo_id']} | OMS={row['model_signature']} | "
                      f"Git={row['commit_signature']} | GPG={row['gpg_signature']} | commits={row['commit_count']}", flush=True)
                if row["errors"]:
                    print(f"  Erreurs : {row['errors']}", flush=True)
    print(f"Résultats sauvegardés : {args.output} ({len(completed)}/{len(repos)})")


if __name__ == "__main__":
    main()
