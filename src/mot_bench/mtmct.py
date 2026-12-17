"""Cascade 2 (Inter-Camera Tracking, ICT) prototype for Multi-Target Multi-Camera Tracking.

Implements:
- Tracklet representation across cameras with aggregated OSNet ReID embeddings
- Cosine distance & k-reciprocal re-ranking (Zhong et al., CVPR 2017)
- Spatio-temporal cannot-link constraints (same-camera temporal overlap + cross-camera transition window)
- Constrained average-linkage agglomerative clustering for global ID assignment
- Cross-camera evaluation metrics (Pairwise Precision, Recall, F1, Rank-1, cannot-link violations)
- Sanity-check pilot on a virtual two-camera split of MOT17 half-val (cam_A / blind gap / cam_B)
"""

from __future__ import annotations

import json
import warnings
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Sequence, Tuple

import boxmot
import cv2
import matplotlib
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from mot_bench.datasets import PILOT_SEQUENCES, SequenceInfo, download_mot17_sequences
from mot_bench.detector import resolve_device
from mot_bench.metrics import load_mot_gt

matplotlib.use("Agg")
warnings.filterwarnings("ignore", category=RuntimeWarning)


@dataclass
class Tracklet:
    tracklet_id: int
    camera_id: str
    local_id: int
    start_frame: int
    end_frame: int
    start_time_s: float
    end_time_s: float
    embedding: np.ndarray
    gt_global_id: str
    single_frame_embedding: np.ndarray | None = None


def l2_normalize(vecs: np.ndarray, eps: float = 1e-12) -> np.ndarray:
    arr = np.asarray(vecs, dtype=np.float64)
    if arr.ndim == 1:
        norm = max(eps, float(np.linalg.norm(arr)))
        return arr / norm
    norms = np.maximum(eps, np.linalg.norm(arr, axis=1, keepdims=True))
    return arr / norms


def cosine_distance_matrix(embs: np.ndarray) -> np.ndarray:
    """Compute pairwise cosine distance matrix clipped to [0.0, 2.0]."""
    normed = l2_normalize(embs)
    sim = normed @ normed.T
    dist = np.clip(1.0 - sim, 0.0, 2.0)
    np.fill_diagonal(dist, 0.0)
    return dist


def k_reciprocal_rerank(
    dist_mat: np.ndarray,
    k1: int = 8,
    k2: int = 3,
    lambda_value: float = 0.3,
) -> np.ndarray:
    """k-Reciprocal re-ranking for ReID distance matrices (Zhong et al., CVPR 2017).

    Returns a symmetric distance matrix in [0.0, 1.0].
    """
    n = dist_mat.shape[0]
    if n <= 2:
        return np.clip(dist_mat / 2.0, 0.0, 1.0)

    k1_eff = max(1, min(k1, n - 1))
    k2_eff = max(1, min(k2, k1_eff))

    # Normalize base distance to [0, 1] and compute initial ranking
    d_norm = np.clip(dist_mat / max(float(np.max(dist_mat)), 1e-12), 0.0, 1.0)
    original_dist = np.power(d_norm, 2)
    initial_rank = np.argsort(original_dist, axis=1)

    V = np.zeros((n, n), dtype=np.float64)

    for i in range(n):
        forward_k_neigh = initial_rank[i, : k1_eff + 1]
        backward_k_neigh = initial_rank[forward_k_neigh, : k1_eff + 1]
        fi = np.where(backward_k_neigh == i)[0]
        k_recip = forward_k_neigh[fi]
        k_recip_exp = k_recip.copy()

        for cand in k_recip:
            cand_fwd = initial_rank[cand, : int(np.around(k1_eff / 2)) + 1]
            cand_bwd = initial_rank[cand_fwd, : int(np.around(k1_eff / 2)) + 1]
            fi_cand = np.where(cand_bwd == cand)[0]
            cand_recip = cand_fwd[fi_cand]
            if len(np.intersect1d(cand_recip, k_recip)) > (2.0 / 3.0) * len(cand_recip):
                k_recip_exp = np.append(k_recip_exp, cand_recip)

        k_recip_exp = np.unique(k_recip_exp)
        weight = np.exp(-original_dist[i, k_recip_exp])
        denom = float(np.sum(weight))
        V[i, k_recip_exp] = weight / max(denom, 1e-12)

    if k2_eff > 1:
        V_qe = np.zeros_like(V)
        for i in range(n):
            V_qe[i] = np.mean(V[initial_rank[i, :k2_eff]], axis=0)
        V = V_qe

    # Jaccard distance from expanded reciprocal neighborhood weights
    inv_index = [np.where(V[:, j] != 0)[0] for j in range(n)]
    jaccard_dist = np.zeros((n, n), dtype=np.float64)
    for i in range(n):
        temp_min = np.zeros(n, dtype=np.float64)
        ind_nz = np.where(V[i] != 0)[0]
        for j in ind_nz:
            cols = inv_index[j]
            temp_min[cols] += np.minimum(V[i, j], V[cols, j])
        jaccard_dist[i] = 1.0 - temp_min / np.maximum(2.0 - temp_min, 1e-12)

    final_dist = jaccard_dist * (1.0 - lambda_value) + d_norm * lambda_value
    final_dist = 0.5 * (final_dist + final_dist.T)
    np.fill_diagonal(final_dist, 0.0)
    return np.clip(final_dist, 0.0, 1.0)


