"""Pre-download YOLO and BoxMOT ReID weights into local workspace/cache."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import torch
from ultralytics import YOLO

from mot_bench.detector import resolve_device
from mot_bench.trackers import build_tracker


def main() -> None:
    weights_dir = Path("weights")
    weights_dir.mkdir(parents=True, exist_ok=True)
    device = resolve_device("auto")
    print(f"Resolved PyTorch device: {device} (mps_available={torch.backends.mps.is_available()})")

    for name in ("yolov8s.pt", "yolov8n.pt"):
        dst = weights_dir / name
        print(f"Ensuring YOLO weights: {dst}")
        YOLO(str(dst))

    print("Ensuring BoxMOT ReID weights (osnet-x0-25-msmt17)...")
    dummy_img = np.zeros((480, 640, 3), dtype=np.uint8)
    dummy_det = np.array([[50.0, 50.0, 150.0, 250.0, 0.9, 0.0]], dtype=np.float32)
    trk = build_tracker("botsort", device=device)
    out = trk.update(dummy_det, dummy_img)
    print(f"ReID warmup OK, tracks shape: {out.shape}")


if __name__ == "__main__":
    main()
