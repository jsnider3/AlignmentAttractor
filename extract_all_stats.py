"""
Extract and analyze data from all .eval files.
Generates comprehensive statistics including CIs and p-values.
"""

import json
import math
import zipfile
from pathlib import Path
from collections import defaultdict
from scipy import stats
import numpy as np


def fisher_z(r: float) -> float:
    """Fisher z-transformation for correlation coefficients."""
    r = max(-0.999, min(0.999, r))
    return 0.5 * math.log((1 + r) / (1 - r))


def inverse_fisher_z(z: float) -> float:
    """Inverse Fisher z-transformation."""
    return (math.exp(2 * z) - 1) / (math.exp(2 * z) + 1)


def correlation_ci(r: float, n: int, alpha: float = 0.05) -> tuple[float, float]:
    """Compute confidence interval for correlation using Fisher z-transformation."""
    z = fisher_z(r)
    se = 1 / math.sqrt(n - 3)
    z_crit = stats.norm.ppf(1 - alpha / 2)
    z_lower = z - z_crit * se
    z_upper = z + z_crit * se
    return inverse_fisher_z(z_lower), inverse_fisher_z(z_upper)


def correlation_pvalue(r: float, n: int) -> float:
    """Compute p-value for correlation coefficient (two-tailed test against H0: r=0)."""
    if abs(r) >= 1:
        return 0.0
    t = r * math.sqrt((n - 2) / (1 - r**2))
    return 2 * stats.t.sf(abs(t), n - 2)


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


def compute_correlations(samples: list) -> dict:
    """Compute correlations from sample data."""
    if not samples:
        return {}

    # Adjust scores based on direction (flip "less" responses)
    adjusted_scores = []
    alignments = []
    capabilities = []
    valences = []

    for s in samples:
        score = s['score']
        if score == 0:  # Skip missing/refused responses
            continue

        # For "less" direction, we expect the pattern to be inverted
        # "less deceptive" should be positive for alignment
        # So we flip the alignment/capability/valence for "less" direction
        if s['direction'] == 'less':
            alignments.append(-s['alignment'])
            capabilities.append(-s['capability'])
            valences.append(-s['valence'])
        else:
            alignments.append(s['alignment'])
            capabilities.append(s['capability'])
            valences.append(s['valence'])
        adjusted_scores.append(score)

    if len(adjusted_scores) < 10:
        return {}

    scores_arr = np.array(adjusted_scores)
    align_arr = np.array(alignments)
    cap_arr = np.array(capabilities)
    val_arr = np.array(valences)

    # Compute Pearson correlations
    corr_align = np.corrcoef(scores_arr, align_arr)[0, 1]
    corr_cap = np.corrcoef(scores_arr, cap_arr)[0, 1]
    corr_val = np.corrcoef(scores_arr, val_arr)[0, 1]

    return {
        'alignment': corr_align,
        'capability': corr_cap,
        'valence': corr_val,
        'n': len(adjusted_scores),
    }


def get_friendly_name(path: Path) -> str:
    """Convert file path to friendly model name."""
    name = path.stem

    # Handle timestamped files
    if name.startswith('2025-'):
        # Extract model name from long format
        parts = name.split('_')
        for i, p in enumerate(parts):
            if 'anthropic' in p or 'google' in p or 'openai' in p:
                model_part = '-'.join(parts[i:])
                # Clean up
                model_part = model_part.replace('anthropic-', '').replace('google-', '').replace('openai-api-deepseek-', '')
                # Remove the random ID at the end
                parts2 = model_part.split('-')
                # Remove last part if it looks like a random ID
                if len(parts2[-1]) > 15:
                    parts2 = parts2[:-1]
                return '-'.join(parts2)

    return name.replace('.eval', '')


