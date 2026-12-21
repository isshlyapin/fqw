"""Generate a concise 10-slide presentation (both native PPTX and standalone HTML5).

Outputs:
- docs/presentation.pptx  (16:9 widescreen, editable in Keynote / PowerPoint / Google Slides)
- docs/presentation.html  (single-file interactive deck with embedded images & 16:9 print CSS)
"""

from __future__ import annotations

import base64
import io
from pathlib import Path
from typing import List, Tuple

from PIL import Image
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Inches, Pt

# ---------------------------------------------------------------------------
# Color Palette (Academic Navy & Clean Engineering Slate)
# ---------------------------------------------------------------------------
NAVY = RGBColor(0x0F, 0x27, 0x44)
BLUE = RGBColor(0x1E, 0x64, 0xB5)
CYAN = RGBColor(0x0E, 0xA5, 0xE9)
TEAL = RGBColor(0x0F, 0x76, 0x6E)
AMBER = RGBColor(0xD9, 0x77, 0x06)
RED = RGBColor(0xDC, 0x26, 0x26)
DARK = RGBColor(0x1E, 0x29, 0x3B)
MUTED = RGBColor(0x47, 0x55, 0x69)
LIGHT_BG = RGBColor(0xF8, 0xFA, 0xFC)
CARD_BG = RGBColor(0xF1, 0xF5, 0xF9)
BORDER = RGBColor(0xCB, 0xD5, 0xE1)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)
ROW_ALT = RGBColor(0xF1, 0xF5, 0xF9)
ROW_HI = RGBColor(0xE0, 0xF2, 0xFE)

FONT_NAME = "Helvetica Neue"


# ---------------------------------------------------------------------------
# PPTX Helper Primitives
# ---------------------------------------------------------------------------
def _set_slide_bg(slide, color: RGBColor) -> None:
    bg = slide.background
    fill = bg.fill
    fill.solid()
    fill.fore_color.rgb = color


def _add_rect(
    slide,
    left: float,
    top: float,
    width: float,
    height: float,
    fill_color: RGBColor,
    line_color: RGBColor | None = None,
    line_pt: float = 0.75,
    rounded: bool = False,
):
    shape_type = MSO_SHAPE.ROUNDED_RECTANGLE if rounded else MSO_SHAPE.RECTANGLE
    shape = slide.shapes.add_shape(
        shape_type, Inches(left), Inches(top), Inches(width), Inches(height)
    )
    shape.fill.solid()
    shape.fill.fore_color.rgb = fill_color
    if line_color is not None:
        shape.line.color.rgb = line_color
        shape.line.width = Pt(line_pt)
    else:
        shape.line.fill.background()
    if rounded and hasattr(shape, "adjustments") and len(shape.adjustments) > 0:
        shape.adjustments[0] = 0.06
    return shape


def _add_textbox(
    slide,
    left: float,
    top: float,
    width: float,
    height: float,
    text: str = "",
    font_size: float = 14,
    bold: bool = False,
    color: RGBColor = DARK,
    align=PP_ALIGN.LEFT,
    valign=MSO_ANCHOR.TOP,
):
    tb = slide.shapes.add_textbox(Inches(left), Inches(top), Inches(width), Inches(height))
    tf = tb.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = valign
    tf.margin_left = Inches(0.04)
    tf.margin_right = Inches(0.04)
    tf.margin_top = Inches(0.02)
    tf.margin_bottom = Inches(0.02)
    if text:
        p = tf.paragraphs[0]
        p.alignment = align
        run = p.add_run()
        run.text = text
        run.font.name = FONT_NAME
        run.font.size = Pt(font_size)
        run.font.bold = bold
        run.font.color.rgb = color
    return tb


def _add_bullets(
    slide,
    left: float,
    top: float,
    width: float,
    height: float,
    items: List[Tuple[str, str]],
    font_size: float = 13.0,
    space_after: float = 7.0,
    bullet_color: RGBColor = BLUE,
    text_color: RGBColor = DARK,
):
    tb = slide.shapes.add_textbox(Inches(left), Inches(top), Inches(width), Inches(height))
    tf = tb.text_frame
    tf.word_wrap = True
    tf.margin_left = Inches(0.04)
    tf.margin_right = Inches(0.04)
    tf.margin_top = Inches(0.02)
    tf.margin_bottom = Inches(0.02)

    for idx, (lead, body) in enumerate(items):
        p = tf.paragraphs[0] if idx == 0 else tf.add_paragraph()
        p.space_after = Pt(space_after)
        p.line_spacing = 1.18

        r_bul = p.add_run()
        r_bul.text = "▪  "
        r_bul.font.name = FONT_NAME
        r_bul.font.size = Pt(font_size)
        r_bul.font.bold = True
        r_bul.font.color.rgb = bullet_color

        if lead:
            r_lead = p.add_run()
            r_lead.text = lead + " "
            r_lead.font.name = FONT_NAME
            r_lead.font.size = Pt(font_size)
            r_lead.font.bold = True
            r_lead.font.color.rgb = DARK

        r_body = p.add_run()
        r_body.text = body
        r_body.font.name = FONT_NAME
        r_body.font.size = Pt(font_size)
        r_body.font.bold = False
        r_body.font.color.rgb = text_color
    return tb


def _add_header_footer(slide, section: str, title: str, slide_num: int, total: int = 10) -> None:
    _set_slide_bg(slide, WHITE)
    # Top accent bar
    _add_rect(slide, 0, 0, 13.333, 0.08, NAVY)
    _add_rect(slide, 0, 0, 3.2, 0.08, BLUE)
    # Section tag
    _add_textbox(slide, 0.55, 0.20, 8.0, 0.25, section.upper(), font_size=10, bold=True, color=BLUE)
    # Slide title
    _add_textbox(slide, 0.55, 0.43, 12.2, 0.52, title, font_size=23, bold=True, color=NAVY)
    # Subtle divider
    _add_rect(slide, 0.55, 1.00, 12.23, 0.015, BORDER)
    # Footer
    _add_rect(slide, 0.55, 7.12, 12.23, 0.01, BORDER)
    _add_textbox(
        slide,
        0.55,
        7.17,
        9.5,
        0.25,
        "ВКР бакалавриата  •  Сравнительный анализ методов многообъектного отслеживания людей в видеопотоке",
        font_size=9,
        color=MUTED,
    )
    _add_textbox(
        slide,
        11.8,
        7.17,
        0.98,
        0.25,
        f"{slide_num} / {total}",
        font_size=9.5,
        bold=True,
        color=NAVY,
        align=PP_ALIGN.RIGHT,
    )


def _add_picture_fit(slide, img_path: Path, left: float, top: float, max_w: float, max_h: float):
    """Place an image inside (left, top, max_w, max_h) preserving exact aspect ratio."""
    with Image.open(img_path) as im:
        iw, ih = im.size
    ratio = iw / ih
    box_ratio = max_w / max_h
    if ratio > box_ratio:
        w = max_w
        h = max_w / ratio
        x = left
        y = top + (max_h - h) / 2.0
    else:
        h = max_h
        w = max_h * ratio
        x = left + (max_w - w) / 2.0
        y = top
    return slide.shapes.add_picture(str(img_path), Inches(x), Inches(y), width=Inches(w), height=Inches(h))


def _add_card(
    slide,
    left: float,
    top: float,
    width: float,
    height: float,
    accent: RGBColor,
    title: str,
    body_items: List[Tuple[str, str]] | None = None,
    body_text: str | None = None,
    title_size: float = 13.5,
    body_size: float = 11.8,
):
    _add_rect(slide, left, top, width, height, LIGHT_BG, line_color=BORDER, line_pt=0.75, rounded=True)
    _add_rect(slide, left, top + 0.08, 0.07, height - 0.16, accent)
    _add_textbox(slide, left + 0.18, top + 0.10, width - 0.28, 0.34, title, font_size=title_size, bold=True, color=NAVY)
    if body_items:
        _add_bullets(
            slide,
            left + 0.18,
            top + 0.44,
            width - 0.28,
            height - 0.52,
            body_items,
            font_size=body_size,
            space_after=5.0,
            bullet_color=accent,
        )
    elif body_text:
        _add_textbox(
            slide,
            left + 0.18,
            top + 0.44,
            width - 0.28,
            height - 0.52,
            body_text,
            font_size=body_size,
            color=DARK,
        )


