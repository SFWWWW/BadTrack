# BadTrack ESP32-S3 双模采集固件说明

本目录提供与 [protocol/badbus_track_schema.json](../protocol/badbus_track_schema.json) 逐字节对齐的 ESP32-S3 固件：
- [include/badbus_track_protocol.h](eyetrack_esp32s3/include/badbus_track_protocol.h)：`BadBus v1` 眼动扩展 C 协议头（含编译期 `static_assert` 字节长度与 250B 上限校验）。
- [BadTrack_ESP32S3.ino](eyetrack_esp32s3/BadTrack_ESP32S3.ino)：Arduino IDE 一键编译版，支持：
  1. **标定/调焦模式（`CALIBRATION_WIFI_PREVIEW`）**：访问 `http://<设备IP>:81/` 查看实时红外暗瞳画面，方便微调铝丝/3D 支架角度；
  2. **实战防丢帧录制模式（`MATCH_SD_RECORDING`）**：长按 `GPIO6` 按键 1.5 秒进入，直接向 microSD 写入 `eye_sXXXX.mjpeg` 与 `eye_sXXXX_index.csv`（逐帧微秒时间戳 + 同步脉冲编号），开录与停录自动触发 80ms 同步 LED 脉冲；
  3. **人眼安全双保险**：软件硬钳位 `BADTRACK_IR_PWM_SAFETY_MAX_PCT = 35%`，并监测 `GPIO2` USB 充电互锁引脚（插线充电时自动切断红外照明）。

## 刷机与上场体检步骤
1. 在 Arduino IDE 中安装 `esp32` 开发板支持包（选择 **XIAO_ESP32S3** 或对应 ESP32-S3-CAM 板型，务必开启 **PSRAM: OPI PSRAM**）。
2. 根据所购 ESP32-S3-CAM 具体板型补全 `setup()` 中的摄像头引脚定义（如 XIAO ESP32S3 Sense 官方引脚宏），修改顶部 `WIFI_SSID` / `WIFI_PASS` / `HOST_IP`。
3. 烧录完成后打开 115200 波特率串口：确认打印 `microSD mounted OK` 与 `IR safety clamp <= 35%`。
4. **断掉 USB 线，切换至 3.7V 独立锂电池供电**，用万用表测量红外限流电阻压降确认单路峰值电流 $\le 18\text{ mA}$，方可佩戴试测。
