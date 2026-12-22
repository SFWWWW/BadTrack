"""Byte-level tests for BadBus v1 eye-tracking extension compatibility & safety limits."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from badtrack.badbus import (
    DeviceType,
    EyeTrackBatchPayload,
    EyeTrackCmdCode,
    EyeTrackCmdPayload,
    EyeTrackMode,
    EyeTrackStatusPayload,
    EyeTrackSyncPulsePayload,
    HEADER_SIZE,
    IR_PWM_SAFETY_MAX_PCT,
    ImuSampleRaw,
    MAX_PACKET_BYTES,
    PacketType,
    StatusFlags,
    clamp_ir_pwm_pct,
    pack_eyetrack_batch,
    pack_eyetrack_cmd,
    pack_eyetrack_status,
    pack_sync_pulse,
    pack_sync_req,
    pack_sync_resp,
    solve_four_timestamp_sync,
    unpack_eyetrack_batch,
    unpack_eyetrack_cmd,
    unpack_eyetrack_status,
    unpack_header,
    unpack_sync_pulse,
)

SCHEMA_PATH = Path(__file__).resolve().parents[1] / "protocol" / "badbus_track_schema.json"


def test_schema_sizes_and_packet_types():
    schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
    assert schema["schema_name"] == "BadBus"
    assert schema["schema_version"] == 1
    assert schema["header"]["size_bytes"] == HEADER_SIZE == 20
    assert schema["max_packet_bytes"] == MAX_PACKET_BYTES == 250

    pkt_enum = next(f for f in schema["header"]["fields"] if f["name"] == "pkt_type")["enum"]
    assert pkt_enum["EYETRACK_BATCH"] == PacketType.EYETRACK_BATCH == 64
    assert pkt_enum["EYETRACK_SYNC_PULSE"] == PacketType.EYETRACK_SYNC_PULSE == 65
    assert pkt_enum["EYETRACK_CMD"] == PacketType.EYETRACK_CMD == 66
    assert pkt_enum["EYETRACK_STATUS"] == PacketType.EYETRACK_STATUS == 67


def test_eyetrack_batch_roundtrip_and_ir_safety_clamp():
    samples = [ImuSampleRaw(10 * i, -5 * i, 1000, 120, -80, 45) for i in range(10)]
    batch = EyeTrackBatchPayload(
        imu_samples=samples,
        ir_pwm_pct=90,  # Exceeds 35% safety ceiling
        flags=int(StatusFlags.SD_MOUNTED | StatusFlags.SD_RECORDING),
        battery_mv=3960,
        eye_frame_idx=4321,
        session_id=9,
    )
    raw = pack_eyetrack_batch(device_id=2, seq=101, timestamp_us=9_876_543, batch=batch)
    assert len(raw) == 154 <= MAX_PACKET_BYTES

    hdr, payload = unpack_header(raw)
    assert hdr.magic == b"BA"
    assert hdr.version == 1
    assert hdr.pkt_type == PacketType.EYETRACK_BATCH
    assert hdr.device_type == DeviceType.EYE_TRACKER_GLASSES
    assert hdr.device_id == 2
    assert hdr.seq == 101

    dec = unpack_eyetrack_batch(payload)
    assert dec.ir_pwm_pct == IR_PWM_SAFETY_MAX_PCT == 35
    assert bool(dec.flags & StatusFlags.IR_SAFETY_CLAMPED)
    assert dec.battery_mv == 3960
    assert dec.eye_frame_idx == 4321
    assert len(dec.imu_samples) == 10
    assert dec.imu_samples[3].ax_mg == 30


def test_sync_pulse_cmd_status_roundtrip():
    pulse = EyeTrackSyncPulsePayload(3, 888, 80, 1, 1, 5_555_000)
    pkt_p = pack_sync_pulse(1, 10, 5_555_000, pulse)
    assert len(pkt_p) == 40
    _, pay_p = unpack_header(pkt_p)
    assert unpack_sync_pulse(pay_p) == pulse

    cmd = EyeTrackCmdPayload(12, EyeTrackCmdCode.SET_IR_PWM, 100, 0, 4)
    pkt_c = pack_eyetrack_cmd(1, 11, 5_600_000, cmd)
    assert len(pkt_c) == 32
    _, pay_c = unpack_header(pkt_c)
    dec_c = unpack_eyetrack_cmd(pay_c)
    assert dec_c.param_u8 == IR_PWM_SAFETY_MAX_PCT

    st = EyeTrackStatusPayload(EyeTrackMode.MATCH_SD_RECORDING, 28, 0x1F, 4020, 598, 12000, 3600, 4, 62000)
    pkt_s = pack_eyetrack_status(1, 12, 5_700_000, st)
    assert len(pkt_s) == 42
    _, pay_s = unpack_header(pkt_s)
    assert unpack_eyetrack_status(pay_s) == st


def test_four_timestamp_ntp_clock_sync():
    req = pack_sync_req(1, 1, 1_000_000)
    resp = pack_sync_resp(1, 1, 1_000_000, 10_001_100, 10_001_300)
    assert len(req) == 44 and len(resp) == 44
    offset_us, rtt_us = solve_four_timestamp_sync(1_000_000, 10_001_100, 10_001_300, 1_002_400)
    assert offset_us == pytest.approx(9_000_000.0)
    assert rtt_us == pytest.approx(2200.0)
    assert clamp_ir_pwm_pct(-5) == (0, True)
    assert clamp_ir_pwm_pct(25) == (25, False)
