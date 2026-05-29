#!/usr/bin/env python3
"""Generate thesis defense PPTX for VLA edge deployment project."""

from pptx import Presentation
from pptx.util import Inches, Pt, Emu, Cm
from pptx.dml.color import RGBColor
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR
from pptx.enum.shapes import MSO_SHAPE
from pptx.oxml.ns import qn
import os

# ── Constants ────────────────────────────────────────────────
SLIDE_W = Inches(13.333)
SLIDE_H = Inches(7.5)

# Color palette — academic blue-white
C_DARK    = RGBColor(0x1A, 0x1A, 0x2E)   # near-black
C_WHITE   = RGBColor(0xFF, 0xFF, 0xFF)
C_PRIMARY = RGBColor(0x1B, 0x4F, 0x72)   # dark navy blue
C_ACCENT  = RGBColor(0x29, 0x80, 0xB9)   # medium blue
C_LIGHT   = RGBColor(0xD4, 0xE6, 0xF1)   # very light blue
C_BG_SOFT = RGBColor(0xF2, 0xF6, 0xFA)   # soft bg
C_GRAY    = RGBColor(0x7F, 0x8C, 0x8D)
C_ORANGE  = RGBColor(0xE6, 0x7E, 0x22)   # highlight

FONT_CN = "Microsoft YaHei"
FONT_EN = "Calibri"

prs = Presentation()
prs.slide_width = SLIDE_W
prs.slide_height = SLIDE_H

# ── Helper functions ─────────────────────────────────────────

def _make_rect(slide, left, top, width, height, fill_color=None, line_color=None, line_width=None):
    """Add a filled rectangle shape."""
    shape = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, left, top, width, height)
    shape.line.fill.background()
    if fill_color:
        shape.fill.solid()
        shape.fill.fore_color.rgb = fill_color
    else:
        shape.fill.background()
    if line_color:
        shape.line.color.rgb = line_color
        shape.line.fill.solid()
        if line_width:
            shape.line.width = line_width
    return shape

def _add_textbox(slide, left, top, width, height, text, font_size=Pt(14),
                 font_color=C_DARK, bold=False, alignment=PP_ALIGN.LEFT,
                 font_name=FONT_CN, line_spacing=1.2, anchor=MSO_ANCHOR.TOP):
    """Add a text box with single paragraph."""
    txBox = slide.shapes.add_textbox(left, top, width, height)
    txBox.word_wrap = True
    tf = txBox.text_frame
    tf.word_wrap = True
    tf.auto_size = None
    try:
        tf.paragraphs[0].alignment = alignment
    except:
        pass
    p = tf.paragraphs[0]
    p.text = text
    p.font.size = font_size
    p.font.color.rgb = font_color
    p.font.bold = bold
    p.font.name = font_name
    p.line_spacing = line_spacing
    # Set East Asian font
    for run in p.runs:
        rPr = run._r.get_or_add_rPr()
        rPr.set(qn('a:altLang'), 'zh-CN')
    try:
        tf.paragraphs[0].space_before = Pt(0)
        tf.paragraphs[0].space_after = Pt(0)
    except:
        pass
    return txBox

def add_bullet_frame(slide, left, top, width, height, bullets, font_size=Pt(13),
                     font_color=C_DARK, line_spacing=1.35, bullet_char="•"):
    """Add a text frame with multiple bullet points."""
    txBox = slide.shapes.add_textbox(left, top, width, height)
    txBox.word_wrap = True
    tf = txBox.text_frame
    tf.word_wrap = True
    tf.auto_size = None
    for i, text in enumerate(bullets):
        if i == 0:
            p = tf.paragraphs[0]
        else:
            p = tf.add_paragraph()
        p.text = text
        p.font.size = font_size
        p.font.color.rgb = font_color
        p.font.name = FONT_CN
        p.line_spacing = line_spacing
        p.space_before = Pt(3)
        p.space_after = Pt(3)
        p.level = 0
        # bullet character prefix
        if bullet_char and not text.startswith(bullet_char):
            p.text = f"{bullet_char} {text}"
    return txBox

def add_slide_number(slide, num, total=18):
    """Add page number at bottom right."""
    _add_textbox(slide, Inches(11.8), Inches(7.05), Inches(1.2), Inches(0.35),
                 f"{num} / {total}", font_size=Pt(9), font_color=C_GRAY,
                 alignment=PP_ALIGN.RIGHT, font_name=FONT_EN)

def add_section_header(slide, section_title):
    """Add a top bar with section title."""
    _make_rect(slide, Inches(0), Inches(0), SLIDE_W, Inches(0.06), fill_color=C_PRIMARY)
    _add_textbox(slide, Inches(0.7), Inches(0.25), Inches(11.5), Inches(0.5),
                 section_title, font_size=Pt(11), font_color=C_GRAY, bold=False)

def add_slide_title(slide, title, subtitle=None):
    """Add a main slide title with optional subtitle."""
    _add_textbox(slide, Inches(0.7), Inches(0.55), Inches(11.5), Inches(0.65),
                 title, font_size=Pt(28), font_color=C_PRIMARY, bold=True)
    if subtitle:
        _add_textbox(slide, Inches(0.7), Inches(1.1), Inches(11.5), Inches(0.4),
                     subtitle, font_size=Pt(14), font_color=C_GRAY)

def add_divider_line(slide, top):
    """Add a thin accent line."""
    _make_rect(slide, Inches(0.7), top, Inches(1.2), Inches(0.04), fill_color=C_ACCENT)

def add_bottom_strip(slide):
    """Add a subtle bottom strip."""
    _make_rect(slide, Inches(0), Inches(7.32), SLIDE_W, Inches(0.18), fill_color=C_PRIMARY)


# ═══════════════════════════════════════════════════════════════
# SLIDE 1 — Cover
# ═══════════════════════════════════════════════════════════════
slide = prs.slides.add_slide(prs.slide_layouts[6])  # blank

# Background gradient effect using two rectangles
_make_rect(slide, Inches(0), Inches(0), SLIDE_W, SLIDE_H, fill_color=C_PRIMARY)
# Lighter overlay on right side
_make_rect(slide, Inches(7.5), Inches(0), Inches(5.833), SLIDE_H, fill_color=RGBColor(0x22, 0x5E, 0x89))

# Left content block
_add_textbox(slide, Inches(1.2), Inches(1.2), Inches(6.0), Inches(0.5),
             "硕士论文答辩汇报", font_size=Pt(18), font_color=C_LIGHT, bold=False)
# Main title
_add_textbox(slide, Inches(1.2), Inches(2.0), Inches(7.5), Inches(2.0),
             "面向边缘设备的 VLA 模型\n部署优化与安全集成系统",
             font_size=Pt(36), font_color=C_WHITE, bold=True, line_spacing=1.3)

# Decorative line
_make_rect(slide, Inches(1.2), Inches(4.15), Inches(1.6), Inches(0.05), fill_color=C_ACCENT)

# Subtitle info
info_lines = [
    "硬件平台：NVIDIA Jetson Orin Nano 8GB + Ranger Mini 2.0",
    "软件框架：ROS2 Humble + TensorRT + PyTorch",
    "日期：2026 年 5 月",
]
_add_textbox(slide, Inches(1.2), Inches(4.5), Inches(6.0), Inches(1.5),
             "\n".join(info_lines), font_size=Pt(14), font_color=C_LIGHT, line_spacing=1.6)

# Right side: placeholder for a system diagram concept
_make_rect(slide, Inches(8.5), Inches(2.0), Inches(4.0), Inches(3.8),
           fill_color=RGBColor(0x15, 0x40, 0x60))
