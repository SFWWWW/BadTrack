# BadTrack — 低成本可穿戴羽毛球眼动追踪与单/双打视觉注意力对比系统

> **一句话看懂 BadTrack**：面向羽毛球部活研究的**低成本开源可穿戴眼动仪与离线视觉分析框架**。通过 V0 极低预算单眼 850nm 红外护目镜改装（后期可零代码改动升级至 V1 嘉立创载板与 OpenSCAD 模块化支架），采集**部活主将 vs 新手**在**单打与双打**实战中的第一视角眼动数据，借助**击球事件对齐（Event-locked）+ 动态语义 AOI + 安静眼（Quiet Eye）+ 视线熵（SGE/GTE）+ 扫视路径比对（ScanMatch）**算法，量化“高手到底在看哪里、什么时候看、怎么切换视线”，并自动生成可执行的视觉训练处方与 300 DPI 论文级图表。

---

## 🧭 快速导航

| 你现在想看什么？ | 直达入口 | 说明 |
| :--- | :--- | :--- |
| **新手/文科生从零开始软硬件说明书** | [docs/05_beginner_complete_manual_zh.md](docs/05_beginner_complete_manual_zh.md) | 零电路、零代码、无 3D 打印也能走完的采购、接线体检、Arduino 烧录、Python 运行与实拍 SOP |
| **三语简易研究计划书（RP）** | [中文](docs/proposals/research_proposal_zh.md) · [English](docs/proposals/research_proposal_en.md) · [日本語](docs/proposals/research_proposal_ja.md) | 面向部活立项、指导教师沟通与发表申报的一页式研究计划书 |
| **系统架构、算法数学定义与二期预留契约** | [docs/01_architecture_and_research_plan.md](docs/01_architecture_and_research_plan.md) | V0→V1 系统链路、离线解算管线、四维对比算法公式与二期 Web 看板预留接口 |
| **V0 极低预算 BOM、免 3D 打印改装与红外安全** | [docs/02_v0_hardware_bom_and_safety.md](docs/02_v0_hardware_bom_and_safety.md) | 日元/人民币双币种采购清单、护目镜框免 3D 打印固定指南、850nm IR 人眼安全限流计算 |
| **单/双打混合实验设计与统计方案** | [docs/03_experiment_protocol_singles_doubles.md](docs/03_experiment_protocol_singles_doubles.md) | Phase 1 受控标定 → Phase 2 单/双打实战、非参数统计检验与 2–4 周前/后测验证模板 |
| **V1 硬件升级规范（嘉立创载板 & OpenSCAD）** | [docs/04_v1_hardware_upgrade_spec.md](docs/04_v1_hardware_upgrade_spec.md) | 二期单面 SMT 载板引脚分配、OpenSCAD 参数化支架与超轻拇指相机升级路线 |
| **BadBus v1 眼动扩展通信契约** | [protocol/badbus_track_schema.json](protocol/badbus_track_schema.json) | 100% 向后兼容 `BadArm` / `BadStep` / `BadEject` 的 `BadBus v1` 协议（`device_type=7/8`, `pkt_type=0x40..0x43`） |
| **ESP32-S3 双模采集与同步脉冲固件** | [firmware/eyetrack_esp32s3/BadTrack_ESP32S3.ino](firmware/eyetrack_esp32s3/BadTrack_ESP32S3.ino) | 标定 Wi-Fi 预览 + 实战 microSD 本地防丢帧录制 + 同步 LED 脉冲 + 红外安全 PWM 硬上限 |

---

## 🛠️ BadTrack V0 组装与实拍指导示意图

![BadTrack V0 眼动仪零件安装位置总图](docs/assets/badtrack_v0_goggle_placement.png)
*无损矢量原图：[badtrack_v0_goggle_placement.svg](docs/assets/badtrack_v0_goggle_placement.svg)（正面镜像提醒 + 右眼侧面安全禁区 + 后脑配重俯视 + ①–⑦ 耗材对照表）*

