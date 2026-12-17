"""Generate concise 6-slide presentation for MIPT NIR & Practice online defense.

Outputs:
- docs/nir_presentation.pptx  (16:9 editable PowerPoint / Keynote / Google Slides)
- docs/nir_presentation.html  (standalone HTML5 deck with embedded images & 16:9 print PDF)
"""

from __future__ import annotations

from pathlib import Path

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.util import Inches

from mot_bench.make_presentation import (
    AMBER,
    BLUE,
    CYAN,
    NAVY,
    RED,
    TEAL,
    WHITE,
    _add_card,
    _add_header_footer,
    _add_picture_fit,
    _add_rect,
    _add_styled_table,
    _add_textbox,
    _encode_image_data_uri,
    _set_slide_bg,
)


def build_nir_pptx(fig_dir_sct: Path, fig_dir_ict: Path, out_path: Path) -> None:
    prs = Presentation()
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)
    blank = prs.slide_layouts[6]
    total_slides = 6

    # ===================================================================
    # Slide 1: Title Slide
    # ===================================================================
    s1 = prs.slides.add_slide(blank)
    _set_slide_bg(s1, NAVY)
    _add_rect(s1, 0, 0, 0.28, 7.5, BLUE)
    _add_rect(s1, 0.28, 0, 0.08, 7.5, CYAN)
    _add_rect(s1, 0.95, 1.10, 2.6, 0.06, CYAN)

    _add_textbox(
        s1, 0.95, 1.32, 11.2, 0.35,
        "МФТИ • 4 КУРС • ЗАЧЁТ ПО НИР И ПРАКТИКЕ (ДЕКАБРЬ 2026)",
        font_size=12, bold=True, color=CYAN,
    )
    _add_textbox(
        s1, 0.95, 1.82, 11.5, 1.75,
        "Исследование методов отслеживания людей в видеопотоке с нескольких камер",
        font_size=34, bold=True, color=WHITE,
    )
    _add_textbox(
        s1, 0.95, 3.60, 10.8, 0.85,
        "Двухкаскадная архитектура (SCT → ICT), протокол честного тестирования, пилотные эксперименты и готовность глав ВКР",
        font_size=17, color=RGBColor(0xCB, 0xD5, 0xE1),
    )

    pills = [
        ("Обзор: 27 статей", "YOLOv8/YOLOX, 11 трекеров, ReID, MTMCT"),
        ("Каскад 1 (SCT)", "8 трекеров на MOT17 half-val + стресс-тесты"),
        ("Каскад 2 (ICT)", "Прототип на OSNet + ST + Re-ranking"),
        ("Готовность ВКР", "Гл.1 ~70% • Гл.2 ~60% • Гл.3 ~35%"),
    ]
    for idx, (k, v) in enumerate(pills):
        px = 0.95 + idx * 2.95
        _add_rect(s1, px, 4.92, 2.75, 1.05, RGBColor(0x16, 0x35, 0x5C), line_color=BLUE, line_pt=1.0, rounded=True)
        _add_textbox(s1, px + 0.14, 5.03, 2.48, 0.34, k, font_size=15, bold=True, color=CYAN)
        _add_textbox(s1, px + 0.14, 5.39, 2.48, 0.50, v, font_size=10.5, color=RGBColor(0xE2, 0xE8, 0xF0))

    _add_textbox(
        s1, 0.95, 6.48, 11.5, 0.45,
        "Выполнил: [Ф.И.О. студента], гр. [Группа]   |   Научный руководитель: [Ф.И.О. научного руководителя]   |   github.com/isshlyapin/fqw",
        font_size=11.5, color=RGBColor(0x94, 0xA3, 0xB8),
    )

    # ===================================================================
    # Slide 2: Architecture, Motivation & Thesis Readiness
    # ===================================================================
    s2 = prs.slides.add_slide(blank)
    _add_header_footer(s2, "1. Постановка и архитектура", "Двухкаскадная схема MTMCT (SCT → ICT) и текущая готовность ВКР", 2, total=total_slides)

    _add_card(
        s2, 0.55, 1.22, 6.10, 2.75, BLUE,
        "Цель и методологический принцип",
        body_items=[
            ("Цель ВКР:", "корректно сравнить современные методы одно- и многокамерного отслеживания людей в видеонаблюдении и выработать рекомендации под сценарии съёмки."),
            ("Изоляция детектора:", "единый детектор (YOLOv8s / YOLOv8n) с кэшированием боксов на диск — все трекеры получают 100% одинаковый вход; время детектора и трекера замеряется раздельно."),
        ],
        body_size=11.8,
    )

    _add_card(
        s2, 0.55, 4.15, 6.10, 2.75, TEAL,
        "Двухкаскадный пайплайн исследования",
        body_items=[
            ("Каскад 1 — Single-Camera Tracking (SCT):", "8 трекеров (SORT, ByteTrack, OC-SORT, BoT-SORT ±ReID, Deep OC-SORT, StrongSORT, BoostTrack); оценка по HOTA = √(DetA·AssA), IDF1, MOTA, IDSW, FPS."),
            ("Каскад 2 — Inter-Camera Tracking (ICT):", "агрегация эмбеддингов OSNet x0.25 по треклету, k-reciprocal re-ranking, пространственно-временные ограничения cannot-link и агломеративная кластеризация."),
        ],
        body_size=11.8,
    )

    _add_card(
        s2, 6.88, 1.22, 5.90, 2.75, AMBER,
        "Теоретическая проработка (Учебная практика НИР)",
        body_items=[
            ("Обзор 27 научных источников:", "детекторы (YOLOv8, YOLOX), трекеры TbD / JDE / MOTRv2, модели ReID (OSNet, TransReID), методы MTMCT (DeepCC, TRACTA, MVDet, LMGP, EarlyBird)."),
            ("Выбор бенчмарков:", "MOT17, MOT20, DanceTrack, WILDTRACK, MMPTrack (DukeMTMC исключён как отозванный по этическим причинам)."),
        ],
        body_size=11.8,
    )

    _add_styled_table(
        s2, 6.88, 4.15, 5.90, 2.75,
        ["Раздел / компонент ВКР", "Готовность"],
        [
            ["Глава 1. Обзор нейросетей SCT, ReID и MTMCT (27 источников)", "~70%"],
            ["Глава 2. Математическое описание методов и протокол тестов", "~60%"],
            ["Глава 3. Пилотные эксперименты Каскадов 1–2 и стресс-тесты", "~35%"],
            ["Программный стенд src/mot_bench/ + 3 набора автотестов", "~75%"],
        ],
        col_widths=[4.65, 1.25],
        font_size=10.5,
        highlight_rows={0, 3},
        bold_cells={(0, 1), (1, 1), (2, 1), (3, 1)},
    )

    # ===================================================================
    # Slide 3: Cascade 1 (SCT) — Pareto & Table
    # ===================================================================
    s3 = prs.slides.add_slide(blank)
    _add_header_footer(s3, "2. Каскад 1 (SCT)", "Сводное сравнение 8 трекеров на MOT17 half-val (единый детектор YOLOv8s)", 3, total=total_slides)

    _add_picture_fit(s3, fig_dir_sct / "pareto_hota_fps.png", 0.45, 1.10, 12.43, 3.22)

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
        s3, 0.55, 4.44, 12.23, 2.54,
        headers_p, rows_p,
        col_widths=[1.95, 1.75, 0.95, 0.95, 0.95, 0.95, 0.95, 0.95, 1.42, 1.41],
        font_size=9.5,
        highlight_rows={1, 3, 4, 6},
        bold_cells={(0, 8), (0, 9), (1, 3), (3, 6), (3, 7), (4, 2), (4, 5), (6, 4)},
    )

    # ===================================================================
    # Slide 4: CCTV Stress-Tests (Scenes, FPS 30->5, Light Detector)
    # ===================================================================
    s4 = prs.slides.add_slide(blank)
    _add_header_footer(s4, "3. Стресс-тесты видеонаблюдения", "Влияние ракурса камеры, прореживания FPS (30 → 5 к/с) и детектора", 4, total=total_slides)

    _add_picture_fit(s4, fig_dir_sct / "per_scene_comparison.png", 0.45, 1.12, 6.20, 3.92)
    _add_picture_fit(s4, fig_dir_sct / "fps_degradation.png", 6.72, 1.12, 6.16, 3.92)

    _add_card(
        s4, 0.55, 5.16, 3.92, 1.80, BLUE,
        "1. Ракурс камеры (30 FPS)",
        body_text="Статичная CCTV сверху (MOT17-04): ReID даёт +0.02 п.п. HOTA, но замедляет трекер в 38× (761→19.8 FPS). Подвижная камера (MOT17-11): StrongSORT (ECC+EMA ReID) выигрывает +6.3 п.п. HOTA.",
        title_size=11.8, body_size=10.3,
    )
    _add_card(
        s4, 4.70, 5.16, 3.92, 1.80, RED,
        "2. Низкий FPS потока (30 → 5 к/с)",
        body_text="Motion-only теряют −3.5…−3.8 п.п. (до 72 IDSW), а Deep OC-SORT теряет лишь −0.84 п.п., BoostTrack даёт 17 IDSW. На 5–10 FPS задержка ReID (~30 мс) укладывается в бюджет 200 мс.",
        title_size=11.8, body_size=10.3,
    )
    _add_card(
        s4, 8.85, 5.16, 3.92, 1.80, AMBER,
        "3. Лёгкий детектор YOLOv8n",
        body_text="Ускорение детекции на +65% (73→120 FPS) снижает HOTA на 5.1–5.9 п.п., но BoostTrack теряет всего −3.43 п.п. (AssA = 61.27%) за счёт DLO/DUO-бустинга.",
        title_size=11.8, body_size=10.3,
    )

    # ===================================================================
    # Slide 5: Cascade 2 (ICT) — Cross-Camera Prototype
    # ===================================================================
    s5 = prs.slides.add_slide(blank)
    _add_header_footer(s5, "4. Каскад 2 (ICT)", "Прототип межкамерного сопоставления траекторий (mtmct.py, OSNet x0.25)", 5, total=total_slides)

    _add_picture_fit(s5, fig_dir_ict / "ict_ablation.png", 0.45, 1.12, 12.43, 3.55)

    headers_ict = ["Конфигурация Каскада 2 (185 треклетов, 54 кросс-пары)", "Оптим. τ*", "Rank-1, %", "Precision, %", "Recall, %", "Pairwise F1, %", "Нарушения ST"]
    rows_ict = [
        ["Cosine (1 кадр / треклет)", "0.30", "54.63", "35.37", "53.70", "42.65", "0"],
        ["Cosine (среднее по треклету, 15 кадров)", "0.15", "75.93", "38.78", "70.37", "50.00", "0"],
        ["Cosine (треклет) + ST-ограничения (cannot-link)", "0.20", "75.93", "69.49", "75.93", "72.57", "0"],
        ["Cosine + ST + k-Reciprocal Re-ranking (k1=8)", "0.45", "73.15", "65.52", "70.37", "67.86", "0"],
    ]
    _add_styled_table(
        s5, 0.55, 4.78, 12.23, 1.48,
        headers_ict, rows_ict,
        col_widths=[4.83, 1.15, 1.25, 1.30, 1.20, 1.35, 1.15],
        font_size=10.0,
        highlight_rows={2},
        bold_cells={(1, 2), (2, 2), (2, 3), (2, 4), (2, 5)},
    )

    _add_textbox(
        s5, 0.55, 6.36, 12.23, 0.65,
        "Вывод (sanity-check на виртуальном 2-камерном сплите MOT17): усреднение по треклету даёт +21.3 п.п. Rank-1; ограничения cannot-link поднимают Pairwise F1 на +22.6 п.п. (до 72.57%). На малой 2-камерной галерее k1=8 захватывает похожих прохожих — требуется адаптивное k1 на реальных многокамерных датасетах.",
        font_size=10.8, color=NAVY,
    )

    # ===================================================================
    # Slide 6: Summary, Links & Spring Roadmap
    # ===================================================================
    s6 = prs.slides.add_slide(blank)
    _add_header_footer(s6, "5. Итоги и планы", "Результаты семестра, ссылки на артефакты и план завершающих экспериментов", 6, total=total_slides)

    _add_card(
        s6, 0.55, 1.25, 6.00, 3.05, TEAL,
        "Основные результаты осеннего семестра",
        body_items=[
            ("Теория и методика:", "проанализировано 27 статей (SCT, ReID, MTMCT), написаны черновики Гл. 1 (~70%) и Гл. 2 (~60%)."),
            ("Стенд и автотесты:", "реализован пакет src/mot_bench/ с кэшированием детекций, точным HOTA/MOTA/IDF1 и модулем ICT (3 набора unit-тестов проходят)."),
            ("Пилотные выводы:", "на 30 FPS статичных камер оптимальны ByteTrack / BoT-SORT (no ReID) (~67–70 E2E FPS); ReID оправдан на крупных планах, подвижных камерах, при 5–10 FPS и в межкамерном Каскаде 2."),
        ],
        body_size=11.3,
    )

    _add_card(
        s6, 0.55, 4.48, 6.00, 2.42, BLUE,
        "Артефакты в репозитории (isshlyapin/fqw)",
        body_items=[
            ("Черновик диплома:", "github.com/isshlyapin/fqw/blob/main/docs/thesis_draft.md"),
            ("Ноутбук (GitHub / Colab):", "github.com/isshlyapin/fqw/blob/main/notebooks/pilot_benchmark.ipynb"),
            ("Отчёты (Word):", "docs/Отчет_Учебная_практика_НИР.docx и docs/Отчет_Производственная_практика_НИР.docx"),
        ],
        body_size=11.0,
    )

    _add_card(
        s6, 6.80, 1.25, 5.98, 5.65, NAVY,
        "План на весенний семестр (завершение ВКР)",
        body_items=[
            ("1. Расширение Каскада 1:", "прогон на всех 7 сценах MOT17 half-val, экстремально плотных толпах MOT20 и нелинейных траекториях DanceTrack."),
            ("2. Калибровка детекторов:", "выравнивание порогов det_thresh между одно- и двухэтапными трекерами; добавление YOLOX (CrowdHuman)."),
            ("3. Реальные многокамерные датасеты (Каскад 2):", "валидация на WILDTRACK (7 перекрывающихся откалиброванных камер, гомография/BEV, сравнение с MVDet/LMGP/EarlyBird) и MMPTrack (4–6 камер в помещениях)."),
            ("4. Улучшение ReID и ассоциации:", "сравнение OSNet vs TransReID, калибровка k-reciprocal re-ranking и матриц межкамерных переходов (TRACTA)."),
            ("5. Финализация ВКР:", "оформление Гл. 3 (100%), матрицы инженерных рекомендаций и подготовка к защите."),
        ],
        body_size=11.5,
    )

    out_path.parent.mkdir(parents=True, exist_ok=True)
    prs.save(str(out_path))
    print(f"Saved NIR PPTX: {out_path} ({out_path.stat().st_size / 1024:.0f} KB)")


