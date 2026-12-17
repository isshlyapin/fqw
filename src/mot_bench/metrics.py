"""Exact MOT evaluation metrics aligned with TrackEval / MOTChallenge specifications.

Implements:
- HOTA, DetA, AssA, LocA (Luiten et al., IJCV 2021) over alpha in [0.05..0.95]
- CLEAR MOT: MOTA, MOTP, FP, FN, IDSW, Frag, MT, ML (Bernardin & Stiefelhagen, 2008)
- Identity metrics: IDF1, IDP, IDR, IDTP, IDFP, IDFN (Ristani et al., 2016)
- Standard MOT17/MOT20 distractor preprocessing (removing predictions overlapping
  distractor/ignored ground-truth regions before scoring).
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Dict, Iterable, List, Tuple

import numpy as np
from scipy.optimize import linear_sum_assignment

# MOT17 / MOT20 pedestrian class IDs (TrackEval MOTChallenge2DBox standard)
PEDESTRIAN_CLASS = 1
DISTRACTOR_CLASSES = {2, 7, 8, 12}  # person on vehicle, static person, distractor, reflection


@dataclass
class MOTMetrics:
    hota: float
    deta: float
    assa: float
    loca: float
    mota: float
    idf1: float
    idp: float
    idr: float
    idsw: int
    frag: int
    fp: int
    fn: int
    tp: int
    num_gt: int
    num_pred: int
    num_gt_ids: int
    num_pred_ids: int
    mt: int
    ml: int
    # Exact per-alpha accumulators for TrackEval-compatible multi-sequence HOTA aggregation
    _hota_tp: np.ndarray | None = None
    _hota_fp: np.ndarray | None = None
    _hota_fn: np.ndarray | None = None
    _hota_ass_num: np.ndarray | None = None
    _hota_loc_sum: np.ndarray | None = None
    _idtp: int = 0

    def to_dict(self) -> Dict[str, float | int]:
        return {
            "HOTA": round(self.hota * 100, 2),
            "DetA": round(self.deta * 100, 2),
            "AssA": round(self.assa * 100, 2),
            "LocA": round(self.loca * 100, 2),
            "IDF1": round(self.idf1 * 100, 2),
            "MOTA": round(self.mota * 100, 2),
            "IDSW": int(self.idsw),
            "Frag": int(self.frag),
            "FP": int(self.fp),
            "FN": int(self.fn),
            "GT": int(self.num_gt),
            "MT": int(self.mt),
            "ML": int(self.ml),
        }


def compute_iou_matrix(boxes_a: np.ndarray, boxes_b: np.ndarray) -> np.ndarray:
    """Compute pairwise IoU between two sets of [x1, y1, x2, y2] boxes."""
    if len(boxes_a) == 0 or len(boxes_b) == 0:
        return np.zeros((len(boxes_a), len(boxes_b)), dtype=np.float64)

    a = np.asarray(boxes_a, dtype=np.float64)
    b = np.asarray(boxes_b, dtype=np.float64)

    inter_x1 = np.maximum(a[:, None, 0], b[None, :, 0])
    inter_y1 = np.maximum(a[:, None, 1], b[None, :, 1])
    inter_x2 = np.minimum(a[:, None, 2], b[None, :, 2])
    inter_y2 = np.minimum(a[:, None, 3], b[None, :, 3])

    inter_w = np.maximum(0.0, inter_x2 - inter_x1)
    inter_h = np.maximum(0.0, inter_y2 - inter_y1)
    inter_area = inter_w * inter_h

    area_a = np.maximum(0.0, a[:, 2] - a[:, 0]) * np.maximum(0.0, a[:, 3] - a[:, 1])
    area_b = np.maximum(0.0, b[:, 2] - b[:, 0]) * np.maximum(0.0, b[:, 3] - b[:, 1])

    union = area_a[:, None] + area_b[None, :] - inter_area
    return np.where(union > 0.0, inter_area / np.maximum(union, 1e-12), 0.0)


def load_mot_gt(
    gt_path: Path,
    frame_ids: Iterable[int] | None = None,
) -> Tuple[Dict[int, Tuple[np.ndarray, np.ndarray]], Dict[int, np.ndarray]]:
    """Load MOTChallenge gt.txt into active pedestrian GT and distractor regions.

    MOT format per row:
        frame, id, x, y, w, h, mark/conf, class, visibility

    Returns:
        gt_by_frame: frame_id -> (ids [N], boxes_xyxy [N, 4]) for valid pedestrians
        distractors_by_frame: frame_id -> boxes_xyxy [M, 4] for zero-mark / distractor boxes
    """
    allowed_frames = set(frame_ids) if frame_ids is not None else None
    raw = np.loadtxt(gt_path, delimiter=",")
    if raw.ndim == 1:
        raw = raw[None, :]

    gt_lists: Dict[int, List[Tuple[int, List[float]]]] = {}
    dist_lists: Dict[int, List[List[float]]] = {}

    for row in raw:
        frame = int(row[0])
        if allowed_frames is not None and frame not in allowed_frames:
            continue
        obj_id = int(row[1])
        x, y, w, h = float(row[2]), float(row[3]), float(row[4]), float(row[5])
        mark = int(row[6]) if len(row) > 6 else 1
        cls = int(row[7]) if len(row) > 7 else PEDESTRIAN_CLASS
        box = [x, y, x + w, y + h]

        if mark == 1 and cls == PEDESTRIAN_CLASS:
            gt_lists.setdefault(frame, []).append((obj_id, box))
        elif mark == 0 or cls in DISTRACTOR_CLASSES:
            dist_lists.setdefault(frame, []).append(box)

    gt_by_frame: Dict[int, Tuple[np.ndarray, np.ndarray]] = {}
    for frame, items in gt_lists.items():
        ids = np.array([it[0] for it in items], dtype=np.int64)
        boxes = np.array([it[1] for it in items], dtype=np.float64)
        gt_by_frame[frame] = (ids, boxes)

    distractors_by_frame: Dict[int, np.ndarray] = {}
    for frame, boxes in dist_lists.items():
        distractors_by_frame[frame] = np.array(boxes, dtype=np.float64)

    return gt_by_frame, distractors_by_frame


def load_mot_predictions(
    pred_path: Path,
    frame_ids: Iterable[int] | None = None,
) -> Dict[int, Tuple[np.ndarray, np.ndarray]]:
    """Load MOTChallenge tracker predictions (frame, id, x, y, w, h, ...)."""
    allowed_frames = set(frame_ids) if frame_ids is not None else None
    pred_lists: Dict[int, List[Tuple[int, List[float]]]] = {}

    if not pred_path.exists() or pred_path.stat().st_size == 0:
        return {}

    raw = np.loadtxt(pred_path, delimiter=",")
    if raw.ndim == 1:
        raw = raw[None, :]

    for row in raw:
        frame = int(row[0])
        if allowed_frames is not None and frame not in allowed_frames:
            continue
        obj_id = int(row[1])
        x, y, w, h = float(row[2]), float(row[3]), float(row[4]), float(row[5])
        pred_lists.setdefault(frame, []).append((obj_id, [x, y, x + w, y + h]))

    out: Dict[int, Tuple[np.ndarray, np.ndarray]] = {}
    for frame, items in pred_lists.items():
        ids = np.array([it[0] for it in items], dtype=np.int64)
        boxes = np.array([it[1] for it in items], dtype=np.float64)
        out[frame] = (ids, boxes)
    return out


def _preprocess_frame_predictions(
    gt_boxes: np.ndarray,
    pr_ids: np.ndarray,
    pr_boxes: np.ndarray,
    distractor_boxes: np.ndarray | None,
    iou_threshold: float = 0.5,
) -> Tuple[np.ndarray, np.ndarray]:
    """Apply MOTChallenge distractor removal (TrackEval MOTChallenge2DBox style).

    Unmatched predictions that overlap a distractor / zero-mark GT box with
    IoU >= 0.5 are removed so trackers are not penalized for tracking people
    inside ignored regions (e.g., reflections, people in vehicles, seated crowd).
    """
    if len(pr_ids) == 0 or distractor_boxes is None or len(distractor_boxes) == 0:
        return pr_ids, pr_boxes

    # First find predictions that match valid GT pedestrians
    matched_pr = set()
    if len(gt_boxes) > 0:
        iou_gt = compute_iou_matrix(gt_boxes, pr_boxes)
        valid = iou_gt >= iou_threshold
        if np.any(valid):
            cost = np.where(valid, -iou_gt, 1e6)
            r_ind, c_ind = linear_sum_assignment(cost)
            for r, c in zip(r_ind, c_ind):
                if valid[r, c]:
                    matched_pr.add(int(c))

    # Any unmatched prediction overlapping a distractor with IoU >= threshold is dropped
    iou_dist = compute_iou_matrix(pr_boxes, distractor_boxes)
    keep_mask = np.ones(len(pr_ids), dtype=bool)
    for idx in range(len(pr_ids)):
        if idx not in matched_pr and np.any(iou_dist[idx] >= iou_threshold):
            keep_mask[idx] = False

    return pr_ids[keep_mask], pr_boxes[keep_mask]


def evaluate_sequence(
    frame_ids: List[int],
    gt_by_frame: Dict[int, Tuple[np.ndarray, np.ndarray]],
    pred_by_frame: Dict[int, Tuple[np.ndarray, np.ndarray]],
    distractors_by_frame: Dict[int, np.ndarray] | None = None,
    iou_threshold: float = 0.5,
) -> MOTMetrics:
    """Compute exact HOTA, CLEAR MOT, and IDF1 metrics on a sequence."""
    # Remap IDs to contiguous 0..N-1 indices and precompute per-frame IoU matrices
    gt_id_map: Dict[int, int] = {}
    pr_id_map: Dict[int, int] = {}

    frame_gt_ids: List[np.ndarray] = []
    frame_pr_ids: List[np.ndarray] = []
    frame_ious: List[np.ndarray] = []

    for f in frame_ids:
        g_ids_raw, g_boxes = gt_by_frame.get(
            f, (np.empty(0, dtype=np.int64), np.empty((0, 4), dtype=np.float64))
        )
        p_ids_raw, p_boxes = pred_by_frame.get(
            f, (np.empty(0, dtype=np.int64), np.empty((0, 4), dtype=np.float64))
        )
        dist_boxes = distractors_by_frame.get(f) if distractors_by_frame else None

        p_ids_raw, p_boxes = _preprocess_frame_predictions(
            g_boxes, p_ids_raw, p_boxes, dist_boxes, iou_threshold=iou_threshold
        )

        g_mapped = np.array(
            [gt_id_map.setdefault(int(gid), len(gt_id_map)) for gid in g_ids_raw],
            dtype=np.int64,
        )
        p_mapped = np.array(
            [pr_id_map.setdefault(int(pid), len(pr_id_map)) for pid in p_ids_raw],
            dtype=np.int64,
        )

        frame_gt_ids.append(g_mapped)
        frame_pr_ids.append(p_mapped)
        frame_ious.append(compute_iou_matrix(g_boxes, p_boxes))

    num_gt_ids = len(gt_id_map)
    num_pr_ids = len(pr_id_map)

    gt_id_counts = np.zeros(num_gt_ids, dtype=np.int64)
    pr_id_counts = np.zeros(num_pr_ids, dtype=np.int64)
    for g_ids, p_ids in zip(frame_gt_ids, frame_pr_ids):
        if len(g_ids) > 0:
            gt_id_counts[g_ids] += 1
        if len(p_ids) > 0:
            pr_id_counts[p_ids] += 1

    total_gt = int(gt_id_counts.sum())
    total_pr = int(pr_id_counts.sum())

    # ------------------------------------------------------------------
    # 1. HOTA (Luiten et al., IJCV 2021) across 19 alpha thresholds
    # ------------------------------------------------------------------
    alphas = np.arange(0.05, 0.99, 0.05)
    hota_arr = np.zeros(len(alphas), dtype=np.float64)
    deta_arr = np.zeros(len(alphas), dtype=np.float64)
    assa_arr = np.zeros(len(alphas), dtype=np.float64)
    loca_arr = np.zeros(len(alphas), dtype=np.float64)
    tp_alpha_arr = np.zeros(len(alphas), dtype=np.float64)
    fp_alpha_arr = np.zeros(len(alphas), dtype=np.float64)
    fn_alpha_arr = np.zeros(len(alphas), dtype=np.float64)
    ass_num_arr = np.zeros(len(alphas), dtype=np.float64)
    loc_sum_arr = np.zeros(len(alphas), dtype=np.float64)

    for a_idx, alpha in enumerate(alphas):
        if num_gt_ids == 0 and num_pr_ids == 0:
            hota_arr[a_idx] = deta_arr[a_idx] = assa_arr[a_idx] = loca_arr[a_idx] = 1.0
            continue
        if num_gt_ids == 0:
            fp_alpha_arr[a_idx] = float(total_pr)
            continue
        if num_pr_ids == 0:
            fn_alpha_arr[a_idx] = float(total_gt)
            continue

        # Pass 1: potential matches matrix across all frames
        potential_matches = np.zeros((num_gt_ids, num_pr_ids), dtype=np.float64)
        for g_ids, p_ids, iou in zip(frame_gt_ids, frame_pr_ids, frame_ious):
            if iou.size == 0:
                continue
            valid = iou >= alpha - 1e-12
            if np.any(valid):
                gi, pi = np.where(valid)
                potential_matches[g_ids[gi], p_ids[pi]] += 1.0

        denom = gt_id_counts[:, None] + pr_id_counts[None, :] - potential_matches
        global_align = np.where(denom > 0, potential_matches / np.maximum(denom, 1e-12), 0.0)

        # Pass 2: per-frame optimal assignment maximizing global alignment + IoU tie-break
        actual_matches = np.zeros((num_gt_ids, num_pr_ids), dtype=np.float64)
        tp_a = 0
        fp_a = 0
        fn_a = 0
        loc_sum = 0.0

        for g_ids, p_ids, iou in zip(frame_gt_ids, frame_pr_ids, frame_ious):
            n_g, n_p = len(g_ids), len(p_ids)
            if n_g == 0:
                fp_a += n_p
                continue
            if n_p == 0:
                fn_a += n_g
                continue

            sub_align = global_align[np.ix_(g_ids, p_ids)]
            # TrackEval formula: score = similarity * global_alignment (strictly > 0 only when valid)
            valid = iou >= alpha - 1e-12
            score = np.where(valid, sub_align + 1e-5 * iou, -1e6)
            r_ind, c_ind = linear_sum_assignment(-score)

            matched_here = 0
            for r, c in zip(r_ind, c_ind):
                if valid[r, c]:
                    actual_matches[g_ids[r], p_ids[c]] += 1.0
                    loc_sum += float(iou[r, c])
                    matched_here += 1

            tp_a += matched_here
            fn_a += n_g - matched_here
            fp_a += n_p - matched_here

        tp_alpha_arr[a_idx] = float(tp_a)
        fp_alpha_arr[a_idx] = float(fp_a)
        fn_alpha_arr[a_idx] = float(fn_a)
        loc_sum_arr[a_idx] = float(loc_sum)

        det_denom = tp_a + fp_a + fn_a
        deta = tp_a / det_denom if det_denom > 0 else 0.0
        loca = loc_sum / tp_a if tp_a > 0 else 0.0

        if tp_a > 0:
            nz_g, nz_p = np.nonzero(actual_matches)
            tpa = actual_matches[nz_g, nz_p]
            ass_denom = gt_id_counts[nz_g] + pr_id_counts[nz_p] - tpa
            ass_num = float(np.sum(tpa * (tpa / ass_denom)))
            ass_num_arr[a_idx] = ass_num
            assa = ass_num / tp_a
        else:
            assa = 0.0

        deta_arr[a_idx] = deta
        assa_arr[a_idx] = assa
        loca_arr[a_idx] = loca
        hota_arr[a_idx] = np.sqrt(deta * assa)

    # ------------------------------------------------------------------
    # 2. CLEAR MOT (MOTA, IDSW, Frag, FP, FN, MT, ML) at iou_threshold
    # ------------------------------------------------------------------
    prev_gt_to_pr: Dict[int, int] = {}
    last_gt_to_pr: Dict[int, int] = {}
    gt_tracked_frames = np.zeros(num_gt_ids, dtype=np.int64)
    gt_ever_tracked = np.zeros(num_gt_ids, dtype=bool)
    gt_tracked_prev = np.zeros(num_gt_ids, dtype=bool)

    clear_tp = 0
    clear_fp = 0
    clear_fn = 0
    idsw = 0
    frag = 0

    for g_ids, p_ids, iou in zip(frame_gt_ids, frame_pr_ids, frame_ious):
        n_g, n_p = len(g_ids), len(p_ids)
        cur_gt_to_pr: Dict[int, int] = {}
        matched_g_idx = set()
        matched_p_idx = set()

        if n_g > 0 and n_p > 0:
            # Step 1: preserve previous frame matches if IoU >= threshold
            p_pos = {int(pid): j for j, pid in enumerate(p_ids)}
            for i, gid in enumerate(g_ids):
                gid_i = int(gid)
                if gid_i in prev_gt_to_pr:
                    prev_pid = prev_gt_to_pr[gid_i]
                    if prev_pid in p_pos:
                        j = p_pos[prev_pid]
                        if iou[i, j] >= iou_threshold - 1e-12:
                            cur_gt_to_pr[gid_i] = prev_pid
                            matched_g_idx.add(i)
                            matched_p_idx.add(j)

            # Step 2: Hungarian matching on remaining GT and Pred boxes
            rem_g = [i for i in range(n_g) if i not in matched_g_idx]
            rem_p = [j for j in range(n_p) if j not in matched_p_idx]
            if rem_g and rem_p:
                sub_iou = iou[np.ix_(rem_g, rem_p)]
                valid = sub_iou >= iou_threshold - 1e-12
                cost = np.where(valid, -sub_iou, 1e6)
                r_ind, c_ind = linear_sum_assignment(cost)
                for r, c in zip(r_ind, c_ind):
                    if valid[r, c]:
                        gi = rem_g[r]
                        pj = rem_p[c]
                        cur_gt_to_pr[int(g_ids[gi])] = int(p_ids[pj])
                        matched_g_idx.add(gi)
                        matched_p_idx.add(pj)

        matched_count = len(matched_g_idx)
        clear_tp += matched_count
        clear_fn += n_g - matched_count
        clear_fp += n_p - matched_count

        # Update IDSW, Frag, and per-GT coverage
        tracked_now = np.zeros(num_gt_ids, dtype=bool)
        for gid_i, pid_i in cur_gt_to_pr.items():
            tracked_now[gid_i] = True
            gt_tracked_frames[gid_i] += 1
            if gid_i in last_gt_to_pr and last_gt_to_pr[gid_i] != pid_i:
                idsw += 1
            if gt_ever_tracked[gid_i] and not gt_tracked_prev[gid_i]:
                frag += 1
            gt_ever_tracked[gid_i] = True
            last_gt_to_pr[gid_i] = pid_i

        # Only GT objects present in this frame advance the previous-tracked state
        for gid_i in g_ids:
            gid_int = int(gid_i)
            gt_tracked_prev[gid_int] = tracked_now[gid_int]

        prev_gt_to_pr = cur_gt_to_pr

    mota = 1.0 - (clear_fn + clear_fp + idsw) / total_gt if total_gt > 0 else 0.0

    mt = 0
    ml = 0
    for gid_i in range(num_gt_ids):
        if gt_id_counts[gid_i] == 0:
            continue
        ratio = gt_tracked_frames[gid_i] / gt_id_counts[gid_i]
        if ratio >= 0.8:
            mt += 1
        elif ratio <= 0.2:
            ml += 1

    # ------------------------------------------------------------------
    # 3. Identity metrics (IDF1, IDP, IDR) at iou_threshold (Ristani et al.)
    # ------------------------------------------------------------------
    if num_gt_ids > 0 and num_pr_ids > 0:
        # Count frame overlaps where IoU >= threshold (using 1-to-1 per-frame matching)
        id_overlap = np.zeros((num_gt_ids, num_pr_ids), dtype=np.int64)
        for g_ids, p_ids, iou in zip(frame_gt_ids, frame_pr_ids, frame_ious):
            if iou.size == 0:
                continue
            valid = iou >= iou_threshold - 1e-12
            if not np.any(valid):
                continue
            gi, pi = np.where(valid)
            id_overlap[g_ids[gi], p_ids[pi]] += 1

        # TrackEval identity matching: maximize sum of overlaps in 1-to-1 global assignment
        # Using full cost matrix (including unmatched dummy options implicitly via positive benefit)
        # Cost = -overlap (we only accept pairs with overlap > 0, which matches minimizing FP+FN)
        r_ind, c_ind = linear_sum_assignment(-id_overlap)
        idtp = int(sum(id_overlap[r, c] for r, c in zip(r_ind, c_ind) if id_overlap[r, c] > 0))
    else:
        idtp = 0

    idfn = total_gt - idtp
    idfp = total_pr - idtp
    idp = idtp / (idtp + idfp) if (idtp + idfp) > 0 else 0.0
    idr = idtp / (idtp + idfn) if (idtp + idfn) > 0 else 0.0
    idf1 = (2.0 * idtp) / (2.0 * idtp + idfp + idfn) if (2 * idtp + idfp + idfn) > 0 else 0.0

    return MOTMetrics(
        hota=float(np.mean(hota_arr)),
        deta=float(np.mean(deta_arr)),
        assa=float(np.mean(assa_arr)),
        loca=float(np.mean(loca_arr)),
        mota=float(mota),
        idf1=float(idf1),
        idp=float(idp),
        idr=float(idr),
        idsw=int(idsw),
        frag=int(frag),
        fp=int(clear_fp),
        fn=int(clear_fn),
        tp=int(clear_tp),
        num_gt=total_gt,
        num_pred=total_pr,
        num_gt_ids=num_gt_ids,
        num_pred_ids=num_pr_ids,
        mt=mt,
        ml=ml,
        _hota_tp=tp_alpha_arr,
        _hota_fp=fp_alpha_arr,
        _hota_fn=fn_alpha_arr,
        _hota_ass_num=ass_num_arr,
        _hota_loc_sum=loc_sum_arr,
        _idtp=idtp,
    )


def aggregate_metrics(seq_metrics: List[MOTMetrics]) -> MOTMetrics:
    """Exact TrackEval-style combined aggregation across multiple sequences."""
    if not seq_metrics:
        raise ValueError("Cannot aggregate empty metrics list")

    total_gt = sum(m.num_gt for m in seq_metrics)
    total_pr = sum(m.num_pred for m in seq_metrics)
    total_fp = sum(m.fp for m in seq_metrics)
    total_fn = sum(m.fn for m in seq_metrics)
    total_tp = sum(m.tp for m in seq_metrics)
    total_idsw = sum(m.idsw for m in seq_metrics)
    total_frag = sum(m.frag for m in seq_metrics)
    total_idtp = sum(m._idtp for m in seq_metrics)

    total_idfn = total_gt - total_idtp
    total_idfp = total_pr - total_idtp
    idp = total_idtp / (total_idtp + total_idfp) if (total_idtp + total_idfp) > 0 else 0.0
    idr = total_idtp / (total_idtp + total_idfn) if (total_idtp + total_idfn) > 0 else 0.0
    idf1 = (2.0 * total_idtp) / (2.0 * total_idtp + total_idfp + total_idfn) if (total_gt + total_pr) > 0 else 0.0
    mota = 1.0 - (total_fn + total_fp + total_idsw) / total_gt if total_gt > 0 else 0.0

    # Exact combined HOTA across sequences per alpha
    tp_sum = sum(m._hota_tp for m in seq_metrics if m._hota_tp is not None)
    fp_sum = sum(m._hota_fp for m in seq_metrics if m._hota_fp is not None)
    fn_sum = sum(m._hota_fn for m in seq_metrics if m._hota_fn is not None)
    ass_sum = sum(m._hota_ass_num for m in seq_metrics if m._hota_ass_num is not None)
    loc_sum = sum(m._hota_loc_sum for m in seq_metrics if m._hota_loc_sum is not None)

    det_denom = tp_sum + fp_sum + fn_sum
    deta_arr = np.where(det_denom > 0, tp_sum / np.maximum(det_denom, 1e-12), 0.0)
    assa_arr = np.where(tp_sum > 0, ass_sum / np.maximum(tp_sum, 1e-12), 0.0)
    loca_arr = np.where(tp_sum > 0, loc_sum / np.maximum(tp_sum, 1e-12), 0.0)
    hota_arr = np.sqrt(deta_arr * assa_arr)

    return MOTMetrics(
        hota=float(np.mean(hota_arr)),
        deta=float(np.mean(deta_arr)),
        assa=float(np.mean(assa_arr)),
        loca=float(np.mean(loca_arr)),
        mota=float(mota),
        idf1=float(idf1),
        idp=float(idp),
        idr=float(idr),
        idsw=total_idsw,
        frag=total_frag,
        fp=total_fp,
        fn=total_fn,
        tp=total_tp,
        num_gt=total_gt,
        num_pred=total_pr,
        num_gt_ids=sum(m.num_gt_ids for m in seq_metrics),
        num_pred_ids=sum(m.num_pred_ids for m in seq_metrics),
        mt=sum(m.mt for m in seq_metrics),
        ml=sum(m.ml for m in seq_metrics),
        _hota_tp=tp_sum,
        _hota_fp=fp_sum,
        _hota_fn=fn_sum,
        _hota_ass_num=ass_sum,
        _hota_loc_sum=loc_sum,
        _idtp=total_idtp,
    )
