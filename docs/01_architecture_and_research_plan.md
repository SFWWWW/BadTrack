# 01 系统架构、四维对比算法数学定义与二期预留契约

## 一、系统总体架构（采集-解算-对比-提升四层解耦）

BadTrack 采用**“低成本硬件采集 + 全离线科研解算”**架构，确保佩戴端极致轻量化与零丢帧，同时把高算力计算机视觉与信息论对比算法留在电脑端运行，并允许 V0 极低预算硬件向 V1 实战硬件平滑升级而**无需修改任何分析算法代码**。

![BadTrack V0 眼动仪零件安装位置总图](assets/badtrack_v0_goggle_placement.png)

![BadTrack 球场实拍机位布置与 9 点标定流程](assets/badtrack_v0_court_setup_and_steps.png)

```mermaid
flowchart TB
    subgraph L1["1. 场馆同步采集层（V0 护目镜改装 / V1 载板+OpenSCAD）"]
        E["ESP32-S3 单眼 850nm IR<br/>标定: Wi-Fi 预览 / 实战: microSD 录制<br/>+ 头部 ICM-42688-P IMU (预留)"]
        P["独立第一视角 POV 相机<br/>V0: 第二块 ESP32-S3-CAM 或旧手机<br/>V1: 20–35g 1080p60 拇指相机"]
        T["场边三脚架第三视角旧手机<br/>全场 60fps 固定机位"]
        S["眼镜外侧同步 LED 脉冲<br/>+ BadBus v1 四时间戳对表"]
        S -.-> E & P & T
    end

    subgraph L2["2. Python 离线眼动与场景解算层"]
        SYNC["三路视频帧级对齐<br/>sync.py (同步脉冲峰值 + 漂移线性校正)"]
        PUPIL["暗瞳椭圆拟合 + 5–9 点球场 TPS 标定<br/>eye_pipeline.py (+ IMU 滑移/头动补偿 + I-VT 注视切分)"]
        AOI["第一视角动态语义 AOI 提取<br/>aoi.py (YOLO-Pose/目标框 + 自适应角误差 Margin)"]
        HIT["独立轻量第三视角击球事件解析<br/>sync.py -> hit_events.json (t=0 触球时刻 / 球种 / 双打阵型)"]
        E & P & T --> SYNC
        SYNC --> PUPIL & AOI & HIT
    end

    subgraph L3["3. 主将 vs 新手单/双打四维对比算法层"]
        M["metrics.py<br/>① Event-locked AOI 占比 & JS/KL 散度<br/>② Quiet Eye 起始提前量与时长<br/>③ SGE / GTE 视线熵 & Markov 转移矩阵<br/>④ ScanMatch 扫视路径相似度 & 单→双打迁移指标"]
        ST["stats.py<br/>Mann-Whitney U / Wilcoxon / Cliff's δ / Cohen's d / BH-FDR"]
        PUPIL & AOI & HIT --> M --> ST
    end

    subgraph L4["4. 学术输出与球员提升闭环层"]
        PLOT["plotting.py<br/>300 DPI 论文级五联图 + HDF5/CSV 归档"]
        COACH["coaching.py<br/>差距画像 -> 线索引导动作观察 + 不可预测喂球处方<br/>+ 2–4 周前/后测追踪"]
        ST --> PLOT & COACH
    end
```

---

## 二、离线眼动解算管线数学模型

### 2.1 暗瞳检测与多点球场标定（`eye_pipeline.py`）
在 850nm 近红外照明与窄带滤光片下，深色虹膜反射近红外光呈亮灰，瞳孔吸收红外光呈低灰度椭圆（Dark Pupil）。离线管线逐帧提取瞳孔质心 $(u_t, v_t)$ 及长短轴 $(a_t, b_t)$，并根据圆度与面积突变自动剔除眨眼（Blink Mask）。

由于羽毛球目标距离多在 $3\text{–}13\text{ m}$ 的远场平面（视差误差远小于近距离桌面场景），在球场架设 5–9 个已知第一视角坐标 $(x_k, y_k)$ 的标定点（如球网左/中/右、对场发球线中点与底线角），同时支持两种映射模型：
1. **二阶双变量多项式（Polynomial-2D，稳健抗噪、V0 标定点数少时首选）**：
   $$x = \sum_{i+j \le 2} c_{ij}^{(x)} u^i v^j, \qquad y = \sum_{i+j \le 2} c_{ij}^{(y)} u^i v^j$$
   通过岭回归（Ridge Regularization, $\lambda = 10^{-4}$）求解，防止少量标定点过拟合。
