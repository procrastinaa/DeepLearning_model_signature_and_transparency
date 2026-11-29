"""Compare saved SafeTensors and PyTorch inference results; no model loading.
Run from the project root: python statistics/generate_format_statistics.py
"""
import csv
import json
import math
from pathlib import Path
from statistics import mean

ROOT = Path(__file__).resolve().parent.parent
RESULTS = ROOT / 'experimentation_tokenizer' / 'results'
OUTPUT = ROOT / 'statistics' / 'formats'
STATES = ('original', 'altered')
CLASSES = ('NEGATIVE', 'POSITIVE')


def require(condition, message):
    if not condition:
        raise ValueError(message)


def read_results(path):
    data = json.loads(path.read_text(encoding='utf-8'))
    rows = data['predictions']
    indexed = {r['text']: r for r in rows}
    n = len(rows)
    require(n > 0 and len(indexed) == n, f'{path}: empty or duplicate texts')
    for r in rows:
        require(r['expected_label'] in CLASSES, 'Unexpected reference label')
        for state in STATES:
            p = r[state]['probabilities']
            require(set(p) == set(CLASSES), 'Unexpected probability classes')
            require(all(math.isfinite(v) and 0 <= v <= 1 for v in p.values())
                    and math.isclose(sum(p.values()), 1, abs_tol=1e-6), 'Invalid probabilities')
            require(r[state]['predicted_label'] == max(p, key=p.get), 'Label/probability mismatch')
        require(r['input_changed'] == (r['original']['input_ids'] != r['altered']['input_ids']), 'Input flag mismatch')
        require(r['prediction_changed'] == (r['original']['predicted_label'] != r['altered']['predicted_label']), 'Prediction flag mismatch')
    acc = {s: sum(r[s]['predicted_label'] == r['expected_label'] for r in rows)/n for s in STATES}
    inputs = sum(r['input_changed'] for r in rows)
    predictions = sum(r['prediction_changed'] for r in rows)
    for key, value in [('original_accuracy', acc['original']), ('altered_accuracy', acc['altered']),
                       ('changed_inputs', inputs), ('changed_predictions', predictions), ('change_rate', predictions/n)]:
        require(math.isclose(data[key], value, abs_tol=1e-12), f'{path}: inconsistent {key}')
    return indexed, acc, inputs, predictions


def write_csv(path, rows):
    with path.open('w', newline='', encoding='utf-8') as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def main():
    safe, sa, si, sp = read_results(RESULTS / 'prediction_comparison.json')
    torch, ta, ti, tp = read_results(RESULTS / 'prediction_comparison_pytorch.json')
    require(set(safe) == set(torch), 'Different test texts')
    n = len(safe)
    details, summary = [], []
    for state in STATES:
        group = []
        for text, sr in safe.items():
            tr = torch[text]
            require(sr['expected_label'] == tr['expected_label'], f'Reference mismatch: {text}')
            a, b = sr[state], tr[state]
            row = {'condition': state, 'text': text, 'expected_label': sr['expected_label'],
                   'safetensors_label': a['predicted_label'], 'pytorch_label': b['predicted_label'],
                   'label_match': a['predicted_label'] == b['predicted_label'],
                   'safetensors_input_ids': json.dumps(a['input_ids']),
                   'pytorch_input_ids': json.dumps(b['input_ids']),
                   'input_ids_match': a['input_ids'] == b['input_ids'],
                   'tokens_match': a['tokens'] == b['tokens'],
                   'safetensors_correct': a['predicted_label'] == sr['expected_label'],
                   'pytorch_correct': b['predicted_label'] == tr['expected_label'],
                   'safetensors_prediction_changed': sr['prediction_changed'],
                   'pytorch_prediction_changed': tr['prediction_changed']}
            for label in CLASSES:
                k = label.lower()
                row[f'safetensors_{k}_probability'] = a['probabilities'][label]
                row[f'pytorch_{k}_probability'] = b['probabilities'][label]
                row[f'{k}_absolute_difference'] = abs(a['probabilities'][label] - b['probabilities'][label])
            group.append(row)
        diffs = [r[f'{c.lower()}_absolute_difference'] for r in group for c in CLASSES]
        summary.append({'condition': state, 'test_count': n, 'probability_count': len(diffs),
                        'matching_labels': sum(r['label_match'] for r in group),
                        'label_agreement_pct': 100*mean(r['label_match'] for r in group),
                        'matching_input_ids': sum(r['input_ids_match'] for r in group),
                        'input_ids_agreement_pct': 100*mean(r['input_ids_match'] for r in group),
                        'identical_probabilities': sum(d == 0 for d in diffs),
                        'different_probabilities': sum(d != 0 for d in diffs),
                        'mean_absolute_probability_difference': mean(diffs),
                        'max_absolute_probability_difference': max(diffs),
                        'safetensors_accuracy_pct': 100*sa[state], 'pytorch_accuracy_pct': 100*ta[state],
                        'accuracy_difference_pp': 100*(ta[state]-sa[state]),
                        'safetensors_error_pct': 100*(1-sa[state]), 'pytorch_error_pct': 100*(1-ta[state]),
                        'safetensors_changed_inputs': si if state == 'altered' else 0,
                        'pytorch_changed_inputs': ti if state == 'altered' else 0,
                        'safetensors_changed_predictions': sp if state == 'altered' else 0,
                        'pytorch_changed_predictions': tp if state == 'altered' else 0,
                        'safetensors_prediction_change_pct': 100*sp/n if state == 'altered' else 0,
                        'pytorch_prediction_change_pct': 100*tp/n if state == 'altered' else 0,
                        'prediction_change_difference_pp': 100*(tp-sp)/n if state == 'altered' else 0,
                        'safetensors_accuracy_delta_pp': 100*(sa[state]-sa['original']),
                        'pytorch_accuracy_delta_pp': 100*(ta[state]-ta['original'])})
        details.extend(group)
    OUTPUT.mkdir(parents=True, exist_ok=True)
    write_csv(OUTPUT / 'weight_format_comparison.csv', details)
    write_csv(OUTPUT / 'weight_format_summary.csv', summary)
    print(json.dumps(summary, indent=2))
    print(f'Files generated in {OUTPUT}')


if __name__ == '__main__':
    main()
