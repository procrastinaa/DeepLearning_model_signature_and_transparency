"""Generate descriptive statistics from saved fine-tuning results (no training).
Run: python statistics/generate_fine_tuning_statistics.py
Dependencies: Python 3, matplotlib. Optional --results and --output paths.
"""
import argparse
import csv
import json
import math
import re
from pathlib import Path
from statistics import mean
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parent.parent
LABELS = {'POSITIVE', 'NEGATIVE'}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def read_json(path):
    return json.loads(path.read_text(encoding='utf-8'))


def write_csv(path, rows):
    with path.open('w', encoding='utf-8', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def words(text):
    return set(re.findall(r'\b\w+\b', text.casefold()))


def mean_or_none(values):
    return mean(values) if values else None


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--results', type=Path, default=ROOT / 'experimentation_tokenizer' / 'results')
    parser.add_argument('--output', type=Path, default=ROOT / 'statistics' / 'fine_tuning')
    args = parser.parse_args()
    train = read_json(args.results / 'fine_tuning_results.json')
    evaluation = read_json(args.results / 'fine_tuning_evaluation.json')
    training = train['training_data']
    require(training and all(label in LABELS for _, label in training), 'Invalid training data')
    require(len({t for t, _ in training}) == len(training), 'Duplicate training texts')
    exps = {e['experiment'].split(' - ', 1)[0]: e for e in evaluation}
    require(len(evaluation) == 6 and set(exps) == {f'E{i}' for i in range(1, 7)}, 'Expected E1 to E6')
    order = [f'E{i}' for i in range(1, 7)]
    reference = {r['text']: r for r in exps['E1']['predictions']}
    require(reference and len(reference) == len(exps['E1']['predictions']), 'Invalid test texts')
    n = len(training)
    good = sum('good' in words(t) for t, _ in training)
    bad = sum('bad' in words(t) for t, _ in training)
    targeted = sum(bool({'good', 'bad'} & words(t)) for t, _ in training)
    overlap = len({t for t, _ in training} & set(reference))
    dataset = [{'indicator': k, 'count': v, 'denominator': n, 'percent': 100*v/n} for k, v in [
        ('training_total', n), ('positive', sum(l == 'POSITIVE' for _, l in training)),
        ('negative', sum(l == 'NEGATIVE' for _, l in training)), ('contains_good', good),
        ('contains_bad', bad), ('targeted_union', targeted), ('not_targeted', n-targeted),
        ('exact_text_overlap_with_test', overlap)]]
    require(train['original']['good_id'] == train['altered']['bad_id'] and train['original']['bad_id'] == train['altered']['good_id'], 'Token IDs not swapped')
    epochs = train['epochs']
    require(epochs >= 2, 'Expected at least two epochs')
    loss = []
    for state in ('original', 'altered'):
        vals = train[state]['losses']
        require(len(vals) == epochs and all(math.isfinite(v) and v >= 0 for v in vals) and vals[0] > 0, 'Invalid loss values')
        for i, v in enumerate(vals, 1):
            loss.append({'training': state, 'epoch': i, 'loss': v, 'seed': train['seed'],
                         'batch_size': train['batch_size'], 'learning_rate': train['learning_rate'],
                         'decrease_from_first_epoch': vals[0]-v,
                         'relative_decrease_percent': 100*(vals[0]-v)/vals[0]})
    details, summary = [], []
    for code in order:
        e = exps[code]
        rows = {r['text']: r for r in e['predictions']}
        require(len(rows) == len(e['predictions']) and set(rows) == set(reference), f'{code}: inconsistent test set')
        state = 'original' if code in ('E1','E3','E6') else 'altered'
        require((e['good_id'], e['bad_id']) == (train[state]['good_id'], train[state]['bad_id']), f'{code}: inconsistent tokenizer IDs')
        group = []
        for t, r0 in reference.items():
            r = rows[t]
            require(r['expected_label'] == r0['expected_label'] and r['expected_label'] in LABELS and r['predicted_label'] in LABELS, f'{code}: invalid labels')
            c = r['predicted_label'] == r['expected_label']
            require(c == r['correct'], f'{code}: incorrect correctness flag')
            require(math.isfinite(r['confidence']) and 0.5 <= r['confidence'] <= 1, f'{code}: invalid confidence')
            row = {'experiment': code, 'text': t, 'expected_label': r['expected_label'],
                   'predicted_label': r['predicted_label'], 'correct': c, 'confidence': r['confidence'],
                   'input_ids': json.dumps(r['input_ids']), 'targeted': bool({'good','bad'} & words(t)),
                   'label_changed_vs_E1': r['predicted_label'] != r0['predicted_label'],
                   'input_changed_vs_E1': r['input_ids'] != r0['input_ids']}
            group.append(row)
        details.extend(group)
        m = len(group)
        correct = sum(r['correct'] for r in group)
        acc = correct/m
        require(correct == e['correct_predictions'] and math.isclose(acc,e['accuracy'],abs_tol=1e-12), f'{code}: accuracy mismatch')
        summary.append({'experiment': code, 'description': e['experiment'], 'model_path': e['model_path'],
                        'tokenizer_path': e['tokenizer_path'], 'test_count': m, 'correct_predictions': correct,
                        'incorrect_predictions': m-correct, 'accuracy': acc, 'error_rate': 1-acc,
                        'mean_confidence': mean(r['confidence'] for r in group),
                        'mean_correct_confidence': mean_or_none([r['confidence'] for r in group if r['correct']]),
                        'mean_incorrect_confidence': mean_or_none([r['confidence'] for r in group if not r['correct']]),
                        'changed_predictions_vs_E1': sum(r['label_changed_vs_E1'] for r in group),
                        'prediction_change_rate_vs_E1': sum(r['label_changed_vs_E1'] for r in group)/m,
                        'changed_inputs_vs_E1': sum(r['input_changed_vs_E1'] for r in group),
                        'input_change_rate_vs_E1': sum(r['input_changed_vs_E1'] for r in group)/m,
                        'targeted_correct': sum(r['correct'] and r['targeted'] for r in group),
                        'control_correct': sum(r['correct'] and not r['targeted'] for r in group),
                        'accuracy_delta_vs_E1_pp': 100*(acc-exps['E1']['accuracy'])})
    out = args.output
    out.mkdir(parents=True, exist_ok=True)
    for filename, rows in [('training_dataset_summary.csv', dataset), ('training_loss.csv', loss),
                           ('fine_tuning_details.csv', details), ('fine_tuning_summary.csv', summary)]:
        write_csv(out / filename, rows)
    fig, ax = plt.subplots(figsize=(7, 3.2), layout='constrained')
    for state, label in [('original','A : tokenizer original'), ('altered','B : tokenizer altéré')]:
        ax.plot(range(1,epochs+1), train[state]['losses'], marker='o', linewidth=2, label=label)
    ax.set(xlabel='Époque', ylabel='Perte moyenne', xticks=list(range(1,epochs+1)), ylim=(0,None))
    ax.legend(frameon=False); ax.grid(axis='y', alpha=.2)
    fig.savefig(out / 'training_loss.png', dpi=240); plt.close(fig)
    fig, ax = plt.subplots(figsize=(7, 3.2), layout='constrained')
    x = list(range(6))
    ax.bar([v-.19 for v in x], [100*r['accuracy'] for r in summary], width=.38, label='Accuracy')
    ax.bar([v+.19 for v in x], [100*r['mean_confidence'] for r in summary], width=.38, label='Confiance moyenne')
    ax.set(xticks=x, xticklabels=order, ylabel='Pourcentage (%)', ylim=(0,110))
    ax.legend(frameon=False, loc='lower center', bbox_to_anchor=(.5,1), ncol=2); ax.grid(axis='y',alpha=.2); ax.set_axisbelow(True)
    fig.savefig(out / 'fine_tuning_accuracy.png', dpi=240); plt.close(fig)
    print(f'{len(details)} predictions; {len(summary)} configurations; {n} training texts; {targeted} targeted; overlap={overlap}')
    for r in summary:
        print(f"{r['experiment']}: accuracy={100*r['accuracy']:.2f}%, confidence={100*r['mean_confidence']:.2f}%")
    print(f'6 files generated in {out}')


if __name__ == '__main__':
    main()
