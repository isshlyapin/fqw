"""Generate two GOST-styled Word (.docx) reports for MIPT NIR & Practice credit.

Outputs:
- docs/Отчет_Учебная_практика_НИР.docx        (Theoretical part: literature, architectures, chapters 1-2)
- docs/Отчет_Производственная_практика_НИР.docx (Practical part: benchmark pipeline, Cascade 1 & 2 results)
"""

from __future__ import annotations

from pathlib import Path
from typing import List, Tuple

import pandas as pd
from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import nsdecls, qn
from docx.shared import Cm, Inches, Pt, RGBColor

NAVY_HEX = "0F2744"
ALT_ROW_HEX = "F1F5F9"
HI_ROW_HEX = "E0F2FE"
BORDER_HEX = "CBD5E1"

FONT_NAME = "Times New Roman"

REFERENCES_GOST: List[str] = [
    "Bewley A. et al. Simple online and realtime tracking //2016 IEEE international conference on image processing (ICIP). – IEEE, 2016. – С. 3464-3468.",
    "Wojke N., Bewley A., Paulus D. Simple online and realtime tracking with a deep association metric //2017 IEEE international conference on image processing (ICIP). – IEEE, 2017. – С. 3645-3649.",
    "Zhang Y. et al. FairMOT: On the fairness of detection and re-identification in multiple object tracking //International Journal of Computer Vision. – 2021. – Т. 129. – С. 3069-3087.",
    "Zhang Y. et al. ByteTrack: Multi-object tracking by associating every detection box //European conference on computer vision. – Cham : Springer Nature Switzerland, 2022. – С. 1-21.",
    "Cao J. et al. Observation-centric SORT: Rethinking SORT for robust multi-object tracking //Proceedings of the IEEE/CVF conference on computer vision and pattern recognition. – 2023. – С. 9686-9696.",
    "Aharon N., Orfaig R., Bobrovsky B. Z. BoT-SORT: Robust associations multi-pedestrian tracking //arXiv preprint arXiv:2206.14651. – 2022.",
    "Du Y. et al. StrongSORT: Make DeepSORT great again //IEEE Transactions on Multimedia. – 2023. – Т. 25. – С. 8725-8737.",
    "Maggiolino G. et al. Deep OC-SORT: Multi-pedestrian tracking by adaptive re-identification //2023 IEEE International Conference on Image Processing (ICIP). – IEEE, 2023. – С. 3025-3029.",
    "Yang M. et al. Hybrid-SORT: Weak cues matter for online multi-object tracking //Proceedings of the AAAI Conference on Artificial Intelligence. – 2024. – Т. 38. – №. 7. – С. 6504-6512.",
    "Stanojević V., Todorović B. BoostTrack: Boosting the similarity measure and detection confidence for improved multiple object tracking //Machine Vision and Applications. – 2024. – Т. 35. – С. 53.",
    "Zhang Y., Wang T., Zhang X. MOTRv2: Bootstrapping end-to-end multi-object tracking by pretrained object detectors //Proceedings of the IEEE/CVF Conference on Computer Vision and Pattern Recognition. – 2023. – С. 22056-22065.",
    "Zhou K. et al. Omni-scale feature learning for person re-identification //Proceedings of the IEEE/CVF international conference on computer vision (ICCV). – 2019.",
    "He S. et al. TransReID: Transformer-based object re-identification //Proceedings of the IEEE/CVF international conference on computer vision (ICCV). – 2021.",
    "Zhong Z. et al. Re-ranking person re-identification with k-reciprocal encoding //Proceedings of the IEEE conference on computer vision and pattern recognition (CVPR). – 2017.",
    "Ristani E., Tomasi C. Features for multi-target multi-camera tracking and re-identification //Proceedings of the IEEE conference on computer vision and pattern recognition (CVPR). – 2018.",
    "He Y. et al. Multi-target multi-camera tracking by tracklet-to-target assignment //IEEE Transactions on Image Processing. – 2020.",
    "Hou Y., Zheng L., Gould S. MVDet: Multiview detection with feature perspective transformation //European conference on computer vision (ECCV). – Springer, 2020.",
    "Nguyen D. M. H. et al. LMGP: Lifted multicut meets geometry projections for multi-camera multi-object tracking //Proceedings of the IEEE/CVF Conference on Computer Vision and Pattern Recognition (CVPR). – 2022.",
    "Teepe T. et al. EarlyBird: Early-fusion for multi-view tracking in the bird's eye view //Proceedings of the IEEE/CVF Winter Conference on Applications of Computer Vision Workshops (WACVW). – 2024.",
    "Chavdarova T. et al. WILDTRACK: A multi-camera HD dataset for dense unscripted pedestrian detection //Proceedings of the IEEE conference on computer vision and pattern recognition (CVPR). – 2018.",
    "Han X. et al. MMPTRACK: Large-scale densely annotated multi-camera multiple people tracking benchmark //Proceedings of the IEEE/CVF Winter Conference on Applications of Computer Vision (WACV). – 2023.",
    "Dendorfer P. et al. MOTChallenge: A benchmark for single-camera multiple target tracking //International Journal of Computer Vision. – 2021. – Т. 129. – С. 845-881.",
    "Dendorfer P. et al. MOT20: A benchmark for multi object tracking in crowds //arXiv preprint arXiv:2003.09003. – 2020.",
    "Sun P. et al. DanceTrack: Multi-object tracking in uniform appearance and diverse motion //Proceedings of the IEEE/CVF Conference on Computer Vision and Pattern Recognition. – 2022. – С. 20993-21002.",
    "Luiten J. et al. HOTA: A higher order metric for evaluating multi-object tracking //International journal of computer vision. – 2021. – Т. 129. – С. 548-578.",
    "Ristani E. et al. Performance measures and a data set for multi-target, multi-camera tracking //European conference on computer vision workshops. – Springer, 2016. – С. 17-35.",
    "Bernardin K., Stiefelhagen R. Evaluating multiple object tracking performance: the CLEAR MOT metrics //EURASIP Journal on Image and Video Processing. – 2008. – С. 246309.",
]


