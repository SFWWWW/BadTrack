"""Isomorphic HDF5 / JSONL session persistence and CSV table export aligned with BadArm/BadStep."""

from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any, Sequence

import numpy as np

from badtrack.aoi import ALL_AOIS
from badtrack.metrics import SessionMetrics
from badtrack.models import GazeSample, HitEvent, SessionData

try:
    import h5py  # type: ignore
except ImportError:  # pragma: no cover - optional dependency
    h5py = None

_AOI_TO_INT = {name: i for i, name in enumerate(ALL_AOIS)}
_INT_TO_AOI = {i: name for i, name in enumerate(ALL_AOIS)}


def save_session(session: SessionData, target_path: str | Path) -> Path:
    """Save a SessionData object to HDF5 (.h5) if h5py is available, else isomorphic JSON + JSONL."""
    out = Path(target_path)
    out.parent.mkdir(parents=True, exist_ok=True)

    if out.suffix == ".h5" and h5py is not None:
        with h5py.File(out, "w") as hf:
            meta_grp = hf.create_group("meta")
            meta_grp.attrs["json"] = json.dumps(session.to_meta_dict(), ensure_ascii=False)
            gaze_arr = np.array(
                [
                    [
                        s.timestamp_us,
                        s.norm_x,
                        s.norm_y,
                        s.pupil_radius_px,
                        s.confidence,
                        s.head_gyro_dps,
                        s.head_accel_g,
                        _AOI_TO_INT.get(s.aoi, _AOI_TO_INT["background"]),
                    ]
                    for s in session.samples
                ],
                dtype=np.float64,
            )
            hf.create_dataset("eye/gaze", data=gaze_arr, compression="gzip")
            hf.create_dataset(
                "events/hits_json",
                data=json.dumps([h.to_dict() for h in session.hits], ensure_ascii=False),
            )
        return out

    # Isomorphic JSON + JSONL fallback (lossless & zero external dependency)
    base = out.with_suffix("") if out.suffix in {".h5", ".json"} else out
    meta_path = base.with_suffix(".session.json")
    gaze_path = base.with_suffix(".gaze.jsonl")
    meta_payload = {
        "schema": "badtrack_session_v1",
        "meta": session.to_meta_dict(),
        "hits": [h.to_dict() for h in session.hits],
        "gaze_file": gaze_path.name,
    }
    meta_path.write_text(json.dumps(meta_payload, indent=2, ensure_ascii=False), encoding="utf-8")
    with gaze_path.open("w", encoding="utf-8") as fh:
        for s in session.samples:
            fh.write(json.dumps(s.to_dict(), ensure_ascii=False) + "\n")
    return meta_path


def load_session(path: str | Path) -> SessionData:
    """Load SessionData from either .h5 or .session.json + .gaze.jsonl."""
    src = Path(path)
    if src.suffix == ".h5":
        if h5py is None:
            raise RuntimeError("h5py is not installed; cannot read .h5 file.")
        with h5py.File(src, "r") as hf:
            meta = json.loads(str(hf["meta"].attrs["json"]))
            gaze_arr = np.asarray(hf["eye/gaze"], dtype=np.float64)
            samples = [
                GazeSample(
                    timestamp_us=int(row[0]),
                    norm_x=float(row[1]),
                    norm_y=float(row[2]),
                    pupil_radius_px=float(row[3]),
                    confidence=float(row[4]),
                    head_gyro_dps=float(row[5]),
                    head_accel_g=float(row[6]),
                    aoi=_INT_TO_AOI.get(int(round(row[7])), "background"),
                )
                for row in gaze_arr
            ]
            hits_raw = json.loads(hf["events/hits_json"][()].decode("utf-8") if isinstance(hf["events/hits_json"][()], bytes) else str(hf["events/hits_json"][()]))
            hits = [HitEvent.from_dict(h) for h in hits_raw]
        return SessionData(
            session_id=meta["session_id"],
            player_id=meta["player_id"],
            skill_group=meta["skill_group"],
            discipline=meta["discipline"],
            phase=meta.get("phase", "baseline"),
            hfov_deg=float(meta.get("hfov_deg", 95.0)),
            vfov_deg=float(meta.get("vfov_deg", 62.0)),
            calibration_error_deg=float(meta.get("calibration_error_deg", 1.6)),
            samples=samples,
            hits=hits,
            metadata=meta.get("metadata", {}),
        )

    raw = json.loads(src.read_text(encoding="utf-8"))
    meta = raw["meta"]
    gaze_path = src.parent / raw["gaze_file"]
    samples = []
    with gaze_path.open("r", encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if line:
                samples.append(GazeSample.from_dict(json.loads(line)))
    hits = [HitEvent.from_dict(h) for h in raw.get("hits", [])]
    return SessionData(
        session_id=meta["session_id"],
        player_id=meta["player_id"],
        skill_group=meta["skill_group"],
        discipline=meta["discipline"],
        phase=meta.get("phase", "baseline"),
        hfov_deg=float(meta.get("hfov_deg", 95.0)),
        vfov_deg=float(meta.get("vfov_deg", 62.0)),
        calibration_error_deg=float(meta.get("calibration_error_deg", 1.6)),
        samples=samples,
        hits=hits,
        metadata=meta.get("metadata", {}),
    )


def export_metrics_csv(metrics_list: Sequence[SessionMetrics], out_csv: str | Path) -> Path:
    """Export flattened session metrics table for SPSS/R/Python statistical analysis."""
    out = Path(out_csv)
    out.parent.mkdir(parents=True, exist_ok=True)
    rows = [m.to_flat_dict() for m in metrics_list]
    if not rows:
        out.write_text("", encoding="utf-8")
        return out
    fieldnames: list[str] = []
    for r in rows:
        for k in r.keys():
            if k not in fieldnames:
                fieldnames.append(k)
    with out.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=fieldnames)
        writer.writeheader()
        for r in rows:
            writer.writerow(r)
    return out


def save_json(payload: Any, out_path: str | Path) -> Path:
    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    return out
