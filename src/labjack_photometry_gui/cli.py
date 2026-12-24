"""photometry: the daily photometry workflow in a few commands.

Typical day (one animal after another, then once at the end of the day):

  photometry archive PS137        copy today's PS137 recording and cameras to the server,
                                  check every file, then delete the local copies
  photometry analyze PS137        session figures, QC and decoding for today's PS137 recording
  photometry summary              cross-session summaries and the PowerPoint decks

Run "photometry <command> --help" for the details of one command.
Without the installed command, use:  python -m labjack_photometry_gui.cli <command> ...
Folders, animals and filter settings come from config/analysis.yaml ("photometry settings").
"""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path


def _date_arg(p: argparse.ArgumentParser) -> None:
    p.add_argument("--date", default=None, help="recording day as YYYYMMDD (default: today)")


def _today() -> str:
    from labjack_photometry_gui.reporting.daily import today

    return today()


# --------------------------------------------------------------------------- commands
def cmd_archive(a) -> int:
    from labjack_photometry_gui.analysis import archive

    date = a.date or _today()
    ok = bad = 0
    try:
        if not a.cameras_only:
            print(f"=== {a.animal} {date}: H5 recording" + ("  (dry run: nothing is changed)" if a.dry_run else ""))
            m, b = archive.summarize(archive.archive_h5(a.animal, date, dry_run=a.dry_run))
            ok, bad = ok + m, bad + b
        if not a.h5_only:
            print(f"\n=== {a.animal} {date}: camera files" + ("  (dry run: nothing is changed)" if a.dry_run else ""))
            m, b = archive.summarize(archive.archive_cameras(a.animal, date, stamp=a.stamp, dry_run=a.dry_run))
            ok, bad = ok + m, bad + b
    except archive.ArchiveError as exc:
        print(f"\nSTOPPED: {exc}")
        return 2
    if a.dry_run:
        print("\nDry run finished: nothing was copied, moved or deleted.")
        return 0
    print(f"\nDone: {ok} file(s) verified and deleted locally; {bad} mismatch(es)"
          + (" - THE LOCAL COPIES OF MISMATCHED FILES WERE KEPT. Run the archive again." if bad else "."))
    return 1 if bad else 0


def cmd_analyze(a) -> int:
    from labjack_photometry_gui.reporting import daily

    for target in a.targets:
        for path in daily.find_recordings(target, a.date):
            daily.analyze(path, a.power_note, decode=not a.no_decoding, from_min=a.from_min)
    return 0


def cmd_daily(a) -> int:
    rc = cmd_archive(argparse.Namespace(animal=a.animal, date=a.date, dry_run=False, h5_only=False,
                                        cameras_only=False, stamp=a.stamp))
    if rc:
        print("Archive did not finish cleanly; not starting the analysis.")
        return rc
    return cmd_analyze(argparse.Namespace(targets=[a.animal], date=a.date, power_note=a.power_note,
                                          no_decoding=False, from_min=None))


def cmd_summary(a) -> int:
    from labjack_photometry_gui.reporting import daily

    out = daily.summary(a.date, a.animals, decks=not a.no_decks)
    print(f"Summary written to {out}")
    return 0


def cmd_decks(a) -> int:
    from labjack_photometry_gui.analysis.config import settings
    from labjack_photometry_gui.reporting.decks import build_split_decks

    build_split_decks(a.animals or list(settings().cohort.animals))
    return 0


def cmd_check_logs(a) -> int:
    from labjack_photometry_gui.analysis import behavior_log

    for stem, log in behavior_log.parse_pairs(a.pairs):
        behavior_log.compare_log_to_h5(stem, log)
    return 0


def cmd_trial_starts(a) -> int:
    from labjack_photometry_gui.analysis import behavior_log

    for stem, log in behavior_log.parse_pairs(a.pairs):
        behavior_log.trial_starts_from_log(stem, log)
    return 0


def cmd_spikes(a) -> int:
    from labjack_photometry_gui.analysis.quality import raw_spike_counts
    from labjack_photometry_gui.analysis.session import PhotometrySession
    from labjack_photometry_gui.reporting.daily import find_recordings

    for target in a.recordings:
        for path in find_recordings(target, a.date):
            with PhotometrySession(path) as session:
                counts = raw_spike_counts(session)
            print(path.stem, " | ".join(f"{ch[:5]} {n}" for ch, n in counts.items()))
    return 0


