"""Write ``decoding/<date>/lick_regressed/findings.txt`` from the decoding JSON (numbers only, cue window).

The cohort deck shows this file as the day's "Key findings" slide.

usage: write_findings.py <YYYYMMDD> [...] [--root <decoding root>]
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from labjack_photometry_gui.analysis.config import settings

HEADER = ("Corrected position labels (fix 654c957). Cue window, hit trials; raw → lick-regressed (licks alone); "
          "* p<0.05, ** p<0.01 vs block-permutation null.")


def _cell(r: dict, k: str) -> str:
    v = r.get(k)
    if not v:
        return "–"
    return f"{v['acc']:.2f}" + ("**" if v["p_perm"] < .01 else "*" if v["p_perm"] < .05 else "")


def findings_lines(results: dict, date: str) -> list[str]:
    f = _cell
    lines = [HEADER]
    for stem in sorted(results):
        d = results[stem]["decoding"]
        an = stem.split("_")[0]
        note = " PS136 R fiber is the replacement fiber (12/16)." if an == "PS136" and date >= "20261216" else ""
        lines.append(
            f"{an}: near/far {f(d, 'cue|near/far|raw all 4')} → {f(d, 'cue|near/far|lick-regressed all 4')} "
            f"({f(d, 'cue|near/far|lick behaviour')}); left/right rdLight L−R {f(d, 'cue|left/right|raw rdLight L-R')} → "
            f"{f(d, 'cue|left/right|lick-regressed rdLight L-R')}, GCaMP L+R {f(d, 'cue|left/right|raw GCaMP L+R')} "
            f"({f(d, 'cue|left/right|lick behaviour')}); six positions {f(d, 'cue|six|raw all 4')} → "
            f"{f(d, 'cue|six|lick-regressed all 4')} ({f(d, 'cue|six|lick behaviour')}).{note}")
    return lines


def write_findings(date: str, root: Path | None = None) -> Path:
    folder = (Path(root) if root else settings().output.decoding_dir) / date / "lick_regressed"
    res = json.loads((folder / "lick_regressed_decoding.json").read_text(encoding="utf-8"))["results"]
    out = folder / "findings.txt"
    out.write_text("\n".join(findings_lines(res, date)) + "\n", encoding="utf-8")
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("dates", nargs="+", help="YYYYMMDD")
    ap.add_argument("--root", type=Path, default=None, help="decoding root (default: settings file)")
    a = ap.parse_args(argv)
    for date in a.dates:
        write_findings(date, a.root)
        print(date, "ok")
    return 0
