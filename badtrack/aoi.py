"""Dynamic semantic Area-of-Interest (AOI) definitions, error-margin mapping, and YOLO-Pose adapters."""

from __future__ import annotations

from typing import Mapping, Sequence

import numpy as np

from badtrack.models import DynamicAOIBox, GazeSample

SINGLES_AOIS: tuple[str, ...] = (
    "opp_racket_wrist",
    "opp_arm",
    "opp_trunk",
    "opp_head_legs",
    "shuttle",
    "net_space",
    "background",
)

DOUBLES_EXCLUSIVE_AOIS: tuple[str, ...] = (
    "partner",
    "opp_partner",
    "seam_space",
)

DOUBLES_AOIS: tuple[str, ...] = (
    "opp_racket_wrist",
    "opp_arm",
    "opp_trunk",
    "opp_head_legs",
    "shuttle",
    "net_space",
    "partner",
    "opp_partner",
    "seam_space",
    "background",
)

ALL_AOIS: tuple[str, ...] = DOUBLES_AOIS

# Priority order when gaze falls into overlapping expanded AOI boxes
AOI_PRIORITY: dict[str, int] = {
    "shuttle": 0,
    "opp_racket_wrist": 1,
    "opp_arm": 2,
    "opp_trunk": 3,
    "opp_head_legs": 4,
    "partner": 5,
    "opp_partner": 6,
    "seam_space": 7,
    "net_space": 8,
    "background": 99,
}

# Task-relevant kinematic & tactical AOIs eligible for Quiet Eye and anticipatory cue ratio
ANTICIPATORY_CUE_AOIS: frozenset[str] = frozenset({"opp_racket_wrist", "opp_arm", "opp_trunk"})
CORE_TASK_AOIS: frozenset[str] = frozenset(
    {"opp_racket_wrist", "opp_arm", "opp_trunk", "shuttle", "net_space", "opp_partner", "seam_space"}
)

AOI_LABELS_ZH: dict[str, str] = {
    "opp_racket_wrist": "对手拍面/手腕",
    "opp_arm": "对手持拍臂",
    "opp_trunk": "对手躯干/髋部",
    "opp_head_legs": "对手头/下肢",
    "shuttle": "羽毛球",
    "net_space": "球网/空档",
    "partner": "己方搭档",
    "opp_partner": "第二名对手",
    "seam_space": "双打结合部空档",
    "background": "背景/无关区",
}

AOI_LABELS_EN: dict[str, str] = {
    "opp_racket_wrist": "Opp Racket/Wrist",
    "opp_arm": "Opp Arm",
    "opp_trunk": "Opp Trunk",
    "opp_head_legs": "Opp Head/Legs",
    "shuttle": "Shuttle",
    "net_space": "Net/Space",
    "partner": "Partner",
    "opp_partner": "Opp Partner",
    "seam_space": "Doubles Seam",
    "background": "Background",
}


def get_aoi_vocab(discipline: str) -> tuple[str, ...]:
    return DOUBLES_AOIS if discipline == "doubles" else SINGLES_AOIS


def angular_margin_normalized(
    margin_deg: float,
    hfov_deg: float = 95.0,
    vfov_deg: float = 62.0,
) -> tuple[float, float]:
    """Convert tracker angular error margin (degrees) into normalized POV coordinate margins."""
    return (margin_deg / max(hfov_deg, 1.0), margin_deg / max(vfov_deg, 1.0))


def classify_gaze_point(
    norm_x: float,
    norm_y: float,
    boxes: Sequence[DynamicAOIBox],
    margin_deg: float = 2.0,
    hfov_deg: float = 95.0,
    vfov_deg: float = 62.0,
) -> str:
    """Assign a normalized POV gaze coordinate to the highest-priority dynamic AOI with error margin."""
    mx, my = angular_margin_normalized(margin_deg, hfov_deg=hfov_deg, vfov_deg=vfov_deg)
    matched: list[str] = []
    for box in boxes:
        if box.expanded(mx, my).contains(norm_x, norm_y):
            matched.append(box.aoi)
    if not matched:
        return "background"
    return min(matched, key=lambda name: AOI_PRIORITY.get(name, 98))