![BadTrack V0 零基础实物级接线图与万用表安全体检](docs/assets/badtrack_v0_wiring_and_safety.png)
*无损矢量原图：[badtrack_v0_wiring_and_safety.svg](docs/assets/badtrack_v0_wiring_and_safety.svg)（零件正负极速查 + `XIAO ESP32S3 Sense` 零交叉接线 + 直流 20V 档测电流体检）*

![BadTrack 球场实拍机位布置、9 点标定位置与 30 分钟实操流程](docs/assets/badtrack_v0_court_setup_and_steps.png)
*无损矢量原图：[badtrack_v0_court_setup_and_steps.svg](docs/assets/badtrack_v0_court_setup_and_steps.svg)（5–10 m 真实标定距离防视差 + `A–D` 独立验证点 + 5 步卡片清单）*

---

## 🚨 红外眼动与穿戴安全红线（必读）

> [!CAUTION]
> 1. **850nm 近红外 LED 严格限流（IEC 62471 人眼安全）**：单眼近红外照明严禁直接串联低阻或接入高功率安防红外灯！必须使用固定限流电阻 + 固件硬上限 PWM（默认 $\le 35\%$ 占空比，单颗电流 $\le 15\text{–}20\text{ mA}$，角膜处辐照度远低于 $10\text{ mW/cm}^2$ 连续暴露安全限值，详见 [02_v0_hardware_bom_and_safety.md](docs/02_v0_hardware_bom_and_safety.md)）。
> 2. **佩戴时严禁插接墙插/电脑 USB 线**：实战佩戴仅允许使用带保护板的单节 3.7V 锂电池供电。
> 3. **面部防撞保护**：羽毛球高速飞行有击中眼部风险，所有 V0/V1 眼动模组必须依托**透明防冲击运动护目镜框**安装，镜头与 LED 严禁伸入镜片内侧形成尖锐凸起。

---

## 🔬 核心研究亮点与四维对比算法

1. **真实球场上的“单打 vs 双打”自然眼动对照**：现有羽毛球眼动文献大多停留在屏幕遮挡任务或局部发接发环节；BadTrack 通过轻量化无线微卡录制 + 场边第三视角轻量化击球事件对齐，把研究推进到真实单打与双打对抗回合。
2. **动态语义 AOI（非像素坐标热力图）**：打球时头部剧烈晃动，直接统计屏幕像素没有意义。系统结合目标检测/姿态关键点与自适应角误差 Margin，将视线映射到 `对手拍面/手腕`、`对手持拍臂`、`对手躯干/髋部`、`对手头/下肢`、`羽球`、`球网/空档`，以及双打专属的 `己方搭档`、`第二名对手` 与 `结合部空档`。
3. **四维量化对比体系（以对手触球 $t=0$ 事件对齐）**：
   - **空间分布（Where）**：击球前预判窗 $[-500, 0]\text{ ms}$ 与击球后 $[0, +300]\text{ ms}$ 各 AOI 停留占比、首次注视落点、主将-新手分布 **JS / KL 散度**；
   - **安静眼（Quiet Eye, QE）**：动作启动前最终稳定注视（$\ge 100\text{ ms}, \le 3^\circ$）的起始提前量与持续时长；
   - **搜索结构与信息熵（How Structured）**：**静态视线熵（SGE）**、**一阶马尔可夫转移矩阵**与**转移视线熵（GTE）**；
   - **扫视路径与跨项迁移（Scanpath & Transfer）**：基于 Needleman-Wunsch 的 **ScanMatch** 序列相似度评分，以及从单打到双打的注意力重分配迁移指标。
4. **小样本学术严谨性 + 训练提升闭环**：内置 Mann-Whitney U / Wilcoxon 符号秩非参数检验与 Cliff's $\delta$ / Cohen's $d$ 效应量，并自动将个体差距映射为“线索引导动作观察（Cue-based AO）+ 不可预测多球喂球”训练处方。

