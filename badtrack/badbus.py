"""BadBus v1 binary protocol implementation for BadTrack (100% compatible with BadArm/BadStep/BadEject)."""

from __future__ import annotations

import struct
from dataclasses import dataclass
from enum import IntEnum, IntFlag

BADBUS_MAGIC = b"BA"
BADBUS_VERSION = 1
MAX_PACKET_BYTES = 250
IR_PWM_SAFETY_MAX_PCT = 35

HEADER_FMT = "<2sBBBBHIQ"
HEADER_SIZE = struct.calcsize(HEADER_FMT)  # 20 bytes

HEARTBEAT_FMT = "<HH"
SYNC_FMT = "<QQQ"
EYETRACK_BATCH_META_FMT = "<BBHHII"
IMU_SAMPLE_FMT = "<6h"
SYNC_PULSE_FMT = "<IIHBBQ"
EYETRACK_CMD_FMT = "<IBBHI"
EYETRACK_STATUS_FMT = "<BBHHHHIII"


class PacketType(IntEnum):
    HEARTBEAT = 0x01
    SYNC_REQ = 0x02
    SYNC_RESP = 0x03
    ARMBAND_BATCH = 0x10
    INSOLE_BATCH = 0x20
    EJECTOR_TELEMETRY = 0x30
    EJECTOR_CMD_PREPARE = 0x31
    EJECTOR_CMD_FIRE = 0x32
    EJECTOR_EVENT = 0x33
    EJECTOR_ESTOP = 0x34
    EYETRACK_BATCH = 0x40
    EYETRACK_SYNC_PULSE = 0x41
    EYETRACK_CMD = 0x42
    EYETRACK_STATUS = 0x43


class DeviceType(IntEnum):
    ARMBAND_4CH_IMU = 1
    INSOLE_LEFT = 2
    INSOLE_RIGHT = 3
    RACKET_IMU = 4
    CAMERA_NODE = 5
    SHUTTLE_EJECTOR = 6
    EYE_TRACKER_GLASSES = 7
    POV_CAMERA_NODE = 8


class EyeTrackMode(IntEnum):
    IDLE = 0
    CALIBRATION_WIFI_PREVIEW = 1
    MATCH_SD_RECORDING = 2
    FAULT_IR_SAFETY = 3


class EyeTrackCmdCode(IntEnum):
    SET_IDLE = 0
    START_CAL_PREVIEW = 1
    START_SD_REC = 2
    STOP_SD_REC = 3
    TRIGGER_SYNC_PULSE = 4
    SET_IR_PWM = 5


class StatusFlags(IntFlag):
    SD_MOUNTED = 1 << 0
    SD_RECORDING = 1 << 1
    WIFI_PREVIEW_ACTIVE = 1 << 2
    IMU_PRESENT = 1 << 3
    IR_LED_ON = 1 << 4
    IR_SAFETY_CLAMPED = 1 << 5
    CHARGING_LOCK_ACTIVE = 1 << 6
    SLIP_IMPACT_ALERT = 1 << 7


@dataclass(slots=True)
class BadBusHeader:
    pkt_type: int
    device_type: int
    device_id: int
    payload_len: int
    seq: int
    timestamp_us: int
    version: int = BADBUS_VERSION
    magic: bytes = BADBUS_MAGIC


@dataclass(slots=True)
class ImuSampleRaw:
    ax_mg: int
    ay_mg: int
    az_mg: int
    gx_ddeg_s: int
    gy_ddeg_s: int
    gz_ddeg_s: int

    def accel_g(self) -> tuple[float, float, float]:
        return (self.ax_mg * 0.001, self.ay_mg * 0.001, self.az_mg * 0.001)

    def gyro_dps(self) -> tuple[float, float, float]:
        return (self.gx_ddeg_s * 0.1, self.gy_ddeg_s * 0.1, self.gz_ddeg_s * 0.1)


@dataclass(slots=True)
class EyeTrackBatchPayload:
    imu_samples: list[ImuSampleRaw]
    ir_pwm_pct: int
    flags: int
    battery_mv: int
    eye_frame_idx: int
    session_id: int


@dataclass(slots=True)
class EyeTrackSyncPulsePayload:
    pulse_id: int
    eye_frame_idx: int
    duration_ms: int
    ir_marker_active: int
    trigger_source: int
    pulse_device_ts_us: int


@dataclass(slots=True)
class EyeTrackCmdPayload:
    cmd_id: int
    cmd_code: int
    param_u8: int
    param_u16: int
    session_id: int


