#!/usr/bin/env python3
"""Generate practical, beginner-friendly Chinese assembly, wiring, and court-setup diagrams for BadTrack V0.

Outputs in docs/assets/ (strict XML-validated SVG + crisp 2x PNG rendered via headless Chrome):
  1. badtrack_v0_goggle_placement.{svg,png}   -- Front/side/top mounting positions & exterior safety zone
  2. badtrack_v0_wiring_and_safety.{svg,png}  -- XIAO ESP32S3 pin-level wiring + multimeter safety check
  3. badtrack_v0_court_setup_and_steps.{svg,png} -- Court camera placement, 9-pt calibration, 30-min SOP
"""

from __future__ import annotations

import html
import subprocess
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ASSETS_DIR = ROOT / "docs" / "assets"
FONT_FAMILY = '"Noto Sans CJK SC", "WenQuanYi Zen Hei", "Microsoft YaHei", sans-serif'
MONO_FONT = '"DejaVu Sans Mono", "Noto Sans Mono CJK SC", monospace'


def esc(text: str) -> str:
    return html.escape(text, quote=False)


def svg_header(w: int, h: int, extra_defs: str = "") -> list[str]:
    return [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}">',
        "<defs>",
        '  <pattern id="danger-hatch" width="12" height="12" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">',
        '    <rect width="12" height="12" fill="#FEE2E2" fill-opacity="0.55"/>',
        '    <line x1="0" y1="0" x2="0" y2="12" stroke="#EF4444" stroke-width="2.6" stroke-opacity="0.45"/>',
        "  </pattern>",
        '  <marker id="arrow-blue" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">',
        '    <path d="M 0 1 L 10 5 L 0 9 z" fill="#2563EB"/>',
        "  </marker>",
        '  <marker id="arrow-green" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">',
        '    <path d="M 0 1 L 10 5 L 0 9 z" fill="#16A34A"/>',
        "  </marker>",
        '  <marker id="arrow-slate" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">',
        '    <path d="M 0 1 L 10 5 L 0 9 z" fill="#334155"/>',
        "  </marker>",
        '  <marker id="arrow-red" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">',
        '    <path d="M 0 1 L 10 5 L 0 9 z" fill="#DC2626"/>',
        "  </marker>",
        extra_defs,
        "</defs>",
        f'<rect width="{w}" height="{h}" fill="#FFFFFF"/>',
    ]


def add_top_banner(el: list[str], w: int, title: str, subtitle: str, badge: str) -> None:
    el.append(f'<rect x="0" y="0" width="{w}" height="86" fill="#F8FAFC"/>')
    el.append(f'<rect x="0" y="0" width="10" height="86" fill="#1D4ED8"/>')
    el.append(f'<line x1="0" y1="86" x2="{w}" y2="86" stroke="#CBD5E1" stroke-width="1.5"/>')
    el.append(
        f'<text x="32" y="40" fill="#0F172A" font-family=\'{FONT_FAMILY}\' font-size="25" font-weight="700">{esc(title)}</text>'
    )
    el.append(
        f'<text x="32" y="68" fill="#475569" font-family=\'{FONT_FAMILY}\' font-size="14">{esc(subtitle)}</text>'
    )
    bw = max(210, len(badge) * 16 + 32)
    bx = w - bw - 28
    el.append(
        f'<rect x="{bx}" y="24" width="{bw}" height="38" rx="19" fill="#DBEAFE" stroke="#3B82F6" stroke-width="1.5"/>'
        f'<text x="{bx + bw / 2}" y="48" text-anchor="middle" fill="#1E40AF" font-family=\'{FONT_FAMILY}\' font-size="13.5" font-weight="700">{esc(badge)}</text>'
    )