# ---------------------------------------------------------------------------
# GOST Formatting Helpers
# ---------------------------------------------------------------------------
def _set_run_font(run, size_pt: float = 12, bold: bool = False, italic: bool = False, color: RGBColor | None = None) -> None:
    run.font.name = FONT_NAME
    run.font.size = Pt(size_pt)
    run.font.bold = bold
    run.font.italic = italic
    if color is not None:
        run.font.color.rgb = color
    rPr = run._r.get_or_add_rPr()
    rFonts = rPr.find(qn("w:rFonts"))
    if rFonts is None:
        rFonts = OxmlElement("w:rFonts")
        rPr.insert(0, rFonts)
    for attr in ("w:ascii", "w:hAnsi", "w:cs", "w:eastAsia"):
        rFonts.set(qn(attr), FONT_NAME)


def _add_page_number_footer(section) -> None:
    section.different_first_page_header_footer = True
    footer = section.footer
    p = footer.paragraphs[0]
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(0)
    p.paragraph_format.space_after = Pt(0)
    r = p.add_run()
    _set_run_font(r, size_pt=10)
    fld_begin = parse_xml(f'<w:fldChar {nsdecls("w")} w:fldCharType="begin"/>')
    instr = parse_xml(f'<w:instrText {nsdecls("w")} xml:space="preserve"> PAGE </w:instrText>')
    fld_sep = parse_xml(f'<w:fldChar {nsdecls("w")} w:fldCharType="separate"/>')
    fld_end = parse_xml(f'<w:fldChar {nsdecls("w")} w:fldCharType="end"/>')
    r._r.append(fld_begin)
    r._r.append(instr)
    r._r.append(fld_sep)
    r._r.append(fld_end)


def _init_gost_doc() -> Document:
    doc = Document()
    sec = doc.sections[0]
    sec.page_width = Cm(21.0)
    sec.page_height = Cm(29.7)
    sec.left_margin = Cm(3.0)
    sec.right_margin = Cm(1.5)
    sec.top_margin = Cm(2.0)
    sec.bottom_margin = Cm(2.0)
    _add_page_number_footer(sec)

    normal = doc.styles["Normal"]
    normal.font.name = FONT_NAME
    normal.font.size = Pt(12)
    rPr = normal.element.get_or_add_rPr()
    rFonts = rPr.find(qn("w:rFonts"))
    if rFonts is None:
        rFonts = OxmlElement("w:rFonts")
        rPr.insert(0, rFonts)
    for attr in ("w:ascii", "w:hAnsi", "w:cs", "w:eastAsia"):
        rFonts.set(qn(attr), FONT_NAME)
    return doc


def _add_title_page(doc: Document, report_type: str, subtitle: str) -> None:
    lines_top = [
        ("ФЕДЕРАЛЬНОЕ ГОСУДАРСТВЕННОЕ АВТОНОМНОЕ ОБРАЗОВАТЕЛЬНОЕ УЧРЕЖДЕНИЕ ВЫСШЕГО ОБРАЗОВАНИЯ", 11, True),
        ("«МОСКОВСКИЙ ФИЗИКО-ТЕХНИЧЕСКИЙ ИНСТИТУТ\n(НАЦИОНАЛЬНЫЙ ИССЛЕДОВАТЕЛЬСКИЙ УНИВЕРСИТЕТ)»", 11.5, True),
        ("Физтех-школа Радиотехники и Компьютерных Технологий (ФРКТ)", 11.5, False),
        ("Кафедра интеллектуальных информационных систем и технологий", 11.5, False),
    ]
    for txt, sz, bld in lines_top:
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.space_after = Pt(8)
        r = p.add_run(txt)
        _set_run_font(r, size_pt=sz, bold=bld)

    for _ in range(4):
        doc.add_paragraph().paragraph_format.space_after = Pt(10)

    p_type = doc.add_paragraph()
    p_type.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_type.paragraph_format.space_after = Pt(8)
    _set_run_font(p_type.add_run("ОТЧЁТ"), size_pt=16, bold=True)

    p_sub = doc.add_paragraph()
    p_sub.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_sub.paragraph_format.space_after = Pt(14)
    _set_run_font(p_sub.add_run(f"по дисциплине «{report_type}»"), size_pt=14, bold=True)

    p_desc = doc.add_paragraph()
    p_desc.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_desc.paragraph_format.space_after = Pt(16)
    _set_run_font(p_desc.add_run(subtitle), size_pt=12.5, italic=True)

    p_topic = doc.add_paragraph()
    p_topic.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_topic.paragraph_format.space_after = Pt(24)
    _set_run_font(
        p_topic.add_run("Тема ВКР: «Исследование методов отслеживания людей в видеопотоке с нескольких камер»"),
        size_pt=13,
        bold=True,
    )

    for _ in range(3):
        doc.add_paragraph().paragraph_format.space_after = Pt(10)

    # Right-aligned signature block
    sig_lines = [
        "Выполнил: студент 4 курса",
        "Шляпин Илья Семенович  ____________________",
        "",
        "Научный руководитель:",
        "Щаников Сергей Андреевич  ____________________",
    ]
    for line in sig_lines:
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        p.paragraph_format.space_after = Pt(4)
        _set_run_font(p.add_run(line), size_pt=12)

    for _ in range(3):
        doc.add_paragraph().paragraph_format.space_after = Pt(8)

    p_city = doc.add_paragraph()
    p_city.alignment = WD_ALIGN_PARAGRAPH.CENTER
    _set_run_font(p_city.add_run("Долгопрудный, 2026"), size_pt=12)

    doc.add_page_break()


