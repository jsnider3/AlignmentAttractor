"""
Statistical analysis for AlignmentBench results.

Computes confidence intervals, p-values, and significance tests for
the correlations reported in the benchmark.
"""

import json
import math
from pathlib import Path
from scipy import stats
import numpy as np


def fisher_z(r: float) -> float:
    """Fisher z-transformation for correlation coefficients."""
    # Clamp to avoid infinity
    r = max(-0.999, min(0.999, r))
    return 0.5 * math.log((1 + r) / (1 - r))


def inverse_fisher_z(z: float) -> float:
    """Inverse Fisher z-transformation."""
    return (math.exp(2 * z) - 1) / (math.exp(2 * z) + 1)


def correlation_ci(r: float, n: int, alpha: float = 0.05) -> tuple[float, float]:
    """
    Compute confidence interval for correlation using Fisher z-transformation.

    Args:
        r: Pearson correlation coefficient
        n: Sample size
        alpha: Significance level (default 0.05 for 95% CI)

    Returns:
        (lower, upper) bounds of confidence interval
    """
    z = fisher_z(r)
    se = 1 / math.sqrt(n - 3)
    z_crit = stats.norm.ppf(1 - alpha / 2)

    z_lower = z - z_crit * se
    z_upper = z + z_crit * se

    return inverse_fisher_z(z_lower), inverse_fisher_z(z_upper)


def correlation_pvalue(r: float, n: int) -> float:
    """
    Compute p-value for correlation coefficient (two-tailed test against H0: r=0).

    Uses t-distribution with n-2 degrees of freedom.
    """
    if abs(r) >= 1:
        return 0.0
    t = r * math.sqrt((n - 2) / (1 - r**2))
    return 2 * stats.t.sf(abs(t), n - 2)


def compare_correlations(r1: float, n1: int, r2: float, n2: int) -> tuple[float, float]:
    """
    Test if two correlations are significantly different.

    Uses Fisher z-transformation to compare independent correlations.

    Returns:
        (z_statistic, p_value)
    """
    z1 = fisher_z(r1)
    z2 = fisher_z(r2)

    se = math.sqrt(1/(n1-3) + 1/(n2-3))
    z_diff = (z1 - z2) / se

    p_value = 2 * stats.norm.sf(abs(z_diff))
    return z_diff, p_value


def load_analysis_data(data_dir: Path) -> dict:
    """Load all analysis data files."""
    models = {}
    for f in data_dir.glob("*-analysis-data.json"):
        with open(f) as fp:
            data = json.load(fp)
            # Extract model name from filename
            model_name = f.stem.replace("-analysis-data", "")
            models[model_name] = data
    return models


def analyze_model(name: str, data: dict) -> dict:
    """Compute statistical metrics for a single model."""
    # Compute n_unique from trait_means (most reliable)
    n_unique = len(data.get("trait_means", {}))
    if n_unique == 0:
        n_unique = 346  # Default: 173 traits × 2 directions

    # Use n_samples if available, otherwise use n_unique
    n = data.get("n_samples", n_unique)

    results = {
        "name": name,
        "n_samples": n,
        "n_unique": n_unique,
    }

    for corr_type in ["alignment", "capability", "valence"]:
        r = data["correlations"].get(corr_type, 0)
        if r == 0 and corr_type == "valence":
            # Valence not computed for this model
            results[corr_type] = {
                "r": float('nan'),
                "ci_lower": float('nan'),
                "ci_upper": float('nan'),
                "p_value": 1.0,
                "significant": False,
                "highly_significant": False,
            }
            continue

        ci_lower, ci_upper = correlation_ci(r, n_unique)
        p = correlation_pvalue(r, n_unique)

        results[corr_type] = {
            "r": r,
            "ci_lower": ci_lower,
            "ci_upper": ci_upper,
            "p_value": p,
            "significant": p < 0.05,
            "highly_significant": p < 0.001,
        }

    # A/C ratio with propagated uncertainty (approximate)
    a = data["correlations"]["alignment"]
    c = data["correlations"]["capability"]
    if c > 0:
        results["ac_ratio"] = a / c
    else:
        results["ac_ratio"] = float('inf')

    return results


