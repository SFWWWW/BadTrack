"""Small-sample non-parametric statistical testing, effect sizes, and Benjamini-Hochberg FDR correction."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any, Sequence

import numpy as np
from scipy import stats as sp_stats

from badtrack.metrics import SessionMetrics


@dataclass(slots=True)
class GroupStatResult:
    metric: str
    captain_mean: float
    captain_median: float
    novice_mean: float
    novice_median: float
    u_statistic: float
    p_value: float
    q_value_fdr: float
    cliffs_delta: float
    effect_magnitude: str
    cohens_d: float

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def cliffs_delta(group_a: Sequence[float], group_b: Sequence[float]) -> tuple[float, str]:
    """Compute Cliff's delta non-parametric effect size in [-1, 1] and Romano et al. magnitude label."""
    a = np.asarray(group_a, dtype=np.float64)
    b = np.asarray(group_b, dtype=np.float64)
    if a.size == 0 or b.size == 0:
        return 0.0, "negligible"
    diff = a[:, None] - b[None, :]
    delta = float((np.sum(diff > 0) - np.sum(diff < 0)) / (a.size * b.size))
    abs_d = abs(delta)
    if abs_d < 0.147:
        mag = "negligible"
    elif abs_d < 0.33:
        mag = "small"
    elif abs_d < 0.474:
        mag = "medium"
    else:
        mag = "large"
    return delta, mag


def cohens_d(group_a: Sequence[float], group_b: Sequence[float]) -> float:
    """Compute pooled-SD Cohen's d effect size."""
    a = np.asarray(group_a, dtype=np.float64)
    b = np.asarray(group_b, dtype=np.float64)
    if a.size < 2 or b.size < 2:
        return 0.0
    va = float(np.var(a, ddof=1))
    vb = float(np.var(b, ddof=1))
    pooled = np.sqrt(((a.size - 1) * va + (b.size - 1) * vb) / max(a.size + b.size - 2, 1))
    if pooled < 1e-12:
        return 0.0
    return float((np.mean(a) - np.mean(b)) / pooled)


def mann_whitney_u_test(group_a: Sequence[float], group_b: Sequence[float]) -> tuple[float, float]:
    """Two-sided exact/asymptotic Mann-Whitney U test suitable for small club cohorts."""
    a = np.asarray(group_a, dtype=np.float64)
    b = np.asarray(group_b, dtype=np.float64)
    if a.size == 0 or b.size == 0:
        return 0.0, 1.0
    if np.allclose(a, a[0]) and np.allclose(b, a[0]):
        return 0.5 * float(a.size * b.size), 1.0
    res = sp_stats.mannwhitneyu(a, b, alternative="two-sided")
    p_val = 1.0 if np.isnan(res.pvalue) else float(res.pvalue)
    return float(res.statistic), p_val


def wilcoxon_signed_rank_test(
    paired_a: Sequence[float],
    paired_b: Sequence[float],
) -> tuple[float, float]:
    """Two-sided Wilcoxon signed-rank test for within-subject singles vs doubles or pre vs post."""
    a = np.asarray(paired_a, dtype=np.float64)
    b = np.asarray(paired_b, dtype=np.float64)
    if a.size != b.size or a.size == 0:
        return 0.0, 1.0
    diff = a - b
    if np.allclose(diff, 0.0):
        return 0.0, 1.0
    res = sp_stats.wilcoxon(diff, alternative="two-sided", zero_method="wilcox")
    return float(res.statistic), float(res.pvalue)


def benjamini_hochberg_fdr(p_values: Sequence[float]) -> list[float]:
    """Adjust raw p-values via Benjamini-Hochberg false discovery rate control."""
    m = len(p_values)
    if m == 0:
        return []
    arr = np.asarray(p_values, dtype=np.float64)
    order = np.argsort(arr)
    ranked = arr[order]
    q = np.empty(m, dtype=np.float64)
    running_min = 1.0
    for i in range(m - 1, -1, -1):
        val = ranked[i] * m / (i + 1)
        running_min = min(running_min, val)
        q[i] = running_min
    out = np.empty(m, dtype=np.float64)
    out[order] = np.clip(q, 0.0, 1.0)
    return out.tolist()


CORE_COMPARISON_METRICS: tuple[str, ...] = (
    "anticipatory_cue_ratio",
    "racket_wrist_pre_ratio",
    "shuttle_pre_ratio",
    "doubles_awareness_ratio",
    "first_fixation_cue_rate",
    "qe_duration_ms",
    "qe_onset_rel_ms",
    "sge",
    "gte",
    "mean_fixation_duration_ms",
    "js_divergence_to_captain",
    "scanmatch_to_captain",
)


def compare_captain_vs_novice(
    captain_sessions: Sequence[SessionMetrics],
    novice_sessions: Sequence[SessionMetrics],
    metric_names: Sequence[str] = CORE_COMPARISON_METRICS,
) -> list[GroupStatResult]:
    """Compare captain and novice session cohorts with Mann-Whitney U, Cliff's delta, Cohen's d, and FDR."""
    raw_rows: list[dict[str, Any]] = []
    for name in metric_names:
        c_vals = [float(getattr(m, name)) for m in captain_sessions if getattr(m, name) is not None]
        n_vals = [float(getattr(m, name)) for m in novice_sessions if getattr(m, name) is not None]
        if not c_vals or not n_vals:
            continue
        u_stat, p_val = mann_whitney_u_test(c_vals, n_vals)
        delta, mag = cliffs_delta(c_vals, n_vals)
        d_val = cohens_d(c_vals, n_vals)
        raw_rows.append(
            {
                "metric": name,
                "captain_mean": float(np.mean(c_vals)),
                "captain_median": float(np.median(c_vals)),
                "novice_mean": float(np.mean(n_vals)),
                "novice_median": float(np.median(n_vals)),
                "u_statistic": u_stat,
                "p_value": p_val,
                "cliffs_delta": delta,
                "effect_magnitude": mag,
                "cohens_d": d_val,
            }
        )

    q_vals = benjamini_hochberg_fdr([r["p_value"] for r in raw_rows])
    return [
        GroupStatResult(
            metric=row["metric"],
            captain_mean=row["captain_mean"],
            captain_median=row["captain_median"],
            novice_mean=row["novice_mean"],
            novice_median=row["novice_median"],
            u_statistic=row["u_statistic"],
            p_value=row["p_value"],
            q_value_fdr=q_val,
            cliffs_delta=row["cliffs_delta"],
            effect_magnitude=row["effect_magnitude"],
            cohens_d=row["cohens_d"],
        )
        for row, q_val in zip(raw_rows, q_vals)
    ]