# Add a simple text description of what would be a diagram
_tx = _add_textbox(slide, Inches(8.8), Inches(3.0), Inches(3.4), Inches(3.5),
             "RGB Camera\n   +\nNatural Language\n   ↓\nVLA Model (TRT)\n   ↓\n/cmd_vel_raw\n   ↓\nSafety Layer\n   ↓\n/cmd_vel → Chassis",
             font_size=Pt(12), font_color=C_LIGHT, line_spacing=1.5, font_name=FONT_EN)

add_bottom_strip(slide)
add_slide_number(slide, 1)

# ═══════════════════════════════════════════════════════════════
# SLIDE 2 — Table of Contents
# ═══════════════════════════════════════════════════════════════
slide = prs.slides.add_slide(prs.slide_layouts[6])
add_section_header(slide, "目录")
add_slide_title(slide, "汇报提纲")

toc_items = [
    ("01", "研究背景与问题", "为什么做"),
    ("02", "系统总览", "怎么做"),
    ("03", "核心贡献总览", "做了什么"),
    ("04", "创新点详解", "TRT 部署优化 / 分级控制融合 / 算力对比"),
    ("05", "动作空间设计", "7 类意图 + 2 档速度"),
    ("06", "端到端流程与模块实现", "4 阶段流水线 + 4 模块"),
    ("07", "实验设计与可视化", "6 条件 benchmark + RViz"),
    ("08", "关键设计决策", "为什么这样设计"),
    ("09", "当前进展与计划", "状态与后续"),
    ("10", "总结与展望", "回顾 + Q&A"),
]

y_start = Inches(1.8)
for i, (num, title, desc) in enumerate(toc_items):
    y = y_start + Inches(i * 0.48)
    # Number box
    _add_textbox(slide, Inches(1.0), y, Inches(0.6), Inches(0.4),
                 num, font_size=Pt(18), font_color=C_ACCENT, bold=True, font_name=FONT_EN)
    # Title
    _add_textbox(slide, Inches(1.7), y, Inches(3.5), Inches(0.4),
                 title, font_size=Pt(16), font_color=C_DARK, bold=True)
    # Description
    _add_textbox(slide, Inches(5.3), y, Inches(6.0), Inches(0.4),
                 desc, font_size=Pt(13), font_color=C_GRAY)

    # Dot separator line
    _make_rect(slide, Inches(1.7), y + Inches(0.38), Inches(9.8), Inches(0.01),
               fill_color=RGBColor(0xE0, 0xE0, 0xE0))

add_bottom_strip(slide)
add_slide_number(slide, 2)

# ═══════════════════════════════════════════════════════════════
# SLIDE 3 — Research Background & Problem
# ═══════════════════════════════════════════════════════════════
slide = prs.slides.add_slide(prs.slide_layouts[6])
add_section_header(slide, "01 研究背景与问题")
add_slide_title(slide, "大模型在边缘机器人上的部署困境")

# Left column — background
add_bullet_frame(slide, Inches(0.7), Inches(1.8), Inches(5.5), Inches(2.8), [
    "大模型（VLA）在云端推理表现优异，但机器人边缘端实时推理困难",
    "核心矛盾：VLM 的视觉-语言理解能力有价值，但 7B 级模型\n  在 67 TOPS 边缘设备上推理 > 1s，无法满足 5-10Hz 控制频率",
    "两难困境：",
    "  用小模型（如 MobileNet + RNN）→ 语言理解能力不够",
    "  用大模型（如 LLaVA-7B）→ 边缘跑不动，延迟不可接受",
], font_size=Pt(13), line_spacing=1.5)

# Right column — key insight box
box = _make_rect(slide, Inches(6.8), Inches(1.8), Inches(5.8), Inches(4.8),
                 fill_color=C_BG_SOFT)
_make_rect(slide, Inches(6.8), Inches(1.8), Inches(0.06), Inches(4.8),
           fill_color=C_ACCENT)

_add_textbox(slide, Inches(7.2), Inches(2.1), Inches(5.0), Inches(0.4),
             "我们的思路", font_size=Pt(18), font_color=C_PRIMARY, bold=True)

add_bullet_frame(slide, Inches(7.2), Inches(2.7), Inches(5.0), Inches(3.8), [
    "冻结大模型主干（SmolVLM2-500M）提供理解能力",
    "轻量动作头（7分类 + 2档位）适配机器人控制",
    "激进部署优化：TRT 子图拆分 + 混合精度 + 异步调度",
    "分级控制融合：VLA 语义层 + 已有安全层硬保证",
    "核心定位：部署系统贡献，不 claim ML 算法创新",
], font_size=Pt(13), line_spacing=1.6)

add_bottom_strip(slide)
add_slide_number(slide, 3)

# ═══════════════════════════════════════════════════════════════
# SLIDE 4 — System Overview
# ═══════════════════════════════════════════════════════════════
slide = prs.slides.add_slide(prs.slide_layouts[6])
add_section_header(slide, "02 系统总览")
add_slide_title(slide, "系统架构与数据流")

# Data flow diagram (text-based)
flow_items = [
    ("RGB Camera\n640x480", "自然语言\n指令"),
    ("VLA 推理节点\n(TensorRT 三引擎)", ""),
    ("/cmd_vel_raw\n(Twist)", "/vla/intent\n(String)"),
    ("预测式安全层\n(ranger_world_model)", "激光+深度\n→ 障碍检测"),
    ("/cmd_vel\n(Twist)", ""),
    ("Ranger Mini 2.0\n底盘执行", ""),
]

# Draw a simple flow using boxes
box_w = Inches(2.6)
box_h = Inches(1.2)
x_center = Inches(5.3)

# Inputs row
y = Inches(1.7)
_make_rect(slide, Inches(1.5), y, box_w, box_h, fill_color=C_BG_SOFT, line_color=C_ACCENT, line_width=Pt(1.5))
_add_textbox(slide, Inches(1.7), y + Inches(0.25), box_w - Inches(0.4), box_h - Inches(0.3),
             "RGB Camera\n640 x 480\n+ 自然语言指令", font_size=Pt(12), font_color=C_DARK,
             alignment=PP_ALIGN.CENTER, line_spacing=1.4)

# Arrow
_add_textbox(slide, Inches(4.3), y + Inches(0.3), Inches(0.8), Inches(0.5),
             "→", font_size=Pt(24), font_color=C_ACCENT, bold=True, alignment=PP_ALIGN.CENTER)

# VLA engine
_make_rect(slide, Inches(5.0), y, box_w, box_h, fill_color=C_PRIMARY)
_add_textbox(slide, Inches(5.2), y + Inches(0.2), box_w - Inches(0.4), box_h - Inches(0.3),
             "VLA 推理节点\nTensorRT 三引擎\n(视觉FP16/语言INT8/动作FP16)",
             font_size=Pt(11), font_color=C_WHITE, alignment=PP_ALIGN.CENTER, line_spacing=1.4)

# Arrows down
_add_textbox(slide, Inches(6.0), y + Inches(1.3), Inches(0.8), Inches(0.5),
             "↓", font_size=Pt(20), font_color=C_ACCENT, bold=True, alignment=PP_ALIGN.CENTER)

# Output row
y2 = Inches(3.3)
# cmd_vel_raw
_make_rect(slide, Inches(2.5), y2, Inches(2.0), Inches(1.0), fill_color=C_LIGHT, line_color=C_ACCENT, line_width=Pt(1))
_add_textbox(slide, Inches(2.7), y2 + Inches(0.2), Inches(1.6), Inches(0.6),
             "/cmd_vel_raw\n(Twist)", font_size=Pt(11), font_color=C_DARK, alignment=PP_ALIGN.CENTER, line_spacing=1.4)

# Safety layer
_add_textbox(slide, Inches(4.8), y2 + Inches(0.2), Inches(0.6), Inches(0.5),
             "→", font_size=Pt(20), font_color=C_ACCENT, bold=True, alignment=PP_ALIGN.CENTER)

