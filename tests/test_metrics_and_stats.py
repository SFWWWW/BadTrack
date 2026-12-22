"""Tests for 4D gaze comparison metrics, statistical tests, and pre/post coaching diagnosis."""

from __future__ import annotations

import numpy as np
import pytest

from badtrack.coaching import build_player_diagnosis, compare_pre_post_progress
from badtrack.metrics import (
    analyze_session,
    build_captain_reference,
    compute_doubles_transfer,
    compute_gaze_entropies,
    compute_js_kl_divergence,
    compute_scanmatch_similarity,
)
from badtrack.simulator import simulate_club_study, simulate_session
from badtrack.stats import (
    benjamini_hochberg_fdr,
    cliffs_delta,
    compare_captain_vs_novice,
    wilcoxon_signed_rank_test,
)


def test_entropy_divergence_and_scanmatch_properties():
    vocab = ["a", "b", "c", "d"]
    focused = {"a": 1.0, "b": 0.0, "c": 0.0, "d": 0.0}
    uniform = {"a": 0.25, "b": 0.25, "c": 0.25, "d": 0.25}
    t_det = np.eye(4)
    t_rand = np.full((4, 4), 0.25)

    sge_f, gte_f = compute_gaze_entropies(focused, t_det, vocab)
    sge_u, gte_u = compute_gaze_entropies(uniform, t_rand, vocab)
    assert sge_f == pytest.approx(0.0)
    assert gte_f == pytest.approx(0.0)
    assert sge_u == pytest.approx(1.0)
    assert gte_u == pytest.approx(1.0)

    js_same, kl_same = compute_js_kl_divergence(uniform, uniform, vocab)
    js_diff, _ = compute_js_kl_divergence(focused, uniform, vocab)
    assert js_same < 1e-6 and kl_same < 1e-6
    assert 0.3 < js_diff <= 1.0

    sp_cap = ["opp_trunk", "opp_racket_wrist", "opp_racket_wrist", "opp_racket_wrist", "shuttle"]
    sp_nov = ["background", "opp_head_legs", "shuttle", "background", "shuttle"]
    assert compute_scanmatch_similarity(sp_cap, sp_cap) == pytest.approx(1.0)
    assert compute_scanmatch_similarity(sp_cap, sp_nov) < 0.55


def test_captain_vs_novice_singles_and_doubles_separation():
    sessions = simulate_club_study(num_captains=3, num_novices=6, hits_per_session=35, seed=99)
    s_caps = [s for s in sessions if s.discipline == "singles" and s.skill_group == "captain"]
    s_novs = [s for s in sessions if s.discipline == "singles" and s.skill_group == "novice"]
    d_caps = [s for s in sessions if s.discipline == "doubles" and s.skill_group == "captain"]
    d_novs = [s for s in sessions if s.discipline == "doubles" and s.skill_group == "novice"]

    ref_s = build_captain_reference([analyze_session(s) for s in s_caps])
    ref_d = build_captain_reference([analyze_session(s) for s in d_caps])

    cm_s = [analyze_session(s, captain_reference=ref_s) for s in s_caps]
    nm_s = [analyze_session(s, captain_reference=ref_s) for s in s_novs]
    cm_d = [analyze_session(s, captain_reference=ref_d) for s in d_caps]
    nm_d = [analyze_session(s, captain_reference=ref_d) for s in d_novs]

    stats_s = {r.metric: r for r in compare_captain_vs_novice(cm_s, nm_s)}
    stats_d = {r.metric: r for r in compare_captain_vs_novice(cm_d, nm_d)}

    # Captains show higher anticipatory cue ratio, longer Quiet Eye, higher ScanMatch, lower GTE
    assert stats_s["anticipatory_cue_ratio"].captain_mean > stats_s["anticipatory_cue_ratio"].novice_mean + 0.25
    assert stats_s["qe_duration_ms"].captain_mean > stats_s["qe_duration_ms"].novice_mean + 45.0
    assert stats_s["gte"].captain_mean < stats_s["gte"].novice_mean
    assert stats_s["anticipatory_cue_ratio"].effect_magnitude == "large"

    # In doubles, captains allocate substantially more attention to partner/opp_partner/seam_space
    assert stats_d["doubles_awareness_ratio"].captain_mean > stats_d["doubles_awareness_ratio"].novice_mean + 0.10

    # Singles -> doubles transfer & coaching diagnosis
    transfer = compute_doubles_transfer(cm_s[0], cm_d[0])
    assert transfer["doubles_awareness_ratio"] > 0.15

    diag = build_player_diagnosis(nm_s[0], ref_s, doubles_metrics=nm_d[0], captain_doubles_ref=ref_d)
    assert len(diag.drills) >= 2
    assert "BadTrack" in diag.markdown_report


def test_pre_post_intervention_tracking_and_stats_helpers():
    cap = simulate_session("cap_1", "captain", "singles", num_hits=35, seed=1)
    ref = build_captain_reference([analyze_session(cap)])

    pre = simulate_session("nov_1", "novice", "singles", num_hits=35, phase="pre", improvement_alpha=0.0, seed=2)
    post = simulate_session("nov_1", "novice", "singles", num_hits=35, phase="post", improvement_alpha=0.75, seed=3)
    prog = compare_pre_post_progress(analyze_session(pre, ref), analyze_session(post, ref))
    assert prog["delta_anticipatory_cue_ratio"] > 0.15
    assert prog["delta_visual_similarity_score"] > 10.0

    delta, mag = cliffs_delta([10, 12, 14], [1, 2, 3])
    assert delta == pytest.approx(1.0) and mag == "large"
    _, p_wil = wilcoxon_signed_rank_test([10, 11, 12, 13, 14, 15], [5, 6, 7, 8, 9, 10])
    assert p_wil < 0.05
    q = benjamini_hochberg_fdr([0.005, 0.02, 0.50])
    assert q[0] <= q[1] <= q[2]
