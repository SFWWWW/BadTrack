#pragma once

#include <stdint.h>

// BadBus v1 Eye-Tracking Extension C Contract
// Strictly byte-aligned with protocol/badbus_track_schema.json (little-endian, <= 250 B)

#define BADBUS_MAGIC_0 'B'
#define BADBUS_MAGIC_1 'A'
#define BADBUS_VERSION 1
#define BADBUS_MAX_PACKET_BYTES 250

// IEC 62471 Software Hard Safety Limit for 850nm Near-IR Eye Illumination
#define BADTRACK_IR_PWM_SAFETY_MAX_PCT 35

// Packet types (0x01..0x34 inherited from BadArm/BadStep/BadEject; 0x40..0x43 reserved for BadTrack)
enum BadBusPacketType : uint8_t {
  PKT_HEARTBEAT = 0x01,
  PKT_SYNC_REQ = 0x02,
  PKT_SYNC_RESP = 0x03,
  PKT_ARMBAND_BATCH = 0x10,
  PKT_INSOLE_BATCH = 0x20,
  PKT_EJECTOR_TELEMETRY = 0x30,
  PKT_EYETRACK_BATCH = 0x40,
  PKT_EYETRACK_SYNC_PULSE = 0x41,
  PKT_EYETRACK_CMD = 0x42,
  PKT_EYETRACK_STATUS = 0x43,
};

// Device types (7 & 8 allocated to BadTrack)
enum BadBusDeviceType : uint8_t {
  DEV_ARMBAND_4CH_IMU = 1,
  DEV_INSOLE_LEFT = 2,
  DEV_INSOLE_RIGHT = 3,
  DEV_RACKET_IMU = 4,
  DEV_CAMERA_NODE = 5,
  DEV_SHUTTLE_EJECTOR = 6,
  DEV_EYE_TRACKER_GLASSES = 7,
  DEV_POV_CAMERA_NODE = 8,
};

enum BadTrackMode : uint8_t {
  MODE_IDLE = 0,
  MODE_CALIBRATION_WIFI_PREVIEW = 1,
  MODE_MATCH_SD_RECORDING = 2,
  MODE_FAULT_IR_SAFETY = 3,
};

enum BadTrackCmdCode : uint8_t {
  CMD_SET_IDLE = 0,
  CMD_START_CAL_PREVIEW = 1,
  CMD_START_SD_REC = 2,
  CMD_STOP_SD_REC = 3,
  CMD_TRIGGER_SYNC_PULSE = 4,
  CMD_SET_IR_PWM = 5,
};

enum BadTrackStatusFlags : uint16_t {
  FLAG_SD_MOUNTED = (1U << 0),
  FLAG_SD_RECORDING = (1U << 1),
  FLAG_WIFI_PREVIEW_ACTIVE = (1U << 2),
  FLAG_IMU_PRESENT = (1U << 3),
  FLAG_IR_LED_ON = (1U << 4),
  FLAG_IR_SAFETY_CLAMPED = (1U << 5),
  FLAG_CHARGING_LOCK_ACTIVE = (1U << 6),
  FLAG_SLIP_IMPACT_ALERT = (1U << 7),
};

#pragma pack(push, 1)

struct BadBusHeader {
  char magic[2];
  uint8_t version;
  uint8_t pkt_type;
  uint8_t device_type;
  uint8_t device_id;
  uint16_t payload_len;
  uint32_t seq;
  uint64_t timestamp_us;
};

struct BadBusSyncPayload {
  uint64_t t1_device_us;
  uint64_t t2_host_rx_us;
  uint64_t t3_host_tx_us;
};

struct BadTrackImuSample {
  int16_t ax_mg;
  int16_t ay_mg;
  int16_t az_mg;
  int16_t gx_ddeg_s;
  int16_t gy_ddeg_s;
  int16_t gz_ddeg_s;
};

struct BadTrackBatchMeta {
  uint8_t imu_count;
  uint8_t ir_pwm_pct;
  uint16_t flags;
  uint16_t battery_mv;
  uint32_t eye_frame_idx;
  uint32_t session_id;
};

struct BadTrackSyncPulsePayload {
  uint32_t pulse_id;
  uint32_t eye_frame_idx;
  uint16_t duration_ms;
  uint8_t ir_marker_active;
  uint8_t trigger_source;
  uint64_t pulse_device_ts_us;
};

struct BadTrackCmdPayload {
  uint32_t cmd_id;
  uint8_t cmd_code;
  uint8_t param_u8;
  uint16_t param_u16;
  uint32_t session_id;
};

struct BadTrackStatusPayload {
  uint8_t mode;
  uint8_t ir_pwm_pct;
  uint16_t flags;
  uint16_t battery_mv;
  uint16_t eye_fps_x10;
  uint16_t sd_free_mb;
  uint32_t frames_written;
  uint32_t sync_pulse_count;
  uint32_t uptime_ms;
};

#pragma pack(pop)

static_assert(sizeof(BadBusHeader) == 20, "BadBusHeader must be 20 bytes");
static_assert(sizeof(BadBusSyncPayload) == 24, "BadBusSyncPayload must be 24 bytes");
static_assert(sizeof(BadTrackImuSample) == 12, "BadTrackImuSample must be 12 bytes");
static_assert(sizeof(BadTrackBatchMeta) == 14, "BadTrackBatchMeta must be 14 bytes");
static_assert(sizeof(BadTrackSyncPulsePayload) == 20, "BadTrackSyncPulsePayload must be 20 bytes");
static_assert(sizeof(BadTrackCmdPayload) == 12, "BadTrackCmdPayload must be 12 bytes");
static_assert(sizeof(BadTrackStatusPayload) == 22, "BadTrackStatusPayload must be 22 bytes");
static_assert(
    sizeof(BadBusHeader) + sizeof(BadTrackBatchMeta) + 10 * sizeof(BadTrackImuSample) <= BADBUS_MAX_PACKET_BYTES,
    "EYETRACK_BATCH must fit within 250-byte ESP-NOW limit");

static inline uint8_t badtrack_clamp_ir_pwm(uint8_t requested_pct, bool* was_clamped) {
  if (requested_pct > BADTRACK_IR_PWM_SAFETY_MAX_PCT) {
    if (was_clamped) *was_clamped = true;
    return BADTRACK_IR_PWM_SAFETY_MAX_PCT;
  }
  if (was_clamped) *was_clamped = false;
  return requested_pct;
}
