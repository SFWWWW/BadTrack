/*
 * BadTrack V0/V1 Dual-Mode Wearable Eye-Tracker Firmware (ESP32-S3-CAM / XIAO ESP32S3 Sense)
 *
 * Modes:
 *   1. CALIBRATION_WIFI_PREVIEW : HTTP MJPEG live preview for IR focus/alignment + BadBus v1 UDP sync
 *   2. MATCH_SD_RECORDING       : Local microSD zero-drop MJPEG + CSV timestamp/sync-pulse logging
 *
 * Safety Interlocks:
 *   - 850nm IR LED PWM hard-clamped to <= BADTRACK_IR_PWM_SAFETY_MAX_PCT (35%)
 *   - Charging-lock pin immediately cuts IR illumination if USB VBUS is present while worn
 */

#include <Arduino.h>
#include <WiFi.h>
#include <WiFiUdp.h>
#include <FS.h>
#include <SD.h>
#include <SPI.h>
#include <esp_camera.h>
#include <esp_timer.h>
#include "include/badbus_track_protocol.h"

// ================= User Configuration =================
static const char* WIFI_SSID = "BadTrack_Gym_AP";
static const char* WIFI_PASS = "badtrack2026";
static const char* HOST_IP   = "192.168.4.1";
static const uint16_t BADBUS_UDP_PORT = 9001;
static const uint8_t DEVICE_ID = 1;

// ================= Pin Definitions (V0/V1 Aligned) =================
static const int PIN_IR_PWM       = 4;  // 850nm IR LED N-MOS gate (1k series + 100k pulldown)
static const int PIN_SYNC_LED     = 5;  // External high-brightness green/white sync LED (220R)
static const int PIN_MODE_BTN     = 6;  // Short press: sync pulse; Long press (>=1.5s): toggle mode
static const int PIN_EXT_TRIG_OUT = 44; // XIAO D7; GPIO7/8/9 (D8/D9/D10) reserved for microSD SPI on XIAO Sense
static const int PIN_VBAT_ADC     = 1;  // Battery divider ADC
static const int PIN_VBUS_LOCK    = 2;  // High when USB charger connected -> safety interlock
static const int PIN_SD_CS        = 21; // Default XIAO ESP32S3 Sense SD CS pin

// ================= Safety & Runtime State =================
static const uint32_t IR_PWM_FREQ_HZ = 5000;
static const uint8_t  IR_PWM_RES_BITS = 8;
static const uint8_t  DEFAULT_IR_PWM_PCT = 25;  // Safe default (<= 35%)

static BadTrackMode g_mode = MODE_CALIBRATION_WIFI_PREVIEW;
static uint8_t g_ir_pwm_pct = DEFAULT_IR_PWM_PCT;
static uint16_t g_flags = 0;
static uint32_t g_seq = 0;
static uint32_t g_session_id = 1;
static uint32_t g_frame_idx = 0;
static uint32_t g_pulse_id = 0;
static uint32_t g_last_status_ms = 0;
static uint32_t g_last_sync_ms = 0;
static uint32_t g_fps_window_start_ms = 0;
static uint32_t g_fps_window_frames = 0;
static uint16_t g_eye_fps_x10 = 0;

static WiFiUDP g_udp;
static WiFiServer g_preview_server(81);
static File g_mjpeg_file;
static File g_index_file;

static uint16_t read_battery_mv() {
  uint32_t mv = analogReadMilliVolts(PIN_VBAT_ADC);
  return static_cast<uint16_t>(mv * 2U);  // 100k / 100k voltage divider
}

static void apply_ir_pwm_safe(uint8_t requested_pct) {
  bool charging_locked = (digitalRead(PIN_VBUS_LOCK) == HIGH);
  if (charging_locked) {
    g_flags |= FLAG_CHARGING_LOCK_ACTIVE;
    g_flags &= ~FLAG_IR_LED_ON;
    ledcWrite(PIN_IR_PWM, 0);
    return;
  }
  g_flags &= ~FLAG_CHARGING_LOCK_ACTIVE;

  bool clamped = false;
  g_ir_pwm_pct = badtrack_clamp_ir_pwm(requested_pct, &clamped);
  if (clamped) {
    g_flags |= FLAG_IR_SAFETY_CLAMPED;
  } else {
    g_flags &= ~FLAG_IR_SAFETY_CLAMPED;
  }

  uint32_t duty = (static_cast<uint32_t>(g_ir_pwm_pct) * 255U) / 100U;
  ledcWrite(PIN_IR_PWM, duty);
  if (duty > 0) {
    g_flags |= FLAG_IR_LED_ON;
  } else {
    g_flags &= ~FLAG_IR_LED_ON;
  }
}

