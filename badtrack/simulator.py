"""Zero-hardware physics & behavioral badminton eye-tracking simulator (singles & doubles, captain vs. novice)."""

from __future__ import annotations

from typing import Literal

import numpy as np

from badtrack.models import GazeSample, HitEvent, SessionData

# Canonical normalized POV anchor coordinates (x, y) for each semantic AOI
_AOI_ANCHORS: dict[str, tuple[float, float]] = {
    "opp_racket_wrist": (0.56, 0.42),
    "opp_arm": (0.53, 0.44),
    "opp_trunk": (0.50, 0.48),
    "opp_head_legs": (0.49, 0.36),
    "shuttle": (0.58, 0.32),
    "net_space": (0.50, 0.56),
    "partner": (0.24, 0.60),
    "opp_partner": (0.68, 0.47),
    "seam_space": (0.59, 0.50),
    "background": (0.82, 0.25),
}

_SHOT_TYPES = ("serve_short", "serve_long", "clear", "drop", "smash", "drive", "net")


def synthesize_nir_eye_frame(
    width: int = 160,
    height: int = 120,
    pupil_center: tuple[float, float] = (82.0, 58.0),
    pupil_radius: float = 14.0,
    glint_offset: tuple[float, float] = (6.0, -5.0),
    noise_std: float = 3.5,
    seed: int = 0,
) -> np.ndarray:
    """Synthesize an 850nm near-infrared dark-pupil eye frame for offline detector verification."""
    rng = np.random.default_rng(seed)
    yy, xx = np.mgrid[0:height, 0:width].astype(np.float64)
    cx, cy = pupil_center
    r_dist = np.hypot(xx - cx, yy - cy)

    # Sclera / skin background + slightly darker iris ring + dark pupil core
    frame = np.full((height, width), 175.0, dtype=np.float64)
    iris_mask = r_dist <= (pupil_radius * 2.15)
    frame[iris_mask] = 128.0
    pupil_mask = r_dist <= pupil_radius
    frame[pupil_mask] = 24.0

    # Subtle 850nm corneal glint
    gx, gy = cx + glint_offset[0], cy + glint_offset[1]
    glint_mask = np.hypot(xx - gx, yy - gy) <= 2.1
    frame[glint_mask] = 242.0

    frame += rng.normal(0.0, noise_std, size=frame.shape)
    return np.clip(frame, 0.0, 255.0).astype(np.uint8)


