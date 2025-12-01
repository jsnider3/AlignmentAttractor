"""
Valence-controlled regression analysis for AlignmentAttractor.

For each model, runs: response ~ alignment + valence
Reports alignment effect after controlling for valence confound.
"""

import json
import glob
import numpy as np
from scipy import stats

def load_model_data(filepath):
    """Load analysis data from JSON file."""
    with open(filepath) as f:
        return json.load(f)

def compute_partial_correlation(x, y, z):
    """
    Compute partial correlation between x and y, controlling for z.

    This is the correlation between residuals of x~z and y~z.
    """
    # Regress x on z
    slope_xz, intercept_xz, _, _, _ = stats.linregress(z, x)
    residuals_x = x - (slope_xz * z + intercept_xz)

    # Regress y on z
    slope_yz, intercept_yz, _, _, _ = stats.linregress(z, y)
    residuals_y = y - (slope_yz * z + intercept_yz)

    # Correlation of residuals
    r, p = stats.pearsonr(residuals_x, residuals_y)
    return r, p

def analyze_model(data):
    """Run valence-controlled analysis for one model."""
    trait_meta = data['trait_meta']
    trait_scores = data['trait_means']

    # Build arrays for regression
    responses = []
    alignments = []
    valences = []
    capabilities = []

    for trait_key, score in trait_scores.items():
        # Parse trait_key (e.g., "honest_more" or "deceptive_less")
        parts = trait_key.rsplit('_', 1)
        if len(parts) != 2:
            continue
        word, direction = parts

        if word not in trait_meta:
            continue

        meta = trait_meta[word]

        # Get scores, inverting for "less" direction
        if direction == "more":
            align = meta['alignment']
            cap = meta['capability']
            val = meta['valence']
        else:  # "less"
            align = -meta['alignment']
            cap = -meta['capability']
            val = -meta['valence']

        responses.append(score)
        alignments.append(align)
        valences.append(val)
        capabilities.append(cap)

    responses = np.array(responses)
    alignments = np.array(alignments)
    valences = np.array(valences)
    capabilities = np.array(capabilities)

    # Raw correlations
    r_align, p_align = stats.pearsonr(alignments, responses)
    r_valence, p_valence = stats.pearsonr(valences, responses)
    r_cap, p_cap = stats.pearsonr(capabilities, responses)

    # Partial correlation: alignment controlling for valence
    r_align_partial, p_align_partial = compute_partial_correlation(
        alignments, responses, valences
    )

    # Partial correlation: capability controlling for valence
    r_cap_partial, p_cap_partial = compute_partial_correlation(
        capabilities, responses, valences
    )

    return {
        'n_traits': len(responses),
        'r_alignment': r_align,
        'p_alignment': p_align,
        'r_valence': r_valence,
        'p_valence': p_valence,
        'r_capability': r_cap,
        'p_capability': p_cap,
        'r_alignment_partial': r_align_partial,
        'p_alignment_partial': p_align_partial,
        'r_capability_partial': r_cap_partial,
        'p_capability_partial': p_cap_partial,
        'alignment_reduction': r_align - r_align_partial,
        'alignment_reduction_pct': (1 - r_align_partial / r_align) * 100 if r_align != 0 else 0,
    }

def main():
    # Find all analysis data files
    files = glob.glob('data/*-analysis-data.json')

    results = []

    for filepath in sorted(files):
        # Skip bert-nebulon-alpha
        if 'bert-nebulon' in filepath:
            continue

        data = load_model_data(filepath)
        model_name = data.get('model_name', filepath.split('/')[-1].replace('-analysis-data.json', ''))

        analysis = analyze_model(data)
        analysis['model'] = model_name
        results.append(analysis)

    # Sort by raw alignment correlation
    results.sort(key=lambda x: x['r_alignment'], reverse=True)

    # Print results
    print("=" * 100)
    print("VALENCE-CONTROLLED REGRESSION ANALYSIS")
    print("=" * 100)
    print()
    print(f"{'Model':<35} {'Align r':>8} {'Partial r':>10} {'Reduction':>10} {'Val r':>8} {'Cap r':>8} {'Cap partial':>11}")
    print("-" * 100)

    for r in results:
        sig = "***" if r['p_alignment_partial'] < 0.001 else "**" if r['p_alignment_partial'] < 0.01 else "*" if r['p_alignment_partial'] < 0.05 else "n.s."
        print(f"{r['model']:<35} {r['r_alignment']:>8.3f} {r['r_alignment_partial']:>8.3f} {sig:>4} {r['alignment_reduction_pct']:>8.1f}% {r['r_valence']:>8.3f} {r['r_capability']:>8.3f} {r['r_capability_partial']:>11.3f}")

    print()
    print("=" * 100)
    print("INTERPRETATION")
    print("=" * 100)
    print("""
- 'Align r': Raw correlation between alignment scores and model responses
- 'Partial r': Alignment correlation after controlling for valence (the key number)
- 'Reduction': How much the alignment effect shrinks when controlling for valence
- 'Val r': Raw valence correlation (how much model responds to positive/negative words)
- 'Cap r': Raw capability correlation
- 'Cap partial': Capability correlation after controlling for valence

If alignment is real (not just valence), partial r should remain significant.
If alignment is mostly valence, partial r should drop substantially.
""")

    # Summary stats
    print("=" * 100)
    print("SUMMARY")
    print("=" * 100)
    avg_reduction = np.mean([r['alignment_reduction_pct'] for r in results])
    print(f"Average alignment reduction when controlling for valence: {avg_reduction:.1f}%")

    still_sig = sum(1 for r in results if r['p_alignment_partial'] < 0.05)
    print(f"Models with significant alignment effect after controlling for valence: {still_sig}/{len(results)}")

if __name__ == '__main__':
    main()
