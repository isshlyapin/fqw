[![Open In Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/isshlyapin/fqw/blob/main/notebooks/pilot_benchmark.ipynb)

# Исследование методов отслеживания людей в видеопотоке с нескольких камер (ВКР МФТИ)

Воспроизводимый экспериментальный стенд и материалы осеннего этапа НИР по теме **«Исследование методов отслеживания людей в видеопотоке с нескольких камер»** (*Multi-Target Multi-Camera Tracking, MTMCT*).

## Основные материалы (к зачёту по НИР и практике)

- **[docs/thesis_draft.md](docs/thesis_draft.md)** — черновик диплома (Введение, Глава 1 ~70%, Глава 2 ~60%, Глава 3 ~35%, 27 источников по ГОСТ).
- **[notebooks/pilot_benchmark.ipynb](notebooks/pilot_benchmark.ipynb)** — интерактивный Jupyter-ноутбук с предвыполненными таблицами, графиками и воспроизводимым smoke-тестом ([открыть в Colab](https://colab.research.google.com/github/isshlyapin/fqw/blob/main/notebooks/pilot_benchmark.ipynb)).
- **[docs/nir_presentation.pptx](docs/nir_presentation.pptx)** и **[docs/nir_presentation.html](docs/nir_presentation.html)** — короткая презентация (6 слайдов) для онлайн-доклада по НИР и практике.
- **[docs/Отчет_Учебная_практика_НИР.docx](docs/Отчет_Учебная_практика_НИР.docx)** — отчёт по теоретической части проделанной работы (ГОСТ).
- **[docs/Отчет_Производственная_практика_НИР.docx](docs/Отчет_Производственная_практика_НИР.docx)** — отчёт по практической части проделанной работы (ГОСТ).
- **[docs/form_answers.md](docs/form_answers.md)** — готовые ответы для всех обязательных полей формы сдачи НИР.

## Двухкаскадная архитектура и принцип честного тестирования

1. **Каскад 1 (Single-Camera Tracking, SCT):** все 8 трекеров получают **идентичный набор детекций**, предварительно вычисленный единым детектором (`YOLOv8s`, а также `YOLOv8n` для стресс-теста чувствительности) и сохранённый в кэш (`cache/detections/`). Время работы детектора и трекера измеряется раздельно.
2. **Каскад 2 (Inter-Camera Tracking, ICT):** извлечение и усреднение ReID-эмбеддингов (`OSNet x0.25`), матрица косинусных расстояний, `k-reciprocal re-ranking`, пространственно-временные ограничения `cannot-link` и ограниченная агломеративная кластеризация $O(N^2)$.

## Результаты пилотных экспериментов (Apple M4 Pro MPS)

### Каскад 1 (SCT): `MOT17 half-val` (3 сцены, 30 FPS, единый детектор `YOLOv8s`)

| Трекер | Класс | HOTA | DetA | AssA | IDF1 | MOTA | IDSW ↓ | Trk FPS | E2E FPS |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **SORT** | Motion-only | 48.03 | 39.28 | 59.12 | 55.24 | 42.23 | 53 | 3516.0 | 71.2 |
| **ByteTrack** | Motion-only | 50.15 | **42.16** | 60.22 | 59.06 | 44.67 | 43 | 1733.3 | 69.7 |
| **OC-SORT** | Motion-only | 45.82 | 35.98 | 58.59 | 52.70 | 38.66 | 34 | 1277.7 | 68.7 |
| **BoT-SORT (no ReID)** | Motion + CMC | 50.17 | 41.82 | 60.58 | 58.83 | **44.80** | **31** | 928.9 | 67.4 |
| **BoT-SORT (+ReID)** | Motion + CMC + ReID | **50.44** | 41.84 | 61.18 | **59.28** | 44.77 | 33 | 27.8 | 20.1 |
| **Deep OC-SORT** | Motion + CMC + ReID | 47.89 | 39.15 | 58.90 | 55.42 | 41.92 | 47 | 30.6 | 21.5 |
| **StrongSORT** | Motion + CMC + ReID | 47.85 | 36.98 | **62.17** | 54.81 | 39.72 | 33 | 33.0 | 22.7 |
| **BoostTrack** | Motion + CMC + ReID | 47.72 | 38.76 | 59.07 | 55.50 | 40.79 | 39 | 34.3 | 23.3 |

### Каскад 2 (ICT): виртуальный двухкамерный сплит `MOT17 half-val` (`OSNet x0.25`, 185 треклетов, 54 кросс-пары)

| Конфигурация | Оптим. $\tau^*$ | Rank-1, % | Precision, % | Recall, % | Pairwise F1, % | Нарушения ST |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **Cosine (1 кадр / треклет)** | 0.30 | 54.63 | 35.37 | 53.70 | 42.65 | 0 |
| **Cosine (треклет, 15 кадров)** | 0.15 | **75.93** | 38.78 | 70.37 | 50.00 | 0 |
| **Cosine (треклет) + ST-ограничения** | 0.20 | **75.93** | **69.49** | **75.93** | **72.57** | 0 |
| **Cosine + ST + Re-ranking** | 0.45 | 73.15 | 65.52 | 70.37 | 67.86 | 0 |

## Структура репозитория

```text
├── docs/
│   ├── thesis_draft.md                           # Черновик диплома (Гл. 1–3 + 27 источников ГОСТ)
│   ├── Отчет_Учебная_практика_НИР.docx           # Word-отчёт по теоретической части (ГОСТ)
│   ├── Отчет_Производственная_практика_НИР.docx  # Word-отчёт по практической части (ГОСТ)
│   ├── nir_presentation.{pptx,html}              # Презентация для зачёта НИР (6 слайдов)
│   ├── form_answers.md                           # Готовые ответы для формы НИР МФТИ
│   ├── proposal.md                               # Первичная проработка методологии
│   └── presentation.{pptx,html}                  # Расширенная презентация (10 слайдов)
├── notebooks/
│   └── pilot_benchmark.ipynb                     # Исполняемый ноутбук с результатами и графиками
├── results/
│   ├── pilot/                                    # Таблицы CSV/JSON и 7 графиков Каскада 1 (SCT)
│   └── mtmct_pilot/                              # Таблица и график абляции Каскада 2 (ICT)
├── src/mot_bench/
│   ├── datasets.py                               # Загрузчик MOT17 (half-val) по HTTP Range
│   ├── detector.py                               # Единый детектор YOLO с кэшированием на диск
│   ├── trackers.py                               # Фабрика 8 трекеров Каскада 1 (SORT .. BoostTrack)
│   ├── metrics.py                                # Точный расчёт HOTA/DetA/AssA, MOTA/IDSW и IDF1
│   ├── mtmct.py                                  # Прототип Каскада 2 (ICT): ReID, ST, re-ranking
│   ├── benchmark.py                              # Раннер бенчмарка и стресс-тестов
│   ├── plotting.py                               # Графики и качественные визуализации
│   ├── make_notebook.py                          # Генератор notebooks/pilot_benchmark.ipynb
│   ├── make_reports.py                           # Генератор двух отчётов .docx
│   └── make_nir_presentation.py                  # Генератор 6-слайдовой презентации НИР
└── tests/
    ├── test_metrics.py
    ├── test_trackers.py
    └── test_mtmct.py
```

## Воспроизведение

```bash
uv sync --python 3.12
PYTHONPATH=src .venv/bin/python -m mot_bench.prepare_weights
PYTHONPATH=src .venv/bin/python -m mot_bench.datasets

# Модульные тесты
PYTHONPATH=src .venv/bin/python tests/test_metrics.py
PYTHONPATH=src .venv/bin/python tests/test_trackers.py
PYTHONPATH=src .venv/bin/python tests/test_mtmct.py

# Пилотный бенчмарк Каскада 1 и Каскада 2
PYTHONPATH=src .venv/bin/python -m mot_bench.benchmark
PYTHONPATH=src .venv/bin/python -m mot_bench.plotting
PYTHONPATH=src .venv/bin/python -m mot_bench.mtmct
```