def build_cannot_link_mask(
    tracklets: Sequence[Tracklet],
    min_gap_s: float = 0.0,
    max_gap_s: float = 120.0,
    overlapping_fov: bool = False,
) -> np.ndarray:
    """Build boolean matrix M[i, j] = True when tracklets i and j cannot belong to one person."""
    n = len(tracklets)
    cannot_link = np.zeros((n, n), dtype=bool)
    for i in range(n):
        ti = tracklets[i]
        for j in range(i + 1, n):
            tj = tracklets[j]
            if ti.camera_id == tj.camera_id:
                # Same camera: tracklets overlapping in time cannot be the same person
                if ti.start_time_s <= tj.end_time_s and tj.start_time_s <= ti.end_time_s:
                    cannot_link[i, j] = cannot_link[j, i] = True
            elif not overlapping_fov:
                # Non-overlapping cameras: cannot be seen simultaneously, must obey transition window
                if ti.end_time_s < tj.start_time_s:
                    gap = tj.start_time_s - ti.end_time_s
                elif tj.end_time_s < ti.start_time_s:
                    gap = ti.start_time_s - tj.end_time_s
                else:
                    gap = -1.0  # Simultaneous presence in disjoint FoVs
                if gap < min_gap_s or gap > max_gap_s:
                    cannot_link[i, j] = cannot_link[j, i] = True
    return cannot_link


def associate_tracklets(
    dist_mat: np.ndarray,
    cannot_link: np.ndarray,
    threshold: float = 0.45,
) -> np.ndarray:
    """Fast O(N^2) average-linkage agglomerative clustering respecting cannot-link constraints."""
    n = dist_mat.shape[0]
    if n == 0:
        return np.empty(0, dtype=np.int64)

    inf = 1e9
    cur_dist = dist_mat.astype(np.float64, copy=True)
    cl = cannot_link.copy()
    np.fill_diagonal(cl, True)
    cur_dist[cl] = inf

    sizes = np.ones(n, dtype=np.float64)
    active = np.ones(n, dtype=bool)
    members: List[List[int]] = [[i] for i in range(n)]

    while True:
        flat_idx = int(np.argmin(cur_dist))
        ci, cj = divmod(flat_idx, n)
        best_dist = float(cur_dist[ci, cj])
        if best_dist > threshold or best_dist >= inf * 0.5:
            break

        if ci > cj:
            ci, cj = cj, ci

        # Merge cj into ci using Lance-Williams weighted average-linkage update
        ni, nj = sizes[ci], sizes[cj]
        new_size = ni + nj
        new_cl = cl[ci] | cl[cj]
        new_row = (ni * cur_dist[ci] + nj * cur_dist[cj]) / new_size
        # Recover exact average where neither cluster was previously blocked;
        # pairs where either side was blocked stay blocked via new_cl.
        new_row[new_cl] = inf

        cur_dist[ci, :] = new_row
        cur_dist[:, ci] = new_row
        cl[ci, :] = new_cl
        cl[:, ci] = new_cl

        # Deactivate cj
        active[cj] = False
        cur_dist[cj, :] = inf
        cur_dist[:, cj] = inf
        cl[cj, :] = True
        cl[:, cj] = True

        sizes[ci] = new_size
        members[ci].extend(members[cj])
        members[cj] = []

    labels = np.zeros(n, dtype=np.int64)
    gid = 1
    for c_idx in range(n):
        if active[c_idx]:
            for m in members[c_idx]:
                labels[m] = gid
            gid += 1
    return labels


