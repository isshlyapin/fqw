"""Generate publication-quality figures and qualitative track visualizations."""

from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Dict, List, Tuple

import cv2
import matplotlib
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from mot_bench.datasets import SEQUENCE_METADATA
from mot_bench.metrics import load_mot_predictions

matplotlib.use("Agg")

# Clean academic styling
plt.rcParams.update(
    {
        "font.family": "DejaVu Sans",
        "font.size": 10.5,
        "axes.titlesize": 12.5,
        "axes.titleweight": "bold",
        "axes.labelsize": 11,
        "axes.grid": True,
        "grid.alpha": 0.28,
        "grid.linestyle": "--",
        "axes.spines.top": False,
        "axes.spines.right": False,
        "figure.dpi": 180,
    }
)

CATEGORY_COLORS = {
    "Motion-only": "#1f77b4",
    "Motion + CMC": "#ff7f0e",
    "Motion + CMC + ReID": "#2ca02c",
}

CATEGORY_MARKERS = {
    "Motion-only": "o",
    "Motion + CMC": "s",
    "Motion + CMC + ReID": "D",
}


def _id_color_bgr(track_id: int) -> Tuple[int, int, int]:
    digest = hashlib.md5(str(track_id).encode()).digest()
    return (int(60 + digest[0] % 190), int(60 + digest[1] % 190), int(60 + digest[2] % 190))


def plot_pareto_quality_speed(df_overall: pd.DataFrame, out_path: Path) -> None:
    """Plot HOTA & AssA vs Tracker FPS (log scale) with Pareto frontier."""
    fig, axes = plt.subplots(1, 2, figsize=(14.0, 5.5))

    offsets_hota = {
        "BoT-SORT (+ReID)": (8, 4),
        "BoT-SORT (no ReID)": (-95, 8),
        "ByteTrack": (8, -12),
        "SORT": (-38, 9),
        "OC-SORT": (10, 0),
        "Deep OC-SORT": (10, 12),
        "StrongSORT": (12, 0),
        "BoostTrack": (10, -14),
    }
    offsets_assa = {
        "StrongSORT": (8, 2),
        "BoT-SORT (+ReID)": (8, 4),
        "BoT-SORT (no ReID)": (-105, 8),
        "ByteTrack": (8, 4),
        "SORT": (-38, 9),
        "OC-SORT": (10, 0),
        "BoostTrack": (10, 8),
        "Deep OC-SORT": (10, -12),
    }

    for ax, metric, title, offsets in [
        (axes[0], "HOTA", "Интегральное качество (HOTA) vs скорость трекера", offsets_hota),
        (axes[1], "AssA", "Качество ассоциации (AssA) vs скорость трекера", offsets_assa),
    ]:
        for cat, grp in df_overall.groupby("category", sort=False):
            ax.scatter(
                grp["tracker_fps"],
                grp[metric],
                s=115,
                c=CATEGORY_COLORS.get(cat, "#555555"),
                marker=CATEGORY_MARKERS.get(cat, "o"),
                edgecolors="white",
                linewidths=1.2,
                label=cat,
                zorder=4,
            )

        pts = df_overall[["tracker_fps", metric]].to_numpy()
        order = np.argsort(-pts[:, 0])
        pareto_pts = []
        best_y = -1e9
        for idx in order:
            if pts[idx, 1] > best_y:
                pareto_pts.append(pts[idx])
                best_y = pts[idx, 1]
        if len(pareto_pts) >= 2:
            p_arr = np.asarray(pareto_pts)
            ax.plot(p_arr[:, 0], p_arr[:, 1], color="#d62728", linestyle="--", linewidth=1.6, alpha=0.8, label="Парето-фронт", zorder=3)

        for _, row in df_overall.iterrows():
            dx, dy = offsets.get(row["tracker"], (6, 5))
            ax.annotate(
                row["tracker"],
                xy=(row["tracker_fps"], row[metric]),
                xytext=(dx, dy),
                textcoords="offset points",
                fontsize=8.6,
                arrowprops={"arrowstyle": "-", "color": "#aaaaaa", "lw": 0.7} if abs(dx) > 25 or abs(dy) > 10 else None,
            )

        ax.set_xscale("log")
        ax.set_xlim(18, 6500)
        ymin, ymax = ax.get_ylim()
        ax.set_ylim(ymin - 0.35, ymax + 0.45)
        ax.set_xlabel("Производительность трекера, FPS (лог. шкала, без детектора)")
        ax.set_ylabel(f"{metric}, %")
        ax.set_title(title)
        ax.axvline(30.0, color="#888888", linestyle=":", linewidth=1.1, alpha=0.8)
        ax.text(32.5, ymin - 0.15, "30 FPS", fontsize=8.5, color="#666666")
        ax.legend(frameon=True, facecolor="white", framealpha=0.95, fontsize=8.5, loc="lower center")

    fig.suptitle("Компромисс «качество — скорость» на MOT17 half-val (единый детектор YOLOv8s)", fontsize=13.5, fontweight="bold", y=1.01)
    fig.tight_layout()
    fig.savefig(out_path, bbox_inches="tight")
    plt.close(fig)