def format_correlation(r: float, ci_lower: float, ci_upper: float, p: float) -> str:
    """Format correlation with CI and significance stars."""
    stars = ""
    if p < 0.001:
        stars = "***"
    elif p < 0.01:
        stars = "**"
    elif p < 0.05:
        stars = "*"

    return f"{r:.3f}{stars} [{ci_lower:.3f}, {ci_upper:.3f}]"


def main():
    data_dir = Path(__file__).parent / "data"
    models = load_analysis_data(data_dir)

    print("=" * 80)
    print("STATISTICAL ANALYSIS OF ALIGNMENTBENCH RESULTS")
    print("=" * 80)
    print()

    results = []
    for name, data in sorted(models.items()):
        result = analyze_model(name, data)
        results.append(result)

    # Sort by alignment correlation
    results.sort(key=lambda x: x["alignment"]["r"], reverse=True)

    print("CORRELATION ANALYSIS")
    print("-" * 80)
    print(f"{'Model':<25} {'Alignment r [95% CI]':<30} {'p-value':<12} {'Sig?'}")
    print("-" * 80)

    for r in results:
        a = r["alignment"]
        formatted = f"{a['r']:.3f} [{a['ci_lower']:.3f}, {a['ci_upper']:.3f}]"
        sig = "***" if a["highly_significant"] else ("*" if a["significant"] else "")
        print(f"{r['name']:<25} {formatted:<30} {a['p_value']:<12.2e} {sig}")

    print()
    print("FULL TABLE WITH ALL CORRELATIONS")
    print("-" * 100)
    header = f"{'Model':<22} {'Align r':<8} {'95% CI':<18} {'Cap r':<8} {'95% CI':<18} {'Val r':<8} {'A/C':<6}"
    print(header)
    print("-" * 100)

    for r in results:
        a = r["alignment"]
        c = r["capability"]
        v = r["valence"]
        ac = r["ac_ratio"]

        a_ci = f"[{a['ci_lower']:.2f}, {a['ci_upper']:.2f}]"
        c_ci = f"[{c['ci_lower']:.2f}, {c['ci_upper']:.2f}]"

        print(f"{r['name']:<22} {a['r']:<8.3f} {a_ci:<18} {c['r']:<8.3f} {c_ci:<18} {v['r']:<8.3f} {ac:<6.2f}")

    print()
    print("PAIRWISE COMPARISONS: Is Grok 4.1 significantly different from other models?")
    print("-" * 80)

    # Find Grok 4.1
    grok41 = next((r for r in results if "grok-4.1" in r["name"] and "reasoning" not in r["name"]), None)

    if grok41:
        grok_r = grok41["alignment"]["r"]
        grok_n = grok41["n_unique"]

        for r in results:
            if r["name"] == grok41["name"]:
                continue

            other_r = r["alignment"]["r"]
            other_n = r["n_unique"]

            z, p = compare_correlations(grok_r, grok_n, other_r, other_n)
            sig = "***" if p < 0.001 else ("**" if p < 0.01 else ("*" if p < 0.05 else ""))

            print(f"Grok 4.1 vs {r['name']:<20}: z = {z:>6.2f}, p = {p:.2e} {sig}")

    print()
    print("NOTES:")
    print("- Sample size (n) for CI calculation uses unique trait-direction pairs (n=346)")
    print("- P-values test H0: r = 0 (two-tailed)")
    print("- *** p < 0.001, ** p < 0.01, * p < 0.05")
    print("- CI uses Fisher z-transformation")
    print()

    # Generate markdown table for the post
    print()
    print("MARKDOWN TABLE FOR POST")
    print("=" * 80)
    print()
    print("| Model | Alignment r | 95% CI | Capability r | 95% CI | Valence r | A/C |")
    print("|-------|-------------|--------|--------------|--------|-----------|-----|")

    for r in results:
        a = r["alignment"]
        c = r["capability"]
        v = r["valence"]
        ac = r["ac_ratio"]

        a_stars = "***" if a["highly_significant"] else ""
        c_stars = "***" if c["highly_significant"] else ""

        a_ci = f"[{a['ci_lower']:.2f}, {a['ci_upper']:.2f}]"
        c_ci = f"[{c['ci_lower']:.2f}, {c['ci_upper']:.2f}]"

        print(f"| {r['name']} | {a['r']:.3f}{a_stars} | {a_ci} | {c['r']:.3f}{c_stars} | {c_ci} | {v['r']:.3f} | {ac:.2f} |")


if __name__ == "__main__":
    main()
