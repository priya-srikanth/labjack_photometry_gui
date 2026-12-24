"""Dropped-frame QC for Blackfly/Bonsai camera timestamp CSV files.

Bonsai writes three headerless integer columns: frame_id, camera timestamp_ns,
and GPIO.  A missing acquired frame is therefore visible as a gap in frame_id;
timestamp gaps provide a second diagnostic.  The implementation follows the
validated widefield-pipeline QC, but accepts the flat ``C:\\camera`` layout used
by this photometry/behavior rig.
"""

from __future__ import annotations

import argparse
import csv
import re
import struct
from pathlib import Path

import numpy as np

CAM_RE = re.compile(r"(cam\d+)_(.+)\.csv$", re.IGNORECASE)
CSV_COLUMNS = (
    "date", "animal", "cam", "recording", "rows", "id_span", "dropped",
    "drop_pct", "gap_events", "max_gap_frames", "mean_dt_ms", "median_dt_ms",
    "max_dt_ms", "ts_gaps_gt_1p5x", "duration_s", "fps",
)


def analyze_csv(path: str | Path, *, date: str = "", animal: str = "") -> dict:
    """Return frame-contiguity and timing metrics for one Bonsai CSV."""
    path = Path(path)
    match = CAM_RE.search(path.name)
    data = np.loadtxt(path, delimiter=",", usecols=(0, 1), dtype=np.int64, ndmin=2)
    frame_id, timestamp_ns = data[:, 0], data[:, 1]
    rows = int(frame_id.size)
    id_span = int(frame_id[-1] - frame_id[0] + 1) if rows else 0
    frame_delta = np.diff(frame_id)
    missing = np.maximum(frame_delta - 1, 0)
    time_delta_ms = np.diff(timestamp_ns) / 1e6
    median_dt = float(np.median(time_delta_ms)) if time_delta_ms.size else 0.0
    duration_s = float((timestamp_ns[-1] - timestamp_ns[0]) / 1e9) if rows > 1 else 0.0
    dropped = int(id_span - rows)
    return {
        "date": date, "animal": animal,
        "cam": match.group(1).lower() if match else "?",
        "recording": match.group(2) if match else path.stem,
        "rows": rows, "id_span": id_span, "dropped": dropped,
        "drop_pct": round(100 * dropped / id_span, 6) if id_span else 0.0,
        "gap_events": int(np.count_nonzero(frame_delta > 1)),
        "max_gap_frames": int(missing.max()) if missing.size else 0,
        "mean_dt_ms": round(float(time_delta_ms.mean()), 6) if time_delta_ms.size else 0.0,
        "median_dt_ms": round(median_dt, 6),
        "max_dt_ms": round(float(time_delta_ms.max()), 6) if time_delta_ms.size else 0.0,
        "ts_gaps_gt_1p5x": int(np.count_nonzero(time_delta_ms > 1.5 * median_dt)) if median_dt else 0,
        "duration_s": round(duration_s, 3),
        "fps": round((rows - 1) / duration_s, 4) if duration_s else 0.0,
    }


def scan(root: str | Path, pattern: str = "cam*.csv", *, date: str = "", animal: str = "") -> list[dict]:
    return [analyze_csv(path, date=date, animal=animal) for path in sorted(Path(root).glob(pattern))]


def write_summary(rows: list[dict], output_dir: str | Path, date: str) -> tuple[Path, Path]:
    output = Path(output_dir)
    output.mkdir(parents=True, exist_ok=True)
    csv_path = output / f"dropped_frames_summary_{date}.csv"
    txt_path = output / f"dropped_frames_summary_{date}.txt"
    with csv_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=CSV_COLUMNS)
        writer.writeheader()
        writer.writerows(rows)
    lines = [f"Dropped-frame QC - {date} ({len(rows)} recordings)"]
    for row in rows:
        lines.append(
            f"{row['cam']}: {row['rows']:,} rows, {row['dropped']:,} dropped "
            f"({row['drop_pct']:.6f}%), {row['fps']:.3f} fps, "
            f"max timestamp gap {row['max_dt_ms']:.3f} ms"
        )
    total = sum(row["dropped"] for row in rows)
    lines.append(f"RESULT: {total:,} dropped frame(s) across {len(rows)} recording(s).")
    txt_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return csv_path, txt_path