_make_rect(slide, Inches(5.3), y2, Inches(2.6), Inches(1.0), fill_color=C_ORANGE)
_make_rect(slide, Inches(5.3), y2, Inches(2.6), Inches(0.05), fill_color=C_WHITE)  # danger strip indicator
_add_textbox(slide, Inches(5.5), y2 + Inches(0.15), Inches(2.2), Inches(0.7),
             "预测式安全层\n(已有组件，不改代码)\n避障 > 语义",
             font_size=Pt(11), font_color=C_WHITE, alignment=PP_ALIGN.CENTER, line_spacing=1.4)

_add_textbox(slide, Inches(8.2), y2 + Inches(0.25), Inches(0.6), Inches(0.5),
             "→", font_size=Pt(20), font_color=C_ACCENT, bold=True, alignment=PP_ALIGN.CENTER)

# Final output
_make_rect(slide, Inches(8.8), y2, Inches(2.0), Inches(1.0), fill_color=C_BG_SOFT, line_color=C_ACCENT, line_width=Pt(1))
_add_textbox(slide, Inches(9.0), y2 + Inches(0.2), Inches(1.6), Inches(0.6),
             "/cmd_vel\n→ 底盘执行", font_size=Pt(11), font_color=C_DARK, alignment=PP_ALIGN.CENTER, line_spacing=1.4)

# Bottom notes: two modes
y3 = Inches(4.8)
# Two column comparison
_make_rect(slide, Inches(0.7), y3, Inches(5.8), Inches(2.2), fill_color=C_BG_SOFT)
_add_textbox(slide, Inches(1.0), y3 + Inches(0.1), Inches(5.2), Inches(0.4),
             "模式 A：VLA 轻量无地图模式（本项目）", font_size=Pt(14), font_color=C_PRIMARY, bold=True)
add_bullet_frame(slide, Inches(1.0), y3 + Inches(0.6), Inches(5.2), Inches(1.4), [
    "VLA 直接视觉 → 动作，不需要全局地图/SLAM/Nav2",
    "激光仅用于局部避障（1.5s 前瞻，里程计漂移可忽略）",
    "目标：低算力、低延迟、语义理解驱动",
], font_size=Pt(12), line_spacing=1.5)

_make_rect(slide, Inches(6.9), y3, Inches(5.8), Inches(2.2), fill_color=C_BG_SOFT)
_make_rect(slide, Inches(6.9), y3, Inches(0.06), Inches(2.2), fill_color=C_ORANGE)
_add_textbox(slide, Inches(7.3), y3 + Inches(0.1), Inches(5.2), Inches(0.4),
             "模式 B：传统 SLAM + Nav2（对照组）", font_size=Pt(14), font_color=C_GRAY, bold=True)
add_bullet_frame(slide, Inches(7.3), y3 + Inches(0.6), Inches(5.2), Inches(1.4), [
    "Fast-LIO / SLAM Toolbox 建图 + Nav2 全局规划",
    "需显式地图、定位、全局/局部成本地图",
    "算力开销大，作为 VLA 路径的系统验证对照组",
], font_size=Pt(12), line_spacing=1.5, font_color=C_GRAY)

add_bottom_strip(slide)
add_slide_number(slide, 4)

# ═══════════════════════════════════════════════════════════════
# SLIDE 5 — Core Contributions Overview
# ═══════════════════════════════════════════════════════════════
slide = prs.slides.add_slide(prs.slide_layouts[6])
add_section_header(slide, "03 核心贡献总览")
add_slide_title(slide, "三项核心贡献")

contribs = [
    ("主", "1", "TRT 子图拆分 + 混合精度 + 异步调度",
     ["视觉/语言/动作三引擎独立优化",
      "视觉 FP16 + 语言 INT8(实景校准) + 动作 FP16",
      "CUDA stream 异步流水 + OS 级 nice/cgroup 调度"]),
    ("主", "2", "VLA + 预测式安全层的分级控制融合",
     ["语义层(VLA)出主意 → 安全层做把关",
      "不改已有世界模型代码，仅通过 ROS2 topic 对接",
      "避障具有硬优先权，语义指令仅在安全条件下生效"]),
    ("辅", "3", "无地图轻量模式 vs 完整 SLAM+Nav2 的算力对比",
     ["VLA 直接视觉→动作，不需要全局地图",
      "激光仅用于局部避障，大幅降低 GPU/CPU/内存开销",
      "tegrastats 采样，提供定量系统验证"]),
]

y = Inches(1.8)
for label, num, title, bullets in contribs:
    # Left accent bar
    is_main = (label == "主")
    accent_c = C_ACCENT if is_main else C_GRAY
    _make_rect(slide, Inches(0.7), y, Inches(0.06), Inches(2.3), fill_color=accent_c)
    # Number
    _add_textbox(slide, Inches(1.1), y + Inches(0.15), Inches(0.4), Inches(0.4),
                 num, font_size=Pt(22), font_color=accent_c, bold=True, font_name=FONT_EN)
    # Badge
    badge_c = C_PRIMARY if is_main else C_GRAY
    badge = _make_rect(slide, Inches(1.6), y + Inches(0.2), Inches(0.6), Inches(0.35), fill_color=badge_c)
    _add_textbox(slide, Inches(1.6), y + Inches(0.22), Inches(0.6), Inches(0.35),
                 f"主贡献" if is_main else "辅贡献", font_size=Pt(9), font_color=C_WHITE,
                 bold=True, alignment=PP_ALIGN.CENTER)
    # Title
    _add_textbox(slide, Inches(2.4), y + Inches(0.15), Inches(5.0), Inches(0.4),
                 title, font_size=Pt(16), font_color=C_DARK, bold=True)
    # Bullets
    add_bullet_frame(slide, Inches(2.4), y + Inches(0.65), Inches(9.5), Inches(1.6),
                     bullets, font_size=Pt(13), line_spacing=1.5)
    y += Inches(1.85)

# Note
_make_rect(slide, Inches(0.7), Inches(7.05), Inches(11.8), Inches(0.35), fill_color=C_BG_SOFT)
_add_textbox(slide, Inches(1.0), Inches(7.08), Inches(11.0), Inches(0.3),
             "注：微调（LoRA + 动作头）仅作为使能步骤，论文中一两段带过，不 claim ML 算法创新",
             font_size=Pt(10), font_color=C_GRAY)

add_bottom_strip(slide)
add_slide_number(slide, 5)

# ═══════════════════════════════════════════════════════════════
# SLIDE 6 — Innovation 1: TRT Deployment Optimization
# ═══════════════════════════════════════════════════════════════
slide = prs.slides.add_slide(prs.slide_layouts[6])
add_section_header(slide, "04 创新点详解")
add_slide_title(slide, "创新点 1：TRT 部署优化 — 三层递进策略")

# Three layers
layers = [
    ("第一层", "子图拆分",
     "视觉编码器(SigLIP) / 语言编码器(VLM backbone) / 动作头",
     "不同子图对量化敏感度不同，拆开才能逐层配精度",
     C_ACCENT),
    ("第二层", "混合精度分层",
     "视觉 → FP16（敏感）  |  语言 → INT8 + 实景校准（参数量大，容忍度高）  |  动作头 → FP16（参数少，无负担）",
     "INT8 校准不用 ImageNet，用厂区实景 >= 500 帧 RGB — 分布匹配才有低损量化",
     RGBColor(0x24, 0x7A, 0xA0)),
    ("第三层", "异步调度",
     "CUDA stream 上 H2D → 计算 → D2H 流水线 + OS 级 nice / cgroup CPU 隔离",
     "区别于模型自带的「动作块级异步」— 我们做的是引擎级异步 + OS 级调度",
     RGBColor(0x1B, 0x4F, 0x72)),
]