def cmd_camera_qc(a) -> int:
    from labjack_photometry_gui.analysis import camera_qc
    from labjack_photometry_gui.analysis.config import settings

    root = Path(a.folder) if a.folder else Path(settings().output.local_camera_dir) / a.date
    folders = sorted((d.name, d) for d in root.iterdir() if d.is_dir())
    rows, txt, _ = camera_qc.dropcheck(folders, a.date, Path(a.output) if a.output else root)
    print(txt.read_text(encoding="utf-8"))
    print(camera_qc.dropcheck_summary_line(a.date, rows))
    return 0


def cmd_avi_check(a) -> int:
    from labjack_photometry_gui.analysis import camera_qc

    for row in camera_qc.avi_check_folder(Path(a.folder)):
        print(camera_qc.avi_check_line(row))
    return 0


def cmd_note(a) -> int:
    from labjack_photometry_gui.analysis.config import settings

    path = settings().output.notes_file
    date = a.date or _today()
    entry = f"- {date[:4]}-{date[4:6]}-{date[6:]} | {a.who} | {' '.join(a.text).strip()}"
    raw = path.read_bytes().decode("utf-8") if path.exists() else ""
    newline = "\r\n" if "\r\n" in raw else "\n"  # keep the file's line endings
    lines = raw.splitlines() if raw else [
        "# Experiment notes and errors", "", "## Log", ""]
    try:
        at = lines.index("## Log") + 1
    except ValueError:
        lines += ["", "## Log"]
        at = len(lines)
    while at < len(lines) and not lines[at].strip():
        at += 1
    lines.insert(at, entry)  # newest first
    if a.dry_run:
        print(f"[dry run] would add to {path}:\n{entry}")
        return 0
    path.write_bytes((newline.join(lines) + newline).encode("utf-8"))
    print(f"Added to {path}:\n{entry}\n(The decks show it next time they are built.)")
    return 0


def cmd_settings(a) -> int:
    import yaml

    from labjack_photometry_gui.analysis.config import settings, settings_path

    print(f"# settings file: {settings_path() or '(none: code defaults)'}")
    data = settings().to_dict()
    print(yaml.safe_dump(data, sort_keys=False, allow_unicode=True, default_flow_style=False))
    return 0