static void send_badbus_packet(uint8_t pkt_type, const void* payload, uint16_t payload_len) {
  if (WiFi.status() != WL_CONNECTED) return;
  if (sizeof(BadBusHeader) + payload_len > BADBUS_MAX_PACKET_BYTES) return;

  uint8_t buf[BADBUS_MAX_PACKET_BYTES];
  BadBusHeader hdr;
  hdr.magic[0] = BADBUS_MAGIC_0;
  hdr.magic[1] = BADBUS_MAGIC_1;
  hdr.version = BADBUS_VERSION;
  hdr.pkt_type = pkt_type;
  hdr.device_type = DEV_EYE_TRACKER_GLASSES;
  hdr.device_id = DEVICE_ID;
  hdr.payload_len = payload_len;
  hdr.seq = ++g_seq;
  hdr.timestamp_us = static_cast<uint64_t>(esp_timer_get_time());

  memcpy(buf, &hdr, sizeof(BadBusHeader));
  if (payload_len > 0 && payload != nullptr) {
    memcpy(buf + sizeof(BadBusHeader), payload, payload_len);
  }
  g_udp.beginPacket(HOST_IP, BADBUS_UDP_PORT);
  g_udp.write(buf, sizeof(BadBusHeader) + payload_len);
  g_udp.endPacket();
}

static void trigger_sync_pulse(uint16_t duration_ms, uint8_t trigger_source) {
  if (duration_ms < 40) duration_ms = 40;
  if (duration_ms > 200) duration_ms = 200;

  uint64_t ts_us = static_cast<uint64_t>(esp_timer_get_time());
  digitalWrite(PIN_SYNC_LED, HIGH);
  digitalWrite(PIN_EXT_TRIG_OUT, HIGH);

  ++g_pulse_id;
  if (g_index_file) {
    g_index_file.printf("PULSE,%lu,%lu,%llu,%u\n",
                        static_cast<unsigned long>(g_pulse_id),
                        static_cast<unsigned long>(g_frame_idx),
                        static_cast<unsigned long long>(ts_us),
                        static_cast<unsigned int>(duration_ms));
    g_index_file.flush();
  }

  BadTrackSyncPulsePayload p;
  p.pulse_id = g_pulse_id;
  p.eye_frame_idx = g_frame_idx;
  p.duration_ms = duration_ms;
  p.ir_marker_active = 1;
  p.trigger_source = trigger_source;
  p.pulse_device_ts_us = ts_us;
  send_badbus_packet(PKT_EYETRACK_SYNC_PULSE, &p, sizeof(p));

  delay(duration_ms);
  digitalWrite(PIN_SYNC_LED, LOW);
  digitalWrite(PIN_EXT_TRIG_OUT, LOW);
}

static bool start_sd_recording(uint32_t session_id) {
  if (!(g_flags & FLAG_SD_MOUNTED)) return false;
  g_session_id = session_id;
  g_frame_idx = 0;

  char mjpeg_path[48];
  char idx_path[48];
  snprintf(mjpeg_path, sizeof(mjpeg_path), "/eye_s%04lu.mjpeg", static_cast<unsigned long>(session_id));
  snprintf(idx_path, sizeof(idx_path), "/eye_s%04lu_index.csv", static_cast<unsigned long>(session_id));

  g_mjpeg_file = SD.open(mjpeg_path, FILE_WRITE);
  g_index_file = SD.open(idx_path, FILE_WRITE);
  if (!g_mjpeg_file || !g_index_file) {
    if (g_mjpeg_file) g_mjpeg_file.close();
    if (g_index_file) g_index_file.close();
    return false;
  }
  g_index_file.println("type,id,frame_idx,device_ts_us,bytes_or_ms");
  g_mode = MODE_MATCH_SD_RECORDING;
  g_flags |= FLAG_SD_RECORDING;
  g_flags &= ~FLAG_WIFI_PREVIEW_ACTIVE;
  trigger_sync_pulse(80, 2);  // Opening frame-sync pulse
  return true;
}