def badge_num(el: list[str], cx: float, cy: float, text: str, bg: str = "#1D4ED8", r: float = 13.5) -> None:
    el.append(f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="{bg}" stroke="#FFFFFF" stroke-width="2"/>')
    el.append(
        f'<text x="{cx}" y="{cy + 5}" text-anchor="middle" fill="#FFFFFF" font-family=\'{FONT_FAMILY}\' font-size="13.5" font-weight="700">{esc(text)}</text>'
    )


def panel_box(el: list[str], x: float, y: float, w: float, h: float, title: str, accent: str = "#1D4ED8") -> None:
    el.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="12" fill="#FFFFFF" stroke="#CBD5E1" stroke-width="1.6"/>')
    el.append(f'<path d="M {x} {y + 12} Q {x} {y} {x + 12} {y} L {x + w - 12} {y} Q {x + w} {y} {x + w} {y + 12} L {x + w} {y + 38} L {x} {y + 38} Z" fill="#F1F5F9"/>')
    el.append(f'<rect x="{x}" y="{y + 36}" width="{w}" height="2" fill="{accent}" fill-opacity="0.35"/>')
    el.append(f'<text x="{x + 16}" y="{y + 25}" fill="#0F172A" font-family=\'{FONT_FAMILY}\' font-size="15.5" font-weight="700">{esc(title)}</text>')


def write_and_validate_svg(svg_lines: list[str], out_svg: Path) -> None:
    svg_text = "\n".join(svg_lines)
    ET.fromstring(svg_text)
    out_svg.write_text(svg_text, encoding="utf-8")


def render_svg_to_png(svg_path: Path, png_path: Path, width: int, height: int) -> None:
    html_content = f"""<!DOCTYPE html>
<html>
<head>
<meta charset="utf-8"/>
<style>
  html, body {{ margin: 0; padding: 0; width: {width}px; height: {height}px; overflow: hidden; background: #ffffff; }}
  img {{ display: block; width: {width}px; height: {height}px; }}
</style>
</head>
<body>
  <img src="file://{svg_path.resolve()}" width="{width}" height="{height}"/>
</body>
</html>
"""
    with tempfile.NamedTemporaryFile("w", suffix=".html", delete=False, encoding="utf-8") as tf:
        tf.write(html_content)
        tmp_html = Path(tf.name)
    try:
        cmd = [
            "/usr/bin/google-chrome",
            "--headless=new",
            "--disable-gpu",
            "--no-sandbox",
            "--hide-scrollbars",
            f"--window-size={width},{height}",
            "--force-device-scale-factor=2",
            f"--screenshot={png_path.resolve()}",
            f"file://{tmp_html.resolve()}",
        ]
        res = subprocess.run(cmd, capture_output=True, text=True, check=True)
        if not png_path.exists() or png_path.stat().st_size < 10_000:
            raise RuntimeError(f"PNG render failed or too small for {png_path}: {res.stderr}")
    finally:
        tmp_html.unlink(missing_ok=True)


# ==============================================================================
# Diagram 1: BadTrack V0 Goggle Placement & Exterior Safety Guide
# ==============================================================================
def build_goggle_placement_diagram() -> tuple[Path, Path]:
    w, h = 1600, 1040
    el = svg_header(w, h)
    add_top_banner(
        el,
        w,
        "BadTrack V0 眼动仪零件安装位置总图（免 3D 打印护目镜改装指导）",
        "照着编号 ① → ⑦ 把每个零件固定在透明护目镜【外侧】· 严禁任何硬物伸入镜片内侧！",
        "V0 组装图 1 / 3",
    )

    # Panel A: Front View facing wearer
    panel_box(el, 28, 104, 940, 550, "A. 正面装配图（你面对佩戴者看过去，注意镜像左右！）")
    el.append(
        '<rect x="44" y="152" width="908" height="32" rx="6" fill="#FEF3C7" stroke="#F59E0B" stroke-width="1.2"/>'
        f'<text x="498" y="173" text-anchor="middle" fill="#92400E" font-family=\'{FONT_FAMILY}\' font-size="13" font-weight="700">'
        f"{esc('⚠ 左右提醒：本文“右眼”= 佩戴者自己的右眼（当你面对TA时，右眼在画面【左边】！）')}</text>"
    )

    # Elastic straps behind temples
    el.append('<rect x="128" y="346" width="110" height="30" rx="8" fill="#64748B" stroke="#334155" stroke-width="1.5"/>')
    el.append('<rect x="742" y="346" width="106" height="30" rx="8" fill="#64748B" stroke="#334155" stroke-width="1.5"/>')
    el.append(f'<text x="802" y="396" text-anchor="middle" fill="#475569" font-family=\'{FONT_FAMILY}\' font-size="12">左侧弹性头带</text>')

    # Goggle outer frame
    el.append(
        '<path d="M 232 308 Q 232 288 256 288 L 456 288 Q 490 288 524 288 L 724 288 Q 748 288 748 308 '
        'L 748 408 Q 748 446 706 446 L 542 446 Q 518 446 508 416 Q 490 364 472 416 Q 462 446 438 446 '
        'L 274 446 Q 232 446 232 408 Z" fill="#E0F2FE" fill-opacity="0.55" stroke="#334155" stroke-width="5"/>'
    )
    # Inner lens rims
    el.append('<rect x="252" y="308" width="194" height="118" rx="34" fill="#F0F9FF" fill-opacity="0.65" stroke="#0284C7" stroke-width="2.2"/>')
    el.append('<rect x="534" y="308" width="194" height="118" rx="34" fill="#F0F9FF" fill-opacity="0.65" stroke="#0284C7" stroke-width="2.2"/>')
    # Wearer's eyes (faint behind glass)
    for ecx, lbl in [(352, "佩戴者右眼"), (628, "佩戴者左眼")]:
        el.append(f'<ellipse cx="{ecx}" cy="364" rx="44" ry="22" fill="#FFFFFF" stroke="#94A3B8" stroke-width="1.6"/>')
        el.append(f'<circle cx="{ecx}" cy="364" r="14" fill="#64748B"/>')
        el.append(f'<circle cx="{ecx}" cy="364" r="7" fill="#0F172A"/>')
        el.append(f'<text x="{ecx}" y="328" text-anchor="middle" fill="#64748B" font-family=\'{FONT_FAMILY}\' font-size="11.5">{esc(lbl)}</text>')
    # Nose pad indication
    el.append('<path d="M 462 396 Q 490 344 518 396" fill="none" stroke="#94A3B8" stroke-width="4" stroke-dasharray="4 3"/>')
    el.append(f'<text x="490" y="456" text-anchor="middle" fill="#64748B" font-family=\'{FONT_FAMILY}\' font-size="11.5">鼻托</text>')

    # Part ① Bridge POV camera
    el.append('<rect x="458" y="218" width="64" height="58" rx="8" fill="#1E293B" stroke="#0F172A" stroke-width="2"/>')
    el.append('<circle cx="490" cy="247" r="16" fill="#0F172A" stroke="#94A3B8" stroke-width="2.5"/>')
    el.append('<circle cx="490" cy="247" r="7" fill="#38BDF8"/>')
    badge_num(el, 444, 218, "1", "#1D4ED8")
    el.append('<polyline points="522,238 592,238" fill="none" stroke="#1D4ED8" stroke-width="1.8"/>')
    el.append(f'<text x="600" y="232" fill="#0F172A" font-family=\'{FONT_FAMILY}\' font-size="13" font-weight="700">① 眉心 POV 第一视角相机</text>')
    el.append(f'<text x="600" y="250" fill="#475569" font-family=\'{FONT_FAMILY}\' font-size="11.5">V0: 第2块 ESP32-S3 或旧手机夹</text>')
    el.append(f'<text x="600" y="266" fill="#475569" font-family=\'{FONT_FAMILY}\' font-size="11.5">向下微倾约 10°（兼顾网前和对手）</text>')

    # Part ② Green sync LED
    el.append('<circle cx="490" cy="296" r="10" fill="#22C55E" stroke="#15803D" stroke-width="2"/>')
    el.append('<circle cx="490" cy="296" r="16" fill="#22C55E" fill-opacity="0.22"/>')
    badge_num(el, 520, 296, "2", "#16A34A", 11.5)
    el.append('<polyline points="532,296 752,296" fill="none" stroke="#16A34A" stroke-width="1.6"/>')
    el.append(f'<text x="760" y="292" fill="#15803D" font-family=\'{FONT_FAMILY}\' font-size="12.5" font-weight="700">② 同步绿灯 (5mm LED)</text>')
    el.append(f'<text x="760" y="310" fill="#475569" font-family=\'{FONT_FAMILY}\' font-size="11">贴 POV 正下方外侧（接 GPIO5）</text>')

    # Part ⑤ Right temple ESP32-S3-CAM board
    el.append('<rect x="122" y="320" width="96" height="68" rx="7" fill="#0F766E" stroke="#115E59" stroke-width="2.2"/>')
    el.append('<rect x="130" y="330" width="38" height="24" rx="3" fill="#CBD5E1" stroke="#475569" stroke-width="1.2"/>')
    el.append(f'<text x="149" y="346" text-anchor="middle" fill="#0F172A" font-family=\'{MONO_FONT}\' font-size="9.5" font-weight="700">SD</text>')
    el.append(f'<text x="170" y="374" text-anchor="middle" fill="#FFFFFF" font-family=\'{MONO_FONT}\' font-size="10.5" font-weight="700">ESP32-S3</text>')
    badge_num(el, 118, 314, "5", "#0F766E")
    el.append('<polyline points="122,295 122,232 146,232" fill="none" stroke="#0F766E" stroke-width="1.8"/>')
    el.append(f'<text x="152" y="226" fill="#0F766E" font-family=\'{FONT_FAMILY}\' font-size="13" font-weight="700">⑤ 主板（右镜腿外侧）</text>')
    el.append(f'<text x="152" y="244" fill="#475569" font-family=\'{FONT_FAMILY}\' font-size="11.5">SD 卡槽朝后方便拔插</text>')
    el.append(f'<text x="152" y="260" fill="#475569" font-family=\'{FONT_FAMILY}\' font-size="11.5">用魔术贴/扎带绑紧防晃</text>')

    # Part ⑥ Tactile button GPIO6
    el.append('<circle cx="206" cy="336" r="8" fill="#F97316" stroke="#C2410C" stroke-width="2"/>')
    badge_num(el, 224, 304, "6", "#EA580C", 11.5)
    el.append('<line x1="212" y1="329" x2="220" y2="314" stroke="#EA580C" stroke-width="1.6"/>')
    el.append(f'<text x="48" y="422" fill="#C2410C" font-family=\'{FONT_FAMILY}\' font-size="12" font-weight="700">⑥ 按键 (GPIO6)</text>')
    el.append(f'<text x="48" y="439" fill="#475569" font-family=\'{FONT_FAMILY}\' font-size="11">短按闪灯 / 长按1.5s录卡</text>')
    el.append('<polyline points="130,418 164,418 198,342" fill="none" stroke="#EA580C" stroke-width="1.3" stroke-dasharray="3 2"/>')

    # Purple FPC ribbon cable (75mm) along lower exterior rim
    el.append('<path d="M 178 388 Q 178 462 248 466 L 316 466" fill="none" stroke="#7C3AED" stroke-width="5.5" stroke-linecap="round"/>')
    el.append('<path d="M 178 388 Q 178 462 248 466 L 316 466" fill="none" stroke="#EDE9FE" stroke-width="1.5" stroke-dasharray="6 4"/>')
    el.append(f'<text x="150" y="486" text-anchor="middle" fill="#6D28D9" font-family=\'{FONT_FAMILY}\' font-size="11.5" font-weight="700">75mm 镜头软排线</text>')
    el.append(f'<text x="150" y="502" text-anchor="middle" fill="#6D28D9" font-family=\'{FONT_FAMILY}\' font-size="10.5">沿外侧下缘平贴，留弧度勿死折!</text>')

    # Part ③ 1.5mm aluminum wire arm wrapped in black heat-shrink
    el.append('<rect x="256" y="432" width="12" height="22" rx="2" fill="#0F172A"/>')  # zip tie 1
    el.append('<rect x="282" y="434" width="12" height="20" rx="2" fill="#0F172A"/>')  # zip tie 2
    el.append('<path d="M 262 448 L 262 478 Q 262 490 278 490 L 352 490 L 352 476" fill="none" stroke="#1E293B" stroke-width="8" stroke-linecap="round" stroke-linejoin="round"/>')
    el.append('<path d="M 262 448 L 262 478 Q 262 490 278 490 L 352 490 L 352 476" fill="none" stroke="#94A3B8" stroke-width="1.5" stroke-dasharray="5 5"/>')
    badge_num(el, 250, 520, "3", "#334155")
    el.append('<line x1="258" y1="508" x2="275" y2="492" stroke="#334155" stroke-width="1.6"/>')
    el.append(f'<text x="48" y="562" fill="#0F172A" font-family=\'{FONT_FAMILY}\' font-size="12.5" font-weight="700">③ 1.5mm 软铝丝支臂（7cm）</text>')
    el.append(f'<text x="48" y="580" fill="#475569" font-family=\'{FONT_FAMILY}\' font-size="11.5">套黑色热缩管防反光，用2根小扎带</text>')
    el.append(f'<text x="48" y="596" fill="#475569" font-family=\'{FONT_FAMILY}\' font-size="11.5">绑在右眼框【下边缘外侧】，弯成L形</text>')
    el.append('<polyline points="240,545 248,534" fill="none" stroke="#334155" stroke-width="1.4"/>')

    # Part ④ Eye camera head at tip of arm
    el.append('<rect x="316" y="446" width="72" height="36" rx="6" fill="#1E293B" stroke="#0F172A" stroke-width="2"/>')
    el.append('<circle cx="352" cy="464" r="11" fill="#7F1D1D" stroke="#FCA5A5" stroke-width="1.8"/>')
    el.append('<circle cx="330" cy="464" r="5" fill="#A855F7" stroke="#E9D5FF" stroke-width="1.2"/>')
    el.append('<circle cx="374" cy="464" r="5" fill="#A855F7" stroke="#E9D5FF" stroke-width="1.2"/>')
    badge_num(el, 405, 486, "4", "#9333EA")
    el.append('<polyline points="419,486 490,486 490,546 534,546" fill="none" stroke="#9333EA" stroke-width="1.8" stroke-dasharray="5 3" marker-end="url(#arrow-slate)"/>')
    el.append(f'<text x="462" y="528" fill="#7E22CE" font-family=\'{FONT_FAMILY}\' font-size="11.5" font-weight="700">放大详图</text>')

    # Inset Zoom Box for Part ④
    el.append('<rect x="542" y="472" width="406" height="164" rx="10" fill="#FAF5FF" stroke="#9333EA" stroke-width="1.8"/>')
    el.append(f'<text x="558" y="496" fill="#581C87" font-family=\'{FONT_FAMILY}\' font-size="13.5" font-weight="700">④ 镜头前端放大详图（正视镜头方向）</text>')
    # Zoomed camera block
    el.append('<rect x="598" y="528" width="160" height="64" rx="10" fill="#1E293B" stroke="#0F172A" stroke-width="2"/>')
    el.append('<circle cx="678" cy="560" r="22" fill="#450A0A" stroke="#F87171" stroke-width="3.5"/>')
    el.append('<circle cx="678" cy="560" r="13" fill="#0F172A" stroke="#94A3B8" stroke-width="1.2"/>')
    el.append('<circle cx="624" cy="560" r="9.5" fill="#9333EA" stroke="#E9D5FF" stroke-width="2"/>')
    el.append('<circle cx="732" cy="560" r="9.5" fill="#9333EA" stroke="#E9D5FF" stroke-width="2"/>')
    el.append(f'<text x="624" y="522" text-anchor="middle" fill="#7E22CE" font-family=\'{FONT_FAMILY}\' font-size="10.5" font-weight="700">IR #1</text>')
    el.append(f'<text x="732" y="522" text-anchor="middle" fill="#7E22CE" font-family=\'{FONT_FAMILY}\' font-size="10.5" font-weight="700">IR #2</text>')
    # Dimension arrows
    el.append('<line x1="624" y1="608" x2="678" y2="608" stroke="#6B21A8" stroke-width="1.5" marker-start="url(#arrow-slate)" marker-end="url(#arrow-slate)"/>')
    el.append('<line x1="678" y1="608" x2="732" y2="608" stroke="#6B21A8" stroke-width="1.5" marker-start="url(#arrow-slate)" marker-end="url(#arrow-slate)"/>')
    el.append(f'<text x="651" y="625" text-anchor="middle" fill="#6B21A8" font-family=\'{FONT_FAMILY}\' font-size="11" font-weight="700">8 mm</text>')
    el.append(f'<text x="705" y="625" text-anchor="middle" fill="#6B21A8" font-family=\'{FONT_FAMILY}\' font-size="11" font-weight="700">8 mm</text>')
    # Callouts inside zoom
    el.append(f'<text x="774" y="534" fill="#0F172A" font-family=\'{FONT_FAMILY}\' font-size="11.5" font-weight="700">中间：OV2640无IR镜头</text>')
    el.append(f'<text x="774" y="553" fill="#B91C1C" font-family=\'{FONT_FAMILY}\' font-size="11">红圈：850nm 窄带滤光片</text>')
    el.append(f'<text x="774" y="569" fill="#475569" font-family=\'{FONT_FAMILY}\' font-size="10.5">(黑胶带只沾边缘勿遮孔)</text>')
    el.append(f'<text x="774" y="591" fill="#7E22CE" font-family=\'{FONT_FAMILY}\' font-size="11" font-weight="700">两侧：3mm 850nm IR LED</text>')
    el.append(f'<text x="774" y="608" fill="#475569" font-family=\'{FONT_FAMILY}\' font-size="10.5">(略微向中间倾对准右眼)</text>')

    # Panel B: Side Safety Cross-Section
    panel_box(el, 988, 104, 584, 326, "B. 右眼侧面安全剖面图（严禁零件伸入镜片内侧！）", "#DC2626")
    # Face/head outline (left side of panel)
    el.append('<path d="M 1032 162 Q 1085 166 1096 205 Q 1106 238 1104 282 Q 1106 312 1088 338 Q 1068 366 1042 384" fill="#F8FAFC" stroke="#64748B" stroke-width="2.5"/>')
    el.append(f'<text x="1032" y="218" fill="#475569" font-family=\'{FONT_FAMILY}\' font-size="12">额头</text>')
    el.append(f'<text x="1028" y="346" fill="#475569" font-family=\'{FONT_FAMILY}\' font-size="12">脸颊</text>')
    # Eyeball
    el.append('<circle cx="1104" cy="260" r="30" fill="#FFFFFF" stroke="#475569" stroke-width="2.2"/>')
    el.append('<ellipse cx="1132" cy="260" rx="6" ry="13" fill="#0F172A"/>')
    el.append(f'<text x="1072" y="264" text-anchor="end" fill="#0F172A" font-family=\'{FONT_FAMILY}\' font-size="12" font-weight="700">眼球</text>')

    # RED DANGER ZONE between eye and lens
    el.append('<rect x="1142" y="182" width="68" height="156" rx="4" fill="url(#danger-hatch)" stroke="#DC2626" stroke-width="2" stroke-dasharray="6 4"/>')
    el.append('<rect x="1126" y="150" width="204" height="28" rx="6" fill="#FEE2E2" stroke="#DC2626" stroke-width="1.4"/>')
    el.append(f'<text x="1228" y="169" text-anchor="middle" fill="#B91C1C" font-family=\'{FONT_FAMILY}\' font-size="12" font-weight="700">❌ 内侧禁区：严禁伸入任何硬物</text>')

    # Transparent protective goggle lens
    el.append('<path d="M 1212 184 Q 1226 260 1212 338" fill="none" stroke="#0284C7" stroke-width="8" stroke-linecap="round"/>')
    el.append('<path d="M 1212 184 Q 1226 260 1212 338" fill="none" stroke="#BAE6FD" stroke-width="3"/>')
    el.append(f'<text x="1234" y="280" fill="#0369A1" font-family=\'{FONT_FAMILY}\' font-size="11.5" font-weight="700">透明护目</text>')
    el.append(f'<text x="1234" y="296" fill="#0369A1" font-family=\'{FONT_FAMILY}\' font-size="11.5" font-weight="700">镜片保护</text>')

    # Upper sightline green arrow (clear view for overhead smash/clear)
    el.append('<line x1="1140" y1="256" x2="1518" y2="210" stroke="#16A34A" stroke-width="2.5" stroke-dasharray="7 4" marker-end="url(#arrow-green)"/>')
    el.append(f'<text x="1340" y="198" fill="#15803D" font-family=\'{FONT_FAMILY}\' font-size="12" font-weight="700">✅ 仰头高远球/杀球视野完全无遮挡</text>')

    # Exterior L-shaped aluminum arm + angled eye camera pointing up-left at 30 deg
    el.append('<path d="M 1214 338 L 1214 358 L 1318 358 L 1318 342" fill="none" stroke="#1E293B" stroke-width="7.5" stroke-linecap="round" stroke-linejoin="round"/>')
    el.append('<g transform="translate(1318,334) rotate(-32)">')
    el.append('<rect x="-18" y="-12" width="36" height="24" rx="4" fill="#1E293B" stroke="#0F172A" stroke-width="1.5"/>')
    el.append('<circle cx="-18" cy="0" r="6" fill="#DC2626"/>')
    el.append('</g>')
    # Camera aim line through transparent lens to pupil
    el.append('<line x1="1300" y1="324" x2="1136" y2="262" stroke="#9333EA" stroke-width="2.2" stroke-dasharray="6 4" marker-end="url(#arrow-red)"/>')
    el.append(f'<text x="1350" y="328" fill="#7E22CE" font-family=\'{FONT_FAMILY}\' font-size="12" font-weight="700">④ 眼动镜头</text>')
    el.append(f'<text x="1350" y="346" fill="#475569" font-family=\'{FONT_FAMILY}\' font-size="11.5">仰角 25°–35° 对准瞳孔</text>')
    el.append(f'<text x="1350" y="362" fill="#475569" font-family=\'{FONT_FAMILY}\' font-size="11.5">只允许固定在镜片【外侧】</text>')

    # Distance dimension: 25-35 mm
    el.append('<line x1="1132" y1="398" x2="1318" y2="398" stroke="#1D4ED8" stroke-width="1.8" marker-start="url(#arrow-blue)" marker-end="url(#arrow-blue)"/>')
    el.append('<rect x="1175" y="387" width="102" height="22" fill="#FFFFFF"/>')
    el.append(f'<text x="1226" y="402" text-anchor="middle" fill="#1E40AF" font-family=\'{FONT_FAMILY}\' font-size="12" font-weight="700">25–35 mm</text>')
    el.append('<line x1="1142" y1="346" x2="1210" y2="346" stroke="#DC2626" stroke-width="1.3" marker-start="url(#arrow-red)" marker-end="url(#arrow-red)"/>')
    el.append(f'<text x="1176" y="362" text-anchor="middle" fill="#B91C1C" font-family=\'{FONT_FAMILY}\' font-size="10.5" font-weight="700">~18 mm</text>')

    # Panel C: Top-Down Counterweight View
    panel_box(el, 988, 444, 584, 210, "C. 俯视图：后脑电池配重（打球不下滑的秘诀！）", "#D97706")
    # Elastic headband loop
    el.append('<ellipse cx="1228" cy="560" rx="84" ry="58" fill="none" stroke="#64748B" stroke-width="9"/>')
    # Head circle
    el.append('<ellipse cx="1228" cy="560" rx="64" ry="48" fill="#F1F5F9" stroke="#94A3B8" stroke-width="2"/>')
    el.append(f'<text x="1228" y="564" text-anchor="middle" fill="#475569" font-family=\'{FONT_FAMILY}\' font-size="12.5" font-weight="700">头顶俯视</text>')
    # Front goggle bar (at bottom = facing forward)
    el.append('<rect x="1166" y="608" width="124" height="14" rx="5" fill="#BAE6FD" stroke="#0284C7" stroke-width="2"/>')
    el.append('<rect x="1216" y="618" width="24" height="14" rx="3" fill="#1E293B"/>')
    el.append(f'<text x="1228" y="646" text-anchor="middle" fill="#0369A1" font-family=\'{FONT_FAMILY}\' font-size="11.5" font-weight="700">前方（脸朝下 · ① POV 相机）</text>')
    # Right temple board ⑤
    el.append('<rect x="1128" y="556" width="20" height="44" rx="4" fill="#0F766E" stroke="#115E59" stroke-width="1.8"/>')
    badge_num(el, 1112, 578, "5", "#0F766E", 11)
    # Red/black power cable along right strap
    el.append('<path d="M 1138 556 Q 1144 504 1184 502" fill="none" stroke="#DC2626" stroke-width="2.4"/>')
    el.append('<path d="M 1142 556 Q 1148 509 1184 507" fill="none" stroke="#0F172A" stroke-width="2"/>')
    # Battery ⑦ at back of head
    el.append('<rect x="1184" y="490" width="88" height="28" rx="6" fill="#FEF3C7" stroke="#D97706" stroke-width="2.2"/>')
    el.append(f'<text x="1228" y="509" text-anchor="middle" fill="#92400E" font-family=\'{FONT_FAMILY}\' font-size="11" font-weight="700">3.7V 锂电池</text>')
    badge_num(el, 1168, 504, "7", "#D97706", 11.5)
    # Explanation callouts on right
    el.append(f'<text x="1340" y="514" fill="#92400E" font-family=\'{FONT_FAMILY}\' font-size="13" font-weight="700">⑦ 后脑锂电池 + 拨动总开关</text>')
    el.append(f'<text x="1340" y="535" fill="#475569" font-family=\'{FONT_FAMILY}\' font-size="11.5">• 用魔术贴固定在头带正后方</text>')
    el.append(f'<text x="1340" y="555" fill="#475569" font-family=\'{FONT_FAMILY}\' font-size="11.5">• 抵消前方镜头重量，前后平衡</text>')
    el.append(f'<text x="1340" y="575" fill="#475569" font-family=\'{FONT_FAMILY}\' font-size="11.5">• 红黑线沿头带贴平拉到右镜腿</text>')
    el.append(f'<text x="1340" y="598" fill="#15803D" font-family=\'{FONT_FAMILY}\' font-size="11.5" font-weight="700">✅ 急停起跳杀球不再往下掉！</text>')

    # Panel D: Bottom Legend Table
    panel_box(el, 28, 672, 1544, 340, "D. 零件编号对照与固定耗材清单（拿到零件后按 ① → ⑦ 逐项打勾安装）", "#334155")
    col_x = [48, 120, 410, 910]
    col_w = [72, 290, 500, 642]
    headers = ["编号", "实物零件名称", "精确安装位置", "固定方式与避坑提示"]
    el.append('<rect x="48" y="724" width="1504" height="32" fill="#E2E8F0"/>')
    for cx, cw, htxt in zip(col_x, col_w, headers):
        el.append(f'<text x="{cx + 12}" y="745" fill="#0F172A" font-family=\'{FONT_FAMILY}\' font-size="13" font-weight="700">{esc(htxt)}</text>')

    rows = [
        ("1", "POV 第一视角相机（第2块S3或旧手机）", "护目镜眉心正中外侧（鼻梁上方）", "魔术贴 / 小扎带固定；镜头略向下倾约 10°，确保网前与对手同时入镜"),
        ("2", "5mm 高亮绿色同步 LED（串 220Ω 电阻）", "紧贴 ① 号 POV 相机正下方外侧", "热熔胶点固；让场边第三视角能看清闪光，并让微弱散光进入 POV 角落"),
        ("3", "1.5mm 软铝定型丝（约 7 cm）", "佩戴者右眼框下边缘外侧 → 弯 L 形外探", "先套黑色热缩管防反光刮脸；用 2 根小扎带 + 泡棉胶绑死，严禁穿过镜片内侧"),
        ("4", "OV2640 无IR镜头 + 850nm滤片 + 2颗IR灯", "③ 号铝丝 L 形末端（距眼球 25–35 mm）", "黑胶带仅贴滤片边缘勿挡圆孔；2颗红外灯分居左右 ±8mm，仰角 25°–35° 对准瞳孔"),
        ("5", "ESP32-S3-CAM 主板（如 XIAO Sense）", "佩戴者右侧镜腿外侧中段", "SD 卡槽朝后方便拔插；75mm 排线沿镜框外下缘平贴走线，留弯弧禁止死折"),
        ("6", "6×6 轻触操作按键（接 GPIO6 / D5）", "右侧镜腿外侧前端易摸到位置", "泡棉胶/热熔胶固定；短按 1 下 = 闪同步绿灯，长按 1.5 秒 = 开/停录卡"),
        ("7", "3.7V 500mAh 带保护板锂电池 + 小开关", "弹性防滑头带正后方（后脑配重）", "魔术贴固定；⚠️ 上脸佩戴前务必拔掉一切 USB 线，只能用电池单独供电！"),
    ]
    ry = 756
    for i, (num, part, pos, tip) in enumerate(rows):
        bg = "#F8FAFC" if i % 2 == 1 else "#FFFFFF"
        el.append(f'<rect x="48" y="{ry}" width="1504" height="34" fill="{bg}" stroke="#E2E8F0" stroke-width="0.8"/>')
        badge_num(el, col_x[0] + 30, ry + 17, num, "#1D4ED8" if i < 4 else ("#0F766E" if i == 4 else ("#EA580C" if i == 5 else "#D97706")), 11)
        el.append(f'<text x="{col_x[1] + 12}" y="{ry + 22}" fill="#0F172A" font-family=\'{FONT_FAMILY}\' font-size="12.5" font-weight="700">{esc(part)}</text>')
        el.append(f'<text x="{col_x[2] + 12}" y="{ry + 22}" fill="#334155" font-family=\'{FONT_FAMILY}\' font-size="12.5">{esc(pos)}</text>')
        el.append(f'<text x="{col_x[3] + 12}" y="{ry + 22}" fill="#475569" font-family=\'{FONT_FAMILY}\' font-size="12">{esc(tip)}</text>')
        ry += 34

    el.append("</svg>")
    out_svg = ASSETS_DIR / "badtrack_v0_goggle_placement.svg"
    out_png = ASSETS_DIR / "badtrack_v0_goggle_placement.png"
    write_and_validate_svg(el, out_svg)
    render_svg_to_png(out_svg, out_png, w, h)
    return out_svg, out_png


# ==============================================================================
# Diagram 2: BadTrack V0 Wiring & Multimeter Safety Check
# ==============================================================================
def _draw_resistor(el: list[str], x: float, y: float, label: str, vertical: bool = False, color: str = "#FDE68A") -> None:
    if not vertical:
        el.append(f'<rect x="{x}" y="{y - 8}" width="44" height="16" rx="4" fill="{color}" stroke="#B45309" stroke-width="1.6"/>')
        el.append(f'<line x1="{x + 10}" y1="{y - 8}" x2="{x + 10}" y2="{y + 8}" stroke="#92400E" stroke-width="2"/>')
        el.append(f'<line x1="{x + 34}" y1="{y - 8}" x2="{x + 34}" y2="{y + 8}" stroke="#92400E" stroke-width="2"/>')
        if label:
            el.append(f'<text x="{x + 22}" y="{y - 12}" text-anchor="middle" fill="#92400E" font-family=\'{FONT_FAMILY}\' font-size="10.5" font-weight="700">{esc(label)}</text>')
    else:
        el.append(f'<rect x="{x - 8}" y="{y}" width="16" height="40" rx="4" fill="{color}" stroke="#B45309" stroke-width="1.6"/>')
        el.append(f'<line x1="{x - 8}" y1="{y + 9}" x2="{x + 8}" y2="{y + 9}" stroke="#92400E" stroke-width="2"/>')
        el.append(f'<line x1="{x - 8}" y1="{y + 31}" x2="{x + 8}" y2="{y + 31}" stroke="#92400E" stroke-width="2"/>')
        if label:
            el.append(f'<text x="{x + 14}" y="{y + 24}" fill="#92400E" font-family=\'{FONT_FAMILY}\' font-size="10.5" font-weight="700">{esc(label)}</text>')


def build_wiring_and_safety_diagram() -> tuple[Path, Path]:
    w, h = 1600, 1040
    el = svg_header(w, h)
    add_top_banner(
        el,
        w,
        "BadTrack V0 零基础实物级接线图（XIAO ESP32S3）与万用表安全体检",
        "每个引脚与固件 BadTrack_ESP32S3.ino 严格对应 · ⚠ D8/D9/D10 (GPIO7/8/9) 被自带 SD 卡槽占用，切勿接线！",
        "V0 接线图 2 / 3",
    )

    # ---------------- LEFT COLUMN: 4 Component Polarity Cards ----------------
    panel_box(el, 28, 104, 318, 908, "一、先认清 4 个零件的正反面", "#0F766E")

    # Card 1: LED
    el.append('<rect x="44" y="156" width="286" height="190" rx="8" fill="#F8FAFC" stroke="#CBD5E1" stroke-width="1.2"/>')
    el.append(f'<text x="58" y="180" fill="#0F172A" font-family=\'{FONT_FAMILY}\' font-size="13.5" font-weight="700">1. LED 灯珠（绿灯 / 850nm红外灯）</text>')
    # Dome shape
    el.append('<path d="M 100 248 A 22 22 0 0 1 144 248 L 144 270 L 100 270 Z" fill="#DCFCE7" stroke="#16A34A" stroke-width="2"/>')
    # Internal metal electrodes (small = +, big cup = -)
    el.append('<polygon points="110,270 110,248 118,248 118,258 114,258 114,270" fill="#64748B"/>')
    el.append('<polygon points="134,270 134,244 120,244 124,254 128,254 128,270" fill="#334155"/>')
    # Legs: long left (+), short right (-)
    el.append('<line x1="112" y1="270" x2="112" y2="322" stroke="#DC2626" stroke-width="3.2"/>')
    el.append('<line x1="132" y1="270" x2="132" y2="302" stroke="#0F172A" stroke-width="3.2"/>')
    el.append(f'<text x="98" y="338" text-anchor="middle" fill="#DC2626" font-family=\'{FONT_FAMILY}\' font-size="11.2" font-weight="700">长脚 (+)</text>')
    el.append(f'<text x="148" y="320" text-anchor="middle" fill="#0F172A" font-family=\'{FONT_FAMILY}\' font-size="11.2" font-weight="700">短脚 (-)</text>')
    el.append(f'<text x="176" y="218" fill="#334155" font-family=\'{FONT_FAMILY}\' font-size="11.5">• 长脚 = 正极 (+)</text>')
    el.append(f'<text x="176" y="238" fill="#334155" font-family=\'{FONT_FAMILY}\' font-size="11.5">• 短脚 = 负极 (-)</text>')
    el.append(f'<text x="176" y="258" fill="#475569" font-family=\'{FONT_FAMILY}\' font-size="11">剪齐脚看灯帽内：</text>')
    el.append(f'<text x="176" y="276" fill="#475569" font-family=\'{FONT_FAMILY}\' font-size="11">小片=(+) / 大杯=(-)</text>')
    el.append(f'<text x="176" y="298" fill="#15803D" font-family=\'{FONT_FAMILY}\' font-size="11" font-weight="700">接反不会烧，只是不亮</text>')

    # Card 2: Resistors
    el.append('<rect x="44" y="362" width="286" height="178" rx="8" fill="#F8FAFC" stroke="#CBD5E1" stroke-width="1.2"/>')
    el.append(f'<text x="58" y="386" fill="#0F172A" font-family=\'{FONT_FAMILY}\' font-size="13.5" font-weight="700">2. 金属膜电阻（完全不分正反！）</text>')
    el.append('<line x1="88" y1="418" x2="146" y2="418" stroke="#64748B" stroke-width="3"/>')
    el.append('<line x1="190" y1="418" x2="248" y2="418" stroke="#64748B" stroke-width="3"/>')
    _draw_resistor(el, 146, 418, "")
    el.append(f'<text x="260" y="422" fill="#15803D" font-family=\'{FONT_FAMILY}\' font-size="11" font-weight="700">双向可接</text>')
    el.append(f'<text x="58" y="454" fill="#334155" font-family=\'{FONT_FAMILY}\' font-size="11.5">• 120 Ω ×2（红外灯限流，最重要！）</text>')
    el.append(f'<text x="58" y="474" fill="#334155" font-family=\'{FONT_FAMILY}\' font-size="11.5">• 220 Ω ×1（绿灯限流） · 1 kΩ ×1</text>')
    el.append(f'<text x="58" y="494" fill="#334155" font-family=\'{FONT_FAMILY}\' font-size="11.5">• 100 kΩ ×1（必装下拉）+ ×4（可选分压）</text>')
    el.append(f'<text x="58" y="520" fill="#B45309" font-family=\'{FONT_FAMILY}\' font-size="11.5" font-weight="700">⚠ 色环易看错：先用万用表 Ω 档量!</text>')

    # Card 3: 2N7000 N-MOS
    el.append('<rect x="44" y="556" width="286" height="206" rx="8" fill="#F8FAFC" stroke="#CBD5E1" stroke-width="1.2"/>')
    el.append(f'<text x="58" y="580" fill="#0F172A" font-family=\'{FONT_FAMILY}\' font-size="13.5" font-weight="700">3. 2N7000 电子开关（三脚小黑豆）</text>')
    # TO-92 flat front view
    el.append('<rect x="86" y="608" width="76" height="54" rx="6" fill="#1E293B" stroke="#0F172A" stroke-width="2"/>')
    el.append(f'<text x="124" y="633" text-anchor="middle" fill="#E2E8F0" font-family=\'{MONO_FONT}\' font-size="11" font-weight="700">2N7000</text>')
    el.append(f'<text x="124" y="650" text-anchor="middle" fill="#94A3B8" font-family=\'{FONT_FAMILY}\' font-size="10">平字面朝自己</text>')
    for lx, pin_lbl, desc_col in [(100, "S", "#0F172A"), (124, "G", "#DC2626"), (148, "D", "#9333EA")]:
        el.append(f'<line x1="{lx}" y1="662" x2="{lx}" y2="704" stroke="#475569" stroke-width="3.5"/>')
        el.append(f'<text x="{lx}" y="722" text-anchor="middle" fill="{desc_col}" font-family=\'{MONO_FONT}\' font-size="13" font-weight="700">{pin_lbl}</text>')
    el.append(f'<text x="180" y="622" fill="#0F172A" font-family=\'{FONT_FAMILY}\' font-size="11.5" font-weight="700">左 S：接主板 GND</text>')
    el.append(f'<text x="180" y="646" fill="#DC2626" font-family=\'{FONT_FAMILY}\' font-size="11.5" font-weight="700">中 G：接 1kΩ 控制</text>')
    el.append(f'<text x="180" y="670" fill="#7E22CE" font-family=\'{FONT_FAMILY}\' font-size="11.5" font-weight="700">右 D：接 IR 短脚(-)</text>')
    el.append(f'<text x="58" y="746" fill="#475569" font-family=\'{FONT_FAMILY}\' font-size="11">如买 AO3400 模块：直接照板子印字 S/G/D 接</text>')

    # Card 4: LiPo Battery
    el.append('<rect x="44" y="778" width="286" height="218" rx="8" fill="#FEF2F2" stroke="#FCA5A5" stroke-width="1.5"/>')
    el.append(f'<text x="58" y="802" fill="#991B1B" font-family=\'{FONT_FAMILY}\' font-size="13.5" font-weight="700">4. 3.7V 带保护板软包锂电池</text>')
    el.append('<rect x="74" y="822" width="112" height="58" rx="6" fill="#E2E8F0" stroke="#64748B" stroke-width="2"/>')
    el.append(f'<text x="130" y="848" text-anchor="middle" fill="#0F172A" font-family=\'{FONT_FAMILY}\' font-size="11.5" font-weight="700">3.7V 500mAh</text>')
    el.append(f'<text x="130" y="866" text-anchor="middle" fill="#475569" font-family=\'{FONT_FAMILY}\' font-size="10">带保护板</text>')
    el.append('<line x1="186" y1="838" x2="232" y2="838" stroke="#DC2626" stroke-width="3.5"/>')
    el.append('<line x1="186" y1="864" x2="232" y2="864" stroke="#0F172A" stroke-width="3.5"/>')
    el.append(f'<text x="240" y="843" fill="#DC2626" font-family=\'{FONT_FAMILY}\' font-size="12" font-weight="700">红线 (+)</text>')
    el.append(f'<text x="240" y="869" fill="#0F172A" font-family=\'{FONT_FAMILY}\' font-size="12" font-weight="700">黑线 (-)</text>')
    el.append(f'<text x="58" y="910" fill="#B91C1C" font-family=\'{FONT_FAMILY}\' font-size="12" font-weight="700">❌ 红黑线头严禁互相碰到（短路起火）</text>')
    el.append(f'<text x="58" y="934" fill="#B91C1C" font-family=\'{FONT_FAMILY}\' font-size="12" font-weight="700">❌ 戴在头上严禁插 USB 线/充电宝！</text>')
    el.append(f'<text x="58" y="958" fill="#475569" font-family=\'{FONT_FAMILY}\' font-size="11">提示：先接完其他线、用万用表体检后再接</text>')
    el.append(f'<text x="58" y="976" fill="#475569" font-family=\'{FONT_FAMILY}\' font-size="11">电池；不用时立刻拨断总开关。</text>')

    # ---------------- CENTER COLUMN: XIAO ESP32S3 + ZERO-CROSSING WIRES ----------------
    panel_box(el, 364, 104, 856, 908, "二、主接线图（按颜色逐根连 · 必接 A/B/C/D，零交叉可拿手指顺着查！）", "#1D4ED8")

    # Board XIAO ESP32S3 (center) - title cleanly above pins!
    bx, by, bw, bh = 668, 304, 240, 376
    el.append(f'<rect x="{bx + 80}" y="{by - 18}" width="80" height="22" rx="4" fill="#CBD5E1" stroke="#475569" stroke-width="1.8"/>')
    el.append(f'<text x="{bx + 120}" y="{by - 3}" text-anchor="middle" fill="#0F172A" font-family=\'{MONO_FONT}\' font-size="10.5" font-weight="700">USB-C</text>')
    el.append(f'<rect x="{bx}" y="{by}" width="{bw}" height="{bh}" rx="10" fill="#1E293B" stroke="#0F172A" stroke-width="2.5"/>')
    el.append(f'<text x="{bx + bw/2}" y="{by + 28}" text-anchor="middle" fill="#FFFFFF" font-family=\'{MONO_FONT}\' font-size="13.5" font-weight="700">XIAO ESP32S3 Sense</text>')
    el.append(f'<text x="{bx + bw/2}" y="{by + 48}" text-anchor="middle" fill="#94A3B8" font-family=\'{FONT_FAMILY}\' font-size="10.5">(正面朝上 · 排针在两侧)</text>')
    el.append(f'<line x1="{bx + 18}" y1="{by + 58}" x2="{bx + bw - 18}" y2="{by + 58}" stroke="#334155" stroke-width="1.2"/>')

    # Pin rows y coordinates (7 per side, cleanly below header)
    py_list = [384, 424, 464, 504, 544, 584, 624]
    left_pins = [
        ("D0 GPIO1", "#64748B"),
        ("D1 GPIO2", "#64748B"),
        ("D2 GPIO3 留空", "#475569"),
        ("D3 GPIO4", "#DC2626"),
        ("D4 GPIO5", "#16A34A"),
        ("D5 GPIO6", "#2563EB"),
        ("D6 GPIO43 留空", "#475569"),
    ]
    right_pins = [
        ("5V USB", "#64748B"),
        ("GND", "#0F172A"),
        ("3V3", "#EA580C"),
        ("D10 GPIO9 🔒", "#B45309"),
        ("D9  GPIO8 🔒", "#B45309"),
        ("D8  GPIO7 🔒", "#B45309"),
        ("D7 GPIO44", "#0284C7"),
    ]
    for (lbl, col), py in zip(left_pins, py_list):
        el.append(f'<circle cx="{bx}" cy="{py}" r="6.5" fill="#FCD34D" stroke="#92400E" stroke-width="1.5"/>')
        el.append(f'<text x="{bx + 12}" y="{py + 4}" fill="#E2E8F0" font-family=\'{MONO_FONT}\' font-size="10.5" font-weight="700">{esc(lbl)}</text>')
    for (lbl, col), py in zip(right_pins, py_list):
        el.append(f'<circle cx="{bx + bw}" cy="{py}" r="6.5" fill="#FCD34D" stroke="#92400E" stroke-width="1.5"/>')
        el.append(f'<text x="{bx + bw - 12}" y="{py + 4}" text-anchor="end" fill="#E2E8F0" font-family=\'{MONO_FONT}\' font-size="10.5" font-weight="700">{esc(lbl)}</text>')

    # Subtle vertical divider between left and right pin labels
    el.append(f'<line x1="{bx + bw/2}" y1="{by + 68}" x2="{bx + bw/2}" y2="{by + bh - 36}" stroke="#334155" stroke-width="1" stroke-dasharray="3 3"/>')

    # Bottom battery pads
    el.append(f'<rect x="{bx + 36}" y="{by + bh - 10}" width="32" height="14" rx="2" fill="#FCD34D" stroke="#92400E" stroke-width="1.4"/>')
    el.append(f'<rect x="{bx + bw - 68}" y="{by + bh - 10}" width="32" height="14" rx="2" fill="#FCD34D" stroke="#92400E" stroke-width="1.4"/>')
    el.append(f'<text x="{bx + 52}" y="{by + bh - 16}" text-anchor="middle" fill="#FCA5A5" font-family=\'{MONO_FONT}\' font-size="10.5" font-weight="700">BAT+</text>')
    el.append(f'<text x="{bx + bw - 52}" y="{by + bh - 16}" text-anchor="middle" fill="#CBD5E1" font-family=\'{MONO_FONT}\' font-size="10.5" font-weight="700">BAT-</text>')

    # ---- CIRCUIT A (TOP STRIP): Dual 850nm IR LEDs Safety Circuit ----
    el.append('<rect x="384" y="150" width="816" height="134" rx="10" fill="#FAF5FF" stroke="#9333EA" stroke-width="2"/>')
    el.append(f'<text x="400" y="172" fill="#581C87" font-family=\'{FONT_FAMILY}\' font-size="13.5" font-weight="700">回路 A（必接）：850nm 双红外灯安全限流回路 —— 每颗灯独立串 120Ω！</text>')

    # D3 (GPIO4, y=504) -> left to x=638 -> up to y=244 -> 1kΩ -> MOS G
    el.append('<polyline points="668,504 638,504 638,244 630,244" fill="none" stroke="#DC2626" stroke-width="3"/>')
    # 1kΩ resistor on D3 line going left
    _draw_resistor(el, 586, 244, "1kΩ", vertical=False)
    el.append('<polyline points="586,244 522,244" fill="none" stroke="#DC2626" stroke-width="3"/>')
    # 100kΩ pulldown node
    el.append('<circle cx="548" cy="244" r="4" fill="#DC2626"/>')
    el.append('<line x1="548" y1="244" x2="548" y2="256" stroke="#475569" stroke-width="2.2"/>')
    el.append('<rect x="514" y="256" width="68" height="20" rx="4" fill="#FDE68A" stroke="#B45309" stroke-width="1.4"/>')
    el.append(f'<text x="548" y="270" text-anchor="middle" fill="#92400E" font-family=\'{FONT_FAMILY}\' font-size="9.5" font-weight="700">100kΩ→GND</text>')

    # 2N7000 block inside Circuit A
    el.append('<rect x="424" y="198" width="98" height="62" rx="6" fill="#1E293B" stroke="#0F172A" stroke-width="1.8"/>')
    el.append(f'<text x="473" y="226" text-anchor="middle" fill="#FFFFFF" font-family=\'{MONO_FONT}\' font-size="11.5" font-weight="700">2N7000</text>')
    el.append(f'<text x="434" y="250" fill="#CBD5E1" font-family=\'{MONO_FONT}\' font-size="11" font-weight="700">S</text>')
    el.append(f'<text x="510" y="250" text-anchor="end" fill="#FCA5A5" font-family=\'{MONO_FONT}\' font-size="11" font-weight="700">G</text>')
    el.append(f'<text x="473" y="210" text-anchor="middle" fill="#E9D5FF" font-family=\'{MONO_FONT}\' font-size="9.5">D (接LED短脚)</text>')
    # S -> GND label pill
    el.append('<polyline points="424,244 396,244 396,266" fill="none" stroke="#0F172A" stroke-width="2.6"/>')
    el.append('<rect x="389" y="264" width="44" height="16" rx="3" fill="#0F172A"/>')
    el.append(f'<text x="411" y="276" text-anchor="middle" fill="#FFFFFF" font-family=\'{MONO_FONT}\' font-size="9.5" font-weight="700">GND</text>')

    # 3V3 (right y=464) -> right to x=936 -> up to y=206 -> split into 2 branches
    el.append('<polyline points="908,464 936,464 936,206 962,206" fill="none" stroke="#EA580C" stroke-width="3"/>')
    el.append('<line x1="962" y1="206" x2="962" y2="192" stroke="#EA580C" stroke-width="2.8"/>')
    el.append('<line x1="962" y1="206" x2="962" y2="238" stroke="#EA580C" stroke-width="2.8"/>')
    el.append('<circle cx="962" cy="206" r="4" fill="#EA580C"/>')
    for by_ir, ir_lbl in [(192, "IR #1 (850nm)"), (238, "IR #2 (850nm)")]:
        el.append(f'<line x1="962" y1="{by_ir}" x2="988" y2="{by_ir}" stroke="#EA580C" stroke-width="2.6"/>')
        _draw_resistor(el, 988, by_ir, "120Ω")
        el.append(f'<line x1="1032" y1="{by_ir}" x2="1064" y2="{by_ir}" stroke="#EA580C" stroke-width="2.4"/>')
        el.append(f'<polygon points="1064,{by_ir - 9} 1064,{by_ir + 9} 1086,{by_ir}" fill="#A855F7" stroke="#581C87" stroke-width="1.5"/>')
        el.append(f'<line x1="1086" y1="{by_ir - 9}" x2="1086" y2="{by_ir + 9}" stroke="#581C87" stroke-width="2.4"/>')
        el.append(f'<text x="1076" y="{by_ir + 19}" text-anchor="middle" fill="#581C87" font-family=\'{FONT_FAMILY}\' font-size="9.2">{esc(ir_lbl)}</text>')
        el.append(f'<line x1="1086" y1="{by_ir}" x2="1126" y2="{by_ir}" stroke="#7E22CE" stroke-width="2.6"/>')
    el.append('<line x1="1126" y1="192" x2="1126" y2="238" stroke="#7E22CE" stroke-width="2.6"/>')
    # Clean return path along y=272 -> up at x=738 -> left along y=188 -> down to 2N7000 D
    el.append('<polyline points="1126,215 1146,215 1146,272 738,272 738,188 473,188 473,198" fill="none" stroke="#7E22CE" stroke-width="2.6"/>')
    el.append('<rect x="760" y="256" width="234" height="17" rx="3" fill="#FAF5FF"/>')
    el.append(f'<text x="877" y="268" text-anchor="middle" fill="#6B21A8" font-family=\'{FONT_FAMILY}\' font-size="10.2" font-weight="700">两颗 IR 灯短脚(-)合并 → 接 2N7000 的 D 极</text>')
    el.append('<circle cx="1126" cy="215" r="3.5" fill="#7E22CE"/>')
    # Multimeter pointer inside box margin
    el.append('<line x1="1010" y1="176" x2="1044" y2="170" stroke="#B45309" stroke-width="1.2"/>')
    el.append(f'<text x="1050" y="172" fill="#92400E" font-family=\'{FONT_FAMILY}\' font-size="9.8" font-weight="700">← 万用表测此 120Ω 两脚</text>')

    # Note: Direct GND wire reminder on right pin (GND y=424)
    el.append('<polyline points="908,424 962,424" fill="none" stroke="#0F172A" stroke-width="2.8"/>')
    el.append('<rect x="962" y="408" width="234" height="32" rx="6" fill="#F1F5F9" stroke="#334155" stroke-width="1.5"/>')
    el.append(f'<text x="1079" y="428" text-anchor="middle" fill="#0F172A" font-family=\'{FONT_FAMILY}\' font-size="11.2" font-weight="700">公共负极 GND（汇集所有 GND 标）</text>')

    # MicroSD Locked Warning Box (Right middle: D10/D9/D8 at y=504/544/584)
    el.append('<polyline points="908,504 946,504" fill="none" stroke="#D97706" stroke-width="2.2" stroke-dasharray="4 3"/>')
    el.append('<polyline points="908,544 946,544" fill="none" stroke="#D97706" stroke-width="2.2" stroke-dasharray="4 3"/>')
    el.append('<polyline points="908,584 946,584" fill="none" stroke="#D97706" stroke-width="2.2" stroke-dasharray="4 3"/>')
    el.append('<line x1="946" y1="504" x2="946" y2="584" stroke="#D97706" stroke-width="2.6"/>')
    el.append('<rect x="962" y="468" width="234" height="128" rx="8" fill="#FEF3C7" stroke="#D97706" stroke-width="2"/>')
    el.append(f'<text x="978" y="496" fill="#92400E" font-family=\'{FONT_FAMILY}\' font-size="13" font-weight="700">🔒 禁止接线！SD 卡专用</text>')
    el.append(f'<text x="978" y="520" fill="#78350F" font-family=\'{FONT_FAMILY}\' font-size="11.5">D10 (GPIO9) = SD MOSI</text>')
    el.append(f'<text x="978" y="542" fill="#78350F" font-family=\'{FONT_FAMILY}\' font-size="11.5">D9  (GPIO8) = SD MISO</text>')
    el.append(f'<text x="978" y="564" fill="#78350F" font-family=\'{FONT_FAMILY}\' font-size="11.5">D8  (GPIO7) = SD SCK</text>')
    el.append(f'<text x="978" y="586" fill="#B45309" font-family=\'{FONT_FAMILY}\' font-size="10.8" font-weight="700">接了线会读不出内存卡！</text>')

    # D7 (GPIO44, y=624) optional dual-board sync
    el.append('<polyline points="908,624 962,624" fill="none" stroke="#0284C7" stroke-width="2" stroke-dasharray="6 4"/>')
    el.append('<rect x="962" y="606" width="234" height="44" rx="7" fill="#E0F2FE" stroke="#0284C7" stroke-width="1.4" stroke-dasharray="5 3"/>')
    el.append(f'<text x="1079" y="625" text-anchor="middle" fill="#075985" font-family=\'{FONT_FAMILY}\' font-size="11.2" font-weight="700">可选：D7 (GPIO44) 触发输出</text>')
    el.append(f'<text x="1079" y="641" text-anchor="middle" fill="#0369A1" font-family=\'{FONT_FAMILY}\' font-size="10">双 ESP32 方案可接 POV 板触发口</text>')

    # ---- CIRCUIT B (Left middle): Sync Green LED (D4 y=544) ----
    el.append('<rect x="384" y="486" width="232" height="90" rx="9" fill="#F0FDF4" stroke="#16A34A" stroke-width="1.8"/>')
    el.append(f'<text x="396" y="508" fill="#166534" font-family=\'{FONT_FAMILY}\' font-size="12" font-weight="700">回路 B（必接）：眉心同步绿灯</text>')
    el.append('<polyline points="668,544 584,544" fill="none" stroke="#16A34A" stroke-width="3"/>')
    _draw_resistor(el, 540, 544, "220Ω")
    el.append('<line x1="540" y1="544" x2="510" y2="544" stroke="#16A34A" stroke-width="2.5"/>')
    el.append('<polygon points="510,535 510,553 488,544" fill="#22C55E" stroke="#15803D" stroke-width="1.5"/>')
    el.append('<line x1="488" y1="535" x2="488" y2="553" stroke="#15803D" stroke-width="2.4"/>')
    el.append('<line x1="488" y1="544" x2="444" y2="544" stroke="#0F172A" stroke-width="2.4"/>')
    el.append('<rect x="396" y="535" width="48" height="18" rx="3" fill="#0F172A"/>')
    el.append(f'<text x="420" y="548" text-anchor="middle" fill="#FFFFFF" font-family=\'{MONO_FONT}\' font-size="10" font-weight="700">GND</text>')
    el.append(f'<text x="500" y="568" text-anchor="middle" fill="#166534" font-family=\'{FONT_FAMILY}\' font-size="10">长脚(+)朝右接电阻，短脚(-)接GND</text>')

    # ---- CIRCUIT C (Left lower): Tactile Button (D5 y=584) ----
    el.append('<rect x="384" y="590" width="232" height="86" rx="9" fill="#EFF6FF" stroke="#2563EB" stroke-width="1.8"/>')
    el.append(f'<text x="396" y="611" fill="#1E40AF" font-family=\'{FONT_FAMILY}\' font-size="12" font-weight="700">回路 C（必接）：模式/同步按键</text>')
    el.append('<polyline points="668,584 628,584 628,640 558,640" fill="none" stroke="#2563EB" stroke-width="3"/>')
    el.append('<circle cx="554" cy="640" r="4" fill="#2563EB"/>')
    el.append('<circle cx="510" cy="640" r="4" fill="#0F172A"/>')
    el.append('<line x1="512" y1="628" x2="552" y2="628" stroke="#1E40AF" stroke-width="3"/>')
    el.append('<line x1="532" y1="619" x2="532" y2="628" stroke="#1E40AF" stroke-width="2.5"/>')
    el.append('<line x1="506" y1="640" x2="444" y2="640" stroke="#0F172A" stroke-width="2.4"/>')
    el.append('<rect x="396" y="631" width="48" height="18" rx="3" fill="#0F172A"/>')
    el.append(f'<text x="420" y="644" text-anchor="middle" fill="#FFFFFF" font-family=\'{MONO_FONT}\' font-size="10" font-weight="700">GND</text>')
    el.append(f'<text x="500" y="666" text-anchor="middle" fill="#1E40AF" font-family=\'{FONT_FAMILY}\' font-size="10">不分正反：短按闪灯 / 长按1.5s录卡</text>')

    # ---- D0/D1 Optional stub notes on left top (D0 y=384, D1 y=424) ----
    el.append('<polyline points="668,384 616,384" fill="none" stroke="#64748B" stroke-width="1.8" stroke-dasharray="4 3"/>')
    el.append('<rect x="384" y="366" width="232" height="36" rx="6" fill="#F8FAFC" stroke="#94A3B8" stroke-width="1.3" stroke-dasharray="4 3"/>')
    el.append(f'<text x="500" y="389" text-anchor="middle" fill="#475569" font-family=\'{FONT_FAMILY}\' font-size="11">可选：D0(GPIO1) 测电量（见下方虚线框）</text>')
    el.append('<polyline points="668,424 616,424" fill="none" stroke="#64748B" stroke-width="1.8" stroke-dasharray="4 3"/>')
    el.append('<rect x="384" y="408" width="232" height="36" rx="6" fill="#F8FAFC" stroke="#94A3B8" stroke-width="1.3" stroke-dasharray="4 3"/>')
    el.append(f'<text x="500" y="431" text-anchor="middle" fill="#475569" font-family=\'{FONT_FAMILY}\' font-size="11">可选：D1(GPIO2) 充电锁（见下方虚线框）</text>')

    # ---- CIRCUIT D (Below board): Battery & Switch ----
    el.append(f'<line x1="{bx + 52}" y1="{by + bh + 4}" x2="{bx + 52}" y2="736" stroke="#DC2626" stroke-width="3.2"/>')
    el.append(f'<line x1="{bx + bw - 52}" y1="{by + bh + 4}" x2="{bx + bw - 52}" y2="736" stroke="#0F172A" stroke-width="3.2"/>')
    el.append('<rect x="614" y="704" width="346" height="114" rx="10" fill="#FFFBEB" stroke="#D97706" stroke-width="2"/>')
    el.append(f'<text x="630" y="726" fill="#92400E" font-family=\'{FONT_FAMILY}\' font-size="12.5" font-weight="700">回路 D（必接）：锂电池供电（焊在主板背面 BAT+/−）</text>')
    el.append('<rect x="698" y="738" width="60" height="22" rx="5" fill="#FDE68A" stroke="#B45309" stroke-width="1.5"/>')
    el.append(f'<text x="728" y="753" text-anchor="middle" fill="#92400E" font-family=\'{FONT_FAMILY}\' font-size="10.5" font-weight="700">拨动开关</text>')
    el.append('<line x1="734" y1="760" x2="734" y2="778" stroke="#DC2626" stroke-width="3"/>')
    el.append('<line x1="842" y1="736" x2="842" y2="778" stroke="#0F172A" stroke-width="3"/>')
    el.append('<rect x="708" y="776" width="160" height="32" rx="6" fill="#E2E8F0" stroke="#475569" stroke-width="1.8"/>')
    el.append(f'<text x="788" y="796" text-anchor="middle" fill="#0F172A" font-family=\'{FONT_FAMILY}\' font-size="12" font-weight="700">3.7V 500mAh 电池（+ / −）</text>')

    # ---- OPTIONAL PANEL (Bottom of center): Battery Divider & USB VBUS Lock ----
    el.append('<rect x="384" y="844" width="816" height="148" rx="10" fill="#F8FAFC" stroke="#64748B" stroke-width="1.6" stroke-dasharray="7 4"/>')
    el.append(f'<text x="400" y="868" fill="#334155" font-family=\'{FONT_FAMILY}\' font-size="13" font-weight="700">可选扩展电路（新手第一版可先空着，上球场正式测试推荐接好！）</text>')

    # Sub-box 1: Battery Voltage Divider
    el.append('<rect x="402" y="882" width="380" height="96" rx="7" fill="#FFFFFF" stroke="#CBD5E1" stroke-width="1.3"/>')
    el.append(f'<text x="416" y="904" fill="#0F172A" font-family=\'{FONT_FAMILY}\' font-size="12" font-weight="700">① 电池电量监测（接 D0 / GPIO1）</text>')
    el.append(f'<text x="416" y="936" fill="#DC2626" font-family=\'{MONO_FONT}\' font-size="11" font-weight="700">BAT+</text>')
    el.append('<line x1="452" y1="932" x2="472" y2="932" stroke="#DC2626" stroke-width="2.2"/>')
    _draw_resistor(el, 472, 932, "100kΩ")
    el.append('<line x1="516" y1="932" x2="554" y2="932" stroke="#334155" stroke-width="2.2"/>')
    el.append('<circle cx="536" cy="932" r="3.5" fill="#1D4ED8"/>')
    el.append('<line x1="536" y1="932" x2="536" y2="956" stroke="#1D4ED8" stroke-width="2"/>')
    el.append(f'<text x="536" y="970" text-anchor="middle" fill="#1D4ED8" font-family=\'{MONO_FONT}\' font-size="10.5" font-weight="700">→ D0 (GPIO1)</text>')
    _draw_resistor(el, 554, 932, "100kΩ")
    el.append('<line x1="598" y1="932" x2="624" y2="932" stroke="#0F172A" stroke-width="2.2"/>')
    el.append(f'<text x="630" y="936" fill="#0F172A" font-family=\'{MONO_FONT}\' font-size="11" font-weight="700">GND</text>')
    el.append(f'<text x="676" y="936" fill="#64748B" font-family=\'{FONT_FAMILY}\' font-size="10">电压减半安全读取</text>')

    # Sub-box 2: USB VBUS Charging Lock
    el.append('<rect x="802" y="882" width="380" height="96" rx="7" fill="#FFFFFF" stroke="#CBD5E1" stroke-width="1.3"/>')
    el.append(f'<text x="816" y="904" fill="#0F172A" font-family=\'{FONT_FAMILY}\' font-size="12" font-weight="700">② USB 充电互锁（接 D1 / GPIO2，防误开红外）</text>')
    el.append(f'<text x="816" y="936" fill="#DC2626" font-family=\'{MONO_FONT}\' font-size="11" font-weight="700">5V</text>')
    el.append('<line x1="838" y1="932" x2="862" y2="932" stroke="#DC2626" stroke-width="2.2"/>')
    _draw_resistor(el, 862, 932, "100kΩ")
    el.append('<line x1="906" y1="932" x2="948" y2="932" stroke="#334155" stroke-width="2.2"/>')
    el.append('<circle cx="928" cy="932" r="3.5" fill="#1D4ED8"/>')
    el.append('<line x1="928" y1="932" x2="928" y2="956" stroke="#1D4ED8" stroke-width="2"/>')
    el.append(f'<text x="928" y="970" text-anchor="middle" fill="#1D4ED8" font-family=\'{MONO_FONT}\' font-size="10.5" font-weight="700">→ D1 (GPIO2)</text>')
    _draw_resistor(el, 948, 932, "100kΩ")
    el.append('<line x1="992" y1="932" x2="1018" y2="932" stroke="#0F172A" stroke-width="2.2"/>')
    el.append(f'<text x="1024" y="936" fill="#0F172A" font-family=\'{MONO_FONT}\' font-size="11" font-weight="700">GND</text>')
    el.append(f'<text x="1062" y="936" fill="#B91C1C" font-family=\'{FONT_FAMILY}\' font-size="10" font-weight="700">⚠5V必须分压到2.5V!</text>')

    # ---------------- RIGHT COLUMN: Multimeter Safety Check ----------------
    panel_box(el, 1238, 104, 334, 908, "三、戴前必做！万用表安全体检", "#DC2626")

    # Multimeter graphic
    el.append('<rect x="1312" y="164" width="186" height="260" rx="18" fill="#FACC15" stroke="#A16207" stroke-width="3"/>')
    # LCD Screen
    el.append('<rect x="1334" y="186" width="142" height="68" rx="6" fill="#D1FAE5" stroke="#334155" stroke-width="2"/>')
    el.append(f'<text x="1464" y="232" text-anchor="end" fill="#064E3B" font-family=\'{MONO_FONT}\' font-size="30" font-weight="700">0.62V</text>')
    el.append(f'<text x="1342" y="203" fill="#047857" font-family=\'{MONO_FONT}\' font-size="11" font-weight="700">DC V⎓</text>')
    # Rotary dial pointing to 20V
    el.append('<circle cx="1405" cy="316" r="46" fill="#1E293B" stroke="#334155" stroke-width="2"/>')
    el.append('<line x1="1405" y1="316" x2="1376" y2="286" stroke="#F8FAFC" stroke-width="6" stroke-linecap="round"/>')
    el.append(f'<text x="1352" y="276" text-anchor="end" fill="#B91C1C" font-family=\'{MONO_FONT}\' font-size="12" font-weight="700">20V</text>')
    el.append(f'<text x="1456" y="276" fill="#334155" font-family=\'{MONO_FONT}\' font-size="10">Ω</text>')
    el.append(f'<text x="1456" y="362" fill="#334155" font-family=\'{MONO_FONT}\' font-size="10">OFF</text>')
    el.append(f'<text x="1405" y="388" text-anchor="middle" fill="#0F172A" font-family=\'{FONT_FAMILY}\' font-size="11" font-weight="700">旋钮拧到直流 20V 档</text>')
    # Probe jacks
    el.append('<circle cx="1364" cy="406" r="8" fill="#DC2626" stroke="#7F1D1D" stroke-width="2"/>')
    el.append('<circle cx="1446" cy="406" r="8" fill="#0F172A" stroke="#000000" stroke-width="2"/>')
    # Probes touching a zoomed 120Ω resistor
    el.append('<polyline points="1364,414 1364,458 1380,478" fill="none" stroke="#DC2626" stroke-width="3.2"/>')
    el.append('<polyline points="1446,414 1446,458 1430,478" fill="none" stroke="#0F172A" stroke-width="3.2"/>')
    el.append('<line x1="1350" y1="482" x2="1384" y2="482" stroke="#64748B" stroke-width="3.5"/>')
    el.append('<line x1="1428" y1="482" x2="1462" y2="482" stroke="#64748B" stroke-width="3.5"/>')
    _draw_resistor(el, 1384, 482, "")
    el.append(f'<text x="1406" y="512" text-anchor="middle" fill="#92400E" font-family=\'{FONT_FAMILY}\' font-size="12" font-weight="700">轻触任意 1 颗 120Ω 电阻两脚</text>')

    # Formula & thresholds card
    el.append('<rect x="1256" y="530" width="298" height="148" rx="8" fill="#FFFFFF" stroke="#CBD5E1" stroke-width="1.5"/>')
    el.append(f'<text x="1405" y="556" text-anchor="middle" fill="#0F172A" font-family=\'{FONT_FAMILY}\' font-size="13.5" font-weight="700">计算电流：I = 读数 V ÷ 120</text>')
    el.append('<rect x="1270" y="572" width="270" height="42" rx="6" fill="#DCFCE7" stroke="#16A34A" stroke-width="1.3"/>')
    el.append(f'<text x="1282" y="590" fill="#166534" font-family=\'{FONT_FAMILY}\' font-size="12" font-weight="700">✅ 0.45 – 0.70 V（平均 3.8–5.8 mA）</text>')
    el.append(f'<text x="1282" y="607" fill="#15803D" font-family=\'{FONT_FAMILY}\' font-size="10.8">远低于 IEC 62471 人眼安全上限！</text>')
    el.append('<rect x="1270" y="622" width="270" height="42" rx="6" fill="#FEE2E2" stroke="#DC2626" stroke-width="1.3"/>')
    el.append(f'<text x="1282" y="640" fill="#991B1B" font-family=\'{FONT_FAMILY}\' font-size="12" font-weight="700">❌ 读数 &gt; 2.16 V（峰值 &gt; 18 mA）</text>')
    el.append(f'<text x="1282" y="657" fill="#B91C1C" font-family=\'{FONT_FAMILY}\' font-size="10.8">立刻断电！排查是否拿错电阻/漏接</text>')

    # Secondary check 2: Phone camera
    el.append('<rect x="1256" y="694" width="298" height="106" rx="8" fill="#FAF5FF" stroke="#A855F7" stroke-width="1.5"/>')
    el.append(f'<text x="1270" y="718" fill="#6B21A8" font-family=\'{FONT_FAMILY}\' font-size="13" font-weight="700">第 2 步：手机相机看微光</text>')
    el.append('<rect x="1274" y="732" width="54" height="52" rx="6" fill="#0F172A"/>')
    el.append('<circle cx="1291" cy="758" r="7" fill="#E879F9"/>')
    el.append('<circle cx="1311" cy="758" r="7" fill="#E879F9"/>')
    el.append(f'<text x="1340" y="750" fill="#334155" font-family=\'{FONT_FAMILY}\' font-size="11.5">打开手机相机对准红外灯，</text>')
    el.append(f'<text x="1340" y="768" fill="#334155" font-family=\'{FONT_FAMILY}\' font-size="11.5">屏幕看到淡淡紫红小圆点</text>')
    el.append(f'<text x="1340" y="786" fill="#7E22CE" font-family=\'{FONT_FAMILY}\' font-size="11" font-weight="700">= 红外正常点亮！</text>')

    # Secondary check 3: Touch cool test
    el.append('<rect x="1256" y="814" width="298" height="80" rx="8" fill="#F0FDF4" stroke="#16A34A" stroke-width="1.5"/>')
    el.append(f'<text x="1270" y="838" fill="#166534" font-family=\'{FONT_FAMILY}\' font-size="13" font-weight="700">第 3 步：手背摸灯不发烫</text>')
    el.append(f'<text x="1270" y="860" fill="#334155" font-family=\'{FONT_FAMILY}\' font-size="11.5">通电 30 秒后用手背轻触两颗</text>')
    el.append(f'<text x="1270" y="878" fill="#334155" font-family=\'{FONT_FAMILY}\' font-size="11.5">850nm 灯帽，必须完全凉爽！</text>')

    # Bottom software safety box
    el.append('<rect x="1256" y="908" width="298" height="84" rx="8" fill="#0F172A"/>')
    el.append(f'<text x="1405" y="932" text-anchor="middle" fill="#38BDF8" font-family=\'{FONT_FAMILY}\' font-size="12.5" font-weight="700">固件硬上限三重保护</text>')
    el.append(f'<text x="1405" y="954" text-anchor="middle" fill="#F8FAFC" font-family=\'{FONT_FAMILY}\' font-size="11.5">• PWM 占空比硬钳位 ≤ 35%</text>')
    el.append(f'<text x="1405" y="974" text-anchor="middle" fill="#F8FAFC" font-family=\'{FONT_FAMILY}\' font-size="11.5">• 独立电池供电 + GPIO2 充电互锁</text>')

    el.append("</svg>")
    out_svg = ASSETS_DIR / "badtrack_v0_wiring_and_safety.svg"
    out_png = ASSETS_DIR / "badtrack_v0_wiring_and_safety.png"
    write_and_validate_svg(el, out_svg)
    render_svg_to_png(out_svg, out_png, w, h)
    return out_svg, out_png


# ==============================================================================
# Diagram 3: BadTrack Court Setup, 9-pt Calibration & 30-min SOP
# ==============================================================================
def build_court_setup_diagram() -> tuple[Path, Path]:
    w, h = 1600, 940
    el = svg_header(w, h)
    add_top_banner(
        el,
        w,
        "BadTrack 球场实拍机位布置、9 点标定位置与 30 分钟实操流程",
        "在真实球场距离（5–10 m）标定避免近距视差 · 每局间盯 ② 网带中心 1 秒 + 短按 GPIO6 闪灯消除打球微漂移",
        "实拍 SOP 图 3 / 3",
    )

    # Left Panel: Badminton Court Overhead Layout
    panel_box(el, 28, 104, 880, 808, "A. 球场机位布置与 9 点标定 + 4 点独立验证俯视图", "#15803D")

    # Green court mat background (13.4m x 6.1m horizontal)
    cx0, cy0, cw, ch = 136, 206, 704, 340
    el.append(f'<rect x="{cx0 - 24}" y="{cy0 - 24}" width="{cw + 48}" height="{ch + 48}" rx="8" fill="#166534"/>')
    el.append(f'<rect x="{cx0}" y="{cy0}" width="{cw}" height="{ch}" fill="#15803D" stroke="#FFFFFF" stroke-width="3.2"/>')
    # Singles sidelines (inset ~7.5% of court height)
    sing_off = 25.5
    el.append(f'<line x1="{cx0}" y1="{cy0 + sing_off}" x2="{cx0 + cw}" y2="{cy0 + sing_off}" stroke="#FFFFFF" stroke-width="2.2"/>')
    el.append(f'<line x1="{cx0}" y1="{cy0 + ch - sing_off}" x2="{cx0 + cw}" y2="{cy0 + ch - sing_off}" stroke="#FFFFFF" stroke-width="2.2"/>')
    # Doubles back service lines (0.76m / 13.4m = 5.67%)
    bl_off = 40
    el.append(f'<line x1="{cx0 + bl_off}" y1="{cy0}" x2="{cx0 + bl_off}" y2="{cy0 + ch}" stroke="#FFFFFF" stroke-width="2"/>')
    el.append(f'<line x1="{cx0 + cw - bl_off}" y1="{cy0}" x2="{cx0 + cw - bl_off}" y2="{cy0 + ch}" stroke="#FFFFFF" stroke-width="2"/>')
    # Center net
    net_x = cx0 + cw / 2  # 488
    # Short service lines (1.98m / 13.4m = 14.8%)
    sl_off = 104
    el.append(f'<line x1="{net_x - sl_off}" y1="{cy0}" x2="{net_x - sl_off}" y2="{cy0 + ch}" stroke="#FFFFFF" stroke-width="2.2"/>')
    el.append(f'<line x1="{net_x + sl_off}" y1="{cy0}" x2="{net_x + sl_off}" y2="{cy0 + ch}" stroke="#FFFFFF" stroke-width="2.2"/>')
    # Center service line
    el.append(f'<line x1="{cx0}" y1="{cy0 + ch/2}" x2="{net_x - sl_off}" y2="{cy0 + ch/2}" stroke="#FFFFFF" stroke-width="2"/>')
    el.append(f'<line x1="{net_x + sl_off}" y1="{cy0 + ch/2}" x2="{cx0 + cw}" y2="{cy0 + ch/2}" stroke="#FFFFFF" stroke-width="2"/>')
    # Net line dashed + bold
    el.append(f'<line x1="{net_x}" y1="{cy0 - 16}" x2="{net_x}" y2="{cy0 + ch + 16}" stroke="#FDE047" stroke-width="5"/>')
    el.append(f'<rect x="{net_x - 32}" y="{cy0 - 44}" width="64" height="22" rx="4" fill="#FDE047"/>')
    el.append(f'<text x="{net_x}" y="{cy0 - 29}" text-anchor="middle" fill="#0F172A" font-family=\'{FONT_FAMILY}\' font-size="11.5" font-weight="700">球 网</text>')

    # Half-court labels
    el.append(f'<text x="{cx0 + cw*0.25}" y="{cy0 - 30}" text-anchor="middle" fill="#0F172A" font-family=\'{FONT_FAMILY}\' font-size="13.5" font-weight="700">己方半场（佩戴者所在侧）</text>')
    el.append(f'<text x="{cx0 + cw*0.75}" y="{cy0 - 30}" text-anchor="middle" fill="#0F172A" font-family=\'{FONT_FAMILY}\' font-size="13.5" font-weight="700">对方半场（贴 9 个标定贴纸）</text>')

    # 3rd-person smartphone tripod behind left baseline
    px_cam, py_cam = 72, cy0 + ch / 2  # 376
    # Camera FOV cone
    el.append(f'<polygon points="{px_cam + 10},{py_cam} {cx0 + cw},{cy0 + 8} {cx0 + cw},{cy0 + ch - 8}" fill="#38BDF8" fill-opacity="0.16" stroke="#38BDF8" stroke-width="1.5" stroke-dasharray="6 4"/>')
    el.append(f'<rect x="{px_cam - 14}" y="{py_cam - 22}" width="26" height="44" rx="5" fill="#0F172A" stroke="#38BDF8" stroke-width="2.5"/>')
    el.append(f'<circle cx="{px_cam + 12}" cy="{py_cam}" r="4" fill="#38BDF8"/>')
    el.append(f'<text x="72" y="{py_cam - 46}" text-anchor="middle" fill="#0369A1" font-family=\'{FONT_FAMILY}\' font-size="12" font-weight="700">第三视角</text>')
    el.append(f'<text x="72" y="{py_cam - 30}" text-anchor="middle" fill="#0369A1" font-family=\'{FONT_FAMILY}\' font-size="11" font-weight="700">手机+三脚架</text>')
    el.append(f'<text x="72" y="{py_cam + 40}" text-anchor="middle" fill="#334155" font-family=\'{FONT_FAMILY}\' font-size="10.5">1080p60</text>')
    el.append(f'<text x="72" y="{py_cam + 54}" text-anchor="middle" fill="#334155" font-family=\'{FONT_FAMILY}\' font-size="10.5">架高 ~1.6m</text>')
    # Distance bracket baseline to phone
    el.append(f'<line x1="{px_cam + 12}" y1="{cy0 + ch + 38}" x2="{cx0}" y2="{cy0 + ch + 38}" stroke="#0369A1" stroke-width="1.6" marker-start="url(#arrow-blue)" marker-end="url(#arrow-blue)"/>')
    el.append(f'<text x="{(px_cam + 12 + cx0)/2}" y="{cy0 + ch + 56}" text-anchor="middle" fill="#0369A1" font-family=\'{FONT_FAMILY}\' font-size="11" font-weight="700">1.5–2 m</text>')

    # Wearer position at singles center
    wx, wy = 312, cy0 + ch / 2
    el.append(f'<circle cx="{wx}" cy="{wy}" r="21" fill="#1D4ED8" stroke="#FFFFFF" stroke-width="3"/>')
    el.append(f'<polygon points="{wx + 24},{wy - 8} {wx + 38},{wy} {wx + 24},{wy + 8}" fill="#FDE047"/>')
    el.append(f'<text x="{wx}" y="{wy + 5}" text-anchor="middle" fill="#FFFFFF" font-family=\'{FONT_FAMILY}\' font-size="12" font-weight="700">受试</text>')
    el.append(f'<text x="{wx}" y="{wy + 40}" text-anchor="middle" fill="#FFFFFF" font-family=\'{FONT_FAMILY}\' font-size="11.5" font-weight="700">佩戴者标定站位</text>')

    # 9 Calibration targets ①-⑨ on opponent half
    cal_cols = [net_x + 12, net_x + sl_off, cx0 + cw - 12]
    cal_rows = [cy0 + sing_off + 8, cy0 + ch / 2, cy0 + ch - sing_off - 8]
    nums = [
        ("1", cal_cols[0], cal_rows[0]),
        ("2", cal_cols[0], cal_rows[1]),
        ("3", cal_cols[0], cal_rows[2]),
        ("4", cal_cols[1], cal_rows[0]),
        ("5", cal_cols[1], cal_rows[1]),
        ("6", cal_cols[1], cal_rows[2]),
        ("7", cal_cols[2], cal_rows[0]),
        ("8", cal_cols[2], cal_rows[1]),
        ("9", cal_cols[2], cal_rows[2]),
    ]
    for n, nx, ny in nums:
        if n == "2":
            # Gold highlight ring for between-game drift check point
            el.append(f'<circle cx="{nx}" cy="{ny}" r="20" fill="none" stroke="#FDE047" stroke-width="3.5"/>')
        badge_num(el, nx, ny, n, "#1D4ED8" if n != "2" else "#D97706", 13.5)

    # 4 Independent validation points A-D (orange diamonds between calibration grid)
    val_pts = [
        ("A", (cal_cols[0] + cal_cols[1]) / 2, (cal_rows[0] + cal_rows[1]) / 2),
        ("B", (cal_cols[0] + cal_cols[1]) / 2, (cal_rows[1] + cal_rows[2]) / 2),
        ("C", (cal_cols[1] + cal_cols[2]) / 2, (cal_rows[0] + cal_rows[1]) / 2),
        ("D", (cal_cols[1] + cal_cols[2]) / 2, (cal_rows[1] + cal_rows[2]) / 2),
    ]
    for lbl, vx, vy in val_pts:
        el.append(f'<polygon points="{vx},{vy - 15} {vx + 15},{vy} {vx},{vy + 15} {vx - 15},{vy}" fill="#F97316" stroke="#FFFFFF" stroke-width="2"/>')
        el.append(f'<text x="{vx}" y="{vy + 4.5}" text-anchor="middle" fill="#FFFFFF" font-family=\'{MONO_FONT}\' font-size="12" font-weight="700">{lbl}</text>')

    # Calibration distance bracket: wearer -> opponent half
    el.append(f'<line x1="{wx}" y1="{cy0 + ch + 38}" x2="{cal_cols[2]}" y2="{cy0 + ch + 38}" stroke="#15803D" stroke-width="2" marker-start="url(#arrow-green)" marker-end="url(#arrow-green)"/>')
    el.append(f'<rect x="{(wx + cal_cols[2])/2 - 122}" y="{cy0 + ch + 26}" width="244" height="24" fill="#FFFFFF"/>')
    el.append(f'<text x="{(wx + cal_cols[2])/2}" y="{cy0 + ch + 42}" text-anchor="middle" fill="#166534" font-family=\'{FONT_FAMILY}\' font-size="12.5" font-weight="700">真实标定距离约 5–10 m</text>')

    # Legend bar
    el.append('<rect x="48" y="618" width="840" height="86" rx="8" fill="#F8FAFC" stroke="#CBD5E1" stroke-width="1.3"/>')
    badge_num(el, 78, 646, "1", "#1D4ED8", 11)
    el.append(f'<text x="98" y="651" fill="#0F172A" font-family=\'{FONT_FAMILY}\' font-size="12.5" font-weight="700">①–⑨ 荧光便利贴标定点（共 9 个，各盯 1.5 秒）</text>')
    el.append('<circle cx="482" cy="646" r="14" fill="none" stroke="#FDE047" stroke-width="3"/>')
    badge_num(el, 482, 646, "2", "#D97706", 10)
    el.append(f'<text x="504" y="651" fill="#92400E" font-family=\'{FONT_FAMILY}\' font-size="12.5" font-weight="700">② 网带正中 = 局间 1 秒复核点（消漂移）</text>')
    el.append('<polygon points="78,672 90,684 78,696 66,684" fill="#F97316" stroke="#FFFFFF" stroke-width="1.5"/>')
    el.append(f'<text x="78" y="688" text-anchor="middle" fill="#FFFFFF" font-family=\'{MONO_FONT}\' font-size="9.5" font-weight="700">A</text>')
    el.append(f'<text x="98" y="688" fill="#0F172A" font-family=\'{FONT_FAMILY}\' font-size="12.5" font-weight="700">A–D 独立验证点（不参与拟合，专门验误差）</text>')
    el.append('<rect x="472" y="674" width="20" height="20" rx="4" fill="#0F172A" stroke="#38BDF8" stroke-width="1.6"/>')
    el.append(f'<text x="504" y="688" fill="#0369A1" font-family=\'{FONT_FAMILY}\' font-size="12.5" font-weight="700">场边第三视角手机（同时拍到绿灯+对手击球）</text>')

    # Red parallax warning box at bottom left
    el.append('<rect x="48" y="722" width="840" height="168" rx="10" fill="#FEF2F2" stroke="#DC2626" stroke-width="2"/>')
    el.append(f'<text x="68" y="752" fill="#991B1B" font-family=\'{FONT_FAMILY}\' font-size="15" font-weight="700">❌ 常见致命错误：禁止在 1 米内拿纸板 / 手机屏幕近距标定！</text>')
    el.append(f'<text x="68" y="780" fill="#7F1D1D" font-family=\'{FONT_FAMILY}\' font-size="12.5">原因：第一视角相机在眉心上方（离眼球约 3.5 cm），距离越近，相机画面和人眼视角的夹角（视差）越大。</text>')
    el.append('<rect x="68" y="798" width="386" height="72" rx="7" fill="#FEE2E2" stroke="#EF4444" stroke-width="1.3"/>')
    el.append(f'<text x="84" y="822" fill="#991B1B" font-family=\'{FONT_FAMILY}\' font-size="13" font-weight="700">❌ 错误做法：距墙 50 cm 标定</text>')
    el.append(f'<text x="84" y="846" fill="#7F1D1D" font-family=\'{FONT_FAMILY}\' font-size="12">视差角高达 ≈ 4.0° → 球场远看全偏！</text>')
    el.append('<rect x="478" y="798" width="390" height="72" rx="7" fill="#DCFCE7" stroke="#16A34A" stroke-width="1.3"/>')
    el.append(f'<text x="494" y="822" fill="#166534" font-family=\'{FONT_FAMILY}\' font-size="13" font-weight="700">✅ 正确做法：对场 5–10 m 标定</text>')
    el.append(f'<text x="494" y="846" fill="#15803D" font-family=\'{FONT_FAMILY}\' font-size="12">残余视差仅 ≤ 0.17°–0.67° → 目标误差 ≤ 2.0°！</text>')

    # Right Panel: 5-Step 30-Minute Field SOP Cards
    panel_box(el, 928, 104, 644, 808, "B. 球场 30 分钟实拍 5 步卡片清单（打勾即走）", "#1D4ED8")

    sop_cards = [
        ("01", "0–5 min", "摆机位 + 贴标定贴纸", "#0369A1", "#E0F2FE",
         ["• 己方底线后 1.5–2 m 正中架三脚架手机，开 1080p 60fps；",
          "• 对场球网/前发球线/底线贴 ①–⑨ 荧光便利贴，空档贴 A–D；",
          "• 确认第三视角能同时拍清对面球员和佩戴者额头绿灯。"]),
        ("02", "5–8 min", "安全佩戴 + 浏览器调焦", "#0F766E", "#CCFBF1",
         ["• 确认已拔 USB、纯锂电池供电、镜片内侧无任何硬物；",
          "• 手机/笔记本连 2.4G 热点，开 http://<IP>:81/ 微调铝丝；",
          "• 确认上/中/下看黑瞳都不裁边；原地轻跳 3 下不下滑。"]),
        ("03", "8–10 min", "开录 + 同步闪灯 + 9 点标定", "#1D4ED8", "#DBEAFE",
         ["• 长按机身按键 GPIO6 (D5) 1.5 秒 → 绿灯自动闪 1 次并录卡；",
          "• 同时开启 POV 相机和第三视角手机录像；",
          "• 助手喊号“1…9、A…D”，佩戴者头少动依次各盯 1.5 秒。"]),
        ("04", "10–26 min", "单/双打实战 + 局间 1 秒复核", "#7E22CE", "#F3E8FF",
         ["• 先打单打 2 局（有效对手击球 ≥ 30–50 拍），休 2 分钟；",
          "• 再打双打 2 局（同样 ≥ 30–50 拍，一半人可反序防疲劳）；",
          "• ⚠ 每局开始/结束时盯 ② 网带中 1 秒，并短按 GPIO6 闪灯！"]),
        ("05", "26–30 min", "安全停录 + 整理数据回家出图", "#B45309", "#FEF3C7",
         ["• ⚠ 先长按 GPIO6 1.5 秒停录（闪灯完），再关电池开关！",
          "• 拔 SD 卡把 .mjpeg、.csv、POV 和第三视角视频放同一目录；",
          "• 命名如 2026-12-25_novice01_singles，回家跑 badtrack analyze。"]),
    ]
    sy = 160
    for code, time_lbl, title_txt, col, bg, bullets in sop_cards:
        el.append(f'<rect x="948" y="{sy}" width="604" height="134" rx="10" fill="#FFFFFF" stroke="{col}" stroke-width="1.9"/>')
        el.append(f'<rect x="948" y="{sy}" width="78" height="134" rx="10" fill="{bg}"/>')
        el.append(f'<rect x="1016" y="{sy}" width="10" height="134" fill="{bg}"/>')
        el.append(f'<text x="987" y="{sy + 58}" text-anchor="middle" fill="{col}" font-family=\'{MONO_FONT}\' font-size="26" font-weight="700">{code}</text>')
        el.append(f'<text x="987" y="{sy + 86}" text-anchor="middle" fill="#334155" font-family=\'{FONT_FAMILY}\' font-size="11" font-weight="700">{esc(time_lbl)}</text>')
        el.append(f'<text x="1040" y="{sy + 30}" fill="#0F172A" font-family=\'{FONT_FAMILY}\' font-size="15.5" font-weight="700">{esc(title_txt)}</text>')
        el.append(f'<line x1="1040" y1="{sy + 40}" x2="1536" y2="{sy + 40}" stroke="#E2E8F0" stroke-width="1.2"/>')
        for bi, btxt in enumerate(bullets):
            el.append(f'<text x="1040" y="{sy + 66 + bi * 24}" fill="#334155" font-family=\'{FONT_FAMILY}\' font-size="12.5">{esc(btxt)}</text>')
        sy += 150

    el.append("</svg>")
    out_svg = ASSETS_DIR / "badtrack_v0_court_setup_and_steps.svg"
    out_png = ASSETS_DIR / "badtrack_v0_court_setup_and_steps.png"
    write_and_validate_svg(el, out_svg)
    render_svg_to_png(out_svg, out_png, w, h)
    return out_svg, out_png


def main() -> None:
    ASSETS_DIR.mkdir(parents=True, exist_ok=True)
    outputs = [
        build_goggle_placement_diagram(),
        build_wiring_and_safety_diagram(),
        build_court_setup_diagram(),
    ]
    for svg_p, png_p in outputs:
        print(f"Rendered: {svg_p.relative_to(ROOT)} & {png_p.relative_to(ROOT)} ({png_p.stat().st_size // 1024} KB)")


if __name__ == "__main__":
    main()
