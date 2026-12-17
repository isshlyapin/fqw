"""Core fair MOT benchmark runner (main benchmark + FPS degradation + detector sensitivity)."""

from __future__ import annotations

import argparse
import gc
import json
import time
import warnings
from pathlib import Path
from typing import Dict, List, Tuple

import cv2
import numpy as np
import pandas as pd
import torch
from tqdm import tqdm

# Suppress spurious Apple Accelerate BLAS matmul RuntimeWarnings in NumPy 2.x
warnings.filterwarnings("ignore", category=RuntimeWarning)

from mot_bench.datasets import (
    PILOT_SEQUENCES,
    SEQUENCE_METADATA,
    SequenceInfo,
    download_mot17_sequences,
)
from mot_bench.detector import DetectionCache, resolve_device, run_or_load_detections
from mot_bench.metrics import (
    MOTMetrics,
    aggregate_metrics,
    evaluate_sequence,
    load_mot_gt,
)
from mot_bench.trackers import (
    DEFAULT_PILOT_TRACKERS,
    TRACKER_REGISTRY,
    build_tracker,
)


def _save_mot_predictions(
    pred_path: Path,
    pred_by_frame: Dict[int, Tuple[np.ndarray, np.ndarray]],
) -> None:
    pred_path.parent.mkdir(parents=True, exist_ok=True)
    lines: List[str] = []
    for fid in sorted(pred_by_frame.keys()):
        ids, boxes = pred_by_frame[fid]
        for obj_id, box in zip(ids, boxes):
            x1, y1, x2, y2 = box
            w = x2 - x1
            h = y2 - y1
            # 1-based positive ID in standard MOTChallenge format
            lines.append(f"{fid},{int(obj_id) + 1},{x1:.2f},{y1:.2f},{w:.2f},{h:.2f},1,-1,-1,-1\n")
    pred_path.write_text("".join(lines), encoding="utf-8")


def run_tracker_on_sequence(
    tracker_key: str,
    seq: SequenceInfo,
    frames_bgr: Dict[int, np.ndarray],
    det_cache: DetectionCache,
    frame_ids: List[int],
    device: str,
) -> Tuple[Dict[int, Tuple[np.ndarray, np.ndarray]], List[float], List[int]]:
    """Run a single tracker on preloaded frames & cached detections, measuring pure tracker latency."""
    tracker = build_tracker(tracker_key, device=device)
    uses_mps = TRACKER_REGISTRY[tracker_key].uses_reid and device == "mps"

    # One warmup call on a blank/first copy is skipped for tracker state cleanliness;
    # instead ReID weights are already initialized during build_tracker().
    pred_by_frame: Dict[int, Tuple[np.ndarray, np.ndarray]] = {}
    tracker_times_ms: List[float] = []
    det_counts: List[int] = []

    for fid in frame_ids:
        img = frames_bgr[fid]
        dets = det_cache.detections_by_frame[fid]
        if dets is None or len(dets) == 0:
            dets_in = np.empty((0, 6), dtype=np.float32)
        else:
            dets_in = np.ascontiguousarray(dets, dtype=np.float32)

        t0 = time.perf_counter()
        tracks = tracker.update(dets_in, img)
        if uses_mps:
            torch.mps.synchronize()
        elapsed_ms = (time.perf_counter() - t0) * 1000.0

        tracker_times_ms.append(elapsed_ms)
        det_counts.append(len(dets_in))

        if tracks is not None and len(tracks) > 0:
            arr = np.asarray(tracks, dtype=np.float64)
            boxes = arr[:, :4]
            ids = arr[:, 4].astype(np.int64)
            pred_by_frame[fid] = (ids, boxes)

    return pred_by_frame, tracker_times_ms, det_counts