def build_nir_html(fig_dir_sct: Path, fig_dir_ict: Path, out_path: Path) -> None:
    imgs = {
        "pareto": _encode_image_data_uri(fig_dir_sct / "pareto_hota_fps.png"),
        "per_scene": _encode_image_data_uri(fig_dir_sct / "per_scene_comparison.png"),
        "fps": _encode_image_data_uri(fig_dir_sct / "fps_degradation.png"),
        "ict": _encode_image_data_uri(fig_dir_ict / "ict_ablation.png"),
    }

    html = f"""<!DOCTYPE html>
<html lang="ru">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>НИР МФТИ: Исследование методов отслеживания людей с нескольких камер</title>
<style>
  :root {{
    --navy: #0f2744; --blue: #1e64b5; --cyan: #0ea5e9;
    --teal: #0f766e; --amber: #d97706; --red: #dc2626;
    --dark: #1e293b; --muted: #475569; --light: #f8fafc; --border: #cbd5e1;
  }}
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  html, body {{
    width: 100%; height: 100%; background: #0b1220;
    font-family: -apple-system, BlinkMacSystemFont, "Helvetica Neue", "Segoe UI", Arial, sans-serif;
    color: var(--dark); overflow: hidden;
  }}
  .deck {{ position: relative; width: 100vw; height: 100vh; display: flex; align-items: center; justify-content: center; }}
  .slide {{
    display: none; width: 1280px; height: 720px; background: #ffffff;
    position: relative; overflow: hidden; box-shadow: 0 24px 64px rgba(0,0,0,0.45); transform-origin: center center;
  }}
  .slide.active {{ display: flex; flex-direction: column; }}
  .top-bar {{ height: 7px; width: 100%; background: var(--navy); position: relative; flex-shrink: 0; }}
  .top-bar::before {{ content: ""; position: absolute; left: 0; top: 0; width: 26%; height: 100%; background: var(--blue); }}
  .slide-header {{ padding: 13px 46px 9px; border-bottom: 1.5px solid #e2e8f0; flex-shrink: 0; }}
  .section-tag {{ font-size: 11px; font-weight: 700; letter-spacing: 0.08em; text-transform: uppercase; color: var(--blue); margin-bottom: 3px; }}
  .slide-title {{ font-size: 25px; font-weight: 700; color: var(--navy); line-height: 1.18; }}
  .slide-body {{ padding: 14px 46px 10px; flex: 1; display: flex; flex-direction: column; gap: 12px; overflow: hidden; }}
  .slide-footer {{
    height: 30px; padding: 0 46px; border-top: 1px solid #e2e8f0;
    display: flex; align-items: center; justify-content: space-between; font-size: 11px; color: var(--muted); flex-shrink: 0;
  }}
  .slide-footer .num {{ font-weight: 700; color: var(--navy); }}

  .slide.title-slide {{ background: var(--navy); color: #ffffff; flex-direction: row; }}
  .title-accent {{ width: 28px; background: var(--blue); flex-shrink: 0; }}
  .title-accent-thin {{ width: 8px; background: var(--cyan); flex-shrink: 0; }}
  .title-content {{ padding: 68px 68px 46px 60px; flex: 1; display: flex; flex-direction: column; justify-content: space-between; }}
  .title-rule {{ width: 180px; height: 5px; background: var(--cyan); margin-bottom: 16px; }}
  .title-kicker {{ font-size: 13px; font-weight: 700; letter-spacing: 0.09em; color: var(--cyan); text-transform: uppercase; margin-bottom: 16px; }}
  .title-main {{ font-size: 40px; font-weight: 800; line-height: 1.15; max-width: 1020px; margin-bottom: 18px; }}
  .title-sub {{ font-size: 19px; color: #cbd5e1; line-height: 1.4; max-width: 960px; }}
  .pill-grid {{ display: grid; grid-template-columns: repeat(4, 1fr); gap: 16px; margin-top: 26px; }}
  .pill {{ background: #16355c; border: 1px solid var(--blue); border-radius: 10px; padding: 14px 16px; }}
  .pill strong {{ display: block; font-size: 16.5px; color: var(--cyan); margin-bottom: 5px; }}
  .pill span {{ font-size: 12.2px; color: #e2e8f0; line-height: 1.35; display: block; }}
  .title-meta {{ font-size: 13px; color: #94a3b8; border-top: 1px solid rgba(255,255,255,0.12); padding-top: 14px; }}

  .grid-2 {{ display: grid; grid-template-columns: 1fr 1fr; gap: 16px; height: 100%; }}
  .grid-3 {{ display: grid; grid-template-columns: repeat(3, 1fr); gap: 14px; }}
  .col-stack {{ display: flex; flex-direction: column; gap: 12px; height: 100%; }}
  .card {{
    background: var(--light); border: 1px solid var(--border); border-left: 5px solid var(--blue);
    border-radius: 8px; padding: 12px 15px; display: flex; flex-direction: column; gap: 6px;
  }}
  .card.amber {{ border-left-color: var(--amber); }}
  .card.teal {{ border-left-color: var(--teal); }}
  .card.red {{ border-left-color: var(--red); }}
  .card.navy {{ border-left-color: var(--navy); }}
  .card h3 {{ font-size: 14.5px; font-weight: 700; color: var(--navy); }}
  .card p {{ font-size: 12.5px; line-height: 1.4; color: var(--dark); }}
  .card ul {{ list-style: none; display: flex; flex-direction: column; gap: 6px; }}
  .card li {{ font-size: 12.8px; line-height: 1.36; padding-left: 15px; position: relative; }}
  .card li::before {{ content: "▪"; position: absolute; left: 0; color: var(--blue); font-weight: 700; }}
  .card.amber li::before {{ color: var(--amber); }}
  .card.teal li::before {{ color: var(--teal); }}
  .card.navy li::before {{ color: var(--navy); }}

  table {{ width: 100%; border-collapse: collapse; font-size: 11.6px; }}
  th {{ background: var(--navy); color: #ffffff; padding: 6px 8px; text-align: center; font-weight: 600; }}
  th:first-child {{ text-align: left; }}
  td {{ padding: 5.5px 8px; border-bottom: 1px solid #e2e8f0; text-align: center; }}
  td:first-child {{ text-align: left; font-weight: 600; color: var(--navy); }}
  tr:nth-child(even) td {{ background: #f8fafc; }}
  tr.hi td {{ background: #e0f2fe; }}
  td.best {{ font-weight: 800; color: var(--navy); }}

  .fig-box {{ flex: 1; display: flex; align-items: center; justify-content: center; overflow: hidden; min-height: 0; }}
  .fig-box img {{ max-width: 100%; max-height: 100%; object-fit: contain; display: block; }}
  .note-bar {{ font-size: 12px; color: var(--navy); background: #eff6ff; border-left: 4px solid var(--blue); padding: 7px 12px; border-radius: 4px; line-height: 1.35; }}

  .controls {{
    position: fixed; bottom: 16px; right: 20px; z-index: 100; display: flex; align-items: center; gap: 8px;
    background: rgba(15, 39, 68, 0.85); color: #fff; padding: 6px 12px; border-radius: 999px; font-size: 12px;
  }}
  .controls button {{ background: transparent; border: 1px solid rgba(255,255,255,0.25); color: #fff; border-radius: 6px; padding: 3px 9px; cursor: pointer; font-size: 12px; }}
  .progress {{ position: fixed; top: 0; left: 0; height: 3px; background: var(--cyan); z-index: 100; transition: width 0.2s; }}

  @media print {{
    @page {{ size: 1280px 720px; margin: 0; }}
    html, body {{ background: #fff; overflow: visible; height: auto; }}
    .controls, .progress {{ display: none !important; }}
    .deck {{ display: block; width: auto; height: auto; }}
    .slide {{ display: flex !important; transform: none !important; box-shadow: none; page-break-after: always; break-after: page; }}
  }}
</style>
</head>
<body>
<div class="progress" id="progress"></div>
<div class="deck">

  <section class="slide title-slide active">
    <div class="title-accent"></div><div class="title-accent-thin"></div>
    <div class="title-content">
      <div>
        <div class="title-rule"></div>
        <div class="title-kicker">МФТИ • 4 курс • Зачёт по НИР и практике (декабрь 2026)</div>
        <h1 class="title-main">Исследование методов отслеживания людей в видеопотоке с нескольких камер</h1>
        <p class="title-sub">Двухкаскадная архитектура (SCT → ICT), протокол честного тестирования, пилотные эксперименты и готовность глав ВКР</p>
        <div class="pill-grid">
          <div class="pill"><strong>Обзор: 27 статей</strong><span>YOLOv8/YOLOX, 11 трекеров, ReID, MTMCT</span></div>
          <div class="pill"><strong>Каскад 1 (SCT)</strong><span>8 трекеров на MOT17 half-val + стресс-тесты</span></div>
          <div class="pill"><strong>Каскад 2 (ICT)</strong><span>Прототип на OSNet + ST + Re-ranking</span></div>
          <div class="pill"><strong>Готовность ВКР</strong><span>Гл.1 ~70% • Гл.2 ~60% • Гл.3 ~35%</span></div>
        </div>
      </div>
      <div class="title-meta">Выполнил: [Ф.И.О. студента], гр. [Группа] &nbsp;|&nbsp; Научный руководитель: [Ф.И.О. научного руководителя] &nbsp;|&nbsp; github.com/isshlyapin/fqw</div>
    </div>
  </section>

  <section class="slide">
    <div class="top-bar"></div>
    <div class="slide-header"><div class="section-tag">1. Постановка и архитектура</div><div class="slide-title">Двухкаскадная схема MTMCT (SCT → ICT) и текущая готовность ВКР</div></div>
    <div class="slide-body">
      <div class="grid-2">
        <div class="col-stack">
          <div class="card" style="flex:1;">
            <h3>Цель и методологический принцип</h3>
            <ul>
              <li><b>Цель ВКР:</b> корректно сравнить современные методы одно- и многокамерного отслеживания людей в видеонаблюдении и сформулировать рекомендации под сценарии съёмки.</li>
              <li><b>Изоляция детектора:</b> единый детектор (YOLOv8s / YOLOv8n) с кэшированием боксов на диск — все трекеры получают 100% одинаковый вход; время детектора и трекера замеряется раздельно.</li>
            </ul>
          </div>
          <div class="card teal" style="flex:1;">
            <h3>Двухкаскадный пайплайн исследования</h3>
            <ul>
              <li><b>Каскад 1 (SCT):</b> 8 трекеров (SORT, ByteTrack, OC-SORT, BoT-SORT ±ReID, Deep OC-SORT, StrongSORT, BoostTrack); оценка по HOTA = √(DetA·AssA), IDF1, MOTA, IDSW, FPS.</li>
              <li><b>Каскад 2 (ICT):</b> агрегация эмбеддингов OSNet x0.25 по треклету, k-reciprocal re-ranking, ограничения cannot-link и ограниченная кластеризация.</li>
            </ul>
          </div>
        </div>
        <div class="col-stack">
          <div class="card amber" style="flex:1;">
            <h3>Теоретическая проработка (Учебная практика НИР)</h3>
            <ul>
              <li><b>Обзор 27 научных источников:</b> детекторы (YOLOv8, YOLOX), трекеры TbD / JDE / MOTRv2, модели ReID (OSNet, TransReID), методы MTMCT (DeepCC, TRACTA, MVDet, LMGP, EarlyBird).</li>
              <li><b>Выбор бенчмарков:</b> MOT17, MOT20, DanceTrack, WILDTRACK, MMPTrack (DukeMTMC исключён как отозванный по этическим причинам).</li>
            </ul>
          </div>
          <table style="font-size:12px;">
            <thead><tr><th>Раздел / компонент ВКР</th><th>Готовность</th></tr></thead>
            <tbody>
              <tr class="hi"><td>Глава 1. Обзор нейросетей SCT, ReID и MTMCT (27 источников)</td><td class="best">~70%</td></tr>
              <tr><td>Глава 2. Математическое описание методов и протокол тестов</td><td class="best">~60%</td></tr>
              <tr><td>Глава 3. Пилотные эксперименты Каскадов 1–2 и стресс-тесты</td><td class="best">~35%</td></tr>
              <tr class="hi"><td>Программный стенд src/mot_bench/ + 3 набора автотестов</td><td class="best">~75%</td></tr>
            </tbody>
          </table>
        </div>
      </div>
    </div>
    <div class="slide-footer"><span>НИР МФТИ • Исследование методов отслеживания людей в видеопотоке с нескольких камер</span><span class="num">2 / 6</span></div>
  </section>

  <section class="slide">
    <div class="top-bar"></div>
    <div class="slide-header"><div class="section-tag">2. Каскад 1 (SCT)</div><div class="slide-title">Сводное сравнение 8 трекеров на MOT17 half-val (единый детектор YOLOv8s)</div></div>
    <div class="slide-body" style="gap:10px;">
      <div class="fig-box" style="flex:1.25;"><img src="{imgs['pareto']}" alt="Pareto HOTA vs FPS"></div>
      <table>
        <thead><tr><th>Трекер</th><th>Класс</th><th>HOTA</th><th>DetA</th><th>AssA</th><th>IDF1</th><th>MOTA</th><th>IDSW ↓</th><th>Trk FPS</th><th>E2E FPS</th></tr></thead>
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
    <div class="slide-footer"><span>НИР МФТИ • Исследование методов отслеживания людей в видеопотоке с нескольких камер</span><span class="num">3 / 6</span></div>
  </section>

  <section class="slide">
    <div class="top-bar"></div>
    <div class="slide-header"><div class="section-tag">3. Стресс-тесты видеонаблюдения</div><div class="slide-title">Влияние ракурса камеры, прореживания FPS (30 → 5 к/с) и детектора</div></div>
    <div class="slide-body">
      <div style="display:grid; grid-template-columns:1fr 1fr; gap:14px; flex:1.65; min-height:0;">
        <div class="fig-box"><img src="{imgs['per_scene']}" alt="Per scene"></div>
        <div class="fig-box"><img src="{imgs['fps']}" alt="FPS degradation"></div>
      </div>
      <div class="grid-3">
        <div class="card"><h3>1. Ракурс камеры (30 FPS)</h3><p>Статичная CCTV сверху (MOT17-04): ReID даёт +0.02 п.п. HOTA, но замедляет трекер в 38× (761→19.8 FPS). Подвижная камера (MOT17-11): <b>StrongSORT</b> (ECC+EMA ReID) выигрывает <b>+6.3 п.п. HOTA</b>.</p></div>
        <div class="card red"><h3>2. Низкий FPS потока (30 → 5 к/с)</h3><p>Motion-only теряют −3.5…−3.8 п.п. (до 72 IDSW), а <b>Deep OC-SORT</b> — лишь <b>−0.84 п.п.</b>, <b>BoostTrack</b> даёт 17 IDSW. На 5–10 FPS ReID (~30 мс) свободно укладывается в бюджет 200 мс.</p></div>
        <div class="card amber"><h3>3. Лёгкий детектор YOLOv8n</h3><p>Ускорение детекции на +65% (73→120 FPS) снижает HOTA на 5.1–5.9 п.п., но <b>BoostTrack</b> теряет всего <b>−3.43 п.п.</b> (AssA = 61.27%) за счёт DLO/DUO-бустинга.</p></div>
      </div>
    </div>
    <div class="slide-footer"><span>НИР МФТИ • Исследование методов отслеживания людей в видеопотоке с нескольких камер</span><span class="num">4 / 6</span></div>
  </section>

  <section class="slide">
    <div class="top-bar"></div>
    <div class="slide-header"><div class="section-tag">4. Каскад 2 (ICT)</div><div class="slide-title">Прототип межкамерного сопоставления траекторий (mtmct.py, OSNet x0.25)</div></div>
    <div class="slide-body" style="gap:10px;">
      <div class="fig-box" style="flex:1.4;"><img src="{imgs['ict']}" alt="ICT ablation"></div>
      <table>
        <thead><tr><th>Конфигурация Каскада 2 (185 треклетов, 54 кросс-пары)</th><th>Оптим. τ*</th><th>Rank-1, %</th><th>Precision, %</th><th>Recall, %</th><th>Pairwise F1, %</th><th>Нарушения ST</th></tr></thead>
        <tbody>
          <tr><td>Cosine (1 кадр / треклет)</td><td>0.30</td><td>54.63</td><td>35.37</td><td>53.70</td><td>42.65</td><td>0</td></tr>
          <tr><td>Cosine (среднее по треклету, 15 кадров)</td><td>0.15</td><td class="best">75.93</td><td>38.78</td><td>70.37</td><td>50.00</td><td>0</td></tr>
          <tr class="hi"><td>Cosine (треклет) + ST-ограничения (cannot-link)</td><td>0.20</td><td class="best">75.93</td><td class="best">69.49</td><td class="best">75.93</td><td class="best">72.57</td><td>0</td></tr>
          <tr><td>Cosine + ST + k-Reciprocal Re-ranking (k1=8)</td><td>0.45</td><td>73.15</td><td>65.52</td><td>70.37</td><td>67.86</td><td>0</td></tr>
        </tbody>
      </table>
      <div class="note-bar"><b>Вывод (sanity-check на виртуальном 2-камерном сплите MOT17):</b> усреднение по треклету даёт <b>+21.3 п.п. Rank-1</b>; ограничения cannot-link поднимают Pairwise F1 на <b>+22.6 п.п. (до 72.57%)</b>. На малой 2-камерной галерее k1=8 захватывает похожих прохожих — требуется адаптивное k1 на многокамерных датасетах.</div>
    </div>
    <div class="slide-footer"><span>НИР МФТИ • Исследование методов отслеживания людей в видеопотоке с нескольких камер</span><span class="num">5 / 6</span></div>
  </section>

  <section class="slide">
    <div class="top-bar"></div>
    <div class="slide-header"><div class="section-tag">5. Итоги и планы</div><div class="slide-title">Результаты семестра, ссылки на артефакты и план завершающих экспериментов</div></div>
    <div class="slide-body">
      <div class="grid-2">
        <div class="col-stack">
          <div class="card teal" style="flex:1.2;">
            <h3>Основные результаты осеннего семестра</h3>
            <ul>
              <li><b>Теория и методика:</b> изучены 27 статей (SCT, ReID, MTMCT), подготовлены черновики Гл. 1 (~70%) и Гл. 2 (~60%).</li>
              <li><b>Стенд и автотесты:</b> реализован пакет src/mot_bench/ с кэшированием детекций, точным HOTA/MOTA/IDF1 и модулем ICT (все 3 набора автотестов пройдены).</li>
              <li><b>Пилотные выводы:</b> на 30 FPS статичных камер оптимальны ByteTrack / BoT-SORT (no ReID) (~67–70 E2E FPS); ReID оправдан на крупных планах, подвижных камерах, при 5–10 FPS и в Каскаде 2.</li>
            </ul>
          </div>
          <div class="card" style="flex:0.8;">
            <h3>Артефакты в репозитории (isshlyapin/fqw)</h3>
            <ul>
              <li><b>Черновик диплома:</b> github.com/isshlyapin/fqw/blob/main/docs/thesis_draft.md</li>
              <li><b>Ноутбук (GitHub / Colab):</b> github.com/isshlyapin/fqw/blob/main/notebooks/pilot_benchmark.ipynb</li>
              <li><b>Word-отчёты:</b> docs/Отчет_Учебная_практика_НИР.docx и docs/Отчет_Производственная_практика_НИР.docx</li>
            </ul>
          </div>
        </div>
        <div class="card navy">
          <h3>План на весенний семестр (завершение ВКР)</h3>
          <ul>
            <li><b>1. Расширение Каскада 1:</b> все 7 сцен MOT17 half-val, плотные толпы MOT20 и нелинейные траектории DanceTrack.</li>
            <li><b>2. Калибровка детекторов:</b> выравнивание порогов det_thresh между одно- и двухэтапными трекерами; добавление YOLOX (CrowdHuman).</li>
            <li><b>3. Реальные многокамерные датасеты (Каскад 2):</b> валидация на <b>WILDTRACK</b> (7 перекрывающихся откалиброванных камер, гомография/BEV, сравнение с MVDet/LMGP/EarlyBird) и <b>MMPTrack</b> (4–6 камер в помещениях).</li>
            <li><b>4. Улучшение ReID и ассоциации:</b> сравнение OSNet vs TransReID, калибровка k-reciprocal re-ranking и матриц переходов (TRACTA).</li>
            <li><b>5. Финализация ВКР:</b> оформление Гл. 3 (100%), матрицы инженерных рекомендаций и подготовка к защите.</li>
          </ul>
        </div>
      </div>
    </div>
    <div class="slide-footer"><span>НИР МФТИ • Исследование методов отслеживания людей в видеопотоке с нескольких камер</span><span class="num">6 / 6</span></div>
  </section>

</div>
<div class="controls">
  <button onclick="go(cur - 1)">←</button><span id="counter">1 / 6</span><button onclick="go(cur + 1)">→</button>
  <button onclick="toggleFS()" title="Fullscreen (F)">⛶</button><button onclick="window.print()" title="Export PDF">PDF</button>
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
    else if (e.key === 'f' || e.key === 'F') toggleFS();
  }});
  fit(); go(0);
</script>
</body>
</html>
"""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(html, encoding="utf-8")
    print(f"Saved NIR HTML5: {out_path} ({out_path.stat().st_size / 1024:.0f} KB)")


def main() -> None:
    build_nir_pptx(Path("results/pilot/figures"), Path("results/mtmct_pilot"), Path("docs/nir_presentation.pptx"))
    build_nir_html(Path("results/pilot/figures"), Path("results/mtmct_pilot"), Path("docs/nir_presentation.html"))


if __name__ == "__main__":
    main()
