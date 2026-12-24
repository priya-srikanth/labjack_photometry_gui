"""Dropped-frame QC for photometry-rig Blackfly recordings (Bonsai CSV: frame_id, timestamp_ns, gpio).

Mirrors Behavior_cameras/widefield/<date>/dropped_frames_summary_<date>.txt/.csv and adds
sync-pulse counts (GPIO bit 0 rising edges) per camera.
"""
import csv
import sys
from pathlib import Path

import numpy as np

DATE = "20261204"
SESSIONS = [  # (animal, recording stem, csv folder)
    ("PS135", "2026-12-04T12_14_07", Path(r"C:\camera\20261204\PS135")),
    ("PS136", "2026-12-04T14_06_18", Path(r"C:\camera\20261204\PS136")),
    ("PS137", "2026-12-04T15_51_55", Path(r"C:\camera\20261204\PS137")),
]
out_dir = Path(sys.argv[1])

try:
    import cv2
except ImportError:
    cv2 = None

rows, lines, bursts = [], [], []
hdr = (f"{'session':10}{'cam':6}{'recording':26}{'rows':>9}{'dropped':>9}{'drop%':>8}{'gaps':>6}{'maxgap':>8}"
       f"{'mean_ms':>9}{'max_ms':>9}{'ts>1.5x':>8}{'dur_s':>9}{'fps':>8}{'sync':>7}{'avi_frames':>11}")
lines += [f"Dropped-frame QC - {DATE} photometry rig  ({3 * 4} cam recordings)", hdr, "-" * len(hdr)]
for animal, stem, folder in SESSIONS:
    for cam in ("cam1", "cam2", "cam3", "cam4"):
        a = np.loadtxt(folder / f"{cam}_{stem}.csv", delimiter=",", dtype=np.int64)
        fid, ts, gp = a[:, 0], a[:, 1], a[:, 2]
        dfid, dts = np.diff(fid), np.diff(ts) / 1e6
        gaps = dfid > 1
        dropped = int((dfid[gaps] - 1).sum())
        span = int(fid[-1] - fid[0] + 1)
        mean_dt = float(np.median(dts))
        ts_gaps = int((dts > 1.5 * mean_dt).sum())
        dur = (ts[-1] - ts[0]) / 1e9
        sync = int((np.diff((gp & 1).astype(np.int8)) == 1).sum())
        avi_frames = ""
        if cv2 is not None:
            cap = cv2.VideoCapture(str(folder / f"{cam}_{stem}.avi"))
            avi_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT)) if cap.isOpened() else "unreadable"
            cap.release()
        if gaps.any():
            worst = np.argsort(-dfid)[:3]
            bursts.append(f"  {animal}/{cam}: {int(gaps.sum())} gaps, worst " +
                          ", ".join(f"+{int(dfid[k]) - 1} frames at t={(ts[k] - ts[0]) / 1e9:.1f} s" for k in worst if dfid[k] > 1))
        row = dict(date=DATE, session=animal, cam=cam, recording=stem, rows=len(fid), id_span=span,
                   dropped=dropped, drop_pct=round(100 * dropped / span, 4), gap_events=int(gaps.sum()),
                   max_gap_frames=int(dfid.max() - 1), mean_dt_ms=round(mean_dt, 4), max_dt_ms=round(float(dts.max()), 3),
                   ts_gaps_gt_1p5x=ts_gaps, dur_s=round(dur, 1), fps=round(1000 / mean_dt, 2),
                   sync_pulses=sync, avi_frames=avi_frames)
        rows.append(row)
        lines.append(f"{animal:10}{cam:6}{stem:26}{len(fid):>9}{dropped:>9}{row['drop_pct']:>7.2f}%{row['gap_events']:>6}"
                     f"{row['max_gap_frames']:>8}{mean_dt:>9.4f}{row['max_dt_ms']:>9.3f}{ts_gaps:>8}{dur:>9.1f}"
                     f"{row['fps']:>8.2f}{sync:>7}{str(avi_frames):>11}")
    lines.append("")

total = sum(r["dropped"] for r in rows)
lines.append("RESULT: No dropped frames (all frame-id sequences contiguous)." if total == 0
             else f"RESULT: {total} dropped frames in total.\nBursts:\n" + "\n".join(bursts))
mismatch = [f"{r['session']}/{r['cam']}: CSV {r['rows']} vs AVI {r['avi_frames']}" for r in rows
            if isinstance(r["avi_frames"], int) and r["avi_frames"] != r["rows"]]
lines.append("AVI frame counts match CSV rows for every recording." if cv2 is not None and not mismatch
             else ("AVI/CSV frame-count mismatches:\n  " + "\n  ".join(mismatch)) if mismatch
             else "AVI frame counts not checked (OpenCV unavailable).")
lines.append("Note: PS135 sync pulse wired to cam4 only (cams 1-3 show few/no GPIO transitions); "
             "matters only for camera-H5 alignment in kinematics.")

(out_dir / f"dropped_frames_summary_{DATE}.txt").write_text("\n".join(lines), encoding="utf-8")
with open(out_dir / f"dropped_frames_summary_{DATE}.csv", "w", newline="") as fh:
    w = csv.DictWriter(fh, fieldnames=list(rows[0]))
    w.writeheader(); w.writerows(rows)
print("\n".join(lines))
