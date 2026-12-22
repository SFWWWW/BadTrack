"""Offline eye-tracking pipeline: dark-pupil ellipse fitting, 5-9 pt court calibration (Poly2/TPS), IMU slip compensation, and I-VT fixation segmentation."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal, Sequence

import numpy as np

from badtrack.models import Fixation, GazeSample

try:
    import cv2  # type: ignore
except ImportError:  # pragma: no cover - optional dependency
    cv2 = None


@dataclass(slots=True)
class PupilDetection:
    center_x: float
    center_y: float
    radius_px: float
    aspect_ratio: float
    confidence: float


def detect_dark_pupil(
    gray_frame: np.ndarray,
    min_radius_px: float = 4.0,
    max_radius_px: float = 45.0,
    percentile_thresh: float = 6.0,
) -> PupilDetection:
    """Detect dark pupil ellipse center in an 850nm NIR grayscale eye frame.

    Uses OpenCV contour ellipse fitting when available, with a deterministic pure-NumPy
    second-moment dark-blob fallback so offline testing works without OpenCV.
    """
    img = np.asarray(gray_frame, dtype=np.float64)
    if img.ndim == 3:
        img = img.mean(axis=2)
    h, w = img.shape
    if h < 16 or w < 16:
        return PupilDetection(w / 2.0, h / 2.0, 0.0, 0.0, 0.0)

    # Ignore extreme outer border (goggle rim vignette)
    margin_y = max(2, int(h * 0.06))
    margin_x = max(2, int(w * 0.06))
    roi = img[margin_y : h - margin_y, margin_x : w - margin_x]
    thresh = float(np.percentile(roi, percentile_thresh))
    mask = np.zeros((h, w), dtype=np.uint8)
    mask[margin_y : h - margin_y, margin_x : w - margin_x] = (roi <= thresh).astype(np.uint8)

    if cv2 is not None:
        kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3))
        clean = cv2.morphologyEx(mask * 255, cv2.MORPH_OPEN, kernel)
        clean = cv2.morphologyEx(clean, cv2.MORPH_CLOSE, kernel)
        contours, _ = cv2.findContours(clean, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
        best: PupilDetection | None = None
        for cnt in contours:
            if len(cnt) < 5:
                continue
            area = float(cv2.contourArea(cnt))
            if area < np.pi * min_radius_px**2 or area > np.pi * max_radius_px**2:
                continue
            (cx, cy), (d1, d2), _ = cv2.fitEllipse(cnt)
            major = max(d1, d2) * 0.5
            minor = min(d1, d2) * 0.5
            if major < min_radius_px or major > max_radius_px:
                continue
            aspect = minor / max(major, 1e-6)
            if aspect < 0.45:
                continue
            radius = 0.5 * (major + minor)
            fill = min(1.0, area / max(np.pi * major * minor, 1e-6))
            conf = float(np.clip(aspect * fill, 0.0, 1.0))
            cand = PupilDetection(float(cx), float(cy), float(radius), float(aspect), conf)
            if best is None or cand.confidence > best.confidence:
                best = cand
        if best is not None:
            return best

    # Pure-NumPy fallback: weighted dark-core second-moment ellipse approximation
    ys, xs = np.nonzero(mask)
    if xs.size < 12:
        return PupilDetection(w / 2.0, h / 2.0, 0.0, 0.0, 0.0)

    # Keep pixels close to the darkest cluster (robust against isolated dark corner specs)
    intensities = img[ys, xs]
    darkest_idx = int(np.argmin(intensities))
    seed_x, seed_y = float(xs[darkest_idx]), float(ys[darkest_idx])
    dist_sq = (xs - seed_x) ** 2 + (ys - seed_y) ** 2
    keep = dist_sq <= (max_radius_px * 1.4) ** 2
    xs_k = xs[keep].astype(np.float64)
    ys_k = ys[keep].astype(np.float64)
    if xs_k.size < 12:
        return PupilDetection(w / 2.0, h / 2.0, 0.0, 0.0, 0.0)

    cx = float(np.mean(xs_k))
    cy = float(np.mean(ys_k))
    cov = np.cov(np.vstack([xs_k - cx, ys_k - cy]))
    eigvals = np.maximum(np.linalg.eigvalsh(cov), 1e-6)
    # For a uniform disk of radius R, variance along any axis is R^2 / 4 -> R = 2 * sqrt(eigval)
    minor = float(2.0 * np.sqrt(eigvals[0]))
    major = float(2.0 * np.sqrt(eigvals[1]))
    radius = 0.5 * (major + minor)
    aspect = minor / max(major, 1e-6)
    if radius < min_radius_px or radius > max_radius_px or aspect < 0.45:
        return PupilDetection(cx, cy, radius, aspect, 0.1)

    expected_area = np.pi * major * minor
    fill = min(1.0, float(xs_k.size) / max(expected_area, 1e-6))
    contrast = float(np.clip((float(np.median(roi)) - float(np.mean(img[ys[keep], xs[keep]]))) / 40.0, 0.0, 1.0))
    conf = float(np.clip(0.5 * aspect + 0.3 * fill + 0.2 * contrast, 0.0, 1.0))
    return PupilDetection(cx, cy, radius, aspect, conf)


class CourtGazeCalibrator:
    """5-9 point court-plane gaze calibrator supporting Ridge Poly2 and Thin-Plate Spline (TPS)."""

    def __init__(
        self,
        method: Literal["poly2", "tps"] = "poly2",
        regularization: float = 1e-4,
        hfov_deg: float = 95.0,
        vfov_deg: float = 62.0,
    ) -> None:
        self.method = method
        self.regularization = regularization
        self.hfov_deg = hfov_deg
        self.vfov_deg = vfov_deg
        self._weights_x: np.ndarray | None = None
        self._weights_y: np.ndarray | None = None
        self._ctrl_pts: np.ndarray | None = None
        self._pupil_mean: np.ndarray | None = None
        self._pupil_scale: np.ndarray | None = None

    @staticmethod
    def _poly2_features(uv: np.ndarray) -> np.ndarray:
        u = uv[:, 0]
        v = uv[:, 1]
        return np.column_stack([np.ones_like(u), u, v, u * u, u * v, v * v])

    @staticmethod
    def _tps_kernel(r: np.ndarray) -> np.ndarray:
        return (r * r) * np.log(r + 1e-9)

    def _normalize_pupil(self, uv: np.ndarray) -> np.ndarray:
        assert self._pupil_mean is not None and self._pupil_scale is not None
        return (uv - self._pupil_mean) / self._pupil_scale

    def fit(self, pupil_uv: np.ndarray, scene_xy: np.ndarray) -> "CourtGazeCalibrator":
        uv = np.asarray(pupil_uv, dtype=np.float64)
        xy = np.asarray(scene_xy, dtype=np.float64)
        if uv.ndim != 2 or uv.shape[1] != 2 or xy.shape != uv.shape:
            raise ValueError("pupil_uv and scene_xy must both have shape (N, 2)")
        if uv.shape[0] < 5:
            raise ValueError("At least 5 calibration points are required for court gaze mapping.")

        self._pupil_mean = uv.mean(axis=0)
        self._pupil_scale = np.maximum(uv.std(axis=0), 1e-6)
        uv_n = self._normalize_pupil(uv)

        if self.method == "poly2":
            phi = self._poly2_features(uv_n)
            reg = self.regularization * np.eye(phi.shape[1])
            reg[0, 0] = 0.0
            a_mat = phi.T @ phi + reg
            self._weights_x = np.linalg.solve(a_mat, phi.T @ xy[:, 0])
            self._weights_y = np.linalg.solve(a_mat, phi.T @ xy[:, 1])
            self._ctrl_pts = None
        elif self.method == "tps":
            n = uv_n.shape[0]
            diff = uv_n[:, None, :] - uv_n[None, :, :]
            r = np.linalg.norm(diff, axis=2)
            k_mat = self._tps_kernel(r) + self.regularization * np.eye(n)
            p_mat = np.column_stack([np.ones(n), uv_n])
            top = np.hstack([k_mat, p_mat])
            bot = np.hstack([p_mat.T, np.zeros((3, 3))])
            lhs = np.vstack([top, bot])
            rhs_x = np.concatenate([xy[:, 0], np.zeros(3)])
            rhs_y = np.concatenate([xy[:, 1], np.zeros(3)])
            self._weights_x = np.linalg.solve(lhs, rhs_x)
            self._weights_y = np.linalg.solve(lhs, rhs_y)
            self._ctrl_pts = uv_n
        else:
            raise ValueError(f"Unknown calibration method: {self.method}")
        return self

    def predict(self, pupil_uv: np.ndarray) -> np.ndarray:
        if self._weights_x is None or self._weights_y is None:
            raise RuntimeError("Calibrator must be fitted before calling predict().")
        uv = np.asarray(pupil_uv, dtype=np.float64)
        single = uv.ndim == 1
        if single:
            uv = uv[None, :]
        uv_n = self._normalize_pupil(uv)

        if self.method == "poly2":
            phi = self._poly2_features(uv_n)
            x = phi @ self._weights_x
            y = phi @ self._weights_y
        else:
            assert self._ctrl_pts is not None
            diff = uv_n[:, None, :] - self._ctrl_pts[None, :, :]
            r = np.linalg.norm(diff, axis=2)
            k_mat = self._tps_kernel(r)
            p_mat = np.column_stack([np.ones(uv_n.shape[0]), uv_n])
            design = np.hstack([k_mat, p_mat])
            x = design @ self._weights_x
            y = design @ self._weights_y

        out = np.column_stack([x, y])
        return out[0] if single else out

    def evaluate_angular_error_deg(
        self,
        pupil_uv: np.ndarray,
        target_xy: np.ndarray,
    ) -> dict[str, float]:
        """Evaluate mean, median, and 95th-percentile angular error (degrees) on validation points."""
        pred = self.predict(pupil_uv)
        tgt = np.asarray(target_xy, dtype=np.float64)
        dx_deg = (pred[:, 0] - tgt[:, 0]) * self.hfov_deg
        dy_deg = (pred[:, 1] - tgt[:, 1]) * self.vfov_deg
        err = np.hypot(dx_deg, dy_deg)
        return {
            "mean_deg": float(np.mean(err)),
            "median_deg": float(np.median(err)),
            "p95_deg": float(np.percentile(err, 95)),
            "max_deg": float(np.max(err)),
        }


def detect_slip_impacts(
    samples: Sequence[GazeSample],
    accel_threshold_g: float = 3.5,
    gyro_threshold_dps: float = 450.0,
) -> list[int]:
    """Return timestamps (us) where head acceleration or angular velocity indicates potential frame slip."""
    alerts: list[int] = []
    for s in samples:
        if s.head_accel_g >= accel_threshold_g or s.head_gyro_dps >= gyro_threshold_dps:
            alerts.append(s.timestamp_us)
    return alerts


def apply_linear_drift_compensation(
    samples: Sequence[GazeSample],
    start_ts_us: int,
    end_ts_us: int,
    end_drift_xy: tuple[float, float],
) -> list[GazeSample]:
    """Subtract linearly interpolated goggle-slip drift measured via between-game 1-point center checks."""
    span = max(float(end_ts_us - start_ts_us), 1.0)
    dx_end, dy_end = end_drift_xy
    corrected: list[GazeSample] = []
    for s in samples:
        alpha = float(np.clip((s.timestamp_us - start_ts_us) / span, 0.0, 1.0))
        corrected.append(
            GazeSample(
                timestamp_us=s.timestamp_us,
                norm_x=float(np.clip(s.norm_x - alpha * dx_end, 0.0, 1.0)),
                norm_y=float(np.clip(s.norm_y - alpha * dy_end, 0.0, 1.0)),
                pupil_radius_px=s.pupil_radius_px,
                confidence=s.confidence,
                head_gyro_dps=s.head_gyro_dps,
                head_accel_g=s.head_accel_g,
                aoi=s.aoi,
            )
        )
    return corrected


def detect_fixations_ivt(
    samples: Sequence[GazeSample],
    hfov_deg: float = 95.0,
    vfov_deg: float = 62.0,
    velocity_threshold_dps: float = 40.0,
    min_duration_ms: float = 80.0,
    min_confidence: float = 0.5,
    merge_gap_ms: float = 60.0,
    merge_angle_deg: float = 1.8,
) -> list[Fixation]:
    """Velocity-Threshold Identification (I-VT) fixation detector with smoothing and micro-gap merge."""
    valid = [s for s in samples if s.confidence >= min_confidence]
    if len(valid) < 2:
        return []

    n = len(valid)
    raw_x = np.array([s.norm_x for s in valid], dtype=np.float64)
    raw_y = np.array([s.norm_y for s in valid], dtype=np.float64)

    # 3-point moving average reduces 60 Hz frame-to-frame differentiation noise amplification
    sm_x = raw_x.copy()
    sm_y = raw_y.copy()
    if n >= 3:
        for i in range(1, n - 1):
            if (valid[i + 1].timestamp_us - valid[i - 1].timestamp_us) <= 100_000:
                sm_x[i] = (raw_x[i - 1] + raw_x[i] + raw_x[i + 1]) / 3.0
                sm_y[i] = (raw_y[i - 1] + raw_y[i] + raw_y[i + 1]) / 3.0

    is_fix = [True] * n
    for i in range(1, n):
        dt_s = (valid[i].timestamp_us - valid[i - 1].timestamp_us) / 1e6
        if dt_s <= 0 or dt_s > 0.15:
            is_fix[i] = False
            continue
        dx_deg = (sm_x[i] - sm_x[i - 1]) * hfov_deg
        dy_deg = (sm_y[i] - sm_y[i - 1]) * vfov_deg
        vel = float(np.hypot(dx_deg, dy_deg) / dt_s)
        is_fix[i] = vel <= velocity_threshold_dps

    # Collect raw fixation segments
    raw_segments: list[list[GazeSample]] = []
    i = 0
    while i < n:
        if not is_fix[i]:
            i += 1
            continue
        j = i + 1
        while j < n and is_fix[j] and (valid[j].timestamp_us - valid[j - 1].timestamp_us) <= 150_000:
            j += 1
        if j - i >= 2:
            raw_segments.append(valid[i:j])
        i = j

    # Merge adjacent segments split by brief single-frame blink/jitter spikes
    merged: list[list[GazeSample]] = []
    for seg in raw_segments:
        if not merged:
            merged.append(list(seg))
            continue
        prev = merged[-1]
        gap_ms = (seg[0].timestamp_us - prev[-1].timestamp_us) / 1000.0
        prev_x = float(np.mean([p.norm_x for p in prev]))
        prev_y = float(np.mean([p.norm_y for p in prev]))
        cur_x = float(np.mean([p.norm_x for p in seg]))
        cur_y = float(np.mean([p.norm_y for p in seg]))
        ang_deg = float(np.hypot((cur_x - prev_x) * hfov_deg, (cur_y - prev_y) * vfov_deg))
        if gap_ms <= merge_gap_ms and ang_deg <= merge_angle_deg:
            prev.extend(seg)
        else:
            merged.append(list(seg))

    fixations: list[Fixation] = []
    for seg in merged:
        dur_ms = (seg[-1].timestamp_us - seg[0].timestamp_us) / 1000.0
        if len(seg) >= 2 and dur_ms >= min_duration_ms:
            xs = np.array([p.norm_x for p in seg], dtype=np.float64)
            ys = np.array([p.norm_y for p in seg], dtype=np.float64)
            disp_deg = float(
                np.hypot((xs.max() - xs.min()) * hfov_deg, (ys.max() - ys.min()) * vfov_deg)
            )
            counts: dict[str, int] = {}
            for p in seg:
                counts[p.aoi] = counts.get(p.aoi, 0) + 1
            dom_aoi = max(counts.items(), key=lambda kv: kv[1])[0]
            fixations.append(
                Fixation(
                    start_us=seg[0].timestamp_us,
                    end_us=seg[-1].timestamp_us,
                    duration_ms=float(dur_ms),
                    mean_x=float(xs.mean()),
                    mean_y=float(ys.mean()),
                    dispersion_deg=disp_deg,
                    aoi=dom_aoi,
                    sample_count=len(seg),
                )
            )
    return fixations
