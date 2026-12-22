"""Four-dimensional badminton gaze comparison algorithms: Event-locked AOI, Quiet Eye, SGE/GTE, JS/KL divergence, ScanMatch, and singles->doubles transfer."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Mapping, Sequence

import numpy as np

from badtrack.aoi import (
    ANTICIPATORY_CUE_AOIS,
    CORE_TASK_AOIS,
    DOUBLES_EXCLUSIVE_AOIS,
    get_aoi_vocab,
)
from badtrack.eye_pipeline import detect_fixations_ivt
from badtrack.models import Fixation, GazeSample, SessionData, TrialData

# Semantic similarity matrix groups for ScanMatch alignment
_AOI_SEMANTIC_GROUP: dict[str, int] = {
    "opp_racket_wrist": 1,
    "opp_arm": 1,
    "opp_trunk": 2,
    "opp_head_legs": 3,
    "shuttle": 4,
    "net_space": 5,
    "seam_space": 5,
    "partner": 6,
    "opp_partner": 2,
    "background": 9,
}


@dataclass(slots=True)
class QuietEyeResult:
    duration_ms: float
    onset_rel_ms: float  # Negative = starts before opponent racket-shuttle contact
    aoi: str
    found: bool


@dataclass(slots=True)
class SessionMetrics:
    session_id: str
    player_id: str
    skill_group: str
    discipline: str
    phase: str
    total_hits: int
    valid_trials: int
    valid_trial_rate: float
    aoi_dwell_full: dict[str, float]
    aoi_dwell_pre: dict[str, float]  # [-500, 0] ms before contact
    aoi_dwell_post: dict[str, float]  # [0, +300] ms after contact
    anticipatory_cue_ratio: float  # Pre-contact dwell on racket_wrist + arm + trunk
    racket_wrist_pre_ratio: float  # Pre-contact dwell specifically on opp_racket_wrist
    shuttle_pre_ratio: float  # Pre-contact shuttle-chasing ratio
    doubles_awareness_ratio: float  # Full-window partner + opp_partner + seam_space
    first_fixation_cue_rate: float  # Fraction of trials whose first pre-contact fixation hits kinematic cues
    mean_fixation_count: float
    mean_fixation_duration_ms: float
    qe_duration_ms: float
    qe_onset_rel_ms: float
    qe_detection_rate: float
    sge: float  # Normalized Stationary Gaze Entropy [0, 1]
    gte: float  # Normalized Gaze Transition Entropy [0, 1]
    transition_matrix: list[list[float]] = field(default_factory=list)
    aoi_vocab: list[str] = field(default_factory=list)
    representative_scanpath: list[str] = field(default_factory=list)
    js_divergence_to_captain: float | None = None
    kl_divergence_to_captain: float | None = None
    scanmatch_to_captain: float | None = None
    visual_similarity_score: float | None = None  # Composite 0..100 score vs captain benchmark

    def to_flat_dict(self) -> dict[str, Any]:
        flat = {
            "session_id": self.session_id,
            "player_id": self.player_id,
            "skill_group": self.skill_group,
            "discipline": self.discipline,
            "phase": self.phase,
            "total_hits": self.total_hits,
            "valid_trials": self.valid_trials,
            "valid_trial_rate": round(self.valid_trial_rate, 4),
            "anticipatory_cue_ratio": round(self.anticipatory_cue_ratio, 4),
            "racket_wrist_pre_ratio": round(self.racket_wrist_pre_ratio, 4),
            "shuttle_pre_ratio": round(self.shuttle_pre_ratio, 4),
            "doubles_awareness_ratio": round(self.doubles_awareness_ratio, 4),
            "first_fixation_cue_rate": round(self.first_fixation_cue_rate, 4),
            "mean_fixation_count": round(self.mean_fixation_count, 3),
            "mean_fixation_duration_ms": round(self.mean_fixation_duration_ms, 2),
            "qe_duration_ms": round(self.qe_duration_ms, 2),
            "qe_onset_rel_ms": round(self.qe_onset_rel_ms, 2),
            "qe_detection_rate": round(self.qe_detection_rate, 4),
            "sge": round(self.sge, 4),
            "gte": round(self.gte, 4),
            "js_divergence_to_captain": (
                None
                if self.js_divergence_to_captain is None
                else round(self.js_divergence_to_captain, 4)
            ),
            "scanmatch_to_captain": (
                None if self.scanmatch_to_captain is None else round(self.scanmatch_to_captain, 4)
            ),
            "visual_similarity_score": (
                None
                if self.visual_similarity_score is None
                else round(self.visual_similarity_score, 2)
            ),
        }
        for aoi, val in self.aoi_dwell_pre.items():
            flat[f"pre_{aoi}"] = round(val, 4)
        return flat

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def extract_event_locked_trials(
    session: SessionData,
    pre_ms: float = 500.0,
    post_ms: float = 300.0,
    min_valid_ratio: float = 0.70,
    min_confidence: float = 0.5,
) -> tuple[list[TrialData], int]:
    """Slice a continuous session into event-locked trials around each opponent hit (t = 0).

    Returns (valid_trials, total_hits). Trials with <min_valid_ratio valid samples are excluded.
    """
    if not session.hits or not session.samples:
        return [], len(session.hits)

    samples = sorted(session.samples, key=lambda s: s.timestamp_us)
    ts_arr = np.array([s.timestamp_us for s in samples], dtype=np.int64)
    pre_us = int(pre_ms * 1000.0)
    post_us = int(post_ms * 1000.0)

    valid_trials: list[TrialData] = []
    for hit in session.hits:
        lo = int(np.searchsorted(ts_arr, hit.contact_ts_us - pre_us, side="left"))
        hi = int(np.searchsorted(ts_arr, hit.contact_ts_us + post_us, side="right"))
        seg = samples[lo:hi]
        if len(seg) < 6:
            continue
        good = sum(1 for s in seg if s.confidence >= min_confidence)
        if (good / len(seg)) < min_valid_ratio:
            continue
        fixations = detect_fixations_ivt(
            seg,
            hfov_deg=session.hfov_deg,
            vfov_deg=session.vfov_deg,
            min_confidence=min_confidence,
        )
        valid_trials.append(
            TrialData(
                hit=hit,
                discipline=session.discipline,
                samples=seg,
                fixations=fixations,
            )
        )
    return valid_trials, len(session.hits)


def compute_aoi_dwell_distribution(
    samples: Sequence[GazeSample],
    aoi_vocab: Sequence[str],
    min_confidence: float = 0.5,
) -> dict[str, float]:
    """Compute normalized dwell proportion per semantic AOI."""
    counts = {aoi: 0.0 for aoi in aoi_vocab}
    valid = [s for s in samples if s.confidence >= min_confidence]
    if not valid:
        return counts
    for s in valid:
        key = s.aoi if s.aoi in counts else "background"
        counts[key] += 1.0
    total = sum(counts.values())
    if total <= 0:
        return counts
    return {k: v / total for k, v in counts.items()}


def compute_event_locked_aoi_profile(
    trials: Sequence[TrialData],
    aoi_vocab: Sequence[str],
    bin_ms: float = 50.0,
    pre_ms: float = 500.0,
    post_ms: float = 300.0,
    min_confidence: float = 0.5,
) -> tuple[np.ndarray, np.ndarray]:
    """Compute time-binned AOI probability matrix of shape (len(aoi_vocab), n_bins) aligned to t=0."""
    edges = np.arange(-pre_ms, post_ms + 1e-6, bin_ms, dtype=np.float64)
    n_bins = max(1, len(edges) - 1)
    centers = 0.5 * (edges[:-1] + edges[1:])
    aoi_idx = {a: i for i, a in enumerate(aoi_vocab)}
    mat = np.zeros((len(aoi_vocab), n_bins), dtype=np.float64)

    for trial in trials:
        t0 = trial.hit.contact_ts_us
        for s in trial.samples:
            if s.confidence < min_confidence:
                continue
            rel_ms = (s.timestamp_us - t0) / 1000.0
            b = int(np.floor((rel_ms + pre_ms) / bin_ms))
            if 0 <= b < n_bins:
                idx = aoi_idx.get(s.aoi, aoi_idx.get("background", len(aoi_vocab) - 1))
                mat[idx, b] += 1.0

    col_sums = mat.sum(axis=0, keepdims=True)
    col_sums[col_sums == 0.0] = 1.0
    return centers, mat / col_sums


def compute_quiet_eye(
    fixations: Sequence[Fixation],
    contact_ts_us: int,
    min_duration_ms: float = 100.0,
    max_dispersion_deg: float = 3.0,
    window_start_rel_ms: float = -480.0,
    window_end_rel_ms: float = 150.0,
) -> QuietEyeResult:
    """Identify the final sustained task-relevant fixation (Quiet Eye) prior to movement initiation."""
    candidates: list[Fixation] = []
    for fx in fixations:
        onset_rel_ms = (fx.start_us - contact_ts_us) / 1000.0
        offset_rel_ms = (fx.end_us - contact_ts_us) / 1000.0
        if fx.aoi not in CORE_TASK_AOIS:
            continue
        if fx.duration_ms < min_duration_ms or fx.dispersion_deg > max_dispersion_deg:
            continue
        if offset_rel_ms < window_start_rel_ms or onset_rel_ms > window_end_rel_ms:
            continue
        candidates.append(fx)

    if not candidates:
        return QuietEyeResult(duration_ms=0.0, onset_rel_ms=0.0, aoi="none", found=False)

    # Final qualifying fixation before/around contact
    qe = max(candidates, key=lambda f: f.start_us)
    return QuietEyeResult(
        duration_ms=float(qe.duration_ms),
        onset_rel_ms=float((qe.start_us - contact_ts_us) / 1000.0),
        aoi=qe.aoi,
        found=True,
    )


def compute_markov_transition_matrix(
    fixation_sequences: Sequence[Sequence[Fixation]],
    aoi_vocab: Sequence[str],
) -> np.ndarray:
    """Compute first-order AOI Markov transition probability matrix P[i, j] = P(j | i)."""
    n = len(aoi_vocab)
    idx = {a: i for i, a in enumerate(aoi_vocab)}
    counts = np.zeros((n, n), dtype=np.float64)
    for seq in fixation_sequences:
        for k in range(len(seq) - 1):
            a = idx.get(seq[k].aoi, idx.get("background", n - 1))
            b = idx.get(seq[k + 1].aoi, idx.get("background", n - 1))
            counts[a, b] += 1.0
    row_sums = counts.sum(axis=1, keepdims=True)
    probs = np.divide(counts, row_sums, out=np.zeros_like(counts), where=row_sums > 0)
    return probs


def compute_gaze_entropies(
    dwell_dist: Mapping[str, float],
    transition_matrix: np.ndarray,
    aoi_vocab: Sequence[str],
) -> tuple[float, float]:
    """Compute normalized Stationary Gaze Entropy (SGE) and Gaze Transition Entropy (GTE) in [0, 1]."""
    n = len(aoi_vocab)
    if n <= 1:
        return 0.0, 0.0
    max_h = float(np.log2(n))
    p = np.array([max(0.0, float(dwell_dist.get(a, 0.0))) for a in aoi_vocab], dtype=np.float64)
    total = p.sum()
    if total <= 0:
        return 0.0, 0.0
    p /= total

    nz = p > 0
    sge = float(-np.sum(p[nz] * np.log2(p[nz])) / max_h)

    t_mat = np.asarray(transition_matrix, dtype=np.float64)
    gte_raw = 0.0
    for i in range(n):
        if p[i] <= 0:
            continue
        row = t_mat[i]
        rnz = row > 0
        if np.any(rnz):
            gte_raw += -p[i] * float(np.sum(row[rnz] * np.log2(row[rnz])))
    gte = float(np.clip(gte_raw / max_h, 0.0, 1.0))
    return float(np.clip(sge, 0.0, 1.0)), gte


def compute_js_kl_divergence(
    dist_p: Mapping[str, float],
    dist_q: Mapping[str, float],
    aoi_vocab: Sequence[str],
    eps: float = 1e-6,
) -> tuple[float, float]:
    """Compute base-2 Jensen-Shannon divergence in [0, 1] and smoothed KL(P || Q)."""
    p = np.array([max(0.0, float(dist_p.get(a, 0.0))) for a in aoi_vocab], dtype=np.float64) + eps
    q = np.array([max(0.0, float(dist_q.get(a, 0.0))) for a in aoi_vocab], dtype=np.float64) + eps
    p /= p.sum()
    q /= q.sum()
    m = 0.5 * (p + q)
    kl_pq = float(np.sum(p * np.log2(p / q)))
    js = 0.5 * float(np.sum(p * np.log2(p / m))) + 0.5 * float(np.sum(q * np.log2(q / m)))
    return float(np.clip(js, 0.0, 1.0)), max(0.0, kl_pq)


def encode_scanpath(fixations: Sequence[Fixation], bin_ms: float = 50.0) -> list[str]:
    """Encode fixations into duration-weighted AOI symbol sequence (ScanMatch temporal binning)."""
    seq: list[str] = []
    for fx in fixations:
        reps = max(1, int(round(fx.duration_ms / bin_ms)))
        seq.extend([fx.aoi] * reps)
    return seq


def _aoi_substitution_score(aoi_a: str, aoi_b: str) -> float:
    if aoi_a == aoi_b:
        return 2.0
    if _AOI_SEMANTIC_GROUP.get(aoi_a, -1) == _AOI_SEMANTIC_GROUP.get(aoi_b, -2):
        return 0.8
    return -1.0


def compute_scanmatch_similarity(
    seq_a: Sequence[str],
    seq_b: Sequence[str],
    gap_penalty: float = -1.2,
) -> float:
    """Needleman-Wunsch global alignment similarity normalized to [0, 1]."""
    n, m = len(seq_a), len(seq_b)
    if n == 0 or m == 0:
        return 0.0

    dp = np.zeros((n + 1, m + 1), dtype=np.float64)
    for i in range(1, n + 1):
        dp[i, 0] = i * gap_penalty
    for j in range(1, m + 1):
        dp[0, j] = j * gap_penalty

    for i in range(1, n + 1):
        ai = seq_a[i - 1]
        for j in range(1, m + 1):
            sub = dp[i - 1, j - 1] + _aoi_substitution_score(ai, seq_b[j - 1])
            dele = dp[i - 1, j] + gap_penalty
            ins = dp[i, j - 1] + gap_penalty
            dp[i, j] = max(sub, dele, ins)

    raw = float(dp[n, m])
    max_possible = 2.0 * max(n, m)
    min_possible = gap_penalty * max(n, m)
    norm = (raw - min_possible) / max(max_possible - min_possible, 1e-9)
    return float(np.clip(norm, 0.0, 1.0))


def build_captain_reference(captain_metrics: Sequence[SessionMetrics]) -> dict[str, Any]:
    """Aggregate captain cohort sessions into a canonical visual benchmark for one discipline."""
    if not captain_metrics:
        raise ValueError("At least one captain session is required to build a reference benchmark.")
    vocab = captain_metrics[0].aoi_vocab
    pre_mean = {
        a: float(np.mean([m.aoi_dwell_pre.get(a, 0.0) for m in captain_metrics])) for a in vocab
    }
    full_mean = {
        a: float(np.mean([m.aoi_dwell_full.get(a, 0.0) for m in captain_metrics])) for a in vocab
    }
    # Pick median-length representative scanpath among captains
    scanpaths = [m.representative_scanpath for m in captain_metrics if m.representative_scanpath]
    rep_scan = scanpaths[len(scanpaths) // 2] if scanpaths else []
    return {
        "discipline": captain_metrics[0].discipline,
        "aoi_vocab": vocab,
        "aoi_dwell_pre": pre_mean,
        "aoi_dwell_full": full_mean,
        "anticipatory_cue_ratio": float(np.mean([m.anticipatory_cue_ratio for m in captain_metrics])),
        "racket_wrist_pre_ratio": float(np.mean([m.racket_wrist_pre_ratio for m in captain_metrics])),
        "doubles_awareness_ratio": float(np.mean([m.doubles_awareness_ratio for m in captain_metrics])),
        "qe_duration_ms": float(np.mean([m.qe_duration_ms for m in captain_metrics])),
        "qe_onset_rel_ms": float(np.mean([m.qe_onset_rel_ms for m in captain_metrics])),
        "sge": float(np.mean([m.sge for m in captain_metrics])),
        "gte": float(np.mean([m.gte for m in captain_metrics])),
        "representative_scanpath": rep_scan,
    }


def analyze_session(
    session: SessionData,
    captain_reference: Mapping[str, Any] | None = None,
    pre_ms: float = 500.0,
    post_ms: float = 300.0,
) -> SessionMetrics:
    """Run the full 4-dimensional BadTrack comparison pipeline on a recorded session."""
    aoi_vocab = list(get_aoi_vocab(session.discipline))
    trials, total_hits = extract_event_locked_trials(session, pre_ms=pre_ms, post_ms=post_ms)
    valid_trials = len(trials)
    valid_rate = valid_trials / max(total_hits, 1)

    full_samples: list[GazeSample] = []
    pre_samples: list[GazeSample] = []
    post_samples: list[GazeSample] = []
    fix_seqs: list[list[Fixation]] = []
    qe_durs: list[float] = []
    qe_onsets: list[float] = []
    qe_found_cnt = 0
    first_fix_cue_cnt = 0
    all_fix_durs: list[float] = []
    trial_scanpaths: list[list[str]] = []

    for tr in trials:
        t0 = tr.hit.contact_ts_us
        full_samples.extend(tr.samples)
        for s in tr.samples:
            if s.timestamp_us <= t0:
                pre_samples.append(s)
            else:
                post_samples.append(s)
        fix_seqs.append(tr.fixations)
        all_fix_durs.extend([fx.duration_ms for fx in tr.fixations])
        pre_fixes = [fx for fx in tr.fixations if fx.start_us < t0]
        if pre_fixes and pre_fixes[0].aoi in ANTICIPATORY_CUE_AOIS:
            first_fix_cue_cnt += 1
        qe = compute_quiet_eye(tr.fixations, t0)
        if qe.found:
            qe_found_cnt += 1
            qe_durs.append(qe.duration_ms)
            qe_onsets.append(qe.onset_rel_ms)
        sp = encode_scanpath(tr.fixations)
        if sp:
            trial_scanpaths.append(sp)

    dwell_full = compute_aoi_dwell_distribution(full_samples, aoi_vocab)
    dwell_pre = compute_aoi_dwell_distribution(pre_samples, aoi_vocab)
    dwell_post = compute_aoi_dwell_distribution(post_samples, aoi_vocab)

    cue_ratio = sum(dwell_pre.get(a, 0.0) for a in ANTICIPATORY_CUE_AOIS)
    racket_pre = dwell_pre.get("opp_racket_wrist", 0.0)
    shuttle_pre = dwell_pre.get("shuttle", 0.0)
    dbl_ratio = sum(dwell_full.get(a, 0.0) for a in DOUBLES_EXCLUSIVE_AOIS)

    t_mat = compute_markov_transition_matrix(fix_seqs, aoi_vocab)
    sge, gte = compute_gaze_entropies(dwell_full, t_mat, aoi_vocab)

    # Representative scanpath: trial whose ScanMatch average to all other trials in the session is highest
    rep_scanpath: list[str] = []
    if trial_scanpaths:
        # Cap medoid search to first 12 trials for O(1) speed
        subset = trial_scanpaths[:12]
        best_idx = 0
        best_score = -1.0
        for i, sp_i in enumerate(subset):
            sc = float(np.mean([compute_scanmatch_similarity(sp_i, sp_j) for sp_j in subset]))
            if sc > best_score:
                best_score = sc
                best_idx = i
        rep_scanpath = subset[best_idx]

    js_div: float | None = None
    kl_div: float | None = None
    scanmatch: float | None = None
    vis_score: float | None = None
    if captain_reference is not None:
        js_div, kl_div = compute_js_kl_divergence(
            dwell_pre, captain_reference["aoi_dwell_pre"], aoi_vocab
        )
        cap_sp = captain_reference.get("representative_scanpath", [])
        if trial_scanpaths and cap_sp:
            scanmatch = float(
                np.mean([compute_scanmatch_similarity(sp, cap_sp) for sp in trial_scanpaths[:25]])
            )
        else:
            scanmatch = 0.0
        cap_qe = max(float(captain_reference.get("qe_duration_ms", 200.0)), 1.0)
        qe_mean = float(np.mean(qe_durs)) if qe_durs else 0.0
        qe_ratio = float(np.clip(qe_mean / cap_qe, 0.0, 1.0))
        gte_gap = abs(gte - float(captain_reference.get("gte", 0.35)))
        # Composite 0..100 visual alignment score
        vis_score = float(
            np.clip(
                100.0
                * (
                    0.35 * (1.0 - js_div)
                    + 0.25 * scanmatch
                    + 0.25 * qe_ratio
                    + 0.15 * max(0.0, 1.0 - 2.0 * gte_gap)
                ),
                0.0,
                100.0,
            )
        )

    return SessionMetrics(
        session_id=session.session_id,
        player_id=session.player_id,
        skill_group=session.skill_group,
        discipline=session.discipline,
        phase=session.phase,
        total_hits=total_hits,
        valid_trials=valid_trials,
        valid_trial_rate=valid_rate,
        aoi_dwell_full=dwell_full,
        aoi_dwell_pre=dwell_pre,
        aoi_dwell_post=dwell_post,
        anticipatory_cue_ratio=cue_ratio,
        racket_wrist_pre_ratio=racket_pre,
        shuttle_pre_ratio=shuttle_pre,
        doubles_awareness_ratio=dbl_ratio,
        first_fixation_cue_rate=first_fix_cue_cnt / max(valid_trials, 1),
        mean_fixation_count=float(np.mean([len(seq) for seq in fix_seqs])) if fix_seqs else 0.0,
        mean_fixation_duration_ms=float(np.mean(all_fix_durs)) if all_fix_durs else 0.0,
        qe_duration_ms=float(np.mean(qe_durs)) if qe_durs else 0.0,
        qe_onset_rel_ms=float(np.mean(qe_onsets)) if qe_onsets else 0.0,
        qe_detection_rate=qe_found_cnt / max(valid_trials, 1),
        sge=sge,
        gte=gte,
        transition_matrix=t_mat.tolist(),
        aoi_vocab=aoi_vocab,
        representative_scanpath=rep_scanpath,
        js_divergence_to_captain=js_div,
        kl_divergence_to_captain=kl_div,
        scanmatch_to_captain=scanmatch,
        visual_similarity_score=vis_score,
    )


def compute_doubles_transfer(
    singles: SessionMetrics,
    doubles: SessionMetrics,
) -> dict[str, float | str]:
    """Quantify how a player adapts their visual search strategy from singles to doubles."""
    return {
        "player_id": singles.player_id,
        "skill_group": singles.skill_group,
        "doubles_awareness_ratio": doubles.doubles_awareness_ratio,
        "delta_sge": doubles.sge - singles.sge,
        "delta_gte": doubles.gte - singles.gte,
        "delta_cue_ratio": doubles.anticipatory_cue_ratio - singles.anticipatory_cue_ratio,
        "delta_qe_duration_ms": doubles.qe_duration_ms - singles.qe_duration_ms,
        "singles_sge": singles.sge,
        "doubles_sge": doubles.sge,
    }
