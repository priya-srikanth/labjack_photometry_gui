import json
from pathlib import Path

root = Path(r"N:\MICROSCOPE\Priya\Photometry\sessions\PS136")
print(f"{'session':24} {'fib':5} {'light V':>8} {'noise%':>7} {'addit%':>7} {'osc Hz/prom':>12} {'rew pk %':>8} {'pk/sem':>7} "
      f"{'1st-lick-after-rew z (pooled 6 pos, mean)':>12} {'1st-of-bout z':>12}  r(L,R)")
for sd in sorted(root.glob("2026*/*")):
    q = json.loads((sd / f"{sd.name}_signal_qc.json").read_text())
    om = sd / f"{sd.name}_position_overlay_metrics.json"
    o = json.loads(om.read_text()) if om.exists() else {}
    for side in "LR":
        c = q["channels"][f"{side}_470_detect"]
        hemi = f"{side} hemisphere"
        def pk(ev):
            d = o.get("470", {}).get(ev, {}).get(hemi, {})
            v = [g["peak_z"] for g in d.values()]
            return sum(v) / len(v) if v else float("nan")
        print(f"{sd.name:24} {side}_470 {c['light_v']:8.3f} {c['noise_pct_dff']:7.2f} {c.get('additive_share_pct', float('nan')):7.0f} "
              f"{c['oscillation_hz']:6.1f}/{c['oscillation_prominence']:4.2f} {c.get('reward_peak_dff_pct', float('nan')):8.2f} "
              f"{c.get('reward_peak_over_sem', float('nan')):7.1f} {pk('first lick after reward'):12.2f} {pk('first lick of bout'):12.2f}"
              f"  {q['envelope_r']['LR_470']:.2f}")
