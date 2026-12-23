# 04 V1 硬件升级规范（嘉立创经济型载板、OpenSCAD 模块化支架与拇指相机）

当 V0 免 3D 打印原型完成 Phase 1 精度验证与首轮数据采集后，可按本规范平滑升级至 **V1 实战形态（目标预算 6,000–16,000 円 / ¥300–800）**，**全程无需修改 Python 离线解算与对比算法代码**。

---

## 一、V0 $\to$ V1 升级对比

| 模块 | V0 验证型（免 3D 打印） | V1 实战型（升级目标） | 收益 |
| :--- | :--- | :--- | :--- |
| **机械结构** | 护目镜框 + 铝丝支臂 + 扎带 | 护目镜框 + [hardware/v1_openscad/badtrack_goggle_mount_v1.scad](../hardware/v1_openscad/badtrack_goggle_mount_v1.scad) 模块化 PETG 3D 打印件（燕尾滑槽可调瞳距/倾角） | 拆装 10 秒、镜架滑移减少 >60%、外观整洁适合发表拍摄 |
| **主控载板** | 洞洞板飞线限流电阻与 N-MOS | 嘉立创 2 层 Top 单面经济型 SMT 载板（`42.0 × 24.0 mm`，贴装于镜腿外侧外壳内） | 消除接触不良与杂散焊点，直接板载 `ICM-42688-P` IMU |
| **POV 场景相机** | 第二块 ESP32-S3-CAM 或旧手机 | 20–35g 超轻 1080p 60fps 拇指运动相机（如拆壳/微型磁吸运动相机） | 解决高速挥拍与转头拖影，YOLO-Pose 与动态 AOI 检出率显著提升 |
| **眼部光学** | 单眼 OV2640 850nm 无 IR-cut | 升级高速微型红外模组（$\ge 60\text{–}90\text{ fps}$ 短曝光），保留 850nm 双 LED 安全限流环 | 安静眼（QE）时间分辨率从 ~33 ms 提升至 ~11–16 ms |

---

## 二、V1 嘉立创单面 SMT 载板引脚规划（对齐 `BadArm`/`BadStep` 规范）

与 `BadStep Carrier v1.0` 保持相同工程纪律：**2 层 FR4（1.0 mm 轻量化板厚）、100% Top 面贴片、独立锂电池供电 + 物理充电互锁（充电口朝向贴皮/镜腿内侧，佩戴不可插线）**。

| 模块 / 接口 | ESP32-S3 引脚 | 电气规范与安全设计 |
| :--- | :---: | :--- |
| **850nm IR LED PWM** | `GPIO4` | 经 `1 kΩ` 驱动 `AO3400` N-MOS + `100 kΩ` 下拉；每路串联 `120 Ω 0805` 限流电阻 + 预留 `0 Ω` 电流测试点 |
| **外侧同步脉冲 LED** | `GPIO5` | 串联 `220 Ω` 驱动前额高亮绿/白 0805 LED（外接短排线至眉心同步灯座） |
| **机身功能/同步按键** | `GPIO6` | 内部上拉 + 硬件 `100 nF` RC 消抖（短按触发同步脉冲，长按 2s 切换 Wi-Fi 预览 / SD 录制） |
| **外部硬件同步触发口** | `GPIO44` (`XIAO D7`) | 预留 2-pin JST-SH，可选对接 V0 第二块 ESP32-S3-CAM 或外部光电同步器（避开 XIAO Sense microSD SPI 占用的 `GPIO7/8/9`） |
| **头部 `ICM-42688-P` IMU (SPI)** | `GPIO10(CS) / GPIO11(MOSI) / GPIO12(SCK) / GPIO13(MISO) / GPIO14(INT)` | 独立高速 SPI，200 Hz 采样直接打包写入 microSD 与 `BadBus v1` (`EYETRACK_BATCH`) |
| **电池电压监测** | `GPIO1 (ADC1_CH0)` | `100 kΩ / 100 kΩ` 分压 + `100 nF` 滤波，实时上报 `battery_mv` |
| **充电互锁检测** | `GPIO2` | 经分压检测 USB VBUS；检测到充电插拔时固件自动置位 `CHARGING_LOCK_ACTIVE` 并强制关闭 IR LED |
| **OV2640/microSD 接口** | 按 XIAO ESP32S3 Sense 或主板原生排针保留 | 直接插接现有 ESP32-S3-CAM 核心板，降低二期打板风险 |

---

## 三、V1 OpenSCAD 模块化支架说明

参数化模型位于 [hardware/v1_openscad/badtrack_goggle_mount_v1.scad](../hardware/v1_openscad/badtrack_goggle_mount_v1.scad)，包含三个独立可打印件（推荐 **PETG 黑色哑光**，0.2 mm 层高，35% 填充，总重 $< 18\text{ g}$）：
1. **护目镜下缘卡扣座（Goggle Frame Clip）**：夹持镜框外侧边缘，带 M2 锁紧螺母槽与防滑硅胶垫留隙；
2. **单眼红外摄像头与双 LED 调节臂（IR Eye Arm）**：带球铰/销轴俯仰调节孔，确保光学元件始终位于护目镜镜片**外侧**；
3. **眉心 POV 拇指相机与同步脉冲 LED 座（Bridge POV Mount）**：支持俯仰角 $0^\circ\text{–}15^\circ$ 微调，集成同步脉冲 LED 导光窗，使 POV 边角与场边第三视角同时稳定捕获闪光上升沿。
