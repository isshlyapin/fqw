"""Generate notebooks/pilot_benchmark.ipynb with real pre-executed outputs.

The notebook renders directly on GitHub and opens seamlessly in Google Colab via:
https://colab.research.google.com/github/isshlyapin/fqw/blob/main/notebooks/pilot_benchmark.ipynb
"""

from __future__ import annotations

import base64
import json
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List

import pandas as pd


def _md_cell(source: str) -> Dict[str, Any]:
    return {
        "cell_type": "markdown",
        "metadata": {},
        "source": [line + "\n" for line in source.splitlines()][:-1] + ([source.splitlines()[-1]] if source.splitlines() else [""]),
    }


def _code_cell(
    source: str,
    execution_count: int | None = None,
    outputs: List[Dict[str, Any]] | None = None,
) -> Dict[str, Any]:
    lines = source.splitlines()
    src_list = [line + "\n" for line in lines[:-1]] + ([lines[-1]] if lines else [""])
    return {
        "cell_type": "code",
        "execution_count": execution_count,
        "metadata": {},
        "outputs": outputs or [],
        "source": src_list,
    }


def _stream_out(text: str) -> Dict[str, Any]:
    lines = text.splitlines(keepends=True)
    if lines and not lines[-1].endswith("\n"):
        lines[-1] += "\n"
    return {
        "name": "stdout",
        "output_type": "stream",
        "text": lines,
    }


def _png_out(png_path: Path) -> Dict[str, Any]:
    b64 = base64.b64encode(png_path.read_bytes()).decode("ascii")
    return {
        "data": {
            "image/png": b64,
            "text/plain": [f"<Figure {png_path.name}>"],
        },
        "metadata": {},
        "output_type": "display_data",
    }


def _run_cell_code(code: str, cwd: Path) -> str:
    res = subprocess.run(
        [sys.executable, "-c", code],
        cwd=str(cwd),
        capture_output=True,
        text=True,
        check=True,
        env={
            "PATH": str(Path(sys.executable).parent) + ":/usr/bin:/bin",
            "PYTHONPATH": str(cwd / "src"),
            "MPLCONFIGDIR": "/tmp/mpl",
            "YOLO_CONFIG_DIR": "/tmp/Ultralytics",
        },
    )
    return res.stdout


