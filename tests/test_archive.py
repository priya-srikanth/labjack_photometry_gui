"""Archive safety: a local file is deleted only after a size + SHA-256 match on the server."""

import os
import shutil
import struct
import time
from datetime import datetime
from pathlib import Path

import pytest

from labjack_photometry_gui.analysis import archive
from labjack_photometry_gui.analysis.config import load_analysis_config


def plain_copy(source: Path, destination_dir: Path) -> Path:
    destination_dir.mkdir(parents=True, exist_ok=True)
    shutil.copy2(source, destination_dir / source.name)
    return destination_dir / source.name


def corrupting_copy(source: Path, destination_dir: Path) -> Path:
    """Same size, one byte different: only the checksum can catch it."""
    destination_dir.mkdir(parents=True, exist_ok=True)
    data = bytearray(source.read_bytes())
    data[0] ^= 0xFF
    (destination_dir / source.name).write_bytes(bytes(data))
    return destination_dir / source.name


def truncating_copy(source: Path, destination_dir: Path) -> Path:
    destination_dir.mkdir(parents=True, exist_ok=True)
    (destination_dir / source.name).write_bytes(source.read_bytes()[:-1])
    return destination_dir / source.name


def make_cfg(tmp_path: Path):
    server, local = tmp_path / "server", tmp_path / "local"
    (server / "Photometry" / "data").mkdir(parents=True)
    (server / "cameras").mkdir(parents=True)
    for d in ("data", "camera", "records"):
        (local / d).mkdir(parents=True)
    yaml_path = tmp_path / "settings.yaml"
    yaml_path.write_text(
        "output:\n"
        f"  photometry_root: '{server / 'Photometry'}'\n"
        f"  camera_root: '{server / 'cameras'}'\n"
        f"  local_data_dir: '{local / 'data'}'\n"
        f"  local_camera_dir: '{local / 'camera'}'\n"
        f"  local_records_dir: '{local / 'records'}'\n",
        encoding="utf-8",
    )
    return load_analysis_config(yaml_path)


def old_file(path: Path, data: bytes) -> Path:
    path.write_bytes(data)
    past = time.time() - 3600
    os.utime(path, (past, past))
    return path


def quiet(_msg: str) -> None:
    pass


# --------------------------------------------------------------------------- primitives
def test_sha256_matches_known_digest(tmp_path):
    p = tmp_path / "x.bin"
    p.write_bytes(b"abc")
    assert archive.sha256_file(p) == "BA7816BF8F01CFEA414140DE5DAE2223B00361A396177A9CB410FF61F20015AD"


def test_match_deletes_local_and_logs(tmp_path):
    src = tmp_path / "a.h5"
    src.write_bytes(os.urandom(5000))
    sha = archive.sha256_file(src)
    log = tmp_path / "logs" / "verify.tsv"
    [r] = archive.archive_files([src], tmp_path / "dest", [log], copier=plain_copy, say=quiet)
    assert r.matched and r.deleted and not src.exists()
    assert (tmp_path / "dest" / "a.h5").exists()
    name, size, digest, status, when = log.read_text(encoding="utf-8").strip().split("\t")
    assert (name, int(size), digest, status) == ("a.h5", 5000, sha, "MATCH")
    datetime.fromisoformat(when)


@pytest.mark.parametrize("copier", [corrupting_copy, truncating_copy])
def test_mismatch_keeps_local(tmp_path, copier):
    src = tmp_path / "a.h5"
    src.write_bytes(os.urandom(5000))
    log = tmp_path / "verify.tsv"
    [r] = archive.archive_files([src], tmp_path / "dest", [log], copier=copier, say=quiet)
    assert not r.matched and not r.deleted and src.exists()
    assert "\tMISMATCH\t" in log.read_text(encoding="utf-8")


