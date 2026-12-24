"""The daily analysis steps, chained (used by ``photometry analyze`` and ``photometry summary``).

analyze (per recording, after it is archived to the server):
    1. session report (standardized figures, signal QC, position overlays)
    2. raw single-sample spike count per detector (printed)
    3. lick-regressed decoding, standard windows then the extra windows,
       into ``decoding/<date>/lick_regressed`` (skipped for short recordings)
    4. ``findings.txt`` for that day

summary (once per day, after all animals are analysed):
    cross-session position traces, decoding summary and confusion matrices into
    ``summary/<date>``, then the per-animal and cohort decks.

Every folder, threshold and the animal list come from the settings file.
"""
from __future__ import annotations

import re
from datetime import date as _date
from pathlib import Path

from labjack_photometry_gui.analysis.config import settings

_H5_NAME = re.compile(r"^(?P<animal>[A-Za-z0-9]+)_(?P<date>\d{8})_\d{6}$")


def today() -> str:
    return _date.today().strftime("%Y%m%d")  # noqa: DTZ011 (the rig's local day)


def _mb(path: Path) -> float:
    return path.stat().st_size / 1e6


def find_recordings(target: str, date: str | None = None) -> list[Path]:
    """An H5 path, an H5 stem, an animal name (its recordings on ``date`` on the server),
    or ``all`` (every recording of the cohort's animals, e.g. to rerun after an analysis change)."""
    data_dir = settings().output.data_dir
    if target.lower() == "all":
        return summary_recordings(list(settings().cohort.animals))
    path = Path(target)
    if path.suffix.lower() == ".h5":
        return [path]
    if _H5_NAME.match(target):
        return [data_dir / f"{target}.h5"]
    date = date or today()
    found = sorted(data_dir.glob(f"{target}_{date}_*.h5"))
    if not found:
        local = sorted(Path(settings().output.local_data_dir).glob(f"{target}_{date}_*.h5"))
        hint = " It is still on this computer: run `photometry archive` first." if local else ""
        raise SystemExit(f"No recording for {target} on {date} in {data_dir}.{hint}")
    return found


def previous_power_note(stem: str) -> str | None:
    """The excitation note saved by an earlier analysis of this recording, if any."""
    import json

    info = settings().output.session_dir(stem) / f"{stem}_session_info.json"
    if info.exists():
        return json.loads(info.read_text(encoding="utf-8-sig")).get("excitation_note") or None
    return None


def analyze(path: Path, power_note: str | None = None, decode: bool = True,
            from_min: float | None = None) -> None:
    from labjack_photometry_gui.analysis.quality import raw_spike_counts
    from labjack_photometry_gui.analysis.session import PhotometrySession
    from labjack_photometry_gui.reporting import findings, lick_regressed
    from labjack_photometry_gui.reporting.session_report import run_session

    cfg = settings()
    path = Path(path)
    stem = path.stem
    date = stem.split("_")[1]
    if _mb(path) < cfg.cohort.summary_min_mb:
        print(f"SKIP {path.name}: {_mb(path):.0f} MB is below cohort.summary_min_mb "
              f"({cfg.cohort.summary_min_mb:g} MB); a test or false start?")
        return

    if power_note is None:  # a rerun keeps the note recorded the first time
        power_note = previous_power_note(stem)
    print(f"\n######## {stem}: session report", flush=True)
    run_session(path, power_note)

    with PhotometrySession(path) as session:
        counts = raw_spike_counts(session)
    print("raw single-sample spikes (clean sessions ~5-30 per channel): "
          + " | ".join(f"{ch[:5]} {n}" for ch, n in counts.items()), flush=True)

    if not decode:
        return
    if _mb(path) < cfg.cohort.decode_min_mb:
        print(f"(short recording, {_mb(path):.0f} MB < cohort.decode_min_mb: no decoding)")
        return
    if from_min is None:
        from_min = cfg.cohort.decode_from_min.get(stem)
    out = cfg.output.lick_regressed_dir(date)
    extra = [] if from_min is None else ["--from-min", str(from_min)]
    print(f"\n######## {stem}: decoding (standard windows) -> {out}", flush=True)
    lick_regressed.main([str(path), "--output", str(out), *extra])
    print(f"\n######## {stem}: decoding (extra windows)", flush=True)
    lick_regressed.main([str(path), "--output", str(out), "--extra", *extra])
    print(f"findings -> {findings.write_findings(date)}")


def summary_recordings(animals: list[str]) -> list[Path]:
    cfg = settings()
    paths = []
    for animal in animals:
        paths += [p for p in cfg.output.data_dir.glob(f"{animal}_*.h5")
                  if _H5_NAME.match(p.stem) and _mb(p) > cfg.cohort.summary_min_mb]
    return sorted(paths, key=lambda p: p.name)


def summary(date: str | None = None, animals: list[str] | None = None, decks: bool = True) -> Path:
    from labjack_photometry_gui.reporting import summary_confusion, summary_decoding, summary_traces
    from labjack_photometry_gui.reporting.decks import build_split_decks

    cfg = settings()
    date = date or today()
    animals = list(animals or cfg.cohort.animals)
    out = cfg.output.summary_dir / date
    h5s = summary_recordings(animals)
    print(f"######## summary over {len(h5s)} recordings -> {out}", flush=True)
    summary_traces.main([*map(str, h5s), "--output", str(out), "--tag", date])
    summary_decoding.main(["--animals", *animals, "--output", str(out), "--tag", date])
    summary_confusion.main(["--animals", *animals, "--output", str(out), "--tag", date])
    if decks:
        print("######## decks", flush=True)
        build_split_decks(animals)
    return out
