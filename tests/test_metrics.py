"""Unit tests for MOT evaluation metrics."""

import math
import numpy as np

from mot_bench.metrics import aggregate_metrics, evaluate_sequence


def test_perfect_tracking():
    frames = [1, 2, 3, 4]
    gt = {
        f: (
            np.array([1, 2]),
            np.array([[10.0 * f, 10.0, 10.0 * f + 50.0, 110.0], [200.0, 20.0, 250.0, 120.0]]),
        )
        for f in frames
    }
    res = evaluate_sequence(frames, gt, gt)
    assert math.isclose(res.hota, 1.0, abs_tol=1e-6)
    assert math.isclose(res.deta, 1.0, abs_tol=1e-6)
    assert math.isclose(res.assa, 1.0, abs_tol=1e-6)
    assert math.isclose(res.mota, 1.0, abs_tol=1e-6)
    assert math.isclose(res.idf1, 1.0, abs_tol=1e-6)
    assert res.idsw == 0
    assert res.frag == 0
    assert res.mt == 2 and res.ml == 0


def test_single_id_switch_midway():
    # Single GT object tracked for 4 frames; tracker switches ID after frame 2
    frames = [1, 2, 3, 4]
    box = np.array([[0.0, 0.0, 50.0, 100.0]])
    gt = {f: (np.array([1]), box) for f in frames}
    pr = {
        1: (np.array([10]), box),
        2: (np.array([10]), box),
        3: (np.array([20]), box),
        4: (np.array([20]), box),
    }
    res = evaluate_sequence(frames, gt, pr)
    assert math.isclose(res.deta, 1.0, abs_tol=1e-6)
    # TPA=2, FNA=2, FPA=0 => A(c) = 2/4 = 0.5 for every TP => AssA = 0.5
    assert math.isclose(res.assa, 0.5, abs_tol=1e-6)
    assert math.isclose(res.hota, math.sqrt(0.5), abs_tol=1e-6)
    assert res.idsw == 1
    assert math.isclose(res.mota, 1.0 - 1 / 4, abs_tol=1e-6)
    assert math.isclose(res.idf1, 0.5, abs_tol=1e-6)


def test_distractor_filtering_and_aggregation():
    frames = [1, 2]
    gt = {f: (np.array([1]), np.array([[0.0, 0.0, 50.0, 100.0]])) for f in frames}
    distractors = {f: np.array([[200.0, 200.0, 250.0, 300.0]]) for f in frames}
    # Prediction includes both the real pedestrian and a box on top of a distractor
    pr = {
        f: (
            np.array([1, 99]),
            np.array([[0.0, 0.0, 50.0, 100.0], [200.0, 200.0, 250.0, 300.0]]),
        )
        for f in frames
    }
    res = evaluate_sequence(frames, gt, pr, distractors_by_frame=distractors)
    assert res.fp == 0
    assert math.isclose(res.hota, 1.0, abs_tol=1e-6)

    agg = aggregate_metrics([res, res])
    assert math.isclose(agg.hota, 1.0, abs_tol=1e-6)
    assert agg.num_gt == 4


if __name__ == "__main__":
    test_perfect_tracking()
    test_single_id_switch_midway()
    test_distractor_filtering_and_aggregation()
    print("All metrics tests passed!")