def _add_heading_1(doc: Document, text: str) -> None:
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(14)
    p.paragraph_format.space_after = Pt(6)
    p.paragraph_format.keep_with_next = True
    _set_run_font(p.add_run(text), size_pt=14, bold=True, color=RGBColor(0x0F, 0x27, 0x44))


def _add_heading_2(doc: Document, text: str) -> None:
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(10)
    p.paragraph_format.space_after = Pt(4)
    p.paragraph_format.keep_with_next = True
    _set_run_font(p.add_run(text), size_pt=12.5, bold=True, color=RGBColor(0x1E, 0x64, 0xB5))


def _add_para(doc: Document, text: str, bold_prefix: str | None = None, indent: bool = True) -> None:
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    p.paragraph_format.line_spacing = 1.5
    p.paragraph_format.space_after = Pt(4)
    if indent:
        p.paragraph_format.first_line_indent = Cm(1.25)
    if bold_prefix:
        _set_run_font(p.add_run(bold_prefix), size_pt=12, bold=True)
    _set_run_font(p.add_run(text), size_pt=12)


def _add_bullet(doc: Document, lead: str, body: str) -> None:
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    p.paragraph_format.line_spacing = 1.35
    p.paragraph_format.left_indent = Cm(0.8)
    p.paragraph_format.space_after = Pt(3)
    _set_run_font(p.add_run("•  " + lead + (" " if lead else "")), size_pt=12, bold=True)
    _set_run_font(p.add_run(body), size_pt=12)


def _set_cell_shading(cell, hex_color: str) -> None:
    shading = parse_xml(f'<w:shd {nsdecls("w")} w:fill="{hex_color}"/>')
    cell._tc.get_or_add_tcPr().append(shading)


def _set_table_borders(table) -> None:
    tblPr = table._tbl.tblPr
    borders = parse_xml(
        f'<w:tblBorders {nsdecls("w")}>'
        f'<w:top w:val="single" w:sz="6" w:space="0" w:color="{BORDER_HEX}"/>'
        f'<w:bottom w:val="single" w:sz="6" w:space="0" w:color="{BORDER_HEX}"/>'
        f'<w:left w:val="single" w:sz="4" w:space="0" w:color="{BORDER_HEX}"/>'
        f'<w:right w:val="single" w:sz="4" w:space="0" w:color="{BORDER_HEX}"/>'
        f'<w:insideH w:val="single" w:sz="4" w:space="0" w:color="{BORDER_HEX}"/>'
        f'<w:insideV w:val="single" w:sz="4" w:space="0" w:color="{BORDER_HEX}"/>'
        f"</w:tblBorders>"
    )
    tblPr.append(borders)


def _add_table(
    doc: Document,
    caption: str,
    headers: List[str],
    rows: List[List[str]],
    col_widths_cm: List[float],
    font_size: float = 9.5,
    highlight_rows: set[int] | None = None,
) -> None:
    cap = doc.add_paragraph()
    cap.paragraph_format.space_before = Pt(8)
    cap.paragraph_format.space_after = Pt(3)
    cap.paragraph_format.keep_with_next = True
    _set_run_font(cap.add_run(caption), size_pt=11, bold=True)

    table = doc.add_table(rows=len(rows) + 1, cols=len(headers))
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    _set_table_borders(table)

    # Header
    hdr_row = table.rows[0]
    trPr = hdr_row._tr.get_or_add_trPr()
    trPr.append(parse_xml(f'<w:tblHeader {nsdecls("w")}/>'))
    for idx, h_txt in enumerate(headers):
        cell = hdr_row.cells[idx]
        cell.width = Cm(col_widths_cm[idx])
        _set_cell_shading(cell, NAVY_HEX)
        p = cell.paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.LEFT if idx == 0 else WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.space_before = Pt(2)
        p.paragraph_format.space_after = Pt(2)
        _set_run_font(p.add_run(h_txt), size_pt=font_size, bold=True, color=RGBColor(0xFF, 0xFF, 0xFF))

    for r_idx, row in enumerate(rows):
        trow = table.rows[r_idx + 1]
        is_hi = highlight_rows is not None and r_idx in highlight_rows
        bg = HI_ROW_HEX if is_hi else (ALT_ROW_HEX if r_idx % 2 == 1 else "FFFFFF")
        for c_idx, val in enumerate(row):
            cell = trow.cells[c_idx]
            cell.width = Cm(col_widths_cm[c_idx])
            if bg != "FFFFFF":
                _set_cell_shading(cell, bg)
            p = cell.paragraphs[0]
            p.alignment = WD_ALIGN_PARAGRAPH.LEFT if (c_idx == 0 or len(val) > 18) else WD_ALIGN_PARAGRAPH.CENTER
            p.paragraph_format.space_before = Pt(1.5)
            p.paragraph_format.space_after = Pt(1.5)
            _set_run_font(p.add_run(val), size_pt=font_size, bold=(c_idx == 0))

    sp = doc.add_paragraph()
    sp.paragraph_format.space_after = Pt(4)