y = Inches(1.8)
for label, name, detail, note, color in layers:
    _make_rect(slide, Inches(0.7), y, Inches(11.8), Inches(1.65), fill_color=C_BG_SOFT)
    _make_rect(slide, Inches(0.7), y, Inches(0.06), Inches(1.65), fill_color=color)
    _add_textbox(slide, Inches(1.2), y + Inches(0.1), Inches(1.5), Inches(0.35),
                 label, font_size=Pt(11), font_color=color, bold=True)
    _add_textbox(slide, Inches(2.6), y + Inches(0.1), Inches(9.5), Inches(0.35),
                 name, font_size=Pt(18), font_color=C_DARK, bold=True)
    _add_textbox(slide, Inches(2.6), y + Inches(0.55), Inches(9.5), Inches(0.5),
                 detail, font_size=Pt(12), font_color=C_DARK, line_spacing=1.3)
    _add_textbox(slide, Inches(2.6), y + Inches(1.1), Inches(9.5), Inches(0.45),
                 f"> {note}", font_size=Pt(11), font_color=C_GRAY, line_spacing=1.3)
    y += Inches(1.8)

add_bottom_strip(slide)
add_slide_number(slide, 6)

# ═══════════════════════════════════════════════════════════════
# SLIDE 7 — Innovation 2: Hierarchical Control Fusion
# ═══════════════════════════════════════════════════════════════
slide = prs.slides.add_slide(prs.slide_layouts[6])
add_section_header(slide, "04 创新点详解")
add_slide_title(slide, "创新点 2：VLA + 安全层分级控制融合")

# Architecture box
_make_rect(slide, Inches(0.7), Inches(1.8), Inches(11.8), Inches(2.3), fill_color=C_BG_SOFT)
_make_rect(slide, Inches(0.7), Inches(1.8), Inches(11.8), Inches(0.05), fill_color=C_ACCENT)

# Layer boxes
layer_data = [
    (Inches(1.2), "语义层\n(VLA 推理)", C_ACCENT, C_WHITE, "理解场景 + 自然语言指令\n生成意图 → /cmd_vel_raw"),
    (Inches(5.5), "安全仲裁\n(Safety Controller)", C_ORANGE, C_WHITE, "障碍检测 + 预测碰撞\n若冲突 → 覆写 /cmd_vel_raw"),
    (Inches(9.8), "执行层\n(Chassis)", C_PRIMARY, C_WHITE, "接收 /cmd_vel\n安全指令最终生效"),
]

for x, title, bg, fg, desc in layer_data:
    _make_rect(slide, x, Inches(2.1), Inches(2.8), Inches(1.1), fill_color=bg)
    _add_textbox(slide, x + Inches(0.2), Inches(2.2), Inches(2.4), Inches(0.5),
                 title, font_size=Pt(14), font_color=fg, bold=True, alignment=PP_ALIGN.CENTER, line_spacing=1.3)
    _add_textbox(slide, x + Inches(0.3), Inches(2.65), Inches(2.2), Inches(0.5),
                 desc, font_size=Pt(9), font_color=fg, alignment=PP_ALIGN.CENTER, line_spacing=1.3)

# Arrows between boxes
for x_arrow in [Inches(4.1), Inches(8.4)]:
    _add_textbox(slide, x_arrow, Inches(2.4), Inches(0.6), Inches(0.5),
                 "→", font_size=Pt(22), font_color=C_ACCENT, bold=True, alignment=PP_ALIGN.CENTER)

# Bottom description
add_bullet_frame(slide, Inches(0.7), Inches(4.5), Inches(11.8), Inches(2.5), [
    "形式化分级关系：语义指令仅在安全条件不触发时生效；避障具有硬优先权",
    "安全层是已有组件（ranger_world_model），本项目不改它一行代码，仅通过 ROS2 topic 对接",
    "两层解耦优势：(a) 语义模型可任意替换（换更大 VLM 主干），安全保证不受影响",
    "                          (b) 安全策略可独立升级（换更优的预测模型），语义层无感知",
    "核心原则：语义出主意、安全做把关 — 「避障 > 语义」是硬保证",
], font_size=Pt(13), line_spacing=1.55)

add_bottom_strip(slide)
add_slide_number(slide, 7)

# ═══════════════════════════════════════════════════════════════
# SLIDE 8 — Innovation 3: No-map vs SLAM
# ═══════════════════════════════════════════════════════════════
slide = prs.slides.add_slide(prs.slide_layouts[6])
add_section_header(slide, "04 创新点详解")
add_slide_title(slide, "创新点 3：无地图轻量模式 vs SLAM+Nav2 算力对比")

# Left: VLA no-map
_make_rect(slide, Inches(0.7), Inches(1.8), Inches(5.7), Inches(4.8), fill_color=C_BG_SOFT)
_make_rect(slide, Inches(0.7), Inches(1.8), Inches(5.7), Inches(0.06), fill_color=C_ACCENT)
_add_textbox(slide, Inches(1.0), Inches(2.1), Inches(5.0), Inches(0.4),
             "VLA 轻量无地图模式", font_size=Pt(18), font_color=C_ACCENT, bold=True)
add_bullet_frame(slide, Inches(1.0), Inches(2.7), Inches(5.0), Inches(3.5), [
    "直接视觉 → 动作映射，端到端推理",
    "不需要：Fast-LIO / SLAM / Nav2 / map_server",
    "不需要：全局地图、定位、全局路径规划",
    "激光仅用于局部避障",
    "  - 只关心前方 1.5s 内的障碍",
    "  - 轮式里程计短距漂移可忽略",
    "预期算力：GPU < 50%，RAM < 5GB",
], font_size=Pt(13), line_spacing=1.5)

# Right: SLAM+Nav2
_make_rect(slide, Inches(6.8), Inches(1.8), Inches(5.7), Inches(4.8), fill_color=C_BG_SOFT)
_make_rect(slide, Inches(6.8), Inches(1.8), Inches(5.7), Inches(0.06), fill_color=C_ORANGE)
_add_textbox(slide, Inches(7.1), Inches(2.1), Inches(5.0), Inches(0.4),
             "传统 SLAM + Nav2", font_size=Pt(18), font_color=C_ORANGE, bold=True)
add_bullet_frame(slide, Inches(7.1), Inches(2.7), Inches(5.0), Inches(3.5), [
    "Fast-LIO / SLAM Toolbox 建图",
    "amcl 定位 + map_server 地图服务",
    "Nav2 全局规划器 + 局部控制器",
    "全局/局部双层成本地图",
    "需维护密集点云地图 + TF 树",
    "预期算力：GPU 70-90%，RAM > 6GB",
], font_size=Pt(13), line_spacing=1.5)

# Comparison table
y_t = Inches(6.75)
cols = ["对比维度", "VLA 轻量模式", "SLAM+Nav2"]
widths = [Inches(2.5), Inches(4.2), Inches(4.2)]
x_positions = [Inches(1.2)]
for w in widths[:-1]:
    x_positions.append(x_positions[-1] + w)

for j, (col, w, xp) in enumerate(zip(cols, widths, x_positions)):
    bg = C_PRIMARY if j == 0 else C_WHITE
    fg = C_WHITE if j == 0 else C_DARK
    _make_rect(slide, xp, y_t, w, Inches(0.35), fill_color=bg if j == 0 else None)
    if j > 0:
        _make_rect(slide, xp, y_t, w, Inches(0.35), fill_color=C_LIGHT)
    _add_textbox(slide, xp + Inches(0.1), y_t + Inches(0.03), w - Inches(0.2), Inches(0.3),
                 col, font_size=Pt(10), font_color=C_WHITE if j == 0 else C_DARK,
                 bold=True, alignment=PP_ALIGN.CENTER)