def _add_styled_table(
    slide,
    left: float,
    top: float,
    width: float,
    height: float,
    headers: List[str],
    rows: List[List[str]],
    col_widths: List[float],
    font_size: float = 10.5,
    highlight_rows: set[int] | None = None,
    bold_cells: set[Tuple[int, int]] | None = None,
):
    n_rows = len(rows) + 1
    n_cols = len(headers)
    table_shape = slide.shapes.add_table(n_rows, n_cols, Inches(left), Inches(top), Inches(width), Inches(height))
    table = table_shape.table

    for c_idx, cw in enumerate(col_widths):
        table.columns[c_idx].width = Inches(cw)

    row_h = Inches(height / n_rows)
    for r_idx in range(n_rows):
        table.rows[r_idx].height = row_h

    # Header row
    for c_idx, h_text in enumerate(headers):
        cell = table.cell(0, c_idx)
        cell.fill.solid()
        cell.fill.fore_color.rgb = NAVY
        cell.vertical_anchor = MSO_ANCHOR.MIDDLE
        cell.margin_top = Inches(0.025)
        cell.margin_bottom = Inches(0.025)
        cell.margin_left = Inches(0.06)
        cell.margin_right = Inches(0.06)
        p = cell.text_frame.paragraphs[0]
        p.alignment = PP_ALIGN.LEFT if c_idx == 0 else PP_ALIGN.CENTER
        r = p.add_run()
        r.text = h_text
        r.font.name = FONT_NAME
        r.font.size = Pt(font_size)
        r.font.bold = True
        r.font.color.rgb = WHITE

    # Data rows
    for r_idx, row in enumerate(rows):
        is_hi = highlight_rows is not None and r_idx in highlight_rows
        bg_col = ROW_HI if is_hi else (WHITE if r_idx % 2 == 0 else ROW_ALT)
        for c_idx, val in enumerate(row):
            cell = table.cell(r_idx + 1, c_idx)
            cell.fill.solid()
            cell.fill.fore_color.rgb = bg_col
            cell.vertical_anchor = MSO_ANCHOR.MIDDLE
            cell.margin_top = Inches(0.02)
            cell.margin_bottom = Inches(0.02)
            cell.margin_left = Inches(0.06)
            cell.margin_right = Inches(0.06)
            p = cell.text_frame.paragraphs[0]
            p.alignment = PP_ALIGN.LEFT if c_idx in (0, len(headers) - 1) and len(val) > 12 else (PP_ALIGN.LEFT if c_idx == 0 else PP_ALIGN.CENTER)
            r = p.add_run()
            r.text = val
            r.font.name = FONT_NAME
            r.font.size = Pt(font_size)
            is_cell_bold = (c_idx == 0) or (bold_cells is not None and (r_idx, c_idx) in bold_cells)
            r.font.bold = is_cell_bold
            r.font.color.rgb = NAVY if (bold_cells and (r_idx, c_idx) in bold_cells) else DARK