2. **薄板样条（Thin-Plate Spline, TPS，适合 9 点及以上非线性大视场畸变）**：
   $$f(u, v) = a_0 + a_1 u + a_2 v + \sum_{k=1}^{K} w_k \, \phi\!\left(\|(u, v) - (u_k, v_k)\|_2\right), \quad \phi(r) = r^2 \ln(r + \varepsilon)$$

### 2.2 IMU 辅助头动与镜架滑移补偿
当佩戴头部 `ICM-42688-P` 6 轴 IMU 时：
- **急停/起跳冲击告警**：当合加速度 $\|a_t\| > 3.5\,g$ 或角速度峰值 $\|\omega_t\| > 450^\circ/\text{s}$ 时，标记潜在镜架滑移事件（`SLIP_IMPACT_ALERT`）。
- **漂移校正（Drift Compensation）**：结合每局间隙的 1 点快速复核（盯球网中心标志 1 秒），对段内视线施加线性偏移补偿 $\hat{\mathbf{g}}_t = \mathbf{g}_t - \boldsymbol{\delta}_{\text{slip}}(t)$。
- **I-VT 注视/扫视切分**：将像素位移转换为视角速度 $\omega_{\text{eye}}(t)$（$^\circ/\text{s}$），若连续 $\ge 80\text{ ms}$ 内角速度低于阈值 $\theta_{\text{fix}} = 35^\circ/\text{s}$ 则归为一次**注视（Fixation）**，否则归为扫视（Saccade）或平滑追踪（Smooth Pursuit）。

---

## 三、动态语义 AOI 定义与自适应角误差 Margin（`aoi.py`）

遵循眼动方法论规范（Behavior Research Methods, 2025），自制眼动仪典型角误差约 $\sigma_{\text{err}} \approx 1.5^\circ\text{–}2.5^\circ$。为避免羽球、球拍等小目标命中率被低估，每个动态边界框在像素空间按当前相机的视场角（FOV）向外扩展缓冲边距：

$$m_{\text{px}} = \frac{\theta_{\text{margin}}}{\text{HFOV}} \cdot W_{\text{img}}$$

默认 $\theta_{\text{margin}} = 2.0^\circ$（可按 Phase 1 实测标定角误差自动调整）。当视线同时落入多个重叠 AOI 时，按语义优先级裁决：`shuttle` > `opp_racket_wrist` > `opp_arm` > `opp_trunk` > `opp_head_legs` > `partner` > `opp_partner` > `net_space` > `seam_space` > `background`。

| AOI 编码 | 语义含义 | 适用项目 | 羽毛球视觉研究意义 |
| :--- | :--- | :---: | :--- |
| `opp_racket_wrist` | 主击球对手的球拍面与手腕 | 单/双打 | 专家预判出球线路、力度与假动作的最高价值线索 |
| `opp_arm` | 对手持拍手臂与肩部 | 单/双打 | 早期击球深度（高远/吊/杀）运动学线索 |
| `opp_trunk` | 对手躯干与髋部 | 单/双打 | 整体重心与身体朝向锚点（视觉支点 Visual Pivot） |
| `opp_head_legs` | 对手头部与下肢 | 单/双打 | 新手常见低效注视区 |
| `shuttle` | 飞行中的羽毛球 | 单/双打 | 追球/来球轨迹追踪（过早或全程追球常反映预判不足） |
| `net_space` | 球网带与对方防守空档 | 单/双打 | 发球瞄准、网前抢点与线路决策区 |
| `partner` | 己方搭档位置与站姿 | **双打专属** | 轮转补位与防撞拍协同意识 |
| `opp_partner` | 另一名非击球对手（如网前封网者） | **双打专属** | 识别对方封网压迫与寻找空档 |
| `seam_space` | 双打两人结合部/前后空档 | **双打专属** | 双打战术进攻空档搜索 |

---

## 四、四维对比算法数学定义（`metrics.py`）

所有回合均以第三视角标定的**对手拍球接触瞬间 $t = 0$** 为基准进行事件对齐，重点剖析：
- **预判窗（Anticipation Window）**：$[-500\text{ ms}, 0\text{ ms}]$
- **追球/反应窗（Flight-Response Window）**：$[0\text{ ms}, +300\text{ ms}]$

### 维度 1：空间注意力分布与分布散度（Where）
- **各 AOI 停留时间占比**：$p_i = \frac{T_i}{\sum_j T_j}$，其中重点派生**预判线索占比（Anticipatory Cue Ratio）**：
  $$R_{\text{cue}} = p_{\text{opp\_racket\_wrist}} + p_{\text{opp\_arm}} + p_{\text{opp\_trunk}} \quad \text{于 } [-500, 0]\text{ ms}$$
