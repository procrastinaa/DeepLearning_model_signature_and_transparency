"""Calcule les statistiques du balayage
Les fichiers historiques ne sont jamais modifiés. Les résultats sont écrits
uniquement après validation de la correspondance entre échantillon et collecte
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
from collections import Counter
from pathlib import Path

BASE = Path(__file__).resolve().parents[1]
STATES = ('present', 'not_detected', 'unknown')
CATEGORIES = ('model_only', 'commit_only', 'both', 'none_detected', 'indeterminate')


def require(condition, message):
    if not condition:
        raise ValueError(message)


def category(model, commit):
    if 'unknown' in (model, commit):
        return 'indeterminate'
    if model == commit == 'present':
        return 'both'
    if model == 'present':
        return 'model_only'
    if commit == 'present':
        return 'commit_only'
    return 'none_detected'


def load_validate(sample_path, scan_path):
    sample_bytes = sample_path.read_bytes()
    sample = json.loads(sample_bytes)
    digest = hashlib.sha256(sample_bytes).hexdigest()
    raw_scan = scan_path.read_bytes()
    rows = [json.loads(line) for line in raw_scan.splitlines() if line.strip()]
    ids = sample['repositories']
    require(len(ids) == len(set(ids)) == sample['sample_size'], 'Échantillon invalide')
    scanned = [row['repo_id'] for row in rows]
    require(len(scanned) == len(set(scanned)) and set(scanned) == set(ids),
            'Collecte incomplète, doublons ou dépôts hors échantillon')
    for row in rows:
        name = row['repo_id']
        require(row['sample_sha256'] == digest and row['schema_version'] == 1,
                f'Provenance ou version de schéma incompatible : {name}')
        m, g, p = (row[k] for k in ('model_signature','commit_signature','gpg_signature'))
        require(all(x in STATES for x in (m,g,p)), f'État invalide : {name}')
        require(row['category'] == category(m,g), f'Catégorie incohérente : {name}')
        require(bool(row['model_signature_paths']) == (m == 'present'), f'Chemins OMS incohérents : {name}')
        n, k, a = (row[x] for x in ('commit_count','signed_commit_count','gpg_commit_count'))
        commits = row['signed_commits']
        if g == 'unknown':
            require(n is None and k is None and a is None and p == 'unknown' and not commits,
                    f'Historique indéterminé incohérent : {name}')
        else:
            require(all(type(x) is int for x in (n,k,a)) and 0 <= a <= k <= n and n > 0,
                    f'Effectifs Git invalides : {name}')
            require(len(commits) == len({c['commit_id'] for c in commits}) == k,
                    f'Liste des commits signés incohérente : {name}')
            require(sum('openpgp' in c['types'] for c in commits) == a,
                    f'Effectif OpenPGP incohérent : {name}')
            require(g == ('present' if k else 'not_detected') and p == ('present' if a else 'not_detected'),
                    f'Statut Git incohérent : {name}')
    return sample, rows, digest, hashlib.sha256(raw_scan).hexdigest()


def wilson(k, n):
    """IC bilatéral de Wilson à 95 %, conditionnel aux observations disponibles"""
    if not n:
        return None
    z = 1.959963984540054
    p = k/n
    d = 1+z*z/n
    mid = (p+z*z/(2*n))/d
    h = z*math.sqrt(p*(1-p)/n+z*z/(4*n*n))/d
    return [max(0.,mid-h), min(1.,mid+h)]


def error_kind(message):
    if 'TimeoutExpired' in message:
        return 'timeout'
    if 'Authentication failed' in message:
        return 'authentication'
    return 'other'


def summarize(sample, rows, sample_hash, scan_hash):
    n = len(rows)
    counts = {k: dict(Counter(row[k] for row in rows)) for k in ('category','model_signature','commit_signature','gpg_signature')}
    metrics = []
    for key in ('model_signature','commit_signature','gpg_signature'):
        c = counts[key]
        k, absent, unknown = (c.get(x,0) for x in STATES)
        known = k+absent
        metrics.append(dict(mechanism=key,present=k,not_detected=absent,unknown=unknown,
                            total=n,known=known,observed_fraction=k/n,
                            fraction_known=k/known if known else None,
                            sample_missing_bounds=[k/n,(k+unknown)/n],
                            wilson95_known=wilson(k,known),
                            zero_detection_upper95=(1-0.05**(1/known)) if known and k==0 else None))
    valid = [row for row in rows if row['commit_count'] is not None]
    history = Counter('all_signed' if row['signed_commit_count']==row['commit_count'] else
                      'partially_signed' if row['signed_commit_count'] else 'none_signed' for row in valid)
    errors = Counter(error_kind(row['errors']['commit_signature']) for row in rows if 'commit_signature' in row['errors'])
    totals = {k:sum(row[k] or 0 for row in rows) for k in ('file_count','commit_count','signed_commit_count','gpg_commit_count')}
    return dict(sample_sha256=sample_hash,scan_sha256=scan_hash,frame_revision=sample['frame_revision'],
                sample_size=n,frame_size=sample['frame_unique_nonnull_ids'],seed=sample['seed'],
                started_at=min(row['started_at'] for row in rows),finished_at=max(row['finished_at'] for row in rows),
                categories={k:counts['category'].get(k,0) for k in CATEGORIES}, mechanisms=metrics,
                totals=totals,history_coverage={k:history.get(k,0) for k in ('all_signed','partially_signed','none_signed')},
                signed_head=sum(any(c['commit_id']==row['revision'] for c in row['signed_commits']) for row in valid),
                signature_types=dict(Counter(t for row in rows for c in row['signed_commits'] for t in c['types'])),
                candidate_files=sum(len(row['model_signature_candidates']) for row in rows),
                errors=dict(errors),gated_status=dict(Counter(str(row.get('gated')) for row in rows)),
                gated_by_git_status=[dict(gated=g,git_status=s,count=c) for (g,s),c in sorted(Counter((str(row.get('gated')),row['commit_signature']) for row in rows).items())])


def write_csv(path, rows):
    if not rows:
        return
    with path.open('w',encoding='utf-8',newline='') as out:
        writer = csv.DictWriter(out,fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def export(out, summary, rows):
    out.mkdir(parents=True,exist_ok=True)
    (out/'summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    write_csv(out/'category_counts.csv',[dict(category=k,count=v,fraction=v/summary['sample_size']) for k,v in summary['categories'].items()])
    write_csv(out/'mechanism_counts.csv',summary['mechanisms'])
    write_csv(out/'collection_errors.csv',[dict(repo_id=r['repo_id'],gated=r.get('gated'),error_type=error_kind(r['errors']['commit_signature']),error=r['errors']['commit_signature']) for r in rows if 'commit_signature' in r['errors']])
    write_csv(out/'repository_summary.csv',[{k:r[k] for k in ('repo_id','revision','model_signature','commit_signature','gpg_signature','category','file_count','commit_count','signed_commit_count','gpg_commit_count','gated')} for r in rows])
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    labels=['OMS seul','Commits seuls','Les deux','Aucune détectée','Indéterminé']
    values=list(summary['categories'].values())
    fig,ax=plt.subplots(figsize=(8,3.4))
    bars=ax.barh(labels,values)
    ax.invert_yaxis()
    ax.set_xlabel('Nombre de dépôts (N = '+str(summary['sample_size'])+')')
    ax.set_xlim(0,max(values)*1.23 if max(values) else 1)
    for bar,v in zip(bars,values):
        ax.text(v+max(values)*.012,bar.get_y()+bar.get_height()/2,
                f'{v} ({v/summary["sample_size"]:.1%})',va='center',fontsize=9)
    ax.spines[['top','right']].set_visible(False)
    fig.tight_layout()
    fig.savefig(out/'signature_adoption.png',dpi=200)
    plt.close(fig)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--sample',type=Path,default=BASE/'results'/'sample.json')
    parser.add_argument('--scan',type=Path,default=BASE/'results'/'signature_scan.jsonl')
    parser.add_argument('--output',type=Path,default=BASE/'statistics')
    args=parser.parse_args()
    sample,rows,digest,scan_hash=load_validate(args.sample,args.scan)
    summary=summarize(sample,rows,digest,scan_hash)
    export(args.output,summary,rows)
    print(f'Collecte complète : {len(rows)} dépôts distincts ; empreinte échantillon conforme.')
    for k,v in summary['categories'].items():
        print(f'{k}: {v} ({v/len(rows):.2%})')
    print('Résultats :',args.output)


if __name__=='__main__':
    main()