# --------------------------------------------------------------------------- daily rig QC
# The daily workflow (``photometry archive``) uses the format below, written by
# scripts/reporting/helpers/cam_dropcheck_multi.py since 2026-12: one row per
# camera recording, with the Bonsai GPIO sync-pulse count and the AVI size. The
# decks read its CSV (columns session, cam, rows, dropped, max_dt_ms, fps, dur_s,
# sync_pulses). Note: here ``mean_dt_ms`` is the MEDIAN frame interval and fps =
# 1000 / median interval, as in the original helper.


def dropcheck_csv(csv_path: Path, *, date: str, session: str) -> tuple[dict, str | None]:
    """Dropped frames, frame timing and sync pulses for one Bonsai frame CSV.

    Returns the summary row and, when frame ids jump, a one-line burst description.
    """
    stem = csv_path.stem.split("_", 1)[1]
    cam = csv_path.name.split("_")[0]
    a = np.loadtxt(csv_path, delimiter=",", dtype=np.int64)
    fid, ts, gp = a[:, 0], a[:, 1], a[:, 2]
    dfid, dts = np.diff(fid), np.diff(ts) / 1e6
    gaps = dfid > 1
    dropped = int((dfid[gaps] - 1).sum())
    span = int(fid[-1] - fid[0] + 1)
    mean_dt = float(np.median(dts))
    ts_gaps = int((dts > 1.5 * mean_dt).sum())
    dur = (ts[-1] - ts[0]) / 1e9
    sync = int((np.diff((gp & 1).astype(np.int8)) == 1).sum())
    avi = csv_path.parent / f"{cam}_{stem}.avi"
    burst = None
    if gaps.any():
        worst = np.argsort(-dfid)[:3]
        burst = (f"  {session}/{cam}: {int(gaps.sum())} gaps, worst " +
                 ", ".join(f"+{int(dfid[k]) - 1} frames at t={(ts[k] - ts[0]) / 1e9:.1f} s"
                           for k in worst if dfid[k] > 1))
    row = {"date": date, "session": session, "cam": cam, "recording": stem, "rows": len(fid), "id_span": span,
               "dropped": dropped, "drop_pct": round(100 * dropped / span, 4), "gap_events": int(gaps.sum()),
               "max_gap_frames": int(dfid.max() - 1), "mean_dt_ms": round(mean_dt, 4),
               "max_dt_ms": round(float(dts.max()), 3), "ts_gaps_gt_1p5x": ts_gaps, "dur_s": round(dur, 1),
               "fps": round(1000 / mean_dt, 2), "sync_pulses": sync,
               "avi_bytes": avi.stat().st_size if avi.exists() else 0}
    return row, burst


