"""Unit tests for tracker wrappers (motion-only trackers offline)."""

import numpy as np

from mot_bench.trackers import build_tracker


def test_motion_trackers_smoke():
    img = np.zeros((480, 640, 3), dtype=np.uint8)
    for key in ("sort", "bytetrack", "ocsort", "botsort_noreid"):
        trk = build_tracker(key, device="cpu")
        # 5 frames with 2 moving people + 1 empty frame
        for step in range(5):
            dx = step * 8.0
            dets = np.array(
                [
                    [50.0 + dx, 60.0, 110.0 + dx, 200.0, 0.90, 0.0],
                    [300.0 - dx, 80.0, 360.0 - dx, 220.0, 0.85, 0.0],
                ],
                dtype=np.float32,
            )
            out = trk.update(dets, img)
            assert out.ndim == 2 and out.shape[1] >= 5, f"{key} bad shape {out.shape}"
        # Empty frame handling
        empty = trk.update(np.empty((0, 6), dtype=np.float32), img)
        assert empty.ndim == 2 or len(empty) == 0


if __name__ == "__main__":
    test_motion_trackers_smoke()
    print("All motion tracker smoke tests passed!")