---

## ⚡ 零硬件快速体验（1 分钟跑通全套仿真与论文出图）

无需等待硬件焊接，立即用内置物理级单/双打眼动仿真器运行完整的“主将组（3 人）vs 新手组（6 人）× 单打/双打”对照实验，生成统计报告、个体训练处方与 300 DPI 学术图表：

```bash
# 1. 创建虚拟环境并安装依赖
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
pip install -e .

# 2. 一键运行零硬件端到端仿真、统计对比与 300 DPI 出图
badtrack simulate --out outputs/demo_study --seed 42

# 3. 验证 5–9 点球场标定与头动/滑移补偿
badtrack calibrate-demo

# 4. 校验 BadBus v1 眼动扩展协议字节级兼容性
badtrack protocol-check

# 5. 运行完整自动化测试套件
pytest -v
```

运行 `badtrack simulate` 后，可在 `outputs/demo_study/` 查看：
- `study_summary.json` & `metrics_table.csv`：全部受试者单/双打四维指标与非参数统计检验（$p$ 值、FDR 校正与 Cliff's $\delta$ 效应量）
- `coaching_reports/`：每位新手与主将基准对比的 Markdown 诊断报告与专项训练处方
- `figures/`：5 张 300 DPI 论文级对比图（AOI 空间分布、Event-locked 时间窗热力带、转移概率矩阵、QE & 视线熵箱线图、单打 $\to$ 双打策略迁移图）

---

## 🧩 仓库目录结构

```text
BadTrack/
├── protocol/
│   └── badbus_track_schema.json                 # BadBus v1 眼动扩展协议契约
├── docs/
│   ├── 01_architecture_and_research_plan.md     # 全链路架构、算法公式与二期 Web 契约
│   ├── 02_v0_hardware_bom_and_safety.md         # V0 极低预算 BOM、免 3D 打印改装与 IR 安全
│   ├── 03_experiment_protocol_singles_doubles.md # Phase 1/2 混合实验设计与统计方案
│   └── 04_v1_hardware_upgrade_spec.md           # V1 嘉立创载板、OpenSCAD 与拇指相机升级规范
├── badtrack/
│   ├── models.py                                # 统一数据模型
│   ├── badbus.py                                # BadBus v1 打包/解包与 4-timestamp 时钟同步
│   ├── sync.py                                  # 同步 LED 脉冲检测与三路机位对齐 + 独立第三视角解析
│   ├── eye_pipeline.py                          # 暗瞳拟合、多项式/TPS 标定、IMU 滑移补偿、I-VT 注视切分
│   ├── aoi.py                                   # 单/双打动态语义 AOI 定义与 YOLO/Pose 适配器
│   ├── metrics.py                               # 四维对比算法（Event-locked, QE, SGE/GTE, JS/KL, ScanMatch）
│   ├── stats.py                                 # Mann-Whitney U, Wilcoxon, Cliff's delta, Cohen's d, FDR
│   ├── coaching.py                              # 差距画像、训练处方生成与前/后测效果追踪
│   ├── storage.py                               # HDF5 / JSONL 同构落盘与 CSV 导出
│   ├── simulator.py                             # 零硬件单/双打羽毛球眼动仿真器
│   ├── plotting.py                              # 300 DPI 学术图表渲染
│   └── cli.py                                   # badtrack 命令行工具
├── firmware/
│   ├── README.md                                # 刷机、接线与安全体检指南
│   └── eyetrack_esp32s3/
│       ├── include/badbus_track_protocol.h      # 与 JSON Schema 严格对齐的 C 头文件
│       └── BadTrack_ESP32S3.ino                 # 双模采集（Wi-Fi 预览 + microSD 录制 + 同步脉冲灯）
├── hardware/
│   └── v1_openscad/
│       └── badtrack_goggle_mount_v1.scad        # V1 参数化 3D 打印模块化支架
└── tests/                                       # 全模块单元测试与固件契约一致性测试
```