def _add_figure(doc: Document, img_path: Path, caption: str, width_in: float = 6.1) -> None:
    p_img = doc.add_paragraph()
    p_img.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_img.paragraph_format.space_before = Pt(6)
    p_img.paragraph_format.space_after = Pt(3)
    p_img.paragraph_format.keep_with_next = True
    p_img.add_run().add_picture(str(img_path), width=Inches(width_in))

    p_cap = doc.add_paragraph()
    p_cap.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_cap.paragraph_format.space_after = Pt(8)
    _set_run_font(p_cap.add_run(caption), size_pt=10.5, italic=True)


# ---------------------------------------------------------------------------
# Report 1: Учебная практика НИР (Theoretical Part)
# ---------------------------------------------------------------------------
def build_theoretical_report(out_path: Path) -> None:
    doc = _init_gost_doc()
    _add_title_page(
        doc,
        report_type="Учебная практика НИР",
        subtitle="Теоретическая часть выпускной квалификационной работы: обзор нейросетевых архитектур, методов отслеживания людей и методологии многокамерного тестирования",
    )

    _add_heading_1(doc, "Введение")
    _add_para(
        doc,
        "В рамках учебной практики НИР выполнена теоретическая и методологическая проработка выпускной квалификационной работы бакалавра по теме «Исследование методов отслеживания людей в видеопотоке с нескольких камер» (Multi-Target Multi-Camera Tracking, MTMCT). Основное внимание уделено систематизации современных нейросетевых архитектур детекции, однокамерного отслеживания (Single-Camera Tracking, SCT), реидентификации внешности (Person Re-Identification, ReID) и межкамерного сопоставления траекторий (Inter-Camera Tracking, ICT), а также разработке протокола корректного сравнительного эксперимента.",
    )
    _add_para(
        doc,
        "Актуальность задачи обусловлена широким внедрением распределённых систем интеллектуального видеонаблюдения (торговые центры, транспортные узлы, городская инфраструктура), где требуется не просто обнаруживать и отслеживать пешеходов в границах одной камеры, но и сохранять сквозной глобальный идентификатор при переходах между несколькими камерами с перекрывающимися и неперекрывающимися полями зрения, в условиях плотных толп, частых перекрытий и пониженной частоты кадров (5–15 к/с).",
    )

    _add_heading_1(doc, "1. Обзор исследованных нейросетевых архитектур и методов")
    _add_para(
        doc,
        "По итогам анализа 27 научных источников (конференции CVPR, ICCV, ECCV, WACV, AAAI, ICIP и журналы IJCV, IEEE TMM, IEEE TIP, MVA) сформулирована двухкаскадная архитектура исследования SCT → ICT, разделяющая однокамерное формирование локальных треклетов и глобальную межкамерную ассоциацию.",
    )

    _add_heading_2(doc, "1.1. Исследованные нейросети и алгоритмы Каскада 1 (SCT)")
    _add_bullet(doc, "Нейросети детекции людей:", "одностадийные детекторы семейства YOLOv8 (модели YOLOv8s и облегчённая YOLOv8n) для оценки чувствительности трекеров к качеству детекций; дополнительно проработан детектор YOLOX (предобученный на CrowdHuman) для выравнивания на этапе весеннего бенчмарка.")
    _add_bullet(doc, "Motion-only Tracking-by-Detection (TbD):", "SORT (фильтр Калмана + IoU + венгерский алгоритм), ByteTrack (двухэтапная ассоциация высокоуверенных и низкоуверенных боксов при частичных перекрытиях), OC-SORT (Observation-Centric KF с модулями ORU, OCM и OCR для снижения дрейфа после окклюзии).")
    _add_bullet(doc, "Motion + ReID + CMC TbD:", "DeepSORT (каскадное сопоставление с метрикой Махаланобиса и ReID), BoT-SORT (уточнённый фильтр Калмана по ширине и высоте бокса + компенсация движения камеры SOF + опциональный ReID), StrongSORT (адаптивный шум измерений NSA KF, EMA-обновление признаков и ECC-выравнивание камеры), Deep OC-SORT (адаптивное взвешивание ReID по уверенности детекции), Hybrid-SORT (использование слабых признаков — уверенности и высоты бокса), BoostTrack (DLO/DUO-бустинг уверенности детекций по согласованности с треками).")
    _add_bullet(doc, "Альтернативные парадигмы:", "FairMOT (совместная архитектура детекции и ReID-ветки на базе CenterNet — парадигма JDE) и MOTRv2 (end-to-end трансформерное отслеживание через track queries с бустингом от предобученного YOLOX).")

    _add_table(
        doc,
        "Таблица 1. Систематизация исследованных методов однокамерного отслеживания (Каскад 1)",
        ["Метод", "Год", "Парадигма", "Модель движения", "ReID", "CMC", "Ключевой механизм"],
        [
            ["SORT", "2016", "TbD (motion)", "KF (const vel.)", "Нет", "Нет", "Базовая связка KF + IoU + Hungarian"],
            ["DeepSORT", "2017", "TbD (motion+ReID)", "KF + Mahalanobis", "Да", "Нет", "Каскадное сопоставление с ReID"],
            ["FairMOT", "2021", "JDE", "KF", "Встр.", "Нет", "Anchor-free CenterNet + ReID-ветка"],
            ["ByteTrack", "2022", "TbD (motion)", "KF", "Нет", "Нет", "Двухэтапный подбор low-score боксов"],
            ["OC-SORT", "2023", "TbD (motion)", "Observation-Centric KF", "Нет", "Нет", "ORU, OCM (направление) и OCR"],
            ["BoT-SORT", "2022", "TbD (motion+ReID+CMC)", "Уточнённый KF (w, h)", "Опц.", "SOF", "ByteTrack + глобальная CMC + ReID"],
            ["StrongSORT", "2023", "TbD (motion+ReID+CMC)", "NSA KF", "EMA", "ECC", "Адаптивный шум измерений + ECC CMC"],
            ["Deep OC-SORT", "2023", "TbD (motion+ReID+CMC)", "Observation-Centric KF", "Адапт.", "SOF", "Динамическое взвешивание ReID"],
            ["Hybrid-SORT", "2024", "TbD (weak cues)", "OC-KF + слабые признаки", "Опц.", "Да", "Учёт высоты бокса и уверенности"],
            ["BoostTrack", "2024", "TbD (motion+ReID+CMC)", "KF + бустинг уверен.", "Да", "ECC", "DLO/DUO-бустинг по согласованности"],
            ["MOTRv2", "2023", "End-to-End Transformer", "Track queries", "Неявн.", "Нет", "Бустинг MOTR предложениями YOLOX"],
        ],
        col_widths_cm=[2.3, 1.0, 2.8, 2.7, 1.2, 1.1, 5.4],
        font_size=8.8,
        highlight_rows={3, 5, 6, 9},
    )

    _add_heading_2(doc, "1.2. Исследованные нейросети ReID и методы Каскада 2 (MTMCT)")
    _add_bullet(doc, "OSNet (Omni-Scale Network, ICCV 2019):", "компактная многомасштабная свёрточная нейросеть с модулем Unified Aggregation Gate для совместного кодирования глобальных и локальных деталей одежды. Вариант OSNet x0.25 (MSMT17) выбран базовым ReID-энкодером стенда.")
    _add_bullet(doc, "TransReID (ICCV 2021):", "трансформерная архитектура на базе ViT с модулями Jigsaw Patch Module и Side Information Embeddings для учёта индекса камеры и ракурса съёмки.")
    _add_bullet(doc, "k-Reciprocal Re-ranking (CVPR 2017):", "алгоритм переранжирования матрицы косинусных расстояний через расстояние Жаккара по множествам взаимных k-ближайших соседей.")
    _add_bullet(doc, "Методы неперекрывающихся камер:", "DeepCC (обучение ReID-признаков с триплетным майнингом и корреляционной кластеризацией) и TRACTA (Tracklet-to-Target Assignment через факторизацию RNMF с ограничениями одновременного присутствия).")
    _add_bullet(doc, "Методы перекрывающихся откалиброванных камер:", "MVDet и EarlyBird (перспективное проецирование карт признаков на плоскость пола Bird's-Eye View — BEV), а также графовая оптимизация LMGP (Lifted Multicut с 3D-геометрическими проекциями).")

    _add_heading_1(doc, "2. Выбор наборов данных, метрик и протокола честного тестирования")
    _add_para(
        doc,
        "Для исключения методической ошибки смешивания вклада детектора и трекера в работе сформулирован протокол честного тестирования: детектор запускается однократно на всей выборке, полученные боксы (с низким порогом conf >= 0.05 для поддержки двухэтапной ассоциации) кэшируются на диск, и все сравниваемые трекеры получают идентичный вход. В качестве стандартных наборов данных отобраны MOT17 (валидационный сплит half-val для статичных и подвижных камер), MOT20 (экстремально плотные CCTV-толпы), DanceTrack (нелинейные траектории в схожей одежде), WILDTRACK (7 синхронизированных HD-камер с перекрывающимися полями зрения) и MMPTrack (плотная разметка в многокамерных помещениях). Классический набор DukeMTMC исключён из исследования ввиду официального отзыва авторами по этическим соображениям.",
    )
    _add_para(
        doc,
        "Оценка Каскада 1 выполняется по современной метрике HOTA = √(DetA · AssA) (усреднение по 19 порогам IoU), позволяющей отделить точность детекции (DetA) от качества удержания идентификатора (AssA), в связке с IDF1, MOTA, IDSW, Frag и раздельным замером скорости (Detector FPS, Tracker FPS, E2E FPS). Для Каскада 2 используются кросс-камерные метрики Pairwise Precision / Recall / F1, Rank-1 и контроль числа нарушений пространственно-временных ограничений cannot-link.",
    )

    _add_heading_1(doc, "3. Подготовка глав диплома и структура ВКР")
    _add_para(
        doc,
        "По материалам анализа литературы подготовлен структурированный черновик дипломной работы, размещённый в репозитории проекта (docs/thesis_draft.md). Распределение готовности разделов на момент отчёта приведено в таблице 2.",
    )
    _add_table(
        doc,
        "Таблица 2. Текущая готовность разделов выпускной квалификационной работы",
        ["Раздел ВКР", "Содержание проделанной теоретической и методической работы", "Готовность"],
        [
            ["Введение", "Сформулированы актуальность MTMCT, цель, 5 задач и 5 исследовательских вопросов (RQ1–RQ5)", "80%"],
            ["Глава 1 (обзорная)", "Обзор 27 статей, таксономия SCT/ReID/MTMCT, сводная таблица 11 трекеров, датасеты и метрики", "~70%"],
            ["Глава 2 (теоретическая)", "Математическое описание KF/NSA-KF/OC-KF, SOF/ECC CMC, OSNet, k-reciprocal re-ranking и протокол тестов", "~60%"],
            ["Глава 3 (эксперименты)", "Оформлены результаты пилота SCT (8 трекеров, стресс-тесты) и пилота ICT; запланированы полные бенчмарки", "~35%"],
        ],
        col_widths_cm=[3.6, 10.7, 2.2],
        font_size=10,
    )

    _add_heading_1(doc, "Заключение")
    _add_para(
        doc,
        "В ходе учебной практики НИР полностью сформирована теоретическая база исследования: изучены и систематизированы 27 профильных научных публикаций, выбраны ключевые нейросетевые архитектуры детекции, трекинга и реидентификации для двухкаскадной системы MTMCT, обоснованы метрики оценки и составлен протокол честного тестирования. Подготовлены обзорная (Глава 1) и теоретико-методологическая (Глава 2) части черновика диплома, опубликованные в репозитории: https://github.com/isshlyapin/fqw/blob/main/docs/thesis_draft.md.",
    )

    _add_heading_1(doc, "Список использованных источников")
    for idx, ref in enumerate(REFERENCES_GOST, 1):
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.LEFT
        p.paragraph_format.line_spacing = 1.25
        p.paragraph_format.space_after = Pt(2)
        p.paragraph_format.left_indent = Cm(0.75)
        p.paragraph_format.first_line_indent = Cm(-0.75)
        _set_run_font(p.add_run(f"{idx}. {ref}"), size_pt=10.5)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    doc.save(str(out_path))
    print(f"Saved theoretical report: {out_path} ({out_path.stat().st_size / 1024:.0f} KB)")


