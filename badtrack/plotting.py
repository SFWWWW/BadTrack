"""300 DPI publication-grade academic plots for BadTrack singles/doubles gaze comparisons."""

from __future__ import annotations

from pathlib import Path
from typing import Mapping, Sequence

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from badtrack.aoi import AOI_LABELS_EN, DOUBLES_AOIS, SINGLES_AOIS
from badtrack.metrics import (
    SessionMetrics,
    compute_event_locked_aoi_profile,
    extract_event_locked_trials,
)
from badtrack.models import SessionData
from badtrack.stats import GroupStatResult

_CAPTAIN_COLOR = "#1D4ED8"
_NOVICE_COLOR = "#EA580C"


def _apply_paper_style() -> None:
    plt.rcParams.update(
        {
            "font.size": 9.5,
            "axes.titlesize": 11,
            "axes.titleweight": "bold",
            "axes.labelsize": 9.5,
            "axes.spines.top": False,
            "axes.spines.right": False,
            "figure.facecolor": "white",
            "axes.facecolor": "white",
            "savefig.dpi": 300,
        }
    )


def plot_aoi_distribution(
    singles_captains: Sequence[SessionMetrics],
    singles_novices: Sequence[SessionMetrics],
    doubles_captains: Sequence[SessionMetrics],
    doubles_novices: Sequence[SessionMetrics],
    out_path: str | Path,
) -> Path:
    """Figure 1: Pre-contact [-500, 0 ms] AOI dwell distribution (Captain vs. Novice, Singles & Doubles)."""
    _apply_paper_style()
    fig, axes = plt.subplots(1, 2, figsize=(12.5, 4.8), sharey=True)

    panels = [
        (axes[0], "Singles: Pre-Contact [-500, 0 ms] AOI Dwell", SINGLES_AOIS, singles_captains, singles_novices),
        (axes[1], "Doubles: Pre-Contact [-500, 0 ms] AOI Dwell", DOUBLES_AOIS, doubles_captains, doubles_novices),
    ]
    for ax, title, vocab, caps, novs in panels:
        x = np.arange(len(vocab))
        w = 0.36
        c_means = [float(np.mean([m.aoi_dwell_pre.get(a, 0.0) for m in caps])) * 100 for a in vocab]
        c_sds = [float(np.std([m.aoi_dwell_pre.get(a, 0.0) for m in caps])) * 100 for a in vocab]
        n_means = [float(np.mean([m.aoi_dwell_pre.get(a, 0.0) for m in novs])) * 100 for a in vocab]
        n_sds = [float(np.std([m.aoi_dwell_pre.get(a, 0.0) for m in novs])) * 100 for a in vocab]

        ax.bar(x - w / 2, c_means, w, yerr=c_sds, capsize=3, color=_CAPTAIN_COLOR, alpha=0.88, label="Captain")
        ax.bar(x + w / 2, n_means, w, yerr=n_sds, capsize=3, color=_NOVICE_COLOR, alpha=0.88, label="Novice")
        ax.set_title(title)
        ax.set_xticks(x)
        ax.set_xticklabels([AOI_LABELS_EN.get(a, a) for a in vocab], rotation=32, ha="right")
        ax.grid(axis="y", linestyle="--", alpha=0.35)
        ax.legend(frameon=False)

    axes[0].set_ylabel("Dwell Time Proportion (%)")
    fig.tight_layout()
    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out, dpi=300, bbox_inches="tight")
    plt.close(fig)
    return out


def plot_event_locked_timeline(
    captain_sessions: Sequence[SessionData],
    novice_sessions: Sequence[SessionData],
    discipline: str,
    out_path: str | Path,
) -> Path:
    """Figure 2: Event-locked [-500, +300 ms] AOI temporal probability heatmaps aligned at t=0."""
    _apply_paper_style()
    vocab = list(DOUBLES_AOIS if discipline == "doubles" else SINGLES_AOIS)

    cap_trials = []
    for s in captain_sessions:
        tr, _ = extract_event_locked_trials(s)
        cap_trials.extend(tr)
    nov_trials = []
    for s in novice_sessions:
        tr, _ = extract_event_locked_trials(s)
        nov_trials.extend(tr)

    centers, cap_mat = compute_event_locked_aoi_profile(cap_trials, vocab)
    _, nov_mat = compute_event_locked_aoi_profile(nov_trials, vocab)

    fig, axes = plt.subplots(1, 2, figsize=(12.2, 4.6), sharey=True)
    vmax = max(0.55, float(max(cap_mat.max(), nov_mat.max())))
    for ax, mat, title in [
        (axes[0], cap_mat, f"Captain ({discipline.title()}): Event-Locked Gaze"),
        (axes[1], nov_mat, f"Novice ({discipline.title()}): Event-Locked Gaze"),
    ]:
        im = ax.imshow(
            mat * 100.0,
            aspect="auto",
            origin="upper",
            cmap="YlGnBu",
            vmin=0.0,
            vmax=vmax * 100.0,
            extent=[centers[0] - 25.0, centers[-1] + 25.0, len(vocab) - 0.5, -0.5],
        )
        ax.axvline(0.0, color="#DC2626", linestyle="--", linewidth=1.6, label="Racket-Shuttle Contact (t=0)")
        ax.set_title(title)
        ax.set_xlabel("Time Relative to Opponent Contact (ms)")
        ax.legend(loc="lower left", frameon=True, facecolor="white", framealpha=0.85, fontsize=8)

    axes[0].set_yticks(np.arange(len(vocab)))
    axes[0].set_yticklabels([AOI_LABELS_EN.get(a, a) for a in vocab])
    cbar = fig.colorbar(im, ax=axes.ravel().tolist(), shrink=0.88, pad=0.02)
    cbar.set_label("Gaze Probability (%)")
    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out, dpi=300, bbox_inches="tight")
    plt.close(fig)
    return out