def evaluate_cross_camera(
    pred_labels: np.ndarray,
    tracklets: Sequence[Tracklet],
    dist_mat: np.ndarray,
    cannot_link: np.ndarray | None = None,
) -> Dict[str, float | int]:
    """Compute cross-camera Pairwise Precision, Recall, F1, Rank-1, and CL violations."""
    n = len(tracklets)
    tp = fp = fn = 0
    all_tp = all_fp = all_fn = 0

    for i in range(n):
        for j in range(i + 1, n):
            same_pred = pred_labels[i] == pred_labels[j]
            same_gt = tracklets[i].gt_global_id == tracklets[j].gt_global_id
            if same_pred and same_gt:
                all_tp += 1
            elif same_pred and not same_gt:
                all_fp += 1
            elif not same_pred and same_gt:
                all_fn += 1

            if tracklets[i].camera_id != tracklets[j].camera_id:
                if same_pred and same_gt:
                    tp += 1
                elif same_pred and not same_gt:
                    fp += 1
                elif not same_pred and same_gt:
                    fn += 1

    prec = tp / (tp + fp) if (tp + fp) > 0 else 0.0
    rec = tp / (tp + fn) if (tp + fn) > 0 else 0.0
    f1 = (2.0 * prec * rec) / (prec + rec) if (prec + rec) > 0 else 0.0

    all_prec = all_tp / (all_tp + all_fp) if (all_tp + all_fp) > 0 else 0.0
    all_rec = all_tp / (all_tp + all_fn) if (all_tp + all_fn) > 0 else 0.0
    all_f1 = (2.0 * all_prec * all_rec) / (all_prec + all_rec) if (all_prec + all_rec) > 0 else 0.0

    # Cross-camera Rank-1 retrieval accuracy
    gt_counts_by_cam = {}
    for t in tracklets:
        gt_counts_by_cam.setdefault(t.gt_global_id, set()).add(t.camera_id)

    rank1_hits = 0
    rank1_total = 0
    for i in range(n):
        ti = tracklets[i]
        # Evaluate queries that actually appear in at least one other camera
        other_cams = gt_counts_by_cam[ti.gt_global_id] - {ti.camera_id}
        if not other_cams:
            continue
        candidates = [j for j in range(n) if tracklets[j].camera_id != ti.camera_id]
        if not candidates:
            continue
        best_j = min(candidates, key=lambda j: dist_mat[i, j])
        rank1_total += 1
        if tracklets[best_j].gt_global_id == ti.gt_global_id:
            rank1_hits += 1

    rank1 = rank1_hits / rank1_total if rank1_total > 0 else 0.0

    cl_violations = 0
    if cannot_link is not None:
        for i in range(n):
            for j in range(i + 1, n):
                if cannot_link[i, j] and pred_labels[i] == pred_labels[j]:
                    cl_violations += 1

    return {
        "cross_precision": round(prec * 100.0, 2),
        "cross_recall": round(rec * 100.0, 2),
        "cross_f1": round(f1 * 100.0, 2),
        "overall_f1": round(all_f1 * 100.0, 2),
        "rank1": round(rank1 * 100.0, 2),
        "rank1_queries": int(rank1_total),
        "tp_pairs": int(tp),
        "fp_pairs": int(fp),
        "fn_pairs": int(fn),
        "cl_violations": int(cl_violations),
        "num_clusters": int(len(set(pred_labels.tolist()))),
    }