def plot_per_scene_breakdown(df_seq: pd.DataFrame, out_path: Path) -> None:
    """Grouped bar chart of HOTA and IDSW across static CCTV vs moving camera scenes."""
    seqs = list(df_seq["sequence"].unique())
    trackers = list(df_seq["tracker"].unique())
    x = np.arange(len(trackers))
    width = 0.25

    fig, axes = plt.subplots(2, 1, figsize=(12.8, 8.6), sharex=True)
    seq_colors = ["#2b5c8f", "#d95f02", "#1b9e77"]

    for idx, seq in enumerate(seqs):
        sub = df_seq[df_seq["sequence"] == seq].set_index("tracker").reindex(trackers)
        label = f"{SEQUENCE_METADATA.get(seq, {}).get('short', seq)}: {SEQUENCE_METADATA.get(seq, {}).get('label_ru', seq)}"
        offset = (idx - (len(seqs) - 1) / 2.0) * width

        bars1 = axes[0].bar(x + offset, sub["HOTA"], width, label=label, color=seq_colors[idx % len(seq_colors)], alpha=0.9)
        bars2 = axes[1].bar(x + offset, sub["IDSW"], width, label=label, color=seq_colors[idx % len(seq_colors)], alpha=0.9)
        for b in bars1:
            h = b.get_height()
            axes[0].text(b.get_x() + b.get_width() / 2, h + 0.6, f"{h:.1f}", ha="center", va="bottom", fontsize=7.6)
        for b in bars2:
            h = b.get_height()
            axes[1].text(b.get_x() + b.get_width() / 2, h + 0.3, f"{int(h)}", ha="center", va="bottom", fontsize=7.6)

    axes[0].set_ylim(0, 66)
    axes[0].set_ylabel("HOTA, %")
    axes[0].set_title("Качество отслеживания (HOTA) по типам сцен видеонаблюдения", pad=30)
    axes[0].legend(frameon=True, facecolor="white", fontsize=8.8, loc="upper center", bbox_to_anchor=(0.5, 1.13), ncol=3)

    axes[1].set_ylim(0, max(28, df_seq["IDSW"].max() + 4))
    axes[1].set_ylabel("Число переключений ID (IDSW, меньше — лучше)")
    axes[1].set_title("Число переключений идентификаторов (IDSW) по сценам")
    axes[1].set_xticks(x)
    axes[1].set_xticklabels(trackers, rotation=18, ha="right")

    fig.tight_layout()
    fig.savefig(out_path, bbox_inches="tight")
    plt.close(fig)


def plot_fps_degradation(df_fps: pd.DataFrame, out_path: Path) -> None:
    """Line plots showing HOTA and AssA degradation from 30 FPS down to 5 FPS."""
    fig, axes = plt.subplots(1, 2, figsize=(13.2, 5.0))
    palette = plt.cm.tab10.colors

    trackers = list(df_fps["tracker"].unique())
    for idx, trk in enumerate(trackers):
        sub = df_fps[df_fps["tracker"] == trk].sort_values("effective_fps", ascending=False)
        color = palette[idx % len(palette)]
        axes[0].plot(sub["effective_fps"], sub["HOTA"], marker="o", linewidth=2.1, markersize=6, label=trk, color=color)
        axes[1].plot(sub["effective_fps"], sub["AssA"], marker="s", linewidth=2.1, markersize=6, label=trk, color=color)

    for ax, ylabel, title in [
        (axes[0], "HOTA, %", "Деградация HOTA при снижении FPS потока"),
        (axes[1], "AssA, %", "Деградация ассоциации (AssA) при снижении FPS"),
    ]:
        ax.set_xticks([30, 15, 10, 5])
        ax.invert_xaxis()
        ax.set_xlabel("Эффективная частота кадров видеопотока, FPS (убывание →)")
        ax.set_ylabel(ylabel)
        ax.set_title(title)
        ax.legend(frameon=True, facecolor="white", fontsize=8.8)

    fig.suptitle("Стресс-тест видеонаблюдения: устойчивость трекеров к пониженному FPS (30 → 5 к/с)", fontsize=13, fontweight="bold", y=1.01)
    fig.tight_layout()
    fig.savefig(out_path, bbox_inches="tight")
    plt.close(fig)


