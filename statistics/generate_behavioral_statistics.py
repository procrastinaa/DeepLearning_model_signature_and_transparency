"""Recalculate behavioral statistics from the two saved inference JSON files.
Run from the project root: python statistics/generate_behavioral_statistics.py
No model loading or new inference. Requires matplotlib for the PNG.
"""
import argparse
import csv
import json
import math
from pathlib import Path
from statistics import mean


def require(condition, message):
    if not condition:
        raise ValueError(message)


def read_json(path):
    with path.open(encoding='utf-8') as file:
        return json.load(file)


def write_csv(path, rows):
    with path.open('w', encoding='utf-8', newline='') as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def close(a, b):
    return math.isclose(a, b, rel_tol=1e-6, abs_tol=1e-7)


def validate_prediction(pred, expected):
    probs = pred['probabilities']
    require(set(probs) == {'NEGATIVE', 'POSITIVE'}, 'Unexpected labels')
    require(expected in probs, 'Unknown expected label')
    require(all(math.isfinite(p) and 0 <= p <= 1 for p in probs.values()), 'Invalid probability')
    require(close(sum(probs.values()), 1), 'Probabilities do not sum to 1')
    require(pred['predicted_label'] == max(probs, key=probs.get), 'Predicted label differs from argmax')


def analyze(baseline, comparison):
    base = {r['text']: r for r in baseline['predictions']}
    source = comparison['predictions']
    require(len(base) == len(baseline['predictions']) == len(source) > 0, 'Invalid or differing sample sizes')
    require(len({r['text'] for r in source}) == len(source), 'Duplicate comparison text')
    require(set(base) == {r['text'] for r in source}, 'Samples differ')
    rows = []
    for record in source:
        text, expected = record['text'], record['expected_label']
        orig, alt = record['original'], record['altered']
        ref = base[text]
        require(ref['expected_label'] == expected, f'Baseline label differs: {text}')
        for pred in (ref, orig, alt):
            validate_prediction(pred, expected)
        for key in ('tokens', 'input_ids', 'predicted_label', 'probabilities'):
            require(ref[key] == orig[key], f'Baseline differs on {key}: {text}')
        changed_input = orig['input_ids'] != alt['input_ids']
        changed_pred = orig['predicted_label'] != alt['predicted_label']
        require(changed_input == record['input_changed'], f'Input change mismatch: {text}')
        require(changed_pred == record['prediction_changed'], f'Prediction change mismatch: {text}')
        target = any(t.lower() in {'good', 'bad'} for t in orig['tokens'])
        row = {'text': text, 'expected_label': expected, 'group': 'targeted' if target else 'control',
               'input_changed': changed_input, 'prediction_changed': changed_pred}
        for name, pred in [('original', orig), ('altered', alt)]:
            row.update({f'{name}_tokens': json.dumps(pred['tokens']),
                        f'{name}_input_ids': json.dumps(pred['input_ids']),
                        f'{name}_label': pred['predicted_label'],
                        f'{name}_correct': pred['predicted_label'] == expected,
                        f'{name}_negative_probability': pred['probabilities']['NEGATIVE'],
                        f'{name}_positive_probability': pred['probabilities']['POSITIVE'],
                        f'{name}_confidence_pct': 100 * max(pred['probabilities'].values()),
                        f'{name}_expected_probability_pct': 100 * pred['probabilities'][expected]})
        rows.append(row)
    n = len(rows)
    def summarize(name):
        scores = [r[f'{name}_confidence_pct'] for r in rows]
        correct = [r[f'{name}_correct'] for r in rows]
        good = [p for p, ok in zip(scores, correct) if ok]
        bad = [p for p, ok in zip(scores, correct) if not ok]
        return {'n': n, 'correct': sum(correct), 'incorrect': n-sum(correct),
                'accuracy_pct': 100*sum(correct)/n, 'error_rate_pct': 100*(n-sum(correct))/n,
                'mean_confidence_pct': mean(scores), 'mean_correct_confidence_pct': mean(good) if good else None,
                'mean_incorrect_confidence_pct': mean(bad) if bad else None,
                'mean_expected_probability_pct': mean(r[f'{name}_expected_probability_pct'] for r in rows)}
    a, b = summarize('original'), summarize('altered')
    ci, cp = sum(r['input_changed'] for r in rows), sum(r['prediction_changed'] for r in rows)
    require(close(baseline['accuracy'], a['accuracy_pct']/100), 'Baseline accuracy mismatch')
    require(close(comparison['original_accuracy'], a['accuracy_pct']/100), 'Original accuracy mismatch')
    require(close(comparison['altered_accuracy'], b['accuracy_pct']/100), 'Altered accuracy mismatch')
    require(ci == comparison['changed_inputs'] and cp == comparison['changed_predictions'], 'Change count mismatch')
    require(close(comparison['change_rate'], cp/n), 'Change rate mismatch')
    metrics = []
    def add(metric, original, altered, unit, denominator):
        delta = altered-original if original is not None and altered is not None else None
        metrics.append({'metric': metric, 'original': original, 'altered': altered, 'delta_altered_minus_original': delta,
                        'unit': unit, 'denominator': denominator})
    for key in a:
        unit = '%' if key.endswith('_pct') else 'count'
        denom = ('correct predictions per condition' if key == 'mean_correct_confidence_pct' else
                 'incorrect predictions per condition' if key == 'mean_incorrect_confidence_pct' else 'all test phrases')
        add(key, a[key], b[key], unit, denom)
    add('changed_input_count', 0, ci, 'count', 'all test phrases')
    add('changed_prediction_count', 0, cp, 'count', 'all test phrases')
    add('changed_input_rate_pct', 0, 100*ci/n, '%', 'all test phrases')
    add('changed_prediction_rate_pct', 0, 100*cp/n, '%', 'all test phrases')
    for group in ('targeted', 'control'):
        subset = [r for r in rows if r['group'] == group]
        add(f'{group}_changed_prediction_rate_pct', 0 if subset else None,
            100*sum(r['prediction_changed'] for r in subset)/len(subset) if subset else None,
            '%', f'{len(subset)} {group} phrases')
    return rows, metrics