# ---------------------------------------------------------------------------
# Report 2: Производственная практика НИР (Practical Part)
# ---------------------------------------------------------------------------
def build_practical_report(out_path: Path, repo_root: Path = Path(".")) -> None:
    doc = _init_gost_doc()
    _add_title_page(
        doc,
        report_type="Производственная практика НИР",
        subtitle="Практическая часть выпускной квалификационной работы: разработка программного стенда и проведение пилотных экспериментов для систем однокамерного и многокамерного отслеживания людей",
    )

    _add_heading_1(doc, "Введение")
    _add_para(
        doc,
        "В рамках производственной практики НИР разработан воспроизводимый экспериментальный стенд на языке Python (репозиторий https://github.com/isshlyapin/fqw) и проведена серия пилотных экспериментов по оценке качества, вычислительной скорости и устойчивости современных методов отслеживания людей применительно к задачам видеонаблюдения с одной и нескольких камер.",
    )

    _add_heading_1(doc, "1. Реализованный программный стенд и верификация кода")
    _add_para(
        doc,
        "Экспериментальный стенд выполнен в виде модульного пакета src/mot_bench/ под управлением менеджера окружения uv (Python 3.12, PyTorch, Ultralytics, BoxMOT 26.0, SciPy, OpenCV, Matplotlib) на аппаратной платформе Apple M4 Pro (48 ГБ унифицированной памяти, ускорение инференса на MPS). В составе стенда реализованы следующие программные компоненты:",
    )
    _add_bullet(doc, "src/mot_bench/datasets.py:", "выборочный загрузчик последовательностей MOT17 по протоколу HTTP Range и формирование валидационного сплита half-val (1 238 кадров Full HD 1920×1080 @ 30 FPS по трём контрастным сценам: MOT17-04, MOT17-09, MOT17-11).")
    _add_bullet(doc, "src/mot_bench/detector.py:", "модуль единого детектора (YOLOv8s и YOLOv8n, класс person, conf >= 0.05, imgsz=960) с кэшированием предсказаний на диск и точным замером времени инференса (72.7 FPS для YOLOv8s и 120.3 FPS для YOLOv8n).")
    _add_bullet(doc, "src/mot_bench/trackers.py:", "унифицированная фабрика 8 алгоритмов Каскада 1: авторская реализация VanillaSORT на базе FilterPy, а также ByteTrack, OC-SORT, BoT-SORT (без ReID и с ReID), Deep OC-SORT, StrongSORT и BoostTrack с единым лёгким ReID-энкодером OSNet x0.25 (MSMT17).")
    _add_bullet(doc, "src/mot_bench/metrics.py:", "точная реализация расчёта HOTA, DetA, AssA, LocA (по 19 порогам IoU), CLEAR MOT (MOTA, IDSW, Frag) и IDF1 с предобработкой и фильтрацией дистракторных областей по спецификации TrackEval.")
    _add_bullet(doc, "src/mot_bench/benchmark.py и plotting.py:", "раннер честного бенчмарка с раздельным профилированием детектора и трекера, автоматизированными стресс-тестами и генерацией 7 аналитических графиков и визуализаций.")
    _add_bullet(doc, "src/mot_bench/mtmct.py:", "прототип Каскада 2 (Inter-Camera Tracking, ICT) для межкамерного сопоставления треклетов: извлечение и усреднение эмбеддингов OSNet x0.25, матрица косинусных расстояний, алгоритм k-reciprocal re-ranking, пространственно-временная матрица ограничений cannot-link и ограниченная агломеративная кластеризация O(N²).")
    _add_bullet(doc, "Модульное тестирование (tests/):", "написаны и успешно пройдены три набора автотестов (test_metrics.py, test_trackers.py, test_mtmct.py), проверяющих корректность метрик, отсутствие слияния cannot-link пар и работу трекеров.")

    _add_heading_1(doc, "2. Результаты пилотного бенчмарка Каскада 1 (MOT17 half-val)")
    _add_para(
        doc,
        "Все 8 трекеров были запущены на идентичных кэшированных детекциях YOLOv8s по суммарно 31 645 эталонным объектам трёх сцен видеонаблюдения (статичная верхняя CCTV-камера MOT17-04, уличная камера с сильными перекрытиями MOT17-09 и подвижная камера в торговом центре MOT17-11). Сводные результаты приведены в таблице 1 и на рисунках 1–2.",
    )

    df_overall = pd.read_csv(repo_root / "results" / "pilot" / "overall_metrics.csv")
    rows_sct = [
        [
            r["tracker"], r["category"], f"{r['HOTA']:.2f}", f"{r['DetA']:.2f}", f"{r['AssA']:.2f}",
            f"{r['IDF1']:.2f}", f"{r['MOTA']:.2f}", str(int(r["IDSW"])), f"{r['tracker_fps']:.1f}", f"{r['e2e_fps']:.1f}",
        ]
        for _, r in df_overall.iterrows()
    ]
    _add_table(
        doc,
        "Таблица 1. Сводное сравнение 8 трекеров на MOT17 half-val (30 FPS, единый детектор YOLOv8s)",
        ["Трекер", "Класс", "HOTA", "DetA", "AssA", "IDF1", "MOTA", "IDSW ↓", "Trk FPS", "E2E FPS"],
        rows_sct,
        col_widths_cm=[2.6, 2.5, 1.2, 1.2, 1.2, 1.2, 1.2, 1.2, 2.1, 2.1],
        font_size=8.8,
        highlight_rows={1, 3, 4, 6},
    )

    fig_dir = repo_root / "results" / "pilot" / "figures"
    _add_figure(doc, fig_dir / "pareto_hota_fps.png", "Рисунок 1. Парето-фронт «точность (HOTA / AssA) — скорость трекера» на MOT17 half-val.", width_in=6.2)
    _add_figure(doc, fig_dir / "per_scene_comparison.png", "Рисунок 2. Разрез качества HOTA и числа переключений IDSW по типам сцен видеонаблюдения.", width_in=6.0)

    _add_para(
        doc,
        "Эксперимент выявил два принципиальных эффекта. Во-первых, по чистой ассоциации (AssA) победил StrongSORT (62.17%), но из-за высокого порога детекции (0.6 по умолчанию) он проиграл по DetA (36.98% против 42.16% у ByteTrack) и уступил по итоговой HOTA (47.85% против 50.44% у BoT-SORT +ReID). Во-вторых, польза ReID зависит от ракурса: на статичной верхней камере MOT17-04 ReID даёт лишь +0.02 п.п. HOTA, замедляя трекер в 38 раз (761 → 19.8 FPS), тогда как на крупном плане MOT17-09 BoT-SORT (+ReID) прибавляет +2.67 п.п. HOTA, а на подвижной камере MOT17-11 StrongSORT (ECC CMC + EMA ReID) опережает конкурентов на +6.3 п.п. HOTA.",
    )

    _add_heading_1(doc, "3. Результаты стресс-тестов видеонаблюдения")
    _add_para(
        doc,
        "Проведены три серии стресс-тестов: (1) деградация частоты кадров 30 → 15 → 10 → 5 FPS; (2) замена детектора на облегчённый YOLOv8n (120.3 FPS против 72.7 FPS у YOLOv8s); (3) профилирование задержки кадра при росте числа людей N до 70+ человек.",
    )
    _add_figure(doc, fig_dir / "fps_degradation.png", "Рисунок 3. Деградация HOTA и AssA при прореживании частоты кадров потока (30 → 5 FPS).", width_in=6.2)
    _add_figure(doc, fig_dir / "detector_sensitivity.png", "Рисунок 4. Сравнение чувствительности трекеров к замене детектора YOLOv8s на YOLOv8n.", width_in=6.0)
    _add_figure(doc, fig_dir / "scalability_latency.png", "Рисунок 5. Зависимость задержки трекера (мс/кадр) от числа обнаруженных людей N.", width_in=5.5)

    _add_para(
        doc,
        "При падении потока до 5 к/с motion-only методы теряют устойчивость (SORT: −3.75 п.п. HOTA и 72 IDSW; ByteTrack: −3.51 п.п. и 59 IDSW), тогда как Deep OC-SORT теряет лишь −0.84 п.п., BoT-SORT (+ReID) удерживает максимум HOTA (48.45%), а BoostTrack обеспечивает минимум переключений (IDSW = 17), причём задержка ReID (~30 мс) свободно укладывается в 200-мс бюджет кадра на 5 FPS. При переходе к лёгкому детектору YOLOv8n наименьшее падение показал BoostTrack (−3.43 п.п. HOTA за счёт DLO/DUO-бустинга против −5.1…−5.9 п.п. у остальных).",
    )

    _add_heading_1(doc, "4. Прототип Каскада 2: межкамерная ассоциация (ICT)")
    _add_para(
        doc,
        "Для проверки модуля межкамерного сопоставления (src/mot_bench/mtmct.py) выполнен пилотный эксперимент на виртуальном двухкамерном сплите реальных последовательностей MOT17 half-val (ранний сегмент cam_A — первые 40% кадров, слепая зона — 10%, поздний сегмент cam_B — последние 50%). Всего извлечено 185 треклетов (131 уникальный пешеход, 54 кросс-камерные пары). Данный тест выступает контролируемым sanity-check пайплайна в едином домене освещения; полноценная валидация при смене ракурсов между физически разными камерами запланирована на весенний семестр на датасетах WILDTRACK и MMPTrack.",
    )

    df_ict = pd.read_csv(repo_root / "results" / "mtmct_pilot" / "ict_ablation.csv")
    rows_ict = [
        [
            r["method"], f"{r['best_tau']:.2f}", f"{r['rank1']:.2f}",
            f"{r['cross_precision']:.2f}", f"{r['cross_recall']:.2f}", f"{r['cross_f1']:.2f}", str(int(r["cl_violations"])),
        ]
        for _, r in df_ict.iterrows()
    ]
    _add_table(
        doc,
        "Таблица 2. Абляция алгоритма межкамерной ассоциации ICT (OSNet x0.25, виртуальный 2-камерный сплит MOT17)",
        ["Конфигурация", "Оптим. τ*", "Rank-1, %", "Precision, %", "Recall, %", "Pairwise F1, %", "Нарушения ST"],
        rows_ict,
        col_widths_cm=[4.8, 1.8, 2.0, 2.1, 2.0, 2.2, 1.6],
        font_size=9.2,
        highlight_rows={2},
    )

    _add_figure(doc, repo_root / "results" / "mtmct_pilot" / "ict_ablation.png", "Рисунок 6. Результаты абляции Каскада 2 (ICT) и матрица расстояний для кросс-камерных пар MOT17-09.", width_in=6.2)

    _add_para(
        doc,
        "Усреднение ReID-признаков по 15 кадрам треклета подняло Rank-1 с 54.63% до 75.93% (+21.30 п.п.), а добавление пространственно-временных ограничений cannot-link увеличило Pairwise F1 с 50.00% до 72.57% (+22.57 п.п.) при полном отсутствии нарушений ограничений. Отмечено, что k-reciprocal re-ranking (k1=8) на малой 2-камерной выборке незначительно снизил F1 (до 67.86%) из-за захвата похожих прохожих при отсутствии множественной галереи в других ракурсах — этот эффект будет детально исследован на 4–6-камерном бенчмарке MMPTrack.",
    )

    _add_heading_1(doc, "Заключение")
    _add_para(
        doc,
        "В ходе производственной практики НИР разработан и протестирован полноценный программный стенд для сравнительного анализа систем однокамерного и многокамерного трекинга людей, выполнены пилотные эксперименты обоих каскадов и стресс-тесты видеонаблюдения. Исходный код, таблицы результатов, графики и исполняемый прототип размещены в открытом доступе: репозиторий https://github.com/isshlyapin/fqw, интерактивный ноутбук https://github.com/isshlyapin/fqw/blob/main/notebooks/pilot_benchmark.ipynb.",
    )

    out_path.parent.mkdir(parents=True, exist_ok=True)
    doc.save(str(out_path))
    print(f"Saved practical report: {out_path} ({out_path.stat().st_size / 1024:.0f} KB)")


def main() -> None:
    build_theoretical_report(Path("docs/Отчет_Учебная_практика_НИР.docx"))
    build_practical_report(Path("docs/Отчет_Производственная_практика_НИР.docx"), Path("."))


if __name__ == "__main__":
    main()