def _sample_trial_segments(
    skill_group: Literal["captain", "novice"],
    discipline: Literal["singles", "doubles"],
    rng: np.random.Generator,
    improvement_alpha: float = 0.0,
) -> list[tuple[float, float, str]]:
    """Generate ordered (start_rel_ms, end_rel_ms, aoi) fixation segments spanning [-500, +300] ms.

    improvement_alpha in [0, 1] interpolates a novice toward captain behavior for pre/post testing.
    """
    is_captain_like = (skill_group == "captain") or (rng.random() < improvement_alpha)

    if discipline == "singles":
        if is_captain_like:
            # Structured anticipatory pattern: trunk/arm pivot -> sustained Quiet Eye on racket/wrist -> post-contact shuttle
            t_qe_start = float(rng.uniform(-310.0, -220.0))
            t_qe_end = float(rng.uniform(-15.0, 45.0))
            first_aoi = str(rng.choice(["opp_trunk", "opp_arm"], p=[0.55, 0.45]))
            qe_aoi = str(rng.choice(["opp_racket_wrist", "opp_arm"], p=[0.78, 0.22]))
            post_aoi = str(rng.choice(["shuttle", "net_space"], p=[0.72, 0.28]))
            return [
                (-500.0, t_qe_start - 25.0, first_aoi),
                (t_qe_start, t_qe_end, qe_aoi),
                (t_qe_end + 30.0, 300.0, post_aoi),
            ]
        else:
            # Novice: fragmented scanning, head/legs/background distractions, premature shuttle chase, short QE
            c1 = float(rng.uniform(-365.0, -310.0))
            c2 = float(rng.uniform(-220.0, -165.0))
            c3 = float(rng.uniform(-85.0, -35.0))
            c4 = float(rng.uniform(75.0, 130.0))
            a1 = str(rng.choice(["opp_head_legs", "background", "shuttle", "opp_trunk"], p=[0.34, 0.22, 0.24, 0.20]))
            a2 = str(rng.choice(["shuttle", "opp_head_legs", "opp_racket_wrist", "net_space"], p=[0.36, 0.26, 0.22, 0.16]))
            a3 = str(rng.choice(["shuttle", "opp_racket_wrist", "opp_arm", "background"], p=[0.42, 0.26, 0.16, 0.16]))
            a4 = str(rng.choice(["shuttle", "net_space", "background"], p=[0.62, 0.20, 0.18]))
            a5 = str(rng.choice(["shuttle", "background"], p=[0.78, 0.22]))
            return [
                (-500.0, c1, a1),
                (c1 + 25.0, c2, a2),
                (c2 + 25.0, c3, a3),
                (c3 + 25.0, c4, a4),
                (c4 + 25.0, 300.0, a5),
            ]
    else:
        # Doubles: adds partner, opp_partner, and seam_space tactical scanning
        if is_captain_like:
            t_qe_start = float(rng.uniform(-285.0, -205.0))
            t_qe_end = float(rng.uniform(-10.0, 40.0))
            early_aoi = str(
                rng.choice(
                    ["opp_partner", "seam_space", "partner", "opp_trunk"],
                    p=[0.34, 0.28, 0.24, 0.14],
                )
            )
            qe_aoi = str(rng.choice(["opp_racket_wrist", "opp_arm"], p=[0.76, 0.24]))
            post_aoi = str(
                rng.choice(["shuttle", "seam_space", "opp_partner"], p=[0.52, 0.26, 0.22])
            )
            return [
                (-500.0, t_qe_start - 25.0, early_aoi),
                (t_qe_start, t_qe_end, qe_aoi),
                (t_qe_end + 25.0, 300.0, post_aoi),
            ]
        else:
            c1 = float(rng.uniform(-365.0, -310.0))
            c2 = float(rng.uniform(-220.0, -165.0))
            c3 = float(rng.uniform(-80.0, -30.0))
            c4 = float(rng.uniform(80.0, 140.0))
            a1 = str(rng.choice(["shuttle", "opp_head_legs", "background", "partner"], p=[0.36, 0.30, 0.24, 0.10]))
            a2 = str(rng.choice(["shuttle", "opp_head_legs", "opp_racket_wrist", "opp_partner"], p=[0.42, 0.24, 0.22, 0.12]))
            a3 = str(rng.choice(["shuttle", "opp_racket_wrist", "background", "seam_space"], p=[0.48, 0.24, 0.18, 0.10]))
            a4 = str(rng.choice(["shuttle", "net_space", "background"], p=[0.66, 0.18, 0.16]))
            a5 = str(rng.choice(["shuttle", "background"], p=[0.80, 0.20]))
            return [
                (-500.0, c1, a1),
                (c1 + 25.0, c2, a2),
                (c2 + 25.0, c3, a3),
                (c3 + 25.0, c4, a4),
                (c4 + 25.0, 300.0, a5),
            ]