def test_copy_error_keeps_local(tmp_path):
    src = tmp_path / "a.h5"
    src.write_bytes(b"data")

    def failing(source, destination_dir):
        raise archive.ArchiveError("network gone")

    with pytest.raises(archive.ArchiveError):
        archive.archive_files([src], tmp_path / "dest", [], copier=failing, say=quiet)
    assert src.exists()


def test_dry_run_changes_nothing(tmp_path):
    src = tmp_path / "a.h5"
    src.write_bytes(b"data")
    out = archive.archive_files([src], tmp_path / "dest", [tmp_path / "log.tsv"], dry_run=True,
                                copier=plain_copy, say=quiet)
    assert out == [] and src.exists()
    assert not (tmp_path / "dest").exists() and not (tmp_path / "log.tsv").exists()


# --------------------------------------------------------------------------- H5
def test_archive_h5_refuses_unreachable_server(tmp_path):
    cfg = make_cfg(tmp_path)
    src = old_file(Path(cfg.output.local_data_dir) / "PS1_20261224_100000.h5", b"x" * 100)
    shutil.rmtree(Path(cfg.output.photometry_root))
    with pytest.raises(archive.ArchiveError, match="not reachable"):
        archive.archive_h5("PS1", "20261224", cfg=cfg, copier=plain_copy, say=quiet)
    assert src.exists()


def test_archive_h5_copies_verifies_deletes_and_logs_twice(tmp_path):
    cfg = make_cfg(tmp_path)
    src = old_file(Path(cfg.output.local_data_dir) / "PS1_20261224_100000.h5", os.urandom(1000))
    other = old_file(Path(cfg.output.local_data_dir) / "PS2_20261224_100000.h5", b"other")
    [r] = archive.archive_h5("PS1", "20261224", cfg=cfg, copier=plain_copy, say=quiet)
    assert r.matched and not src.exists() and other.exists()
    assert (cfg.output.data_dir / src.name).exists()
    for log in (cfg.output.data_dir / "verify_h5_20261224.tsv",
                Path(cfg.output.local_records_dir) / "verify_h5_20261224.tsv"):
        assert "\tMATCH\t" in log.read_text(encoding="utf-8")


def test_archive_h5_skips_file_still_being_written(tmp_path):
    cfg = make_cfg(tmp_path)
    src = Path(cfg.output.local_data_dir) / "PS1_20261224_100000.h5"
    src.write_bytes(b"recording")  # modified just now
    assert archive.archive_h5("PS1", "20261224", cfg=cfg, copier=plain_copy, say=quiet) == []
    assert src.exists() and not (cfg.output.data_dir / src.name).exists()


def test_archive_h5_dry_run(tmp_path):
    cfg = make_cfg(tmp_path)
    src = old_file(Path(cfg.output.local_data_dir) / "PS1_20261224_100000.h5", b"x")
    archive.archive_h5("PS1", "20261224", cfg=cfg, dry_run=True, copier=plain_copy, say=quiet)
    assert src.exists() and not any(cfg.output.data_dir.iterdir())


# --------------------------------------------------------------------------- cameras
def fake_camera_recording(folder: Path, stamp: str, cams=(1, 2), frames=50):
    for c in cams:
        rows = [f"{i},{i * 4_000_000},{i % 2}" for i in range(frames)]
        (folder / f"cam{c}_{stamp}.csv").write_text("\n".join(rows) + "\n")
        body = b"LIST" + struct.pack("<I", 4) + b"hdrl"
        (folder / f"cam{c}_{stamp}.avi").write_bytes(b"RIFF" + struct.pack("<I", 4 + len(body)) + b"AVI " + body)


def test_choose_stamp():
    stamps = {"2026-12-24T11_05_56": [], "2026-12-24T13_11_32": []}
    assert archive.choose_stamp({"2026-12-24T11_05_56": []}, None) == "2026-12-24T11_05_56"
    assert archive.choose_stamp(stamps, datetime(2026, 12, 24, 13, 11, 16)) == "2026-12-24T13_11_32"  # noqa: DTZ001
    with pytest.raises(archive.ArchiveError):
        archive.choose_stamp(stamps, None)
    with pytest.raises(archive.ArchiveError):
        archive.choose_stamp(stamps, datetime(2026, 12, 24, 17, 0, 0))  # noqa: DTZ001