# ---------------------------------------------------------------------------
# Build Native 16:9 PPTX
# ---------------------------------------------------------------------------
def build_pptx(fig_dir: Path, out_path: Path) -> None:
    prs = Presentation()
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)
    blank = prs.slide_layouts[6]

    # ===================================================================
    # Slide 1: Title Slide
    # ===================================================================
    s1 = prs.slides.add_slide(blank)
    _set_slide_bg(s1, NAVY)
    # Decorative geometric strips
    _add_rect(s1, 0, 0, 0.28, 7.5, BLUE)
    _add_rect(s1, 0.28, 0, 0.08, 7.5, CYAN)
    _add_rect(s1, 0.95, 1.15, 2.5, 0.06, CYAN)

    _add_textbox(
        s1, 0.95, 1.38, 10.8, 0.35,
        "ВЫПУСКНАЯ КВАЛИФИКАЦИОННАЯ РАБОТА БАКАЛАВРИАТА  •  ПРОМЕЖУТОЧНАЯ ПРОРАБОТКА",
        font_size=11.5, bold=True, color=CYAN,
    )
    _add_textbox(
        s1, 0.95, 1.90, 11.4, 1.75,
        "Сравнительный анализ методов многообъектного отслеживания людей в видеопотоке",
        font_size=34, bold=True, color=WHITE,
    )
    _add_textbox(
        s1, 0.95, 3.68, 10.6, 0.85,
        "Протокол честного тестирования, обзор современных алгоритмов и пилотный бенчмарк для сценариев систем видеонаблюдения",
        font_size=17, color=RGBColor(0xCB, 0xD5, 0xE1),
    )

    # 4 scope badges at bottom
    pills = [
        ("8 трекеров", "SORT → BoostTrack (2016–2024)"),
        ("MOT17 half-val", "3 контрастные CCTV-сцены (1 238 кадров)"),
        ("Единый детектор", "YOLOv8s / YOLOv8n + кэш детекций"),
        ("Стресс-тесты", "FPS 30→5 к/с • лёгкий детектор • N людей"),
    ]
    for idx, (k, v) in enumerate(pills):
        px = 0.95 + idx * 2.95
        _add_rect(s1, px, 4.95, 2.75, 1.05, RGBColor(0x16, 0x35, 0x5C), line_color=BLUE, line_pt=1.0, rounded=True)
        _add_textbox(s1, px + 0.14, 5.06, 2.48, 0.34, k, font_size=15, bold=True, color=CYAN)
        _add_textbox(s1, px + 0.14, 5.42, 2.48, 0.50, v, font_size=10.5, color=RGBColor(0xE2, 0xE8, 0xF0))

    _add_textbox(
        s1, 0.95, 6.50, 11.5, 0.45,
        "Исполнитель: Шляпин Илья Семенович   |   Научный руководитель: Щаников Сергей Андреевич   |   2026",
        font_size=11.5, color=RGBColor(0x94, 0xA3, 0xB8),
    )

    # ===================================================================
    # Slide 2: Motivation, Goal & Research Questions
    # ===================================================================
    s2 = prs.slides.add_slide(blank)
    _add_header_footer(s2, "1. Постановка задачи", "Актуальность, цель и исследовательские вопросы", 2)

    _add_card(
        s2, 0.55, 1.25, 5.85, 2.80, AMBER,
        "Почему недостаточно табличных цифр из статей?",
        body_items=[
            ("Разные детекторы:", "в оригинальных работах качество на 70–80% задаётся детектором (YOLOX vs Faster R-CNN), что скрывает вклад самого трекера."),
            ("Устаревшие метрики:", "MOTA смещена в сторону детекции и слабо отражает качество удержания ID."),
            ("Разрыв с практикой CCTV:", "стандартные 30 FPS-бенчмарки не проверяют экономичные потоки 5–15 к/с и рост задержки в толпе."),
        ],
        body_size=12.0,
    )

    _add_card(
        s2, 0.55, 4.25, 5.85, 2.65, BLUE,
        "Специфика видеонаблюдения и цель ВКР",
        body_items=[
            ("Условия CCTV:", "статические камеры сверху и подвижные камеры, плотные толпы, частые перекрытия, схожая одежда, ограниченный бюджет вычислений."),
            ("Цель работы:", "провести методологически корректное сравнение современных методов MOT и выработать практические рекомендации по выбору алгоритма под условия съёмки."),
        ],
        body_size=12.0,
    )

    _add_card(
        s2, 6.68, 1.25, 6.10, 5.65, TEAL,
        "Исследовательские вопросы (RQ1–RQ5)",
        body_items=[
            ("RQ1 (ReID и CMC):", "когда нейросетевой ReID и компенсация движения камеры (CMC) реально улучшают HOTA/AssA, а когда лишь обрушивают FPS?"),
            ("RQ2 (Перекрытия и ракурс):", "как меняются AssA и IDSW при переходе от статичной CCTV-камеры к крупному плану с перекрытиями и подвижной камере?"),
            ("RQ3 (Низкий FPS потока):", "какие трекеры устойчивы к прореживанию кадров 30 → 15 → 10 → 5 к/с?"),
            ("RQ4 (Чувствительность к детектору):", "как переход на лёгкий детектор (YOLOv8n vs YOLOv8s) меняет рейтинг методов?"),
            ("RQ5 (Парето-фронт):", "какие алгоритмы оптимальны по балансу «качество ассоциации — скорость» для типовых сценариев видеонаблюдения?"),
        ],
        body_size=12.2,
    )

    # ===================================================================
    # Slide 3: Taxonomy & Selected Methods
    # ===================================================================
    s3 = prs.slides.add_slide(blank)
    _add_header_footer(s3, "2. Обзор методов", "Таксономия MOT и выборка из 8 трекеров для бенчмарка", 3)

    # 3 paradigm pills across top
    paradigms = [
        ("Tracking-by-Detection (TbD)", "Детектор + независимый трекер. Основной фокус ВКР: модульность, реальное время, лёгкая замена детектора.", BLUE),
        ("Joint Detection & Embedding (JDE)", "Единая сеть для боксов и ReID (FairMOT). Меньше overhead на кропы, но сложнее баланс обучения.", AMBER),
        ("End-to-End Transformers", "Track queries между кадрами (TrackFormer, MOTRv2). Сильны на нелинейных сценах, требовательны к GPU.", TEAL),
    ]
    for idx, (pt, pb, col) in enumerate(paradigms):
        _add_card(s3, 0.55 + idx * 4.18, 1.20, 3.92, 1.42, col, pt, body_text=pb, title_size=12.5, body_size=10.8)

    _add_textbox(s3, 0.55, 2.75, 12.2, 0.32, "Исследуемая выборка (эволюция Tracking-by-Detection 2016–2024 гг., единый стек):", font_size=12.5, bold=True, color=NAVY)

    headers_m = ["Метод", "Год", "Модель движения", "CMC", "ReID", "Ключевая инженерная идея"]
    rows_m = [
        ["SORT", "2016", "Kalman Filter (const vel.)", "Нет", "Нет", "Классический бейзлайн: KF + IoU + венгерский алгоритм"],
        ["ByteTrack", "2022", "Kalman Filter", "Нет", "Нет", "Двухэтапная ассоциация: high-score + low-score боксы при окклюзиях"],
        ["OC-SORT", "2023", "Observation-Centric KF", "Нет", "Нет", "Устойчивость к нелинейному движению и дрейфу KF (ORU, OCM, OCR)"],
        ["BoT-SORT (no ReID)", "2022", "Уточнённый KF (w, h)", "SOF", "Нет", "Абляция: выделяет чистый вклад компенсации движения камеры (CMC)"],
        ["BoT-SORT (+ReID)", "2022", "Уточнённый KF (w, h)", "SOF", "OSNet", "Комбинация ByteTrack + глобальная CMC + ReID-эмбеддинги"],
        ["Deep OC-SORT", "2023", "Observation-Centric KF", "SOF", "OSNet", "Адаптивное взвешивание ReID по уверенности детекции + динамика внешности"],
        ["StrongSORT", "2023", "NSA Kalman Filter", "ECC", "OSNet", "Развитие DeepSORT: EMA-признаки, адаптивный шум KF, ECC-выравнивание"],
        ["BoostTrack", "2024", "KF + бустинг уверен.", "ECC", "OSNet", "DLO/DUO-бустинг уверенности детекций по согласованности с треками"],
    ]
    _add_styled_table(
        s3, 0.55, 3.12, 12.23, 3.82,
        headers_m, rows_m,
        col_widths=[1.95, 0.65, 2.15, 0.72, 0.80, 5.96],
        font_size=10.5,
        highlight_rows={1, 3, 4, 6},
    )

    # ===================================================================
    # Slide 4: Fair Evaluation Protocol & Setup
    # ===================================================================
    s4 = prs.slides.add_slide(blank)
    _add_header_footer(s4, "3. Методология", "Протокол честного тестирования и программный стенд", 4)

    _add_card(
        s4, 0.55, 1.22, 6.0, 2.65, BLUE,
        "Принцип честного сравнения (Fair Protocol)",
        body_items=[
            ("Единый детектор с кэшированием:", "YOLOv8s (и YOLOv8n) прогоняется один раз с порогом conf ≥ 0.05; все трекеры получают 100% идентичный вход."),
            ("Раздельное профилирование:", "замеряются отдельно время детектора, чистое время трекера (включая ReID/CMC) и итоговый End-to-End FPS."),
            ("Воспроизводимость:", "Apple M4 Pro (48 ГБ, MPS), Python 3.12 (uv), Ultralytics, BoxMOT 26.0, единый ReID-энкодер OSNet x0.25."),
        ],
        body_size=11.8,
    )

    _add_card(
        s4, 6.78, 1.22, 6.0, 2.65, TEAL,
        "Система метрик (по спецификации TrackEval)",
        body_items=[
            ("HOTA = √(DetA · AssA):", "главный современный стандарт (по 19 порогам IoU 0.05..0.95), разделяющий ошибки детекции (DetA) и ассоциации (AssA)."),
            ("Удержание ID и классика:", "IDF1, число переключений IDSW, фрагментации Frag, MOTA + стандартная фильтрация дистракторов MOT17."),
            ("Производительность:", "Tracker FPS, Latency (mean / p95 мс), масштабируемость от числа людей в кадре N."),
        ],
        body_size=11.8,
    )

    _add_card(
        s4, 0.55, 4.08, 6.0, 2.82, AMBER,
        "Наборы данных (пилот → полный эксперимент)",
        body_items=[
            ("Пилот выполнен — MOT17 half-val (3 сцены, 30 FPS, Full HD):", "MOT17-04 (статичная CCTV сверху, толпа), MOT17-09 (уличная, сильные перекрытия), MOT17-11 (подвижная камера в ТЦ)."),
            ("Этап 2 (полный бенчмарк):", "все 7 сцен MOT17 half-val + MOT20 (экстремально плотные CCTV-толпы) + DanceTrack (нелинейное движение, похожая одежда)."),
        ],
        body_size=11.6,
    )

    _add_card(
        s4, 6.78, 4.08, 6.0, 2.82, NAVY,
        "Управляемые стресс-тесты под видеонаблюдение",
        body_items=[
            ("1. Деградация FPS потока:", "равномерное прореживание 30 → 15 → 10 → 5 к/с (stride = 1, 2, 3, 6) на тех же кэшированных детекциях."),
            ("2. Лёгкий vs средний детектор:", "YOLOv8n (120 FPS) против YOLOv8s (73 FPS) — проверка устойчивости к шуму и пропускам."),
            ("3. Масштабируемость:", "зависимость задержки трекера от числа детекций N (до 70+ человек в кадре)."),
        ],
        body_size=11.6,
    )

    # ===================================================================
    # Slide 5: Main Pilot Results (Pareto + Table)
    # ===================================================================
    s5 = prs.slides.add_slide(blank)
    _add_header_footer(s5, "4. Пилотные результаты (30 FPS)", "Сводное качество (HOTA / AssA) и производительность на MOT17 half-val", 5)

    _add_picture_fit(s5, fig_dir / "pareto_hota_fps.png", 0.45, 1.12, 12.43, 3.25)

    headers_p = ["Трекер", "Класс", "HOTA", "DetA", "AssA", "IDF1", "MOTA", "IDSW ↓", "Trk FPS", "E2E FPS"]
    rows_p = [
        ["SORT (2016)", "Motion-only", "48.03", "39.28", "59.12", "55.24", "42.23", "53", "3516.0", "71.2"],
        ["ByteTrack", "Motion-only", "50.15", "42.16", "60.22", "59.06", "44.67", "43", "1733.3", "69.7"],
        ["OC-SORT", "Motion-only", "45.82", "35.98", "58.59", "52.70", "38.66", "34", "1277.7", "68.7"],
        ["BoT-SORT (no ReID)", "Motion + CMC", "50.17", "41.82", "60.58", "58.83", "44.80", "31", "928.9", "67.4"],
        ["BoT-SORT (+ReID)", "Motion+CMC+ReID", "50.44", "41.84", "61.18", "59.28", "44.77", "33", "27.8", "20.1"],
        ["Deep OC-SORT", "Motion+CMC+ReID", "47.89", "39.15", "58.90", "55.42", "41.92", "47", "30.6", "21.5"],
        ["StrongSORT", "Motion+CMC+ReID", "47.85", "36.98", "62.17", "54.81", "39.72", "33", "33.0", "22.7"],
        ["BoostTrack", "Motion+CMC+ReID", "47.72", "38.76", "59.07", "55.50", "40.79", "39", "34.3", "23.3"],
    ]
    _add_styled_table(
        s5, 0.55, 4.46, 12.23, 2.52,
        headers_p, rows_p,
        col_widths=[1.95, 1.75, 0.95, 0.95, 0.95, 0.95, 0.95, 0.95, 1.42, 1.41],
        font_size=9.5,
        highlight_rows={1, 3, 4, 6},
        bold_cells={(0, 8), (0, 9), (1, 3), (3, 6), (3, 7), (4, 2), (4, 5), (6, 4)},
    )

    # ===================================================================
    # Slide 6: Per-Scene Breakdown (RQ1 & RQ2)
    # ===================================================================
    s6 = prs.slides.add_slide(blank)
    _add_header_footer(s6, "5. Анализ по типам сцен (RQ1–RQ2)", "Эффект ReID и CMC критически зависит от ракурса и движения камеры", 6)

    _add_picture_fit(s6, fig_dir / "per_scene_comparison.png", 0.45, 1.15, 8.15, 5.82)

    _add_card(
        s6, 8.75, 1.22, 4.03, 1.75, BLUE,
        "MOT17-04: Статичная CCTV сверху",
        body_text="ReID даёт +0.02 п.п. HOTA (49.46 vs 49.44), но снижает скорость трекера в 38× (761 → 19.8 FPS). Лидеры: ByteTrack (49.88%) и BoT-SORT no ReID (всего 6 IDSW).",
        title_size=12.5, body_size=11.0,
    )
    _add_card(
        s6, 8.75, 3.15, 4.03, 1.75, AMBER,
        "MOT17-09: Крупный план, перекрытия",
        body_text="Одежда хорошо различима — ReID раскрывается: BoT-SORT (+ReID) набирает 57.39% HOTA (+2.67 п.п. к версии без ReID, +4.52 п.п. к ByteTrack) и 73.64% IDF1.",
        title_size=12.5, body_size=11.0,
    )
    _add_card(
        s6, 8.75, 5.08, 4.03, 1.85, TEAL,
        "MOT17-11: Подвижная камера в ТЦ",
        body_text="StrongSORT (ECC CMC + EMA ReID + NSA KF) уверенно лидирует: 57.09% HOTA, 62.56% AssA, 70.17% IDF1 — отрыв +6.3 п.п. HOTA и +12.3 п.п. IDF1 от остальных методов.",
        title_size=12.5, body_size=11.0,
    )

    # ===================================================================
    # Slide 7: Stress-Test 1 — FPS Degradation (RQ3)
    # ===================================================================
    s7 = prs.slides.add_slide(blank)
    _add_header_footer(s7, "6. Стресс-тест №1 (RQ3)", "Устойчивость к пониженному FPS видеопотока (30 → 15 → 10 → 5 к/с)", 7)

    _add_picture_fit(s7, fig_dir / "fps_degradation.png", 0.45, 1.15, 12.43, 4.10)

    _add_card(
        s7, 0.55, 5.36, 3.92, 1.62, RED,
        "Motion-only проседают на 5 FPS",
        body_text="SORT теряет −3.75 п.п. HOTA (IDSW растёт с 53 до 72), ByteTrack — −3.51 п.п. (IDSW: 43 → 59) из-за больших смещений между кадрами.",
        title_size=12.0, body_size=10.8,
    )
    _add_card(
        s7, 4.70, 5.36, 3.92, 1.62, TEAL,
        "ReID + CMC спасают ассоциацию",
        body_text="Deep OC-SORT теряет лишь −0.84 п.п. HOTA, BoT-SORT (+ReID) держит лучший HOTA (48.45%), а BoostTrack — минимум переключений (IDSW = 17).",
        title_size=12.0, body_size=10.8,
    )
    _add_card(
        s7, 8.85, 5.36, 3.92, 1.62, BLUE,
        "Практический вывод для CCTV",
        body_text="При 5–10 FPS задержка ReID (~30 мс) легко укладывается в бюджет кадра 100–200 мс: в экономичных потоках ReID выгоден и по точности, и по скорости.",
        title_size=12.0, body_size=10.8,
    )

    # ===================================================================
    # Slide 8: Stress-Test 2 — Detector Sensitivity & Scalability (RQ4)
    # ===================================================================
    s8 = prs.slides.add_slide(blank)
    _add_header_footer(s8, "7. Стресс-тест №2 (RQ4)", "Чувствительность к качеству детектора и масштабируемость в толпе", 8)

    _add_picture_fit(s8, fig_dir / "detector_sensitivity.png", 0.45, 1.15, 6.65, 3.75)
    _add_picture_fit(s8, fig_dir / "scalability_latency.png", 7.22, 1.15, 5.66, 3.75)

    _add_card(
        s8, 0.55, 5.08, 6.02, 1.88, AMBER,
        "Влияние лёгкого детектора (YOLOv8s → YOLOv8n)",
        body_items=[
            ("Общее падение:", "переход на YOLOv8n (+65% скорости, 120 FPS) снижает HOTA большинства трекеров на 5.1–5.9 п.п."),
            ("Робастность BoostTrack:", "теряет всего −3.43 п.п. (47.72 → 44.29%), а AssA вырастает до 61.27% (IDSW = 25) за счёт DLO/DUO-бустинга."),
        ],
        title_size=12.2, body_size=10.8,
    )
    _add_card(
        s8, 6.76, 5.08, 6.02, 1.88, BLUE,
        "Масштабируемость от числа людей в кадре N",
        body_items=[
            ("Motion / CMC трекеры:", "стабильно 0.4–1.5 мс/кадр даже при N = 70 человек (пригодны для многопоточного CCTV)."),
            ("ReID-трекеры:", "растут линейно с N и после N ≈ 35–40 пробивают бюджет 30 FPS (33.3 мс), достигая 50–130 мс в плотной толпе."),
        ],
        title_size=12.2, body_size=10.8,
    )

    # ===================================================================
    # Slide 9: Qualitative Visual Comparison
    # ===================================================================
    s9 = prs.slides.add_slide(blank)
    _add_header_footer(s9, "8. Визуальный анализ", "Сравнение треков и траекторий на кадрах MOT17-04 и MOT17-11", 9)

    _add_picture_fit(s9, fig_dir / "qualitative_mot17_04.png", 0.45, 1.15, 6.12, 4.55)
    _add_picture_fit(s9, fig_dir / "qualitative_mot17_11.png", 6.76, 1.15, 6.12, 4.55)

    _add_card(
        s9, 0.55, 5.82, 6.00, 1.18, BLUE,
        "MOT17-04 (статичная CCTV, плотный поток)",
        body_text="В верхнем левом кластере толпы ByteTrack и BoT-SORT сохраняют частично перекрытых пешеходов (low-score боксы), которых отбрасывает однопороговый OC-SORT.",
        title_size=11.8, body_size=10.6,
    )
    _add_card(
        s9, 6.78, 5.82, 6.00, 1.18, TEAL,
        "MOT17-11 (подвижная камера в торговом центре)",
        body_text="Плавные «хвосты» траекторий и стабильные ID при одновременном движении камеры и взаимном перекрытии людей на переднем и среднем плане.",
        title_size=11.8, body_size=10.6,
    )

    # ===================================================================
    # Slide 10: Roadmap & Questions for Supervisor
    # ===================================================================
    s10 = prs.slides.add_slide(blank)
    _add_header_footer(s10, "9. Дальнейшие шаги", "План выполнения ВКР и вопросы на согласование", 10)

    _add_card(
        s10, 0.55, 1.25, 6.15, 5.65, NAVY,
        "Дорожная карта исследования",
        body_items=[
            ("Этап 1 (ВЫПОЛНЕНО):", "систематизирован обзор (11 методов, 17 источников), реализован воспроизводимый стенд с кэшированием детекций и верифицированными метриками HOTA/MOTA/IDF1, проведён пилот на 3 сценах MOT17."),
            ("Этап 2 (полные бенчмарки):", "масштабирование на все 7 сцен MOT17 half-val и плотные CCTV-сцены MOT20; калибровка порогов det_thresh и тест детектора YOLOX (CrowdHuman)."),
            ("Этап 3 (глубокие стресс-тесты):", "добавление DanceTrack (нелинейное движение, схожая одежда), расширенный разбор ошибок (Failure Case Analysis) при перекрещиваниях и окклюзиях."),
            ("Этап 4 (синтез и текст ВКР):", "построение финальной матрицы рекомендаций под сценарии видеонаблюдения и оформление пояснительной записки."),
        ],
        body_size=12.0,
    )

    _add_card(
        s10, 6.95, 1.25, 5.83, 3.65, BLUE,
        "Вопросы к научному руководителю",
        body_items=[
            ("1. Состав датасетов:", "достаточно ли тройки MOT17 (all half-val) + MOT20 + DanceTrack, или добавить прикладной ролик с реальной CCTV-камеры?"),
            ("2. Детекторы и калибровка:", "помимо off-the-shelf YOLOv8s/n, добавляем ли CrowdHuman-предобученный YOLOX и выравнивание порогов det_thresh для всех трекеров?"),
            ("3. Контрастная парадигма:", "нужен ли 1 end-to-end метод (MOTRv2 / FairMOT, прогон в Colab) или лучше сфокусироваться глубже на реальном времени в семействе TbD?"),
        ],
        body_size=11.9,
    )

    _add_card(
        s10, 6.95, 5.10, 5.83, 1.80, TEAL,
        "Предварительная рекомендация уже сейчас",
        body_items=[
            ("30 FPS, статичная CCTV:", "ByteTrack или BoT-SORT (no ReID) — 67–70 E2E FPS."),
            ("Крупный план / подвижная камера / 5–10 FPS:", "BoT-SORT (+ReID) или StrongSORT (ECC CMC + EMA ReID)."),
        ],
        body_size=11.5,
    )

    out_path.parent.mkdir(parents=True, exist_ok=True)
    prs.save(str(out_path))
    print(f"Saved PPTX presentation: {out_path}")