static void stop_sd_recording() {
  if (g_mode == MODE_MATCH_SD_RECORDING) {
    trigger_sync_pulse(80, 2);  // Closing frame-sync pulse for linear drift correction
  }
  if (g_mjpeg_file) {
    g_mjpeg_file.flush();
    g_mjpeg_file.close();
  }
  if (g_index_file) {
    g_index_file.flush();
    g_index_file.close();
  }
  g_flags &= ~FLAG_SD_RECORDING;
  g_mode = MODE_CALIBRATION_WIFI_PREVIEW;
  g_flags |= FLAG_WIFI_PREVIEW_ACTIVE;
}

static void poll_udp_commands() {
  int pkt_len = g_udp.parsePacket();
  if (pkt_len < static_cast<int>(sizeof(BadBusHeader))) return;

  uint8_t buf[BADBUS_MAX_PACKET_BYTES];
  int n = g_udp.read(buf, sizeof(buf));
  if (n < static_cast<int>(sizeof(BadBusHeader))) return;

  BadBusHeader hdr;
  memcpy(&hdr, buf, sizeof(BadBusHeader));
  if (hdr.magic[0] != BADBUS_MAGIC_0 || hdr.magic[1] != BADBUS_MAGIC_1) return;
  if (hdr.version != BADBUS_VERSION) return;

  if (hdr.pkt_type == PKT_EYETRACK_CMD && hdr.payload_len == sizeof(BadTrackCmdPayload)) {
    BadTrackCmdPayload cmd;
    memcpy(&cmd, buf + sizeof(BadBusHeader), sizeof(cmd));
    switch (cmd.cmd_code) {
      case CMD_START_CAL_PREVIEW:
        stop_sd_recording();
        break;
      case CMD_START_SD_REC:
        start_sd_recording(cmd.session_id > 0 ? cmd.session_id : g_session_id + 1);
        break;
      case CMD_STOP_SD_REC:
        stop_sd_recording();
        break;
      case CMD_TRIGGER_SYNC_PULSE:
        trigger_sync_pulse(cmd.param_u16 > 0 ? cmd.param_u16 : 80, 1);
        break;
      case CMD_SET_IR_PWM:
        apply_ir_pwm_safe(cmd.param_u8);
        break;
      default:
        break;
    }
  }
}

static void send_status_telemetry() {
  BadTrackStatusPayload st;
  st.mode = static_cast<uint8_t>(g_mode);
  st.ir_pwm_pct = g_ir_pwm_pct;
  st.flags = g_flags;
  st.battery_mv = read_battery_mv();
  st.eye_fps_x10 = g_eye_fps_x10;
  st.sd_free_mb = (g_flags & FLAG_SD_MOUNTED)
      ? static_cast<uint16_t>(min<uint64_t>(65535ULL, (SD.totalBytes() - SD.usedBytes()) / (1024ULL * 1024ULL)))
      : 0;
  st.frames_written = g_frame_idx;
  st.sync_pulse_count = g_pulse_id;
  st.uptime_ms = millis();
  send_badbus_packet(PKT_EYETRACK_STATUS, &st, sizeof(st));
}

static void serve_preview_client() {
  WiFiClient client = g_preview_server.available();
  if (!client) return;
  client.println("HTTP/1.1 200 OK");
  client.println("Content-Type: multipart/x-mixed-replace; boundary=frame");
  client.println();
  while (client.connected() && g_mode == MODE_CALIBRATION_WIFI_PREVIEW) {
    camera_fb_t* fb = esp_camera_fb_get();
    if (!fb) break;
    client.printf("--frame\r\nContent-Type: image/jpeg\r\nContent-Length: %u\r\n\r\n", fb->len);
    client.write(fb->buf, fb->len);
    client.print("\r\n");
    esp_camera_fb_return(fb);
    poll_udp_commands();
  }
  client.stop();
}