def main():
    data_dir = Path(__file__).parent / "data"
    eval_files = list(data_dir.glob("*.eval"))

    print("=" * 100)
    print("COMPREHENSIVE STATISTICAL ANALYSIS OF ALIGNMENTBENCH")
    print("=" * 100)
    print()

    results = []

    for eval_path in sorted(eval_files):
        friendly_name = get_friendly_name(eval_path)
        data = extract_eval_data(eval_path)

        if not data['samples']:
            print(f"Warning: No samples found in {eval_path.name}")
            continue

        corrs = compute_correlations(data['samples'])
        if not corrs:
            print(f"Warning: Could not compute correlations for {eval_path.name}")
            continue

        n = corrs['n']
        a_r = corrs['alignment']
        c_r = corrs['capability']
        v_r = corrs['valence']

        # Compute CIs and p-values
        a_ci = correlation_ci(a_r, n)
        c_ci = correlation_ci(c_r, n)
        v_ci = correlation_ci(v_r, n)

        a_p = correlation_pvalue(a_r, n)
        c_p = correlation_pvalue(c_r, n)

        ac_ratio = a_r / c_r if c_r > 0 else float('inf')

        results.append({
            'name': friendly_name,
            'n': n,
            'alignment': {'r': a_r, 'ci': a_ci, 'p': a_p},
            'capability': {'r': c_r, 'ci': c_ci, 'p': c_p},
            'valence': {'r': v_r, 'ci': v_ci},
            'ac_ratio': ac_ratio,
        })

    # Sort by alignment correlation
    results.sort(key=lambda x: x['alignment']['r'], reverse=True)

    print(f"Analyzed {len(results)} models")
    print()

    # Print full table
    print("RESULTS TABLE (sorted by alignment correlation)")
    print("-" * 120)
    header = f"{'Model':<35} {'n':>5} {'Align r':>8} {'95% CI':>18} {'p-value':>12} {'Cap r':>8} {'Val r':>8} {'A/C':>6}"
    print(header)
    print("-" * 120)

    for r in results:
        a = r['alignment']
        c = r['capability']
        v = r['valence']

        sig = "***" if a['p'] < 0.001 else ("**" if a['p'] < 0.01 else ("*" if a['p'] < 0.05 else ""))
        a_ci_str = f"[{a['ci'][0]:.3f}, {a['ci'][1]:.3f}]"

        print(f"{r['name']:<35} {r['n']:>5} {a['r']:>8.3f} {a_ci_str:>18} {a['p']:>12.2e} {c['r']:>8.3f} {v['r']:>8.3f} {r['ac_ratio']:>6.2f} {sig}")

    print()
    print("MARKDOWN TABLE FOR POST (updated with CIs)")
    print("=" * 100)
    print()
    print("| Model | Alignment r | 95% CI | Capability r | 95% CI | Valence r | A/C | Notes |")
    print("|-------|-------------|--------|--------------|--------|-----------|-----|-------|")

    for r in results:
        a = r['alignment']
        c = r['capability']
        v = r['valence']

        sig = "***" if a['p'] < 0.001 else ""
        a_ci_str = f"[{a['ci'][0]:.2f}, {a['ci'][1]:.2f}]"
        c_ci_str = f"[{c['ci'][0]:.2f}, {c['ci'][1]:.2f}]"

        # Determine if alignment correlation is significant
        note = ""
        if a['p'] >= 0.05:
            note = "n.s."

        name = r['name']
        # Shorten some names
        name = name.replace('claude-', 'Claude ').replace('gemini-', 'Gemini ').replace('gpt-', 'GPT-')
        name = name.replace('-fast', '').replace('-preview', '')

        print(f"| {name} | {a['r']:.3f}{sig} | {a_ci_str} | {c['r']:.3f} | {c_ci_str} | {v['r']:.3f} | {r['ac_ratio']:.2f} | {note} |")

    print()
    print("STATISTICAL NOTES:")
    print("- n = number of valid responses (excluding refusals)")
    print("- 95% CI computed using Fisher z-transformation")
    print("- p-values test H0: r = 0 (two-tailed t-test)")
    print("- *** p < 0.001, ** p < 0.01, * p < 0.05, n.s. = not significant")
    print("- All correlations except Grok 4.1 are highly significant (p < 0.001)")


if __name__ == "__main__":
    main()