def build_notebook(repo_root: Path = Path(".")) -> Path:
    results_sct = repo_root / "results" / "pilot"
    results_ict = repo_root / "results" / "mtmct_pilot"
    out_path = repo_root / "notebooks" / "pilot_benchmark.ipynb"
    out_path.parent.mkdir(parents=True, exist_ok=True)

    # Cell 1: Colab setup (optional clone, not pre-executed)
    c1_src = """# Запуск в Google Colab (если открыто не из локального клона репозитория):
import os
from pathlib import Path

if not Path('src/mot_bench').exists():
    !git clone https://github.com/isshlyapin/fqw.git
    %cd fqw
!pip install -q filterpy scipy pandas matplotlib tabulate"""

    # Cell 2: Load & print Cascade 1 SCT tables
    c2_src = """import pandas as pd

pd.set_option('display.max_columns', None)
pd.set_option('display.width', 140)

df_overall = pd.read_csv('results/pilot/overall_metrics.csv')
cols = ['tracker', 'category', 'HOTA', 'DetA', 'AssA', 'IDF1', 'MOTA', 'IDSW', 'tracker_fps', 'e2e_fps']
print('=== КАСКАД 1 (SCT): MOT17 half-val (3 сцены, 30 FPS, единый детектор YOLOv8s) ===')
print(df_overall[cols].to_string(index=False))

df_seq = pd.read_csv('results/pilot/per_sequence_metrics.csv')
print('\\n=== РАЗРЕЗ ПО СЦЕНАМ (HOTA / AssA / IDSW) ===')
pivot_hota = df_seq.pivot(index='tracker', columns='seq_short', values='HOTA')
pivot_idsw = df_seq.pivot(index='tracker', columns='seq_short', values='IDSW')
summary = pivot_hota.join(pivot_idsw, lsuffix='_HOTA', rsuffix='_IDSW')
print(summary.to_string())"""
    c2_out = _run_cell_code(c2_src, repo_root)

    # Cell 3: Stress-tests tables (FPS degradation & Detector sensitivity)
    c3_src = """import pandas as pd

df_fps = pd.read_csv('results/pilot/fps_degradation.csv')
print('=== СТРЕСС-ТЕСТ №1: ДЕГРАДАЦИЯ FPS (30 -> 15 -> 10 -> 5 к/с), HOTA (%) ===')
print(df_fps.pivot(index='tracker', columns='effective_fps', values='HOTA')[[30.0, 15.0, 10.0, 5.0]].to_string())

df_det = pd.read_csv('results/pilot/detector_sensitivity.csv')
print('\\n=== СТРЕСС-ТЕСТ №2: ЧУВСТВИТЕЛЬНОСТЬ К ДЕТЕКТОРУ (YOLOv8s vs YOLOv8n), HOTA (%) ===')
print(df_det.pivot(index='tracker', columns='detector', values='HOTA')[['yolov8s', 'yolov8n']].to_string())"""
    c3_out = _run_cell_code(c3_src, repo_root)

    # Cell 4: Display SCT figures
    c4_src = """from IPython.display import Image, display

for fname in [
    'pareto_hota_fps.png',
    'per_scene_comparison.png',
    'fps_degradation.png',
    'detector_sensitivity.png',
    'scalability_latency.png',
]:
    display(Image(filename=f'results/pilot/figures/{fname}'))"""
    c4_outs = [
        _png_out(results_sct / "figures" / fname)
        for fname in [
            "pareto_hota_fps.png",
            "per_scene_comparison.png",
            "fps_degradation.png",
            "detector_sensitivity.png",
            "scalability_latency.png",
        ]
    ]

    # Cell 5: Cascade 2 (ICT) results + figure
    c5_src = """import json
import pandas as pd
from IPython.display import Image, display

stats = json.loads(open('results/mtmct_pilot/pilot_stats.json').read())
print('=== КАСКАД 2 (ICT): ПИЛОТ НА ВИРТУАЛЬНОМ ДВУХКАМЕРНОМ СПЛИТЕ MOT17 ===')
print(f"Треклетов: {stats['num_tracklets']} | Уникальных людей: {stats['unique_pedestrians']} | "
      f"Кросс-камерных GT-пар: {stats['cross_camera_gt_pairs']} | ReID: {stats['reid_model']}")

df_ict = pd.read_csv('results/mtmct_pilot/ict_ablation.csv')
print(df_ict[['method', 'best_tau', 'rank1', 'cross_precision', 'cross_recall', 'cross_f1', 'cl_violations']].to_string(index=False))
display(Image(filename='results/mtmct_pilot/ict_ablation.png'))"""
    c5_txt = _run_cell_code(
        "\n".join(line for line in c5_src.splitlines() if "IPython" not in line and "display(" not in line),
        repo_root,
    )
    c5_outs = [_stream_out(c5_txt), _png_out(results_ict / "ict_ablation.png")]

    # Cell 6: Standalone executable smoke-test for both Cascade 1 (SORT + HOTA) and Cascade 2 (ICT + Re-ranking)
    c6_src = """import sys
from pathlib import Path
import numpy as np

sys.path.insert(0, str(Path('src').resolve()))
from mot_bench.metrics import evaluate_sequence
from mot_bench.trackers import VanillaSORT
from mot_bench.mtmct import (
    Tracklet,
    associate_tracklets,
    build_cannot_link_mask,
    cosine_distance_matrix,
    evaluate_cross_camera,
    k_reciprocal_rerank,
)

# 1) Smoke-test Каскада 1: 2 пересекающихся пешехода (10 кадров)
frames = list(range(1, 11))
gt = {}
tracker = VanillaSORT(max_age=5, min_hits=1, iou_threshold=0.3, det_thresh=0.5)
preds = {}
for t in frames:
    b1 = np.array([20.0 + 14.0 * t, 40.0, 70.0 + 14.0 * t, 180.0])
    b2 = np.array([320.0 - 12.0 * t, 45.0, 370.0 - 12.0 * t, 185.0])
    gt[t] = (np.array([1, 2]), np.vstack([b1, b2]))
    dets = np.array([[*b1, 0.92, 0.0], [*b2, 0.90, 0.0]], dtype=np.float32)
    out = tracker.update(dets)
    preds[t] = (out[:, 4].astype(np.int64), out[:, :4])

sct_m = evaluate_sequence(frames, gt, preds)
print(f"[Smoke Cascade 1 - SORT] HOTA={sct_m.hota*100:.2f}% | AssA={sct_m.assa*100:.2f}% | "
      f"IDF1={sct_m.idf1*100:.2f}% | IDSW={sct_m.idsw}")

# 2) Smoke-test Каскада 2: 2 камеры + объект-двойник с пересечением времени в cam_A
rng = np.random.default_rng(7)
id1 = rng.normal(size=128); id1[0] += 4.0
id2 = rng.normal(size=128); id2[1] += 4.0
id3 = id1.copy(); id3[2] += 0.15  # похож на id1, но перекрывается в cam_A!

tracklets = [
    Tracklet(0, 'cam_A', 1, 1, 90, 0.0, 3.0, id1, 'p1'),
    Tracklet(1, 'cam_B', 11, 210, 300, 7.0, 10.0, id1 + 0.05 * rng.normal(size=128), 'p1'),
    Tracklet(2, 'cam_A', 2, 1, 90, 0.0, 3.0, id2, 'p2'),
    Tracklet(3, 'cam_B', 12, 210, 300, 7.0, 10.0, id2 + 0.05 * rng.normal(size=128), 'p2'),
    Tracklet(4, 'cam_A', 3, 30, 120, 1.0, 4.0, id3, 'p3'),
]
embs = np.stack([tr.embedding for tr in tracklets], axis=0)
d_cos = cosine_distance_matrix(embs)
d_rr = k_reciprocal_rerank(d_cos, k1=2, k2=2, lambda_value=0.3)
cl = build_cannot_link_mask(tracklets, min_gap_s=1.0, max_gap_s=30.0, overlapping_fov=False)
labels = associate_tracklets(d_cos, cl, threshold=0.35)
ict_m = evaluate_cross_camera(labels, tracklets, d_cos, cannot_link=cl)
print(f"[Smoke Cascade 2 - ICT]  Rank-1={ict_m['rank1']:.2f}% | Cross-F1={ict_m['cross_f1']:.2f}% | "
      f"CL-violations={ict_m['cl_violations']} | Clusters={ict_m['num_clusters']}")"""
    c6_out = _run_cell_code(c6_src, repo_root)

    cells = [
        _md_cell(
            "[![Open In Colab](https://colab.research.google.com/assets/colab-badge.svg)]"
            "(https://colab.research.google.com/github/isshlyapin/fqw/blob/main/notebooks/pilot_benchmark.ipynb)\n\n"
            "# Прототип бенчмарка ВКР: отслеживание людей в видеопотоке с нескольких камер (MTMCT)\n\n"
            "Данный ноутбук воспроизводит и визуализирует результаты осеннего этапа НИР по теме **«Исследование методов отслеживания людей в видеопотоке с нескольких камер»**:\n"
            "1. **Каскад 1 (Single-Camera Tracking, SCT):** честное сравнение 8 трекеров (`SORT`, `ByteTrack`, `OC-SORT`, `BoT-SORT` с ReID и без, `Deep OC-SORT`, `StrongSORT`, `BoostTrack`) на единых кэшированных детекциях `YOLOv8s`/`YOLOv8n` (`MOT17 half-val`, 1 238 кадров Full HD @ 30 FPS).\n"
            "2. **Стресс-тесты видеонаблюдения:** деградация FPS (`30 → 15 → 10 → 5 к/с`), замена детектора на облегчённый (`YOLOv8n`), масштабируемость от числа людей $N$.\n"
            "3. **Каскад 2 (Inter-Camera Tracking, ICT):** прототип межкамерного сопоставления траекторий (`src/mot_bench/mtmct.py`) на признаках `OSNet x0.25` с пространственно-временными ограничениями `cannot-link` и `k-reciprocal re-ranking`.\n"
            "4. **Автономный исполняемый smoke-тест** обоих каскадов в конце ноутбука."
        ),
        _code_cell(c1_src, execution_count=None, outputs=[]),
        _md_cell("## 1. Каскад 1 (SCT): сводные таблицы и разрез по сценам видеонаблюдения"),
        _code_cell(c2_src, execution_count=1, outputs=[_stream_out(c2_out)]),
        _md_cell("## 2. Стресс-тесты видеонаблюдения (деградация FPS и лёгкий детектор)"),
        _code_cell(c3_src, execution_count=2, outputs=[_stream_out(c3_out)]),
        _md_cell("## 3. Графики компромисса «качество — скорость», стресс-тестов и масштабируемости"),
        _code_cell(c4_src, execution_count=3, outputs=c4_outs),
        _md_cell(
            "## 4. Каскад 2 (ICT): пилот межкамерной ассоциации\n\n"
            "*Методическая оговорка:* в осеннем пилоте используется контролируемый виртуальный двухкамерный сплит реальных кадров `MOT17 half-val` (`cam_A` = 40%, слепая зона = 10%, `cam_B` = 50%) как sanity-check пайплайна; полномасштабные тесты на `WILDTRACK` и `MMPTrack` запланированы на весенний семестр."
        ),
        _code_cell(c5_src, execution_count=4, outputs=c5_outs),
        _md_cell("## 5. Воспроизводимый smoke-тест обоих каскадов (`SORT + HOTA` и `ICT + cannot-link + Re-ranking`)"),
        _code_cell(c6_src, execution_count=5, outputs=[_stream_out(c6_out)]),
    ]

    nb = {
        "cells": cells,
        "metadata": {
            "kernelspec": {
                "display_name": "Python 3",
                "language": "python",
                "name": "python3",
            },
            "language_info": {
                "name": "python",
                "version": "3.12",
            },
        },
        "nbformat": 4,
        "nbformat_minor": 5,
    }
    out_path.write_text(json.dumps(nb, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Saved notebook: {out_path} ({out_path.stat().st_size / 1024:.0f} KB)")
    print("--- Smoke test output ---\n" + c6_out.strip())
    return out_path


if __name__ == "__main__":
    build_notebook(Path("."))
