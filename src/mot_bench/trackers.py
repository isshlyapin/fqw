"""Unified tracker factory covering 2016-2024 Tracking-by-Detection algorithms.

Includes:
- Vanilla SORT (Bewley et al., ICIP 2016) implemented cleanly with FilterPy + Hungarian
- ByteTrack (ECCV 2022) via BoxMOT
- OC-SORT (CVPR 2023) via BoxMOT
- BoT-SORT without ReID (CMC + refined KF ablation) via BoxMOT
- BoT-SORT with ReID (CMC + OSNet ReID) via BoxMOT
- StrongSORT (TMM 2023, EMA ReID + NSA KF + ECC CMC) via BoxMOT
- Deep OC-SORT (ICIP 2023, adaptive ReID + OC-KF + CMC) via BoxMOT
- BoostTrack (MVA 2024, DLO/DUO boosting + ReID + CMC) via BoxMOT
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List

import boxmot
import numpy as np
from filterpy.kalman import KalmanFilter
from scipy.optimize import linear_sum_assignment

from mot_bench.metrics import compute_iou_matrix


@dataclass(frozen=True)
class TrackerMeta:
    key: str
    display_name: str
    year: int
    uses_reid: bool
    uses_cmc: bool
    category: str


TRACKER_REGISTRY: Dict[str, TrackerMeta] = {
    "sort": TrackerMeta("sort", "SORT", 2016, False, False, "Motion-only"),
    "bytetrack": TrackerMeta("bytetrack", "ByteTrack", 2022, False, False, "Motion-only"),
    "ocsort": TrackerMeta("ocsort", "OC-SORT", 2023, False, False, "Motion-only"),
    "botsort_noreid": TrackerMeta("botsort_noreid", "BoT-SORT (no ReID)", 2022, False, True, "Motion + CMC"),
    "botsort": TrackerMeta("botsort", "BoT-SORT (+ReID)", 2022, True, True, "Motion + CMC + ReID"),
    "deepocsort": TrackerMeta("deepocsort", "Deep OC-SORT", 2023, True, True, "Motion + CMC + ReID"),
    "strongsort": TrackerMeta("strongsort", "StrongSORT", 2023, True, True, "Motion + CMC + ReID"),
    "boosttrack": TrackerMeta("boosttrack", "BoostTrack", 2024, True, True, "Motion + CMC + ReID"),
}

DEFAULT_PILOT_TRACKERS: List[str] = [
    "sort",
    "bytetrack",
    "ocsort",
    "botsort_noreid",
    "botsort",
    "deepocsort",
    "strongsort",
    "boosttrack",
]


# ---------------------------------------------------------------------------
# Vanilla SORT (Bewley et al., ICIP 2016)
# ---------------------------------------------------------------------------
def _bbox_to_z(bbox: np.ndarray) -> np.ndarray:
    w = max(1e-6, bbox[2] - bbox[0])
    h = max(1e-6, bbox[3] - bbox[1])
    x = bbox[0] + w / 2.0
    y = bbox[1] + h / 2.0
    s = w * h
    r = w / h
    return np.array([x, y, s, r], dtype=np.float64).reshape((4, 1))


def _x_to_bbox(x: np.ndarray) -> np.ndarray:
    s = max(1e-6, float(x[2, 0]))
    r = max(1e-6, float(x[3, 0]))
    w = np.sqrt(s * r)
    h = s / max(w, 1e-6)
    cx = float(x[0, 0])
    cy = float(x[1, 0])
    return np.array([cx - w / 2.0, cy - h / 2.0, cx + w / 2.0, cy + h / 2.0], dtype=np.float64)


class _KalmanBoxTracker:
    """Constant-velocity 7-state Kalman Filter tracker from SORT (2016)."""

    def __init__(self, bbox: np.ndarray, track_id: int, score: float, cls: float):
        self.kf = KalmanFilter(dim_x=7, dim_z=4)
        self.kf.F = np.array(
            [
                [1, 0, 0, 0, 1, 0, 0],
                [0, 1, 0, 0, 0, 1, 0],
                [0, 0, 1, 0, 0, 0, 1],
                [0, 0, 0, 1, 0, 0, 0],
                [0, 0, 0, 0, 1, 0, 0],
                [0, 0, 0, 0, 0, 1, 0],
                [0, 0, 0, 0, 0, 0, 1],
            ],
            dtype=np.float64,
        )
        self.kf.H = np.array(
            [
                [1, 0, 0, 0, 0, 0, 0],
                [0, 1, 0, 0, 0, 0, 0],
                [0, 0, 1, 0, 0, 0, 0],
                [0, 0, 0, 1, 0, 0, 0],
            ],
            dtype=np.float64,
        )
        self.kf.R[2:, 2:] *= 10.0
        self.kf.P[4:, 4:] *= 1000.0
        self.kf.P *= 10.0
        self.kf.Q[-1, -1] *= 0.01
        self.kf.Q[4:, 4:] *= 0.01

        self.kf.x[:4] = _bbox_to_z(bbox)
        self.id = track_id
        self.score = score
        self.cls = cls
        self.time_since_update = 0
        self.hits = 1
        self.hit_streak = 1
        self.age = 0

    def update(self, bbox: np.ndarray, score: float) -> None:
        self.time_since_update = 0
        self.hits += 1
        self.hit_streak += 1
        self.score = score
        self.kf.update(_bbox_to_z(bbox))

    def predict(self) -> np.ndarray:
        if (self.kf.x[6, 0] + self.kf.x[2, 0]) <= 0:
            self.kf.x[6, 0] = 0.0
        self.kf.predict()
        self.age += 1
        if self.time_since_update > 0:
            self.hit_streak = 0
        self.time_since_update += 1
        return _x_to_bbox(self.kf.x)

    def get_state(self) -> np.ndarray:
        return _x_to_bbox(self.kf.x)


class VanillaSORT:
    """Clean reference implementation of SORT (Bewley et al., ICIP 2016)."""

    def __init__(
        self,
        max_age: int = 30,
        min_hits: int = 3,
        iou_threshold: float = 0.3,
        det_thresh: float = 0.5,
    ):
        self.max_age = max_age
        self.min_hits = min_hits
        self.iou_threshold = iou_threshold
        self.det_thresh = det_thresh
        self.trackers: List[_KalmanBoxTracker] = []
        self.frame_count = 0
        self._next_id = 1

    def update(self, dets: np.ndarray, img: np.ndarray | None = None) -> np.ndarray:
        self.frame_count += 1
        if dets is None or len(dets) == 0:
            filtered = np.empty((0, 6), dtype=np.float32)
        else:
            filtered = dets[dets[:, 4] >= self.det_thresh]

        # Predict existing tracks
        trks = np.zeros((len(self.trackers), 4), dtype=np.float64)
        to_del = []
        for t_idx, trk in enumerate(self.trackers):
            pos = trk.predict()
            if np.any(np.isnan(pos)):
                to_del.append(t_idx)
            else:
                trks[t_idx] = pos
        for t_idx in reversed(to_del):
            self.trackers.pop(t_idx)
            trks = np.delete(trks, t_idx, axis=0)

        # Associate detections to predicted tracks via IoU + Hungarian
        matched_d = set()
        matched_t = set()
        if len(filtered) > 0 and len(trks) > 0:
            iou_mat = compute_iou_matrix(filtered[:, :4], trks)
            r_ind, c_ind = linear_sum_assignment(-iou_mat)
            for d_idx, t_idx in zip(r_ind, c_ind):
                if iou_mat[d_idx, t_idx] >= self.iou_threshold:
                    self.trackers[t_idx].update(filtered[d_idx, :4], float(filtered[d_idx, 4]))
                    matched_d.add(d_idx)
                    matched_t.add(t_idx)

        # Spawn new tracks for unmatched detections
        for d_idx in range(len(filtered)):
            if d_idx not in matched_d:
                self.trackers.append(
                    _KalmanBoxTracker(
                        filtered[d_idx, :4],
                        track_id=self._next_id,
                        score=float(filtered[d_idx, 4]),
                        cls=float(filtered[d_idx, 5]) if filtered.shape[1] > 5 else 0.0,
                    )
                )
                self._next_id += 1

        # Emit active tracks and prune dead ones
        outputs = []
        surviving = []
        for trk in self.trackers:
            if trk.time_since_update <= self.max_age:
                surviving.append(trk)
            if trk.time_since_update < 1 and (
                trk.hit_streak >= self.min_hits or self.frame_count <= self.min_hits
            ):
                box = trk.get_state()
                outputs.append([box[0], box[1], box[2], box[3], float(trk.id), trk.score, trk.cls, 0.0])
        self.trackers = surviving

        if not outputs:
            return np.empty((0, 8), dtype=np.float32)
        return np.asarray(outputs, dtype=np.float32)


# ---------------------------------------------------------------------------
# Unified Factory
# ---------------------------------------------------------------------------
def build_tracker(
    name: str,
    device: str = "cpu",
    reid_model: str = "osnet-x0-25-msmt17",
):
    """Instantiate a fresh tracker instance with standardized config."""
    key = name.lower()
    reid_cfg = boxmot.ReIDConfig(model=reid_model, device=device, precision="fp32", batch_size=64)

    if key == "sort":
        return VanillaSORT(max_age=30, min_hits=3, iou_threshold=0.3, det_thresh=0.5)
    if key == "bytetrack":
        return boxmot.ByteTrack(config=boxmot.ByteTrackConfig())
    if key == "ocsort":
        return boxmot.OcSort(config=boxmot.OcSortConfig())
    if key == "botsort_noreid":
        return boxmot.BotSort(
            config=boxmot.BotSortConfig(use_embeddings=False, use_cmc=True),
        )
    if key == "botsort":
        return boxmot.BotSort(
            config=boxmot.BotSortConfig(use_embeddings=True, use_cmc=True),
            reid=reid_cfg,
        )
    if key == "deepocsort":
        return boxmot.DeepOcSort(
            config=boxmot.DeepOcSortConfig(),
            reid=reid_cfg,
        )
    if key == "strongsort":
        return boxmot.StrongSort(
            config=boxmot.StrongSortConfig(use_cmc=True),
            reid=reid_cfg,
        )
    if key == "boosttrack":
        return boxmot.BoostTrack(
            config=boxmot.BoostTrackConfig(use_embeddings=True, use_cmc=True),
            reid=reid_cfg,
        )
    raise ValueError(f"Unknown tracker '{name}'. Supported: {list(TRACKER_REGISTRY.keys())}")