# Can't do full table in this time, add a note
_add_textbox(slide, Inches(0.7), Inches(7.0), Inches(11.8), Inches(0.3),
             "对比指标：GPU 占用 / CPU 占用 / RAM / 功耗 (tegrastats 采样) — 详细数据见论文第 5 章",
             font_size=Pt(10), font_color=C_GRAY)

add_bottom_strip(slide)
add_slide_number(slide, 8)

# ═══════════════════════════════════════════════════════════════
# SLIDE 9 — Action Space Design
# ═══════════════════════════════════════════════════════════════
slide = prs.slides.add_slide(prs.slide_layouts[6])
add_section_header(slide, "05 动作空间设计")
add_slide_title(slide, "7 类离散意图 + 2 档速度")

# Left: table of intents
intents = [
    ("0", "STOP",       "0",   "0",   "0"),
    ("1", "FORWARD",    "+V",  "0",   "0"),
    ("2", "BACKWARD",   "-V",  "0",   "0"),
    ("3", "F_LEFT",     "+V",  "0",   "+w (钳制)"),
    ("4", "F_RIGHT",    "+V",  "0",   "-w (钳制)"),
    ("5", "SPIN_L",     "0",   "0",   "+w"),
    ("6", "SPIN_R",     "0",   "0",   "-w"),
]

table_headers = ["ID", "意图", "vx", "vy", "wz"]
col_widths_t = [Inches(0.6), Inches(1.8), Inches(1.0), Inches(0.8), Inches(1.8)]
x_start_t = Inches(0.7)
y_start_t = Inches(1.9)

# Draw header
xp = x_start_t
for hdr, cw in zip(table_headers, col_widths_t):
    _make_rect(slide, xp, y_start_t, cw, Inches(0.42), fill_color=C_PRIMARY)
    _add_textbox(slide, xp + Inches(0.05), y_start_t + Inches(0.05), cw - Inches(0.1), Inches(0.32),
                 hdr, font_size=Pt(11), font_color=C_WHITE, bold=True, alignment=PP_ALIGN.CENTER)
    xp += cw

# Draw rows
for i, (rid, intent, vx, vy, wz) in enumerate(intents):
    y_row = y_start_t + Inches(0.42) + Inches(i * 0.42)
    bg = C_LIGHT if i % 2 == 0 else C_WHITE
    xp = x_start_t
    for val, cw in zip([rid, intent, vx, vy, wz], col_widths_t):
        _make_rect(slide, xp, y_row, cw, Inches(0.42), fill_color=bg)
        _add_textbox(slide, xp + Inches(0.05), y_row + Inches(0.05), cw - Inches(0.1), Inches(0.32),
                     val, font_size=Pt(11), font_color=C_DARK, alignment=PP_ALIGN.CENTER, font_name=FONT_EN)
        xp += cw

# Bottom border
_make_rect(slide, x_start_t, y_start_t + Inches(0.42) + Inches(7 * 0.42), sum(col_widths_t), Inches(0.02),
           fill_color=C_PRIMARY)

# Right side: design rationale
_make_rect(slide, Inches(7.3), Inches(1.9), Inches(5.3), Inches(5.0), fill_color=C_BG_SOFT)
_make_rect(slide, Inches(7.3), Inches(1.9), Inches(0.06), Inches(5.0), fill_color=C_ACCENT)

_add_textbox(slide, Inches(7.7), Inches(2.1), Inches(4.5), Inches(0.4),
             "设计原理", font_size=Pt(18), font_color=C_PRIMARY, bold=True)

add_bullet_frame(slide, Inches(7.7), Inches(2.7), Inches(4.5), Inches(4.0), [
    "2 档速度：SLOW (v=0.30, w=0.60)\n   NORMAL (v=0.60, w=1.00)",
    "",
    "为什么离散而非连续：",
    "  - 分类样本效率 >> 回归",
    "  - 50-100 条遥操作即可训练",
    "  - 离散输出 TRT 友好，无",
    "    回归 head 的数值不稳定",
    "",
    "阿克曼弧线 w 钳制：",
    "  - |wz| <= |vx| / 0.4764",
    "  - 防止底盘静默切原地自转",
    "",
    "单一真相源：",
    "  - common/action_space.py",
    "  - intent_to_cmd() 正反映射自洽",
], font_size=Pt(11), line_spacing=1.35)

add_bottom_strip(slide)
add_slide_number(slide, 9)

# ═══════════════════════════════════════════════════════════════
# SLIDE 10 — End-to-end Pipeline Overview
# ═══════════════════════════════════════════════════════════════
slide = prs.slides.add_slide(prs.slide_layouts[6])
add_section_header(slide, "06 端到端流程概述")
add_slide_title(slide, "四阶段流水线：从数据到真机部署")

stages = [
    ("阶段 1", "数据流水线", "PC",
     ["遥操作录制 + 质量监测",
      "四道清洗（黑屏/丢包/碰撞/抖动）",
      "RGB 对齐 10Hz + 标签反解",
      "按 episode 划分 70/15/15"],
     C_ACCENT),
    ("阶段 2", "训练 + ONNX 导出", "PC/服务器",
     ["冻结 SmolVLM2-500M + LoRA(rank=16)",
      "2 层 MLP 动作头训练",
      "混合精度 + 梯度累积",
      "拆分为 3 个独立 ONNX 子图"],
     RGBColor(0x24, 0x7A, 0xA0)),
    ("阶段 3", "TRT 部署", "Jetson",
     ["ONNX → TRT (FP16/INT8/混合)",
      "INT8 实景校准 >= 500 帧",
      "CUDA stream 异步推理",
      "ROS2 节点 8Hz 发布 /cmd_vel_raw"],
     RGBColor(0x1B, 0x4F, 0x72)),
    ("阶段 4", "联调 + 实验", "Jetson+PC",
     ["接入已有安全层，topic 对接",
      "6 条件 benchmark 对比",
      "tegrastats 算力采样",
      "学术格式出图出表"],
     C_PRIMARY),
]

y = Inches(1.8)
for label, name, where, bullets, color in stages:
    _make_rect(slide, Inches(0.7), y, Inches(11.8), Inches(1.25), fill_color=C_BG_SOFT)
    _make_rect(slide, Inches(0.7), y, Inches(0.06), Inches(1.25), fill_color=color)
    # Badge
    _add_textbox(slide, Inches(1.1), y + Inches(0.1), Inches(1.2), Inches(0.35),
                 label, font_size=Pt(14), font_color=color, bold=True)
    _add_textbox(slide, Inches(2.3), y + Inches(0.1), Inches(1.5), Inches(0.35),
                 f"({where})", font_size=Pt(10), font_color=C_GRAY)
    _add_textbox(slide, Inches(3.8), y + Inches(0.1), Inches(4.0), Inches(0.35),
                 name, font_size=Pt(15), font_color=C_DARK, bold=True)
    # Bullets in a row
    bullet_text = "  |  ".join(bullets)
    _add_textbox(slide, Inches(1.1), y + Inches(0.55), Inches(11.0), Inches(0.6),
                 bullet_text, font_size=Pt(11), font_color=C_DARK, line_spacing=1.3)
    y += Inches(1.35)

# Flow arrow at bottom
_add_textbox(slide, Inches(0.7), Inches(7.0), Inches(11.8), Inches(0.3),
             "阶段 1 ──→ 阶段 2 ──→ 阶段 3 ──→ 阶段 4 ──→ 论文撰写（阶段 6）",
             font_size=Pt(11), font_color=C_ACCENT, bold=True, alignment=PP_ALIGN.CENTER)

add_bottom_strip(slide)
add_slide_number(slide, 10)

