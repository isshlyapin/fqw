"""Dataset downloader and sequence loader for MOT17 (fast contiguous HTTP Range download)."""

from __future__ import annotations

import configparser
import struct
import zipfile
import zlib
from dataclasses import dataclass
from pathlib import Path
from typing import List, Tuple

import requests
from remotezip import RemoteZip
from tqdm import tqdm

MOT17_URL = "https://motchallenge.net/data/MOT17.zip"

# Three contrasting 30-FPS surveillance sequences from MOT17 train
PILOT_SEQUENCES = [
    "MOT17-04-FRCNN",  # Static elevated CCTV, dense plaza crowd, night
    "MOT17-09-FRCNN",  # Static low-angle street camera, strong close-range occlusions
    "MOT17-11-FRCNN",  # Moving camera inside crowded shopping mall
]

SEQUENCE_METADATA = {
    "MOT17-04-FRCNN": {
        "short": "MOT17-04",
        "camera": "static_elevated_cctv",
        "label_ru": "Статичная CCTV (сверху, плотная толпа)",
    },
    "MOT17-09-FRCNN": {
        "short": "MOT17-09",
        "camera": "static_street",
        "label_ru": "Статичная уличная (сильные перекрытия)",
    },
    "MOT17-11-FRCNN": {
        "short": "MOT17-11",
        "camera": "moving_indoor",
        "label_ru": "Подвижная камера (ТЦ, перекрытия)",
    },
}


@dataclass
class SequenceInfo:
    name: str
    seq_dir: Path
    fps: int
    seq_length: int
    width: int
    height: int
    split: str
    frame_ids: List[int]

    def frame_path(self, frame_id: int) -> Path:
        return self.seq_dir / "img1" / f"{frame_id:06d}.jpg"

    @property
    def gt_path(self) -> Path:
        return self.seq_dir / "gt" / "gt.txt"


def parse_seqinfo(seq_dir: Path) -> Tuple[int, int, int, int]:
    """Return (fps, seq_length, width, height) from MOTChallenge seqinfo.ini."""
    cfg = configparser.ConfigParser()
    cfg.read(seq_dir / "seqinfo.ini")
    sec = cfg["Sequence"]
    return (
        int(sec["frameRate"]),
        int(sec["seqLength"]),
        int(sec["imWidth"]),
        int(sec["imHeight"]),
    )


def get_split_frame_ids(seq_length: int, split: str = "half-val") -> List[int]:
    """Return 1-based frame IDs for 'half-val', 'half-train', or 'full'."""
    mid = seq_length // 2
    if split == "half-val":
        return list(range(mid + 1, seq_length + 1))
    if split == "half-train":
        return list(range(1, mid + 1))
    if split == "full":
        return list(range(1, seq_length + 1))
    raise ValueError(f"Unknown split: {split}")


def _download_contiguous_zip_entries(
    url: str,
    entries: List[Tuple[zipfile.ZipInfo, Path]],
    desc: str,
    max_gap_bytes: int = 2 * 1024 * 1024,
) -> None:
    """Download multiple ZipInfo entries in batched contiguous HTTP Range requests."""
    if not entries:
        return

    # Sort by byte offset inside the remote zip archive
    entries_sorted = sorted(entries, key=lambda x: x[0].header_offset)

    # Group into contiguous spans so we issue ~1 HTTP request per sequence
    groups: List[List[Tuple[zipfile.ZipInfo, Path]]] = [[entries_sorted[0]]]
    for info, dst in entries_sorted[1:]:
        prev_info = groups[-1][-1][0]
        prev_end = prev_info.header_offset + 30 + len(prev_info.filename.encode("utf-8")) + 1024 + prev_info.compress_size
        if info.header_offset - prev_end <= max_gap_bytes:
            groups[-1].append((info, dst))
        else:
            groups.append([(info, dst)])

    for grp in groups:
        start = grp[0][0].header_offset
        last_info = grp[-1][0]
        # Generous padding for local header + extra field of the last entry
        end = last_info.header_offset + 30 + len(last_info.filename.encode("utf-8")) + 4096 + last_info.compress_size
        total_bytes = end - start + 1

        buf = b""
        for attempt in range(4):
            try:
                with requests.Session() as session:
                    resp = session.get(
                        url,
                        headers={"Range": f"bytes={start}-{end}", "Connection": "close"},
                        stream=True,
                        timeout=60,
                    )
                    resp.raise_for_status()
                    chunks = []
                    with tqdm(total=total_bytes, unit="B", unit_scale=True, desc=desc) as pbar:
                        for chunk in resp.iter_content(chunk_size=256 * 1024):
                            if chunk:
                                chunks.append(chunk)
                                pbar.update(len(chunk))
                    buf = b"".join(chunks)
                break
            except requests.RequestException:
                if attempt == 3:
                    raise
                import time
                time.sleep(1.5 * (attempt + 1))

        for info, dst in grp:
            rel_off = info.header_offset - start
            sig, _, _, _, _, _, _, _, _, fname_len, extra_len = struct.unpack_from(
                "<4s5H3I2H", buf, rel_off
            )
            if sig != b"PK\x03\x04":
                raise zipfile.BadZipFile(f"Invalid local header signature for {info.filename}")
            data_start = rel_off + 30 + fname_len + extra_len
            raw = buf[data_start : data_start + info.compress_size]
            if info.compress_type == zipfile.ZIP_STORED:
                payload = raw
            elif info.compress_type == zipfile.ZIP_DEFLATED:
                payload = zlib.decompress(raw, -zlib.MAX_WBITS)
            else:
                raise NotImplementedError(f"Unsupported zip compression {info.compress_type}")
            dst.write_bytes(payload)


