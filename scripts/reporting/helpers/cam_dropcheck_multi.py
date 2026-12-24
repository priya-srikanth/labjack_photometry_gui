"""Dropped-frame QC for every C:\\camera\\<date>\\<animal> folder given on the command line (one summary per date).
usage: cam_dropcheck_multi.py <out_dir> <date> [<date> ...]"""
import csv
import sys
from pathlib import Path

import numpy as np

ROOT = Path(r"C:\camera")
out_dir = Path(sys.argv[1])
for date in sys.argv[2:]:
    rows, lines, bursts = [], [], []
    sess = []
    for adir in sorted((ROOT / date).iterdir()):
        stems = sorted({p.stem.split("_", 1)[1] for p in adir.glob("cam*_*.csv")})
        for st in stems:
            sess.append((adir.name, st, adir))
    hdr = (f"{'session':10}{'cam':6}{'recording':26}{'rows':>9}{'dropped':>9}{'drop%':>8}{'gaps':>6}{'maxgap':>8}"
           f"{'mean_ms':>9}{'max_ms':>9}{'ts>1.5x':>8}{'dur_s':>9}{'fps':>8}{'sync':>7}")
    lines += [f"Dropped-frame QC - {date} photometry rig  ({sum(len(list(d.glob(f'cam*_{s}.csv'))) for _, s, d in sess)} cam recordings)",
              hdr, "-" * len(hdr)]
    for animal, stem, folder in sess:
        for csvp in sorted(folder.glob(f"cam*_{stem}.csv")):
            cam = csvp.name.split("_")[0]
            a = np.loadtxt(csvp, delimiter=",", dtype=np.int64)
            fid, ts, gp = a[:, 0], a[:, 1], a[:, 2]
            dfid, dts = np.diff(fid), np.diff(ts) / 1e6
            gaps = dfid > 1
            dropped = int((dfid[gaps] - 1).sum())
            span = int(fid[-1] - fid[0] + 1)
            mean_dt = float(np.median(dts))
            ts_gaps = int((dts > 1.5 * mean_dt).sum())
            dur = (ts[-1] - ts[0]) / 1e9
            sync = int((np.diff((gp & 1).astype(np.int8)) == 1).sum())
            avi = folder / f"{cam}_{stem}.avi"
            if gaps.any():
                worst = np.argsort(-dfid)[:3]
                bursts.append(f"  {animal}/{cam}: {int(gaps.sum())} gaps, worst " +
                              ", ".join(f"+{int(dfid[k]) - 1} frames at t={(ts[k] - ts[0]) / 1e9:.1f} s" for k in worst if dfid[k] > 1))
            row = dict(date=date, session=animal, cam=cam, recording=stem, rows=len(fid), id_span=span, dropped=dropped,
                       drop_pct=round(100 * dropped / span, 4), gap_events=int(gaps.sum()), max_gap_frames=int(dfid.max() - 1),
                       mean_dt_ms=round(mean_dt, 4), max_dt_ms=round(float(dts.max()), 3), ts_gaps_gt_1p5x=ts_gaps,
                       dur_s=round(dur, 1), fps=round(1000 / mean_dt, 2), sync_pulses=sync,
                       avi_bytes=avi.stat().st_size if avi.exists() else 0)
            rows.append(row)
            lines.append(f"{animal:10}{cam:6}{stem:26}{len(fid):>9}{dropped:>9}{row['drop_pct']:>7.2f}%{row['gap_events']:>6}"
                         f"{row['max_gap_frames']:>8}{mean_dt:>9.4f}{row['max_dt_ms']:>9.3f}{ts_gaps:>8}{dur:>9.1f}"
                         f"{row['fps']:>8.2f}{sync:>7}")
        lines.append("")
    total = sum(r["dropped"] for r in rows)
    missing = [f"{r['session']}/{r['cam']}" for r in rows if not r["avi_bytes"]]
    lines.append("RESULT: No dropped frames (all frame-id sequences contiguous)." if total == 0
                 else f"RESULT: {total} dropped frames in total.\nBursts:\n" + "\n".join(bursts))
    lines.append("Every CSV has its AVI." if not missing else "MISSING AVI: " + ", ".join(missing))
    lines.append("Note: sync = GPIO bit-0 rising edges per camera; needed only for camera-H5 alignment in kinematics.")
    (out_dir / f"dropped_frames_summary_{date}.txt").write_text("\n".join(lines), encoding="utf-8")
    with open(out_dir / f"dropped_frames_summary_{date}.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader(); w.writerows(rows)
    print(f"{date}: {len(rows)} recordings, {total} dropped, min sync {min(r['sync_pulses'] for r in rows)}, "
          f"fps {min(r['fps'] for r in rows)}-{max(r['fps'] for r in rows)}, missing avi {len(missing)}")