# ═══════════════════════════════════════════════════════════════
# SLIDE 11 — Module 1: Data Pipeline
# ═══════════════════════════════════════════════════════════════
slide = prs.slides.add_slide(prs.slide_layouts[6])
add_section_header(slide, "06 模块详解")
add_slide_title(slide, "模块 1：数据流水线（阶段 1）")

scripts = [
    ("record_episode.py", "增强版录制：指令注入 + 实时质量监测 + 分段存储 + 元数据"),
    ("clean_data.py", "四道清洗：黑屏过滤 / 激光丢包 / 碰撞检测 / 轨迹抖动"),
    ("align_timestamps.py", "RGB 主轴对齐到 10Hz + latched 指令 + 最近邻匹配"),
    ("convert_dataset.py", "cmd_vel 自动反解标签 + 按 episode 划分 70/15/15 + 统计"),
]

y = Inches(1.8)
for name, desc in scripts:
    _add_textbox(slide, Inches(0.9), y, Inches(3.5), Inches(0.35),
                 name, font_size=Pt(14), font_color=C_ACCENT, bold=True, font_name=FONT_EN)
    _add_textbox(slide, Inches(4.5), y, Inches(7.8), Inches(0.6),
                 desc, font_size=Pt(13), font_color=C_DARK, line_spacing=1.3)
    _make_rect(slide, Inches(0.7), y + Inches(0.5), Inches(11.8), Inches(0.01), fill_color=RGBColor(0xE0, 0xE0, 0xE0))
    y += Inches(0.7)

# Key technique highlight
_make_rect(slide, Inches(0.7), Inches(5.0), Inches(11.8), Inches(1.8), fill_color=C_BG_SOFT)
_make_rect(slide, Inches(0.7), Inches(5.0), Inches(0.06), Inches(1.8), fill_color=C_ACCENT)
_add_textbox(slide, Inches(1.2), Inches(5.2), Inches(5.0), Inches(0.35),
             "核心技巧：零人工标注", font_size=Pt(18), font_color=C_PRIMARY, bold=True)
add_bullet_frame(slide, Inches(1.2), Inches(5.7), Inches(10.5), Inches(0.9), [
    "遥操作录制的是 cmd_vel（连续值），训练需要离散标签",
    "cmd_to_intent() 反向映射自动从 cmd_vel 推导离散意图 + 档位 — 无需任何人工标注",
    "正反映射自洽性由 common/action_space.py 单一真相源保证",
], font_size=Pt(13), line_spacing=1.5)

add_bottom_strip(slide)
add_slide_number(slide, 11)

# ═══════════════════════════════════════════════════════════════
# SLIDE 12 — Module 2: Training & ONNX Export
# ═══════════════════════════════════════════════════════════════
slide = prs.slides.add_slide(prs.slide_layouts[6])
add_section_header(slide, "06 模块详解")
add_slide_title(slide, "模块 2：训练与 ONNX 导出（阶段 2）")

# Left: model structure
_make_rect(slide, Inches(0.7), Inches(1.7), Inches(6.0), Inches(5.2), fill_color=C_BG_SOFT)
_add_textbox(slide, Inches(1.0), Inches(1.9), Inches(5.4), Inches(0.4),
             "模型结构", font_size=Pt(18), font_color=C_PRIMARY, bold=True)

model_parts = [
    "SmolVLM2-500M 主干（冻结）",
    "  └ SigLIP 视觉编码器",
    "  └ Qwen2 语言编码器",
    "LoRA 适配器（rank=16, alpha=32）",
    "  └ 仅插入 attention 线性层",
    "动作头（2 层 MLP）",
    "  └ Linear(512) + GELU",
    "  └ 意图 logits (7) + 档位 logits (2)",
]

add_bullet_frame(slide, Inches(1.0), Inches(2.5), Inches(5.4), Inches(4.0),
                 model_parts, font_size=Pt(12), line_spacing=1.5, bullet_char="")

# Right: training config
_make_rect(slide, Inches(7.1), Inches(1.7), Inches(5.5), Inches(2.5), fill_color=C_BG_SOFT)
_add_textbox(slide, Inches(7.4), Inches(1.9), Inches(5.0), Inches(0.35),
             "训练配置", font_size=Pt(18), font_color=C_PRIMARY, bold=True)
train_config = [
    "精度：bf16 混合精度",
    "Batch：2 × 梯度累积 16 = 等效 32",
    "Epoch：30（早停 patience=5）",
    "优化器：AdamW, lr=1e-4",
    "Loss：CrossEntropy（意图+档位双头）",
]
add_bullet_frame(slide, Inches(7.4), Inches(2.4), Inches(5.0), Inches(1.6),
                 train_config, font_size=Pt(12), line_spacing=1.5)

# Right bottom: ONNX split rationale
_make_rect(slide, Inches(7.1), Inches(4.5), Inches(5.5), Inches(2.4), fill_color=C_BG_SOFT)
_make_rect(slide, Inches(7.1), Inches(4.5), Inches(0.06), Inches(2.4), fill_color=C_ACCENT)
_add_textbox(slide, Inches(7.5), Inches(4.7), Inches(5.0), Inches(0.35),
             "ONNX 三子图拆分原因", font_size=Pt(16), font_color=C_PRIMARY, bold=True)
add_bullet_frame(slide, Inches(7.5), Inches(5.2), Inches(4.8), Inches(1.5), [
    "全模型含动态文本长度，直接导出 ONNX 易失败",
    "拆开后每段静态可控，便于独立 TRT 优化",
    "三引擎：vision_encoder / vlm_encoder / action_head",
], font_size=Pt(12), line_spacing=1.5)

add_bottom_strip(slide)
add_slide_number(slide, 12)

# ═══════════════════════════════════════════════════════════════
# SLIDE 13 — Module 3: TRT Deployment Details
# ═══════════════════════════════════════════════════════════════
slide = prs.slides.add_slide(prs.slide_layouts[6])
add_section_header(slide, "06 模块详解")
add_slide_title(slide, "模块 3：TensorRT 部署详解（阶段 3）")

# Five components
components = [
    ("build_engine.py", "ONNX → TRT 引擎构建",
     ["支持 3 种方案：全 FP16 / 全 INT8 / 混合分层",
      "逐层精度策略配置，最大化精度-速度权衡"]),
    ("calibrator.py", "INT8 熵校准器",
     ["支持通用数据集和实景数据集两种模式",
      "厂区 >= 500 帧 RGB 实景校准，非 ImageNet"]),
    ("async_infer.py", "CUDA Stream 异步推理",
     ["双 stream 流水线：H2D / 计算 / D2H 三阶段重叠",
      "IO 和计算解耦，隐藏数据传输延迟"]),
    ("scheduler.py", "OS 级进程调度",
     ["nice 优先级 + CPU 亲和性绑定",
      "可选 cgroup 配额限制，保障推理实时性"]),
    ("vla_node.py", "ROS2 推理节点",
     ["8Hz 定时推理，订阅 RGB + 指令",
      "发布 /cmd_vel_raw (Twist) + /vla/intent (String)"]),
]

y = Inches(1.7)
for name, desc, bullets in components:
    _add_textbox(slide, Inches(0.9), y, Inches(2.5), Inches(0.35),
                 name, font_size=Pt(12), font_color=C_ACCENT, bold=True, font_name=FONT_EN)
    _add_textbox(slide, Inches(3.5), y, Inches(3.0), Inches(0.35),
                 desc, font_size=Pt(13), font_color=C_DARK, bold=True)
    bl = "  |  ".join(bullets)
    _add_textbox(slide, Inches(3.5), y + Inches(0.35), Inches(9.0), Inches(0.5),
                 bl, font_size=Pt(11), font_color=C_GRAY, line_spacing=1.3)
    _make_rect(slide, Inches(0.7), y + Inches(0.85), Inches(11.8), Inches(0.01),
               fill_color=RGBColor(0xE0, 0xE0, 0xE0))
    y += Inches(0.95)