- **主将-新手分布差异（Jensen-Shannon 散度，有界于 $[0, 1]$，对称且平滑）**：
  $$D_{\text{JS}}(P \,\|\, Q) = \frac{1}{2} D_{\text{KL}}(P \,\|\, M) + \frac{1}{2} D_{\text{KL}}(Q \,\|\, M), \quad M = \frac{1}{2}(P + Q)$$

### 维度 2：安静眼（Quiet Eye, QE）
按 Vickers 标准，在关键动作窗口（对手触球前后 $[-450\text{ ms}, +150\text{ ms}]$）内，提取落于任务相关核心 AOI（`opp_racket_wrist` / `opp_arm` / `opp_trunk` / `shuttle` / `net_space`）上**持续时长 $\ge 100\text{ ms}$ 且空间离散度 $\le 3^\circ$ 的最后一次稳定注视**：
- **QE 持续时长（$\text{QE}_{\text{dur}}$, ms）**
- **QE 起始提前量（$\text{QE}_{\text{onset}}$, 相对 $t=0$ 的毫秒数，负值越早表示预判启动越提前）**

### 维度 3：搜索结构与信息论视线熵（Krejtz et al., 2014）
设有效动态 AOI 集合大小为 $N$，稳态注视分布为 $p_i$，一阶马尔可夫转移概率为 $p_{ij} = P(\text{AOI}_{k+1} = j \mid \text{AOI}_k = i)$：
- **归一化静态视线熵（Stationary Gaze Entropy, SGE）**：
  $$H_s = -\frac{1}{\log_2 N} \sum_{i=1}^{N} p_i \log_2 p_i \in [0, 1]$$
  反映注意力空间分布的广度（$H_s$ 越低越集中）。
- **归一化转移视线熵（Gaze Transition Entropy, GTE）**：
  $$H_t = -\frac{1}{\log_2 N} \sum_{i=1}^{N} p_i \sum_{j=1}^{N} p_{ij} \log_2 p_{ij} \in [0, 1]$$
  反映视线在 AOI 之间切换路径的随机性与复杂度（$H_t$ 越低表示扫视策略越结构化、可预测）。

### 维度 4：扫视路径相似度（ScanMatch）与单 $\to$ 双打策略迁移
- **ScanMatch 相似度**：将每次注视按时间分箱（默认 $\Delta t = 50\text{ ms}$）编码为 AOI 符号序列，采用基于语义相似度替代矩阵的 **Needleman-Wunsch 全局序列比对**，归一化输出 $S_{\text{scan}} \in [0, 1]$（越接近 1 表示该新手回合的时序看球节奏越贴近主将基准）。
- **单打 $\to$ 双打策略迁移指标（Doubles Adaptation Index）**：
  $$\Delta_{\text{dbl}} = \left(p_{\text{partner}}^{\text{dbl}} + p_{\text{opp\_partner}}^{\text{dbl}} + p_{\text{seam}}^{\text{dbl}}\right), \qquad \Delta H_s = H_s^{\text{dbl}} - H_s^{\text{sgl}}$$
  用于检验主将与新手在进入双打后，是否有效将部分注意力从单一对手重新分配到搭档、第二对手与结合部空档。

---

## 五、统一数据存储与二期 Web 看板预留契约

### 5.1 HDF5 / JSONL 同构落盘（`storage.py`）
与 `BadArm`/`BadStep` 保持同构结构（若环境未安装 `h5py`，自动无损降级为 `session.json + gaze.jsonl`）：
```text
session_<player_id>_<mode>_<id>.h5
├── /meta                 # player_id, skill_group (captain/novice), discipline (singles/doubles), phase (pre/post), cal_err_deg
├── /eye/gaze             # [N, 7] (host_ts_us, norm_x, norm_y, pupil_r, conf, head_gyro_dps, aoi_code)
├── /events/hits          # [M, ...] (hit_id, contact_ts_us, shot_type, formation, outcome)
└── /analysis/metrics     # 回合级与场次级四维指标 JSON
```

### 5.2 二期本地 Web 看板预留接口
一期全部算法与报告逻辑封装在纯 Python 库 `badtrack/` 中（与 CLI 完全解耦）。二期接入 FastAPI + 静态 HTML 看板时，直接包装 `protocol/badbus_track_schema.json` 中定义的 `/api/v1/sessions`、`/api/v1/compare` 与 `/api/v1/coaching/{player_id}` 即可零重写上线。