def extract_virtual_multicam_tracklets(
    seq_infos: Sequence[SequenceInfo],
    device: str = "cpu",
    max_samples: int = 15,
    min_track_len: int = 5,
    cam_a_frac: float = 0.40,
    gap_frac: float = 0.10,
) -> List[Tracklet]:
    """Extract tracklets from a virtual two-camera split (cam_A / blind gap / cam_B) on MOT17.

    Used strictly as a reproducible sanity-check benchmark for the ICT pipeline
    in a controlled single-domain lighting/viewpoint setting.
    """
    helper_tracker = boxmot.BotSort(
        config=boxmot.BotSortConfig(use_embeddings=True),
        reid=boxmot.ReIDConfig(model="osnet-x0-25-msmt17", device=device, precision="fp32"),
    )
    reid_backend = helper_tracker._get_live_reid_encoder()._runtime

    tracklets: List[Tracklet] = []
    next_tid = 0

    for seq in seq_infos:
        fids = seq.frame_ids
        n_frames = len(fids)
        n_a = int(n_frames * cam_a_frac)
        n_gap = int(n_frames * gap_frac)
        fids_a = fids[:n_a]
        fids_b = fids[n_a + n_gap :]

        gt_by_frame, _ = load_mot_gt(seq.gt_path, frame_ids=fids)

        for seg_label, seg_fids in [("A", fids_a), ("B", fids_b)]:
            cam_id = f"{seq.name}_{seg_label}"
            # Collect frame -> box trajectory per local GT pedestrian ID
            trajs: Dict[int, List[Tuple[int, np.ndarray]]] = {}
            for fid in seg_fids:
                if fid not in gt_by_frame:
                    continue
                g_ids, g_boxes = gt_by_frame[fid]
                for gid, box in zip(g_ids, g_boxes):
                    # Clamp to frame bounds
                    x1 = float(np.clip(box[0], 0, seq.width - 2))
                    y1 = float(np.clip(box[1], 0, seq.height - 2))
                    x2 = float(np.clip(box[2], x1 + 2, seq.width - 1))
                    y2 = float(np.clip(box[3], y1 + 2, seq.height - 1))
                    trajs.setdefault(int(gid), []).append((fid, np.array([x1, y1, x2, y2], dtype=np.float32)))

            # Keep tracks with sufficient observations and sample uniformly
            valid_gids = [gid for gid, pts in trajs.items() if len(pts) >= min_track_len]
            frame_requests: Dict[int, List[Tuple[int, np.ndarray, bool]]] = {}
            mid_choice: Dict[int, int] = {}

            for gid in valid_gids:
                pts = trajs[gid]
                if len(pts) > max_samples:
                    sel_idx = np.linspace(0, len(pts) - 1, max_samples, dtype=int)
                    sampled = [pts[k] for k in sel_idx]
                else:
                    sampled = pts
                mid_fid = sampled[len(sampled) // 2][0]
                mid_choice[gid] = mid_fid
                for fid, box in sampled:
                    frame_requests.setdefault(fid, []).append((gid, box, fid == mid_fid))

            emb_accum: Dict[int, List[np.ndarray]] = {gid: [] for gid in valid_gids}
            single_emb: Dict[int, np.ndarray] = {}

            for fid in sorted(frame_requests.keys()):
                img = cv2.imread(str(seq.frame_path(fid)))
                if img is None:
                    continue
                reqs = frame_requests[fid]
                boxes = np.stack([r[1] for r in reqs], axis=0).astype(np.float32)
                feats = reid_backend.get_features(boxes, img)
                for (gid, _, is_mid), feat in zip(reqs, feats):
                    emb_accum[gid].append(feat.astype(np.float64))
                    if is_mid or gid not in single_emb:
                        single_emb[gid] = l2_normalize(feat)

            for gid in valid_gids:
                if not emb_accum[gid]:
                    continue
                pts = trajs[gid]
                mean_vec = l2_normalize(np.mean(np.stack(emb_accum[gid], axis=0), axis=0))
                s_fid, e_fid = pts[0][0], pts[-1][0]
                tracklets.append(
                    Tracklet(
                        tracklet_id=next_tid,
                        camera_id=cam_id,
                        local_id=gid,
                        start_frame=s_fid,
                        end_frame=e_fid,
                        start_time_s=(s_fid - 1) / float(seq.fps),
                        end_time_s=(e_fid - 1) / float(seq.fps),
                        embedding=mean_vec,
                        gt_global_id=f"{seq.name}_{gid}",
                        single_frame_embedding=single_emb[gid],
                    )
                )
                next_tid += 1

    return tracklets


def _plot_ict_ablation(
    df_ablation: pd.DataFrame,
    dist_reranked: np.ndarray,
    tracklets: Sequence[Tracklet],
    out_path: Path,
) -> None:
    fig, axes = plt.subplots(1, 2, figsize=(13.5, 5.2), gridspec_kw={"width_ratios": [1.25, 1.0]})

    # Panel 1: Rank-1 and Cross-Camera Pairwise F1 across configurations
    x = np.arange(len(df_ablation))
    width = 0.34
    b1 = axes[0].bar(x - width / 2, df_ablation["rank1"], width, label="Rank-1 (кросс-камера)", color="#1e64b5")
    b2 = axes[0].bar(x + width / 2, df_ablation["cross_f1"], width, label="Pairwise F1 (при оптим. пороге τ*)", color="#0f766e")

    for bars in (b1, b2):
        for b in bars:
            h = b.get_height()
            axes[0].text(b.get_x() + b.get_width() / 2, h + 1.1, f"{h:.1f}%", ha="center", va="bottom", fontsize=8.8, fontweight="bold")

    axes[0].set_ylim(0, 112)
    axes[0].set_xticks(x)
    axes[0].set_xticklabels(df_ablation["method"], rotation=14, ha="right", fontsize=9.2)
    axes[0].set_ylabel("Качество, %")
    axes[0].set_title("Абляция межкамерного сопоставления (ICT, OSNet x0.25)", fontsize=11.5, fontweight="bold")
    axes[0].grid(axis="y", alpha=0.3, linestyle="--")
    axes[0].spines["top"].set_visible(False)
    axes[0].spines["right"].set_visible(False)
    axes[0].legend(frameon=True, facecolor="white", framealpha=0.95, fontsize=9, loc="upper left")

    # Panel 2: Distance heatmap for cross-camera matched pairs on MOT17-09 (sorted by ID)
    cam_a_idx = sorted(
        [
            i for i, t in enumerate(tracklets)
            if t.camera_id == "MOT17-09-FRCNN_A"
            and any(u.camera_id == "MOT17-09-FRCNN_B" and u.gt_global_id == t.gt_global_id for u in tracklets)
        ],
        key=lambda idx: tracklets[idx].local_id,
    )[:12]
    cam_b_idx = []
    for i in cam_a_idx:
        gid = tracklets[i].gt_global_id
        for j, u in enumerate(tracklets):
            if u.camera_id == "MOT17-09-FRCNN_B" and u.gt_global_id == gid:
                cam_b_idx.append(j)
                break

    if cam_a_idx and len(cam_a_idx) == len(cam_b_idx):
        sub_mat = dist_reranked[np.ix_(cam_a_idx, cam_b_idx)]
        im = axes[1].imshow(sub_mat, cmap="YlGnBu_r", vmin=0.0, vmax=1.0)
        ids_lbl = [f"ID {tracklets[i].local_id}" for i in cam_a_idx]
        axes[1].set_xticks(range(len(ids_lbl)))
        axes[1].set_yticks(range(len(ids_lbl)))
        axes[1].set_xticklabels(ids_lbl, rotation=45, ha="right", fontsize=8.2)
        axes[1].set_yticklabels(ids_lbl, fontsize=8.2)
        axes[1].set_xlabel("Камера B (поздний сегмент)")
        axes[1].set_ylabel("Камера A (ранний сегмент)")
        axes[1].set_title("Матрица расстояний (k-Reciprocal, MOT17-09)", fontsize=11.5, fontweight="bold")
        fig.colorbar(im, ax=axes[1], fraction=0.046, pad=0.04, label="Норм. расстояние")
    else:
        axes[1].axis("off")

    fig.suptitle(
        "Пилот Каскада 2 (ICT): виртуальный двухкамерный сплит MOT17 half-val (sanity-check пайплайна)",
        fontsize=12.8,
        fontweight="bold",
        y=1.01,
    )
    fig.tight_layout()
    fig.savefig(out_path, dpi=180, bbox_inches="tight")
    plt.close(fig)


def run_ict_pilot(
    data_root: Path = Path("data"),
    results_dir: Path = Path("results/mtmct_pilot"),
    device: str = "cpu",
) -> pd.DataFrame:
    """Run the Cascade 2 (ICT) sanity-check ablation on MOT17 virtual two-camera split."""
    results_dir.mkdir(parents=True, exist_ok=True)
    actual_device = resolve_device(device)
    seq_infos = download_mot17_sequences(data_root, sequences=PILOT_SEQUENCES, split="half-val")

    tracklets = extract_virtual_multicam_tracklets(seq_infos, device=actual_device)
    embs_mean = np.stack([t.embedding for t in tracklets], axis=0)
    embs_single = np.stack(
        [t.single_frame_embedding if t.single_frame_embedding is not None else t.embedding for t in tracklets],
        axis=0,
    )

    dist_single = cosine_distance_matrix(embs_single)
    dist_mean = cosine_distance_matrix(embs_mean)
    # Only allow matching within the same physical scene (cannot-link across unrelated MOT17 sequences)
    cl_scene = np.zeros((len(tracklets), len(tracklets)), dtype=bool)
    for i in range(len(tracklets)):
        seq_i = tracklets[i].camera_id.rsplit("_", 1)[0]
        for j in range(i + 1, len(tracklets)):
            seq_j = tracklets[j].camera_id.rsplit("_", 1)[0]
            if seq_i != seq_j:
                cl_scene[i, j] = cl_scene[j, i] = True

    cl_st = cl_scene | build_cannot_link_mask(tracklets, min_gap_s=0.0, max_gap_s=120.0, overlapping_fov=False)
    dist_rerank = k_reciprocal_rerank(dist_mean, k1=8, k2=3, lambda_value=0.3)

    # Set large distance on blocked pairs for fair Rank-1 retrieval inside the same camera-pair topology
    dist_single_masked = np.where(cl_scene, 1e6, dist_single)
    dist_mean_masked = np.where(cl_scene, 1e6, dist_mean)
    dist_st_masked = np.where(cl_st, 1e6, dist_mean)
    dist_rerank_masked = np.where(cl_st, 1e6, dist_rerank)

    configs = [
        ("Cosine (1 кадр)", dist_single_masked, cl_scene, np.linspace(0.15, 0.70, 12)),
        ("Cosine (треклет, 15 к.)", dist_mean_masked, cl_scene, np.linspace(0.15, 0.70, 12)),
        ("Cosine + ST-ограничения", dist_st_masked, cl_st, np.linspace(0.15, 0.70, 12)),
        ("Cosine + ST + Re-ranking", dist_rerank_masked, cl_st, np.linspace(0.20, 0.80, 13)),
    ]

    rows = []
    for name, dmat, cl_mask, thresh_grid in configs:
        best_metrics = None
        best_tau = float(thresh_grid[0])
        for tau in thresh_grid:
            labels = associate_tracklets(dmat, cl_mask, threshold=float(tau))
            m = evaluate_cross_camera(labels, tracklets, dmat, cannot_link=cl_mask)
            if best_metrics is None or m["cross_f1"] > best_metrics["cross_f1"]:
                best_metrics = m
                best_tau = float(tau)
        assert best_metrics is not None
        rows.append(
            {
                "method": name,
                "best_tau": round(best_tau, 3),
                **best_metrics,
            }
        )

    df = pd.DataFrame(rows)
    df.to_csv(results_dir / "ict_ablation.csv", index=False)

    unique_gt = len({t.gt_global_id for t in tracklets})
    cross_gt_pairs = 0
    for i in range(len(tracklets)):
        for j in range(i + 1, len(tracklets)):
            if tracklets[i].camera_id != tracklets[j].camera_id and tracklets[i].gt_global_id == tracklets[j].gt_global_id:
                cross_gt_pairs += 1

    stats = {
        "num_tracklets": len(tracklets),
        "unique_pedestrians": unique_gt,
        "cross_camera_gt_pairs": cross_gt_pairs,
        "sequences": list(PILOT_SEQUENCES),
        "reid_model": "osnet-x0-25-msmt17",
        "device": actual_device,
    }
    (results_dir / "pilot_stats.json").write_text(json.dumps(stats, indent=2), encoding="utf-8")

    _plot_ict_ablation(df, dist_rerank, tracklets, results_dir / "ict_ablation.png")

    print("\n=== ICT Cascade 2 Pilot (Virtual Two-Camera Split on MOT17 half-val) ===")
    print(f"Tracklets: {len(tracklets)} | Unique IDs: {unique_gt} | Cross-camera GT pairs: {cross_gt_pairs}")
    print(df[["method", "best_tau", "rank1", "cross_precision", "cross_recall", "cross_f1", "cl_violations"]].to_markdown(index=False))
    return df


if __name__ == "__main__":
    run_ict_pilot()
