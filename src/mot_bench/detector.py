"""Shared pedestrian detector with disk caching for fair MOT benchmarking.

All Tracking-by-Detection trackers receive the exact same cached detections
(person class only, low confidence cutoff >= 0.05 so two-stage trackers like
ByteTrack and BoT-SORT can exploit low-confidence boxes during occlusions).
"""

from __future__ import annotations

import json
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List

import cv2
import numpy as np
import torch
from tqdm import tqdm
from ultralytics import YOLO

from mot_bench.datasets import SequenceInfo

COCO_PERSON_CLASS = 0


@dataclass
class DetectionCache:
    detector_name: str
    device: str
    conf_thresh: float
    imgsz: int
    detections_by_frame: Dict[int, np.ndarray]  # frame_id -> [N, 6] (x1, y1, x2, y2, conf, cls)
    frame_times_ms: List[float]

    @property
    def mean_ms(self) -> float:
        return float(np.mean(self.frame_times_ms)) if self.frame_times_ms else 0.0

    @property
    def p95_ms(self) -> float:
        return float(np.percentile(self.frame_times_ms, 95)) if self.frame_times_ms else 0.0

    @property
    def fps(self) -> float:
        return 1000.0 / self.mean_ms if self.mean_ms > 0 else 0.0


def resolve_device(preferred: str = "auto") -> str:
    if preferred != "auto":
        return preferred
    if torch.cuda.is_available():
        return "cuda:0"
    if torch.backends.mps.is_available():
        return "mps"
    return "cpu"


def run_or_load_detections(
    seq: SequenceInfo,
    detector_name: str = "yolov8s.pt",
    cache_dir: Path = Path("cache/detections"),
    device: str = "auto",
    conf_thresh: float = 0.05,
    imgsz: int = 960,
    force_recompute: bool = False,
) -> DetectionCache:
    """Compute detections once with a fixed YOLO model and cache them to disk."""
    cache_dir.mkdir(parents=True, exist_ok=True)
    det_stem = Path(detector_name).stem
    npz_path = cache_dir / f"{seq.name}_{seq.split}_{det_stem}_sz{imgsz}.npz"
    meta_path = cache_dir / f"{seq.name}_{seq.split}_{det_stem}_sz{imgsz}.json"

    if not force_recompute and npz_path.exists() and meta_path.exists():
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        data = np.load(npz_path)
        dets_by_frame = {int(fid): data[f"f_{fid}"] for fid in seq.frame_ids}
        return DetectionCache(
            detector_name=meta["detector_name"],
            device=meta["device"],
            conf_thresh=meta["conf_thresh"],
            imgsz=meta["imgsz"],
            detections_by_frame=dets_by_frame,
            frame_times_ms=meta["frame_times_ms"],
        )

    actual_device = resolve_device(device)
    model = YOLO(detector_name)
    # Warmup inference on the first frame so timing reflects steady-state speed
    first_img = cv2.imread(str(seq.frame_path(seq.frame_ids[0])))
    if first_img is not None:
        model.predict(
            first_img,
            classes=[COCO_PERSON_CLASS],
            conf=conf_thresh,
            imgsz=imgsz,
            device=actual_device,
            verbose=False,
        )
        if actual_device == "mps":
            torch.mps.synchronize()

    dets_by_frame: Dict[int, np.ndarray] = {}
    frame_times_ms: List[float] = []

    for fid in tqdm(seq.frame_ids, desc=f"Detect [{det_stem}] {seq.name}", unit="frm"):
        img = cv2.imread(str(seq.frame_path(fid)))
        if img is None:
            raise FileNotFoundError(f"Missing frame: {seq.frame_path(fid)}")

        t0 = time.perf_counter()
        results = model.predict(
            img,
            classes=[COCO_PERSON_CLASS],
            conf=conf_thresh,
            imgsz=imgsz,
            device=actual_device,
            verbose=False,
        )
        if actual_device == "mps":
            torch.mps.synchronize()
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        frame_times_ms.append(elapsed_ms)

        boxes = results[0].boxes
        if boxes is None or len(boxes) == 0:
            dets = np.empty((0, 6), dtype=np.float32)
        else:
            xyxy = boxes.xyxy.cpu().numpy().astype(np.float32)
            conf = boxes.conf.cpu().numpy().astype(np.float32)[:, None]
            cls = boxes.cls.cpu().numpy().astype(np.float32)[:, None]
            dets = np.concatenate([xyxy, conf, cls], axis=1)
        dets_by_frame[fid] = dets

    np.savez_compressed(npz_path, **{f"f_{fid}": arr for fid, arr in dets_by_frame.items()})
    meta = {
        "detector_name": detector_name,
        "device": actual_device,
        "conf_thresh": conf_thresh,
        "imgsz": imgsz,
        "frame_times_ms": frame_times_ms,
    }
    meta_path.write_text(json.dumps(meta, indent=2), encoding="utf-8")

    return DetectionCache(
        detector_name=detector_name,
        device=actual_device,
        conf_thresh=conf_thresh,
        imgsz=imgsz,
        detections_by_frame=dets_by_frame,
        frame_times_ms=frame_times_ms,
    )