def map_samples_to_dynamic_aois(
    samples: Sequence[GazeSample],
    frame_boxes: Mapping[int, Sequence[DynamicAOIBox]],
    fps: float = 60.0,
    start_ts_us: int | None = None,
    margin_deg: float = 2.0,
    hfov_deg: float = 95.0,
    vfov_deg: float = 62.0,
) -> list[GazeSample]:
    """Attach semantic AOI labels to each gaze sample using frame-indexed dynamic bounding boxes."""
    if not samples:
        return []
    t0 = samples[0].timestamp_us if start_ts_us is None else start_ts_us
    out: list[GazeSample] = []
    for s in samples:
        frame_idx = int(round(((s.timestamp_us - t0) / 1e6) * fps))
        boxes = frame_boxes.get(frame_idx, ())
        aoi = classify_gaze_point(
            s.norm_x,
            s.norm_y,
            boxes,
            margin_deg=margin_deg,
            hfov_deg=hfov_deg,
            vfov_deg=vfov_deg,
        )
        out.append(
            GazeSample(
                timestamp_us=s.timestamp_us,
                norm_x=s.norm_x,
                norm_y=s.norm_y,
                pupil_radius_px=s.pupil_radius_px,
                confidence=s.confidence,
                head_gyro_dps=s.head_gyro_dps,
                head_accel_g=s.head_accel_g,
                aoi=aoi,
            )
        )
    return out


def boxes_from_coco17_opponent(
    keypoints_norm: np.ndarray,
    racket_hand: str = "right",
    shuttle_xy: tuple[float, float] | None = None,
    partner_box: tuple[float, float, float, float] | None = None,
    opp_partner_box: tuple[float, float, float, float] | None = None,
) -> list[DynamicAOIBox]:
    """Convert normalized COCO-17 opponent pose keypoints (17, 2 or 3) into semantic badminton AOIs.

    COCO-17 indices:
    0=nose, 5/6=L/R shoulder, 7/8=L/R elbow, 9/10=L/R wrist, 11/12=L/R hip, 13/14=knee, 15/16=ankle.
    """
    kp = np.asarray(keypoints_norm, dtype=np.float64)
    if kp.shape[0] < 17 or kp.shape[1] < 2:
        raise ValueError("Expected COCO-17 keypoints array of shape (17, 2) or (17, 3).")

    def _box_around(indices: Sequence[int], pad_x: float, pad_y: float, name: str) -> DynamicAOIBox:
        pts = kp[list(indices), :2]
        x1 = float(np.clip(pts[:, 0].min() - pad_x, 0.0, 1.0))
        y1 = float(np.clip(pts[:, 1].min() - pad_y, 0.0, 1.0))
        x2 = float(np.clip(pts[:, 0].max() + pad_x, 0.0, 1.0))
        y2 = float(np.clip(pts[:, 1].max() + pad_y, 0.0, 1.0))
        return DynamicAOIBox(aoi=name, x1=x1, y1=y1, x2=x2, y2=y2)

    wrist_idx = 10 if racket_hand == "right" else 9
    elbow_idx = 8 if racket_hand == "right" else 7
    shoulder_idx = 6 if racket_hand == "right" else 5

    boxes: list[DynamicAOIBox] = [
        _box_around([wrist_idx], 0.055, 0.085, "opp_racket_wrist"),
        _box_around([shoulder_idx, elbow_idx, wrist_idx], 0.03, 0.035, "opp_arm"),
        _box_around([5, 6, 11, 12], 0.025, 0.025, "opp_trunk"),
        _box_around([0, 13, 14, 15, 16], 0.03, 0.03, "opp_head_legs"),
    ]
    if shuttle_xy is not None:
        sx, sy = shuttle_xy
        boxes.append(
            DynamicAOIBox(
                aoi="shuttle",
                x1=max(0.0, sx - 0.02),
                y1=max(0.0, sy - 0.025),
                x2=min(1.0, sx + 0.02),
                y2=min(1.0, sy + 0.025),
            )
        )
    if partner_box is not None:
        boxes.append(DynamicAOIBox(aoi="partner", x1=partner_box[0], y1=partner_box[1], x2=partner_box[2], y2=partner_box[3]))
    if opp_partner_box is not None:
        boxes.append(
            DynamicAOIBox(
                aoi="opp_partner",
                x1=opp_partner_box[0],
                y1=opp_partner_box[1],
                x2=opp_partner_box[2],
                y2=opp_partner_box[3],
            )
        )
        # Midpoint seam between the two opponents
        opp_cx = float(np.mean(kp[[5, 6, 11, 12], 0]))
        opp_cy = float(np.mean(kp[[5, 6, 11, 12], 1]))
        op2_cx = 0.5 * (opp_partner_box[0] + opp_partner_box[2])
        op2_cy = 0.5 * (opp_partner_box[1] + opp_partner_box[3])
        sx = 0.5 * (opp_cx + op2_cx)
        sy = 0.5 * (opp_cy + op2_cy)
        boxes.append(
            DynamicAOIBox(
                aoi="seam_space",
                x1=max(0.0, sx - 0.05),
                y1=max(0.0, sy - 0.06),
                x2=min(1.0, sx + 0.05),
                y2=min(1.0, sy + 0.06),
            )
        )
    return boxes
