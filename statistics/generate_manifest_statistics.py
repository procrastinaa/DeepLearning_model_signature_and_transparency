"""Croise l'inventaire du bloc 1, les bundles OMS et les empreintes observées.
Aucune requête réseau ni validation cryptographique du bundle.
"""
import argparse
import base64
import csv
import hashlib
import json
from collections import Counter
from pathlib import Path
import re

ROOT_DIR = Path(__file__).resolve().parent.parent

BUNDLES = {
    'Guardian': 'model.sig',
    'Switch': 'model_2.sig',
    'RAG — LoRA': 'model_3.sig',
}


def read_csv(path):
    with path.open(encoding='utf-8', newline='') as f:
        return list(csv.DictReader(f))


def write_csv(path, rows):
    with path.open('w', encoding='utf-8', newline='') as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)


def pct(n, d):
    return round(100*n/d, 6) if d else ''


def read_manifest(path):
    raw = path.read_bytes()
    bundle = json.loads(raw)
    manifest = json.loads(base64.b64decode(bundle['dsseEnvelope']['payload'], validate=True))
    predicate = manifest['predicate']
    ser = predicate['serialization']
    if ser['method'] != 'files' or ser['hash_type'] != 'sha256':
        raise ValueError(f'Sérialisation non prise en charge : {path}')
    resources = {}
    for r in predicate['resources']:
        name = r['name']
        if name in resources or r['algorithm'] != 'sha256' or not re.fullmatch('[0-9a-f]{64}', r['digest']):
            raise ValueError(f'Ressource dupliquée ou empreinte non prise en charge : {name}')
        resources[name] = r['digest']
    return resources, set(ser['ignore_paths']), hashlib.sha256(raw).hexdigest()


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        '--inventory',
        type=Path,
        default=ROOT_DIR / "statistics" / "inventory" / "repository_inventory.csv"
    )

    p.add_argument(
        '--signatures',
        type=Path,
        default=ROOT_DIR / "repository_analysis" / "manifests"
    )

    p.add_argument(
        '--hashes',
        type=Path,
        default=ROOT_DIR / "statistics" / "remote_hash_observations.csv"
    )

    p.add_argument(
        '--output',
        type=Path,
        default=ROOT_DIR / "statistics" / "manifest"
    )
    args = p.parse_args()
    inventory = read_csv(args.inventory)
    inventory = [r for r in inventory if r['scope_type'] == 'principal']
    detail, summaries, categories, checks = [], [], [], []
    manifests = {}
    if set(r['scope'] for r in inventory) != set(BUNDLES):
        raise ValueError('Périmètres principaux inattendus dans l’inventaire')
    for scope, filename in BUNDLES.items():
        rows = [r for r in inventory if r['scope'] == scope]
        by_path = {r['relative_path']: r for r in rows}
        if len(by_path) != len(rows) or len({(r['repo_id'], r['revision'], r['subfolder']) for r in rows}) != 1:
            raise ValueError(f'Inventaire incohérent : {scope}')
        a = set(by_path)
        resources, ignores, bundle_hash = read_manifest(args.signatures / filename)
        b = set(resources)
        # Comparaison par égalité exacte des chemins, comme dans le script initial.
        # Ce n'est pas une implémentation générale de la sémantique OMS.
        i = a & ignores
        expected_exclusions = (a-b) & i
        unexpected = (a-b)-i
        absent = b-a
        meta = {k: rows[0][k] for k in ('repo_id', 'revision', 'scope', 'subfolder')}
        meta.update(bundle_file=filename, bundle_sha256=bundle_hash)
        manifests[scope] = (meta, resources)
        counts = Counter()
        for path in sorted(a | b):
            present, referenced, ignored = path in a, path in b, path in ignores
            status = ('missing_resource' if not present else 'referenced' if referenced else 'expected_exclusion' if ignored else 'unexpected_unreferenced')
            category = by_path[path]['category'] if present else ''
            detail.append(dict(**meta, relative_path=path, category=category, present=present,
                               referenced=referenced, exact_ignore_match=ignored, status=status,
                               manifest_sha256=resources.get(path, '')))
            if present:
                counts[category, 'total'] += 1
                counts[category, status] += 1
        summaries.append(dict(**meta, present_count=len(a), manifest_count=len(b), common_count=len(a&b),
                              unreferenced_count=len(a-b), declared_ignore_count=len(ignores),
                              declared_ignore_paths=json.dumps(sorted(ignores), ensure_ascii=False),
                              present_ignore_count=len(i), expected_exclusion_count=len(expected_exclusions),
                              unexpected_unreferenced_count=len(unexpected), missing_resource_count=len(absent),
                              coverage_raw_pct=pct(len(a&b), len(a)),
                              coverage_excluding_ignored_pct=pct(len((a-i)&b), len(a-i))))
        for cat in sorted({r['category'] for r in rows}):
            total = counts[cat, 'total']
            ref = counts[cat, 'referenced']
            categories.append(dict(**meta, category=cat, present_count=total, referenced_count=ref,
                                   expected_exclusion_count=counts[cat, 'expected_exclusion'],
                                   unexpected_unreferenced_count=counts[cat, 'unexpected_unreferenced'],
                                   coverage_raw_pct=pct(ref, total)))
    seen = set()
    for row in read_csv(args.hashes):
        scope, path = row['scope'], row['relative_path']
        meta, resources = manifests[scope]
        if (scope, path) in seen:
            raise ValueError(f'Observation dupliquée : {scope}/{path}')
        seen.add((scope, path))
        if any(row[k] != meta[k] for k in ('repo_id', 'revision')) or (scope, path) not in {(r['scope'], r['relative_path']) for r in inventory}:
            raise ValueError(f'Observation hors périmètre : {scope}/{path}')
        if row['expected_sha256'] != resources.get(path):
            raise ValueError(f'Empreinte attendue différente du manifeste : {scope}/{path}')
        if not re.fullmatch('[0-9a-f]{64}', row['computed_sha256']):
            raise ValueError(f'Empreinte calculée mal formée : {scope}/{path}')
        checks.append(dict(**row, bundle_sha256=meta['bundle_sha256'],
                           match=row['computed_sha256'] == row['expected_sha256']))
    if not checks:
        raise ValueError('Aucune observation SHA-256')
    args.output.mkdir(parents=True, exist_ok=True)
    for filename, rows in [('manifest_coverage.csv', detail), ('manifest_summary.csv', summaries),
                           ('coverage_by_category.csv', categories), ('remote_hash_verification.csv', checks)]:
        write_csv(args.output / filename, rows)
    import matplotlib.pyplot as plt
    fig, ax = plt.subplots(figsize=(8, 4.5))
    labels = [s['scope'] for s in summaries]
    left = [0]*len(labels)
    for key, label in [('common_count','Référencés'), ('expected_exclusion_count','Exclusions attendues'),
                       ('unexpected_unreferenced_count','Non référencés inattendus')]:
        values = [100*s[key]/s['present_count'] for s in summaries]
        bars = ax.barh(labels, values, left=left, label=label)
        for bar, s, value in zip(bars, summaries, values):
            if value >= 5:
                ax.text(bar.get_x()+bar.get_width()/2, bar.get_y()+bar.get_height()/2,
                        str(s[key]), ha='center', va='center')
        left = [x+y for x,y in zip(left, values)]
    ax.set_xlim(0,100)
    ax.set_xlabel('Part des fichiers présents (%) ; chiffres dans les barres : effectifs')
    ax.set_title('Couverture déclarative des manifestes OMS')
    ax.invert_yaxis()
    ax.legend(loc='upper center', bbox_to_anchor=(.5,-.22), ncol=2)
    fig.tight_layout()
    fig.savefig(args.output/'manifest_coverage.png', dpi=200, bbox_inches='tight')
    plt.close(fig)
    for s in summaries:
        print(f"{s['scope']} : {s['common_count']}/{s['present_count']} référencés ; "
              f"couverture brute {s['coverage_raw_pct']:.2f} % ; "
              f"hors exclusions {s['coverage_excluding_ignored_pct']:.2f} % ; "
              f"inattendus {s['unexpected_unreferenced_count']} ; absents {s['missing_resource_count']}")
    print(f"Empreintes conformes : {sum(r['match'] for r in checks)}/{len(checks)} (contrôles ciblés)")
    print(f'Résultats : {args.output}')


if __name__ == '__main__':
    main()
