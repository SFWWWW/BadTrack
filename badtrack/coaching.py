"""Actionable coaching diagnosis, literature-grounded training prescriptions, and pre/post tracking."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any, Mapping

from badtrack.metrics import SessionMetrics


@dataclass(slots=True)
class TrainingDrill:
    code: str
    title: str
    priority: str  # "HIGH", "MEDIUM", "LOW"
    evidence_basis: str
    gap_summary: str
    protocol: str
    target_metric: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(slots=True)
class PlayerDiagnosis:
    player_id: str
    singles_similarity_score: float
    doubles_similarity_score: float | None
    key_gaps: list[str]
    drills: list[TrainingDrill]
    markdown_report: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "player_id": self.player_id,
            "singles_similarity_score": self.singles_similarity_score,
            "doubles_similarity_score": self.doubles_similarity_score,
            "key_gaps": self.key_gaps,
            "drills": [d.to_dict() for d in self.drills],
        }


def build_player_diagnosis(
    singles_metrics: SessionMetrics,
    captain_singles_ref: Mapping[str, Any],
    doubles_metrics: SessionMetrics | None = None,
    captain_doubles_ref: Mapping[str, Any] | None = None,
) -> PlayerDiagnosis:
    """Compare a player against captain benchmarks and prescribe cue-based + unpredictable drills."""
    gaps: list[str] = []
    drills: list[TrainingDrill] = []

    cap_cue = float(captain_singles_ref.get("anticipatory_cue_ratio", 0.65))
    cap_racket = float(captain_singles_ref.get("racket_wrist_pre_ratio", 0.35))
    cap_qe = float(captain_singles_ref.get("qe_duration_ms", 210.0))
    cap_gte = float(captain_singles_ref.get("gte", 0.35))

    cue_gap = cap_cue - singles_metrics.anticipatory_cue_ratio
    racket_gap = cap_racket - singles_metrics.racket_wrist_pre_ratio
    if cue_gap > 0.12 or racket_gap > 0.10:
        gaps.append(
            f"单打对手击球前预判线索注视偏低（运动学线索 {singles_metrics.anticipatory_cue_ratio*100:.1f}% vs 主将 {cap_cue*100:.1f}%；"
            f"拍面/手腕 {singles_metrics.racket_wrist_pre_ratio*100:.1f}% vs 主将 {cap_racket*100:.1f}%），存在过早追球或注视无关区域倾向。"
        )
        drills.append(
            TrainingDrill(
                code="CUE_AO_RACKET_READ",
                title="线索引导动作观察 + 不可预测拍面预判喂球",
                priority="HIGH",
                evidence_basis="Abernethy et al. (2008); Alder et al. (2014); IJPEFS (2022) 不可预测喂球迁移研究",
                gap_summary=f"击球前拍腕注视落后主将 {racket_gap*100:.1f} 个百分点",
                protocol=(
                    "1) 赛前 5 分钟观看主将单打第一视角回放，在对手触球前 t=-250ms 暂停，口头说出对手拍面朝向与来球深度；\n"
                    "2) 场上 10 分钟“看拍启动”随机喂球：陪练在网前/后场做相同引拍架势，随机放出放网、推后场或轻吊，强制视线先锁对手手腕/拍面再移动。"
                ),
                target_metric=f"将击球前运动学线索占比提升至 >= {max(0.55, cap_cue - 0.08)*100:.0f}%",
            )
        )

    qe_gap = cap_qe - singles_metrics.qe_duration_ms
    if qe_gap > 40.0 or singles_metrics.qe_duration_ms < 150.0:
        gaps.append(
            f"安静眼（Quiet Eye）持续时长明显不足（{singles_metrics.qe_duration_ms:.0f} ms vs 主将 {cap_qe:.0f} ms），动作启动前稳定信息编码窗口偏短。"
        )
        drills.append(
            TrainingDrill(
                code="QUIET_EYE_SERVE_RETURN",
                title="发接发“锁拍-稳眼-启动”安静眼专项训练",
                priority="HIGH" if qe_gap > 70.0 else "MEDIUM",
                evidence_basis="Vickers (2007); Klostermann et al. (2013); 羽毛球接发球 QE 专家研究",
                gap_summary=f"QE 时长比主将短 {qe_gap:.0f} ms",
                protocol=(
                    "每次接发球准备时默念三拍口令：①“看拍”（发球手举拍前锁定拍面与羽球交界）；"
                    "②“稳住”（保持稳定注视 >=200ms 不乱瞟头/脚）；③“启动”（见拍球接触立即分腿垫步启动）。每组 20 球，交替正反手与长短发球。"
                ),
                target_metric=f"将 Quiet Eye 平均时长提升至 >= {min(cap_qe - 20.0, 190.0):.0f} ms",
            )
        )

    if singles_metrics.gte - cap_gte > 0.12 or singles_metrics.sge > 0.72:
        gaps.append(
            f"视觉搜索路径偏凌乱（转移熵 GTE={singles_metrics.gte:.2f} vs 主将 {cap_gte:.2f}，静态熵 SGE={singles_metrics.sge:.2f}），无效扫视次数过多。"
        )
        drills.append(
            TrainingDrill(
                code="VISUAL_PIVOT_ECONOMY",
                title="视觉支点（Visual Pivot）经济性扫描训练",
                priority="MEDIUM",
                evidence_basis="Krejtz et al. (2014) 视线熵理论; 个体项目眼动元分析 (PMC13215826)",
                gap_summary=f"转移熵 GTE 高出主将 {singles_metrics.gte - cap_gte:.2f}",
                protocol=(
                    "半场多球拉吊对抗中，要求视线锚定在对手“肩-拍”中心支点，利用周边视觉感知对手脚步与边界，减少大幅度来回甩眼。"
                ),
                target_metric=f"将转移熵 GTE 降至 <= {cap_gte + 0.08:.2f}",
            )
        )

    dbl_score: float | None = None
    if doubles_metrics is not None and captain_doubles_ref is not None:
        dbl_score = doubles_metrics.visual_similarity_score
        cap_dbl = float(captain_doubles_ref.get("doubles_awareness_ratio", 0.25))
        dbl_gap = cap_dbl - doubles_metrics.doubles_awareness_ratio
        if dbl_gap > 0.08:
            gaps.append(
                f"双打全局协同视觉不足（搭档/第二对手/结合部空档占比 {doubles_metrics.doubles_awareness_ratio*100:.1f}% vs 主将 {cap_dbl*100:.1f}%），"
                f"从单打切入双打后仍停留在“单点盯球”模式。"
            )
            drills.append(
                TrainingDrill(
                    code="DOUBLES_FORMATION_CUE_AO",
                    title="双打线索引导阵型观察 + 3v2 抢网轮转视觉训练",
                    priority="HIGH",
                    evidence_basis="Frontiers in Psychology (2025) 双打文字/图形线索动作观察研究; Alder et al. (2014)",
                    gap_summary=f"双打协同 AOI 占比落后主将 {dbl_gap*100:.1f} 个百分点",
                    protocol=(
                        "1) 每次出球飞过球网的 300ms 窗口内，强制用余光/快速一瞥确认己方搭档与对方网前站位，立即口头报出“前后”或“左右”站位切换；\n"
                        "2) 2 对 3 压迫对抗 10 分钟，进攻方出球前需扫描对手两人结合部空档（seam_space）。"
                    ),
                    target_metric=f"双打协同 AOI 占比提升至 >= {max(0.18, cap_dbl - 0.05)*100:.0f}%",
                )
            )

    if not drills:
        drills.append(
            TrainingDrill(
                code="FATIGUE_RESILIENCE_MAINTENANCE",
                title="高负荷抗疲劳视觉稳定性维持训练",
                priority="LOW",
                evidence_basis="Loiseau-Taupin et al. (2021, 2024) 疲劳下羽毛球眼动稳定性研究",
                gap_summary="当前四维指标已接近主将基准",
                protocol="在多球折返高心率状态下维持拍面预判与 Quiet Eye 时长，防止体能下降后退化为被动追球。",
                target_metric="高心率后段保持 Visual Similarity >= 80",
            )
        )

    s_score = singles_metrics.visual_similarity_score or 0.0
    md_lines = [
        f"# BadTrack 球员视觉注意力诊断报告 — `{singles_metrics.player_id}`",
        "",
        "## 1. 综合视觉对齐评分（对照主将基准）",
        f"- **单打综合视觉相似度**：**{s_score:.1f} / 100**",
    ]
    if dbl_score is not None:
        md_lines.append(f"- **双打综合视觉相似度**：**{dbl_score:.1f} / 100**")
    md_lines.extend(
        [
            "",
            "## 2. 核心四维指标对比（单打）",
            "| 指标 | 球员实测 | 主将基准 | 差值 |",
            "| :--- | :---: | :---: | :---: |",
            f"| 击球前运动学预判占比 ($R_{{cue}}$) | {singles_metrics.anticipatory_cue_ratio*100:.1f}% | {cap_cue*100:.1f}% | {(singles_metrics.anticipatory_cue_ratio-cap_cue)*100:+.1f}% |",
            f"| 击球前拍面/手腕占比 | {singles_metrics.racket_wrist_pre_ratio*100:.1f}% | {cap_racket*100:.1f}% | {(singles_metrics.racket_wrist_pre_ratio-cap_racket)*100:+.1f}% |",
            f"| 安静眼时长 (Quiet Eye) | {singles_metrics.qe_duration_ms:.0f} ms | {cap_qe:.0f} ms | {singles_metrics.qe_duration_ms-cap_qe:+.0f} ms |",
            f"| 转移视线熵 (GTE, 越低越有规律) | {singles_metrics.gte:.3f} | {cap_gte:.3f} | {singles_metrics.gte-cap_gte:+.3f} |",
            f"| ScanMatch 扫视路径相似度 | {(singles_metrics.scanmatch_to_captain or 0.0):.3f} | 1.000 | — |",
            "",
            "## 3. 诊断出的主要视觉差距",
        ]
    )
    for g in gaps or ["整体用眼模式已接近部活主将基准，建议侧重高强度对抗下的抗疲劳保持。"]:
        md_lines.append(f"- {g}")

    md_lines.extend(["", "## 4. 个性化视觉训练处方（2–4 周建议周期）"])
    for idx, d in enumerate(drills, 1):
        md_lines.extend(
            [
                f"### {idx}. [{d.priority}] {d.title}",
                f"- **依据**：{d.evidence_basis}",
                f"- **针对差距**：{d.gap_summary}",
                f"- **执行方案**：\n{d.protocol}",
                f"- **后测验收目标**：{d.target_metric}",
                "",
            ]
        )

    return PlayerDiagnosis(
        player_id=singles_metrics.player_id,
        singles_similarity_score=s_score,
        doubles_similarity_score=dbl_score,
        key_gaps=gaps,
        drills=drills,
        markdown_report="\n".join(md_lines),
    )


def compare_pre_post_progress(
    pre_metrics: SessionMetrics,
    post_metrics: SessionMetrics,
) -> dict[str, Any]:
    """Track training intervention progress between Pre-test and Post-test sessions."""
    return {
        "player_id": post_metrics.player_id,
        "discipline": post_metrics.discipline,
        "delta_anticipatory_cue_ratio": post_metrics.anticipatory_cue_ratio - pre_metrics.anticipatory_cue_ratio,
        "delta_racket_wrist_pre_ratio": post_metrics.racket_wrist_pre_ratio - pre_metrics.racket_wrist_pre_ratio,
        "delta_qe_duration_ms": post_metrics.qe_duration_ms - pre_metrics.qe_duration_ms,
        "delta_gte": post_metrics.gte - pre_metrics.gte,
        "delta_doubles_awareness_ratio": post_metrics.doubles_awareness_ratio - pre_metrics.doubles_awareness_ratio,
        "delta_visual_similarity_score": (post_metrics.visual_similarity_score or 0.0)
        - (pre_metrics.visual_similarity_score or 0.0),
    }
