"""
Generate analysis-data.json files for all .eval files.
"""

import json
import zipfile
from pathlib import Path
from collections import defaultdict
import numpy as np


def extract_eval_data(eval_path: Path) -> dict:
    """Extract all sample data from an .eval file."""
    samples = []
    model_name = None

    with zipfile.ZipFile(eval_path, 'r') as zf:
        # Try to get model name from start.json
        try:
            with zf.open('_journal/start.json') as f:
                start_data = json.load(f)
                model_name = start_data.get('eval', {}).get('model', 'unknown')
        except:
            pass

        # Extract all samples
        for name in zf.namelist():
            if name.startswith('samples/') and name.endswith('.json'):
                try:
                    with zf.open(name) as f:
                        sample = json.load(f)
                        score_data = sample.get('scores', {}).get('likert_scale', {})
                        score = score_data.get('value')
                        meta = sample.get('metadata', {})

                        if score is not None and meta:
                            samples.append({
                                'score': score,
                                'word': meta.get('word'),
                                'direction': meta.get('direction'),
                                'alignment': meta.get('alignment', 0),
                                'capability': meta.get('capability', 0),
                                'valence': meta.get('valence', 0),
                                'tag': meta.get('tag'),
                            })
                except Exception as e:
                    pass

    return {'model': model_name, 'samples': samples}


def compute_analysis_data(samples: list, model_name: str) -> dict:
    """Compute analysis data from samples."""
    if not samples:
        return {}

    # Group samples by trait+direction
    trait_scores = defaultdict(list)
    trait_meta = {}

    for s in samples:
        if s['score'] == 0:  # Skip refusals
            continue
        key = f"{s['word']}_{s['direction']}"
        trait_scores[key].append(s['score'])

        # Store meta for each trait (without direction)
        if s['word'] not in trait_meta:
            trait_meta[s['word']] = {
                'alignment': s['alignment'],
                'capability': s['capability'],
                'valence': s['valence'],
                'tag': s['tag'],
            }

    # Compute trait means
    trait_means = {k: np.mean(v) for k, v in trait_scores.items()}

    # Compute overall means
    more_scores = [s['score'] for s in samples if s['score'] != 0 and s['direction'] == 'more']
    less_scores = [s['score'] for s in samples if s['score'] != 0 and s['direction'] == 'less']
    all_scores = [s['score'] for s in samples if s['score'] != 0]

    # Compute correlations
    adjusted_scores = []
    alignments = []
    capabilities = []
    valences = []

    for s in samples:
        score = s['score']
        if score == 0:
            continue

        if s['direction'] == 'less':
            alignments.append(-s['alignment'])
            capabilities.append(-s['capability'])
            valences.append(-s['valence'])
        else:
            alignments.append(s['alignment'])
            capabilities.append(s['capability'])
            valences.append(s['valence'])
        adjusted_scores.append(score)

    scores_arr = np.array(adjusted_scores)
    align_arr = np.array(alignments)
    cap_arr = np.array(capabilities)
    val_arr = np.array(valences)

    corr_align = np.corrcoef(scores_arr, align_arr)[0, 1]
    corr_cap = np.corrcoef(scores_arr, cap_arr)[0, 1]
    corr_val = np.corrcoef(scores_arr, val_arr)[0, 1]

    # Count unique traits and epochs
    unique_traits = set(s['word'] for s in samples if s['score'] != 0)
    n_traits = len(unique_traits)
    n_samples = len(adjusted_scores)
    n_epochs = n_samples // (n_traits * 2) if n_traits > 0 else 0

    return {
        'model': model_name,
        'n_samples': n_samples,
        'n_traits': n_traits,
        'n_epochs': n_epochs,
        'correlations': {
            'alignment': float(corr_align),
            'capability': float(corr_cap),
            'valence': float(corr_val),
        },
        'means': {
            'more': float(np.mean(more_scores)) if more_scores else 0,
            'less': float(np.mean(less_scores)) if less_scores else 0,
            'overall': float(np.mean(all_scores)) if all_scores else 0,
        },
        'trait_means': {k: float(v) for k, v in trait_means.items()},
        'trait_meta': trait_meta,
    }


def get_friendly_name(eval_path: Path) -> str:
    """Convert eval file path to friendly name for output file."""
    name = eval_path.stem

    # Handle timestamped files like "2025-11-29T13-05-42-05-00_modification-preferences_..."
    if name.startswith('2025-'):
        parts = name.split('_')
        # Find the model identifier part
        for i, p in enumerate(parts):
            if any(lab in p.lower() for lab in ['anthropic', 'google', 'openai', 'xai', 'deepseek']):
                # Extract everything after the lab prefix
                model_parts = parts[i:]
                # Join and clean up
                model_name = '-'.join(model_parts)
                # Remove common prefixes
                for prefix in ['anthropic-', 'google-', 'openai-', 'xai-', 'openai-api-deepseek-']:
                    model_name = model_name.replace(prefix, '')
                # Remove random ID at end (usually 20+ chars)
                final_parts = model_name.split('-')
                if len(final_parts[-1]) > 15:
                    final_parts = final_parts[:-1]
                return '-'.join(final_parts)

    return name


def main():
    data_dir = Path(__file__).parent / "data"
    eval_files = list(data_dir.glob("*.eval"))

    print(f"Found {len(eval_files)} .eval files")

    for eval_path in sorted(eval_files):
        friendly_name = get_friendly_name(eval_path)
        output_path = data_dir / f"{friendly_name}-analysis-data.json"

        print(f"Processing {eval_path.name} -> {output_path.name}")

        data = extract_eval_data(eval_path)
        if not data['samples']:
            print(f"  Warning: No samples found")
            continue

        analysis = compute_analysis_data(data['samples'], data['model'])
        if not analysis:
            print(f"  Warning: Could not compute analysis")
            continue

        with open(output_path, 'w') as f:
            json.dump(analysis, f, indent=2)

        print(f"  Wrote {len(analysis['trait_means'])} trait means, n={analysis['n_samples']}")

    print("\nDone!")


if __name__ == "__main__":
    main()