def test_archive_cameras_end_to_end(tmp_path):
    cfg = make_cfg(tmp_path)
    cam_dir = Path(cfg.output.local_camera_dir)
    fake_camera_recording(cam_dir, "2026-12-24T11_05_56")
    fake_camera_recording(cam_dir, "2026-12-24T13_11_32")  # next animal's, must stay
    old_file(Path(cfg.output.local_data_dir) / "PS1_20261224_110539.h5", b"x")
    results = archive.archive_cameras("PS1", "20261224", cfg=cfg, copier=plain_copy, say=quiet)
    assert len(results) == 4 and all(r.matched and r.deleted for r in results)
    server = Path(cfg.output.camera_root) / "20261224"
    assert sorted(p.name for p in (server / "PS1").iterdir()) == sorted(r.source.name for r in results)
    assert (server / "dropped_frames_summary_20261224.txt").exists()
    assert (server / "dropped_frames_summary_20261224.csv").exists()
    assert "\tMATCH\t" in (server / "verify_cam_20261224_PS1.tsv").read_text(encoding="utf-8")
    assert not (cam_dir / "20261224").exists()  # emptied folders removed
    assert len(list(cam_dir.glob("cam*_2026-12-24T13_11_32.*"))) == 4

    # second animal the same day: its QC summary gets an _<animal> suffix
    archive.archive_cameras("PS2", "20261224", cfg=cfg, copier=plain_copy, say=quiet)
    assert (server / "dropped_frames_summary_20261224_PS2.csv").exists()
    assert not list(cam_dir.glob("cam*"))


def test_archive_cameras_mismatch_keeps_local(tmp_path):
    cfg = make_cfg(tmp_path)
    cam_dir = Path(cfg.output.local_camera_dir)
    fake_camera_recording(cam_dir, "2026-12-24T11_05_56", cams=(1,))
    results = archive.archive_cameras("PS1", "20261224", cfg=cfg, copier=corrupting_copy, say=quiet)
    assert results and not any(r.deleted for r in results)
    assert len(list((cam_dir / "20261224" / "PS1").iterdir())) == 2


def test_archive_cameras_dry_run_moves_nothing(tmp_path):
    cfg = make_cfg(tmp_path)
    cam_dir = Path(cfg.output.local_camera_dir)
    fake_camera_recording(cam_dir, "2026-12-24T11_05_56", cams=(1,))
    archive.archive_cameras("PS1", "20261224", cfg=cfg, dry_run=True, copier=plain_copy, say=quiet)
    assert len(list(cam_dir.glob("cam1_*"))) == 2
    assert not any(Path(cfg.output.camera_root).iterdir())


def test_archive_cameras_resumes_after_an_interrupted_run(tmp_path):
    """Files left in <date>\\<animal>\\ are picked up again, even with another animal's recording loose."""
    cfg = make_cfg(tmp_path)
    cam_dir = Path(cfg.output.local_camera_dir)
    fake_camera_recording(cam_dir, "2026-12-24T11_05_56", cams=(1, 2))
    fake_camera_recording(cam_dir, "2026-12-24T13_11_32", cams=(1,))  # next animal's, must stay
    old_file(Path(cfg.output.local_data_dir) / "PS1_20261224_110539.h5", b"x")
    # interrupt: cam1 archived, cam2 moved but not yet copied
    folder = cam_dir / "20261224" / "PS1"
    folder.mkdir(parents=True)
    for p in cam_dir.glob("cam2_2026-12-24T11_05_56.*"):
        p.rename(folder / p.name)
    for p in cam_dir.glob("cam1_2026-12-24T11_05_56.*"):
        p.unlink()

    results = archive.archive_cameras("PS1", "20261224", cfg=cfg, copier=plain_copy, say=quiet)
    assert len(results) == 2 and all(r.matched and r.deleted for r in results)
    assert all(r.source.name.startswith("cam2_") for r in results)
    assert not (cam_dir / "20261224").exists()
    assert len(list(cam_dir.glob("cam*_2026-12-24T13_11_32.*"))) == 2  # other animal untouched


