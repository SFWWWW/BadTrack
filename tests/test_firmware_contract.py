"""Verify ESP32-S3 C firmware header & sketch stay strictly synchronized with protocol/badbus_track_schema.json."""

from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCHEMA = ROOT / "protocol" / "badbus_track_schema.json"
HEADER = ROOT / "firmware" / "eyetrack_esp32s3" / "include" / "badbus_track_protocol.h"
INO = ROOT / "firmware" / "eyetrack_esp32s3" / "BadTrack_ESP32S3.ino"
OPENSCAD = ROOT / "hardware" / "v1_openscad" / "badtrack_goggle_mount_v1.scad"


def test_firmware_header_matches_schema_contract():
    schema = json.loads(SCHEMA.read_text(encoding="utf-8"))
    h_text = HEADER.read_text(encoding="utf-8")

    assert "#define BADBUS_MAGIC_0 'B'" in h_text
    assert "#define BADBUS_MAGIC_1 'A'" in h_text
    assert "#define BADBUS_MAX_PACKET_BYTES 250" in h_text
    assert "#define BADTRACK_IR_PWM_SAFETY_MAX_PCT 35" in h_text
    assert "static_assert(sizeof(BadBusHeader) == 20" in h_text
    assert "static_assert(sizeof(BadTrackSyncPulsePayload) == 20" in h_text
    assert "static_assert(sizeof(BadTrackCmdPayload) == 12" in h_text
    assert "static_assert(sizeof(BadTrackStatusPayload) == 22" in h_text

    pkt_enum = next(f for f in schema["header"]["fields"] if f["name"] == "pkt_type")["enum"]
    for name, expected_hex in [
        ("PKT_EYETRACK_BATCH", f"0x{pkt_enum['EYETRACK_BATCH']:02x}"),
        ("PKT_EYETRACK_SYNC_PULSE", f"0x{pkt_enum['EYETRACK_SYNC_PULSE']:02x}"),
        ("PKT_EYETRACK_CMD", f"0x{pkt_enum['EYETRACK_CMD']:02x}"),
        ("PKT_EYETRACK_STATUS", f"0x{pkt_enum['EYETRACK_STATUS']:02x}"),
    ]:
        assert re.search(rf"{name}\s*=\s*{expected_hex}", h_text, re.IGNORECASE)


def test_firmware_ino_enforces_ir_safety_and_dual_mode():
    ino_text = INO.read_text(encoding="utf-8")
    assert "badtrack_clamp_ir_pwm" in ino_text
    assert "FLAG_CHARGING_LOCK_ACTIVE" in ino_text
    assert "MODE_CALIBRATION_WIFI_PREVIEW" in ino_text
    assert "MODE_MATCH_SD_RECORDING" in ino_text
    assert "trigger_sync_pulse" in ino_text
    assert OPENSCAD.exists() and "ir_eye_arm" in OPENSCAD.read_text(encoding="utf-8")