# ---------------------------------------------------------------------------
# Build Self-Contained Interactive HTML5 Presentation
# ---------------------------------------------------------------------------
def _encode_image_data_uri(img_path: Path, jpeg_quality: int | None = None) -> str:
    if jpeg_quality is not None:
        with Image.open(img_path) as im:
            buf = io.BytesIO()
            im.convert("RGB").save(buf, format="JPEG", quality=jpeg_quality, optimize=True)
            b64 = base64.b64encode(buf.getvalue()).decode("ascii")
            return f"data:image/jpeg;base64,{b64}"
    b64 = base64.b64encode(img_path.read_bytes()).decode("ascii")
    return f"data:image/png;base64,{b64}"


def build_html(fig_dir: Path, out_path: Path) -> None:
    imgs = {
        "pareto": _encode_image_data_uri(fig_dir / "pareto_hota_fps.png"),
        "per_scene": _encode_image_data_uri(fig_dir / "per_scene_comparison.png"),
        "fps": _encode_image_data_uri(fig_dir / "fps_degradation.png"),
        "det": _encode_image_data_uri(fig_dir / "detector_sensitivity.png"),
        "scale": _encode_image_data_uri(fig_dir / "scalability_latency.png"),
        "qual04": _encode_image_data_uri(fig_dir / "qualitative_mot17_04.png", jpeg_quality=86),
        "qual11": _encode_image_data_uri(fig_dir / "qualitative_mot17_11.png", jpeg_quality=86),
    }

    html = f"""<!DOCTYPE html>
<html lang="ru">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>ВКР: Сравнительный анализ методов многообъектного отслеживания людей</title>
<style>
  :root {{
    --navy: #0f2744;
    --blue: #1e64b5;
    --cyan: #0ea5e9;
    --teal: #0f766e;
    --amber: #d97706;
    --red: #dc2626;
    --dark: #1e293b;
    --muted: #475569;
    --light: #f8fafc;
    --border: #cbd5e1;
  }}
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  html, body {{
    width: 100%; height: 100%;
    background: #0b1220;
    font-family: -apple-system, BlinkMacSystemFont, "Helvetica Neue", "Segoe UI", Arial, sans-serif;
    color: var(--dark);
    overflow: hidden;
  }}
  .deck {{
    position: relative; width: 100vw; height: 100vh;
    display: flex; align-items: center; justify-content: center;
  }}
  .slide {{
    display: none;
    width: 1280px; height: 720px;
    background: #ffffff;
    position: relative;
    overflow: hidden;
    box-shadow: 0 24px 64px rgba(0,0,0,0.45);
    transform-origin: center center;
  }}
  .slide.active {{ display: flex; flex-direction: column; }}

  /* Top bar & Header */
  .top-bar {{ height: 7px; width: 100%; background: var(--navy); position: relative; flex-shrink: 0; }}
  .top-bar::before {{ content: ""; position: absolute; left: 0; top: 0; width: 26%; height: 100%; background: var(--blue); }}
  .slide-header {{ padding: 14px 48px 10px; border-bottom: 1.5px solid #e2e8f0; flex-shrink: 0; }}
  .section-tag {{ font-size: 11px; font-weight: 700; letter-spacing: 0.08em; text-transform: uppercase; color: var(--blue); margin-bottom: 3px; }}
  .slide-title {{ font-size: 26px; font-weight: 700; color: var(--navy); line-height: 1.18; }}
  .slide-body {{ padding: 16px 48px 12px; flex: 1; display: flex; flex-direction: column; gap: 14px; overflow: hidden; }}
  .slide-footer {{
    height: 32px; padding: 0 48px; border-top: 1px solid #e2e8f0;
    display: flex; align-items: center; justify-content: space-between;
    font-size: 11px; color: var(--muted); flex-shrink: 0;
  }}
  .slide-footer .num {{ font-weight: 700; color: var(--navy); }}

  /* Title slide */
  .slide.title-slide {{ background: var(--navy); color: #ffffff; flex-direction: row; }}
  .title-accent {{ width: 28px; background: var(--blue); flex-shrink: 0; }}
  .title-accent-thin {{ width: 8px; background: var(--cyan); flex-shrink: 0; }}
  .title-content {{ padding: 72px 72px 48px 64px; flex: 1; display: flex; flex-direction: column; justify-content: space-between; }}
  .title-rule {{ width: 180px; height: 5px; background: var(--cyan); margin-bottom: 18px; }}
  .title-kicker {{ font-size: 13px; font-weight: 700; letter-spacing: 0.09em; color: var(--cyan); text-transform: uppercase; margin-bottom: 18px; }}
  .title-main {{ font-size: 42px; font-weight: 800; line-height: 1.15; max-width: 1020px; margin-bottom: 20px; }}
  .title-sub {{ font-size: 20px; color: #cbd5e1; line-height: 1.4; max-width: 960px; }}
  .pill-grid {{ display: grid; grid-template-columns: repeat(4, 1fr); gap: 16px; margin-top: 28px; }}
  .pill {{
    background: #16355c; border: 1px solid var(--blue); border-radius: 10px;
    padding: 14px 16px;
  }}
  .pill strong {{ display: block; font-size: 17px; color: var(--cyan); margin-bottom: 5px; }}
  .pill span {{ font-size: 12.5px; color: #e2e8f0; line-height: 1.35; display: block; }}
  .title-meta {{ font-size: 13.5px; color: #94a3b8; border-top: 1px solid rgba(255,255,255,0.12); padding-top: 16px; }}

  /* Layouts & Cards */
  .grid-2 {{ display: grid; grid-template-columns: 1fr 1fr; gap: 18px; height: 100%; }}
  .grid-3 {{ display: grid; grid-template-columns: repeat(3, 1fr); gap: 14px; }}
  .grid-scene {{ display: grid; grid-template-columns: 1.85fr 1fr; gap: 18px; height: 100%; align-items: stretch; }}
  .col-stack {{ display: flex; flex-direction: column; gap: 14px; height: 100%; }}
  .card {{
    background: var(--light); border: 1px solid var(--border); border-left: 5px solid var(--blue);
    border-radius: 8px; padding: 13px 16px; display: flex; flex-direction: column; gap: 7px;
  }}
  .card.amber {{ border-left-color: var(--amber); }}
  .card.teal {{ border-left-color: var(--teal); }}
  .card.red {{ border-left-color: var(--red); }}
  .card.navy {{ border-left-color: var(--navy); }}
  .card h3 {{ font-size: 15px; font-weight: 700; color: var(--navy); }}
  .card p {{ font-size: 13px; line-height: 1.42; color: var(--dark); }}
  .card ul {{ list-style: none; display: flex; flex-direction: column; gap: 7px; }}
  .card li {{ font-size: 13.2px; line-height: 1.38; padding-left: 16px; position: relative; }}
  .card li::before {{ content: "▪"; position: absolute; left: 0; color: var(--blue); font-weight: 700; }}
  .card.amber li::before {{ color: var(--amber); }}
  .card.teal li::before {{ color: var(--teal); }}
  .card.navy li::before {{ color: var(--navy); }}
  .card li b {{ color: var(--navy); }}

  /* Tables */
  table {{ width: 100%; border-collapse: collapse; font-size: 12.2px; }}
  th {{ background: var(--navy); color: #ffffff; padding: 7px 9px; text-align: center; font-weight: 600; }}
  th:first-child {{ text-align: left; }}
  td {{ padding: 6px 9px; border-bottom: 1px solid #e2e8f0; text-align: center; }}
  td:first-child {{ text-align: left; font-weight: 600; color: var(--navy); }}
  td.left {{ text-align: left; }}
  tr:nth-child(even) td {{ background: #f8fafc; }}
  tr.hi td {{ background: #e0f2fe; }}
  td.best {{ font-weight: 800; color: var(--navy); }}

  /* Figures */
  .fig-box {{
    flex: 1; display: flex; align-items: center; justify-content: center;
    overflow: hidden; min-height: 0;
  }}
  .fig-box img {{ max-width: 100%; max-height: 100%; object-fit: contain; display: block; }}

  /* On-screen controls */
  .controls {{
    position: fixed; bottom: 16px; right: 20px; z-index: 100;
    display: flex; align-items: center; gap: 8px;
    background: rgba(15, 39, 68, 0.85); color: #fff; padding: 6px 12px;
    border-radius: 999px; font-size: 12px; backdrop-filter: blur(8px);
  }}
  .controls button {{
    background: transparent; border: 1px solid rgba(255,255,255,0.25); color: #fff;
    border-radius: 6px; padding: 3px 9px; cursor: pointer; font-size: 12px;
  }}
  .controls button:hover {{ background: rgba(255,255,255,0.16); }}
  .progress {{ position: fixed; top: 0; left: 0; height: 3px; background: var(--cyan); z-index: 100; transition: width 0.2s; }}

  @media print {{
    @page {{ size: 1280px 720px; margin: 0; }}
    html, body {{ background: #fff; overflow: visible; height: auto; }}
    .controls, .progress {{ display: none !important; }}
    .deck {{ display: block; width: auto; height: auto; }}
    .slide {{
      display: flex !important; transform: none !important; box-shadow: none;
      page-break-after: always; break-after: page;
    }}
  }}
</style>
</head>
<body>
<div class="progress" id="progress"></div>
<div class="deck" id="deck">

  <!-- Slide 1 -->
  <section class="slide title-slide active">
    <div class="title-accent"></div>
    <div class="title-accent-thin"></div>
    <div class="title-content">
      <div>
        <div class="title-rule"></div>
        <div class="title-kicker">Выпускная квалификационная работа бакалавриата • Промежуточная проработка</div>
        <h1 class="title-main">Сравнительный анализ методов многообъектного отслеживания людей в видеопотоке</h1>
        <p class="title-sub">Протокол честного тестирования, систематизация современных алгоритмов и пилотный бенчмарк для сценариев систем видеонаблюдения</p>
        <div class="pill-grid">
          <div class="pill"><strong>8 трекеров</strong><span>SORT → BoostTrack (2016–2024)</span></div>
          <div class="pill"><strong>MOT17 half-val</strong><span>3 контрастные CCTV-сцены (1 238 кадров)</span></div>
          <div class="pill"><strong>Единый детектор</strong><span>YOLOv8s / YOLOv8n + кэш детекций</span></div>
          <div class="pill"><strong>Стресс-тесты</strong><span>FPS 30→5 к/с • детектор • N людей</span></div>
        </div>
      </div>
      <div class="title-meta">Исполнитель: Шляпин Илья Семенович &nbsp;|&nbsp; Научный руководитель: Щаников Сергей Андреевич &nbsp;|&nbsp; 2026</div>
    </div>
  </section>

  <!-- Slide 2 -->
  <section class="slide">
    <div class="top-bar"></div>
    <div class="slide-header">
      <div class="section-tag">1. Постановка задачи</div>
      <div class="slide-title">Актуальность, цель и исследовательские вопросы</div>
    </div>
    <div class="slide-body">
      <div class="grid-2">
        <div class="col-stack">
          <div class="card amber" style="flex:1;">
            <h3>Почему недостаточно табличных цифр из статей?</h3>
            <ul>
              <li><b>Разные детекторы:</b> в статьях качество на 70–80% задаётся детектором (YOLOX vs Faster R-CNN), что скрывает вклад самого трекера.</li>
              <li><b>Устаревшие метрики:</b> MOTA перекошена в сторону ошибок детекции и слабо отражает качество удержания ID.</li>
              <li><b>Разрыв с практикой CCTV:</b> стандартные 30 FPS-бенчмарки не проверяют потоки 5–15 к/с и рост задержки в плотной толпе.</li>
            </ul>
          </div>
          <div class="card" style="flex:1;">
            <h3>Специфика видеонаблюдения и цель ВКР</h3>
            <ul>
              <li><b>Условия CCTV:</b> статические камеры сверху и подвижные камеры, плотные толпы, перекрытия, схожая одежда, бюджет реального времени.</li>
              <li><b>Цель работы:</b> провести методологически корректное сравнение современных методов MOT и сформировать практические рекомендации по выбору алгоритма под заданные условия съёмки.</li>
            </ul>
          </div>
        </div>
        <div class="card teal">
          <h3>Исследовательские вопросы (RQ1–RQ5)</h3>
          <ul>
            <li><b>RQ1 (Вклад ReID и CMC):</b> когда нейросетевой ReID и компенсация движения камеры (CMC) реально улучшают HOTA/AssA, а когда лишь обрушивают FPS?</li>
            <li><b>RQ2 (Перекрытия и ракурс):</b> как меняются AssA и IDSW при переходе от статичной CCTV-камеры к крупному плану с перекрытиями и подвижной камере?</li>
            <li><b>RQ3 (Низкий FPS потока):</b> какие трекеры наиболее устойчивы к прореживанию кадров 30 → 15 → 10 → 5 к/с?</li>
            <li><b>RQ4 (Чувствительность к детектору):</b> как переход на лёгкий детектор (YOLOv8n vs YOLOv8s) меняет рейтинг методов?</li>
            <li><b>RQ5 (Парето-фронт):</b> какие алгоритмы оптимальны по балансу «качество ассоциации — скорость» для типовых сценариев видеонаблюдения?</li>
          </ul>
        </div>
      </div>
    </div>
    <div class="slide-footer"><span>ВКР бакалавриата • Сравнительный анализ методов многообъектного отслеживания людей</span><span class="num">2 / 10</span></div>
  </section>

  <!-- Slide 3 -->
  <section class="slide">
    <div class="top-bar"></div>
    <div class="slide-header">
      <div class="section-tag">2. Обзор методов</div>
      <div class="slide-title">Таксономия MOT и выборка из 8 трекеров для бенчмарка</div>
    </div>
    <div class="slide-body">
      <div class="grid-3">
        <div class="card"><h3>Tracking-by-Detection (TbD)</h3><p>Детектор + независимый трекер. Основной фокус ВКР: модульность, реальное время, лёгкая замена детектора.</p></div>
        <div class="card amber"><h3>Joint Detection &amp; Embedding</h3><p>Единая сеть для боксов и ReID (FairMOT). Меньше overhead на кропы, но сложнее баланс обучения задач.</p></div>
        <div class="card teal"><h3>End-to-End Transformers</h3><p>Track queries между кадрами (TrackFormer, MOTRv2). Сильны на нелинейных сценах, требовательны к GPU.</p></div>
      </div>
      <table>
        <thead>
          <tr><th>Метод</th><th>Год</th><th>Модель движения</th><th>CMC</th><th>ReID</th><th style="text-align:left;">Ключевая инженерная идея</th></tr>
        </thead>
        <tbody>
          <tr><td>SORT</td><td>2016</td><td>Kalman Filter (const vel.)</td><td>Нет</td><td>Нет</td><td class="left">Классический бейзлайн: KF + IoU + венгерский алгоритм</td></tr>
          <tr class="hi"><td>ByteTrack</td><td>2022</td><td>Kalman Filter</td><td>Нет</td><td>Нет</td><td class="left">Двухэтапная ассоциация: high-score + low-score боксы при окклюзиях</td></tr>
          <tr><td>OC-SORT</td><td>2023</td><td>Observation-Centric KF</td><td>Нет</td><td>Нет</td><td class="left">Коррекция дрейфа KF и учёт направления скорости (ORU, OCM, OCR)</td></tr>
          <tr class="hi"><td>BoT-SORT (no ReID)</td><td>2022</td><td>Уточнённый KF (w, h)</td><td>SOF</td><td>Нет</td><td class="left">Абляция: выделяет чистый вклад компенсации движения камеры (CMC)</td></tr>
          <tr class="hi"><td>BoT-SORT (+ReID)</td><td>2022</td><td>Уточнённый KF (w, h)</td><td>SOF</td><td>OSNet</td><td class="left">Комбинация ByteTrack + глобальная CMC + ReID-эмбеддинги</td></tr>
          <tr><td>Deep OC-SORT</td><td>2023</td><td>Observation-Centric KF</td><td>SOF</td><td>OSNet</td><td class="left">Адаптивное взвешивание ReID по уверенности детекции + динамика внешности</td></tr>
          <tr class="hi"><td>StrongSORT</td><td>2023</td><td>NSA Kalman Filter</td><td>ECC</td><td>OSNet</td><td class="left">Развитие DeepSORT: EMA-признаки, адаптивный шум KF, ECC-выравнивание</td></tr>
          <tr><td>BoostTrack</td><td>2024</td><td>KF + бустинг уверен.</td><td>ECC</td><td>OSNet</td><td class="left">DLO/DUO-бустинг уверенности детекций по согласованности с треками</td></tr>
        </tbody>
      </table>
    </div>
    <div class="slide-footer"><span>ВКР бакалавриата • Сравнительный анализ методов многообъектного отслеживания людей</span><span class="num">3 / 10</span></div>
  </section>

  <!-- Slide 4 -->
  <section class="slide">
    <div class="top-bar"></div>
    <div class="slide-header">
      <div class="section-tag">3. Методология</div>
      <div class="slide-title">Протокол честного тестирования и программный стенд</div>
    </div>
    <div class="slide-body">
      <div class="grid-2">
        <div class="col-stack">
          <div class="card" style="flex:1;">
            <h3>Принцип честного сравнения (Fair Protocol)</h3>
            <ul>
              <li><b>Единый детектор с кэшированием:</b> YOLOv8s (и YOLOv8n) запускается один раз с порогом conf ≥ 0.05; все трекеры получают 100% идентичный вход.</li>
              <li><b>Раздельное профилирование:</b> замеряются отдельно время детектора, чистое время трекера (включая ReID/CMC) и End-to-End FPS.</li>
              <li><b>Стенд:</b> Apple M4 Pro (48 ГБ, MPS), Python 3.12 (uv), Ultralytics, BoxMOT 26.0, единый ReID-энкодер OSNet x0.25.</li>
            </ul>
          </div>
          <div class="card amber" style="flex:1;">
            <h3>Наборы данных (пилот → полный план)</h3>
            <ul>
              <li><b>Пилот выполнен — MOT17 half-val (3 сцены, 30 FPS, Full HD):</b> MOT17-04 (статичная CCTV сверху), MOT17-09 (уличная, перекрытия), MOT17-11 (подвижная камера в ТЦ).</li>
              <li><b>Этап 2:</b> все 7 сцен MOT17 half-val + MOT20 (экстремально плотный CCTV) + DanceTrack (нелинейное движение, похожая одежда).</li>
            </ul>
          </div>
        </div>
        <div class="col-stack">
          <div class="card teal" style="flex:1;">
            <h3>Система метрик (спецификация TrackEval)</h3>
            <ul>
              <li><b>HOTA = √(DetA · AssA):</b> современный стандарт по 19 порогам IoU (0.05..0.95), разделяющий ошибки детекции (DetA) и ассоциации (AssA).</li>
              <li><b>Удержание ID и классика:</b> IDF1, IDSW, Frag, MOTA + стандартная фильтрация дистракторов MOT17.</li>
              <li><b>Производительность:</b> Tracker FPS, Latency (mean / p95 мс), масштабируемость от числа людей N.</li>
            </ul>
          </div>
          <div class="card navy" style="flex:1;">
            <h3>Управляемые стресс-тесты под видеонаблюдение</h3>
            <ul>
              <li><b>1. Деградация FPS потока:</b> прореживание 30 → 15 → 10 → 5 к/с (stride = 1, 2, 3, 6) на тех же кэшированных детекциях.</li>
              <li><b>2. Лёгкий vs средний детектор:</b> YOLOv8n (120 FPS) против YOLOv8s (73 FPS) — устойчивость к пропускам и шуму.</li>
              <li><b>3. Масштабируемость:</b> зависимость задержки кадра от числа детекций N (до 70+ человек в кадре).</li>
            </ul>
          </div>
        </div>
      </div>
    </div>
    <div class="slide-footer"><span>ВКР бакалавриата • Сравнительный анализ методов многообъектного отслеживания людей</span><span class="num">4 / 10</span></div>
  </section>

  <!-- Slide 5 -->
  <section class="slide">
    <div class="top-bar"></div>
    <div class="slide-header">
      <div class="section-tag">4. Пилотные результаты (30 FPS)</div>
      <div class="slide-title">Сводное качество (HOTA / AssA) и производительность на MOT17 half-val</div>
    </div>
    <div class="slide-body" style="gap:10px;">
      <div class="fig-box" style="flex: 1.25;">
        <img src="{imgs['pareto']}" alt="Pareto HOTA and AssA vs FPS">
      </div>
      <table style="font-size:11.5px;">
        <thead>
          <tr><th>Трекер</th><th>Класс</th><th>HOTA</th><th>DetA</th><th>AssA</th><th>IDF1</th><th>MOTA</th><th>IDSW ↓</th><th>Trk FPS</th><th>E2E FPS</th></tr>
        </thead>
        <tbody>
          <tr><td>SORT (2016)</td><td>Motion-only</td><td>48.03</td><td>39.28</td><td>59.12</td><td>55.24</td><td>42.23</td><td>53</td><td class="best">3516.0</td><td class="best">71.2</td></tr>
          <tr class="hi"><td>ByteTrack</td><td>Motion-only</td><td>50.15</td><td class="best">42.16</td><td>60.22</td><td>59.06</td><td>44.67</td><td>43</td><td>1733.3</td><td>69.7</td></tr>
          <tr><td>OC-SORT</td><td>Motion-only</td><td>45.82</td><td>35.98</td><td>58.59</td><td>52.70</td><td>38.66</td><td>34</td><td>1277.7</td><td>68.7</td></tr>
          <tr class="hi"><td>BoT-SORT (no ReID)</td><td>Motion + CMC</td><td>50.17</td><td>41.82</td><td>60.58</td><td>58.83</td><td class="best">44.80</td><td class="best">31</td><td>928.9</td><td>67.4</td></tr>
          <tr class="hi"><td>BoT-SORT (+ReID)</td><td>Motion+CMC+ReID</td><td class="best">50.44</td><td>41.84</td><td>61.18</td><td class="best">59.28</td><td>44.77</td><td>33</td><td>27.8</td><td>20.1</td></tr>
          <tr><td>Deep OC-SORT</td><td>Motion+CMC+ReID</td><td>47.89</td><td>39.15</td><td>58.90</td><td>55.42</td><td>41.92</td><td>47</td><td>30.6</td><td>21.5</td></tr>
          <tr class="hi"><td>StrongSORT</td><td>Motion+CMC+ReID</td><td>47.85</td><td>36.98</td><td class="best">62.17</td><td>54.81</td><td>39.72</td><td>33</td><td>33.0</td><td>22.7</td></tr>
          <tr><td>BoostTrack</td><td>Motion+CMC+ReID</td><td>47.72</td><td>38.76</td><td>59.07</td><td>55.50</td><td>40.79</td><td>39</td><td>34.3</td><td>23.3</td></tr>
        </tbody>
      </table>
    </div>
    <div class="slide-footer"><span>ВКР бакалавриата • Сравнительный анализ методов многообъектного отслеживания людей</span><span class="num">5 / 10</span></div>
  </section>

  <!-- Slide 6 -->
  <section class="slide">
    <div class="top-bar"></div>
    <div class="slide-header">
      <div class="section-tag">5. Анализ по типам сцен (RQ1–RQ2)</div>
      <div class="slide-title">Эффект ReID и CMC критически зависит от ракурса и движения камеры</div>
    </div>
    <div class="slide-body">
      <div class="grid-scene">
        <div class="fig-box"><img src="{imgs['per_scene']}" alt="Per-scene comparison"></div>
        <div class="col-stack">
          <div class="card" style="flex:1;">
            <h3>MOT17-04: Статичная CCTV сверху</h3>
            <p>ReID даёт лишь <b>+0.02 п.п. HOTA</b> (49.46 vs 49.44), но снижает скорость трекера в <b>38×</b> (761 → 19.8 FPS). Лидеры: <b>ByteTrack</b> (49.88%) и <b>BoT-SORT no ReID</b> (всего 6 IDSW).</p>
          </div>
          <div class="card amber" style="flex:1;">
            <h3>MOT17-09: Крупный план, перекрытия</h3>
            <p>Одежда хорошо различима — ReID раскрывается: <b>BoT-SORT (+ReID)</b> набирает <b>57.39% HOTA</b> (+2.67 п.п. к версии без ReID, +4.52 п.п. к ByteTrack) и <b>73.64% IDF1</b>.</p>
          </div>
          <div class="card teal" style="flex:1;">
            <h3>MOT17-11: Подвижная камера в ТЦ</h3>
            <p><b>StrongSORT</b> (ECC CMC + EMA ReID + NSA KF) уверенно лидирует: <b>57.09% HOTA</b>, <b>62.56% AssA</b>, <b>70.17% IDF1</b> — отрыв +6.3 п.п. HOTA и +12.3 п.п. IDF1 от остальных.</p>
          </div>
        </div>
      </div>
    </div>
    <div class="slide-footer"><span>ВКР бакалавриата • Сравнительный анализ методов многообъектного отслеживания людей</span><span class="num">6 / 10</span></div>
  </section>

  <!-- Slide 7 -->
  <section class="slide">
    <div class="top-bar"></div>
    <div class="slide-header">
      <div class="section-tag">6. Стресс-тест №1 (RQ3)</div>
      <div class="slide-title">Устойчивость к пониженному FPS видеопотока (30 → 15 → 10 → 5 к/с)</div>
    </div>
    <div class="slide-body">
      <div class="fig-box" style="flex:1.8;"><img src="{imgs['fps']}" alt="FPS degradation"></div>
      <div class="grid-3">
        <div class="card red"><h3>Motion-only проседают на 5 FPS</h3><p><b>SORT</b> теряет −3.75 п.п. HOTA (IDSW: 53 → 72), <b>ByteTrack</b> — −3.51 п.п. (IDSW: 43 → 59) из-за больших смещений между кадрами.</p></div>
        <div class="card teal"><h3>ReID + CMC спасают ассоциацию</h3><p><b>Deep OC-SORT</b> теряет лишь <b>−0.84 п.п.</b>, <b>BoT-SORT (+ReID)</b> держит лучший HOTA (48.45%), а <b>BoostTrack</b> даёт минимум IDSW = <b>17</b>.</p></div>
        <div class="card"><h3>Практический вывод для CCTV</h3><p>При 5–10 FPS задержка ReID (~30 мс) легко укладывается в бюджет кадра <b>100–200 мс</b>: в экономичных потоках ReID выгоден и по качеству, и по скорости.</p></div>
      </div>
    </div>
    <div class="slide-footer"><span>ВКР бакалавриата • Сравнительный анализ методов многообъектного отслеживания людей</span><span class="num">7 / 10</span></div>
  </section>

  <!-- Slide 8 -->
  <section class="slide">
    <div class="top-bar"></div>
    <div class="slide-header">
      <div class="section-tag">7. Стресс-тест №2 (RQ4)</div>
      <div class="slide-title">Чувствительность к качеству детектора и масштабируемость в толпе</div>
    </div>
    <div class="slide-body">
      <div style="display:grid; grid-template-columns: 1.15fr 1fr; gap:14px; flex:1.7; min-height:0;">
        <div class="fig-box"><img src="{imgs['det']}" alt="Detector sensitivity"></div>
        <div class="fig-box"><img src="{imgs['scale']}" alt="Scalability latency"></div>
      </div>
      <div class="grid-2" style="height:auto;">
        <div class="card amber">
          <h3>Лёгкий детектор (YOLOv8s → YOLOv8n)</h3>
          <ul>
            <li><b>Общее падение:</b> ускорение детекции на +65% (73 → 120 FPS) снижает HOTA большинства трекеров на 5.1–5.9 п.п.</li>
            <li><b>Робастность BoostTrack:</b> теряет всего <b>−3.43 п.п.</b> (AssA растёт до 61.27%, IDSW = 25) за счёт DLO/DUO-бустинга.</li>
          </ul>
        </div>
        <div class="card">
          <h3>Масштабируемость от числа людей в кадре N</h3>
          <ul>
            <li><b>Motion / CMC трекеры:</b> стабильно <b>0.4–1.5 мс/кадр</b> даже при N = 70 человек (пригодны для многопоточного CCTV).</li>
            <li><b>ReID-трекеры:</b> растут линейно с N и после N ≈ 35–40 пробивают порог 30 FPS (33.3 мс), достигая 50–130 мс в толпе.</li>
          </ul>
        </div>
      </div>
    </div>
    <div class="slide-footer"><span>ВКР бакалавриата • Сравнительный анализ методов многообъектного отслеживания людей</span><span class="num">8 / 10</span></div>
  </section>

  <!-- Slide 9 -->
  <section class="slide">
    <div class="top-bar"></div>
    <div class="slide-header">
      <div class="section-tag">8. Визуальный анализ</div>
      <div class="slide-title">Сравнение треков и траекторий на кадрах MOT17-04 и MOT17-11</div>
    </div>
    <div class="slide-body">
      <div class="grid-2" style="flex:2.2; min-height:0;">
        <div class="fig-box"><img src="{imgs['qual04']}" alt="Qualitative MOT17-04"></div>
        <div class="fig-box"><img src="{imgs['qual11']}" alt="Qualitative MOT17-11"></div>
      </div>
      <div class="grid-2" style="height:auto;">
        <div class="card"><h3>MOT17-04 (статичная CCTV, плотный поток)</h3><p>В верхнем левом кластере толпы <b>ByteTrack</b> и <b>BoT-SORT</b> сохраняют частично перекрытых пешеходов за счёт low-score боксов, которых отбрасывает однопороговый OC-SORT.</p></div>
        <div class="card teal"><h3>MOT17-11 (подвижная камера в торговом центре)</h3><p>Визуализация «хвостов» траекторий и стабильности ID при одновременном движении камеры и взаимном перекрытии людей на переднем и среднем плане.</p></div>
      </div>
    </div>
    <div class="slide-footer"><span>ВКР бакалавриата • Сравнительный анализ методов многообъектного отслеживания людей</span><span class="num">9 / 10</span></div>
  </section>

  <!-- Slide 10 -->
  <section class="slide">
    <div class="top-bar"></div>
    <div class="slide-header">
      <div class="section-tag">9. Дальнейшие шаги</div>
      <div class="slide-title">План выполнения ВКР и вопросы на согласование</div>
    </div>
    <div class="slide-body">
      <div class="grid-2">
        <div class="card navy">
          <h3>Дорожная карта исследования</h3>
          <ul>
            <li><b>Этап 1 (ВЫПОЛНЕНО):</b> обзор (11 методов, 17 источников), воспроизводимый стенд с кэшированием детекций и метриками HOTA/MOTA/IDF1, пилот на 3 сценах MOT17.</li>
            <li><b>Этап 2 (полные бенчмарки):</b> все 7 сцен MOT17 half-val + плотные CCTV-сцены MOT20; калибровка порогов det_thresh и проверка YOLOX (CrowdHuman).</li>
            <li><b>Этап 3 (глубокие стресс-тесты):</b> добавление DanceTrack (нелинейное движение, схожая одежда), разбор режимов отказов (Failure Case Analysis).</li>
            <li><b>Этап 4 (синтез и текст ВКР):</b> матрица рекомендаций под сценарии видеонаблюдения и оформление пояснительной записки.</li>
          </ul>
        </div>
        <div class="col-stack">
          <div class="card" style="flex:1.45;">
            <h3>Вопросы к научному руководителю</h3>
            <ul>
              <li><b>1. Состав датасетов:</b> утверждаем ли тройку MOT17 (all half-val) + MOT20 + DanceTrack, или добавить прикладной ролик с реальной CCTV-камеры?</li>
              <li><b>2. Детекторы и калибровка:</b> добавляем ли CrowdHuman-предобученный YOLOX и выравнивание порогов det_thresh для всех трекеров?</li>
              <li><b>3. Контрастная парадигма:</b> нужен ли 1 end-to-end метод (MOTRv2 / FairMOT в Colab) или лучше сфокусироваться глубже на реальном времени в семействе TbD?</li>
            </ul>
          </div>
          <div class="card teal" style="flex:0.85;">
            <h3>Предварительная рекомендация уже сейчас</h3>
            <ul>
              <li><b>30 FPS, статичная CCTV:</b> ByteTrack или BoT-SORT (no ReID) — 67–70 E2E FPS.</li>
              <li><b>Крупный план / подвижная камера / 5–10 FPS:</b> BoT-SORT (+ReID) или StrongSORT.</li>
            </ul>
          </div>
        </div>
      </div>
    </div>
    <div class="slide-footer"><span>ВКР бакалавриата • Сравнительный анализ методов многообъектного отслеживания людей</span><span class="num">10 / 10</span></div>
  </section>

</div>

<div class="controls">
  <button onclick="go(cur - 1)">←</button>
  <span id="counter">1 / 10</span>
  <button onclick="go(cur + 1)">→</button>
  <button onclick="toggleFS()" title="Fullscreen (F)">⛶</button>
  <button onclick="window.print()" title="Export 16:9 PDF">PDF</button>
</div>

<script>
  const slides = Array.from(document.querySelectorAll('.slide'));
  const counter = document.getElementById('counter');
  const progress = document.getElementById('progress');
  let cur = 0;

  function fit() {{
    const scale = Math.min(window.innerWidth / 1280, window.innerHeight / 720);
    slides.forEach(s => s.style.transform = `scale(${{scale}})`);
  }}
  function go(idx) {{
    cur = Math.max(0, Math.min(slides.length - 1, idx));
    slides.forEach((s, i) => s.classList.toggle('active', i === cur));
    counter.textContent = `${{cur + 1}} / ${{slides.length}}`;
    progress.style.width = `${{((cur + 1) / slides.length) * 100}}%`;
  }}
  function toggleFS() {{
    if (!document.fullscreenElement) document.documentElement.requestFullscreen();
    else document.exitFullscreen();
  }}
  window.addEventListener('resize', fit);
  window.addEventListener('keydown', e => {{
    if (e.key === 'ArrowRight' || e.key === ' ' || e.key === 'PageDown') go(cur + 1);
    else if (e.key === 'ArrowLeft' || e.key === 'PageUp') go(cur - 1);
    else if (e.key === 'Home') go(0);
    else if (e.key === 'End') go(slides.length - 1);
    else if (e.key === 'f' || e.key === 'F') toggleFS();
  }});
  fit();
  go(0);
</script>
</body>
</html>
"""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(html, encoding="utf-8")
    print(f"Saved HTML5 presentation: {out_path} ({out_path.stat().st_size / 1024:.0f} KB)")


def main() -> None:
    fig_dir = Path("results/pilot/figures")
    build_pptx(fig_dir, Path("docs/presentation.pptx"))
    build_html(fig_dir, Path("docs/presentation.html"))


if __name__ == "__main__":
    main()
