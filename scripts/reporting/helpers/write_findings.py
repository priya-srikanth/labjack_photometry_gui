"""Write decoding/<date>/lick_regressed/findings.txt from the JSON (numbers only, cue window)."""
import json
import sys
from pathlib import Path

ROOT = Path(r"N:\MICROSCOPE\Priya\Photometry\decoding")


def f(r, k):
    v = r.get(k)
    if not v:
        return "–"
    return f"{v['acc']:.2f}" + ("**" if v["p_perm"] < .01 else "*" if v["p_perm"] < .05 else "")


for date in sys.argv[1:]:
    res = json.loads((ROOT / date / "lick_regressed" / "lick_regressed_decoding.json").read_text())["results"]
    lines = ["Corrected position labels (fix 654c957). Cue window, hit trials; raw → lick-regressed (licks alone); "
             "* p<0.05, ** p<0.01 vs block-permutation null."]
    for stem in sorted(res):
        d = res[stem]["decoding"]
        an = stem.split("_")[0]
        note = " PS136 R fiber is the replacement fiber (12/16)." if an == "PS136" and date >= "20261216" else ""
        lines.append(
            f"{an}: near/far {f(d, 'cue|near/far|raw all 4')} → {f(d, 'cue|near/far|lick-regressed all 4')} "
            f"({f(d, 'cue|near/far|lick behaviour')}); left/right rdLight L−R {f(d, 'cue|left/right|raw rdLight L-R')} → "
            f"{f(d, 'cue|left/right|lick-regressed rdLight L-R')}, GCaMP L+R {f(d, 'cue|left/right|raw GCaMP L+R')} "
            f"({f(d, 'cue|left/right|lick behaviour')}); six positions {f(d, 'cue|six|raw all 4')} → "
            f"{f(d, 'cue|six|lick-regressed all 4')} ({f(d, 'cue|six|lick behaviour')}).{note}")
    (ROOT / date / "lick_regressed" / "findings.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(date, "ok")
