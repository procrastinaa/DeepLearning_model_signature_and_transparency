"""Transforme l'inventaire brut Hugging Face en CSV et graphique descriptifs."""
import argparse
import csv
import json
import matplotlib.pyplot as plt
from collections import Counter
from pathlib import Path, PurePosixPath

ROOT_DIR = Path(__file__).resolve().parent.parent

CATEGORIES = (
    'Poids du modèle', 'Poids d’adaptateurs', 'Index des poids',
    'Index des adaptateurs', 'Configuration du modèle',
    'Configuration d’adaptateurs', 'Configuration des entrées/sorties',
    'Ressources du tokenizer', 'Configuration du tokenizer',
    'Prétraitement des entrées', 'Code d’accompagnement',
    'Métadonnées de construction', 'Signature cryptographique',
    'Documentation', 'Gestion du dépôt', 'Autres ressources',
)


def classify(path):
    name = PurePosixPath(path).name
    if name in {'.gitattributes', '.gitignore'}:
        return CATEGORIES[14]
    if name in {'README.md', 'BUILD.md', 'LICENSE'}:
        return CATEGORIES[13]
    if name == 'model.sig':
        return CATEGORIES[12]
    if name == 'compose_report.json':
        return CATEGORIES[11]
    if name.endswith(('.py', '.sh')):
        return CATEGORIES[10]
    if name == 'chat_template.jinja':
        return CATEGORIES[9]
    if name in {'tokenizer_config.json', 'special_tokens_map.json'}:
        return CATEGORIES[8]
    if name in {'tokenizer.json', 'vocab.json', 'vocab.txt', 'merges.txt'}:
        return CATEGORIES[7]
    if name == 'io.yaml':
        return CATEGORIES[6]
    if name == 'adapter_config.json':
        return CATEGORIES[5]
    if name in {'config.json', 'generation_config.json'}:
        return CATEGORIES[4]
    if name == 'adapter_index.json':
        return CATEGORIES[3]
    if name == 'model.safetensors.index.json':
        return CATEGORIES[2]
    if name == 'adapter_model.safetensors':
        return CATEGORIES[1]
    if name.endswith('.safetensors') or name == 'pytorch_model.bin':
        return CATEGORIES[0]
    return CATEGORIES[15]

def write_csv(path, rows):
    with path.open('w', encoding='utf-8', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        '--input',
        type=Path,
        default=ROOT_DIR / "repository_analysis" / "results" / "inventory_raw.json"
    )

    parser.add_argument(
        '--output',
        type=Path,
        default=ROOT_DIR / "statistics" / "inventory"
    )
    args = parser.parse_args()
    raw = json.loads(args.input.read_text(encoding='utf-8'))
    rows, summary = [], []
    for repo in raw['repositories']:
        primary = repo['files']
        if len(primary) != repo['file_count']:
            raise ValueError(f"Nombre incohérent : {repo['name']}")
        scopes = [(repo['name'] + (' — LoRA' if repo['subfolder'] else ''),
                   'principal', repo['subfolder'], primary)]
        if 'root_files' in repo:
            scopes.append((repo['name'] + ' — Racine', 'complementaire', '', repo['root_files']))
        for label, scope_type, subfolder, paths in scopes:
            if not paths or len(paths) != len(set(paths)):
                raise ValueError(f'Inventaire vide ou doublons : {label}')
            if subfolder and not all(p.startswith(subfolder) for p in paths):
                raise ValueError(f'Chemin hors périmètre : {label}')
            if scope_type == 'complementaire' and any('/' in p for p in paths):
                raise ValueError(f'Chemin hors racine : {label}')
            meta = dict(collection_date=raw['collection_date'], repo_id=repo['repo_id'],
                        revision=repo['revision'], scope=label, scope_type=scope_type,
                        subfolder=subfolder)
            counts = Counter()
            for path in sorted(paths):
                category = classify(path)
                counts[category] += 1
                rows.append(dict(**meta, path=path, relative_path=path.removeprefix(subfolder), category=category))
            for category in CATEGORIES:
                summary.append(dict(**meta, category=category, file_count=counts[category],
                                    scope_total=len(paths), percentage=round(100*counts[category]/len(paths), 6)))
    args.output.mkdir(parents=True, exist_ok=True)
    write_csv(args.output / 'repository_inventory.csv', rows)
    write_csv(args.output / 'repository_summary.csv', summary)
    unknown = [r['path'] for r in rows if r['category'] == CATEGORIES[-1]]
    print(f'{len(rows)} fichiers classés, dont {len(unknown)} à examiner manuellement : {unknown}')

    
    labels = list(dict.fromkeys(r['scope'] for r in summary))
    cats = [c for c in CATEGORIES if any(r['category'] == c and r['file_count'] for r in summary)]
    lookup = {(r['scope'], r['category']): r['file_count'] for r in summary}
    fig, ax = plt.subplots(figsize=(11, 8))
    width = .8 / len(labels)
    for i, label in enumerate(labels):
        y = [j - .4 + width*(i+.5) for j in range(len(cats))]
        ax.barh(y, [lookup[label, c] for c in cats], height=width, label=label)
    ax.set_yticks(range(len(cats)), cats)
    ax.invert_yaxis()
    ax.set_xlabel('Nombre de fichiers')
    ax.set_title('Composition des périmètres étudiés sur Hugging Face')
    ax.set_xticks(range(0, max(lookup.values())+1, 2))
    ax.grid(axis='x', alpha=.2)
    ax.set_axisbelow(True)
    ax.legend(loc='lower right')
    fig.text(.02, .015, 'RAG — Racine : inventaire complémentaire, hors périmètre LoRA. Source : inventory_raw.json.', fontsize=9)
    fig.tight_layout(rect=(0, .045, 1, 1))
    fig.savefig(args.output / 'repository_composition.png', dpi=200, bbox_inches='tight')
    plt.close(fig)
    print(f'Résultats : {args.output}')

if __name__ == '__main__':
    main()
