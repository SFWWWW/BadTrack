"""Core data models shared across BadTrack's offline pipeline, simulator, and storage layers."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass(slots=True)
class GazeSample:
    """Single synchronized eye-tracking gaze sample mapped into POV scene coordinates."""

    timestamp_us: int
    norm_x: float  # Normalized horizontal POV coordinate [0, 1]
    norm_y: float  # Normalized vertical POV coordinate [0, 1]
    pupil_radius_px: float = 12.0
    confidence: float = 1.0  # [0, 1]; <0.5 treated as blink / occlusion
    head_gyro_dps: float = 0.0  # Resultant head angular velocity magnitude (deg/s)
    head_accel_g: float = 1.0  # Resultant head acceleration magnitude (g)
    aoi: str = "background"

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "GazeSample":
        return cls(**data)


@dataclass(slots=True)
class Fixation:
    """I-VT detected visual fixation event."""

    start_us: int
    end_us: int
    duration_ms: float
    mean_x: float
    mean_y: float
    dispersion_deg: float
    aoi: str
    sample_count: int

    @property
    def midpoint_us(self) -> int:
        return (self.start_us + self.end_us) // 2

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(slots=True)
class DynamicAOIBox:
    """Dynamic semantic Area of Interest bounding box in normalized POV coordinates [0, 1]."""

    aoi: str
    x1: float
    y1: float
    x2: float
    y2: float
    confidence: float = 1.0

    def expanded(self, margin_x: float, margin_y: float) -> "DynamicAOIBox":
        return DynamicAOIBox(
            aoi=self.aoi,
            x1=max(0.0, self.x1 - margin_x),
            y1=max(0.0, self.y1 - margin_y),
            x2=min(1.0, self.x2 + margin_x),
            y2=min(1.0, self.y2 + margin_y),
            confidence=self.confidence,
        )

    def contains(self, norm_x: float, norm_y: float) -> bool:
        return self.x1 <= norm_x <= self.x2 and self.y1 <= norm_y <= self.y2


@dataclass(slots=True)
class HitEvent:
    """Opponent racket-shuttle contact anchor (t = 0) extracted from 3rd-person or manual annotation."""

    hit_id: int
    contact_ts_us: int
    shot_type: str = "unknown"  # serve_short, serve_long, clear, drop, smash, drive, net
    formation: str = "singles"  # singles, front_back, side_by_side
    outcome: str = "rally"  # rally, winner, error, point_won, point_lost
    return_latency_ms: float | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "HitEvent":
        return cls(**data)


@dataclass(slots=True)
class TrialData:
    """Single event-locked trial window around an opponent hit event."""

    hit: HitEvent
    discipline: str  # "singles" or "doubles"
    samples: list[GazeSample]
    fixations: list[Fixation] = field(default_factory=list)


@dataclass(slots=True)
class SessionData:
    """Complete badminton recording session for one player in one discipline."""

    session_id: str
    player_id: str
    skill_group: str  # "captain" or "novice"
    discipline: str  # "singles" or "doubles"
    phase: str = "baseline"  # "baseline", "pre", "post"
    hfov_deg: float = 95.0
    vfov_deg: float = 62.0
    calibration_error_deg: float = 1.6
    samples: list[GazeSample] = field(default_factory=list)
    hits: list[HitEvent] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_meta_dict(self) -> dict[str, Any]:
        return {
            "session_id": self.session_id,
            "player_id": self.player_id,
            "skill_group": self.skill_group,
            "discipline": self.discipline,
            "phase": self.phase,
            "hfov_deg": self.hfov_deg,
            "vfov_deg": self.vfov_deg,
            "calibration_error_deg": self.calibration_error_deg,
            "metadata": self.metadata,
        }