# --------------------------------------------------------------------------- parser
def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="photometry", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--settings", default=None,
                    help="use this settings file instead of config/analysis.yaml (e.g. to write to a test folder)")
    sub = ap.add_subparsers(dest="command", metavar="<command>", required=True)

    def add(name, func, help_, description=None):
        p = sub.add_parser(name, help=help_, description=description or help_,
                           formatter_class=argparse.RawDescriptionHelpFormatter)
        p.set_defaults(func=func)
        return p

    p = add("archive", cmd_archive, "copy one animal's recording and camera files to the server, verify, delete local",
            "Copy one animal's H5 recording and camera files to the server.\n\n"
            "Each file is checked after copying (same size AND same SHA-256 checksum). Only then is the\n"
            "local copy deleted; a file that does not match is kept. Every check is logged in\n"
            "verify_h5_<date>.tsv / verify_cam_<date>_<animal>.tsv on the server.\n"
            "Camera files are first moved into C:\\camera\\<date>\\<animal>\\ and checked for dropped\n"
            "frames and complete AVI files; the summary goes to the server date folder.\n"
            "Stops without touching anything if the server (N:) is not reachable.\n"
            "Try it first with --dry-run.")
    p.add_argument("animal", help="animal ID, e.g. PS137")
    _date_arg(p)
    p.add_argument("--dry-run", action="store_true", help="only show what would be done")
    p.add_argument("--h5-only", action="store_true", help="archive the H5 only")
    p.add_argument("--cameras-only", action="store_true", help="archive the camera files only")
    p.add_argument("--stamp", default=None,
                   help="camera recording to use, e.g. 2026-12-24T15_07_23 (only needed if several are found)")

    p = add("analyze", cmd_analyze, "session figures, QC and decoding for recordings already on the server",
            "Analyse recordings already on the server (archive them first).\n\n"
            "TARGET is an animal ID (its recordings on --date), an H5 stem, an H5 path, or all\n"
            "(every recording of the cohort, e.g. after an analysis change; takes many hours).\n"
            "Re-analysing a recording keeps the power note it was first analysed with.\n"
            "Steps: session report -> spike count -> decoding (standard, then extra windows) -> findings.\n"
            "Outputs: sessions\\<animal>\\<date>\\<stem>\\ and decoding\\<date>\\lick_regressed\\ on the server.\n"
            "Takes about 15-25 minutes per recording.")
    p.add_argument("targets", nargs="+", metavar="TARGET")
    _date_arg(p)
    p.add_argument("--power-note", default=None,
                   help='excitation/gain note shown in the deck, e.g. "470 ~70 uW; gain 10" '
                        "(default: cohort.default_power_note in the settings file)")
    p.add_argument("--no-decoding", action="store_true", help="session report and spike count only")
    p.add_argument("--from-min", type=float, default=None,
                   help="decode only from this minute (default: cohort.decode_from_min in the settings file)")

    p = add("daily", cmd_daily, "archive, then analyze, one animal (stops if the archive is not clean)")
    p.add_argument("animal")
    _date_arg(p)
    p.add_argument("--power-note", default=None)
    p.add_argument("--stamp", default=None)

    p = add("summary", cmd_summary, "cross-session summaries and the decks (run once at the end of the day)",
            "Cross-session position traces, decoding summary and confusion matrices into\n"
            "summary\\<date>\\, then one deck per animal and the cohort deck.")
    _date_arg(p)
    p.add_argument("--animals", nargs="+", default=None, help="default: cohort.animals in the settings file")
    p.add_argument("--no-decks", action="store_true", help="skip rebuilding the decks")

    p = add("decks", cmd_decks, "rebuild the per-animal and cohort PowerPoint decks")
    p.add_argument("--animals", nargs="+", default=None)

    p = add("check-logs", cmd_check_logs, "cross-check behavior logs against their H5 (sync-aligned)",
            "Align each behavior-GUI log to its H5 by the sync pulses and report unmatched cues and\n"
            "position agreement. The H5 is the ground truth.\n"
            "Example: photometry check-logs PS137_20261222_173617:PS137_20261222_173628")
    p.add_argument("pairs", nargs="+", metavar="STEM:LOGFOLDER")

    p = add("trial-starts", cmd_trial_starts, "recover trial starts from the behavior log (strobe failed)",
            "For sessions whose position strobe failed: write <stem>_trial_starts_from_log.csv into the\n"
            "session folder. The analysis picks it up automatically. Run before `analyze`.")
    p.add_argument("pairs", nargs="+", metavar="STEM:LOGFOLDER")

    p = add("spikes", cmd_spikes, "count raw single-sample detector spikes (clean: ~5-30 per channel)")
    p.add_argument("recordings", nargs="+", metavar="TARGET", help="animal ID, H5 stem or H5 path")
    _date_arg(p)

    p = add("camera-qc", cmd_camera_qc, "dropped-frame QC of C:\\camera\\<date>\\<animal> folders")
    p.add_argument("date", help="YYYYMMDD")
    p.add_argument("--folder", default=None, help="date folder holding one folder per animal")
    p.add_argument("--output", default=None, help="where to write the summary (default: the date folder)")

    p = add("avi-check", cmd_avi_check, "check that AVI files are complete (no OpenCV needed)")
    p.add_argument("folder")

    p = add("note", cmd_note, "add an entry to the experiment notes shown in the decks",
            'Example: photometry note --who PS137 "Lick detector unplugged for 2 min at minute 40"\n'
            "Entries go to experiment_notes.md on the server, newest first.")
    p.add_argument("text", nargs="+")
    p.add_argument("--who", required=True, help='animal ID, or "rig" / "analysis" / "all"')
    _date_arg(p)
    p.add_argument("--dry-run", action="store_true")

    add("settings", cmd_settings, "show the settings in effect and which file they come from")
    return ap


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    if args.settings:
        # before any module reads the settings
        os.environ["PHOTOMETRY_SETTINGS"] = str(Path(args.settings).resolve())
    if getattr(args, "h5_only", False) and getattr(args, "cameras_only", False):
        print("Choose at most one of --h5-only and --cameras-only.")
        return 2
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