@dataclass(slots=True)
class EyeTrackStatusPayload:
    mode: int
    ir_pwm_pct: int
    flags: int
    battery_mv: int
    eye_fps_x10: int
    sd_free_mb: int
    frames_written: int
    sync_pulse_count: int
    uptime_ms: int


def clamp_ir_pwm_pct(requested_pct: int) -> tuple[int, bool]:
    """Enforce IEC 62471 software safety ceiling on 850nm IR LED PWM duty cycle."""
    if requested_pct < 0:
        return 0, True
    if requested_pct > IR_PWM_SAFETY_MAX_PCT:
        return IR_PWM_SAFETY_MAX_PCT, True
    return int(requested_pct), False


def pack_packet(
    pkt_type: int,
    device_type: int,
    device_id: int,
    seq: int,
    timestamp_us: int,
    payload: bytes,
) -> bytes:
    total = HEADER_SIZE + len(payload)
    if total > MAX_PACKET_BYTES:
        raise ValueError(f"BadBus packet size {total} exceeds ESP-NOW limit ({MAX_PACKET_BYTES} B)")
    header = struct.pack(
        HEADER_FMT,
        BADBUS_MAGIC,
        BADBUS_VERSION,
        int(pkt_type),
        int(device_type),
        int(device_id),
        len(payload),
        int(seq),
        int(timestamp_us),
    )
    return header + payload


def unpack_header(data: bytes) -> tuple[BadBusHeader, bytes]:
    if len(data) < HEADER_SIZE:
        raise ValueError(f"Packet too short ({len(data)} < {HEADER_SIZE} B)")
    magic, version, pkt_type, device_type, device_id, payload_len, seq, ts_us = struct.unpack(
        HEADER_FMT, data[:HEADER_SIZE]
    )
    if magic != BADBUS_MAGIC:
        raise ValueError(f"Invalid BadBus magic: {magic!r}")
    if version != BADBUS_VERSION:
        raise ValueError(f"Unsupported BadBus version: {version}")
    payload = data[HEADER_SIZE:]
    if len(payload) != payload_len:
        raise ValueError(f"Payload length mismatch: header={payload_len}, actual={len(payload)}")
    return (
        BadBusHeader(
            pkt_type=pkt_type,
            device_type=device_type,
            device_id=device_id,
            payload_len=payload_len,
            seq=seq,
            timestamp_us=ts_us,
            version=version,
            magic=magic,
        ),
        payload,
    )


def pack_sync_req(
    device_id: int,
    seq: int,
    t1_device_us: int,
    last_offset_u64: int = 0,
    last_rtt_us: int = 0,
    device_type: int = DeviceType.EYE_TRACKER_GLASSES,
) -> bytes:
    payload = struct.pack(SYNC_FMT, t1_device_us, last_offset_u64, last_rtt_us)
    return pack_packet(PacketType.SYNC_REQ, device_type, device_id, seq, t1_device_us, payload)


def pack_sync_resp(
    device_id: int,
    seq: int,
    t1_device_us: int,
    t2_host_rx_us: int,
    t3_host_tx_us: int,
    device_type: int = DeviceType.EYE_TRACKER_GLASSES,
) -> bytes:
    payload = struct.pack(SYNC_FMT, t1_device_us, t2_host_rx_us, t3_host_tx_us)
    return pack_packet(PacketType.SYNC_RESP, device_type, device_id, seq, t3_host_tx_us, payload)


def solve_four_timestamp_sync(
    t1_device_us: int,
    t2_host_rx_us: int,
    t3_host_tx_us: int,
    t4_device_rx_us: int,
) -> tuple[float, float]:
    """Compute (offset_us, rtt_us) where host_ts_us ≈ device_ts_us + offset_us."""
    rtt_us = float((t4_device_rx_us - t1_device_us) - (t3_host_tx_us - t2_host_rx_us))
    offset_us = 0.5 * float((t2_host_rx_us - t1_device_us) + (t3_host_tx_us - t4_device_rx_us))
    return offset_us, rtt_us


def pack_eyetrack_batch(
    device_id: int,
    seq: int,
    timestamp_us: int,
    batch: EyeTrackBatchPayload,
) -> bytes:
    safe_pwm, clamped = clamp_ir_pwm_pct(batch.ir_pwm_pct)
    flags = int(batch.flags) | (int(StatusFlags.IR_SAFETY_CLAMPED) if clamped else 0)
    meta = struct.pack(
        EYETRACK_BATCH_META_FMT,
        len(batch.imu_samples),
        safe_pwm,
        flags,
        batch.battery_mv,
        batch.eye_frame_idx,
        batch.session_id,
    )
    imu_bytes = b"".join(
        struct.pack(
            IMU_SAMPLE_FMT,
            s.ax_mg,
            s.ay_mg,
            s.az_mg,
            s.gx_ddeg_s,
            s.gy_ddeg_s,
            s.gz_ddeg_s,
        )
        for s in batch.imu_samples
    )
    return pack_packet(
        PacketType.EYETRACK_BATCH,
        DeviceType.EYE_TRACKER_GLASSES,
        device_id,
        seq,
        timestamp_us,
        meta + imu_bytes,
    )


