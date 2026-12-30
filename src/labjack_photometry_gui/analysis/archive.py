"""Archive the day's recordings to the server: copy, verify, and only then delete.

Safety rules (never relaxed):

* The server folder must be reachable before anything is moved or copied.
* A local file is deleted only after its server copy has the same size AND the
  same SHA-256 checksum as the local file. Anything else keeps the local file.
* Every verified file is logged (name, size, SHA-256, MATCH/MISMATCH, time) in a
  tab-separated ``verify_*.tsv`` next to the server copy, and a copy of the log
  is kept locally (``output.local_records_dir``).
* An H5 modified in the last few minutes is skipped (the GUI may still be
  recording into it).
* ``dry_run=True`` only reports what would happen.

Layout (from the settings file, section ``output``)::

    H5:      <local_data_dir>\\<animal>_<date>_*.h5
             -> <photometry_root>\\data\\            log verify_h5_<date>.tsv
    cameras: <local_camera_dir>\\cam?_<YYYY-MM-DD>T<hh_mm_ss>.{avi,csv}
             -> moved into <local_camera_dir>\\<date>\\<animal>\\ for QC
             -> <camera_root>\\<date>\\<animal>\\    log verify_cam_<date>_<animal>.tsv
             QC summary -> <camera_root>\\<date>\\dropped_frames_summary_<date>[_<animal>].{txt,csv}
"""

from __future__ import annotations

import hashlib
import re
import shutil
import subprocess
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from labjack_photometry_gui.analysis.config import AnalysisConfig, settings

#: H5 files modified more recently than this are assumed to be still recording.
RECENT_WRITE_S = 180.0
_CAM_STAMP = re.compile(r"^cam\d+_(\d{4}-\d{2}-\d{2}T\d{2}_\d{2}_\d{2})\.\w+$", re.IGNORECASE)


@dataclass
class CopyResult:
    source: Path
    destination: Path
    size: int
    sha256: str
    matched: bool
    deleted: bool = False


class ArchiveError(RuntimeError):
    """Raised when the archive cannot proceed safely."""


# --------------------------------------------------------------------------- primitives
def sha256_file(path: Path, chunk_bytes: int = 8 * 1024 * 1024) -> str:
    """SHA-256 of a file as upper-case hex (the format PowerShell's Get-FileHash prints)."""
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        while chunk := handle.read(chunk_bytes):
            digest.update(chunk)
    return digest.hexdigest().upper()


def copy_file(source: Path, destination_dir: Path) -> Path:
    """Copy one file into ``destination_dir`` (robocopy on Windows, else a plain copy)."""
    destination_dir.mkdir(parents=True, exist_ok=True)
    robocopy = shutil.which("robocopy")
    if robocopy:
        result = subprocess.run(
            [robocopy, str(source.parent), str(destination_dir), source.name,
             "/NJH", "/NJS", "/NP", "/NFL", "/NDL", "/R:3", "/W:10"],
            capture_output=True, text=True, check=False,
        )
        if result.returncode >= 8:  # robocopy: 0-7 success, >= 8 failure
            raise ArchiveError(f"robocopy failed ({result.returncode}) for {source}:\n{result.stdout}")
    else:
        shutil.copy2(source, destination_dir / source.name)
    return destination_dir / source.name


def require_reachable(*folders: Path) -> None:
    """Stop unless every server folder exists (e.g. the N: drive is connected)."""
    for folder in folders:
        if not Path(folder).is_dir():
            raise ArchiveError(
                f"Server folder not reachable: {folder}\n"
                "Check that the N: drive is connected (open it in File Explorer), then try again. "
                "Nothing was copied or deleted."
            )


def verify_copy(source: Path, destination: Path) -> tuple[bool, int, str]:
    """Compare size and SHA-256. Returns (match, size, source sha256)."""
    size = source.stat().st_size
    if not destination.is_file() or destination.stat().st_size != size:
        return False, size, sha256_file(source)
    source_sha = sha256_file(source)
    return source_sha == sha256_file(destination), size, source_sha


def append_log(log_paths: list[Path], result: CopyResult) -> None:
    line = (f"{result.source.name}\t{result.size}\t{result.sha256}\t"
            f"{'MATCH' if result.matched else 'MISMATCH'}\t{datetime.now().isoformat(timespec='seconds')}\n")  # noqa: DTZ005 (rig-local time, as before)
    for log in log_paths:
        log.parent.mkdir(parents=True, exist_ok=True)
        with log.open("a", encoding="utf-8", newline="") as handle:
            handle.write(line)