def run_pilot_benchmark(
    data_root: Path = Path("data"),
    results_dir: Path = Path("results/pilot"),
    sequences: List[str] = PILOT_SEQUENCES,
    trackers: List[str] = DEFAULT_PILOT_TRACKERS,
    detector_name: str = "weights/yolov8s.pt",
    light_detector_name: str = "weights/yolov8n.pt",
    fps_strides: List[int] = [1, 2, 3, 6],
    device: str = "auto",
    imgsz: int = 960,
    run_detector_ablation: bool = True,
) -> None:
    """Execute the full pilot benchmark suite and save structured CSV/JSON results."""
    results_dir.mkdir(parents=True, exist_ok=True)
    preds_root = results_dir / "preds"
    actual_device = resolve_device(device)
    print(f"=== MOT Fair Benchmark | Device: {actual_device} | Detector: {detector_name} ===")

    seq_infos = download_mot17_sequences(data_root, sequences=sequences, split="half-val")

    # 1. Cache detections for primary (and optional light) detector
    det_caches_main: Dict[str, DetectionCache] = {}
    det_caches_light: Dict[str, DetectionCache] = {}
    for seq in seq_infos:
        det_caches_main[seq.name] = run_or_load_detections(
            seq, detector_name=detector_name, device=actual_device, imgsz=imgsz
        )
        if run_detector_ablation:
            det_caches_light[seq.name] = run_or_load_detections(
                seq, detector_name=light_detector_name, device=actual_device, imgsz=imgsz
            )

    # Pre-warm ReID weights once before timing starts
    if any(TRACKER_REGISTRY[t].uses_reid for t in trackers):
        print("Pre-warming ReID encoder weights (osnet-x0-25-msmt17)...")
        _warm = build_tracker("botsort", device=actual_device)
        dummy_img = np.zeros((480, 640, 3), dtype=np.uint8)
        dummy_det = np.array([[50.0, 50.0, 150.0, 250.0, 0.9, 0.0]], dtype=np.float32)
        _warm.update(dummy_det, dummy_img)
        if actual_device == "mps":
            torch.mps.synchronize()
        del _warm

    # Accumulators
    # main_metrics[tracker][seq_name] = MOTMetrics
    main_metrics: Dict[str, Dict[str, MOTMetrics]] = {t: {} for t in trackers}
    main_timings: Dict[str, List[float]] = {t: [] for t in trackers}
    main_det_counts: Dict[str, List[int]] = {t: [] for t in trackers}
    per_seq_rows: List[Dict] = []

    # FPS stress-test metrics[stride][tracker] = list of MOTMetrics across sequences
    fps_trackers = [t for t in ["sort", "bytetrack", "ocsort", "botsort_noreid", "botsort", "deepocsort", "boosttrack"] if t in trackers]
    fps_metrics: Dict[int, Dict[str, List[MOTMetrics]]] = {
        s: {t: [] for t in fps_trackers} for s in fps_strides
    }
    fps_timings: Dict[int, Dict[str, List[float]]] = {
        s: {t: [] for t in fps_trackers} for s in fps_strides
    }

    # Light detector ablation metrics[tracker] = list of MOTMetrics
    light_trackers = [t for t in ["sort", "bytetrack", "ocsort", "botsort_noreid", "botsort", "deepocsort", "boosttrack"] if t in trackers]
    light_metrics: Dict[str, List[MOTMetrics]] = {t: [] for t in light_trackers}
    light_timings: Dict[str, List[float]] = {t: [] for t in light_trackers}

    det_times_main_all: List[float] = []
    det_times_light_all: List[float] = []

    # Process ONE sequence at a time so decoded frames stay fast in RAM (<4 GB peak)
    for seq in seq_infos:
        print(f"\n--- Loading frames for {seq.name} ({len(seq.frame_ids)} frames) ---")
        frames_bgr: Dict[int, np.ndarray] = {}
        for fid in tqdm(seq.frame_ids, desc=f"Read {seq.name}", unit="img"):
            img = cv2.imread(str(seq.frame_path(fid)))
            if img is None:
                raise FileNotFoundError(f"Failed to read {seq.frame_path(fid)}")
            frames_bgr[fid] = img

        gt_by_frame, dist_by_frame = load_mot_gt(seq.gt_path, frame_ids=seq.frame_ids)
        det_cache = det_caches_main[seq.name]
        det_times_main_all.extend(det_cache.frame_times_ms)

        # (A) Primary 30-FPS benchmark across all trackers
        for t_key in trackers:
            meta = TRACKER_REGISTRY[t_key]
            print(f"  Running {meta.display_name:<20s} on {seq.name} (30 FPS)...", end="", flush=True)
            preds, t_ms, d_cnt = run_tracker_on_sequence(
                t_key, seq, frames_bgr, det_cache, seq.frame_ids, device=actual_device
            )
            _save_mot_predictions(preds_root / t_key / f"{seq.name}.txt", preds)
            m = evaluate_sequence(seq.frame_ids, gt_by_frame, preds, distractors_by_frame=dist_by_frame)
            main_metrics[t_key][seq.name] = m
            main_timings[t_key].extend(t_ms)
            main_det_counts[t_key].extend(d_cnt)

            trk_mean_ms = float(np.mean(t_ms))
            trk_fps = 1000.0 / trk_mean_ms if trk_mean_ms > 0 else 0.0
            e2e_ms = det_cache.mean_ms + trk_mean_ms
            e2e_fps = 1000.0 / e2e_ms if e2e_ms > 0 else 0.0
            print(
                f" HOTA={m.hota*100:5.2f}  AssA={m.assa*100:5.2f}  IDF1={m.idf1*100:5.2f}  "
                f"MOTA={m.mota*100:5.2f}  IDSW={m.idsw:3d}  TrkFPS={trk_fps:6.1f}"
            )

            row = {
                "sequence": seq.name,
                "seq_short": SEQUENCE_METADATA.get(seq.name, {}).get("short", seq.name),
                "camera_type": SEQUENCE_METADATA.get(seq.name, {}).get("camera", "unknown"),
                "tracker_key": t_key,
                "tracker": meta.display_name,
                "year": meta.year,
                "category": meta.category,
                "uses_reid": meta.uses_reid,
                "uses_cmc": meta.uses_cmc,
                **m.to_dict(),
                "tracker_ms_mean": round(trk_mean_ms, 2),
                "tracker_ms_p95": round(float(np.percentile(t_ms, 95)), 2),
                "tracker_fps": round(trk_fps, 1),
                "detector_ms_mean": round(det_cache.mean_ms, 2),
                "e2e_fps": round(e2e_fps, 1),
            }
            per_seq_rows.append(row)

            # Reuse stride=1 directly for the FPS degradation table
            if t_key in fps_trackers and 1 in fps_strides:
                fps_metrics[1][t_key].append(m)
                fps_timings[1][t_key].extend(t_ms)

        # (B) FPS degradation stress test (stride > 1)
        for stride in fps_strides:
            if stride == 1:
                continue
            eff_fps = round(seq.fps / stride, 1)
            sub_fids = seq.frame_ids[::stride]
            gt_sub, dist_sub = load_mot_gt(seq.gt_path, frame_ids=sub_fids)
            print(f"  [FPS Stress-Test] {seq.name} @ {eff_fps} FPS (stride={stride}, {len(sub_fids)} frames)")
            for t_key in fps_trackers:
                preds, t_ms, _ = run_tracker_on_sequence(
                    t_key, seq, frames_bgr, det_cache, sub_fids, device=actual_device
                )
                m = evaluate_sequence(sub_fids, gt_sub, preds, distractors_by_frame=dist_sub)
                fps_metrics[stride][t_key].append(m)
                fps_timings[stride][t_key].extend(t_ms)

        # (C) Lightweight detector ablation (YOLOv8n vs YOLOv8s)
        if run_detector_ablation:
            det_light = det_caches_light[seq.name]
            det_times_light_all.extend(det_light.frame_times_ms)
            print(f"  [Light Detector] {seq.name} with {light_detector_name}")
            for t_key in light_trackers:
                preds, t_ms, _ = run_tracker_on_sequence(
                    t_key, seq, frames_bgr, det_light, seq.frame_ids, device=actual_device
                )
                m = evaluate_sequence(seq.frame_ids, gt_by_frame, preds, distractors_by_frame=dist_by_frame)
                light_metrics[t_key].append(m)
                light_timings[t_key].extend(t_ms)

        del frames_bgr
        gc.collect()

    # ------------------------------------------------------------------
    # Aggregate & save tables
    # ------------------------------------------------------------------
    det_main_mean_ms = float(np.mean(det_times_main_all))
    det_main_fps = 1000.0 / det_main_mean_ms

    overall_rows: List[Dict] = []
    for t_key in trackers:
        meta = TRACKER_REGISTRY[t_key]
        agg = aggregate_metrics([main_metrics[t_key][s.name] for s in seq_infos])
        t_arr = np.asarray(main_timings[t_key], dtype=np.float64)
        trk_mean_ms = float(np.mean(t_arr))
        trk_p95_ms = float(np.percentile(t_arr, 95))
        trk_fps = 1000.0 / trk_mean_ms if trk_mean_ms > 0 else 0.0
        e2e_ms = det_main_mean_ms + trk_mean_ms
        e2e_fps = 1000.0 / e2e_ms if e2e_ms > 0 else 0.0

        overall_rows.append(
            {
                "tracker_key": t_key,
                "tracker": meta.display_name,
                "year": meta.year,
                "category": meta.category,
                "uses_reid": meta.uses_reid,
                "uses_cmc": meta.uses_cmc,
                **agg.to_dict(),
                "tracker_ms_mean": round(trk_mean_ms, 2),
                "tracker_ms_p95": round(trk_p95_ms, 2),
                "tracker_fps": round(trk_fps, 1),
                "detector_ms_mean": round(det_main_mean_ms, 2),
                "detector_fps": round(det_main_fps, 1),
                "e2e_fps": round(e2e_fps, 1),
            }
        )

    df_overall = pd.DataFrame(overall_rows)
    df_per_seq = pd.DataFrame(per_seq_rows)
    df_overall.to_csv(results_dir / "overall_metrics.csv", index=False)
    df_per_seq.to_csv(results_dir / "per_sequence_metrics.csv", index=False)

    # Save per-frame scalability data (tracker latency vs detection count)
    scalability_rows = []
    for t_key in trackers:
        for ms, cnt in zip(main_timings[t_key], main_det_counts[t_key]):
            scalability_rows.append({"tracker_key": t_key, "tracker": TRACKER_REGISTRY[t_key].display_name, "num_dets": cnt, "latency_ms": ms})
    pd.DataFrame(scalability_rows).to_csv(results_dir / "scalability_samples.csv", index=False)

    # Save FPS stress-test summary
    fps_rows = []
    for stride in fps_strides:
        eff_fps = round(30.0 / stride, 1)
        for t_key in fps_trackers:
            meta = TRACKER_REGISTRY[t_key]
            agg = aggregate_metrics(fps_metrics[stride][t_key])
            trk_ms = float(np.mean(fps_timings[stride][t_key]))
            fps_rows.append(
                {
                    "stride": stride,
                    "effective_fps": eff_fps,
                    "tracker_key": t_key,
                    "tracker": meta.display_name,
                    "category": meta.category,
                    **agg.to_dict(),
                    "tracker_ms_mean": round(trk_ms, 2),
                    "tracker_fps": round(1000.0 / trk_ms, 1) if trk_ms > 0 else 0.0,
                }
            )
    df_fps = pd.DataFrame(fps_rows)
    df_fps.to_csv(results_dir / "fps_degradation.csv", index=False)

    # Save Detector sensitivity summary
    if run_detector_ablation:
        det_light_mean_ms = float(np.mean(det_times_light_all))
        det_light_fps = 1000.0 / det_light_mean_ms
        det_ablation_rows = []
        for t_key in light_trackers:
            meta = TRACKER_REGISTRY[t_key]
            # Main detector row
            m_main = aggregate_metrics([main_metrics[t_key][s.name] for s in seq_infos])
            trk_main_ms = float(np.mean(main_timings[t_key]))
            det_ablation_rows.append(
                {
                    "detector": Path(detector_name).stem,
                    "detector_fps": round(det_main_fps, 1),
                    "tracker_key": t_key,
                    "tracker": meta.display_name,
                    **m_main.to_dict(),
                    "e2e_fps": round(1000.0 / (det_main_mean_ms + trk_main_ms), 1),
                }
            )
            # Light detector row
            m_light = aggregate_metrics(light_metrics[t_key])
            trk_light_ms = float(np.mean(light_timings[t_key]))
            det_ablation_rows.append(
                {
                    "detector": Path(light_detector_name).stem,
                    "detector_fps": round(det_light_fps, 1),
                    "tracker_key": t_key,
                    "tracker": meta.display_name,
                    **m_light.to_dict(),
                    "e2e_fps": round(1000.0 / (det_light_mean_ms + trk_light_ms), 1),
                }
            )
        pd.DataFrame(det_ablation_rows).to_csv(results_dir / "detector_sensitivity.csv", index=False)

    # Save run metadata
    run_meta = {
        "device": actual_device,
        "detector": detector_name,
        "light_detector": light_detector_name if run_detector_ablation else None,
        "imgsz": imgsz,
        "sequences": [
            {"name": s.name, "frames": len(s.frame_ids), "fps": s.fps, "resolution": f"{s.width}x{s.height}"}
            for s in seq_infos
        ],
        "detector_main_mean_ms": round(det_main_mean_ms, 2),
        "detector_main_fps": round(det_main_fps, 1),
    }
    (results_dir / "run_meta.json").write_text(json.dumps(run_meta, indent=2, ensure_ascii=False), encoding="utf-8")

    print("\n================ PILOT BENCHMARK SUMMARY (MOT17 half-val, 3 sequences) ================")
    cols = ["tracker", "category", "HOTA", "DetA", "AssA", "IDF1", "MOTA", "IDSW", "tracker_fps", "e2e_fps"]
    print(df_overall[cols].to_markdown(index=False))


def main() -> None:
    parser = argparse.ArgumentParser(description="Run fair MOT pilot benchmark")
    parser.add_argument("--device", default="auto", help="auto | mps | cpu | cuda:0")
    parser.add_argument("--detector", default="weights/yolov8s.pt")
    parser.add_argument("--light-detector", default="weights/yolov8n.pt")
    parser.add_argument("--imgsz", type=int, default=960)
    parser.add_argument("--no-light-detector", action="store_true")
    parser.add_argument("--results-dir", type=Path, default=Path("results/pilot"))
    args = parser.parse_args()

    run_pilot_benchmark(
        results_dir=args.results_dir,
        detector_name=args.detector,
        light_detector_name=args.light_detector,
        device=args.device,
        imgsz=args.imgsz,
        run_detector_ablation=not args.no_light_detector,
    )


if __name__ == "__main__":
    main()
