# Concise Research Proposal — BadTrack

**Title**: *BadTrack: A Low-Cost Open-Source Wearable Eye-Tracker for Comparing Singles and Doubles Visual Attention Between Expert and Novice Badminton Players*

---

## 1. Background and Research Gap

Badminton is among the fastest racket sports in shuttlecock launch velocity. Because defenders operate under extreme temporal constraints, skilled players rely on **anticipatory visual search**—reading kinematic cues from the opponent's racket face, wrist, and hitting arm prior to shuttlecock contact—rather than purely reacting to ball flight.

However, translating vision research into university badminton clubs faces three major barriers:
1. **Prohibitive Hardware Cost**: Commercial mobile eye trackers (e.g., Tobii Pro Glasses, Pupil Labs Neon) cost thousands to tens of thousands of USD, making them inaccessible for student clubs.
2. **Scarcity of Natural On-Court Singles vs. Doubles Data**: Classical studies predominantly rely on screen-based occlusion paradigms. Naturalistic, head-mounted eye-tracking datasets comparing **both singles and doubles** rallies on a real court remain rare.
3. **Lack of Actionable Quantitative Feedback**: Because first-person video suffers from rapid head motion, static pixel heatmaps cannot meaningfully compare players or produce targeted coaching interventions.

## 2. Research Objectives

1. **Develop a Safe, Ultra-Low-Cost Wearable Eye Tracker**: Build an open-source near-infrared (850 nm) eye tracker evolving from a **V0 no-3D-print sports-goggle prototype** to a **V1 modular carrier PCB + 3D-printed mount**, strictly respecting IEC 62471 eye-safety and impact-protection standards.
2. **Collect Paired Singles and Doubles Gaze Data**: Capture synchronized on-court gaze behavior from club captains/experts and novice players across both controlled serve-return tasks and naturalistic singles/doubles rallies.
3. **Design a 4D Event-Locked Comparison Algorithm**: Map head-mounted gaze coordinates onto dynamic semantic Areas of Interest (AOIs) anchored at opponent racket–shuttle contact ($t = 0$), quantifying differences in spatial allocation, anticipation timing, and scanpath structure.
4. **Close the Training Feedback Loop**: Automatically translate quantified visual gaps into literature-grounded training prescriptions and evaluate learning transfer via an optional 2–4 week pre/post intervention.

## 3. Methodology and Experimental Design

### 3.1 Hardware and Multi-Camera Synchronization
- **Eye-Tracking Node (V0)**: An `ESP32-S3-CAM` paired with a wide-angle No-IR camera, 850 nm bandpass filter, and current-limited 850 nm IR LEDs (`120 Ω` hardware series resistors + `35%` firmware PWM hard ceiling; standalone 3.7 V protected LiPo power only), mounted strictly **exterior** to protective transparent sports goggles.
- **Dual-Mode Capture & Sync**: Wi-Fi MJPEG preview streamlines calibration and focus adjustment, while local microSD recording prevents packet drops during live play. An exterior visible-light **sync LED pulse** aligns the eye camera, first-person POV camera, and a tripod-mounted 3rd-person smartphone that provides exact opponent-contact ($t = 0$) timestamps. Packets conform to the `BadBus v1` protocol for future multi-sensor integration.

### 3.2 Participants and 2 × 2 Mixed Design
- **Cohort**: **2–4 club captains/advanced players** ($\ge 3$ years experience) vs. **4–8 novices** ($\le 1$ year experience), counterbalancing singles and doubles order to mitigate fatigue.
- **Phase 1 (Controlled Validation)**: 9-point court calibration (Ridge Poly2 / Thin-Plate Spline) with 4 independent validation targets (target error $\le 2.0^\circ\text{–}2.5^\circ$), dynamic footwork slip check, and 20 controlled serve-return trials.
- **Phase 2 (Natural Match Play)**: At least **30–50 valid opponent-hit rallies** per player per discipline (trials with $< 70\%$ pupil-detection rate excluded), with 1-second center-net drift checks between games.

### 3.3 Four-Dimensional Metrics and Statistical Analysis
- **Dynamic Semantic AOIs ($2^\circ$ Error Margin)**: `opp_racket_wrist`, `opp_arm`, `opp_trunk`, `opp_head_legs`, `shuttle`, `net_space`, plus doubles-exclusive `partner`, `opp_partner`, and `seam_space`.
- **Core Metrics**:
  1. *Spatial Allocation (Where)*: Pre-contact ($[-500, 0]\text{ ms}$) and post-contact ($[0, +300]\text{ ms}$) dwell ratios, first fixation location, and **Jensen-Shannon / KL divergence** vs. captain benchmark.
  2. *Quiet Eye (QE)*: Final sustained task-relevant fixation ($\ge 100\text{ ms}$, dispersion $\le 3^\circ$) onset relative to $t = 0$ and duration.
  3. *Search Structure & Entropy*: Normalized **Stationary Gaze Entropy (SGE)**, first-order **Markov transition matrices**, and **Gaze Transition Entropy (GTE)**.
  4. *Scanpath & Cross-Discipline Transfer*: Needleman-Wunsch **ScanMatch** similarity and singles-to-doubles attentional reallocation index ($\Delta_{\text{dbl}}$).
- **Small-Sample Non-Parametric Statistics**: Two-sided **Mann-Whitney U** with **Cliff's $\delta$** effect size (between-group), **Wilcoxon signed-rank** (within-subject singles vs. doubles and pre vs. post), and **Benjamini-Hochberg FDR** correction.

## 4. Expected Outcomes, Training Impact, and Budget

- **Expected Outcomes**: A reproducible, open-source low-cost eye-tracking platform (including a zero-hardware simulator and 300 DPI publication-ready plots), empirical singles vs. doubles gaze data quantifying expert–novice differences, and individual diagnostic reports.
- **Training Impact**: Automated prescriptions combine **cue-based action observation** with **unpredictable on-court feeding drills**, optionally validated through a **2–4 week pre/post study** (2 × 15 min/week) tracking improvements in anticipatory cue ratio, QE duration, and doubles awareness.
- **Budget Summary**:
  - **V0 Prototype (No 3D Printer Required)**: ~**2,500–6,000 JPY (¥120–300)** per unit (reusing existing smartphones and laptop).
  - **V1 Field Upgrade (Optional)**: ~**6,000–16,000 JPY (¥300–800)** per unit (single-sided SMT carrier PCB, OpenSCAD modular mount, lightweight thumb POV camera).
