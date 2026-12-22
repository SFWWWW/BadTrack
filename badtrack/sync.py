"""Multi-camera optical sync-LED alignment and standalone lightweight 3rd-person hit-event utilities."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Sequence

import numpy as np

from badtrack.models import HitEvent


@dataclass(slots=True)
class SyncAlignmentModel:
    """Linear clock mapping: master_ts_us = scale * source_ts_us + offset_us."""

    scale: float
    offset_us: float
    residual_ms: float
    matched_pulses: int

    def map_to_master_us(self, source_ts_us: int | np.ndarray) -> int | np.ndarray:
        if isinstance(source_ts_us, np.ndarray):
            return np.rint(self.scale * source_ts_us.astype(np.float64) + self.offset_us).astype(
                np.int64
            )
        return int(round(self.scale * float(source_ts_us) + self.offset_us))


def detect_sync_led_pulses(
    luminance_series: Sequence[float],
    fps: float,
    z_threshold: float = 4.0,
    min_separation_s: float = 1.0,
) -> list[int]:
    """Detect rising-edge timestamps (us) of sync LED flashes from a camera ROI luminance trace.

    Works on brightness arrays extracted from either POV corner pixels or a 3rd-person fixed camera.
    """
    arr = np.asarray(luminance_series, dtype=np.float64)
    if arr.size < 5 or fps <= 0:
        return []
    median = float(np.median(arr))
    mad = float(np.median(np.abs(arr - median)))
    sigma = max(1.4826 * mad, float(np.std(arr)) * 0.25, 1e-6)
    high = (arr - median) > (z_threshold * sigma)

    min_sep_frames = max(1, int(round(min_separation_s * fps)))
    pulses_us: list[int] = []
    last_idx = -min_sep_frames - 1
    for i in range(1, arr.size):
        if high[i] and not high[i - 1] and (i - last_idx) >= min_sep_frames:
            pulses_us.append(int(round((i / fps) * 1_000_000.0)))
            last_idx = i
    return pulses_us


def fit_sync_alignment(
    source_pulses_us: Sequence[int],
    master_pulses_us: Sequence[int],
) -> SyncAlignmentModel:
    """Fit offset (1 pulse) or offset + crystal drift slope (>=2 pulses) to align cameras."""
    n = min(len(source_pulses_us), len(master_pulses_us))
    if n == 0:
        raise ValueError("At least one matched sync LED pulse is required for alignment.")

    src = np.asarray(source_pulses_us[:n], dtype=np.float64)
    dst = np.asarray(master_pulses_us[:n], dtype=np.float64)

    if n == 1:
        offset = float(dst[0] - src[0])
        return SyncAlignmentModel(scale=1.0, offset_us=offset, residual_ms=0.0, matched_pulses=1)

    src_span = float(np.max(src) - np.min(src))
    if src_span < 1.0:
        offset = float(np.mean(dst - src))
        return SyncAlignmentModel(scale=1.0, offset_us=offset, residual_ms=0.0, matched_pulses=n)

    # Center coordinates before least-squares to avoid float64 cancellation on large microsecond values
    s0 = src[0]
    d0 = dst[0]
    ds = src - s0
    dd = dst - d0
    scale, intercept = np.polyfit(ds, dd, 1)
    offset = float(d0 + intercept - scale * s0)
    pred = scale * src + offset
    residual_ms = float(np.sqrt(np.mean((pred - dst) ** 2)) / 1000.0)
    return SyncAlignmentModel(
        scale=float(scale),
        offset_us=offset,
        residual_ms=residual_ms,
        matched_pulses=n,
    )


def detect_hits_from_shuttle_trajectory(
    timestamps_us: Sequence[int],
    shuttle_xy: Sequence[tuple[float, float] | None],
    min_interval_ms: float = 350.0,
    angle_change_deg: float = 55.0,
    min_speed_px_s: float = 120.0,
) -> list[HitEvent]:
    """Standalone lightweight 3rd-person hit-moment detector from 2D shuttle trajectory inflections.

    Detects abrupt velocity-vector reversals (racket-shuttle impacts) without coupling to external apps.
    """
    valid_pts: list[tuple[int, float, float]] = []
    for ts, pt in zip(timestamps_us, shuttle_xy):
        if pt is not None and np.isfinite(pt[0]) and np.isfinite(pt[1]):
            valid_pts.append((int(ts), float(pt[0]), float(pt[1])))
    if len(valid_pts) < 4:
        return []

    hits: list[HitEvent] = []
    last_hit_us = -10**12
    min_gap_us = int(min_interval_ms * 1000.0)

    for i in range(1, len(valid_pts) - 1):
        t0, x0, y0 = valid_pts[i - 1]
        t1, x1, y1 = valid_pts[i]
        t2, x2, y2 = valid_pts[i + 1]
        dt1 = (t1 - t0) / 1e6
        dt2 = (t2 - t1) / 1e6
        if dt1 <= 0 or dt2 <= 0 or dt1 > 0.25 or dt2 > 0.25:
            continue
        v1 = np.array([(x1 - x0) / dt1, (y1 - y0) / dt1], dtype=np.float64)
        v2 = np.array([(x2 - x1) / dt2, (y2 - y1) / dt2], dtype=np.float64)
        s1 = float(np.linalg.norm(v1))
        s2 = float(np.linalg.norm(v2))
        if max(s1, s2) < min_speed_px_s or min(s1, s2) < 1e-3:
            continue
        cos_ang = float(np.clip(np.dot(v1, v2) / (s1 * s2), -1.0, 1.0))
        ang = float(np.degrees(np.arccos(cos_ang)))
        if ang >= angle_change_deg and (t1 - last_hit_us) >= min_gap_us:
            hits.append(
                HitEvent(
                    hit_id=len(hits) + 1,
                    contact_ts_us=t1,
                    shot_type="detected",
                    formation="unknown",
                    outcome="rally",
                )
            )
            last_hit_us = t1
    return hits


def save_hit_events_json(hits: Sequence[HitEvent], path: str | Path) -> None:
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    payload = {"schema": "badtrack_hit_events_v1", "hits": [h.to_dict() for h in hits]}
    out.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")


def load_hit_events_json(path: str | Path) -> list[HitEvent]:
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    items = raw["hits"] if isinstance(raw, dict) and "hits" in raw else raw
    return [HitEvent.from_dict(item) for item in items]