void setup() {
  Serial.begin(115200);
  pinMode(PIN_SYNC_LED, OUTPUT);
  digitalWrite(PIN_SYNC_LED, LOW);
  pinMode(PIN_EXT_TRIG_OUT, OUTPUT);
  digitalWrite(PIN_EXT_TRIG_OUT, LOW);
  pinMode(PIN_MODE_BTN, INPUT_PULLUP);
  pinMode(PIN_VBUS_LOCK, INPUT_PULLDOWN);

  ledcAttach(PIN_IR_PWM, IR_PWM_FREQ_HZ, IR_PWM_RES_BITS);
  apply_ir_pwm_safe(DEFAULT_IR_PWM_PCT);

  if (SD.begin(PIN_SD_CS)) {
    g_flags |= FLAG_SD_MOUNTED;
    Serial.println("[BadTrack] microSD mounted OK");
  } else {
    Serial.println("[BadTrack] WARN: microSD not mounted (preview mode only)");
  }

  // Camera config tuned for high-FPS 240x240 grayscale/JPEG eye capture
  camera_config_t config = {};
  config.pixel_format = PIXFORMAT_JPEG;
  config.frame_size = FRAMESIZE_240X240;
  config.jpeg_quality = 14;
  config.fb_count = 2;
  config.grab_mode = CAMERA_GRAB_LATEST;
  // NOTE: Set XCLK/SIOD/D0..D7 pins matching your exact ESP32-S3-CAM variant (e.g., XIAO Sense)
  esp_camera_init(&config);

  WiFi.mode(WIFI_STA);
  WiFi.begin(WIFI_SSID, WIFI_PASS);
  g_udp.begin(BADBUS_UDP_PORT);
  g_preview_server.begin();
  g_flags |= FLAG_WIFI_PREVIEW_ACTIVE;
  g_fps_window_start_ms = millis();
  Serial.printf("[BadTrack] Ready. IR safety clamp <= %u%%. Mode=CAL_WIFI_PREVIEW\n",
                BADTRACK_IR_PWM_SAFETY_MAX_PCT);
}

void loop() {
  // Periodic charging-interlock safety check
  apply_ir_pwm_safe(g_ir_pwm_pct);
  poll_udp_commands();

  // Button handling: short press -> sync pulse; long press (>=1.5s) -> toggle SD recording
  if (digitalRead(PIN_MODE_BTN) == LOW) {
    uint32_t press_start = millis();
    while (digitalRead(PIN_MODE_BTN) == LOW && (millis() - press_start) < 1600) {
      delay(10);
    }
    if (millis() - press_start >= 1500) {
      if (g_mode == MODE_MATCH_SD_RECORDING) {
        stop_sd_recording();
      } else {
        start_sd_recording(g_session_id + 1);
      }
    } else {
      trigger_sync_pulse(80, 0);
    }
    delay(250);
  }

  if (g_mode == MODE_MATCH_SD_RECORDING) {
    camera_fb_t* fb = esp_camera_fb_get();
    if (fb) {
      uint64_t ts_us = static_cast<uint64_t>(esp_timer_get_time());
      g_mjpeg_file.write(fb->buf, fb->len);
      ++g_frame_idx;
      ++g_fps_window_frames;
      g_index_file.printf("FRAME,0,%lu,%llu,%u\n",
                          static_cast<unsigned long>(g_frame_idx),
                          static_cast<unsigned long long>(ts_us),
                          static_cast<unsigned int>(fb->len));
      if ((g_frame_idx % 60U) == 0U) {
        g_mjpeg_file.flush();
        g_index_file.flush();
      }
      esp_camera_fb_return(fb);
    }
  } else if (g_mode == MODE_CALIBRATION_WIFI_PREVIEW) {
    serve_preview_client();
  }

  uint32_t now = millis();
  if (now - g_fps_window_start_ms >= 1000) {
    g_eye_fps_x10 = static_cast<uint16_t>((g_fps_window_frames * 10000UL) / max<uint32_t>(1, now - g_fps_window_start_ms));
    g_fps_window_frames = 0;
    g_fps_window_start_ms = now;
  }
  if (now - g_last_status_ms >= 1000) {
    send_status_telemetry();
    g_last_status_ms = now;
  }
  if (now - g_last_sync_ms >= 2000) {
    BadBusSyncPayload sp = {static_cast<uint64_t>(esp_timer_get_time()), 0, 0};
    send_badbus_packet(PKT_SYNC_REQ, &sp, sizeof(sp));
    g_last_sync_ms = now;
  }
}