add_bottom_strip(slide)
add_slide_number(slide, 13)

# ═══════════════════════════════════════════════════════════════
# SLIDE 14 — Module 4: Experiment Design
# ═══════════════════════════════════════════════════════════════
slide = prs.slides.add_slide(prs.slide_layouts[6])
add_section_header(slide, "07 实验设计")
add_slide_title(slide, "模块 4：实验设计与评估")

# Left: 6 conditions
_make_rect(slide, Inches(0.7), Inches(1.7), Inches(5.8), Inches(3.5), fill_color=C_BG_SOFT)
_add_textbox(slide, Inches(1.0), Inches(1.9), Inches(5.2), Inches(0.4),
             "6 组对比条件", font_size=Pt(18), font_color=C_PRIMARY, bold=True)

conditions = [
    "C1: PyTorch (bf16, 基准)",
    "C2: ONNX Runtime",
    "C3: TRT FP16",
    "C4: TRT INT8 (通用校准集)",
    "C5: TRT INT8 (厂区实景校准)",
    "C6: TRT 混合精度 + 异步调度（最终方案）",
]
add_bullet_frame(slide, Inches(1.0), Inches(2.5), Inches(5.2), Inches(2.5),
                 conditions, font_size=Pt(13), line_spacing=1.7)

# Right: metrics
_make_rect(slide, Inches(6.9), Inches(1.7), Inches(5.7), Inches(3.5), fill_color=C_BG_SOFT)
_add_textbox(slide, Inches(7.2), Inches(1.9), Inches(5.0), Inches(0.4),
             "评估指标", font_size=Pt(18), font_color=C_PRIMARY, bold=True)

metrics = [
    "延迟：平均 / 最大 / P99 / 抖动 std",
    "吞吐：FPS（目标 >= 5Hz，实际 8Hz）",
    "资源：GPU 占用 / RAM / CPU",
    "功耗：tegrastats 采样",
    "精度：意图分类准确率",
    "（仅在准确率无显著下降前提下对比速度）",
]
add_bullet_frame(slide, Inches(7.2), Inches(2.5), Inches(5.2), Inches(2.5),
                 metrics, font_size=Pt(13), line_spacing=1.6)

# Bottom: ablation studies
_make_rect(slide, Inches(0.7), Inches(5.5), Inches(11.8), Inches(1.5), fill_color=C_BG_SOFT)
_make_rect(slide, Inches(0.7), Inches(5.5), Inches(0.06), Inches(1.5), fill_color=C_ACCENT)
_add_textbox(slide, Inches(1.2), Inches(5.7), Inches(3.0), Inches(0.35),
             "4 组消融实验", font_size=Pt(18), font_color=C_PRIMARY, bold=True)

ablation_text = (
    "A1: 通用校准 vs 实景校准（验证分布匹配价值）   |   "
    "A2: 全 INT8 vs 混合精度（逐层精度策略的必要性）   |   "
    "A3: 同步 vs 异步+调度（引擎级异步的收益）   |   "
    "A4: VLA 轻量 vs SLAM+Nav2（系统级算力对比）"
)
_add_textbox(slide, Inches(1.2), Inches(6.2), Inches(10.8), Inches(0.7),
             ablation_text, font_size=Pt(12), font_color=C_DARK, line_spacing=1.6)

add_bottom_strip(slide)
add_slide_number(slide, 14)

# ═══════════════════════════════════════════════════════════════
# SLIDE 15 — Visualization & Integration
# ═══════════════════════════════════════════════════════════════
slide = prs.slides.add_slide(prs.slide_layouts[6])
add_section_header(slide, "07 可视化与联调")
add_slide_title(slide, "模块 5：RViz 可视化与真机联调")

# Left column
_make_rect(slide, Inches(0.7), Inches(1.7), Inches(5.8), Inches(5.2), fill_color=C_BG_SOFT)
_add_textbox(slide, Inches(1.0), Inches(1.9), Inches(5.2), Inches(0.4),
             "RViz 可视化配置", font_size=Pt(18), font_color=C_PRIMARY, bold=True)
add_bullet_frame(slide, Inches(1.0), Inches(2.5), Inches(5.2), Inches(4.0), [
    "TF 树：base_link → camera_link",
    "Mid360 PointCloud2 实时点云",
    "RGB 图像叠加（camera/color/image_raw）",
    "机器人轨迹 path 显示",
    "/vla/intent 文本状态（当前意图+档位）",
    "/cmd_vel_raw 与 /cmd_vel 双箭头对比",
    "安全层介入时高亮提示",
], font_size=Pt(13), line_spacing=1.7)

# Right column
_make_rect(slide, Inches(6.9), Inches(1.7), Inches(5.7), Inches(5.2), fill_color=C_BG_SOFT)
_make_rect(slide, Inches(6.9), Inches(1.7), Inches(0.06), Inches(5.2), fill_color=C_ACCENT)
_add_textbox(slide, Inches(7.3), Inches(1.9), Inches(5.0), Inches(0.4),
             "Launch 与通信", font_size=Pt(18), font_color=C_PRIMARY, bold=True)
add_bullet_frame(slide, Inches(7.3), Inches(2.5), Inches(5.0), Inches(4.0), [
    "两套 launch 文件：",
    "  - vla_realrobot.launch.py：真机轻量模式",
    "     仅启动 VLA + 安全层 + RViz",
    "  - vla_replay.launch.py：bag 回放模式",
    "     离线数据驱动，用于调试和基线对比",
    "",
    "跨机 DDS 通信：",
    "  - PC 远程订阅 Jetson 话题",
    "  - 无需额外 VPN/MQTT，ROS2 DDS 原生支持",
    "",
    "安全约定：",
    "  - 采集时关闭安全层，避免干预",
    "  - VLA 发布 /cmd_vel_raw 而非 /cmd_vel",
], font_size=Pt(12), line_spacing=1.5)

add_bottom_strip(slide)
add_slide_number(slide, 15)

# ═══════════════════════════════════════════════════════════════
# SLIDE 16 — Key Design Decisions
# ═══════════════════════════════════════════════════════════════
slide = prs.slides.add_slide(prs.slide_layouts[6])
add_section_header(slide, "08 关键设计决策")
add_slide_title(slide, "四个核心设计决策及其理由")

decisions = [
    ("为什么离散意图而非连续回归？",
     "小样本效率：分类 head 仅需 50-100 条遥操作数据即可训练，回归需数千条。" +
     " TRT 友好：离散 Softmax 无回归 head 的数值不稳定问题。7 类 + 2 档已覆盖导航核心需求。"),
    ("为什么三引擎拆分？",
     "逐层精度敏感度不同：视觉编码器对量化敏感（FP16 保留），语言模型参数大容忍度高（INT8），" +
     "动作头参数少（FP16 无负担）。拆分后可按需独立优化、独立更新。"),
    ("为什么实景校准而非 ImageNet？",
     "厂区环境（货架/箱体/地面纹理/光照）与 ImageNet 自然图像视觉分布差异大。" +
     "INT8 量化校准集分布越接近推理分布，精度损失越低。>=500 帧真机 RGB 校准。"),
    ("为什么无地图模式？",
     "为了证明 VLA 的独特价值——端到端视觉语义理解替代了传统建图+定位+全局规划栈。" +
     "若仍用 Nav2，VLA 就退化为「语音前端 + Nav2」，失去系统级创新意义。"),
]