def test_archive_cameras_resume_takes_loose_files_of_the_same_recording(tmp_path):
    cfg = make_cfg(tmp_path)
    cam_dir = Path(cfg.output.local_camera_dir)
    fake_camera_recording(cam_dir, "2026-12-24T11_05_56", cams=(1, 2))
    folder = cam_dir / "20261224" / "PS1"
    folder.mkdir(parents=True)
    for p in cam_dir.glob("cam1_2026-12-24T11_05_56.*"):  # half moved before the interruption
        p.rename(folder / p.name)
    results = archive.archive_cameras("PS1", "20261224", cfg=cfg, copier=plain_copy, say=quiet)
    assert len(results) == 4 and not list(cam_dir.glob("cam*"))


def test_archive_cameras_resume_refuses_a_different_stamp(tmp_path):
    cfg = make_cfg(tmp_path)
    cam_dir = Path(cfg.output.local_camera_dir)
    fake_camera_recording(cam_dir, "2026-12-24T11_05_56", cams=(1,))
    folder = cam_dir / "20261224" / "PS1"
    folder.mkdir(parents=True)
    for p in cam_dir.glob("cam1_2026-12-24T11_05_56.*"):
        p.rename(folder / p.name)
    with pytest.raises(archive.ArchiveError):
        archive.archive_cameras("PS1", "20261224", stamp="2026-12-24T13_11_32", cfg=cfg,
                                copier=plain_copy, say=quiet)


def test_archive_files_verifies_instead_of_recopying_a_finished_copy(tmp_path):
    """An interrupted run that had finished the copy must not transfer it again."""
    src, dst = tmp_path / "src", tmp_path / "dst"
    src.mkdir()
    dst.mkdir()
    f = old_file(src / "cam4.avi", b"payload")
    plain_copy(f, dst)
    calls = []

    def counting_copy(source: Path, destination_dir: Path) -> Path:
        calls.append(source.name)
        return plain_copy(source, destination_dir)

    [result] = archive.archive_files([f], dst, [], copier=counting_copy, say=quiet)
    assert result.matched and result.deleted and not f.exists()
    assert calls == []


def test_archive_files_recopies_a_destination_that_does_not_match(tmp_path):
    src, dst = tmp_path / "src", tmp_path / "dst"
    src.mkdir()
    dst.mkdir()
    f = old_file(src / "cam4.avi", b"payload")
    (dst / "cam4.avi").write_bytes(b"stale")
    [result] = archive.archive_files([f], dst, [], copier=plain_copy, say=quiet)
    assert result.matched and (dst / "cam4.avi").read_bytes() == b"payload"


def test_cli_archive_dry_run(tmp_path, monkeypatch, capsys):
    from labjack_photometry_gui import cli

    cfg = make_cfg(tmp_path)
    src = old_file(Path(cfg.output.local_data_dir) / "PS1_20261224_100000.h5", b"x")
    fake_camera_recording(Path(cfg.output.local_camera_dir), "2026-12-24T10_00_10", cams=(1,))
    monkeypatch.setenv("PHOTOMETRY_SETTINGS", str(tmp_path / "settings.yaml"))  # restored afterwards
    rc = cli.main(["--settings", str(tmp_path / "settings.yaml"), "archive", "PS1", "--date", "20261224",
                   "--dry-run"])
    out = capsys.readouterr().out
    assert rc == 0 and "would copy" in out and "nothing was copied" in out
    assert src.exists() and len(list(Path(cfg.output.local_camera_dir).glob("cam1_*"))) == 2