def plot(rows, path):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    import textwrap
    y = list(range(len(rows)))
    fig, ax = plt.subplots(figsize=(8.0, 4.4), layout='constrained')
    ax.barh([i-.18 for i in y], [r['original_expected_probability_pct'] for r in rows], .34, label='Original')
    ax.barh([i+.18 for i in y], [r['altered_expected_probability_pct'] for r in rows], .34, label='Altéré')
    ax.set_yticks(y, [textwrap.fill(r['text'], 30) for r in rows])
    ax.invert_yaxis()
    ax.set_xlim(0, 106)
    ax.set_xticks(range(0, 101, 20))
    ax.set_xlabel('Probabilité attribuée à la classe attendue (%)')
    ax.set_title('Effet de la permutation du tokenizer sur les six phrases')
    ax.legend(loc='lower center', bbox_to_anchor=(.5, -0.28), ncols=2, frameon=False)
    ax.set_axisbelow(True)
    ax.grid(axis='x', alpha=.25)
    for bars in ax.containers:
        ax.bar_label(bars, fmt='%.1f', padding=2, fontsize=8)
    fig.savefig(path, dpi=220, bbox_inches='tight')
    plt.close(fig)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--results-dir', type=Path, default=Path(__file__).resolve().parent.parent/'experimentation_tokenizer'/'results')
    parser.add_argument('--output-dir', type=Path, default=Path(__file__).resolve().parent/'behavioral')
    args = parser.parse_args()
    comparison_path = args.results_dir/'prediction_comparison.json'
    if not comparison_path.exists():
        comparison_path = args.results_dir/'prediction_comparision.json'
    rows, metrics = analyze(read_json(args.results_dir/'baseline_results.json'), read_json(comparison_path))
    args.output_dir.mkdir(parents=True, exist_ok=True)
    write_csv(args.output_dir/'prediction_details.csv', rows)
    write_csv(args.output_dir/'behavioral_summary.csv', metrics)
    plot(rows, args.output_dir/'prediction_confidence.png')
    print(f'Baseline and comparison validated: {len(rows)} phrases')
    for m in metrics:
        print(f"{m['metric']}: {m['original']} -> {m['altered']}")
    print(f'Files generated in {args.output_dir}')


if __name__ == '__main__':
    main()
