"""Unit tests for MTMCT Cascade 2 (ICT) association, re-ranking, and constraints."""

import math
import numpy as np

from mot_bench.mtmct import (
    Tracklet,
    associate_tracklets,
    build_cannot_link_mask,
    cosine_distance_matrix,
    evaluate_cross_camera,
    k_reciprocal_rerank,
)


def test_cosine_and_rerank_properties():
    rng = np.random.default_rng(42)
    embs = rng.normal(size=(8, 32))
    dist = cosine_distance_matrix(embs)
    assert dist.shape == (8, 8)
    assert np.allclose(dist, dist.T, atol=1e-9)
    assert np.allclose(np.diag(dist), 0.0, atol=1e-9)
    assert float(dist.min()) >= 0.0 and float(dist.max()) <= 2.0

    reranked = k_reciprocal_rerank(dist, k1=4, k2=2, lambda_value=0.3)
    assert reranked.shape == (8, 8)
    assert np.allclose(reranked, reranked.T, atol=1e-9)
    assert np.allclose(np.diag(reranked), 0.0, atol=1e-9)
    assert float(reranked.min()) >= 0.0 and float(reranked.max()) <= 1.0 + 1e-9


def test_cannot_link_and_clustering_metrics():
    # Two people (p1, p2) seen in cam_A [0..4s] and cam_B [8..12s], plus p3 only in cam_A [1..5s]
    e1 = np.array([1.0, 0.0, 0.0, 0.0])
    e2 = np.array([0.0, 1.0, 0.0, 0.0])
    e3 = np.array([1.0, 0.05, 0.0, 0.0])  # Very close in appearance to p1, but overlaps in cam_A!

    tracklets = [
        Tracklet(0, "cam_A", 1, 1, 120, 0.0, 4.0, e1, "p1"),
        Tracklet(1, "cam_B", 10, 240, 360, 8.0, 12.0, e1, "p1"),
        Tracklet(2, "cam_A", 2, 1, 120, 0.0, 4.0, e2, "p2"),
        Tracklet(3, "cam_B", 20, 240, 360, 8.0, 12.0, e2, "p2"),
        Tracklet(4, "cam_A", 3, 30, 150, 1.0, 5.0, e3, "p3"),
    ]
    embs = np.stack([t.embedding for t in tracklets], axis=0)
    dist = cosine_distance_matrix(embs)
    cl = build_cannot_link_mask(tracklets, min_gap_s=1.0, max_gap_s=30.0, overlapping_fov=False)

    # Tracklets 0 and 4 overlap in cam_A => must be cannot-link despite nearly identical embeddings
    assert cl[0, 4] and cl[4, 0]
    # Tracklets 0 and 1 are in different cameras with a 4s gap => allowed
    assert not cl[0, 1]

    labels = associate_tracklets(dist, cl, threshold=0.35)
    assert labels[0] == labels[1]
    assert labels[2] == labels[3]
    assert labels[4] != labels[0]

    metrics = evaluate_cross_camera(labels, tracklets, dist, cannot_link=cl)
    assert metrics["cl_violations"] == 0
    assert math.isclose(metrics["cross_f1"], 100.0, abs_tol=1e-6)
    assert math.isclose(metrics["rank1"], 100.0, abs_tol=1e-6)


if __name__ == "__main__":
    test_cosine_and_rerank_properties()
    test_cannot_link_and_clustering_metrics()
    print("All MTMCT tests passed!")
