"""Tests for dark-pupil detection, 9-point Poly2/TPS court calibration, IMU drift, I-VT fixations, optical sync, and dynamic AOIs."""

from __future__ import annotations

import numpy as np
import pytest

from badtrack.aoi import boxes_from_coco17_opponent, classify_gaze_point
from badtrack.eye_pipeline import (
    CourtGazeCalibrator,
    apply_linear_drift_compensation,
    detect_dark_pupil,
    detect_fixations_ivt,
    detect_slip_impacts,
)
from badtrack.models import DynamicAOIBox, GazeSample
from badtrack.simulator import synthesize_nir_eye_frame
from badtrack.sync import (
    detect_hits_from_shuttle_trajectory,
    detect_sync_led_pulses,
    fit_sync_alignment,
)


def test_dark_pupil_detector_on_synthetic_nir_frame():
    frame = synthesize_nir_eye_frame(pupil_center=(76.0, 62.0), pupil_radius=14.0, seed=11)
    det = detect_dark_pupil(frame)
    assert abs(det.center_x - 76.0) < 2.0
    assert abs(det.center_y - 62.0) < 2.0
    assert det.confidence > 0.55


@pytest.mark.parametrize("method", ["poly2", "tps"])
def test_court_gaze_calibrator_accuracy(method: str):
    rng = np.random.default_rng(123)
    cal_xy = np.array(
        [
            [0.2, 0.2], [0.5, 0.2], [0.8, 0.2],
            [0.2, 0.5], [0.5, 0.5], [0.8, 0.5],
            [0.2, 0.8], [0.5, 0.8], [0.8, 0.8],
        ]
    )
    val_xy = np.array([[0.35, 0.35], [0.65, 0.35], [0.35, 0.65], [0.65, 0.65]])

    def forward(xy: np.ndarray) -> np.ndarray:
        u = 80.0 + 36.0 * (xy[:, 0] - 0.5) + 4.0 * (xy[:, 0] - 0.5) * (xy[:, 1] - 0.5)
        v = 60.0 + 24.0 * (xy[:, 1] - 0.5) - 2.5 * (xy[:, 0] - 0.5) ** 2
        return np.column_stack([u, v]) + rng.normal(0.0, 0.18, size=xy.shape)

    cal = CourtGazeCalibrator(method=method).fit(forward(cal_xy), cal_xy)  # type: ignore[arg-type]
    err = cal.evaluate_angular_error_deg(forward(val_xy), val_xy)
    assert err["mean_deg"] < 1.5
    assert err["max_deg"] < 2.5


def test_imu_slip_and_drift_compensation_and_ivt():
    samples = []
    for i in range(30):
        ts = i * 16_667
        # 15 frames steady fixation, then sudden jump, then 15 frames steady fixation
        nx = 0.50 + (0.001 if i < 15 else 0.18)
        ny = 0.45
        samples.append(
            GazeSample(
                timestamp_us=ts,
                norm_x=nx,
                norm_y=ny,
                head_accel_g=4.2 if i == 15 else 1.0,
                head_gyro_dps=500.0 if i == 15 else 25.0,
                aoi="opp_racket_wrist" if i < 15 else "shuttle",
            )
        )

    alerts = detect_slip_impacts(samples)
    assert len(alerts) == 1 and alerts[0] == samples[15].timestamp_us

    corrected = apply_linear_drift_compensation(samples, 0, samples[-1].timestamp_us, (0.04, -0.02))
    assert corrected[0].norm_x == pytest.approx(samples[0].norm_x)
    assert corrected[-1].norm_x == pytest.approx(samples[-1].norm_x - 0.04)

    fixations = detect_fixations_ivt(samples)
    assert len(fixations) == 2
    assert fixations[0].aoi == "opp_racket_wrist"
    assert fixations[1].aoi == "shuttle"
    assert fixations[0].duration_ms >= 200.0


def test_sync_led_pulse_and_drift_alignment():
    fps = 60.0
    lum = np.full(600, 30.0)
    # Flash at frame 60 (1.0s) and frame 480 (8.0s)
    lum[60:65] = 220.0
    lum[480:485] = 225.0
    pulses = detect_sync_led_pulses(lum, fps=fps)
    assert len(pulses) == 2
    assert pulses[0] == pytest.approx(1_000_000, abs=1000)
    assert pulses[1] == pytest.approx(8_000_000, abs=1000)

    # Master clock offset by +5.0s with 0.1% crystal drift
    master = [int(round(1.001 * p + 5_000_000)) for p in pulses]
    model = fit_sync_alignment(pulses, master)
    assert model.scale == pytest.approx(1.001, rel=1e-4)
    assert model.residual_ms < 0.01
    assert model.map_to_master_us(4_000_000) == pytest.approx(1.001 * 4_000_000 + 5_000_000, abs=50)


def test_standalone_hit_detector_and_dynamic_aoi_margin():
    # V-shaped shuttle bounce trajectory -> clear velocity reversal at index 10
    ts = [i * 16_667 for i in range(21)]
    pts = [(100.0 + 10.0 * i, 200.0 - 8.0 * i) if i <= 10 else (200.0 - 12.0 * (i - 10), 120.0 + 6.0 * (i - 10)) for i in range(21)]
    hits = detect_hits_from_shuttle_trajectory(ts, pts)
    assert len(hits) == 1
    assert hits[0].contact_ts_us == ts[10]

    # Dynamic AOI error margin & priority
    boxes = [
        DynamicAOIBox("opp_trunk", 0.45, 0.42, 0.55, 0.60),
        DynamicAOIBox("opp_racket_wrist", 0.54, 0.40, 0.58, 0.46),
    ]
    # Gaze just outside racket box by ~1 deg should still map to opp_racket_wrist due to 2 deg margin
    assert classify_gaze_point(0.59, 0.43, boxes, margin_deg=2.0) == "opp_racket_wrist"
    assert classify_gaze_point(0.10, 0.10, boxes, margin_deg=2.0) == "background"

    # COCO-17 pose adapter creates doubles seam when opp_partner_box is provided
    kp = np.full((17, 2), 0.50)
    kp[6] = [0.54, 0.42]
    kp[8] = [0.57, 0.44]
    kp[10] = [0.60, 0.40]
    coco_boxes = boxes_from_coco17_opponent(
        kp,
        shuttle_xy=(0.55, 0.30),
        partner_box=(0.15, 0.50, 0.30, 0.80),
        opp_partner_box=(0.72, 0.40, 0.82, 0.70),
    )
    names = {b.aoi for b in coco_boxes}
    assert {"opp_racket_wrist", "opp_arm", "opp_trunk", "shuttle", "partner", "opp_partner", "seam_space"} <= names