def archive_files(files: list[Path], destination_dir: Path, logs: list[Path], *,
                  delete: bool = True, dry_run: bool = False,
                  copier: Callable[[Path, Path], Path] = copy_file,
                  say: Callable[[str], None] = print) -> list[CopyResult]:
    """Copy each file, verify it by size and SHA-256, log it, and delete the local copy on a match.

    A destination that already matches the source (an interrupted run that had
    finished the copy) is verified and kept instead of copied again.
    """
    results = []
    for source in files:
        destination = destination_dir / source.name
        if dry_run:
            say(f"  [dry run] would copy {source} -> {destination}, verify size + SHA-256"
                + (", then delete the local file" if delete else ""))
            continue
        if destination.exists() and destination.stat().st_size == source.stat().st_size:
            matched, size, sha = verify_copy(source, destination)
            if matched:
                say(f"  already on the server, verified: {source.name}")
                result = CopyResult(source, destination, size, sha, matched)
                append_log(logs, result)
                if delete:
                    source.unlink()
                    result.deleted = True
                results.append(result)
                continue
        say(f"  copying {source.name} ({source.stat().st_size / 1e9:.2f} GB) -> {destination_dir}")
        copier(source, destination_dir)
        matched, size, sha = verify_copy(source, destination)
        result = CopyResult(source, destination, size, sha, matched)
        append_log(logs, result)
        if matched and delete:
            source.unlink()
            result.deleted = True
        say(f"  {'MATCH' if matched else 'MISMATCH - local file kept'}  {source.name}  {sha[:12]}..."
            + ("  (local deleted)" if result.deleted else ""))
        results.append(result)
    return results


# --------------------------------------------------------------------------- H5
def local_h5_files(animal: str, date: str, cfg: AnalysisConfig | None = None) -> list[Path]:
    cfg = cfg or settings()
    return sorted(Path(cfg.output.local_data_dir).glob(f"{animal}_{date}_*.h5"))


def archive_h5(animal: str, date: str, *, dry_run: bool = False, cfg: AnalysisConfig | None = None,
               copier: Callable[[Path, Path], Path] = copy_file,
               say: Callable[[str], None] = print) -> list[CopyResult]:
    cfg = cfg or settings()
    dest = cfg.output.data_dir
    require_reachable(dest)
    files = local_h5_files(animal, date, cfg)
    if not files:
        say(f"No H5 for {animal} on {date} in {cfg.output.local_data_dir} (already archived?).")
        return []
    ready = []
    for path in files:
        age = time.time() - path.stat().st_mtime
        if age < RECENT_WRITE_S:
            say(f"  SKIPPED {path.name}: written {age:.0f} s ago - is the GUI still recording? "
                "Stop the recording, then run the archive again.")
        else:
            ready.append(path)
    say(f"H5 -> {dest}")
    logs = [dest / f"verify_h5_{date}.tsv", Path(cfg.output.local_records_dir) / f"verify_h5_{date}.tsv"]
    return archive_files(ready, dest, logs, dry_run=dry_run, copier=copier, say=say)


# --------------------------------------------------------------------------- cameras
def camera_stamps(camera_dir: Path, date: str) -> dict[str, list[Path]]:
    """Camera recordings for ``date`` (YYYYMMDD) loose in ``camera_dir``, grouped by start stamp."""
    day = f"{date[:4]}-{date[4:6]}-{date[6:]}"
    stamps: dict[str, list[Path]] = {}
    for path in sorted(Path(camera_dir).glob(f"cam*_{day}T*.*")):
        match = _CAM_STAMP.match(path.name)
        if match and path.is_file():
            stamps.setdefault(match.group(1), []).append(path)
    return stamps


def _h5_start(animal: str, date: str, cfg: AnalysisConfig) -> datetime | None:
    names = [p.name for p in local_h5_files(animal, date, cfg)]
    if not names and cfg.output.data_dir.is_dir():
        names = [p.name for p in cfg.output.data_dir.glob(f"{animal}_{date}_*.h5")]
    for name in sorted(names):
        try:
            return datetime.strptime("_".join(Path(name).stem.split("_")[1:3]), "%Y%m%d_%H%M%S")  # noqa: DTZ007
        except ValueError:
            continue
    return None


def choose_stamp(stamps: dict[str, list[Path]], h5_start: datetime | None, max_offset_min: float = 15.0) -> str:
    """Pick the camera recording belonging to the animal's H5.

    One recording for the day: that one. Several: the one starting closest to
    the H5 start (within ``max_offset_min``); otherwise refuse.
    """
    if not stamps:
        raise ArchiveError("No camera files for this date in the camera folder.")
    if len(stamps) == 1:
        return next(iter(stamps))
    if h5_start is None:
        raise ArchiveError(f"Several camera recordings ({sorted(stamps)}) and no H5 to match them to; "
                           "pass --stamp to choose one.")
    offsets = {s: abs((datetime.strptime(s, "%Y-%m-%dT%H_%M_%S") - h5_start).total_seconds())  # noqa: DTZ007
               for s in stamps}
    best = min(offsets, key=offsets.get)
    if offsets[best] > 60 * max_offset_min:
        raise ArchiveError(f"No camera recording starts within {max_offset_min:g} min of the H5 "
                           f"({h5_start:%H:%M:%S}); found {sorted(stamps)}. Pass --stamp to choose one.")
    return best