def dropcheck(folders: list[tuple[str, Path]], date: str, out_dir: Path) -> tuple[list[dict], Path, Path]:
    """Dropped-frame QC for camera folders ``[(animal, folder), ...]`` recorded on ``date``.

    Writes ``dropped_frames_summary_<date>.txt`` and ``.csv`` into ``out_dir`` and
    returns ``(rows, txt_path, csv_path)``.
    """
    rows, lines, bursts, sess = [], [], [], []
    for animal, folder in folders:
        for st in sorted({p.stem.split("_", 1)[1] for p in folder.glob("cam*_*.csv")}):
            sess.append((animal, st, folder))
    if not sess:
        raise FileNotFoundError(f"no camera CSV files (cam*_*.csv) in {[str(f) for _, f in folders]}")
    hdr = (f"{'session':10}{'cam':6}{'recording':26}{'rows':>9}{'dropped':>9}{'drop%':>8}{'gaps':>6}"
           f"{'maxgap':>8}{'mean_ms':>9}{'max_ms':>9}{'ts>1.5x':>8}{'dur_s':>9}{'fps':>8}{'sync':>7}")
    n_rec = sum(len(list(d.glob(f"cam*_{s}.csv"))) for _, s, d in sess)
    lines += [f"Dropped-frame QC - {date} photometry rig  ({n_rec} cam recordings)", hdr, "-" * len(hdr)]
    for animal, stem, folder in sess:
        for csv_path in sorted(folder.glob(f"cam*_{stem}.csv")):
            row, burst = dropcheck_csv(csv_path, date=date, session=animal)
            if burst:
                bursts.append(burst)
            rows.append(row)
            lines.append(f"{animal:10}{row['cam']:6}{stem:26}{row['rows']:>9}{row['dropped']:>9}"
                         f"{row['drop_pct']:>7.2f}%{row['gap_events']:>6}{row['max_gap_frames']:>8}"
                         f"{row['mean_dt_ms']:>9.4f}{row['max_dt_ms']:>9.3f}{row['ts_gaps_gt_1p5x']:>8}"
                         f"{row['dur_s']:>9.1f}{row['fps']:>8.2f}{row['sync_pulses']:>7}")
        lines.append("")
    total = sum(r["dropped"] for r in rows)
    missing = [f"{r['session']}/{r['cam']}" for r in rows if not r["avi_bytes"]]
    lines.append("RESULT: No dropped frames (all frame-id sequences contiguous)." if total == 0
                 else f"RESULT: {total} dropped frames in total.\nBursts:\n" + "\n".join(bursts))
    lines.append("Every CSV has its AVI." if not missing else "MISSING AVI: " + ", ".join(missing))
    lines.append("Note: sync = GPIO bit-0 rising edges per camera; needed only for camera-H5 alignment "
                 "in kinematics.")
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    txt_path = out_dir / f"dropped_frames_summary_{date}.txt"
    csv_path = out_dir / f"dropped_frames_summary_{date}.csv"
    txt_path.write_text("\n".join(lines), encoding="utf-8")
    with open(csv_path, "w", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    return rows, txt_path, csv_path


def dropcheck_summary_line(date: str, rows: list[dict]) -> str:
    missing = [r for r in rows if not r["avi_bytes"]]
    return (f"{date}: {len(rows)} recordings, {sum(r['dropped'] for r in rows)} dropped, "
            f"min sync {min(r['sync_pulses'] for r in rows)}, "
            f"fps {min(r['fps'] for r in rows)}-{max(r['fps'] for r in rows)}, missing avi {len(missing)}")


def avi_check(path: Path) -> dict:
    """AVI integrity without OpenCV.

    Walks the top-level RIFF chunks (they must tile the file exactly), reads the
    OpenDML (dmlh) and first-RIFF (avih) total frame counts, and counts the rows
    of the matching Bonsai CSV.
    """
    path = Path(path)
    size = path.stat().st_size
    with open(path, "rb") as fh:
        pos, riffs, total_dml, avih = 0, [], None, None
        while pos + 12 <= size:
            fh.seek(pos)
            tag, n, form = struct.unpack("<4sI4s", fh.read(12))
            if tag != b"RIFF":
                break
            riffs.append((form.decode(errors="replace"), n))
            if form == b"AVI ":
                head = fh.read(min(n, 1 << 16))
                i = head.find(b"avih")
                if i >= 0:
                    avih = struct.unpack("<I", head[i + 8 + 16:i + 8 + 20])[0]  # dwTotalFrames
                i = head.find(b"dmlh")
                if i >= 0:
                    total_dml = struct.unpack("<I", head[i + 8:i + 12])[0]
            pos += 8 + n + (n & 1)
    csv_path = path.with_suffix(".csv")
    rows = None
    if csv_path.exists():
        with open(csv_path, "rb") as fh:
            rows = sum(1 for _ in fh) - 1
    return {"name": path.name, "size": size, "riff_chunks": len(riffs), "walked": pos, "ends_exactly": pos == size,
                "frames_dmlh": total_dml, "frames_avih": avih, "csv_rows": rows}


def avi_check_line(r: dict) -> str:
    return (f"{r['name']}  size {r['size']:,}  RIFF chunks {r['riff_chunks']}  ends exactly: "
            f"{r['ends_exactly']} (walked {r['walked']:,})  frames dmlh {r['frames_dmlh']}  "
            f"avih(first RIFF) {r['frames_avih']}  csv rows {r['csv_rows']}")


def avi_check_folder(folder: Path) -> list[dict]:
    return [avi_check(p) for p in sorted(Path(folder).glob("*.avi"))]


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--date", required=True)
    parser.add_argument("--animal", default="")
    parser.add_argument("--pattern", default="cam*.csv")
    parser.add_argument("--output-dir", type=Path)
    args = parser.parse_args(argv)
    rows = scan(args.root, args.pattern, date=args.date, animal=args.animal)
    csv_path, _ = write_summary(rows, args.output_dir or args.root, args.date)
    print(f"Camera QC: {len(rows)} recordings; {sum(r['dropped'] for r in rows)} drops -> {csv_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