def download_mot17_sequences(
    data_root: Path,
    sequences: List[str] = PILOT_SEQUENCES,
    split: str = "half-val",
    url: str = MOT17_URL,
) -> List[SequenceInfo]:
    """Selectively download only needed MOT17 sequences (and frames for split) via HTTP Range."""
    train_root = data_root / "MOT17" / "train"
    train_root.mkdir(parents=True, exist_ok=True)

    missing_seqs = []
    for seq in sequences:
        seq_dir = train_root / seq
        seqinfo_path = seq_dir / "seqinfo.ini"
        gt_path = seq_dir / "gt" / "gt.txt"
        if not (seqinfo_path.exists() and gt_path.exists()):
            missing_seqs.append(seq)
            continue
        _, seq_len, _, _ = parse_seqinfo(seq_dir)
        fids = get_split_frame_ids(seq_len, split)
        if not all((seq_dir / "img1" / f"{fid:06d}.jpg").exists() for fid in fids):
            missing_seqs.append(seq)

    if missing_seqs:
        print(f"Reading remote ZIP index from {url}...")
        with RemoteZip(url, support_suffix_range=False) as rz:
            all_names = set(rz.namelist())
            sample_prefix = "MOT17/train" if any(n.startswith("MOT17/train/") for n in all_names) else "train"

            for seq in missing_seqs:
                seq_dir = train_root / seq
                (seq_dir / "gt").mkdir(parents=True, exist_ok=True)
                (seq_dir / "det").mkdir(parents=True, exist_ok=True)
                (seq_dir / "img1").mkdir(parents=True, exist_ok=True)

                for rel in ("seqinfo.ini", "gt/gt.txt", "det/det.txt"):
                    arc_name = f"{sample_prefix}/{seq}/{rel}"
                    if arc_name in all_names:
                        dst = seq_dir / rel
                        if not dst.exists():
                            dst.write_bytes(rz.read(arc_name))

                _, seq_len, _, _ = parse_seqinfo(seq_dir)
                fids = get_split_frame_ids(seq_len, split)
                entries: List[Tuple[zipfile.ZipInfo, Path]] = []
                for fid in fids:
                    dst = seq_dir / "img1" / f"{fid:06d}.jpg"
                    if not dst.exists():
                        arc_name = f"{sample_prefix}/{seq}/img1/{fid:06d}.jpg"
                        entries.append((rz.getinfo(arc_name), dst))

                if entries:
                    print(f"Fetching {len(entries)} frames for {seq} ({split}) in batched Range requests...")
                    _download_contiguous_zip_entries(url, entries, desc=seq)

    infos: List[SequenceInfo] = []
    for seq in sequences:
        seq_dir = train_root / seq
        fps, seq_len, w, h = parse_seqinfo(seq_dir)
        fids = get_split_frame_ids(seq_len, split)
        infos.append(
            SequenceInfo(
                name=seq,
                seq_dir=seq_dir,
                fps=fps,
                seq_length=seq_len,
                width=w,
                height=h,
                split=split,
                frame_ids=fids,
            )
        )
    return infos


if __name__ == "__main__":
    infos = download_mot17_sequences(Path("data"), PILOT_SEQUENCES, split="half-val")
    for info in infos:
        print(f"{info.name}: {len(info.frame_ids)} frames ({info.width}x{info.height} @ {info.fps} FPS)")