def unpack_eyetrack_batch(payload: bytes) -> EyeTrackBatchPayload:
    meta_size = struct.calcsize(EYETRACK_BATCH_META_FMT)
    imu_count, ir_pwm_pct, flags, battery_mv, eye_frame_idx, session_id = struct.unpack(
        EYETRACK_BATCH_META_FMT, payload[:meta_size]
    )
    sample_size = struct.calcsize(IMU_SAMPLE_FMT)
    expected = meta_size + imu_count * sample_size
    if len(payload) != expected:
        raise ValueError(f"EYETRACK_BATCH size mismatch: expected {expected}, got {len(payload)}")
    samples: list[ImuSampleRaw] = []
    for idx in range(imu_count):
        off = meta_size + idx * sample_size
        vals = struct.unpack(IMU_SAMPLE_FMT, payload[off : off + sample_size])
        samples.append(ImuSampleRaw(*vals))
    return EyeTrackBatchPayload(
        imu_samples=samples,
        ir_pwm_pct=ir_pwm_pct,
        flags=flags,
        battery_mv=battery_mv,
        eye_frame_idx=eye_frame_idx,
        session_id=session_id,
    )


def pack_sync_pulse(
    device_id: int,
    seq: int,
    timestamp_us: int,
    pulse: EyeTrackSyncPulsePayload,
) -> bytes:
    payload = struct.pack(
        SYNC_PULSE_FMT,
        pulse.pulse_id,
        pulse.eye_frame_idx,
        pulse.duration_ms,
        pulse.ir_marker_active,
        pulse.trigger_source,
        pulse.pulse_device_ts_us,
    )
    return pack_packet(
        PacketType.EYETRACK_SYNC_PULSE,
        DeviceType.EYE_TRACKER_GLASSES,
        device_id,
        seq,
        timestamp_us,
        payload,
    )


def unpack_sync_pulse(payload: bytes) -> EyeTrackSyncPulsePayload:
    return EyeTrackSyncPulsePayload(*struct.unpack(SYNC_PULSE_FMT, payload))


def pack_eyetrack_cmd(
    device_id: int,
    seq: int,
    timestamp_us: int,
    cmd: EyeTrackCmdPayload,
) -> bytes:
    param_u8 = cmd.param_u8
    if cmd.cmd_code == EyeTrackCmdCode.SET_IR_PWM:
        param_u8, _ = clamp_ir_pwm_pct(param_u8)
    payload = struct.pack(
        EYETRACK_CMD_FMT,
        cmd.cmd_id,
        cmd.cmd_code,
        param_u8,
        cmd.param_u16,
        cmd.session_id,
    )
    return pack_packet(
        PacketType.EYETRACK_CMD,
        DeviceType.EYE_TRACKER_GLASSES,
        device_id,
        seq,
        timestamp_us,
        payload,
    )


def unpack_eyetrack_cmd(payload: bytes) -> EyeTrackCmdPayload:
    return EyeTrackCmdPayload(*struct.unpack(EYETRACK_CMD_FMT, payload))


def pack_eyetrack_status(
    device_id: int,
    seq: int,
    timestamp_us: int,
    status: EyeTrackStatusPayload,
) -> bytes:
    safe_pwm, _ = clamp_ir_pwm_pct(status.ir_pwm_pct)
    payload = struct.pack(
        EYETRACK_STATUS_FMT,
        status.mode,
        safe_pwm,
        status.flags,
        status.battery_mv,
        status.eye_fps_x10,
        status.sd_free_mb,
        status.frames_written,
        status.sync_pulse_count,
        status.uptime_ms,
    )
    return pack_packet(
        PacketType.EYETRACK_STATUS,
        DeviceType.EYE_TRACKER_GLASSES,
        device_id,
        seq,
        timestamp_us,
        payload,
    )


def unpack_eyetrack_status(payload: bytes) -> EyeTrackStatusPayload:
    return EyeTrackStatusPayload(*struct.unpack(EYETRACK_STATUS_FMT, payload))