def plot_transition_matrices(
    captain_metrics: Sequence[SessionMetrics],
    novice_metrics: Sequence[SessionMetrics],
    discipline: str,
    out_path: str | Path,
) -> Path:
    """Figure 3: First-order Markov AOI transition probability heatmaps (Captain vs. Novice)."""
    _apply_paper_style()
    vocab = captain_metrics[0].aoi_vocab
    c_mat = np.mean([np.asarray(m.transition_matrix) for m in captain_metrics], axis=0)
    n_mat = np.mean([np.asarray(m.transition_matrix) for m in novice_metrics], axis=0)

    fig, axes = plt.subplots(1, 2, figsize=(12.0, 5.2), sharey=True)
    labels = [AOI_LABELS_EN.get(a, a) for a in vocab]
    for ax, mat, title in [
        (axes[0], c_mat, f"Captain Markov Transitions ({discipline.title()})"),
        (axes[1], n_mat, f"Novice Markov Transitions ({discipline.title()})"),
    ]:
        im = ax.imshow(mat, cmap="magma_r", vmin=0.0, vmax=0.65)
        ax.set_title(title)
        ax.set_xticks(np.arange(len(vocab)))
        ax.set_xticklabels(labels, rotation=40, ha="right", fontsize=8)
        ax.set_xlabel("To AOI")
    axes[0].set_yticks(np.arange(len(vocab)))
    axes[0].set_yticklabels(labels, fontsize=8)
    axes[0].set_ylabel("From AOI")
    cbar = fig.colorbar(im, ax=axes.ravel().tolist(), shrink=0.84, pad=0.02)
    cbar.set_label("Transition Probability P(j | i)")

    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out, dpi=300, bbox_inches="tight")
    plt.close(fig)
    return out


def plot_qe_and_entropy(
    captain_metrics: Sequence[SessionMetrics],
    novice_metrics: Sequence[SessionMetrics],
    stats_lookup: Mapping[str, GroupStatResult],
    discipline: str,
    out_path: str | Path,
) -> Path:
    """Figure 4: Quiet Eye duration, SGE, and GTE comparison with Mann-Whitney p and Cliff's delta."""
    _apply_paper_style()
    fig, axes = plt.subplots(1, 3, figsize=(11.8, 4.2))
    specs = [
        ("qe_duration_ms", "Quiet Eye Duration (ms)"),
        ("sge", "Stationary Gaze Entropy (SGE)"),
        ("gte", "Gaze Transition Entropy (GTE)"),
    ]
    for ax, (key, ylabel) in zip(axes, specs):
        c_vals = [float(getattr(m, key)) for m in captain_metrics]
        n_vals = [float(getattr(m, key)) for m in novice_metrics]
        bp = ax.boxplot(
            [c_vals, n_vals],
            tick_labels=["Captain", "Novice"],
            patch_artist=True,
            widths=0.45,
            medianprops={"color": "#111827", "linewidth": 1.6},
        )
        bp["boxes"][0].set_facecolor(_CAPTAIN_COLOR)
        bp["boxes"][0].set_alpha(0.35)
        bp["boxes"][1].set_facecolor(_NOVICE_COLOR)
        bp["boxes"][1].set_alpha(0.35)

        ax.scatter(np.full(len(c_vals), 1.0), c_vals, color=_CAPTAIN_COLOR, s=42, zorder=3)
        ax.scatter(np.full(len(n_vals), 2.0), n_vals, color=_NOVICE_COLOR, s=42, zorder=3)
        ax.set_ylabel(ylabel)
        ax.grid(axis="y", linestyle="--", alpha=0.35)
        st = stats_lookup.get(key)
        if st is not None:
            ax.set_title(f"{discipline.title()}\np={st.p_value:.3g}, δ={st.cliffs_delta:+.2f} ({st.effect_magnitude})", fontsize=9.5)

    fig.tight_layout()
    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out, dpi=300, bbox_inches="tight")
    plt.close(fig)
    return out


def plot_singles_to_doubles_transfer(
    transfer_rows: Sequence[Mapping[str, float | str]],
    out_path: str | Path,
) -> Path:
    """Figure 5: Singles -> Doubles visual adaptation (Doubles Awareness Ratio vs. SGE shift)."""
    _apply_paper_style()
    fig, ax = plt.subplots(figsize=(6.8, 4.8))
    for group, color, marker, label in [
        ("captain", _CAPTAIN_COLOR, "o", "Captain"),
        ("novice", _NOVICE_COLOR, "^", "Novice"),
    ]:
        rows = [r for r in transfer_rows if r["skill_group"] == group]
        xs = [float(r["doubles_awareness_ratio"]) * 100.0 for r in rows]
        ys = [float(r["delta_sge"]) for r in rows]
        ax.scatter(xs, ys, color=color, marker=marker, s=85, alpha=0.9, label=label, edgecolors="white", linewidths=0.8)
        for r, x, y in zip(rows, xs, ys):
            ax.annotate(str(r["player_id"]), (x, y), xytext=(5, 4), textcoords="offset points", fontsize=7.5, alpha=0.85)

    ax.axhline(0.0, color="#6B7280", linestyle=":", linewidth=1.1)
    ax.set_title("Singles → Doubles Visual Strategy Adaptation")
    ax.set_xlabel("Doubles Tactical Awareness AOI Dwell (%) [Partner + Opp Partner + Seam]")
    ax.set_ylabel("Entropy Shift ΔSGE (Doubles − Singles)")
    ax.grid(True, linestyle="--", alpha=0.35)
    ax.legend(frameon=False)
    fig.tight_layout()

    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out, dpi=300, bbox_inches="tight")
    plt.close(fig)
    return out