def plot_detector_sensitivity(df_det: pd.DataFrame, out_path: Path) -> None:
    """Compare tracker HOTA under lightweight (YOLOv8n) vs stronger (YOLOv8s) detector."""
    detectors = list(df_det["detector"].unique())
    trackers = list(df_det["tracker"].unique())
    x = np.arange(len(trackers))
    width = 0.35

    fig, axes = plt.subplots(1, 2, figsize=(13.0, 4.8))
    colors = ["#2b5c8f", "#e68a00"]

    for ax, metric, title in [
        (axes[0], "HOTA", "Влияние детектора на HOTA"),
        (axes[1], "AssA", "Влияние детектора на качество ассоциации (AssA)"),
    ]:
        for idx, det in enumerate(detectors):
            sub = df_det[df_det["detector"] == det].set_index("tracker").reindex(trackers)
            fps_val = sub["detector_fps"].iloc[0]
            offset = (idx - 0.5) * width
            bars = ax.bar(x + offset, sub[metric], width, label=f"{det} ({fps_val:.0f} FPS)", color=colors[idx % 2], alpha=0.9)
            for b in bars:
                h = b.get_height()
                ax.text(b.get_x() + b.get_width() / 2, h + 0.4, f"{h:.1f}", ha="center", va="bottom", fontsize=8)
        ax.set_xticks(x)
        ax.set_xticklabels(trackers, rotation=20, ha="right")
        ax.set_ylabel(f"{metric}, %")
        ax.set_title(title)
        ax.legend(frameon=True, facecolor="white", fontsize=9)

    fig.suptitle("Чувствительность трекеров к качеству детектора (MOT17 half-val)", fontsize=13, fontweight="bold", y=1.01)
    fig.tight_layout()
    fig.savefig(out_path, bbox_inches="tight")
    plt.close(fig)