def organize_cameras(animal: str, date: str, *, stamp: str | None = None, dry_run: bool = False,
                     cfg: AnalysisConfig | None = None,
                     say: Callable[[str], None] = print) -> tuple[Path, list[Path]]:
    """Move the animal's loose camera files into ``<local_camera_dir>\\<date>\\<animal>\\``.

    Returns the folder and the files that are (or, in a dry run, would be) in it.

    A finished archive removes the folder, so files still in it mean an
    interrupted run: those are picked up again (together with any loose file of
    the same recording), whatever other animals' recordings are lying around.
    """
    cfg = cfg or settings()
    camera_dir = Path(cfg.output.local_camera_dir)
    folder = camera_dir / date / animal
    stamps = camera_stamps(camera_dir, date)
    left = sorted(p for p in folder.iterdir() if p.is_file()) if folder.is_dir() else []
    if left:
        held = {m.group(1) for m in (_CAM_STAMP.match(p.name) for p in left) if m}
        say(f"Resuming: {len(left)} camera file(s) already in {folder}"
            + (f" (recording {'/'.join(sorted(held))})" if held else ""))
        if stamp is not None and held and stamp not in held:
            raise ArchiveError(f"{folder} holds recording(s) {sorted(held)}, not {stamp}; "
                               "archive those first or move them aside.")
        loose = [p for s in held for p in stamps.get(s, [])]
        if loose and not dry_run:
            for path in loose:
                shutil.move(str(path), str(folder / path.name))
            left = sorted(p for p in folder.iterdir() if p.is_file())
        elif loose:
            for path in loose:
                say(f"  [dry run] would move {path.name}")
            left = sorted(left + loose)
        return folder, left
    if not stamps:
        raise ArchiveError(f"No camera files for {date} in {camera_dir} or {folder}.")
    if stamp is None:
        stamp = choose_stamp(stamps, _h5_start(animal, date, cfg))
    elif stamp not in stamps:
        raise ArchiveError(f"Camera stamp {stamp} not found; available: {sorted(stamps)}")
    say(f"Camera recording {stamp}: {len(stamps[stamp])} files -> {folder}")
    if dry_run:
        for path in stamps[stamp]:
            say(f"  [dry run] would move {path.name}")
        return folder, list(stamps[stamp])
    folder.mkdir(parents=True, exist_ok=True)
    for path in stamps[stamp]:
        shutil.move(str(path), str(folder / path.name))
    return folder, sorted(p for p in folder.iterdir() if p.is_file())


def _server_name(server_dir: Path, name: str, animal: str) -> str:
    """Keep the name unless the date folder already has that file; then add _<animal>."""
    if not (server_dir / name).exists():
        return name
    stem, suffix = name.rsplit(".", 1)
    return f"{stem}_{animal}.{suffix}"


def archive_cameras(animal: str, date: str, *, stamp: str | None = None, dry_run: bool = False,
                    cfg: AnalysisConfig | None = None,
                    copier: Callable[[Path, Path], Path] = copy_file,
                    say: Callable[[str], None] = print) -> list[CopyResult]:
    """Organize, QC, copy + verify, then delete the animal's camera files for ``date``."""
    from labjack_photometry_gui.analysis import camera_qc

    cfg = cfg or settings()
    server_date = Path(cfg.output.camera_root) / date
    require_reachable(Path(cfg.output.camera_root))
    folder, files = organize_cameras(animal, date, stamp=stamp, dry_run=dry_run, cfg=cfg, say=say)
    if dry_run:
        say(f"  [dry run] would run dropped-frame QC and the AVI check on {folder}")
        say(f"  [dry run] would copy the QC summary to {server_date}")
        archive_files(files, server_date / animal, [], dry_run=True, say=say)
        return []

    # 1. QC on the local files
    records = Path(cfg.output.local_records_dir) / f"{date}_{animal}"
    rows, txt, csv_path = camera_qc.dropcheck([(animal, folder)], date, records)
    say(camera_qc.dropcheck_summary_line(date, rows))
    say(txt.read_text(encoding="utf-8"))
    avi = camera_qc.avi_check_folder(folder)
    avi_lines = [camera_qc.avi_check_line(r) for r in avi]
    (records / f"avi_check_{date}_{animal}.txt").write_text("\n".join(avi_lines) + "\n", encoding="utf-8")
    for line in avi_lines:
        say(line)
    bad = [r["name"] for r in avi if not r["ends_exactly"]]
    if bad:
        say(f"WARNING: AVI structure incomplete for {bad} (archived anyway; the copy is byte-identical).")

    # 2. QC summary to the server date folder
    server_date.mkdir(parents=True, exist_ok=True)
    for path in (txt, csv_path):
        target = server_date / _server_name(server_date, path.name, animal)
        shutil.copy2(path, target)
        say(f"  QC summary -> {target}")

    # 3. copy + verify + delete each camera file
    log_name = f"verify_cam_{date}_{animal}.tsv"
    results = archive_files(files, server_date / animal, [server_date / log_name, records / log_name],
                            copier=copier, say=say)

    # 4. remove the emptied local folders
    for path in (folder, folder.parent):
        try:
            path.rmdir()  # only succeeds when empty
        except OSError:
            pass
    return results


def summarize(results: list[CopyResult]) -> tuple[int, int]:
    """(number verified, number mismatched)."""
    return sum(r.matched for r in results), sum(not r.matched for r in results)
