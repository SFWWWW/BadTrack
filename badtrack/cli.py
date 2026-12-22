"""Command-line interface (`badtrack`) for zero-hardware simulation, offline analysis, calibration demo, and protocol checks."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Sequence

import numpy as np

from badtrack.badbus import (
    DeviceType,
    EyeTrackBatchPayload,
    EyeTrackCmdCode,
    EyeTrackCmdPayload,
    EyeTrackMode,
    EyeTrackStatusPayload,
    EyeTrackSyncPulsePayload,
    IR_PWM_SAFETY_MAX_PCT,
    ImuSampleRaw,
    MAX_PACKET_BYTES,
    StatusFlags,
    pack_eyetrack_batch,
    pack_eyetrack_cmd,
    pack_eyetrack_status,
    pack_sync_pulse,
    solve_four_timestamp_sync,
    unpack_eyetrack_batch,
    unpack_eyetrack_cmd,
    unpack_eyetrack_status,
    unpack_header,
    unpack_sync_pulse,
)
from badtrack.coaching import build_player_diagnosis, compare_pre_post_progress
from badtrack.eye_pipeline import CourtGazeCalibrator, detect_dark_pupil
from badtrack.metrics import (
    SessionMetrics,
    analyze_session,
    build_captain_reference,
    compute_doubles_transfer,
)
from badtrack.models import SessionData
from badtrack.plotting import (
    plot_aoi_distribution,
    plot_event_locked_timeline,
    plot_qe_and_entropy,
    plot_singles_to_doubles_transfer,
    plot_transition_matrices,
)
from badtrack.simulator import simulate_club_study, synthesize_nir_eye_frame
from badtrack.stats import compare_captain_vs_novice
from badtrack.storage import export_metrics_csv, load_session, save_json, save_session


def run_study_pipeline(sessions: Sequence[SessionData], out_dir: str | Path) -> dict[str, Any]:
    """Run full 2x2 (Captain/Novice x Singles/Doubles) analysis, stats, coaching reports, and 300 DPI plots."""
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    (out / "sessions").mkdir(exist_ok=True)
    (out / "figures").mkdir(exist_ok=True)
    (out / "coaching_reports").mkdir(exist_ok=True)

    for s in sessions:
        save_session(s, out / "sessions" / f"{s.session_id}.session.json")

    by_disc: dict[str, list[SessionData]] = {"singles": [], "doubles": []}
    for s in sessions:
        if s.discipline in by_disc:
            by_disc[s.discipline].append(s)

    all_metrics: list[SessionMetrics] = []
    refs: dict[str, dict[str, Any]] = {}
    stats_by_disc: dict[str, list[Any]] = {}
    metrics_by_disc_group: dict[tuple[str, str], list[SessionMetrics]] = {}

    for disc in ("singles", "doubles"):
        disc_sessions = by_disc[disc]
        cap_sessions = [s for s in disc_sessions if s.skill_group == "captain"]
        nov_sessions = [s for s in disc_sessions if s.skill_group == "novice"]
        if not cap_sessions or not nov_sessions:
            continue

        # First pass for captain reference benchmark
        cap_prelim = [analyze_session(s) for s in cap_sessions]
        ref = build_captain_reference(cap_prelim)
        refs[disc] = ref

        cap_m = [analyze_session(s, captain_reference=ref) for s in cap_sessions]
        nov_m = [analyze_session(s, captain_reference=ref) for s in nov_sessions]
        metrics_by_disc_group[(disc, "captain")] = cap_m
        metrics_by_disc_group[(disc, "novice")] = nov_m
        all_metrics.extend(cap_m)
        all_metrics.extend(nov_m)

        stat_rows = compare_captain_vs_novice(cap_m, nov_m)
        stats_by_disc[disc] = stat_rows

    # Singles -> Doubles transfer per player
    s_map = {m.player_id: m for m in all_metrics if m.discipline == "singles"}
    d_map = {m.player_id: m for m in all_metrics if m.discipline == "doubles"}
    transfer_rows = [
        compute_doubles_transfer(s_map[pid], d_map[pid]) for pid in sorted(s_map) if pid in d_map
    ]

    # Coaching diagnosis reports for novices
    diagnoses: list[dict[str, Any]] = []
    if "singles" in refs:
        for pid, sm in sorted(s_map.items()):
            if sm.skill_group != "novice":
                continue
            dm = d_map.get(pid)
            diag = build_player_diagnosis(
                sm,
                refs["singles"],
                doubles_metrics=dm,
                captain_doubles_ref=refs.get("doubles"),
            )
            diagnoses.append(diag.to_dict())
            (out / "coaching_reports" / f"{pid}_report.md").write_text(
                diag.markdown_report, encoding="utf-8"
            )

    # Generate 300 DPI academic figures when both singles & doubles cohorts exist
    figures: list[str] = []
    if ("singles", "captain") in metrics_by_disc_group and ("doubles", "captain") in metrics_by_disc_group:
        figures.append(
            str(
                plot_aoi_distribution(
                    metrics_by_disc_group[("singles", "captain")],
                    metrics_by_disc_group[("singles", "novice")],
                    metrics_by_disc_group[("doubles", "captain")],
                    metrics_by_disc_group[("doubles", "novice")],
                    out / "figures" / "fig1_aoi_distribution.png",
                )
            )
        )
        figures.append(
            str(
                plot_event_locked_timeline(
                    [s for s in by_disc["singles"] if s.skill_group == "captain"],
                    [s for s in by_disc["singles"] if s.skill_group == "novice"],
                    "singles",
                    out / "figures" / "fig2_event_locked_singles.png",
                )
            )
        )
        figures.append(
            str(
                plot_transition_matrices(
                    metrics_by_disc_group[("doubles", "captain")],
                    metrics_by_disc_group[("doubles", "novice")],
                    "doubles",
                    out / "figures" / "fig3_transition_matrices_doubles.png",
                )
            )
        )
        stat_lookup_s = {r.metric: r for r in stats_by_disc.get("singles", [])}
        figures.append(
            str(
                plot_qe_and_entropy(
                    metrics_by_disc_group[("singles", "captain")],
                    metrics_by_disc_group[("singles", "novice")],
                    stat_lookup_s,
                    "singles",
                    out / "figures" / "fig4_qe_and_entropy_singles.png",
                )
            )
        )
        if transfer_rows:
            figures.append(
                str(
                    plot_singles_to_doubles_transfer(
                        transfer_rows,
                        out / "figures" / "fig5_singles_to_doubles_transfer.png",
                    )
                )
            )

    export_metrics_csv(all_metrics, out / "metrics_table.csv")
    summary = {
        "session_count": len(sessions),
        "captain_references": refs,
        "statistics": {k: [r.to_dict() for r in v] for k, v in stats_by_disc.items()},
        "doubles_transfer": transfer_rows,
        "diagnoses": diagnoses,
        "figures": figures,
    }
    save_json(summary, out / "study_summary.json")
    return summary


def cmd_simulate(args: argparse.Namespace) -> int:
    sessions = simulate_club_study(
        num_captains=args.captains,
        num_novices=args.novices,
        hits_per_session=args.hits,
        seed=args.seed,
    )
    summary = run_study_pipeline(sessions, args.out)
    print(f"[BadTrack] Simulation complete: {summary['session_count']} sessions -> {args.out}")
    for disc in ("singles", "doubles"):
        rows = summary["statistics"].get(disc, [])
        print(f"\n--- {disc.upper()} Captain vs. Novice (Mann-Whitney U + Cliff's delta) ---")
        for r in rows:
            if r["metric"] in {
                "anticipatory_cue_ratio",
                "racket_wrist_pre_ratio",
                "doubles_awareness_ratio",
                "qe_duration_ms",
                "sge",
                "gte",
                "scanmatch_to_captain",
            }:
                print(
                    f"  {r['metric']:26s} | Cap={r['captain_mean']:7.3f} | Nov={r['novice_mean']:7.3f} "
                    f"| p={r['p_value']:.4f} | q={r['q_value_fdr']:.4f} | δ={r['cliffs_delta']:+.2f} ({r['effect_magnitude']})"
                )
    print(f"\nGenerated {len(summary['figures'])} figures (300 DPI) and {len(summary['diagnoses'])} coaching reports.")
    return 0


def cmd_analyze(args: argparse.Namespace) -> int:
    src = Path(args.sessions)
    files = sorted(src.glob("*.session.json")) + sorted(src.glob("*.h5"))
    if not files:
        raise SystemExit(f"No .session.json or .h5 files found under {src}")
    sessions = [load_session(f) for f in files]
    summary = run_study_pipeline(sessions, args.out)
    print(f"[BadTrack] Analyzed {summary['session_count']} sessions -> {args.out}")
    return 0


def cmd_report(args: argparse.Namespace) -> int:
    pre = load_session(args.pre)
    post = load_session(args.post)
    ref = json.loads(Path(args.captain_ref).read_text(encoding="utf-8"))
    if pre.discipline in ref.get("captain_references", {}):
        cap_ref = ref["captain_references"][pre.discipline]
    else:
        cap_ref = ref
    pre_m = analyze_session(pre, captain_reference=cap_ref)
    post_m = analyze_session(post, captain_reference=cap_ref)
    prog = compare_pre_post_progress(pre_m, post_m)
    print(json.dumps(prog, indent=2, ensure_ascii=False))
    return 0


def cmd_calibrate_demo(_args: argparse.Namespace) -> int:
    rng = np.random.default_rng(7)
    # 1) Dark-pupil synthetic NIR frame check
    frame = synthesize_nir_eye_frame(pupil_center=(84.5, 61.2), pupil_radius=13.5, seed=7)
    det = detect_dark_pupil(frame)
    print(
        f"[Pupil Demo] True=(84.50, 61.20) Detected=({det.center_x:.2f}, {det.center_y:.2f}) "
        f"R={det.radius_px:.2f}px Conf={det.confidence:.2f}"
    )

    # 2) 9-point court calibration + 4 independent validation targets
    cal_xy = np.array(
        [
            [0.20, 0.25], [0.50, 0.25], [0.80, 0.25],
            [0.20, 0.50], [0.50, 0.50], [0.80, 0.50],
            [0.20, 0.75], [0.50, 0.75], [0.80, 0.75],
        ]
    )
    val_xy = np.array([[0.35, 0.35], [0.65, 0.35], [0.35, 0.65], [0.65, 0.65]])

    def _eye_forward(xy: np.ndarray, noise: float) -> np.ndarray:
        x, y = xy[:, 0], xy[:, 1]
        u = 80.0 + 38.0 * (x - 0.5) + 4.5 * (x - 0.5) * (y - 0.5) + rng.normal(0.0, noise, x.shape)
        v = 60.0 + 26.0 * (y - 0.5) - 3.2 * (x - 0.5) ** 2 + rng.normal(0.0, noise, y.shape)
        return np.column_stack([u, v])

    cal_uv = _eye_forward(cal_xy, noise=0.25)
    val_uv = _eye_forward(val_xy, noise=0.25)

    for method in ("poly2", "tps"):
        cal = CourtGazeCalibrator(method=method).fit(cal_uv, cal_xy)  # type: ignore[arg-type]
        err = cal.evaluate_angular_error_deg(val_uv, val_xy)
        print(
            f"[Court Calibration {method.upper():5s}] 4-pt Validation Error: "
            f"mean={err['mean_deg']:.2f}°, median={err['median_deg']:.2f}°, max={err['max_deg']:.2f}°"
        )
    return 0


def cmd_protocol_check(_args: argparse.Namespace) -> int:
    batch = EyeTrackBatchPayload(
        imu_samples=[ImuSampleRaw(10, -20, 1000, 120, -45, 30) for _ in range(10)],
        ir_pwm_pct=80,  # Intentionally above 35% to verify hard clamp
        flags=int(StatusFlags.SD_MOUNTED | StatusFlags.SD_RECORDING | StatusFlags.IMU_PRESENT),
        battery_mv=3980,
        eye_frame_idx=1234,
        session_id=7,
    )
    pkt_b = pack_eyetrack_batch(1, 10, 1_000_000, batch)
    hdr_b, pay_b = unpack_header(pkt_b)
    dec_b = unpack_eyetrack_batch(pay_b)
    assert len(pkt_b) <= MAX_PACKET_BYTES
    assert hdr_b.device_type == DeviceType.EYE_TRACKER_GLASSES
    assert dec_b.ir_pwm_pct == IR_PWM_SAFETY_MAX_PCT

    pkt_p = pack_sync_pulse(1, 11, 1_050_000, EyeTrackSyncPulsePayload(1, 1235, 80, 1, 1, 1_050_000))
    _, pay_p = unpack_header(pkt_p)
    assert unpack_sync_pulse(pay_p).duration_ms == 80

    pkt_c = pack_eyetrack_cmd(1, 12, 1_060_000, EyeTrackCmdPayload(5, EyeTrackCmdCode.SET_IR_PWM, 99, 0, 7))
    _, pay_c = unpack_header(pkt_c)
    assert unpack_eyetrack_cmd(pay_c).param_u8 == IR_PWM_SAFETY_MAX_PCT

    pkt_s = pack_eyetrack_status(
        1, 13, 1_070_000, EyeTrackStatusPayload(EyeTrackMode.MATCH_SD_RECORDING, 30, 0x1F, 3970, 600, 8192, 1240, 2, 55_000)
    )
    _, pay_s = unpack_header(pkt_s)
    assert unpack_eyetrack_status(pay_s).eye_fps_x10 == 600

    off_us, rtt_us = solve_four_timestamp_sync(1_000_000, 5_001_200, 5_001_400, 1_002_600)
    assert abs(off_us - 4_000_000.0) < 1e-6 and abs(rtt_us - 2400.0) < 1e-6
    print(
        f"[BadBus v1 Check OK] BATCH={len(pkt_b)}B, PULSE={len(pkt_p)}B, CMD={len(pkt_c)}B, "
        f"STATUS={len(pkt_s)}B (all <= {MAX_PACKET_BYTES}B); IR safety clamp={IR_PWM_SAFETY_MAX_PCT}%; "
        f"NTP offset={off_us/1000:.1f}ms, RTT={rtt_us/1000:.2f}ms"
    )
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="badtrack",
        description="BadTrack: Low-cost wearable badminton eye-tracking & singles/doubles gaze analysis CLI",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_sim = sub.add_parser("simulate", help="Run zero-hardware 2x2 singles/doubles club study simulation")
    p_sim.add_argument("--out", default="outputs/demo_study", help="Output directory")
    p_sim.add_argument("--captains", type=int, default=3, help="Number of captain players")
    p_sim.add_argument("--novices", type=int, default=6, help="Number of novice players")
    p_sim.add_argument("--hits", type=int, default=40, help="Opponent hit events per session")
    p_sim.add_argument("--seed", type=int, default=42, help="Random seed")
    p_sim.set_defaults(func=cmd_simulate)

    p_an = sub.add_parser("analyze", help="Analyze recorded .session.json or .h5 files")
    p_an.add_argument("--sessions", required=True, help="Directory containing recorded session files")
    p_an.add_argument("--out", default="outputs/analysis", help="Output directory")
    p_an.set_defaults(func=cmd_analyze)

    p_rep = sub.add_parser("report", help="Compare pre-test and post-test intervention sessions")
    p_rep.add_argument("--pre", required=True, help="Pre-test session path")
    p_rep.add_argument("--post", required=True, help="Post-test session path")
    p_rep.add_argument("--captain-ref", required=True, help="study_summary.json or captain reference JSON")
    p_rep.set_defaults(func=cmd_report)

    p_cal = sub.add_parser("calibrate-demo", help="Verify dark-pupil detector and 9-point Poly2/TPS calibration")
    p_cal.set_defaults(func=cmd_calibrate_demo)

    p_proto = sub.add_parser("protocol-check", help="Verify BadBus v1 byte-level compatibility & IR safety clamp")
    p_proto.set_defaults(func=cmd_protocol_check)

    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