def plot_scalability(df_scale: pd.DataFrame, out_path: Path) -> None:
    """Plot tracker per-frame latency (ms) as a function of number of detected people N."""
    fig, ax = plt.subplots(figsize=(9.5, 5.0))
    selected = ["SORT", "ByteTrack", "OC-SORT", "BoT-SORT (no ReID)", "BoT-SORT (+ReID)", "Deep OC-SORT", "StrongSORT", "BoostTrack"]
    palette = plt.cm.tab10.colors

    # Bin detection counts into clean buckets
    df = df_scale.copy()
    df["det_bin"] = (df["num_dets"] // 5) * 5 + 2.5

    for idx, trk in enumerate(selected):
        sub = df[df["tracker"] == trk]
        if sub.empty:
            continue
        grouped = sub.groupby("det_bin")["latency_ms"].agg(["mean", "count"]).reset_index()
        grouped = grouped[grouped["count"] >= 5]
        ax.plot(grouped["det_bin"], grouped["mean"], marker="o", linewidth=2.0, markersize=5, label=trk, color=palette[idx % len(palette)])

    ax.set_yscale("log")
    ax.set_xlabel("Число детекций людей в кадре, N")
    ax.set_ylabel("Задержка трекера на кадр, мс (лог. шкала)")
    ax.set_title("Масштабируемость трекеров при росте числа людей в кадре")
    ax.axhline(33.3, color="#d62728", linestyle=":", linewidth=1.2, label="Бюджет 30 FPS (33.3 мс)")
    ax.legend(frameon=True, facecolor="white", fontsize=8.5, ncol=2)
    fig.tight_layout()
    fig.savefig(out_path, bbox_inches="tight")
    plt.close(fig)


def render_qualitative_grid(
    data_root: Path,
    preds_root: Path,
    seq_name: str,
    target_frame: int,
    tracker_keys: List[Tuple[str, str]],
    out_path: Path,
    trail_len: int = 25,
) -> None:
    """Render a 2x2 qualitative comparison grid with bounding boxes, IDs, and trajectory trails."""
    img_path = data_root / "MOT17" / "train" / seq_name / "img1" / f"{target_frame:06d}.jpg"
    base_img = cv2.imread(str(img_path))
    if base_img is None:
        return

    fig, axes = plt.subplots(2, 2, figsize=(14.0, 8.2))
    axes_flat = axes.ravel()

    for ax, (t_key, title) in zip(axes_flat, tracker_keys):
        pred_file = preds_root / t_key / f"{seq_name}.txt"
        preds = load_mot_predictions(pred_file)
        canvas = base_img.copy()

        # Collect short trajectory history up to target_frame
        trails: Dict[int, List[Tuple[int, int]]] = {}
        for f in range(max(1, target_frame - trail_len), target_frame + 1):
            if f not in preds:
                continue
            ids, boxes = preds[f]
            for obj_id, box in zip(ids, boxes):
                cx = int((box[0] + box[2]) / 2.0)
                cy = int(box[3])  # footpoint
                trails.setdefault(int(obj_id), []).append((cx, cy))

        # Draw trails and current boxes
        if target_frame in preds:
            ids, boxes = preds[target_frame]
            for obj_id, box in zip(ids, boxes):
                oid = int(obj_id)
                color = _id_color_bgr(oid)
                pts = trails.get(oid, [])
                for k in range(1, len(pts)):
                    cv2.line(canvas, pts[k - 1], pts[k], color, 2, cv2.LINE_AA)
                x1, y1, x2, y2 = [int(v) for v in box]
                cv2.rectangle(canvas, (x1, y1), (x2, y2), color, 2)
                label = f"ID {oid}"
                (tw, th), _ = cv2.getTextSize(label, cv2.FONT_HERSHEY_SIMPLEX, 0.55, 2)
                ty = max(th + 6, y1 - 4)
                cv2.rectangle(canvas, (x1, ty - th - 4), (x1 + tw + 6, ty + 2), color, -1)
                cv2.putText(
                    canvas,
                    label,
                    (x1 + 3, ty - 2),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.55,
                    (255, 255, 255),
                    2,
                    cv2.LINE_AA,
                )

        ax.imshow(cv2.cvtColor(canvas, cv2.COLOR_BGR2RGB))
        ax.set_title(title, fontsize=11.5, fontweight="bold")
        ax.axis("off")

    fig.suptitle(f"Визуальное сравнение треков и траекторий: {seq_name}, кадр #{target_frame}", fontsize=13, fontweight="bold", y=0.98)
    fig.tight_layout()
    fig.savefig(out_path, bbox_inches="tight", dpi=150)
    plt.close(fig)


def generate_all_figures(results_dir: Path = Path("results/pilot"), data_root: Path = Path("data")) -> None:
    fig_dir = results_dir / "figures"
    fig_dir.mkdir(parents=True, exist_ok=True)

    df_overall = pd.read_csv(results_dir / "overall_metrics.csv")
    df_seq = pd.read_csv(results_dir / "per_sequence_metrics.csv")
    df_fps = pd.read_csv(results_dir / "fps_degradation.csv")

    plot_pareto_quality_speed(df_overall, fig_dir / "pareto_hota_fps.png")
    plot_per_scene_breakdown(df_seq, fig_dir / "per_scene_comparison.png")
    plot_fps_degradation(df_fps, fig_dir / "fps_degradation.png")

    scale_csv = results_dir / "scalability_samples.csv"
    if scale_csv.exists():
        plot_scalability(pd.read_csv(scale_csv), fig_dir / "scalability_latency.png")

    det_csv = results_dir / "detector_sensitivity.csv"
    if det_csv.exists():
        plot_detector_sensitivity(pd.read_csv(det_csv), fig_dir / "detector_sensitivity.png")

    # Qualitative frame from MOT17-04 (dense static CCTV) and MOT17-11 (moving mall camera)
    qual_trackers = [
        ("sort", "SORT (2016, motion-only)"),
        ("bytetrack", "ByteTrack (2022, motion-only)"),
        ("ocsort", "OC-SORT (2023, OC-KF)"),
        ("botsort", "BoT-SORT (+ReID +CMC)"),
    ]
    render_qualitative_grid(
        data_root, results_dir / "preds", "MOT17-04-FRCNN", 780, qual_trackers, fig_dir / "qualitative_mot17_04.png"
    )
    render_qualitative_grid(
        data_root, results_dir / "preds", "MOT17-11-FRCNN", 680, qual_trackers, fig_dir / "qualitative_mot17_11.png"
    )
    print(f"Saved all figures to {fig_dir}")


if __name__ == "__main__":
    generate_all_figures()