def simulate_session(
    player_id: str,
    skill_group: Literal["captain", "novice"],
    discipline: Literal["singles", "doubles"],
    num_hits: int = 40,
    fps: float = 60.0,
    phase: str = "baseline",
    improvement_alpha: float = 0.0,
    blink_drop_prob: float = 0.03,
    seed: int = 42,
) -> SessionData:
    """Simulate a realistic 60 Hz event-locked badminton eye-tracking session."""
    rng = np.random.default_rng(seed)
    dt_us = int(round(1_000_000.0 / fps))
    samples: list[GazeSample] = []
    hits: list[HitEvent] = []

    base_ts_us = 10_000_000  # 10 s start offset
    trial_stride_us = 2_200_000  # 2.2 s between opponent hits

    for h_idx in range(num_hits):
        contact_ts_us = base_ts_us + h_idx * trial_stride_us
        shot_type = str(rng.choice(_SHOT_TYPES))
        formation = (
            "singles"
            if discipline == "singles"
            else str(rng.choice(["front_back", "side_by_side"]))
        )
        hits.append(
            HitEvent(
                hit_id=h_idx + 1,
                contact_ts_us=contact_ts_us,
                shot_type=shot_type,
                formation=formation,
                outcome=str(rng.choice(["rally", "rally", "rally", "point_won", "point_lost"])),
                return_latency_ms=float(
                    rng.normal(185.0 if skill_group == "captain" else 310.0, 28.0)
                ),
            )
        )

        segments = _sample_trial_segments(
            skill_group=skill_group,
            discipline=discipline,
            rng=rng,
            improvement_alpha=improvement_alpha,
        )

        # Sample from -520 ms to +320 ms around contact
        t_start = contact_ts_us - 520_000
        t_end = contact_ts_us + 320_000
        ts = t_start
        while ts <= t_end:
            rel_ms = (ts - contact_ts_us) / 1000.0
            active_seg = None
            for s_lo, s_hi, aoi in segments:
                if s_lo <= rel_ms <= s_hi:
                    active_seg = (s_lo, s_hi, aoi)
                    break

            if active_seg is not None:
                aoi = active_seg[2]
                ax, ay = _AOI_ANCHORS[aoi]
                # Realistic fixation micro-jitter (~0.25 deg)
                nx = float(np.clip(ax + rng.normal(0.0, 0.0025), 0.02, 0.98))
                ny = float(np.clip(ay + rng.normal(0.0, 0.0030), 0.02, 0.98))
                gyro = float(abs(rng.normal(35.0, 15.0)))
            else:
                # Saccade interpolation between adjacent segments
                aoi = "background"
                nx = float(np.clip(0.50 + rng.uniform(-0.22, 0.22), 0.02, 0.98))
                ny = float(np.clip(0.45 + rng.uniform(-0.18, 0.18), 0.02, 0.98))
                gyro = float(abs(rng.normal(140.0, 45.0)))

            is_blink = rng.random() < blink_drop_prob
            conf = 0.15 if is_blink else float(np.clip(rng.normal(0.93, 0.04), 0.65, 1.0))
            accel = float(abs(rng.normal(1.15, 0.25)))
            samples.append(
                GazeSample(
                    timestamp_us=ts,
                    norm_x=nx,
                    norm_y=ny,
                    pupil_radius_px=float(np.clip(rng.normal(13.5, 1.1), 8.0, 20.0)),
                    confidence=conf,
                    head_gyro_dps=gyro,
                    head_accel_g=accel,
                    aoi=aoi,
                )
            )
            ts += dt_us

    return SessionData(
        session_id=f"{player_id}_{discipline}_{phase}",
        player_id=player_id,
        skill_group=skill_group,
        discipline=discipline,
        phase=phase,
        hfov_deg=95.0,
        vfov_deg=62.0,
        calibration_error_deg=float(np.clip(rng.normal(1.65, 0.22), 1.1, 2.3)),
        samples=samples,
        hits=hits,
        metadata={"simulated": True, "seed": seed, "fps": fps},
    )


def simulate_club_study(
    num_captains: int = 3,
    num_novices: int = 6,
    hits_per_session: int = 40,
    seed: int = 42,
) -> list[SessionData]:
    """Generate a full 2 (Captain/Novice) x 2 (Singles/Doubles) mixed-design badminton club dataset."""
    sessions: list[SessionData] = []
    cur_seed = seed
    for i in range(1, num_captains + 1):
        pid = f"captain_{i:02d}"
        for disc in ("singles", "doubles"):
            sessions.append(
                simulate_session(
                    player_id=pid,
                    skill_group="captain",
                    discipline=disc,  # type: ignore[arg-type]
                    num_hits=hits_per_session,
                    seed=cur_seed,
                )
            )
            cur_seed += 17

    for i in range(1, num_novices + 1):
        pid = f"novice_{i:02d}"
        for disc in ("singles", "doubles"):
            sessions.append(
                simulate_session(
                    player_id=pid,
                    skill_group="novice",
                    discipline=disc,  # type: ignore[arg-type]
                    num_hits=hits_per_session,
                    seed=cur_seed,
                )
            )
            cur_seed += 17
    return sessions