y = Inches(1.8)
for q, a in decisions:
    _make_rect(slide, Inches(0.7), y, Inches(11.8), Inches(1.25), fill_color=C_BG_SOFT)
    _make_rect(slide, Inches(0.7), y, Inches(0.06), Inches(1.25), fill_color=C_ACCENT)
    _add_textbox(slide, Inches(1.2), y + Inches(0.08), Inches(11.0), Inches(0.4),
                 q, font_size=Pt(15), font_color=C_PRIMARY, bold=True)
    _add_textbox(slide, Inches(1.2), y + Inches(0.52), Inches(11.0), Inches(0.7),
                 a, font_size=Pt(11), font_color=C_DARK, line_spacing=1.4)
    y += Inches(1.35)

add_bottom_strip(slide)
add_slide_number(slide, 16)

# ═══════════════════════════════════════════════════════════════
# SLIDE 17 — Current Progress & Plan
# ═══════════════════════════════════════════════════════════════
slide = prs.slides.add_slide(prs.slide_layouts[6])
add_section_header(slide, "09 当前进展与计划")
add_slide_title(slide, "当前进展与后续计划")

# Completed
_make_rect(slide, Inches(0.7), Inches(1.7), Inches(5.8), Inches(3.0), fill_color=C_BG_SOFT)
_add_textbox(slide, Inches(1.0), Inches(1.9), Inches(5.2), Inches(0.4),
             "已完成", font_size=Pt(18), font_color=RGBColor(0x27, 0xAE, 0x60), bold=True)
add_bullet_frame(slide, Inches(1.0), Inches(2.5), Inches(5.2), Inches(2.0), [
    "全部代码脚手架（19 个 .py 文件，~2200 行）",
    "文档体系：master plan + 决策日志 + 接口契约",
    "动作空间设计 + 接口定义 + ROS2 话题契约",
    "目录结构、模块划分、阶段规划",
], font_size=Pt(13), line_spacing=1.7, bullet_char="✓")

# In progress / TODO
_make_rect(slide, Inches(6.9), Inches(1.7), Inches(5.7), Inches(3.0), fill_color=C_BG_SOFT)
_make_rect(slide, Inches(6.9), Inches(1.7), Inches(0.06), Inches(3.0), fill_color=C_ORANGE)
_add_textbox(slide, Inches(7.3), Inches(1.9), Inches(5.0), Inches(0.4),
             "待完成", font_size=Pt(18), font_color=C_ORANGE, bold=True)
add_bullet_frame(slide, Inches(7.3), Inches(2.5), Inches(5.0), Inches(2.0), [
    "按 SmolVLM2 实际接口填 TODO[adapt]",
    "厂区遥操作数据采集",
    "训练 + ONNX 导出 + TRT 部署",
    "6 条件 benchmark + 4 组消融实验",
    "论文撰写（阶段 6）",
], font_size=Pt(13), line_spacing=1.7, bullet_char="○")

# Timeline
_make_rect(slide, Inches(0.7), Inches(5.1), Inches(11.8), Inches(2.0), fill_color=C_BG_SOFT)
_add_textbox(slide, Inches(1.0), Inches(5.25), Inches(5.0), Inches(0.35),
             "时间线规划", font_size=Pt(16), font_color=C_PRIMARY, bold=True)

# Simple timeline
phases = [("数据采集", "2周"), ("训练+导出", "2周"), ("TRT部署", "3周"), ("联调+实验", "3周"), ("论文撰写", "4周")]
x_base = Inches(1.0)
for i, (name, dur) in enumerate(phases):
    x = x_base + Inches(i * 2.3)
    _make_rect(slide, x, Inches(5.8), Inches(2.0), Inches(0.5), fill_color=C_ACCENT)
    _add_textbox(slide, x + Inches(0.1), Inches(5.85), Inches(1.8), Inches(0.35),
                 f"{name}\n({dur})", font_size=Pt(11), font_color=C_WHITE, bold=True,
                 alignment=PP_ALIGN.CENTER, line_spacing=1.3)
    if i < len(phases) - 1:
        _add_textbox(slide, x + Inches(2.0), Inches(5.9), Inches(0.3), Inches(0.3),
                     "→", font_size=Pt(14), font_color=C_GRAY, bold=True, alignment=PP_ALIGN.CENTER)

_add_textbox(slide, Inches(1.0), Inches(6.5), Inches(11.0), Inches(0.4),
             "预计总周期：~14 周（含论文撰写），与硕士论文进度对齐",
             font_size=Pt(11), font_color=C_GRAY)

add_bottom_strip(slide)
add_slide_number(slide, 17)

# ═══════════════════════════════════════════════════════════════
# SLIDE 18 — Summary & Outlook
# ═══════════════════════════════════════════════════════════════
slide = prs.slides.add_slide(prs.slide_layouts[6])
add_section_header(slide, "10 总结与展望")
add_slide_title(slide, "总结与致谢")

# Summary box
_make_rect(slide, Inches(0.7), Inches(1.7), Inches(11.8), Inches(3.2), fill_color=C_BG_SOFT)
_make_rect(slide, Inches(0.7), Inches(1.7), Inches(0.06), Inches(3.2), fill_color=C_ACCENT)

_add_textbox(slide, Inches(1.2), Inches(1.9), Inches(5.0), Inches(0.4),
             "核心贡献回顾", font_size=Pt(20), font_color=C_PRIMARY, bold=True)

summary_points = [
    ("1. TRT 部署优化（主）", "三引擎拆分 + 混合精度分层 + 引擎级异步调度，将 VLM 部署到 67 TOPS 边缘芯片"),
    ("2. 分级控制融合（主）", "VLA 语义层 + 预测式安全层解耦对接，避障硬优先于语义，不改已有代码"),
    ("3. 系统验证（辅）", "无地图轻量模式 vs SLAM+Nav2 定量算力对比，验证 VLA 独特价值"),
]

y = Inches(2.5)
for title, desc in summary_points:
    _add_textbox(slide, Inches(1.2), y, Inches(3.0), Inches(0.35),
                 title, font_size=Pt(14), font_color=C_ACCENT, bold=True)
    _add_textbox(slide, Inches(4.3), y, Inches(7.8), Inches(0.5),
                 desc, font_size=Pt(12), font_color=C_DARK, line_spacing=1.3)
    y += Inches(0.55)

# Future directions
_make_rect(slide, Inches(0.7), Inches(5.2), Inches(11.8), Inches(1.8), fill_color=C_BG_SOFT)
_add_textbox(slide, Inches(1.0), Inches(5.4), Inches(4.0), Inches(0.35),
             "未来方向", font_size=Pt(16), font_color=C_PRIMARY, bold=True)
add_bullet_frame(slide, Inches(1.0), Inches(5.9), Inches(5.5), Inches(1.0), [
    "更多意图：平移（LEFT/RIGHT）提升操控灵活性",
    "更大 VLM 主干：当前 500M → 未来可换 1B/3B（TRT 支持）",
    "多机器人协同：VLA + 安全层的多 agent 扩展",
], font_size=Pt(13), line_spacing=1.5)

# Q&A
_make_rect(slide, Inches(7.5), Inches(5.2), Inches(5.0), Inches(1.8), fill_color=C_PRIMARY)
_add_textbox(slide, Inches(7.8), Inches(5.5), Inches(4.4), Inches(0.5),
             "谢谢！Q & A", font_size=Pt(28), font_color=C_WHITE, bold=True, alignment=PP_ALIGN.CENTER)
_add_textbox(slide, Inches(7.8), Inches(6.2), Inches(4.4), Inches(0.5),
             "欢迎提问与交流", font_size=Pt(14), font_color=C_LIGHT, alignment=PP_ALIGN.CENTER)

add_bottom_strip(slide)
add_slide_number(slide, 18)

# ── Save ─────────────────────────────────────────────────────
output_path = "/home/zbx/vla_edge_system/docs/thesis_defense.pptx"
prs.save(output_path)
print(f"PPTX saved to: {output_path}")
print(f"Slide count: {len(prs.slides)}")
